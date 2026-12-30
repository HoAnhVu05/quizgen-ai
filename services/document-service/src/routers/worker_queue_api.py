# -*- coding: utf-8 -*-
"""Worker heartbeat, claim, and bundle download endpoints."""
from __future__ import annotations
import hashlib, io, json, logging, os, secrets, shutil, sys, zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4
import httpx
from fastapi import APIRouter, Body, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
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
    from ..database import get_db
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
    from database import get_db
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
router = APIRouter(tags=["Distributed OCR/GPU Worker Queue"])

class WorkerHeartbeatRequest(BaseModel):
    worker_id: str = Field(..., min_length=2, max_length=80)
    hostname: Optional[str] = Field(default=None, max_length=120)
    device_type: str = Field(default="cpu", max_length=20)
    gpu_name: Optional[str] = Field(default=None, max_length=120)
    vram_mb: int = Field(default=0, ge=0)
    cpu_cores: int = Field(default=1, ge=1)
    current_job_id: Optional[str] = Field(default=None, max_length=60)
    lease_token: Optional[str] = Field(default=None, max_length=64)
    progress: int = Field(default=0, ge=0, le=100)
    stage: Optional[str] = Field(default=None, max_length=60)


class WorkerClaimRequest(BaseModel):
    worker_id: str = Field(..., min_length=2, max_length=80)
    hostname: Optional[str] = Field(default=None, max_length=120)
    device_type: str = Field(default="cpu", max_length=20)
    gpu_name: Optional[str] = Field(default=None, max_length=120)
    vram_mb: int = Field(default=0, ge=0)
    cpu_cores: int = Field(default=1, ge=1)


def _upsert_worker_node(
    db: Session,
    tok: WorkerTokenDB,
    worker_id: str,
    hostname: Optional[str],
    device_type: str,
    gpu_name: Optional[str],
    vram_mb: int,
    cpu_cores: int,
) -> WorkerNodeDB:
    now = _utc_now()
    node = db.execute(select(WorkerNodeDB).filter_by(id=worker_id)).scalar_one_or_none()
    if not node:
        candidate = WorkerNodeDB(
            id=worker_id,
            token_id=tok.id,
            hostname=hostname,
            device_type=device_type,
            gpu_name=gpu_name,
            vram_mb=int(vram_mb or 0),
            cpu_cores=int(cpu_cores or 1),
            status="online",
            last_heartbeat_at=now,
            created_at=now,
        )
        try:
            with db.begin_nested():
                db.add(candidate)
                db.flush()
            return candidate
        except IntegrityError:
            node = db.execute(select(WorkerNodeDB).filter_by(id=worker_id)).scalar_one_or_none()
            if not node:
                raise

    node.token_id = tok.id
    if hostname:
        node.hostname = hostname
    node.device_type = device_type
    if gpu_name is not None:
        node.gpu_name = gpu_name
    node.vram_mb = int(vram_mb or 0)
    node.cpu_cores = int(cpu_cores or 1)
    node.status = "online"
    node.last_heartbeat_at = now
    return node


