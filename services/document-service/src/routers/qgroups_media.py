# -*- coding: utf-8 -*-
"""Q-Group attachment upload and download routes."""
from __future__ import annotations
import asyncio, logging, os, re, shutil, time, uuid
from pathlib import Path
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from ..auth import get_optional_user_id, require_authenticated_user
from ..storage_helpers import FORUM_ATTACHMENTS_DIR, QGROUP_ATTACHMENTS_DIR, _format_file_size, _resolve_safe_attachment, load_server_qgroups
from .qgroups_helpers import (_qg_mod, MAX_CHAT_ATTACHMENT_BYTES, _VIDEO_MIN_COMPRESS_BYTES, _caller_ctx, _find_group, _get_video_compress_sem, _is_group_member, _maybe_compress_video, _write_upload_chunk_sync)
logger = logging.getLogger("document-service")
router = APIRouter()

@router.post("/documents/qgroups/upload-attachment")
@router.post("/qgroups/upload-attachment")
async def upload_qgroup_attachment(
    file: UploadFile = File(...),
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    _caller_ctx(user_info)
    orig_name = file.filename or "file"
    safe_base = "".join(c if (c.isalnum() or c in "._-") else "_" for c in orig_name)
    safe_base = re.sub(r'_+', '_', safe_base).strip('._')
    if not safe_base:
        safe_base = "attachment"
    disk_name = f"{uuid.uuid4().hex[:8]}_{safe_base}"
    disk_path = QGROUP_ATTACHMENTS_DIR / disk_name

    size_bytes = 0
    try:
        def _open_wb():
            return disk_path.open("wb")

        fh = await asyncio.to_thread(_open_wb)
        try:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size_bytes += len(chunk)
                if size_bytes > MAX_CHAT_ATTACHMENT_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Dung lượng tệp vượt quá giới hạn tối đa 25MB ({size_bytes / (1024*1024):.1f} MB).",
                    )
                await asyncio.to_thread(_write_upload_chunk_sync, fh, chunk)
        finally:
            await asyncio.to_thread(fh.close)

        content_type = file.content_type or "application/octet-stream"
        is_image = content_type.startswith("image/")
        is_video = content_type.startswith("video/")
        is_audio = content_type.startswith("audio/")

        if is_video:
            disk_path, disk_name, orig_name, content_type, size_bytes = await _maybe_compress_video(
                disk_path, disk_name, orig_name, content_type, size_bytes
            )

        formatted_size = (
            f"{size_bytes / (1024 * 1024):.1f} MB"
            if size_bytes > 1024 * 1024
            else f"{max(1, round(size_bytes / 1024))} KB"
        )
        att_type = "image" if is_image else "video" if is_video else "audio" if is_audio else "file"

        file_url = f"/api/v1/documents/qgroups/attachments/{disk_name}"
        return {
            "status": "success",
            "fileUrl": file_url,
            "name": orig_name,
            "size": formatted_size,
            "type": att_type,
            "fileType": content_type,
        }
    except HTTPException:
        if disk_path.exists():
            await asyncio.to_thread(disk_path.unlink, missing_ok=True)
        raise
    except Exception as e:
        if disk_path.exists():
            await asyncio.to_thread(disk_path.unlink, missing_ok=True)
        logger.error(f"Error uploading qgroup attachment: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/documents/qgroups/attachments/{filename}")
@router.get("/qgroups/attachments/{filename}")
async def get_qgroup_attachment(filename: str, download: bool = False):
    import urllib.parse
    unquoted_name = urllib.parse.unquote(filename)
    file_path = _resolve_safe_attachment([QGROUP_ATTACHMENTS_DIR, FORUM_ATTACHMENTS_DIR], filename)

    orig_name = unquoted_name.split("_", 1)[1] if "_" in unquoted_name else unquoted_name
    import mimetypes
    content_type, _ = mimetypes.guess_type(orig_name)

    # Audio/Video explicit MIME types override
    AUDIO_EXT_MAP = {
        ".webm": "audio/webm",
        ".weba": "audio/webm",
        ".ogg": "audio/ogg",
        ".wav": "audio/wav",
        ".mp3": "audio/mpeg",
        ".m4a": "audio/aac",
        ".aac": "audio/aac",
        ".mp4": "video/mp4",
        ".mov": "video/quicktime",
        ".mkv": "video/x-matroska",
    }
    ext = file_path.suffix.lower()
    if ext in AUDIO_EXT_MAP:
        content_type = AUDIO_EXT_MAP[ext]
    elif not content_type:
        content_type = "application/octet-stream"

    # Prevent Stored XSS via inline active content (HTML/SVG/JS)
    UNSAFE_INLINE_EXTS = {".html", ".htm", ".svg", ".xhtml", ".xml", ".js", ".mjs"}
    disp_type = "attachment" if (download or ext in UNSAFE_INLINE_EXTS) else "inline"
    encoded_filename = urllib.parse.quote(orig_name)
    ascii_filename = orig_name.encode("ascii", "ignore").decode("ascii").strip() or "attachment"
    headers = {
        "Content-Disposition": f"{disp_type}; filename=\"{ascii_filename}\"; filename*=UTF-8''{encoded_filename}",
        "Accept-Ranges": "bytes",
        "X-Content-Type-Options": "nosniff",
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Expose-Headers": "Content-Range, Content-Length, Accept-Ranges",
    }
    return FileResponse(file_path, media_type=content_type, headers=headers)
