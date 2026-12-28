# -*- coding: utf-8 -*-
"""Copilot chat history, user academic memory, media serving, DOCX export, and feedback routes."""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from ..ai_helpers import VN_TZ
from ..auth import get_optional_user_id
from ..chat_helpers import _get_user_memory_dict, _resolve_chat_user_id, _resolve_safe_chat_file
from ..copilot_media import CHAT_EXPORTS_DIR, CHAT_UPLOADS_DIR, build_questions_docx_bytes
from ..copilot_memory import get_user_memory_dict, reset_conversation_summary
from ..database import get_db
from ..models import CopilotChatMessageDB, UserAcademicMemoryDB
from ..quanta_observatory import record_user_feedback
from ..quanta_v3.llm_runtime import verify_and_sanitize_reply

logger = logging.getLogger("ai-service")
router = APIRouter()


@router.get("/chat/history")
@router.get("/ai/chat/history")
def get_copilot_chat_history(
    limit: int = 100,
    before: Optional[str] = None,
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db),
):
    """Lấy lịch sử hội thoại Quanta đã đồng bộ trên CSDL backend (hỗ trợ phân trang theo mốc createdAt)."""
    effective_user_id = _resolve_chat_user_id(user_id, x_user_email)
    cap = min(max(1, limit), 200)
    query = db.query(CopilotChatMessageDB).filter(CopilotChatMessageDB.user_id == effective_user_id)
    if before:
        try:
            clean_before = before.strip().replace("Z", "+00:00")
            before_dt = datetime.fromisoformat(clean_before)
            if before_dt.tzinfo is not None:
                before_dt = before_dt.astimezone(timezone.utc).replace(tzinfo=None)
            query = query.filter(CopilotChatMessageDB.created_at < before_dt)
        except Exception:
            pass
    raw_rows = (
        query.order_by(CopilotChatMessageDB.created_at.desc())
        .limit(cap + 1)
        .all()
    )
    has_more = len(raw_rows) > cap
    rows = raw_rows[:cap]
    rows.reverse()
    def _format_created_at(dt: Optional[datetime]) -> tuple[str, Optional[str]]:
        if not dt:
            return "", None
        utc_dt = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
        vn_dt = utc_dt.astimezone(VN_TZ)
        iso_str = utc_dt.replace(tzinfo=None).isoformat() + "Z"
        return vn_dt.strftime("%H:%M"), iso_str

    candidate_trace_ids: List[str] = []
    for r in rows:
        if r.role == "assistant":
            if getattr(r, "trace_id", None):
                candidate_trace_ids.append(str(r.trace_id))
            candidate_trace_ids.append(f"hist-{r.id}"[:80])

    trace_meta: Dict[str, str] = {}
    if candidate_trace_ids:
        try:
            from ..models import QuantaTurnTraceDB
            trace_rows = (
                db.query(QuantaTurnTraceDB.id, QuantaTurnTraceDB.user_feedback)
                .filter(QuantaTurnTraceDB.id.in_(list(set(candidate_trace_ids))))
                .all()
            )
            trace_meta = {str(t_id): str(t_fb or "") for t_id, t_fb in trace_rows}
        except Exception:
            trace_meta = {}

    formatted_messages = []
    for r in rows:
        ts, created_at_iso = _format_created_at(r.created_at)
        item_payload: Dict[str, Any] = {
            "id": r.id,
            "role": r.role,
            "content": verify_and_sanitize_reply(r.content, r.actions or [], "") if r.role == "assistant" else r.content,
            "attachments": r.attachments or [],
            "actions": r.actions or [],
            "suggestedActions": r.suggested_actions or [],
            "ragSources": r.rag_sources or [],
            "timestamp": ts,
            "createdAt": created_at_iso,
        }
        if r.role == "assistant":
            direct_tid = str(getattr(r, "trace_id", "") or "").strip()
            hist_tid = f"hist-{r.id}"[:80]
            resolved_tid = direct_tid if direct_tid else (hist_tid if hist_tid in trace_meta else "")
            if resolved_tid:
                item_payload["traceId"] = resolved_tid
                fb_val = trace_meta.get(resolved_tid, "")
                if fb_val in ("up", "down"):
                    item_payload["userFeedback"] = fb_val
        formatted_messages.append(item_payload)

    return {
        "success": True,
        "userId": effective_user_id,
        "hasMore": has_more,
        "messages": formatted_messages,
    }


@router.delete("/chat/history")
@router.delete("/ai/chat/history")
def clear_copilot_chat_history(
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db),
):
    """Xóa lịch sử hội thoại Quanta của người dùng trên CSDL backend."""
    effective_user_id = _resolve_chat_user_id(user_id, x_user_email)
    deleted = (
        db.query(CopilotChatMessageDB)
        .filter(CopilotChatMessageDB.user_id == effective_user_id)
        .delete()
    )
    db.commit()
    reset_conversation_summary(db, effective_user_id)
    return {"success": True, "deleted": deleted}


