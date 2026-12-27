# -*- coding: utf-8 -*-
"""Direct messages & attachment upload/download routes for student-service."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from ..auth import require_actor
from ..database import get_db
from ..models import StudentContactDB, StudentDirectMessageDB
from .social_helpers import (
    DirectMessageEditPayload,
    DirectMessagePayload,
    DirectMessageReactPayload,
    _MAX_UPLOAD_BYTES,
    _STUDENT_UPLOAD_DIR,
    _emit_dm_realtime,
    _is_admin_like,
    _make_pair_key,
    _safe_json,
    _serialize_dm,
    _share_approved_study_group,
    _utc_now,
)

router = APIRouter(prefix="/student/social", tags=["StudentSocial"])




@router.get("/dm/{partner_email}/messages")
def list_student_dm_messages(
    partner_email: str,
    limit: int = Query(150, ge=1, le=500),
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    if not my_email or not clean_partner:
        raise HTTPException(status_code=400, detail="Thiếu thông tin người nhận.")

    pair_key = _make_pair_key(my_email, clean_partner)
    contact = db.execute(select(StudentContactDB).filter_by(pair_key=pair_key)).scalar_one_or_none()
    shared_group = _share_approved_study_group(my_email, clean_partner, db)
    if (not contact or contact.status not in ("accepted", "unfriended")) and not shared_group:
        raise HTTPException(status_code=403, detail="Hai bạn chưa kết nối hoặc không cùng lớp học tập.")

    rows = db.execute(
        select(StudentDirectMessageDB)
        .filter_by(pair_key=pair_key)
        .order_by(StudentDirectMessageDB.created_at.asc())
        .limit(limit)
    ).scalars().all()

    dirty = False
    for r in rows:
        if r.recipient_email.lower() == my_email and not r.is_read:
            r.is_read = True
            dirty = True
    if dirty:
        db.commit()

    return {"status": "success", "messages": [_serialize_dm(r) for r in rows]}


@router.post("/dm/{partner_email}/messages")
def send_student_dm_message(
    partner_email: str,
    req: DirectMessagePayload,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    clean_text = (req.text or "").strip()
    if not my_email or not clean_partner:
        raise HTTPException(status_code=400, detail="Thiếu thông tin người nhận.")
    if not clean_text and not req.attachment:
        raise HTTPException(status_code=400, detail="Nội dung tin nhắn không được để trống.")
    if _is_admin_like(clean_partner, req.partner_name or "", req.partner_title or ""):
        raise HTTPException(status_code=403, detail="Không hỗ trợ nhắn trực tiếp tới tài khoản Quản trị.")

    pair_key = _make_pair_key(my_email, clean_partner)
    contact = db.execute(select(StudentContactDB).filter_by(pair_key=pair_key)).scalar_one_or_none()
    shared_group = _share_approved_study_group(my_email, clean_partner, db)

    if not contact:
        if not shared_group:
            raise HTTPException(status_code=403, detail="Hãy gửi lời mời kết bạn hoặc tham gia cùng lớp học trước khi nhắn 1-1.")
        contact = StudentContactDB(
            id=f"sc-{uuid.uuid4().hex[:12]}",
            pair_key=pair_key,
            requester_email=my_email,
            requester_name=(req.sender_name or actor.get("name") or my_email.split("@")[0]).strip(),
            requester_title=(req.sender_title or "Sinh viên").strip(),
            requester_avatar_url=(req.sender_avatar_url or "").strip(),
            target_email=clean_partner,
            target_name=(req.partner_name or clean_partner.split("@")[0]).strip(),
            target_title=(req.partner_title or "Sinh viên").strip(),
            target_avatar_url=(req.partner_avatar_url or "").strip(),
            status="accepted",
        )
        db.add(contact)
    elif contact.status not in ("accepted", "unfriended"):
        if shared_group:
            contact.status = "accepted"
        else:
            raise HTTPException(status_code=403, detail="Lời mời kết bạn chưa được chấp nhận.")
    else:
        contact.updated_at = _utc_now()

    msg = StudentDirectMessageDB(
        id=f"sdmmsg-{uuid.uuid4().hex[:12]}",
        pair_key=pair_key,
        sender_email=my_email,
        sender_name=(req.sender_name or actor.get("name") or my_email.split("@")[0]).strip(),
        sender_title=(req.sender_title or "Sinh viên").strip(),
        sender_avatar_url=(req.sender_avatar_url or "").strip(),
        recipient_email=clean_partner,
        text=clean_text,
        attachment_json=json.dumps(req.attachment, ensure_ascii=False) if req.attachment else None,
        reply_to_json=json.dumps(req.reply_to, ensure_ascii=False) if req.reply_to else None,
        reactions_json="{}",
        is_pinned=False,
        is_edited=False,
        is_read=False,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    _emit_dm_realtime([my_email, clean_partner], actor_email=my_email, extra={"partnerEmail": my_email})
    return {"status": "success", "message": _serialize_dm(msg)}


@router.put("/dm/{partner_email}/messages/{message_id}")
def edit_student_dm_message(
    partner_email: str,
    message_id: str,
    req: DirectMessageEditPayload,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    pair_key = _make_pair_key(my_email, clean_partner)
    msg = db.execute(select(StudentDirectMessageDB).filter_by(id=message_id, pair_key=pair_key)).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn.")
    if msg.sender_email.lower() != my_email:
        raise HTTPException(status_code=403, detail="Bạn chỉ có thể sửa tin nhắn của chính mình.")
    clean_text = (req.text or "").strip()
    if not clean_text:
        raise HTTPException(status_code=400, detail="Nội dung tin nhắn không được để trống.")
    msg.text = clean_text
    msg.is_edited = True
    db.commit()
    db.refresh(msg)
    _emit_dm_realtime([my_email, clean_partner], actor_email=my_email)
    return {"status": "success", "message": _serialize_dm(msg)}


@router.post("/dm/{partner_email}/messages/{message_id}/pin")
def pin_student_dm_message(
    partner_email: str,
    message_id: str,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    pair_key = _make_pair_key(my_email, clean_partner)
    msg = db.execute(select(StudentDirectMessageDB).filter_by(id=message_id, pair_key=pair_key)).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn.")
    msg.is_pinned = not bool(msg.is_pinned)
    db.commit()
    _emit_dm_realtime([my_email, clean_partner], actor_email=my_email)
    return {"status": "success", "isPinned": bool(msg.is_pinned)}


@router.post("/dm/{partner_email}/messages/{message_id}/react")
def react_student_dm_message(
    partner_email: str,
    message_id: str,
    req: DirectMessageReactPayload,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    pair_key = _make_pair_key(my_email, clean_partner)
    msg = db.execute(select(StudentDirectMessageDB).filter_by(id=message_id, pair_key=pair_key)).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn.")
    emoji = (req.emoji or "").strip()
    if not emoji:
        raise HTTPException(status_code=400, detail="Thiếu biểu tượng cảm xúc.")
    reactions = _safe_json(msg.reactions_json, {}) or {}
    if not isinstance(reactions, dict):
        reactions = {}
    users = [str(u).strip().lower() for u in (reactions.get(emoji) or []) if str(u).strip()]
    if my_email in users:
        users = [u for u in users if u != my_email]
    else:
        users.append(my_email)
    if users:
        reactions[emoji] = users
    else:
        reactions.pop(emoji, None)
    msg.reactions_json = json.dumps(reactions, ensure_ascii=False)
    db.commit()
    _emit_dm_realtime([my_email, clean_partner], actor_email=my_email)
    return {"status": "success", "reactions": reactions}


@router.delete("/dm/{partner_email}/messages/{message_id}")
def delete_student_dm_message(
    partner_email: str,
    message_id: str,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    pair_key = _make_pair_key(my_email, clean_partner)
    msg = db.execute(select(StudentDirectMessageDB).filter_by(id=message_id, pair_key=pair_key)).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn.")
    if msg.sender_email.lower() != my_email:
        raise HTTPException(status_code=403, detail="Bạn chỉ có thể thu hồi tin nhắn của chính mình.")
    db.delete(msg)
    db.commit()
    _emit_dm_realtime([my_email, clean_partner], actor_email=my_email)
    return {"status": "success"}


@router.delete("/dm/{partner_email}/clear")
def clear_student_dm_history(
    partner_email: str,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    pair_key = _make_pair_key(my_email, clean_partner)
    msgs = db.execute(select(StudentDirectMessageDB).filter_by(pair_key=pair_key)).scalars().all()
    for m in msgs:
        db.delete(m)
    db.commit()
    _emit_dm_realtime([my_email, clean_partner], actor_email=my_email)
    return {"status": "cleared"}


@router.post("/upload")
def upload_student_chat_attachment(
    file: UploadFile = File(...),
    actor: Dict[str, str] = Depends(require_actor),
):
    """Lưu tệp/ảnh/ghi âm cho chat Kênh học tập & DM Sinh viên bên trong student-service."""
    if not (actor.get("email") or "").strip():
        raise HTTPException(status_code=401, detail="Yêu cầu đăng nhập.")
    raw_name = Path(file.filename or "attachment.bin").name
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_name).strip("._") or "attachment.bin"
    stored_name = f"{uuid.uuid4().hex[:10]}_{safe_stem[:80]}"

    _STUDENT_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    target_path = (_STUDENT_UPLOAD_DIR / stored_name).resolve()
    if _STUDENT_UPLOAD_DIR.resolve() not in target_path.parents:
        raise HTTPException(status_code=400, detail="Tên tệp không hợp lệ.")

    content = file.file.read(_MAX_UPLOAD_BYTES + 1)
    if len(content) > _MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Tệp vượt quá giới hạn 15MB.")
    target_path.write_bytes(content)

    return {
        "status": "success",
        "name": raw_name,
        "size": len(content),
        "contentType": file.content_type or "application/octet-stream",
        "fileUrl": f"/api/v1/student/social/uploads/{stored_name}",
    }


_MEDIA_TYPE_BY_EXT = {
    ".wav": "audio/wav",
    ".webm": "audio/webm",
    ".m4a": "audio/mp4",
    ".mp4": "video/mp4",
    ".ogg": "audio/ogg",
    ".mp3": "audio/mpeg",
    ".aac": "audio/aac",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".pdf": "application/pdf",
}


@router.get("/uploads/{stored_name}")
def download_student_chat_attachment(stored_name: str):
    clean_name = Path(stored_name).name
    if not clean_name or clean_name != stored_name:
        raise HTTPException(status_code=400, detail="Đường dẫn tệp không hợp lệ.")
    target_path = (_STUDENT_UPLOAD_DIR / clean_name).resolve()
    if _STUDENT_UPLOAD_DIR.resolve() not in target_path.parents or not target_path.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy tệp.")
    ext = target_path.suffix.lower()
    media_type = _MEDIA_TYPE_BY_EXT.get(ext, "application/octet-stream")
    return FileResponse(path=str(target_path), filename=clean_name, media_type=media_type)
