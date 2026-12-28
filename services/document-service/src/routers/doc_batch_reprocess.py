# -*- coding: utf-8 -*-
"""Batch reprocess corrupted/RAG document endpoints (registered before dynamic cancel)."""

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
from ..batch_reprocess import get_document_reprocess_lock
from ..doc_reprocess_sync import _reprocess_single_document_sync

logger = logging.getLogger("document-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


class BatchReprocessRequest(BaseModel):
    mode: Optional[str] = None
    scope: Optional[str] = None
    max_docs: Optional[int] = None
    force_reparse: bool = False
    doc_ids: Optional[List[str]] = None


async def _run_batch_reprocess_start(
    max_docs: int = 200,
    mode: str = "unified",
    scope: str = "corrupted",
    force_reparse: bool = False,
    doc_ids: Optional[List[str]] = None,
) -> Dict[str, Any]:
    from ..batch_reprocess import (
        collect_font_and_rag_candidates,
        collect_rag_reindex_candidates,
        start_batch_reprocess_job,
    )

    eff_max_docs = max(1, min(500, int(max_docs or 200)))
    clean_doc_ids = [str(x).strip() for x in (doc_ids or []) if str(x).strip()] or None
    clean_mode = (
        "force_reparse"
        if (force_reparse or mode == "force_reparse")
        else ("rag" if mode == "rag" else ("font" if mode == "font" else "unified"))
    )
    clean_scope = "selected" if clean_doc_ids else ("all" if (scope == "all" or clean_mode == "rag") else "corrupted")

    def _collect_candidates_own_session():
        s_db = SessionLocal()
        try:
            if clean_doc_ids:
                return collect_font_and_rag_candidates(
                    s_db, DocumentDB, DocumentChunkDB, eff_max_docs, clean_scope, doc_ids=clean_doc_ids
                )
            if clean_mode == "rag" and clean_scope != "corrupted":
                return collect_rag_reindex_candidates(s_db, DocumentDB, eff_max_docs)
            return collect_font_and_rag_candidates(s_db, DocumentDB, DocumentChunkDB, eff_max_docs, clean_scope)
        finally:
            s_db.close()

    scanned_total, candidates = await asyncio.to_thread(_collect_candidates_own_session)
    return start_batch_reprocess_job(
        candidates=candidates,
        scanned_total=scanned_total,
        cache_client=_main().cache,
        session_factory=SessionLocal,
        reprocess_fn=_reprocess_single_document_sync,
        mode=clean_mode,
        scope=clean_scope,
        doc_ids=clean_doc_ids,
    )


@router.post("/reprocess-corrupted/start")
@router.post("/documents/reprocess-corrupted/start")
async def start_batch_reprocess_corrupted_documents(
    max_docs: int = Query(200, ge=1, le=500),
    mode: str = Query("unified"),
    scope: str = Query("corrupted"),
    payload: Optional[BatchReprocessRequest] = Body(default=None),
    user_info: Optional[Dict] = Depends(get_optional_user_info),
):
    """Khởi chạy worker nền quét lỗi font + đồng bộ RAG toàn kho hoặc chỉ các cuốn lỗi/được chọn kèm tiến trình live."""
    actor_role = ((user_info or {}).get("role") or "").strip().lower()
    if actor_role != "admin":
        raise HTTPException(status_code=403, detail="Chỉ quản trị viên mới có quyền quét sửa lỗi hàng loạt toàn hệ thống.")

    eff_mode = payload.mode if (payload and payload.mode is not None) else mode
    eff_scope = payload.scope if (payload and payload.scope is not None) else scope
    eff_max_docs = payload.max_docs if (payload and payload.max_docs is not None) else max_docs
    eff_force_reparse = bool(payload.force_reparse) if payload else False
    eff_doc_ids = payload.doc_ids if payload else None
    return await _run_batch_reprocess_start(
        max_docs=eff_max_docs,
        mode=eff_mode,
        scope=eff_scope,
        force_reparse=eff_force_reparse,
        doc_ids=eff_doc_ids,
    )


@router.post("/admin/batch-reprocess")
@router.post("/documents/admin/batch-reprocess")
async def admin_batch_reprocess_documents(
    payload: Optional[BatchReprocessRequest] = Body(default=None),
    user_info: Optional[Dict] = Depends(get_optional_user_info),
):
    """Endpoint quản trị kích hoạt xử lý lại hàng loạt (theo checkbox `doc_ids`, chỉ cuốn lỗi hoặc toàn kho)."""
    _require_admin(user_info)
    eff_mode = payload.mode if (payload and payload.mode is not None) else "unified"
    eff_scope = payload.scope if (payload and payload.scope is not None) else "corrupted"
    eff_max_docs = payload.max_docs if (payload and payload.max_docs is not None) else 200
    eff_force_reparse = bool(payload.force_reparse) if payload else False
    eff_doc_ids = payload.doc_ids if payload else None
    return await _run_batch_reprocess_start(
        max_docs=eff_max_docs,
        mode=eff_mode,
        scope=eff_scope,
        force_reparse=eff_force_reparse,
        doc_ids=eff_doc_ids,
    )


@router.post("/reprocess-rag/start")
@router.post("/documents/reprocess-rag/start")
async def start_batch_reprocess_rag(
    max_docs: int = Query(200, ge=1, le=500),
    user_info: Optional[Dict] = Depends(get_optional_user_info),
):
    """Khởi chạy worker nền chạy lại bóc tách & lập chỉ mục vector RAG toàn kho."""
    actor_role = ((user_info or {}).get("role") or "").strip().lower()
    if actor_role != "admin":
        raise HTTPException(status_code=403, detail="Chỉ quản trị viên mới có quyền quét sửa lỗi hàng loạt toàn hệ thống.")
    return await _run_batch_reprocess_start(max_docs=max_docs, mode="rag", scope="all")


@router.get("/reprocess-corrupted/status")
@router.get("/documents/reprocess-corrupted/status")
async def get_batch_reprocess_corrupted_status(
    user_info: Optional[Dict] = Depends(get_optional_user_info),
):
    """Trả về trạng thái & % tiến trình quét sửa lỗi font toàn kho cho Admin."""
    from ..batch_reprocess import read_batch_reprocess_status

    actor_role = ((user_info or {}).get("role") or "").strip().lower()
    if actor_role != "admin":
        raise HTTPException(status_code=403, detail="Chỉ quản trị viên mới có quyền xem tiến trình phục hồi font.")

    return read_batch_reprocess_status(_main().cache)


@router.post("/reprocess-corrupted/cancel")
@router.post("/documents/reprocess-corrupted/cancel")
async def cancel_batch_reprocess_corrupted_documents(
    user_info: Optional[Dict] = Depends(get_optional_user_info),
):
    """Dừng khẩn cấp tiến trình Quét Font & Đồng bộ RAG đang chạy và mở khóa UI cho Admin."""
    from ..batch_reprocess import cancel_batch_reprocess_job

    actor_role = ((user_info or {}).get("role") or "").strip().lower()
    if actor_role != "admin":
        raise HTTPException(status_code=403, detail="Chỉ quản trị viên mới có quyền dừng tiến trình phục hồi font.")

    return cancel_batch_reprocess_job(_main().cache)
