# -*- coding: utf-8 -*-
"""Document upload, progress polling, and pipeline retry routes."""

from __future__ import annotations

import asyncio
import hashlib
import html
import json
import logging
import os
import re
import shutil
import sys
import time
import unicodedata
import urllib.parse
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional
from uuid import uuid4

import httpx
from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from ..auth import get_current_user_id, get_optional_user_id, get_optional_user_info
from ..database import SessionLocal, get_db
from ..doc_common import (
    _assert_doc_read_permission,
    _assert_doc_write_permission,
    _extract_caller_identity,
    _is_doc_owner_or_staff,
    _rag_internal_headers,
    _require_admin,
    _resolve_document_physical_path,
    get_user_plan_tier,
)
from ..doc_progress_helpers import (
    _assign_new_run_id,
    _latest_worker_job_map,
    _lazy_cleanup_stale_ocr_waits,
    _mark_doc_error,
    _parse_ocr_meta,
    _serialize_worker_fields,
    _update_doc_progress,
)
from ..models import (
    BlockedDocumentHashDB,
    DocumentAbuseLogDB,
    DocumentChapterDB,
    DocumentChunkDB,
    DocumentDB,
    DocumentReportDB,
    WorkerNodeDB,
    WorkerTokenDB,
    WorkerUpgradeJobDB,
)
from ..storage_helpers import _format_file_size
from ..doc_upload_finalize import _build_upload_accepted_payload, _finalize_upload_from_disk_sync
from ..doc_upload_gate import _create_temp_upload_file, _precheck_upload_sync
from ..policy_config import get_tier_policy

logger = logging.getLogger("document-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    scan_language: str = Form("auto"),
    parent_document_id: Optional[str] = Form(None),
    version_note: Optional[str] = Form(None),
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
):
    """
    Tiếp nhận tệp giáo trình PDF/DOCX/TXT với hàng rào chống tấn công tài nguyên & lưới lọc sớm:
    1. Kiểm tra khóa TK, cooldown upload & rate limit theo cấu hình Admin từng gói (miễn trừ Trưởng bộ môn & Admin)
    2. Stream trực tiếp từng khối 1MB xuống tệp tạm trên đĩa (không đệm 2x RAM) kèm băm SHA-256 gia tăng
    3. Kiểm tra cấu trúc Tầng 0 trên đĩa: Magic byte, ZIP-bomb DOCX, PDF khóa mật khẩu, DoS theo max_pdf_pages Admin
    4. Đối chiếu trùng lặp trên CẢ thư viện cá nhân và thư viện dùng chung + hỗ trợ Đời sách (parent_document_id)
    5. Đổi tên nguyên tử -> chạy quy trình 4 bước 1 lần duy nhất
    """
    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Tên tệp không hợp lệ.")

    filename = Path(file.filename).name
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext == "doc":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Định dạng Word cũ '.doc' không còn được hỗ trợ trực tiếp. Vui lòng mở tệp bằng Microsoft Word / Google Docs và lưu lại (Save As) sang '.docx' rồi tải lên.",
        )
    ALLOWED_EXTENSIONS = ["pdf", "docx", "txt"]
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Định dạng tệp '.{ext}' không được hỗ trợ. Hệ thống chỉ hỗ trợ tệp giáo trình chuẩn: PDF (.pdf), Word (.docx) và Văn bản thuần (.txt).",
        )

    claimed_role = ((user_info or {}).get("role") or "").strip().lower()
    caller_email = ((user_info or {}).get("email") or "").strip().lower() or None

    pre = await asyncio.to_thread(_precheck_upload_sync, user_id, claimed_role, caller_email, parent_document_id)
    plan_tier = pre["plan_tier"]
    real_role = pre["real_role"]
    max_upload_mb = pre["max_upload_mb"]
    max_pdf_pages = pre["max_pdf_pages"]

    max_bytes = max_upload_mb * 1024 * 1024
    raw_cl = request.headers.get("content-length")
    if raw_cl and raw_cl.isdigit() and int(raw_cl) > (max_bytes + 512 * 1024):
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Kích thước tệp vượt quá hạn mức tải lên của gói {plan_tier} ({max_upload_mb} MB).",
        )

    # Stream từng khối 1MB trực tiếp xuống tệp tạm trên đĩa (0MB buffer lớn trên RAM + non-blocking event loop)
    tmp_file = await asyncio.to_thread(_create_temp_upload_file, ext)
    tmp_path = Path(tmp_file.name)
    hasher = hashlib.sha256()
    total_bytes = 0
    chunk_size = 1024 * 1024

    try:
        try:
            while True:
                piece = await file.read(chunk_size)
                if not piece:
                    break
                total_bytes += len(piece)
                if total_bytes > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"Kích thước tệp vượt quá hạn mức tải lên của gói {plan_tier} ({max_upload_mb} MB).",
                    )
                hasher.update(piece)
                await asyncio.to_thread(tmp_file.write, piece)
            await asyncio.to_thread(tmp_file.flush)
        finally:
            await asyncio.to_thread(tmp_file.close)

        file_hash = hasher.hexdigest()
        fin = await asyncio.to_thread(
            _finalize_upload_from_disk_sync,
            tmp_path,
            total_bytes,
            file_hash,
            filename,
            ext,
            max_bytes,
            max_pdf_pages,
            user_id,
            real_role,
            caller_email,
            scan_language,
            parent_document_id,
            version_note,
        )
    finally:
        if tmp_path.exists():
            try:
                await asyncio.to_thread(tmp_path.unlink)
            except Exception:
                pass

    if fin.get("duplicate_response") is not None:
        return fin["duplicate_response"]

    doc_id = fin["doc_id"]
    storage_file_str = fin["storage_file"]
    new_run_id = fin["new_run_id"]
    clean_scan_lang = fin["clean_scan_lang"]
    _main().cache.set_upload_progress(doc_id, progress=15, status="screening", stage="queued_screening", run_id=new_run_id)

    background_tasks.add_task(
        _main().process_document_pipeline,
        document_id=doc_id,
        file_path=storage_file_str,
        filename=filename,
        ext=ext,
        user_id=user_id,
        skip_screening=False,
        scan_language=clean_scan_lang,
        user_role=real_role,
        user_email=caller_email,
        cancel_check=lambda d_id=doc_id, r_id=new_run_id: _main().cache.is_run_stale_or_cancelled(d_id, r_id),
        run_id=new_run_id,
    )

    return _build_upload_accepted_payload(fin, filename, user_id)




