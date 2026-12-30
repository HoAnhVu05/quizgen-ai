# -*- coding: utf-8 -*-
"""Single-document and batch corrupted document reprocess routes."""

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
import threading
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
from ..batch_reprocess import get_document_reprocess_lock
from ..doc_reprocess_sync import _reprocess_single_document_sync
from ..parser import DocumentProcessingCancelled

logger = logging.getLogger("document-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.post("/{document_id}/reprocess")
@router.post("/documents/{document_id}/reprocess")
@router.post("/admin/reprocess/{document_id}")
@router.post("/documents/admin/reprocess/{document_id}")
async def reprocess_document_font_and_rag(
    document_id: str,
    mode: str = Query("unified"),
    force_ai_vision: bool = Query(False),
    force_reparse: bool = Query(False),
    background: bool = Query(False),
    priority: bool = Query(False),
    user_info: Optional[Dict] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Tầng 4 (Admin Only): Quy trình thống nhất sửa font/OCR + đồng bộ RAG + điều phối Worker cho 1 giáo trình."""
    actor_id = (user_info or {}).get("user_id") or "guest"
    actor_role = ((user_info or {}).get("role") or "").strip().lower()
    if actor_role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Chỉ Quản trị viên hệ thống mới có quyền chạy lại OCR & phục hồi font tài liệu.",
        )

    allowed, _ = _main().cache.check_ai_rate_limit(user_id=f"reprocess:{actor_id}", limit=20, window_seconds=60)
    if not allowed:
        raise HTTPException(status_code=429, detail="Thao tác quá nhanh. Vui lòng đợi 1 phút.")

    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu giáo trình.")
    if doc.status in ("quarantined", "rejected_final", "appealing"):
        raise HTTPException(
            status_code=400,
            detail="Tài liệu đang bị cách ly hoặc khiếu nại, không thể xử lý lại tự động.",
        )

    clean_mode = (
        "force_reparse"
        if mode == "force_reparse"
        else ("rag" if mode == "rag" else ("font" if mode == "font" else "unified"))
    )

    try:
        from .. import batch_reprocess as _br_mod
        _prio_fn = getattr(_br_mod, "prioritize_document_in_batch", None)
        if callable(_prio_fn):
            prio_res = _prio_fn(document_id, _main().cache, skip_in_batch=True)
            if priority and isinstance(prio_res, dict) and prio_res.get("prioritized"):
                logger.info(f"[Reprocess] Priority single-doc run skipped {document_id} in active batch.")
    except Exception:
        pass

    with _main()._ocr_confirm_lock:
        new_run_id = _assign_new_run_id(document_id, db=db)
        if background:
            doc.status = "extracting"
            doc.progress = 15
            doc.error_message = None
            doc.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()

    cache_ref = _main().cache

    def _run_with_own_session() -> Dict[str, Any]:
        own_db = SessionLocal()
        try:
            return _reprocess_single_document_sync(
                document_id,
                own_db,
                clean_mode,
                force_ai_vision=force_ai_vision,
                force_reparse=force_reparse,
                cancel_check=lambda d_id=document_id, r_id=new_run_id, _c=cache_ref: _c.is_run_stale_or_cancelled(d_id, r_id),
                run_id=new_run_id,
            )
        finally:
            own_db.close()

    if background:
        cache_ref.set_upload_progress(document_id, progress=15, status="extracting", stage=f"reprocess_{clean_mode}", run_id=new_run_id)

        def _bg_job() -> None:
            try:
                _run_with_own_session()
            except DocumentProcessingCancelled:
                logger.info(f"[Reprocess BG] {document_id} ({clean_mode}) cancelled cleanly.")
            except Exception as bg_err:
                logger.error(f"[Reprocess BG] {document_id} ({clean_mode}) failed: {bg_err}")
                try:
                    _mark_doc_error(document_id, str(bg_err), stage=f"reprocess_{clean_mode}_error", run_id=new_run_id)
                except KeyError:
                    logger.debug(f"[Reprocess BG] Skip error write after module teardown for {document_id}")

        threading.Thread(target=_bg_job, daemon=True, name=f"reprocess-{clean_mode}-{document_id}").start()
        return {"status": "started", "document_id": document_id, "mode": clean_mode, "progress": 15, "run_id": new_run_id}

    try:
        stats = await asyncio.to_thread(_run_with_own_session)
        return {"status": "success", **stats}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Không thể xử lý lại tài liệu: {str(exc)}")


@router.post("/reprocess-corrupted")
@router.post("/documents/reprocess-corrupted")
async def batch_reprocess_corrupted_documents(
    max_docs: int = Query(10, ge=1, le=50),
    user_info: Optional[Dict] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Quét hàng loạt các giáo trình cũ trong DB bị lỗi font / lệch CMap tiếng Việt và tự động phục hồi + re-index RAG."""
    from ..batch_reprocess import collect_corrupted_document_candidates

    actor_role = ((user_info or {}).get("role") or "").strip().lower()
    if actor_role != "admin":
        raise HTTPException(status_code=403, detail="Chỉ quản trị viên mới có quyền quét sửa lỗi hàng loạt toàn hệ thống.")

    def _collect_own():
        s_db = SessionLocal()
        try:
            return collect_corrupted_document_candidates(s_db, DocumentDB, DocumentChunkDB, max_docs)
        finally:
            s_db.close()

    scanned_total, candidates = await asyncio.to_thread(_collect_own)

    def _reprocess_one_own(target_doc_id: str) -> Dict[str, Any]:
        s_db = SessionLocal()
        try:
            return _reprocess_single_document_sync(target_doc_id, s_db)
        finally:
            s_db.close()

    repaired_results = []
    for item in candidates:
        doc_id = item["id"]
        try:
            res = await asyncio.to_thread(_reprocess_one_own, doc_id)
            repaired_results.append(res)
        except Exception as err:
            repaired_results.append({"document_id": doc_id, "status": "error", "error": str(err)})

    return {
        "status": "success",
        "scanned": scanned_total,
        "repairedCount": len(repaired_results),
        "results": repaired_results,
    }
