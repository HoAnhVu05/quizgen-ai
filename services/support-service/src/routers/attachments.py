# -*- coding: utf-8 -*-
"""Ticket attachment upload and download endpoints for support-service."""

from __future__ import annotations

import asyncio
import mimetypes
import os
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional
from urllib.parse import quote as _url_quote
from urllib.parse import unquote as _url_unquote

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import ATTACHMENTS_DIR, _is_ticket_owner_or_admin, get_current_user_context
from ..models import SupportAttachment, SupportTicket, utc_now
from ..schemas import AttachmentResponse

router = APIRouter()

_MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB
_ALLOWED_ATTACHMENT_EXTS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".txt", ".zip", ".mp3", ".wav", ".ogg", ".m4a", ".webm",
}
_BLOCKED_ATTACHMENT_MIMES = {
    "text/html", "application/xhtml+xml", "image/svg+xml",
    "application/javascript", "text/javascript", "application/x-msdownload", "application/x-sh",
}


def _write_bytes_sync(path: str, data: bytes) -> None:
    with open(path, "wb") as f:
        f.write(data)


def _sanitize_upload_filename(raw_name: str) -> str:
    """Chuẩn hóa tên tệp tải lên về ký tự ASCII an toàn để URL ảnh không bị lỗi."""
    base = os.path.basename(raw_name or "attachment").strip()
    stem, ext = os.path.splitext(base)
    norm_stem = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii")
    clean_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", norm_stem).strip("._-") or "attachment"
    clean_ext = re.sub(r"[^A-Za-z0-9.]+", "", ext.lower())[:12]
    return f"{clean_stem[:80]}{clean_ext}"


@router.post("/tickets/{ticket_id}/attachments", response_model=List[AttachmentResponse])
async def upload_ticket_attachments(
    ticket_id: str,
    files: List[UploadFile] = File(...),
    message_id: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context),
):
    ticket = db.query(SupportTicket).filter(
        or_(SupportTicket.id == ticket_id, SupportTicket.ticket_code == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket không tồn tại.")
    if not _is_ticket_owner_or_admin(ticket, user):
        raise HTTPException(status_code=403, detail="Bạn không có quyền tải tệp đính kèm lên phiếu hỗ trợ này.")
    if ticket.status in ("CLOSED", "CANCELLED"):
        raise HTTPException(status_code=400, detail="Ticket đã đóng, không thể tải thêm tệp đính kèm.")

    saved_attachments = []
    now = utc_now()
    for file in files:
        safe_name = _sanitize_upload_filename(file.filename or "attachment")
        ext = os.path.splitext(safe_name)[1].lower()
        mime = (file.content_type or "application/octet-stream").strip().lower()
        if ext not in _ALLOWED_ATTACHMENT_EXTS or mime in _BLOCKED_ATTACHMENT_MIMES:
            raise HTTPException(status_code=400, detail=f"Định dạng tệp '{ext or mime}' không được phép tải lên.")

        chunks: List[bytes] = []
        total_read = 0
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            total_read += len(chunk)
            if total_read > _MAX_ATTACHMENT_BYTES:
                raise HTTPException(status_code=413, detail="Dung lượng tệp đính kèm vượt quá giới hạn 10 MB.")
            chunks.append(chunk)
        content = b"".join(chunks)

        unique_file_name = f"{int(datetime.now(timezone.utc).timestamp()*1000)}_{uuid.uuid4().hex[:6]}_{safe_name}"
        target_path = os.path.join(ATTACHMENTS_DIR, unique_file_name)
        await asyncio.to_thread(_write_bytes_sync, target_path, content)

        att = SupportAttachment(
            ticket_id=ticket.id,
            message_id=message_id,
            file_name=unique_file_name,
            file_size_bytes=total_read,
            mime_type=mime,
            file_path=target_path,
            created_at=now,
        )
        db.add(att)
        db.flush()

        att_res = AttachmentResponse.model_validate(att)
        att_res.file_url = f"/api/v1/support/attachments/{_url_quote(unique_file_name, safe='')}"
        saved_attachments.append(att_res)

    ticket.updated_at = now
    db.commit()
    return saved_attachments


@router.get("/attachments/{file_name}")
def get_attachment_file(
    file_name: str,
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context),
):
    decoded_name = _url_unquote(file_name or "").strip()
    if (
        not decoded_name
        or "/" in decoded_name
        or "\\" in decoded_name
        or ".." in decoded_name
        or any(ord(ch) < 32 for ch in decoded_name)
    ):
        raise HTTPException(status_code=400, detail="Tên tệp đính kèm không hợp lệ.")
    safe_name = os.path.basename(decoded_name)
    if not safe_name or safe_name in {".", ".."}:
        raise HTTPException(status_code=400, detail="Tên tệp đính kèm không hợp lệ.")

    att_row = db.query(SupportAttachment).filter(SupportAttachment.file_name == safe_name).first()
    if att_row:
        ticket = db.query(SupportTicket).filter(SupportTicket.id == att_row.ticket_id).first()
        if ticket and not _is_ticket_owner_or_admin(ticket, user):
            raise HTTPException(status_code=403, detail="Bạn không có quyền truy cập tệp đính kèm của phiếu khác.")
    elif not (user["role"] in ["ADMIN", "SUPER_ADMIN"] or user["email"].lower() == "quizgen.ai.team@gmail.com"):
        raise HTTPException(status_code=403, detail="Bạn không có quyền truy cập tệp đính kèm này.")

    base_dir = os.path.realpath(ATTACHMENTS_DIR)
    if not os.path.isdir(base_dir):
        raise HTTPException(status_code=404, detail="Tệp đính kèm không tồn tại.")
    existing_files = {
        entry: entry
        for entry in os.listdir(base_dir)
        if os.path.isfile(os.path.join(base_dir, entry))
    }
    matched_entry = existing_files.get(safe_name)
    if not matched_entry:
        raise HTTPException(status_code=404, detail="Tệp đính kèm không tồn tại.")
    target_path = os.path.realpath(os.path.join(base_dir, matched_entry))
    mime_type, _ = mimetypes.guess_type(target_path)
    ext = os.path.splitext(safe_name)[1].lower()
    disp = "attachment" if ext in {".html", ".htm", ".svg", ".xhtml", ".xml", ".js", ".mjs"} else "inline"
    return FileResponse(
        target_path,
        media_type=mime_type or "application/octet-stream",
        content_disposition_type=disp,
        headers={"X-Content-Type-Options": "nosniff"},
    )
