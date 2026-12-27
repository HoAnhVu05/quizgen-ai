# -*- coding: utf-8 -*-
"""Copilot identity, memory, attachment persistence, and safe file helpers."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .copilot_media import persist_chat_attachments
from .copilot_memory import (
    get_user_memory_dict as _mem_get_user_memory_dict,
    learn_from_interaction as _mem_learn_from_interaction,
    load_authoritative_recent_history,
    update_rolling_conversation_summary,
)
from .database import SessionLocal
from .models import CopilotChatMessageDB, UserAcademicMemoryDB
from .token_quota import get_user_token_quota_status, resolve_canonical_user

logger = logging.getLogger("ai-service")


def _main():
    return sys.modules[f"{__package__}.main"]


def _resolve_chat_user_id(
    user_id: Optional[str],
    x_user_email: Optional[str],
    context: Optional[Dict[str, Any]] = None,
    x_user_id: Optional[str] = None,
) -> str:
    ctx = context or {}
    cand_id = (user_id or x_user_id or ctx.get("userId") or "").strip() or None
    cand_email = (x_user_email or ctx.get("userEmail") or "").strip() or None
    canonical_uid, user_row = resolve_canonical_user(cand_id, x_user_id, cand_email)
    if user_row or cand_id or cand_email:
        return canonical_uid
    return "guest-copilot"


def _populate_verified_identity(effective_user_id: str, context: Dict[str, Any]) -> None:
    """Đối chiếu user_id qua auth-service HTTP-first (fallback AUTH_DB khi được phép) để xác thực email/role thật."""
    try:
        if not effective_user_id or effective_user_id == "guest-copilot":
            return
        from .quanta_v3.executors.common import resolve_verified_user_profile

        prof = resolve_verified_user_profile(
            effective_user_id,
            str(context.get("userEmail") or ""),
            context,
        )
        if prof.get("user_id") and prof.get("email"):
            context["verifiedUserId"] = prof["user_id"]
        if prof.get("email"):
            context["verifiedUserEmail"] = str(prof["email"]).strip().lower()
            context["userEmail"] = context["verifiedUserEmail"]
        if prof.get("role"):
            context["verifiedUserRole"] = str(prof["role"]).strip().lower()
            context["userRole"] = context["verifiedUserRole"]
        if prof.get("university") and not context.get("universityName"):
            context["universityName"] = str(prof["university"]).strip()
        if prof.get("faculty") and not context.get("facultyName"):
            context["facultyName"] = str(prof["faculty"]).strip()
    except Exception as e:
        logger.debug(f"[AI-SERVICE] Identity lookup warning: {e}")


_UNTRUSTED_CLIENT_CTX_KEYS = frozenset({
    "_sim_llm",
    "_simPlan",
    "verifiedUserId",
    "verifiedUserEmail",
    "verifiedUserRole",
    "_authHeader",
    "authorization",
    "quotaSummary",
})


def _sanitize_untrusted_context(raw_ctx: Any) -> Dict[str, Any]:
    """Loại bỏ mọi khóa nhận diện/ủy quyền/quota do client gửi lên trước khi server tự xác thực."""
    ctx = dict(raw_ctx) if isinstance(raw_ctx, dict) else {}
    for k in list(ctx.keys()):
        if k in _UNTRUSTED_CLIENT_CTX_KEYS or k.lower() in ("authorization", "_authheader"):
            ctx.pop(k, None)
    return ctx


def _attach_quota_summary(context: Dict[str, Any], q_status: Any) -> None:
    """Chuẩn hóa trạng thái quota từ `enforce_token_quota` thành dict 4 khóa gọn nhẹ vào context."""
    if not isinstance(q_status, dict):
        return
    context["quotaSummary"] = {
        "planCode": str(q_status.get("planCode") or "free"),
        "remainingTokens": int(q_status.get("remainingTokens") or 0),
        "limitTokens": int(q_status.get("effectiveLimit") or q_status.get("limitTokens") or 0),
        "exhausted": bool(q_status.get("isOverQuota")),
    }


def _get_user_memory_dict(db: Session, effective_user_id: str) -> Dict[str, Any]:
    return _mem_get_user_memory_dict(db, effective_user_id)


def _learn_from_interaction(
    db: Session,
    effective_user_id: str,
    message: str,
    context: Dict[str, Any],
    actions: Optional[List[Dict[str, Any]]] = None,
) -> None:
    _mem_learn_from_interaction(db, effective_user_id, message, context, actions)


def _compact_attachments(attachments: Optional[List[Dict[str, Any]]]) -> Optional[List[Dict[str, Any]]]:
    """Fix #3: Lưu ảnh/tệp xuống ổ đĩa (data/chat_uploads/) và giữ URL bền vững thay vì strip base64."""
    return persist_chat_attachments(attachments)