@router.get("/chat/memory")
@router.get("/ai/chat/memory")
def get_copilot_memory(
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db),
):
    """Xem hồ sơ trí nhớ học thuật động của giảng viên."""
    effective_user_id = _resolve_chat_user_id(user_id, x_user_email)
    return {"success": True, "memory": _get_user_memory_dict(db, effective_user_id)}


@router.put("/chat/memory")
@router.put("/ai/chat/memory")
def update_copilot_memory(
    req: Dict[str, Any],
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db),
):
    """Cập nhật hoặc bổ sung ghi chú/gu ra đề cho hồ sơ trí nhớ học thuật."""
    effective_user_id = _resolve_chat_user_id(user_id, x_user_email)
    mem = db.query(UserAcademicMemoryDB).filter(UserAcademicMemoryDB.user_id == effective_user_id).first()
    if not mem:
        mem = UserAcademicMemoryDB(user_id=effective_user_id, subject_areas=[], recent_edits=[], custom_notes=[])
        db.add(mem)
    if "subject_areas" in req and isinstance(req["subject_areas"], list):
        mem.subject_areas = req["subject_areas"][:15]
    if "preferred_bloom_ratio" in req:
        mem.preferred_bloom_ratio = req["preferred_bloom_ratio"]
    if "preferred_difficulty" in req:
        mem.preferred_difficulty = req["preferred_difficulty"]
    if "pedagogical_style" in req:
        mem.pedagogical_style = req["pedagogical_style"]
    if "custom_notes" in req and isinstance(req["custom_notes"], list):
        mem.custom_notes = req["custom_notes"][:20]
    mem.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return {"success": True, "memory": _get_user_memory_dict(db, effective_user_id)}


@router.delete("/chat/memory")
@router.delete("/ai/chat/memory")
def reset_copilot_memory(
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db),
):
    """Đặt lại hồ sơ trí nhớ học thuật về mặc định."""
    effective_user_id = _resolve_chat_user_id(user_id, x_user_email)
    db.query(UserAcademicMemoryDB).filter(UserAcademicMemoryDB.user_id == effective_user_id).delete()
    db.commit()
    return {"success": True}




@router.get("/chat/uploads/{filename}")
@router.get("/ai/chat/uploads/{filename}")
def serve_copilot_chat_upload(filename: str):
    """Fix #3: Phục vụ ảnh/tệp đính kèm chat bền vững qua URL."""
    _, file_path = _resolve_safe_chat_file(CHAT_UPLOADS_DIR, filename, "Tệp đính kèm không tồn tại.")
    return FileResponse(file_path)


@router.get("/chat/exports/{filename}")
@router.get("/ai/chat/exports/{filename}")
def serve_copilot_chat_export(filename: str):
    """Fix #5: Tải xuống file đề thi (.docx, .pdf, .zip) do Quanta tạo với đúng Content-Type."""
    safe_name, file_path = _resolve_safe_chat_file(CHAT_EXPORTS_DIR, filename, "File xuất đề thi không tồn tại.")
    ext = os.path.splitext(safe_name)[1].lower()
    if ext == ".pdf":
        mime = "application/pdf"
    elif ext == ".zip":
        mime = "application/zip"
    else:
        mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    return FileResponse(
        file_path,
        media_type=mime,
        filename=safe_name,
    )


@router.post("/chat/export-docx")
@router.post("/ai/chat/export-docx")
def export_copilot_questions_docx(req: Dict[str, Any]):
    """Fix #5: Xuất trực tiếp danh sách câu hỏi từ Quanta Copilot ra file .docx."""
    questions = req.get("questions") or []
    if not isinstance(questions, list) or len(questions) == 0:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi trống.")
    title = str(req.get("title") or "Đề Thi Quanta Copilot")
    raw_bytes, filename = build_questions_docx_bytes(title, questions)
    return Response(
        content=raw_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/chat/feedback")
@router.post("/ai/chat/feedback")
def submit_copilot_feedback(
    req: Dict[str, Any],
    user_id: Optional[str] = Depends(get_optional_user_id),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db),
):
    """Lưu phản hồi 👍 / 👎 trực tiếp từ người dùng vào bảng Telemetry Quanta."""
    trace_id = str(req.get("traceId") or req.get("trace_id") or "").strip()
    vote = str(req.get("vote") or "").strip().lower()
    reason = str(req.get("reason") or "").strip()
    if not trace_id:
        raise HTTPException(status_code=400, detail="Thiếu traceId")
    effective_uid = _resolve_chat_user_id(user_id, x_user_email, req, x_user_id)
    try:
        res = record_user_feedback(db, effective_uid, trace_id, vote, reason)
        return {"status": "success", **res}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except KeyError as ke:
        raise HTTPException(status_code=404, detail=str(ke))
    except PermissionError as pe:
        raise HTTPException(status_code=403, detail=str(pe))