@router.get("/{document_id}/progress")
@router.get("/progress/{document_id}")
@router.get("/documents/{document_id}/progress", tags=["quanta_tool"])
def get_document_progress(
    document_id: str,
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy giáo trình.")
    from ..doc_common import _assert_doc_read_permission
    _assert_doc_read_permission(doc, user_info, require_auth_for_private_in_prod=True)
    latest_job = _latest_worker_job_map(db, [doc.id]).get(doc.id)
    w_fields = _serialize_worker_fields(doc, latest_job)
    if doc.status == "ready":
        return {
            "documentId": doc.id,
            "document_id": doc.id,
            "progress": 100,
            "status": "ready",
            "stage": "completed",
            "totalPages": doc.total_pages,
            "total_pages": doc.total_pages,
            "chaptersCount": doc.chapters_count,
            "chapters_count": doc.chapters_count,
            "errorMessage": None,
            "ocrMeta": _parse_ocr_meta(getattr(doc, "ocr_meta_json", None)),
        "similarMeta": (lambda r: json.loads(r) if isinstance(r, str) and r.strip().startswith("{") else None)(getattr(doc, "similar_meta_json", None)),
            **w_fields,
        }
    if doc.status in ("error", "cancelled"):
        return {
            "documentId": doc.id,
            "document_id": doc.id,
            "progress": 0,
            "status": doc.status,
            "stage": "canceled" if doc.status == "cancelled" else "error",
            "totalPages": doc.total_pages,
            "total_pages": doc.total_pages,
            "chaptersCount": doc.chapters_count,
            "chapters_count": doc.chapters_count,
            "errorMessage": doc.error_message,
            "error_message": doc.error_message,
            "ocrMeta": _parse_ocr_meta(getattr(doc, "ocr_meta_json", None)),
        "similarMeta": (lambda r: json.loads(r) if isinstance(r, str) and r.strip().startswith("{") else None)(getattr(doc, "similar_meta_json", None)),
        }
    if doc.status == "awaiting_lineage_confirm":
        from .lineage_dedup import parse_similar_meta
        return {
            "documentId": doc.id,
            "document_id": doc.id,
            "progress": 55,
            "status": "awaiting_lineage_confirm",
            "stage": "awaiting_lineage_confirm",
            "totalPages": doc.total_pages,
            "total_pages": doc.total_pages,
            "chaptersCount": doc.chapters_count,
            "chapters_count": doc.chapters_count,
            "errorMessage": None,
            "similarMeta": parse_similar_meta(getattr(doc, "similar_meta_json", None)),
            "ocrMeta": _parse_ocr_meta(getattr(doc, "ocr_meta_json", None)),
        }
    if doc.status == "awaiting_ocr_confirm":
        return {
            "documentId": doc.id,
            "document_id": doc.id,
            "progress": 18,
            "status": "awaiting_ocr_confirm",
            "stage": "awaiting_ocr_confirm",
            "totalPages": doc.total_pages,
            "total_pages": doc.total_pages,
            "chaptersCount": doc.chapters_count,
            "chapters_count": doc.chapters_count,
            "errorMessage": None,
            "ocrMeta": _parse_ocr_meta(getattr(doc, "ocr_meta_json", None)),
        "similarMeta": (lambda r: json.loads(r) if isinstance(r, str) and r.strip().startswith("{") else None)(getattr(doc, "similar_meta_json", None)),
        }
    if doc.status in ("quarantined", "appealing", "rejected_final"):
        return {
            "documentId": doc.id,
            "document_id": doc.id,
            "progress": int(doc.progress or 0),
            "status": doc.status,
            "stage": doc.status,
            "totalPages": doc.total_pages,
            "total_pages": doc.total_pages,
            "chaptersCount": doc.chapters_count,
            "chapters_count": doc.chapters_count,
            "errorMessage": doc.error_message,
            "error_message": doc.error_message,
            "ocrMeta": _parse_ocr_meta(getattr(doc, "ocr_meta_json", None)),
            "similarMeta": (lambda r: json.loads(r) if isinstance(r, str) and r.strip().startswith("{") else None)(getattr(doc, "similar_meta_json", None)),
            **w_fields,
        }
    cached = _main().cache.get_upload_progress(document_id)
    _active_sts = ("uploading", "screening", "extracting", "embedding")
    if cached and cached.get("status") != "error":
        c_run = str(cached.get("run_id") or "")
        d_run = str(getattr(doc, "active_run_id", "") or "")
        run_ok = (not c_run) or (not d_run) or (c_run == d_run)
        if run_ok:
            merged_prog = (
                max(int(doc.progress or 0), int(cached.get("progress") or 0))
                if str(doc.status or "").lower() in _active_sts
                and str(cached.get("status") or "").lower() in _active_sts
                else int(cached.get("progress") or doc.progress or 0)
            )
            return {
                **cached,
                "progress": merged_prog,
                "documentId": cached.get("document_id") or document_id,
                "totalPages": cached.get("total_pages") or doc.total_pages or 0,
                "chaptersCount": cached.get("chapters_count") or doc.chapters_count or 0,
                **w_fields,
            }
    return {
        "documentId": doc.id,
        "document_id": doc.id,
        "progress": doc.progress,
        "status": doc.status,
        "stage": "completed" if doc.progress == 100 else doc.status,
        "totalPages": doc.total_pages,
        "total_pages": doc.total_pages,
        "chaptersCount": doc.chapters_count,
        "chapters_count": doc.chapters_count,
        "errorMessage": doc.error_message
    }




@router.post("/documents/{document_id}/retry")
@router.post("/documents/retry/{document_id}")
def retry_document_pipeline(
    document_id: str,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    with _main()._ocr_confirm_lock:
        doc = db.query(DocumentDB).filter_by(id=document_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Không tìm thấy giáo trình.")

        _assert_doc_write_permission(doc, user_info, fallback_user_id=user_id, action_label="chạy lại")

        if doc.status in ("quarantined", "appealing", "rejected_final"):
            raise HTTPException(status_code=400, detail="Tài liệu đang bị cách ly hoặc chưa qua kiểm duyệt quy chuẩn, không thể chạy lại tự động — vui lòng dùng luồng Khiếu nại/Duyệt Admin.")
        if doc.status not in ("error", "cancelled"):
            raise HTTPException(status_code=409, detail=f"Chỉ có thể chạy lại tài liệu đang lỗi hoặc đã hủy (hiện tại: '{doc.status}').")
        owner_role = str((user_info or {}).get("role") or "lecturer").strip().lower()
        owner_email = str((user_info or {}).get("email") or "").strip() or None
        from ..abuse_guard import check_upload_allowed
        check_upload_allowed(doc.user_id or user_id, owner_role, _main().cache)

        target_path = doc.file_path
        if not target_path or not os.path.exists(target_path):
            alt_path = _main().STORAGE_DIR / os.path.basename(doc.file_path) if doc.file_path else None
            if alt_path and alt_path.exists():
                target_path = str(alt_path)
                doc.file_path = str(alt_path)
            else:
                matched = list(_main().STORAGE_DIR.glob(f"{doc.id}_*"))
                if matched:
                    target_path = str(matched[0])
                    doc.file_path = target_path
                else:
                    raise HTTPException(status_code=400, detail="Tệp vật lý không còn lưu trên máy chủ.")

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        doc.status = "extracting"
        doc.progress = 15
        doc.error_message = None
        doc.updated_at = now_utc
        new_run_id = _assign_new_run_id(doc.id, db=db)
        db.commit()

    _main().cache.set_upload_progress(document_id, progress=15, status="extracting", stage="queued", run_id=new_run_id)
    ext = doc.name.rsplit(".", 1)[-1].lower() if "." in doc.name else "pdf"
    background_tasks.add_task(
        _main().process_document_pipeline,
        document_id=doc.id, file_path=target_path, filename=doc.name, ext=ext,
        user_id=doc.user_id, scan_language=getattr(doc, "scan_language", None) or "auto",
        user_role=owner_role, user_email=owner_email,
        cancel_check=lambda d_id=doc.id, r_id=new_run_id: _main().cache.is_run_stale_or_cancelled(d_id, r_id),
        run_id=new_run_id,
    )
    return {
        "status": "success",
        "message": f"Đã kích hoạt tái xử lý giáo trình '{doc.name}' thành công.",
        "document_id": doc.id
    }
