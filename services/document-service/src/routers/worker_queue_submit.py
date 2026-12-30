# -*- coding: utf-8 -*-
"""Worker result submission and failure reporting endpoints."""
from __future__ import annotations
import hashlib, io, json, logging, os, secrets, shutil, sys, zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4
import httpx
from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
try:
    from ..abuse_guard import record_violation_and_enforce
    from ..auth import get_current_user_id, get_optional_user_info
    from ..bundle_builder import apply_worker_patch_to_slots, cleanup_worker_artifacts
    from ..cache import cache
    from ..chunker import TextChunker
    from ..database import SessionLocal, get_db
    from ..font_engine import UniversalFontEngine
    from ..models import (BlockedDocumentHashDB, DocumentChapterDB, DocumentChunkDB, DocumentDB,
                          WorkerNodeDB, WorkerTokenDB, WorkerUpgradeJobDB)
    from ..nsfw_guard import screen_raw_image_blobs
    from ..policy_config import get_moderation_policy
    from ..pre_screener import screen_document_stratified
    from ..storage_helpers import EXTRACTED_IMAGES_DIR, QUARANTINE_DIR, STORAGE_DIR
    from ..text_fingerprint import build_text_fingerprint
except ImportError:
    from abuse_guard import record_violation_and_enforce
    from auth import get_current_user_id, get_optional_user_info
    from bundle_builder import apply_worker_patch_to_slots, cleanup_worker_artifacts
    from cache import cache
    from chunker import TextChunker
    from database import SessionLocal, get_db
    from font_engine import UniversalFontEngine
    from models import (BlockedDocumentHashDB, DocumentChapterDB, DocumentChunkDB, DocumentDB,
                        WorkerNodeDB, WorkerTokenDB, WorkerUpgradeJobDB)
    from nsfw_guard import screen_raw_image_blobs
    from policy_config import get_moderation_policy
    from pre_screener import screen_document_stratified
    from storage_helpers import EXTRACTED_IMAGES_DIR, QUARANTINE_DIR, STORAGE_DIR
    from text_fingerprint import build_text_fingerprint
logger = logging.getLogger("document-service.worker_queue")
from .worker_queue_helpers import (
    CreateWorkerTokenRequest, LEASE_DURATION_SECONDS, NODE_OFFLINE_SECONDS, RAG_SERVICE_URL,
    StaleWorkerSubmitError, WORKER_KIT_SCRIPT_PATH, _STAGE_LABELS_VI, _build_rag_headers,
    _check_fresh_job_and_doc_validity, _delete_extracted_images, _format_worker_stage_vi,
    _get_worker_policy, _hash_token, _promote_healthy_sibling, _reclaim_expired_leases,
    _require_admin, _utc_now, _verify_worker_token, cancel_worker_jobs_for_document,
    enqueue_worker_upgrade_job,
)
from .worker_queue_swap import _atomic_zero_downtime_swap_and_moderate
router = APIRouter(tags=["Distributed OCR/GPU Worker Queue"])

def _run_background_swap(
    job_id: str,
    worker_id: str,
    slot_results: Dict[str, Dict[str, Any]],
    cropped_figures_map: Dict[str, bytes],
    audit_images_map: Dict[str, bytes],
) -> None:
    """Thực thi hậu kiểm & swap RAG nền để tránh Cloudflare 524 timeout khi gửi ZIP lớn."""
    bg_db = SessionLocal()
    wp = _get_worker_policy()
    try:
        job = bg_db.execute(select(WorkerUpgradeJobDB).filter_by(id=job_id)).scalar_one_or_none()
        doc = bg_db.execute(select(DocumentDB).filter_by(id=job.document_id)).scalar_one_or_none() if job else None
        if not job or not doc:
            return
        _atomic_zero_downtime_swap_and_moderate(
            db=bg_db, job=job, doc=doc, slot_results=slot_results,
            cropped_figures_map=cropped_figures_map, audit_images_map=audit_images_map,
        )
        node = bg_db.execute(select(WorkerNodeDB).filter_by(id=worker_id)).scalar_one_or_none()
        if node:
            node.processed_count = int(node.processed_count or 0) + 1
            node.last_heartbeat_at = _utc_now()
            bg_db.commit()
    except StaleWorkerSubmitError as stale_err:
        logger.info("[WorkerSubmitBG] Ignored stale submit for job %s: %s", job_id, stale_err)
        bg_db.rollback()
    except Exception as swap_err:
        logger.error("[WorkerSubmitBG] Swap error for job %s: %s", job_id, swap_err)
        bg_db.rollback()
        job = bg_db.execute(select(WorkerUpgradeJobDB).filter_by(id=job_id)).scalar_one_or_none()
        if job:
            eff_max = int(job.max_attempts or wp["max_attempts"])
            can_retry = bool(wp["auto_retry_on_fail"]) and int(job.attempts or 0) < eff_max
            job.status = "pending" if can_retry else "failed"
            job.worker_id = job.lease_token = job.lease_expires_at = None
            job.error_message = str(swap_err)[:500]
            job.updated_at = _utc_now()
            if not can_retry:
                doc_ref = bg_db.execute(select(DocumentDB).filter_by(id=job.document_id)).scalar_one_or_none()
                if doc_ref and doc_ref.active_run_id == job.run_id:
                    doc_ref.worker_status = "failed"
            bg_db.commit()
    finally:
        bg_db.close()