@router.post("/worker/heartbeat")
@router.post("/documents/worker/heartbeat")
def worker_heartbeat(
    payload: WorkerHeartbeatRequest,
    x_worker_token: Optional[str] = Header(default=None, alias="X-Worker-Token"),
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """Worker báo nhịp tim định kỳ, gia hạn Lease và nhận lệnh HỦY TỨC THÌ nếu user dừng/xóa tài liệu."""
    tok = _verify_worker_token(db, x_worker_token, authorization)
    now = _utc_now()
    node = _upsert_worker_node(
        db, tok, payload.worker_id, payload.hostname,
        payload.device_type, payload.gpu_name, payload.vram_mb, payload.cpu_cores,
    )

    abort_current = False
    abort_reason = ""
    if payload.current_job_id:
        job = db.execute(select(WorkerUpgradeJobDB).filter_by(id=payload.current_job_id)).scalar_one_or_none()
        if job and (job.status == "completed" or job.stage == "finalizing_swap"):
            # Tác vụ vừa nộp xong hoặc đang đồng bộ nền: không phát tín hiệu ABORT nhầm lẫn
            node.current_job_id = None
            node.current_doc_id = None
            node.current_doc_name = None
            node.current_progress = 0
        elif (
            not job
            or job.status != "claimed"
            or not payload.lease_token
            or job.lease_token != payload.lease_token
            or job.worker_id != payload.worker_id
        ):
            abort_current = True
            abort_reason = "job_cancelled_or_lease_lost"
        else:
            doc = db.execute(select(DocumentDB).filter_by(id=job.document_id)).scalar_one_or_none()
            if (
                not doc
                or doc.status in ("cancelled", "quarantined", "rejected_final", "appealing", "error")
                or (doc.active_run_id and doc.active_run_id != job.run_id)
                or cache.is_run_stale_or_cancelled(job.document_id, job.run_id)
            ):
                job.status = "cancelled"
                job.stage = "aborted_on_heartbeat"
                job.updated_at = now
                abort_current = True
                abort_reason = "document_cancelled_or_superseded"
            else:
                wp = _get_worker_policy()
                job.heartbeat_at = now
                job.lease_expires_at = now + timedelta(seconds=wp["lease_ttl"])
                job.progress = max(int(job.progress or 0), int(payload.progress or 0))
                if payload.stage:
                    job.stage = payload.stage[:60]
                job.updated_at = now
                node.current_job_id = job.id
                node.current_doc_id = doc.id
                node.current_doc_name = doc.name
                node.current_progress = int(payload.progress or 0)
    else:
        node.current_job_id = None
        node.current_doc_id = None
        node.current_doc_name = None
        node.current_progress = 0

    db.commit()
    return {
        "status": "ok",
        "abortCurrentJob": abort_current,
        "abortReason": abort_reason,
        "serverTime": now.isoformat(),
    }


@router.post("/worker/claim")
@router.post("/documents/worker/claim")
def worker_claim_next_job(
    payload: WorkerClaimRequest,
    x_worker_token: Optional[str] = Header(default=None, alias="X-Worker-Token"),
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """
    Worker nhận công việc tiếp theo theo cơ chế Atomic Claim (`SKIP LOCKED`)
    để nhiều máy tính chạy song song không bao giờ lấy trùng cùng 1 giáo trình.
    """
    tok = _verify_worker_token(db, x_worker_token, authorization)
    _reclaim_expired_leases(db)
    now = _utc_now()
    node = _upsert_worker_node(
        db, tok, payload.worker_id, payload.hostname,
        payload.device_type, payload.gpu_name, payload.vram_mb, payload.cpu_cores,
    )

    # Bỏ qua mọi job có tài liệu đã bị xóa / hủy / run_id cũ
    stmt = (
        select(WorkerUpgradeJobDB)
        .where(WorkerUpgradeJobDB.status == "pending")
        .order_by(WorkerUpgradeJobDB.created_at.asc())
    )
    try:
        bind_dialect = db.bind.dialect.name if db.bind is not None else ""
        if bind_dialect == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)
    except Exception:
        pass

    candidate_jobs = db.execute(stmt.limit(10)).scalars().all()
    claimed_job: Optional[WorkerUpgradeJobDB] = None
    claimed_doc: Optional[DocumentDB] = None

    wp = _get_worker_policy()
    def _resolve_bundle_path(raw_path: Optional[str]) -> Optional[str]:
        if not raw_path:
            return None
        if os.path.exists(raw_path):
            return raw_path
        alt = STORAGE_DIR.parent / "worker_bundles" / Path(raw_path.replace("\\", "/")).name
        return str(alt) if alt.exists() else None

    for cand in candidate_jobs:
        doc = db.execute(select(DocumentDB).filter_by(id=cand.document_id)).scalar_one_or_none()
        resolved_bp = _resolve_bundle_path(cand.bundle_path)
        if resolved_bp and resolved_bp != cand.bundle_path:
            cand.bundle_path = resolved_bp
        if (
            not doc
            or doc.status in ("cancelled", "quarantined", "rejected_final", "appealing", "error")
            or (doc.active_run_id and doc.active_run_id != cand.run_id)
            or not resolved_bp
        ):
            cand.status = "cancelled"
            cand.stage = "skipped_missing_or_cancelled"
            cand.updated_at = now
            continue

        new_lease = uuid4().hex
        updated = (
            db.query(WorkerUpgradeJobDB)
            .filter(WorkerUpgradeJobDB.id == cand.id, WorkerUpgradeJobDB.status == "pending")
            .update(
                {
                    "status": "claimed",
                    "worker_id": payload.worker_id,
                    "lease_token": new_lease,
                    "claimed_at": now,
                    "heartbeat_at": now,
                    "lease_expires_at": now + timedelta(seconds=wp["lease_ttl"]),
                    "attempts": int(cand.attempts or 0) + 1,
                    "stage": "claimed_by_worker",
                    "updated_at": now,
                },
                synchronize_session=False,
            )
        )
        if updated == 1:
            db.expire(cand)
            claimed_job = db.execute(select(WorkerUpgradeJobDB).filter_by(id=cand.id)).scalar_one_or_none()
            claimed_doc = doc
            break

    if claimed_job and claimed_doc:
        claimed_doc.worker_status = "processing"
        claimed_doc.updated_at = now
        node.current_job_id = claimed_job.id
        node.current_doc_id = claimed_doc.id
        node.current_doc_name = claimed_doc.name
        node.current_progress = 5
        db.commit()
        return {
            "status": "claimed",
            "job": {
                "jobId": claimed_job.id,
                "documentId": claimed_job.document_id,
                "documentName": claimed_doc.name,
                "runId": claimed_job.run_id,
                "leaseToken": claimed_job.lease_token,
                "scanLanguage": claimed_job.scan_language,
                "totalSlots": int(claimed_job.total_slots or 0),
                "bundleDownloadPath": f"/worker/jobs/{claimed_job.id}/bundle/download",
            },
        }

    node.current_job_id = None
    node.current_doc_id = None
    node.current_doc_name = None
    node.current_progress = 0
    db.commit()
    return {"status": "empty", "job": None}


@router.get("/worker/jobs/{job_id}/bundle/download")
@router.get("/documents/worker/jobs/{job_id}/bundle/download")
def download_worker_job_bundle(
    job_id: str,
    worker_id: str = Query(...),
    lease_token: str = Query(...),
    x_worker_token: Optional[str] = Header(default=None, alias="X-Worker-Token"),
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """Tải về gói `{doc_id}_{run_id}_bundle.zip` cho đúng Worker đang giữ Lease hợp lệ."""
    _verify_worker_token(db, x_worker_token, authorization)
    job = db.execute(select(WorkerUpgradeJobDB).filter_by(id=job_id)).scalar_one_or_none()
    if (
        not job
        or job.status != "claimed"
        or job.worker_id != worker_id
        or job.lease_token != lease_token
    ):
        raise HTTPException(status_code=409, detail="Lease Token không hợp lệ hoặc job đã bị hủy.")
    bp = job.bundle_path
    if bp and not os.path.exists(bp):
        alt_bp = STORAGE_DIR.parent / "worker_bundles" / Path(bp.replace("\\", "/")).name
        bp = str(alt_bp) if alt_bp.exists() else ""
    if not bp or not os.path.exists(bp):
        raise HTTPException(status_code=404, detail="Gói dữ liệu bundle không còn tồn tại.")
    return FileResponse(
        path=bp,
        media_type="application/zip",
        filename=Path(bp).name,
    )
