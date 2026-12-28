# -*- coding: utf-8 -*-
"""OCR confirm, pipeline cancel, and retry-scan routes."""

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
from ..abuse_guard import check_upload_allowed
from ..bundle_builder import cleanup_worker_artifacts
from ..policy_config import get_tier_policy
from ..storage_helpers import AUTH_DB_PATH
from ..visual_scan_gate import CONFIRM_OCR_THRESHOLD_PAGES, MAX_OCR_REQUIRED_PAGES

logger = logging.getLogger("document-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


class OcrConfirmRequest(BaseModel):
    action: str = "proceed"  # "proceed" | "cancel"


@router.post("/{document_id}/confirm-ocr")
@router.post("/documents/{document_id}/confirm-ocr")
def confirm_document_ocr(
    document_id: str,
    payload: OcrConfirmRequest,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Người dùng xác nhận tiếp tục quét OCR (chấp nhận chậm & giới hạn công thức/bảng) hoặc hủy bỏ."""
    clean_action = str(payload.action or "").strip().lower()
    if clean_action not in ("proceed", "accept", "confirm", "cancel", "reject"):
        raise HTTPException(status_code=400, detail="Hành động xác nhận OCR không hợp lệ (chỉ chấp nhận 'proceed' hoặc 'cancel').")

    with _main()._ocr_confirm_lock:
        doc = db.query(DocumentDB).filter_by(id=document_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Không tìm thấy giáo trình.")
        _assert_doc_write_permission(doc, user_info, fallback_user_id=user_id, action_label="xác nhận quét OCR")

        if doc.status != "awaiting_ocr_confirm":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Tài liệu hiện ở trạng thái '{doc.status}', không còn chờ xác nhận quét OCR.",
            )

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        if clean_action in ("cancel", "reject"):
            _main().cache.set_cancel_flag(document_id)
            doc.status = "cancelled"
            doc.progress = 0
            doc.error_message = "Bạn đã chọn hủy quét OCR cho tệp scan này."
            doc.updated_at = now_utc
            db.commit()
            try:
                if doc.file_path and os.path.exists(doc.file_path):
                    os.remove(doc.file_path)
            except Exception:
                pass
            _main().cache.set_upload_progress(document_id, progress=0, status="cancelled", stage="canceled")
            return {
                "status": "cancelled",
                "documentId": doc.id,
                "message": f"Đã hủy quét OCR cho '{doc.name}'.",
            }

        # Action == proceed: kiểm tra lại quota thực tế tại thời điểm xác nhận (theo Đời sách)
        from .lineage_dedup import count_distinct_user_lineages, resolve_scope_user_ids
        owner_uid = doc.user_id or user_id
        owner_role = str((user_info or {}).get("role") or "").strip().lower()
        owner_email = str((user_info or {}).get("email") or "").strip().lower() or None
        plan_tier = get_user_plan_tier(owner_uid, owner_email)
        tier_policy = get_tier_policy(plan_tier, owner_role)
        max_allowed_docs = int(tier_policy.get("max_docs", 3))
        scope_uids = resolve_scope_user_ids(owner_uid, owner_email, owner_role, AUTH_DB_PATH)
        current_doc_count = count_distinct_user_lineages(db, scope_uids, exclude_doc_id=doc.id)
        if current_doc_count >= max_allowed_docs:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=f"Tài khoản gói {plan_tier} đã đạt giới hạn tối đa {max_allowed_docs} giáo trình. Vui lòng xóa bớt hoặc nâng cấp gói PRO trước khi quét OCR.",
            )

        storage_path = Path(str(doc.file_path or ""))
        if not storage_path.exists():
            doc.status = "error"
            doc.error_message = "Không tìm thấy tệp gốc để tiếp tục quét OCR (có thể đã hết hạn chờ 24 giờ)."
            doc.updated_at = now_utc
            db.commit()
            raise HTTPException(status_code=404, detail=doc.error_message)

        new_run_id = _assign_new_run_id(doc.id, db=db)
        doc.status = "extracting"
        doc.progress = 20
        doc.error_message = None
        doc.updated_at = now_utc
        db.commit()

        ext = Path(doc.name or storage_path.name).suffix.lstrip(".").lower() or "pdf"
        mod_pol = _main().get_moderation_policy()
        ocr_max_pages = int(mod_pol.get("max_ocr_pages_per_doc", MAX_OCR_REQUIRED_PAGES))
        ocr_max_sec = float(mod_pol.get("ocr_max_seconds_per_doc", 1800))
        _main().cache.set_upload_progress(
            document_id,
            progress=20,
            status="extracting",
            stage="queued_ocr_lane",
            total_pages=int(doc.total_pages or 0),
            run_id=new_run_id,
        )
        background_tasks.add_task(
            _main().process_document_pipeline,
            document_id=doc.id,
            file_path=str(storage_path),
            filename=doc.name or storage_path.name,
            ext=ext,
            user_id=owner_uid,
            cancel_check=lambda d_id=doc.id, r_id=new_run_id: _main().cache.is_run_stale_or_cancelled(d_id, r_id),
            skip_screening=False,
            scan_language=str(doc.scan_language or "auto"),
            user_role=owner_role or "lecturer",
            user_email=owner_email,
            max_ocr_pages=ocr_max_pages,
            max_ocr_seconds=ocr_max_sec,
            use_ocr_lane=True,
            skip_visual_confirm=True,
            run_id=new_run_id,
        )
        return {
            "status": "processing",
            "documentId": doc.id,
            "message": f"Đã xếp '{doc.name}' vào hàng đợi quét OCR.",
            "ocrMeta": _parse_ocr_meta(getattr(doc, "ocr_meta_json", None)),
        "similarMeta": (lambda r: json.loads(r) if isinstance(r, str) and r.strip().startswith("{") else None)(getattr(doc, "similar_meta_json", None)),
        }


@router.post("/{document_id}/cancel")
@router.post("/documents/{document_id}/cancel")
def cancel_document_pipeline(
    document_id: str,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    with _main()._ocr_confirm_lock:
        doc = db.query(DocumentDB).filter_by(id=document_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Không tìm thấy giáo trình.")
        _assert_doc_write_permission(doc, user_info, fallback_user_id=user_id, action_label="hủy tác vụ")
        if doc.status in ("quarantined", "rejected_final", "appealing"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tài liệu đang trong trạng thái cách ly hoặc khiếu nại, không thể hủy ngang tác vụ.",
            )
        if doc.status == "ready":
            from .worker_queue import cancel_worker_jobs_for_document
            has_active_worker = getattr(doc, "worker_status", "none") in ("queued", "processing")
            if not has_active_worker:
                has_active_worker = (
                    db.query(WorkerUpgradeJobDB)
                    .filter(
                        WorkerUpgradeJobDB.document_id == document_id,
                        WorkerUpgradeJobDB.status.in_(["pending", "claimed"]),
                    )
                    .count()
                    > 0
                )
            if not has_active_worker:
                raise HTTPException(status_code=400, detail="Giáo trình đã xử lý hoàn tất, không thể hủy tác vụ.")
            doc.worker_status = "cancelled"
            doc.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            cancel_worker_jobs_for_document(db, document_id)
            cleanup_worker_artifacts(document_id)
            db.commit()
            return {
                "status": "cancelled_worker",
                "message": f"Đã dừng tiến trình nâng cấp Worker cho giáo trình '{doc.name}'.",
                "document_id": doc.id,
            }

        _main().cache.set_cancel_flag(document_id)
        uid, role, _ = _extract_caller_identity(user_info, fallback_user_id=user_id)
        is_staff_stop = role in ("admin", "head_of_department") and str(doc.user_id or "") != uid
        cancel_run_tombstone = f"cancelled-{uuid4().hex[:8]}"
        _main().cache.set_active_run_id(document_id, cancel_run_tombstone)
        doc.active_run_id = cancel_run_tombstone
        doc.status = "cancelled"
        doc.progress = 0
        doc.worker_status = "cancelled"
        doc.error_message = "Tác vụ đã được dừng bởi Quản trị viên." if is_staff_stop else "Đã dừng quét theo yêu cầu của bạn."
        doc.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        from .worker_queue import cancel_worker_jobs_for_document
        cancel_worker_jobs_for_document(db, document_id)
        cleanup_worker_artifacts(document_id)
        db.commit()
        _main().cache.set_upload_progress(document_id, progress=0, status="cancelled", stage="canceled")
        return {
            "status": "cancelled",
            "message": f"Đã dừng xử lý giáo trình '{doc.name}'.",
            "document_id": doc.id,
            "documentId": doc.id,
        }


@router.post("/{document_id}/retry-scan")
@router.post("/documents/{document_id}/retry-scan")
def retry_scan_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Chạy quét lại giáo trình đã bị dừng (`cancelled`) hoặc lỗi (`error`) nếu tệp gốc vẫn còn trên máy chủ."""
    with _main()._ocr_confirm_lock:
        doc = db.query(DocumentDB).filter_by(id=document_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Không tìm thấy giáo trình.")
        _assert_doc_write_permission(doc, user_info, fallback_user_id=user_id, action_label="quét lại tài liệu")

        if doc.status not in ("cancelled", "error"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Tài liệu hiện ở trạng thái '{doc.status}', chỉ có thể quét lại khi đã hủy hoặc gặp lỗi.",
            )

        from .lineage_dedup import count_distinct_user_lineages, resolve_scope_user_ids
        owner_uid = doc.user_id or user_id
        owner_role = str((user_info or {}).get("role") or "").strip().lower()
        owner_email = str((user_info or {}).get("email") or "").strip().lower() or None
        plan_tier = get_user_plan_tier(owner_uid, owner_email)
        check_upload_allowed(owner_uid, owner_role or "lecturer", _main().cache, plan_tier=plan_tier)

        tier_policy = get_tier_policy(plan_tier, owner_role)
        max_allowed_docs = int(tier_policy.get("max_docs", 3))
        scope_uids = resolve_scope_user_ids(owner_uid, owner_email, owner_role, AUTH_DB_PATH)
        current_doc_count = count_distinct_user_lineages(db, scope_uids, exclude_doc_id=doc.id)
        if current_doc_count >= max_allowed_docs:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=f"Tài khoản gói {plan_tier} đã đạt giới hạn tối đa {max_allowed_docs} giáo trình. Vui lòng xóa bớt hoặc nâng cấp gói trước khi quét lại.",
            )

        storage_path = Path(str(doc.file_path or ""))
        if not storage_path.exists():
            raise HTTPException(
                status_code=400,
                detail="Tệp gốc không còn trên máy chủ (có thể đã bị dọn dẹp sau khi hủy). Vui lòng tải lên lại tệp giáo trình.",
            )

        new_run_id = _assign_new_run_id(doc.id, db=db)
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        doc.status = "screening"
        doc.progress = 10
        doc.error_message = None
        doc.updated_at = now_utc
        db.commit()

        ext = Path(doc.name or storage_path.name).suffix.lstrip(".").lower() or "pdf"
        mod_pol = _main().get_moderation_policy()
        ocr_max_pages = int(mod_pol.get("max_ocr_pages_per_doc", MAX_OCR_REQUIRED_PAGES))
        ocr_max_sec = float(mod_pol.get("ocr_max_seconds_per_doc", 1800))
        _main().cache.set_upload_progress(
            document_id,
            progress=10,
            status="screening",
            stage="retry_scan",
            total_pages=int(doc.total_pages or 0),
            run_id=new_run_id,
        )
        background_tasks.add_task(
            _main().process_document_pipeline,
            document_id=doc.id,
            file_path=str(storage_path),
            filename=doc.name or storage_path.name,
            ext=ext,
            user_id=owner_uid,
            cancel_check=lambda d_id=doc.id, r_id=new_run_id: _main().cache.is_run_stale_or_cancelled(d_id, r_id),
            skip_screening=False,
            scan_language=str(doc.scan_language or "auto"),
            user_role=owner_role or "lecturer",
            user_email=owner_email,
            max_ocr_pages=ocr_max_pages,
            max_ocr_seconds=ocr_max_sec,
            use_ocr_lane=False,
            skip_visual_confirm=False,
            run_id=new_run_id,
        )
        return {
            "status": "processing",
            "documentId": doc.id,
            "message": f"Đã khởi động quét lại giáo trình '{doc.name}'.",
        }