@router.post("/worker/jobs/{job_id}/submit")
@router.post("/documents/worker/jobs/{job_id}/submit")
def worker_submit_result_bundle(
    job_id: str,
    background_tasks: BackgroundTasks = None,  # type: ignore[assignment]
    worker_id: str = Form(...),
    lease_token: str = Form(...),
    result_zip: UploadFile = File(...),
    x_worker_token: Optional[str] = Header(default=None, alias="X-Worker-Token"),
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """Nhận 1 gói `result_bundle.zip` từ Worker -> Kiểm tra Fencing Token -> Ghép & Atomic Swap."""
    _verify_worker_token(db, x_worker_token, authorization)
    now = _utc_now()
    wp = _get_worker_policy()
    job = db.execute(select(WorkerUpgradeJobDB).filter_by(id=job_id)).scalar_one_or_none()
    if (
        not job
        or job.status != "claimed"
        or job.worker_id != worker_id
        or job.lease_token != lease_token
        or (job.lease_expires_at is not None and job.lease_expires_at < now)
    ):
        raise HTTPException(
            status_code=409,
            detail="Fencing/Lease Token hết hạn hoặc tác vụ đã bị hủy/chuyển cho Worker khác.",
        )

    doc = db.execute(select(DocumentDB).filter_by(id=job.document_id)).scalar_one_or_none()
    if (
        not doc
        or doc.status in ("cancelled", "quarantined", "rejected_final", "appealing", "error")
        or (doc.active_run_id and doc.active_run_id != job.run_id)
        or cache.is_run_stale_or_cancelled(job.document_id, job.run_id)
    ):
        job.status = "cancelled"
        job.stage = "aborted_stale_submit"
        job.updated_at = now
        db.commit()
        cleanup_worker_artifacts(job.document_id, job.bundle_path)
        return {"status": "aborted_stale", "message": "Tài liệu đã hủy hoặc đổi phiên bản mới, bỏ qua kết quả."}

    raw_bytes = result_zip.file.read()
    slot_results: Dict[str, Dict[str, Any]] = {}
    cropped_figures_map: Dict[str, bytes] = {}
    audit_images_map: Dict[str, bytes] = {}
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
            if "results.json" not in zf.namelist():
                raise ValueError("Thiếu results.json trong result_zip.")
            res_payload = json.loads(zf.read("results.json").decode("utf-8"))
            slot_results = res_payload.get("slots") or {}
            for name in zf.namelist():
                norm_n = name.replace("\\", "/")
                if ".." in norm_n or norm_n.startswith("/") or norm_n.endswith("/"):
                    continue
                if norm_n.startswith("figures/"):
                    blob_data = zf.read(name)
                    cropped_figures_map[norm_n] = blob_data
                    audit_images_map[norm_n] = blob_data
                elif norm_n.startswith("audit/"):
                    audit_images_map[norm_n] = zf.read(name)
    except Exception as parse_err:
        job.status = "failed"
        job.error_message = f"Gói kết quả Worker không hợp lệ: {parse_err}"
        job.updated_at = now
        if doc.active_run_id == job.run_id:
            doc.worker_status = "failed"
        node = db.execute(select(WorkerNodeDB).filter_by(id=worker_id)).scalar_one_or_none()
        if node:
            node.current_job_id = node.current_doc_id = node.current_doc_name = None
            node.current_progress = 0
        db.commit()
        raise HTTPException(status_code=400, detail=job.error_message)

    if background_tasks is not None:
        job.lease_expires_at = now + timedelta(seconds=max(int(wp["lease_ttl"]), 600))
        job.stage = "finalizing_swap"
        job.progress = 96
        job.updated_at = now
        node = db.execute(select(WorkerNodeDB).filter_by(id=worker_id)).scalar_one_or_none()
        if node:
            node.current_job_id = node.current_doc_id = node.current_doc_name = None
            node.current_progress = 0
            node.last_heartbeat_at = now
        db.commit()
        background_tasks.add_task(
            _run_background_swap, job_id, worker_id, slot_results, cropped_figures_map, audit_images_map
        )
        return JSONResponse(status_code=202, content={"status": "accepted", "action": "finalizing_swap", "jobId": job_id})

    try:
        swap_res = _atomic_zero_downtime_swap_and_moderate(
            db=db,
            job=job,
            doc=doc,
            slot_results=slot_results,
            cropped_figures_map=cropped_figures_map,
            audit_images_map=audit_images_map,
        )
        node = db.execute(select(WorkerNodeDB).filter_by(id=worker_id)).scalar_one_or_none()
        if node:
            node.processed_count = int(node.processed_count or 0) + 1
            node.current_job_id = None
            node.current_doc_id = None
            node.current_doc_name = None
            node.current_progress = 0
            node.last_heartbeat_at = _utc_now()
            db.commit()
        return {"status": "success", **swap_res}
    except StaleWorkerSubmitError as stale_err:
        logger.info("[WorkerSubmit] Ignored stale submit for job %s: %s", job_id, stale_err)
        db.rollback()
        return {"status": "aborted_stale", "message": "Tác vụ đã hết hạn lease hoặc tài liệu đã chuyển trạng thái."}
    except Exception as swap_err:
        logger.error("[WorkerSubmit] Swap error for job %s: %s", job_id, swap_err)
        db.rollback()
        eff_max = int(job.max_attempts or wp["max_attempts"])
        can_retry = bool(wp["auto_retry_on_fail"]) and int(job.attempts or 0) < eff_max
        job.status = "pending" if can_retry else "failed"
        job.worker_id = None
        job.lease_token = None
        job.lease_expires_at = None
        job.error_message = str(swap_err)[:500]
        job.updated_at = _utc_now()
        if not can_retry:
            doc_ref = db.execute(select(DocumentDB).filter_by(id=job.document_id)).scalar_one_or_none()
            if doc_ref and doc_ref.active_run_id == job.run_id:
                doc_ref.worker_status = "failed"
        db.commit()
        raise HTTPException(status_code=500, detail=f"Lỗi ghép kết quả Worker: {swap_err}")


@router.post("/worker/jobs/{job_id}/fail")
@router.post("/documents/worker/jobs/{job_id}/fail")
def worker_report_job_failure(
    job_id: str,
    worker_id: str = Body(...),
    lease_token: str = Body(...),
    error_message: str = Body(default="Worker processing failed"),
    x_worker_token: Optional[str] = Header(default=None, alias="X-Worker-Token"),
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """Worker báo lỗi khi không thể xử lý gói bundle."""
    _verify_worker_token(db, x_worker_token, authorization)
    now = _utc_now()
    wp = _get_worker_policy()
    job = db.execute(select(WorkerUpgradeJobDB).filter_by(id=job_id)).scalar_one_or_none()
    if not job or job.worker_id != worker_id or job.lease_token != lease_token:
        return {"status": "ignored"}

    eff_max = int(job.max_attempts or wp["max_attempts"])
    if not wp["auto_retry_on_fail"] or int(job.attempts or 0) >= eff_max:
        job.status = "failed"
        doc = db.execute(select(DocumentDB).filter_by(id=job.document_id)).scalar_one_or_none()
        if doc and doc.active_run_id == job.run_id:
            doc.worker_status = "failed"
    else:
        job.status = "pending"
        job.worker_id = None
        job.lease_token = None
        job.lease_expires_at = None
    job.error_message = str(error_message or "")[:500]
    job.stage = "worker_reported_failure"
    job.updated_at = now
    db.commit()
    return {"status": "recorded", "jobStatus": job.status}
