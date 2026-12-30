# -*- coding: utf-8 -*-
"""Cloudflare R2 Direct Presigned Upload Router (Level 2 fast path).

When R2 env vars are absent, ``/upload/r2/init`` returns ``{"enabled": False}``
so clients seamlessly fall back to Level 1 chunked upload.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import mimetypes
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from uuid import uuid4

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field

try:
    from ..auth import get_current_user_id, get_optional_user_info
    from ..r2_presign import delete_r2_object, generate_presigned_url, is_r2_enabled
except ImportError:  # pragma: no cover
    from auth import get_current_user_id, get_optional_user_info
    from r2_presign import delete_r2_object, generate_presigned_url, is_r2_enabled

logger = logging.getLogger("document-service.r2_upload")

router = APIRouter(tags=["Document R2 Upload"])

R2_SESSION_TTL_SECONDS = 1800
R2_PUT_EXPIRES_SECONDS = 900
_UPLOAD_ID_RE = re.compile(r"^r2-[a-f0-9]{16}$")
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_ALLOWED_EXTS = {"pdf", "docx", "txt"}

_deps: Dict[str, Any] = {}


def bind_r2_upload_handlers(
    *,
    tmp_upload_dir: Path,
    precheck_upload_sync: Callable[..., Dict[str, Any]],
    create_temp_upload_file: Callable[[str], Any],
    finalize_upload_from_disk_sync: Callable[..., Dict[str, Any]],
    build_accepted_payload: Callable[[Dict[str, Any], str, str], Dict[str, Any]],
    process_document_pipeline: Callable[..., Any],
    cache_client: Any,
) -> None:
    """Inject shared upload/pipeline handlers from ``main.py``."""
    _deps["tmp_upload_dir"] = tmp_upload_dir
    _deps["precheck_upload_sync"] = precheck_upload_sync
    _deps["create_temp_upload_file"] = create_temp_upload_file
    _deps["finalize_upload_from_disk_sync"] = finalize_upload_from_disk_sync
    _deps["build_accepted_payload"] = build_accepted_payload
    _deps["process_document_pipeline"] = process_document_pipeline
    _deps["cache"] = cache_client


class R2InitRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    total_size: int = Field(..., gt=0)
    scan_language: str = Field(default="auto", max_length=20)
    parent_document_id: Optional[str] = Field(default=None, max_length=120)
    version_note: Optional[str] = Field(default=None, max_length=500)


class R2CompleteRequest(BaseModel):
    upload_id: str = Field(..., min_length=1, max_length=64)


def _require_deps() -> Dict[str, Any]:
    if "tmp_upload_dir" not in _deps:
        raise HTTPException(status_code=503, detail="Dịch vụ R2 upload chưa sẵn sàng.")
    return _deps


def _sessions_root(tmp_dir: Path) -> Path:
    root = tmp_dir / "r2_sessions"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _cleanup_stale_sessions_sync(root: Path, now_ts: float) -> None:
    try:
        for entry in root.glob("r2-*.json"):
            try:
                if (now_ts - entry.stat().st_mtime) > R2_SESSION_TTL_SECONDS:
                    entry.unlink(missing_ok=True)
            except OSError as exc:
                logger.debug("Skipped stale R2 session file %s: %s", entry, exc)
    except OSError as exc:
        logger.warning("Failed to scan R2 sessions dir %s: %s", root, exc)


def _sanitize_object_filename(raw_name: str, ext: str) -> str:
    base = Path(raw_name).name
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._") or f"document.{ext}"
    if not cleaned.lower().endswith(f".{ext}"):
        cleaned = f"{cleaned}.{ext}"
    return cleaned[:120]


def _resolve_session_sync(tmp_dir: Path, upload_id: str, user_id: str) -> tuple[Path, Dict[str, Any]]:
    clean_id = (upload_id or "").strip()
    if not _UPLOAD_ID_RE.match(clean_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Mã phiên R2 upload không hợp lệ.")
    sess_path = _sessions_root(tmp_dir) / f"{clean_id}.json"
    if not sess_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Phiên R2 upload đã hết hạn hoặc không tồn tại.")
    try:
        meta = json.loads(sess_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=500, detail="Lỗi đọc siêu dữ liệu phiên R2 upload.") from exc
    if str(meta.get("user_id") or "") != str(user_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bạn không có quyền hoàn tất phiên R2 upload này.")
    return sess_path, meta


def _write_session_sync(sess_path: Path, meta: Dict[str, Any]) -> None:
    sess_path.parent.mkdir(parents=True, exist_ok=True)
    sess_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


async def _stream_r2_to_disk(
    get_url: str,
    ext: str,
    max_bytes: int,
    create_temp_fn: Callable[[str], Any],
) -> tuple[Path, int, str]:
    tmp_file = create_temp_fn(ext)
    tmp_path = Path(tmp_file.name)
    hasher = hashlib.sha256()
    total_bytes = 0
    try:
        async with httpx.AsyncClient(timeout=180.0) as client:
            async with client.stream("GET", get_url) as resp:
                if resp.status_code != 200:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Không thể tải tệp tạm từ kho R2 (HTTP {resp.status_code}).",
                    )
                async for chunk in resp.aiter_bytes(chunk_size=1024 * 1024):
                    if not chunk:
                        continue
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise HTTPException(
                            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="Kích thước tệp vượt quá hạn mức cho phép.",
                        )
                    hasher.update(chunk)
                    await asyncio.to_thread(tmp_file.write, chunk)
        await asyncio.to_thread(tmp_file.flush)
    except Exception:
        try:
            await asyncio.to_thread(tmp_file.close)
        except OSError as exc:
            logger.debug("Temp file close error for %s: %s", tmp_path, exc)
        if tmp_path.exists():
            try:
                await asyncio.to_thread(tmp_path.unlink)
            except OSError as exc:
                logger.warning("Failed to unlink aborted R2 temp file %s: %s", tmp_path, exc)
        raise
    else:
        await asyncio.to_thread(tmp_file.close)
    return tmp_path, total_bytes, hasher.hexdigest()


@router.post("/upload/r2/init")
@router.post("/documents/upload/r2/init")
async def init_r2_upload(
    payload: R2InitRequest,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
):
    if not is_r2_enabled():
        return {"enabled": False}
    deps = _require_deps()
    filename = Path(payload.filename).name
    if not filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tên tệp không hợp lệ.")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "doc":
        raise HTTPException(status_code=400, detail="Định dạng Word cũ '.doc' không được hỗ trợ. Vui lòng lưu lại sang '.docx'.")
    if ext not in _ALLOWED_EXTS:
        raise HTTPException(status_code=400, detail=f"Định dạng tệp '.{ext}' không được hỗ trợ (chỉ PDF, DOCX, TXT).")

    claimed_role = ((user_info or {}).get("role") or "").strip().lower()
    caller_email = ((user_info or {}).get("email") or "").strip().lower() or None
    pre = await asyncio.to_thread(
        deps["precheck_upload_sync"], user_id, claimed_role, caller_email, payload.parent_document_id
    ) if payload.parent_document_id else await asyncio.to_thread(
        deps["precheck_upload_sync"], user_id, claimed_role, caller_email
    )
    max_upload_mb = int(pre["max_upload_mb"])
    max_bytes = max_upload_mb * 1024 * 1024
    if payload.total_size > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Kích thước tệp vượt quá hạn mức tải lên của gói {pre['plan_tier']} ({max_upload_mb} MB).",
        )

    root = _sessions_root(deps["tmp_upload_dir"])
    await asyncio.to_thread(_cleanup_stale_sessions_sync, root, time.time())
    upload_id = f"r2-{uuid4().hex[:16]}"
    safe_name = _sanitize_object_filename(filename, ext)
    object_key = f"uploads/{upload_id}/{safe_name}"
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    put_url = generate_presigned_url("PUT", object_key, expires_in=R2_PUT_EXPIRES_SECONDS)
    meta = {
        "upload_id": upload_id,
        "object_key": object_key,
        "user_id": user_id,
        "real_role": pre["real_role"],
        "caller_email": caller_email,
        "filename": filename,
        "ext": ext,
        "total_size": int(payload.total_size),
        "max_bytes": int(max_bytes),
        "max_pdf_pages": int(pre["max_pdf_pages"]),
        "scan_language": payload.scan_language,
        "parent_document_id": payload.parent_document_id,
        "version_note": payload.version_note,
        "created_at": time.time(),
    }
    await asyncio.to_thread(_write_session_sync, root / f"{upload_id}.json", meta)
    return {
        "enabled": True,
        "upload_id": upload_id,
        "put_url": put_url,
        "content_type": content_type,
        "expires_in": R2_PUT_EXPIRES_SECONDS,
    }


@router.post("/upload/r2/complete", status_code=status.HTTP_202_ACCEPTED)
@router.post("/documents/upload/r2/complete", status_code=status.HTTP_202_ACCEPTED)
async def complete_r2_upload(
    payload: R2CompleteRequest,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
):
    deps = _require_deps()
    sess_path, meta = await asyncio.to_thread(_resolve_session_sync, deps["tmp_upload_dir"], payload.upload_id, user_id)
    object_key = str(meta["object_key"])
    tmp_path: Optional[Path] = None
    cleanup_session = False
    try:
        get_url = generate_presigned_url("GET", object_key, expires_in=600)
        tmp_path, total_bytes, file_hash = await _stream_r2_to_disk(
            get_url, str(meta["ext"]), int(meta["max_bytes"]), deps["create_temp_upload_file"]
        )
        fin = await asyncio.to_thread(
            deps["finalize_upload_from_disk_sync"],
            tmp_path, total_bytes, file_hash, str(meta["filename"]), str(meta["ext"]),
            int(meta["max_bytes"]), int(meta["max_pdf_pages"]), user_id, str(meta["real_role"]),
            meta.get("caller_email"), str(meta.get("scan_language") or "auto"),
            meta.get("parent_document_id"), meta.get("version_note"),
        )
        cleanup_session = True
    except HTTPException as exc:
        cleanup_session = exc.status_code in (413, 422)
        raise
    finally:
        if cleanup_session:
            try:
                sess_path.unlink(missing_ok=True)
            except OSError as exc:
                logger.debug("Failed removing R2 session file %s: %s", sess_path, exc)
            await delete_r2_object(object_key)
        if tmp_path is not None and tmp_path.exists():
            try:
                await asyncio.to_thread(tmp_path.unlink)
            except OSError as exc:
                logger.warning("Failed removing R2 temp file %s: %s", tmp_path, exc)

    if fin.get("duplicate_response") is not None:
        return fin["duplicate_response"]
    doc_id = fin["doc_id"]
    new_run_id = fin["new_run_id"]
    cache_client = deps["cache"]
    cache_client.set_upload_progress(doc_id, progress=15, status="screening", stage="queued_screening", run_id=new_run_id)
    background_tasks.add_task(
        deps["process_document_pipeline"],
        document_id=doc_id, file_path=fin["storage_file"], filename=str(meta["filename"]),
        ext=str(meta["ext"]), user_id=user_id, skip_screening=False,
        scan_language=fin["clean_scan_lang"], user_role=str(meta["real_role"]),
        user_email=meta.get("caller_email"),
        cancel_check=lambda d_id=doc_id, r_id=new_run_id: cache_client.is_run_stale_or_cancelled(d_id, r_id),
        run_id=new_run_id,
    )
    return deps["build_accepted_payload"](fin, str(meta["filename"]), user_id)