def load_recent_chat_attachments(
    db: Session,
    effective_user_id: str,
    limit_turns: int = 6,
    max_age_minutes: int = 30,
) -> Optional[List[Dict[str, Any]]]:
    """Đọc trực tiếp ảnh/tệp gần nhất từ CopilotChatMessageDB (không phụ thuộc history fallback của FE)."""
    try:
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=max_age_minutes)
        rows = (
            db.query(CopilotChatMessageDB)
            .filter(
                CopilotChatMessageDB.user_id == effective_user_id,
                CopilotChatMessageDB.role == "user",
                CopilotChatMessageDB.created_at >= cutoff,
            )
            .order_by(CopilotChatMessageDB.created_at.desc())
            .limit(max(1, limit_turns))
            .all()
        )
        for row in rows:
            atts = getattr(row, "attachments", None)
            if isinstance(atts, list) and atts:
                valid = [a for a in atts if isinstance(a, dict) and (a.get("url") or a.get("data") or a.get("textContent"))]
                if valid:
                    return valid
    except Exception as exc:
        logger.debug("[AI-SERVICE] load_recent_chat_attachments skipped: %s", exc)
    return None


def _save_chat_turn(
    db: Session,
    effective_user_id: str,
    message: str,
    attachments: Optional[List[Dict[str, Any]]],
    reply: str,
    actions: Optional[List[Dict[str, Any]]],
    suggested_actions: Optional[List[str]],
    rag_sources: Optional[List[Dict[str, Any]]],
    context: Dict[str, Any],
    trace_id: Optional[str] = None,
) -> None:
    try:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        stored_msg = message or "(Đã gửi tệp đính kèm)"
        is_recovery_msg = stored_msg.startswith("[QUANTA_INCIDENT_RECOVERY]")
        if not is_recovery_msg:
            u_msg = CopilotChatMessageDB(
                id=f"usr-{uuid4().hex[:12]}",
                user_id=effective_user_id,
                role="user",
                content=stored_msg,
                attachments=_compact_attachments(attachments),
                screen=context.get("currentScreen"),
                document_id=context.get("documentId") or context.get("document_id"),
                created_at=now,
            )
            db.add(u_msg)
        b_msg = CopilotChatMessageDB(
            id=f"bot-{uuid4().hex[:12]}",
            user_id=effective_user_id,
            role="assistant",
            content=reply,
            actions=actions or [],
            suggested_actions=suggested_actions or [],
            rag_sources=rag_sources or [],
            screen=context.get("currentScreen"),
            document_id=context.get("documentId") or context.get("document_id"),
            trace_id=trace_id,
            created_at=now + timedelta(milliseconds=1),
        )
        db.add(b_msg)
        db.commit()
    except Exception as save_err:
        db.rollback()
        print(f"[AI-SERVICE] Warning saving chat turn: {save_err}")


def _load_recent_chat_attachments_in_thread(effective_user_id: str) -> List[Dict[str, Any]]:
    r_db = SessionLocal()
    try:
        return load_recent_chat_attachments(r_db, effective_user_id, limit_turns=6, max_age_minutes=30)
    finally:
        r_db.close()


async def _attach_recent_chat_attachments_async(
    context: Dict[str, Any],
    effective_user_id: str,
    history: List[Dict[str, Any]],
) -> None:
    recent_atts = await asyncio.to_thread(_load_recent_chat_attachments_in_thread, effective_user_id)
    if recent_atts:
        context["_chatAttachments"] = recent_atts
    elif history:
        for h_item in reversed(history[-6:]):
            if isinstance(h_item, dict) and isinstance(h_item.get("attachments"), list) and h_item.get("attachments"):
                context["_chatAttachments"] = h_item["attachments"]
                break




def _resolve_safe_chat_file(base_dir: str, filename: str, not_found_detail: str) -> tuple[str, str]:
    """Validate and resolve filename strictly inside base_dir to prevent path traversal."""
    safe_name = os.path.basename(filename or "")
    if not safe_name or not re.fullmatch(r"[A-Za-z0-9._-]+", safe_name) or ".." in safe_name:
        raise HTTPException(status_code=400, detail="Tên tệp không hợp lệ.")
    real_base = os.path.realpath(base_dir)
    real_target = os.path.realpath(os.path.join(real_base, safe_name))
    if os.path.commonpath([real_base, real_target]) != real_base or not os.path.isfile(real_target):
        raise HTTPException(status_code=404, detail=not_found_detail)
    return safe_name, real_target
