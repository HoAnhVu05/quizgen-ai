# -*- coding: utf-8 -*-
"""
Parallel Chunked Upload Router (`chunk_upload.py`).

Cắt tệp giáo trình lớn (>= 2 MB) thành từng mảnh 2 MB để Frontend đẩy song song nhiều luồng
qua Cloudflare Tunnel -> API Gateway -> Document Service, tránh nghẽn TCP 1 luồng và timeout proxy,
rồi ghép tuần tự trên đĩa (0 buffer lớn trên RAM) và đẩy qua cùng luồng `_finalize_upload_from_disk_sync`.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import os
import re
import shutil
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field

try:
    from ..auth import get_current_user_id, get_optional_user_info
except ImportError:  # pragma: no cover
    from auth import get_current_user_id, get_optional_user_info

logger = logging.getLogger("document-service.chunk_upload")

router = APIRouter(tags=["Document Chunk Upload"])

DEFAULT_CHUNK_SIZE = 512 * 1024  # 512 KB / mảnh
MAX_CHUNKS_ALLOWED = 512
CHUNK_SESSION_TTL_SECONDS = 1800
_UPLOAD_ID_RE = re.compile(r"^chk-[a-f0-9]{16}$")
_ALLOWED_EXTS = {"pdf", "docx", "txt"}

_deps: Dict[str, Any] = {}


def bind_upload_handlers(
    *,
    tmp_upload_dir: Path,
    precheck_upload_sync: Callable[..., Dict[str, Any]],
    create_temp_upload_file: Callable[[str], Any],
    finalize_upload_from_disk_sync: Callable[..., Dict[str, Any]],
    build_accepted_payload: Callable[[Dict[str, Any], str, str], Dict[str, Any]],
    process_document_pipeline: Callable[..., Any],
    cache_client: Any,
) -> None:
    """Nạp các hàm lõi từ `main.py` để tránh lặp logic và tránh import vòng."""
    _deps["tmp_upload_dir"] = tmp_upload_dir
    _deps["precheck_upload_sync"] = precheck_upload_sync
    _deps["create_temp_upload_file"] = create_temp_upload_file
    _deps["finalize_upload_from_disk_sync"] = finalize_upload_from_disk_sync
    _deps["build_accepted_payload"] = build_accepted_payload
    _deps["process_document_pipeline"] = process_document_pipeline
    _deps["cache"] = cache_client


class ChunkInitRequest(BaseModel):
    filename: str = Field(..., min_length=1, max_length=255)
    total_size: int = Field(..., gt=0)
    scan_language: str = Field(default="auto", max_length=20)
    parent_document_id: Optional[str] = Field(default=None, max_length=120)
    version_note: Optional[str] = Field(default=None, max_length=500)


def _require_deps() -> Dict[str, Any]:
    if "tmp_upload_dir" not in _deps:
        raise HTTPException(status_code=503, detail="Dịch vụ chunk upload chưa sẵn sàng.")
    return _deps


def _sessions_root(tmp_dir: Path) -> Path:
    root = tmp_dir / "chunk_sessions"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _cleanup_stale_sessions_sync(root: Path, now_ts: float) -> None:
    try:
        for entry in root.iterdir():
            if not entry.is_dir() or not entry.name.startswith("chk-"):
                continue
            try:
                mtime = entry.stat().st_mtime
                if (now_ts - mtime) > CHUNK_SESSION_TTL_SECONDS:
                    shutil.rmtree(entry, ignore_errors=True)
            except OSError as exc:
                logger.debug("Skipped stale chunk entry %s: %s", entry, exc)
    except OSError as exc:
        logger.warning("Failed to scan chunk sessions dir %s: %s", root, exc)


def _resolve_session_dir(tmp_dir: Path, upload_id: str, user_id: str) -> tuple[Path, Dict[str, Any]]:
    clean_id = (upload_id or "").strip()
    if not _UPLOAD_ID_RE.match(clean_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Mã phiên tải tệp không hợp lệ.")
    sess_dir = _sessions_root(tmp_dir) / clean_id
    meta_path = sess_dir / "meta.json"
    if not meta_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Phiên tải tệp đã hết hạn hoặc không tồn tại.")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Lỗi đọc siêu dữ liệu phiên tải tệp.") from exc
    if str(meta.get("user_id") or "") != str(user_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bạn không có quyền thao tác trên phiên tải tệp này.")
    return sess_dir, meta


def _write_meta_sync(sess_dir: Path, meta: Dict[str, Any]) -> None:
    sess_dir.mkdir(parents=True, exist_ok=True)
    tmp_meta = sess_dir / "meta.json.tmp"
    tmp_meta.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    os.replace(str(tmp_meta), str(sess_dir / "meta.json"))


def _assemble_chunks_sync(
    sess_dir: Path,
    meta: Dict[str, Any],
    create_temp_fn: Callable[[str], Any],
) -> tuple[Path, int, str]:
    total_chunks = int(meta["total_chunks"])
    expected_size = int(meta["total_size"])
    max_bytes = int(meta["max_bytes"])
    ext = str(meta["ext"])

    part_paths = []
    for idx in range(total_chunks):
        p = sess_dir / f"part_{idx:05d}.part"
        if not p.exists():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Thiếu mảnh dữ liệu #{idx + 1}/{total_chunks}. Vui lòng tải lại.",
            )
        part_paths.append(p)

    tmp_file = create_temp_fn(ext)
    tmp_path = Path(tmp_file.name)
    hasher = hashlib.sha256()
    total_bytes = 0
    buf_size = 1024 * 1024

    try:
        try:
            for p in part_paths:
                with open(p, "rb") as rf:
                    while True:
                        blk = rf.read(buf_size)
                        if not blk:
                            break
                        total_bytes += len(blk)
                        if total_bytes > max_bytes or total_bytes > expected_size:
                            raise HTTPException(
                                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                                detail="Kích thước tệp sau khi ghép vượt quá hạn mức cho phép.",
                            )
                        hasher.update(blk)
                        tmp_file.write(blk)
            tmp_file.flush()
        finally:
            tmp_file.close()
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError as exc:
                logger.warning("Failed to unlink temp file %s: %s", tmp_path, exc)
        raise

    if total_bytes != expected_size:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError as exc:
                logger.warning("Failed to unlink mismatched temp file %s: %s", tmp_path, exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Kích thước tệp ghép ({total_bytes} bytes) không khớp kích thước ban đầu ({expected_size} bytes).",
        )
    return tmp_path, total_bytes, hasher.hexdigest()


@router.post("/upload/chunk/init")
@router.post("/documents/upload/chunk/init")
async def init_chunk_upload(
    payload: ChunkInitRequest,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
):
    deps = _require_deps()
    filename = Path(payload.filename).name
    if not filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tên tệp không hợp lệ.")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "doc":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Định dạng Word cũ '.doc' không còn được hỗ trợ trực tiếp. Vui lòng mở tệp bằng Microsoft Word / Google Docs và lưu lại (Save As) sang '.docx' rồi tải lên.",
        )
    if ext not in _ALLOWED_EXTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Định dạng tệp '.{ext}' không được hỗ trợ. Hệ thống chỉ hỗ trợ tệp giáo trình chuẩn: PDF (.pdf), Word (.docx) và Văn bản thuần (.txt).",
        )

    claimed_role = ((user_info or {}).get("role") or "").strip().lower()
    caller_email = ((user_info or {}).get("email") or "").strip().lower() or None
    if payload.parent_document_id:
        pre = await asyncio.to_thread(
            deps["precheck_upload_sync"],
            user_id,
            claimed_role,
            caller_email,
            payload.parent_document_id,
        )
    else:
        pre = await asyncio.to_thread(
            deps["precheck_upload_sync"],
            user_id,
            claimed_role,
            caller_email,
        )
    plan_tier = pre["plan_tier"]
    max_upload_mb = int(pre["max_upload_mb"])
    max_bytes = max_upload_mb * 1024 * 1024

    if payload.total_size > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Kích thước tệp vượt quá hạn mức tải lên của gói {plan_tier} ({max_upload_mb} MB).",
        )

    chunk_size = DEFAULT_CHUNK_SIZE
    total_chunks = max(1, math.ceil(payload.total_size / chunk_size))
    if total_chunks > MAX_CHUNKS_ALLOWED:
        chunk_size = max(DEFAULT_CHUNK_SIZE, math.ceil(payload.total_size / MAX_CHUNKS_ALLOWED))
        total_chunks = max(1, math.ceil(payload.total_size / chunk_size))

    root = _sessions_root(deps["tmp_upload_dir"])
    await asyncio.to_thread(_cleanup_stale_sessions_sync, root, time.time())

    upload_id = f"chk-{uuid4().hex[:16]}"
    sess_dir = root / upload_id
    meta = {
        "upload_id": upload_id,
        "user_id": user_id,
        "real_role": pre["real_role"],
        "caller_email": caller_email,
        "filename": filename,
        "ext": ext,
        "total_size": int(payload.total_size),
        "chunk_size": int(chunk_size),
        "total_chunks": int(total_chunks),
        "max_bytes": int(max_bytes),
        "max_pdf_pages": int(pre["max_pdf_pages"]),
        "scan_language": payload.scan_language,
        "parent_document_id": payload.parent_document_id,
        "version_note": payload.version_note,
        "created_at": time.time(),
    }
    await asyncio.to_thread(_write_meta_sync, sess_dir, meta)
    return {
        "uploadId": upload_id,
        "chunkSize": chunk_size,
        "totalChunks": total_chunks,
    }


@router.post("/upload/chunk/{upload_id}/complete", status_code=status.HTTP_202_ACCEPTED)
@router.post("/documents/upload/chunk/{upload_id}/complete", status_code=status.HTTP_202_ACCEPTED)
async def complete_chunk_upload(
    upload_id: str,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
):
    deps = _require_deps()
    sess_dir, meta = await asyncio.to_thread(_resolve_session_dir, deps["tmp_upload_dir"], upload_id, user_id)
    tmp_path: Optional[Path] = None
    cleanup_session = False
    try:
        tmp_path, total_bytes, file_hash = await asyncio.to_thread(_assemble_chunks_sync, sess_dir, meta, deps["create_temp_upload_file"])
        fin = await asyncio.to_thread(
            deps["finalize_upload_from_disk_sync"], tmp_path, total_bytes, file_hash,
            str(meta["filename"]), str(meta["ext"]), int(meta["max_bytes"]), int(meta["max_pdf_pages"]),
            user_id, str(meta["real_role"]), meta.get("caller_email"), str(meta.get("scan_language") or "auto"),
            meta.get("parent_document_id"), meta.get("version_note"),
        )
        cleanup_session = True
    except HTTPException as exc:
        cleanup_session = exc.status_code in (413, 422)
        raise
    finally:
        if cleanup_session:
            await asyncio.to_thread(shutil.rmtree, sess_dir, True)
        if tmp_path is not None and tmp_path.exists():
            try:
                await asyncio.to_thread(tmp_path.unlink)
            except OSError as exc:
                logger.warning("Failed to remove assembled temp file %s: %s", tmp_path, exc)

    if fin.get("duplicate_response") is not None:
        return fin["duplicate_response"]

    doc_id = fin["doc_id"]
    new_run_id = fin["new_run_id"]
    cache_client = deps["cache"]
    cache_client.set_upload_progress(doc_id, progress=15, status="screening", stage="queued_screening", run_id=new_run_id)

    background_tasks.add_task(
        deps["process_document_pipeline"],
        document_id=doc_id,
        file_path=fin["storage_file"],
        filename=str(meta["filename"]),
        ext=str(meta["ext"]),
        user_id=user_id,
        skip_screening=False,
        scan_language=fin["clean_scan_lang"],
        user_role=str(meta["real_role"]),
        user_email=meta.get("caller_email"),
        cancel_check=lambda d_id=doc_id, r_id=new_run_id: cache_client.is_run_stale_or_cancelled(d_id, r_id),
        run_id=new_run_id,
    )
    return deps["build_accepted_payload"](fin, str(meta["filename"]), user_id)


@router.post("/upload/chunk/{upload_id}/{chunk_index}")
@router.post("/documents/upload/chunk/{upload_id}/{chunk_index}")
async def upload_chunk_part(
    upload_id: str,
    chunk_index: int,
    file: UploadFile = File(...),
    user_id: str = Depends(get_current_user_id),
):
    deps = _require_deps()
    sess_dir, meta = await asyncio.to_thread(_resolve_session_dir, deps["tmp_upload_dir"], upload_id, user_id)
    total_chunks = int(meta["total_chunks"])
    chunk_size = int(meta["chunk_size"])
    if chunk_index < 0 or chunk_index >= total_chunks:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Chỉ số mảnh dữ liệu không hợp lệ.")

    part_tmp = sess_dir / f"part_{chunk_index:05d}.{uuid4().hex[:6]}.tmp"
    part_final = sess_dir / f"part_{chunk_index:05d}.part"
    received = 0
    max_part_bytes = chunk_size + 65536

    try:
        wf = await asyncio.to_thread(open, part_tmp, "wb")
        try:
            while True:
                piece = await file.read(512 * 1024)
                if not piece:
                    break
                received += len(piece)
                if received > max_part_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail="Mảnh dữ liệu vượt quá kích thước quy định.",
                    )
                await asyncio.to_thread(wf.write, piece)
            await asyncio.to_thread(wf.flush)
        finally:
            await asyncio.to_thread(wf.close)
        await asyncio.to_thread(os.replace, str(part_tmp), str(part_final))
    except Exception:
        if part_tmp.exists():
            try:
                await asyncio.to_thread(part_tmp.unlink)
            except OSError as exc:
                logger.warning("Failed to remove partial chunk %s: %s", part_tmp, exc)
        raise

    return {"status": "ok", "chunkIndex": chunk_index, "receivedBytes": received}


@router.delete("/upload/chunk/{upload_id}")
@router.delete("/documents/upload/chunk/{upload_id}")
async def abort_chunk_upload(
    upload_id: str,
    user_id: str = Depends(get_current_user_id),
):
    deps = _require_deps()
    clean_id = (upload_id or "").strip()
    if not _UPLOAD_ID_RE.match(clean_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Mã phiên tải tệp không hợp lệ.")
    sess_dir = _sessions_root(deps["tmp_upload_dir"]) / clean_id
    if not sess_dir.exists():
        return {"status": "ok", "cleaned": False}
    _, _ = await asyncio.to_thread(_resolve_session_dir, deps["tmp_upload_dir"], clean_id, user_id)
    await asyncio.to_thread(shutil.rmtree, sess_dir, True)
    return {"status": "ok", "cleaned": True}
