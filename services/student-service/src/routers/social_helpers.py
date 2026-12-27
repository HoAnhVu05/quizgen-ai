# -*- coding: utf-8 -*-
"""Helpers & Pydantic schemas for student 1-1 social router."""

from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import StudentDirectMessageDB, StudyGroupDB, StudyGroupMemberDB

_STUDENT_DATA_DIR = (
    Path("/app/data")
    if os.path.isdir("/app/data")
    else Path(__file__).resolve().parent.parent.parent / "data"
)
_STUDENT_UPLOAD_DIR = _STUDENT_DATA_DIR / "student_uploads"
_MAX_UPLOAD_BYTES = 15 * 1024 * 1024


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _to_vn_iso(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def _to_vn_hhmm(dt: Optional[datetime]) -> str:
    if not dt:
        return ""
    try:
        return (dt + timedelta(hours=7)).strftime("%H:%M")
    except Exception:
        return ""


def _make_pair_key(email_a: str, email_b: str) -> str:
    clean_a = (email_a or "").strip().lower()
    clean_b = (email_b or "").strip().lower()
    ordered = sorted([clean_a, clean_b])
    return f"{ordered[0]}::{ordered[1]}"


def _safe_json(raw: Optional[str], fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _emit_dm_realtime(emails: List[str], actor_email: Optional[str] = None, extra: Optional[Dict[str, Any]] = None) -> None:
    try:
        import os as _os
        import sys as _sys
        _repo_root = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "..", ".."))
        if _repo_root not in _sys.path:
            _sys.path.insert(0, _repo_root)
        from shared.realtime_events import publish_realtime_event

        targets = sorted({(e or "").strip().lower() for e in emails if (e or "").strip()})
        if not targets:
            return
        payload = {"scope": "student_dm"}
        if extra:
            payload.update(extra)
        publish_realtime_event(
            event_type="qgroup.updated",
            payload=payload,
            target_emails=targets,
            actor_email=actor_email,
        )
    except Exception:
        pass


def _is_admin_like(email: str, name: str = "", title: str = "") -> bool:
    em = (email or "").strip().lower()
    nm = (name or "").strip().lower()
    tt = (title or "").strip().lower()
    return (
        em in ("admin@quizgen.local", "quizgen.ai.team@gmail.com")
        or em.startswith("admin@")
        or "quản trị hệ thống" in tt
        or "admin ban quản trị" in nm
    )


def _share_approved_study_group(email_a: str, email_b: str, db: Session) -> Optional[str]:
    """Kiểm tra 2 tài khoản có cùng nằm trong 1 lớp học tập hợp lệ (GV + SV hoặc bạn cùng lớp)."""
    a = email_a.strip().lower()
    b = email_b.strip().lower()
    if not a or not b or a == b:
        return None
    all_groups = db.execute(select(StudyGroupDB)).scalars().all()
    for grp in all_groups:
        members = db.execute(
            select(StudyGroupMemberDB).filter_by(group_id=grp.id, status="approved")
        ).scalars().all()
        participants = {(grp.lecturer_email or "").strip().lower()}
        participants.update((m.student_email or "").strip().lower() for m in members)
        participants.discard("")
        if a in participants and b in participants:
            return grp.name
    return None


def _serialize_dm(m: StudentDirectMessageDB) -> Dict[str, Any]:
    return {
        "id": m.id,
        "pairKey": m.pair_key,
        "senderEmail": m.sender_email,
        "senderName": m.sender_name or m.sender_email.split("@")[0],
        "senderTitle": m.sender_title or "Sinh viên",
        "senderAvatarUrl": m.sender_avatar_url or "",
        "recipientEmail": m.recipient_email,
        "text": m.text or "",
        "attachment": _safe_json(m.attachment_json, None),
        "reactions": _safe_json(m.reactions_json, {}) or {},
        "replyTo": _safe_json(m.reply_to_json, None),
        "isPinned": bool(m.is_pinned),
        "isEdited": bool(m.is_edited),
        "isRead": bool(m.is_read),
        "timestamp": _to_vn_hhmm(m.created_at),
        "createdAt": _to_vn_iso(m.created_at),
    }


class FriendRequestPayload(BaseModel):
    target_email: str
    target_name: Optional[str] = ""
    target_title: Optional[str] = ""
    target_avatar_url: Optional[str] = ""
    sender_name: Optional[str] = ""
    sender_title: Optional[str] = ""
    sender_avatar_url: Optional[str] = ""


class FriendRespondPayload(BaseModel):
    request_id: str
    action: str  # accept | reject


class DirectMessagePayload(BaseModel):
    text: Optional[str] = ""
    sender_name: Optional[str] = ""
    sender_title: Optional[str] = ""
    sender_avatar_url: Optional[str] = ""
    partner_name: Optional[str] = ""
    partner_title: Optional[str] = ""
    partner_avatar_url: Optional[str] = ""
    attachment: Optional[Dict[str, Any]] = None
    reply_to: Optional[Dict[str, Any]] = None


class DirectMessageEditPayload(BaseModel):
    text: str


class DirectMessageReactPayload(BaseModel):
    emoji: str

