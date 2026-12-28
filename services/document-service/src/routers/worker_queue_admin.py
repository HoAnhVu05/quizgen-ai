# -*- coding: utf-8 -*-
"""Admin management endpoints for distributed OCR/GPU Worker Queue."""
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

@router.get("/worker/admin/status")
@router.get("/documents/worker/admin/status")
def get_worker_cluster_status(
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Bảng điều khiển Admin theo dõi tất cả Worker đang chạy song song, Token và hàng đợi nâng cấp."""
    _require_admin(user_info, fallback_uid=user_id)
    _reclaim_expired_leases(db)
    now = _utc_now()
    cutoff = now - timedelta(seconds=NODE_OFFLINE_SECONDS)

    nodes = db.query(WorkerNodeDB).order_by(WorkerNodeDB.last_heartbeat_at.desc()).all()
    serialized_nodes = []
    online_count = 0
    offline_count = 0
    active_token_node_counts: Dict[str, int] = {}
    for n in nodes:
        is_online = bool(n.last_heartbeat_at and n.last_heartbeat_at >= cutoff and n.status != "offline")
        if is_online:
            online_count += 1
            if n.token_id:
                active_token_node_counts[n.token_id] = active_token_node_counts.get(n.token_id, 0) + 1
        else:
            offline_count += 1
        serialized_nodes.append({
            "id": n.id,
            "hostname": n.hostname,
            "deviceType": n.device_type,
            "gpuName": n.gpu_name,
            "vramMb": int(n.vram_mb or 0),
            "cpuCores": int(n.cpu_cores or 1),
            "status": "online" if is_online else "offline",
            "tokenId": n.token_id,
            "currentJobId": n.current_job_id if is_online else None,
            "currentDocId": n.current_doc_id if is_online else None,
            "currentDocName": n.current_doc_name if is_online else None,
            "currentProgress": int(n.current_progress or 0) if is_online else 0,
            "processedCount": int(n.processed_count or 0),
            "lastHeartbeatAt": n.last_heartbeat_at.isoformat() if n.last_heartbeat_at else None,
        })

    tokens = db.query(WorkerTokenDB).order_by(WorkerTokenDB.created_at.desc()).all()
    serialized_tokens = [
        {
            "id": t.id,
            "name": t.name,
            "tokenPrefix": t.token_prefix,
            "isActive": bool(t.is_active),
            "createdBy": t.created_by,
            "createdAt": t.created_at.isoformat() if t.created_at else None,
            "lastUsedAt": t.last_used_at.isoformat() if t.last_used_at else None,
            "activeNodesCount": int(active_token_node_counts.get(t.id, 0)),
        }
        for t in tokens
    ]

    jobs = db.query(WorkerUpgradeJobDB).order_by(WorkerUpgradeJobDB.updated_at.desc()).limit(50).all()
    doc_ids = list({j.document_id for j in jobs if j.document_id})
    doc_meta_map: Dict[str, Dict[str, Any]] = {}
    if doc_ids:
        for d in db.query(
            DocumentDB.id,
            DocumentDB.name,
            DocumentDB.total_pages,
            DocumentDB.chapters_count,
            DocumentDB.worker_status,
        ).filter(DocumentDB.id.in_(doc_ids)).all():
            doc_meta_map[d[0]] = {
                "name": d[1],
                "totalPages": int(d[2] or 0),
                "chaptersCount": int(d[3] or 0),
                "workerStatus": d[4] or "none",
            }

    pending_cnt = db.query(WorkerUpgradeJobDB).filter(WorkerUpgradeJobDB.status == "pending").count()
    claimed_cnt = db.query(WorkerUpgradeJobDB).filter(WorkerUpgradeJobDB.status == "claimed").count()
    completed_cnt = db.query(WorkerUpgradeJobDB).filter(WorkerUpgradeJobDB.status == "completed").count()
    failed_cnt = db.query(WorkerUpgradeJobDB).filter(WorkerUpgradeJobDB.status == "failed").count()

    return {
        "status": "success",
        "onlineWorkers": online_count,
        "offlineWorkers": offline_count,
        "queueSummary": {
            "pending": pending_cnt,
            "processing": claimed_cnt,
            "completed": completed_cnt,
            "failed": failed_cnt,
        },
        "nodes": serialized_nodes,
        "tokens": serialized_tokens,
        "recentJobs": [
            {
                "id": j.id,
                "documentId": j.document_id,
                "documentName": (doc_meta_map.get(j.document_id) or {}).get("name", j.document_id),
                "documentTotalPages": (doc_meta_map.get(j.document_id) or {}).get("totalPages", 0),
                "documentChaptersCount": (doc_meta_map.get(j.document_id) or {}).get("chaptersCount", 0),
                "workerStatus": (doc_meta_map.get(j.document_id) or {}).get("workerStatus", "none"),
                "status": j.status,
                "workerId": j.worker_id,
                "totalSlots": int(j.total_slots or 0),
                "progress": int(j.progress or 0),
                "stage": j.stage,
                "stageLabel": _format_worker_stage_vi(j.stage, j.status),
                "attempts": int(j.attempts or 0),
                "maxAttempts": int(j.max_attempts or 3),
                "errorMessage": j.error_message,
                "canRetry": bool(j.status in ("failed", "cancelled") and j.bundle_path and os.path.exists(j.bundle_path)),
                "createdAt": j.created_at.isoformat() if j.created_at else None,
                "updatedAt": j.updated_at.isoformat() if j.updated_at else None,
                "completedAt": j.completed_at.isoformat() if j.completed_at else None,
                "leaseExpiresAt": j.lease_expires_at.isoformat() if j.lease_expires_at else None,
            }
            for j in jobs
        ],
    }


@router.delete("/worker/admin/nodes/offline")
@router.delete("/documents/worker/admin/nodes/offline")
def clear_offline_worker_nodes(
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Dọn sạch các card máy trạm đã offline khỏi bảng theo dõi Admin."""
    _require_admin(user_info, fallback_uid=user_id)
    cutoff = _utc_now() - timedelta(seconds=NODE_OFFLINE_SECONDS)
    nodes = db.query(WorkerNodeDB).all()
    removed = 0
    for n in nodes:
        is_online = bool(n.last_heartbeat_at and n.last_heartbeat_at >= cutoff and n.status != "offline")
        if not is_online:
            db.delete(n)
            removed += 1
    db.commit()
    return {"status": "success", "removedCount": removed, "message": f"Đã dọn {removed} máy trạm offline."}


@router.post("/worker/admin/jobs/{job_id}/cancel")
@router.post("/documents/worker/admin/jobs/{job_id}/cancel")
def admin_cancel_worker_job(
    job_id: str,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Admin hủy một tác vụ Worker đang chờ hoặc bị kẹt."""
    _require_admin(user_info, fallback_uid=user_id)
    job = db.execute(select(WorkerUpgradeJobDB).filter_by(id=job_id)).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Không tìm thấy tác vụ Worker.")
    if job.status not in ("pending", "claimed"):
        return {"status": "noop", "message": f"Tác vụ đã ở trạng thái '{job.status}'."}
    now = _utc_now()
    prev_worker_id = job.worker_id
    job.status = "cancelled"
    job.stage = "cancelled_by_admin"
    job.error_message = "Admin đã hủy tác vụ từ bảng điều khiển."
    job.updated_at = now
    doc = db.execute(select(DocumentDB).filter_by(id=job.document_id)).scalar_one_or_none()
    if doc and doc.worker_status in ("queued", "processing"):
        doc.worker_status = "cancelled"
        doc.updated_at = now
    if prev_worker_id:
        node = db.execute(select(WorkerNodeDB).filter_by(id=prev_worker_id)).scalar_one_or_none()
        if node and node.current_job_id == job.id:
            node.current_job_id = None
            node.current_doc_id = None
            node.current_doc_name = None
            node.current_progress = 0
    db.commit()
    return {"status": "success", "message": "Đã hủy tác vụ Worker."}


@router.post("/worker/admin/jobs/{job_id}/retry")
@router.post("/documents/worker/admin/jobs/{job_id}/retry")
def admin_retry_worker_job(
    job_id: str,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Admin đưa tác vụ Worker bị lỗi/đã hủy quay lại hàng đợi để máy trạm xử lý lại."""
    _require_admin(user_info, fallback_uid=user_id)
    job = db.execute(select(WorkerUpgradeJobDB).filter_by(id=job_id)).scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Không tìm thấy tác vụ Worker.")
    if job.status in ("pending", "claimed"):
        return {"status": "noop", "message": "Tác vụ hiện đã nằm trong hàng đợi."}
    if not job.bundle_path or not os.path.exists(job.bundle_path):
        raise HTTPException(
            status_code=409,
            detail="Gói ảnh/trang tạm của tác vụ này đã được dọn dẹp. Vui lòng bấm 'Xử lý lại & RAG' trong Thư viện.",
        )
    now = _utc_now()
    job.status = "pending"
    job.worker_id = None
    job.lease_token = None
    job.lease_expires_at = None
    job.progress = 0
    job.stage = "queued"
    job.error_message = None
    if int(job.attempts or 0) >= int(job.max_attempts or 3):
        job.max_attempts = int(job.attempts or 0) + 1
    job.updated_at = now
    doc = db.execute(select(DocumentDB).filter_by(id=job.document_id)).scalar_one_or_none()
    if doc and (not doc.active_run_id or doc.active_run_id == job.run_id):
        doc.worker_status = "queued"
        doc.updated_at = now
    db.commit()
    return {"status": "success", "message": "Đã đưa tác vụ trở lại hàng đợi Worker."}


@router.post("/worker/admin/tokens")
@router.post("/documents/worker/admin/tokens")
def create_worker_token(
    payload: CreateWorkerTokenRequest,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Tạo token mới cho một máy Worker."""
    staff = _require_admin(user_info, fallback_uid=user_id)
    raw_token = f"qgw_{secrets.token_hex(20)}"
    tok = WorkerTokenDB(
        id=f"wtok-{uuid4().hex[:10]}",
        name=payload.name.strip(),
        token_hash=_hash_token(raw_token),
        token_prefix=raw_token[:12] + "...",
        created_by=str(staff.get("email") or staff.get("id") or "admin"),
        is_active=1,
        created_at=_utc_now(),
    )
    db.add(tok)
    db.commit()
    return {
        "status": "success",
        "tokenId": tok.id,
        "token": raw_token,
        "tokenPrefix": tok.token_prefix,
        "name": tok.name,
    }


@router.post("/worker/admin/tokens/{token_id}/revoke")
@router.post("/documents/worker/admin/tokens/{token_id}/revoke")
def revoke_worker_token(
    token_id: str,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Thu hồi tức thì Token của một máy Worker."""
    _require_admin(user_info, fallback_uid=user_id)
    tok = db.execute(select(WorkerTokenDB).filter_by(id=token_id)).scalar_one_or_none()
    if not tok:
        raise HTTPException(status_code=404, detail="Không tìm thấy Worker Token.")
    tok.is_active = 0
    db.commit()
    return {"status": "success", "message": f"Đã thu hồi Token '{tok.name}'."}
