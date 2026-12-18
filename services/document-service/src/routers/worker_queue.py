# -*- coding: utf-8 -*-
"""
Distributed Multi-Worker Queue, Atomic Claim (SKIP LOCKED / Lease Token),
Zero-Downtime RAG Swap & Worker Kit Packaging Router (`worker_queue.py`).

Cơ chế điều phối nhiều máy trạm GPU/CPU chạy song song an toàn:
1. Admin tạo Token Worker & tải gói `quizgen-worker-kit.zip` (chỉ cần giải nén & chạy 1 script).
2. Nhiều máy trạm cùng gọi `/worker/claim`:
   - PostgreSQL dùng `with_for_update(skip_locked=True)` + cập nhật điều kiện kép `status == 'pending'`.
   - Cấp `lease_token` (Fencing Token) + `lease_expires_at` = +60s.
   - Worker gửi `/worker/heartbeat` mỗi 3–5s để gia hạn lease và nhận cờ `abortCurrentJob` ngay lập tức
     nếu người dùng bấm Dừng / Xóa / Quét lại trên Web.
3. Khi Worker gửi kết quả `/worker/jobs/{job_id}/submit`:
   - Kiểm tra Fencing Token + `active_run_id` còn hiệu lực.
   - Ghép kết quả vào `raw_pages_slots.json` tại đúng `[[MEDIA_SLOT:...]]`.
   - Chạy hậu kiểm duyệt (ONNX + Gemini Policy) -> Nếu vi phạm: THU HỒI NGAY (kể cả sách đã lên Thư viện)
     + xóa DB chunks + xóa RAG vectors + xóa cache!
   - Nếu hợp lệ: Upsert toàn bộ vector mới (`silent_reindex=True`) -> Prune vector cũ (`prune-except`)
     -> 1 Transaction duy nhất thay DB Chapters/Chunks & SimHash mới!
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import secrets
import shutil
import zipfile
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
    from ..models import (
        BlockedDocumentHashDB,
        DocumentChapterDB,
        DocumentChunkDB,
        DocumentDB,
        WorkerNodeDB,
        WorkerTokenDB,
        WorkerUpgradeJobDB,
    )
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
    from models import (
        BlockedDocumentHashDB,
        DocumentChapterDB,
        DocumentChunkDB,
        DocumentDB,
        WorkerNodeDB,
        WorkerTokenDB,
        WorkerUpgradeJobDB,
    )
    from nsfw_guard import screen_raw_image_blobs
    from policy_config import get_moderation_policy
    from pre_screener import screen_document_stratified
    from storage_helpers import EXTRACTED_IMAGES_DIR, QUARANTINE_DIR, STORAGE_DIR
    from text_fingerprint import build_text_fingerprint

logger = logging.getLogger("document-service.worker_queue")

router = APIRouter(tags=["Distributed OCR/GPU Worker Queue"])

RAG_SERVICE_URL = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/")
if "rag-service" in RAG_SERVICE_URL and not os.path.exists("/.dockerenv"):
    RAG_SERVICE_URL = "http://127.0.0.1:8003"

LEASE_DURATION_SECONDS = int(os.getenv("WORKER_LEASE_SECONDS", "65"))
NODE_OFFLINE_SECONDS = int(os.getenv("WORKER_OFFLINE_SECONDS", "45"))
WORKER_KIT_SCRIPT_PATH = Path(__file__).resolve().parent.parent / "worker_kit" / "quizgen_worker.py"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class StaleWorkerSubmitError(Exception):
    """Ném ra khi job hết hạn lease hoặc tài liệu đã bị hủy/cách ly/chuyển sang run_id mới."""
    pass


def _get_worker_policy() -> Dict[str, Any]:
    """Đọc chính sách Worker động từ policy_config.get_moderation_policy() với fallback an toàn."""
    try:
        mod = get_moderation_policy()
    except Exception as exc:
        logger.warning("[WorkerPolicy] Cannot read moderation policy, using defaults: %s", exc)
        mod = {}
    try:
        lease_ttl = int(mod.get("worker_lease_ttl_seconds") or LEASE_DURATION_SECONDS or 65)
    except (TypeError, ValueError):
        lease_ttl = LEASE_DURATION_SECONDS or 65
    lease_ttl = max(30, min(600, lease_ttl))

    try:
        max_attempts = int(mod.get("worker_max_attempts") or 3)
    except (TypeError, ValueError):
        max_attempts = 3
    max_attempts = max(1, min(10, max_attempts))

    raw_retry = mod.get("worker_auto_retry_on_fail", True)
    if isinstance(raw_retry, bool):
        auto_retry = raw_retry
    else:
        auto_retry = str(raw_retry).strip().lower() not in ("0", "false", "no", "off")

    return {
        "lease_ttl": lease_ttl,
        "max_attempts": max_attempts,
        "auto_retry_on_fail": auto_retry,
    }


def _build_rag_headers(user_id: Optional[str] = None) -> Dict[str, str]:
    headers: Dict[str, str] = {}
    if user_id:
        headers["X-User-Id"] = str(user_id)
    gw_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if gw_secret:
        headers["X-Internal-Gateway-Secret"] = gw_secret
    return headers


def _delete_extracted_images(doc_id: str) -> None:
    try:
        if EXTRACTED_IMAGES_DIR.exists():
            for img_f in EXTRACTED_IMAGES_DIR.glob(f"{doc_id}_*"):
                try:
                    img_f.unlink()
                except Exception as exc:
                    logger.warning("[WorkerCleanup] Cannot unlink extracted image %s: %s", img_f, exc)
    except Exception as exc:
        logger.warning("[WorkerCleanup] Extracted images cleanup warning for %s: %s", doc_id, exc)


def _promote_healthy_sibling(db: Session, doc: DocumentDB, now: datetime) -> Optional[str]:
    eff_lineage = getattr(doc, "lineage_id", None)
    if not eff_lineage:
        return None
    healthy_sib = (
        db.query(DocumentDB)
        .filter(
            or_(DocumentDB.lineage_id == eff_lineage, DocumentDB.id == eff_lineage),
            DocumentDB.id != doc.id,
            DocumentDB.status == "ready",
        )
        .order_by(DocumentDB.version_number.desc(), DocumentDB.created_at.desc())
        .first()
    )
    if healthy_sib:
        healthy_sib.is_active_version = 1
        healthy_sib.updated_at = now
        return healthy_sib.id
    return None


def _check_fresh_job_and_doc_validity(
    db: Session,
    job_id: str,
    worker_id: str,
    lease_token: str,
    doc_id: str,
    run_id: str,
    now: datetime,
) -> Optional[str]:
    """Kiểm tra trực tiếp DB (bỏ qua cache identity map) + Redis trước khi commit swap/moderation."""
    job_row = (
        db.query(
            WorkerUpgradeJobDB.status,
            WorkerUpgradeJobDB.worker_id,
            WorkerUpgradeJobDB.lease_token,
            WorkerUpgradeJobDB.lease_expires_at,
        )
        .filter_by(id=job_id)
        .first()
    )
    if not job_row or job_row[0] != "claimed" or job_row[1] != worker_id or job_row[2] != lease_token:
        return "lease_lost_or_job_not_claimed"
    if job_row[3] is not None and job_row[3] < now:
        return "lease_expired"

    doc_row = (
        db.query(DocumentDB.status, DocumentDB.active_run_id)
        .filter_by(id=doc_id)
        .first()
    )
    if not doc_row:
        return "document_missing"
    if doc_row[0] in ("cancelled", "quarantined", "rejected_final", "appealing", "error"):
        return f"document_blocked_{doc_row[0]}"
    if doc_row[1] and doc_row[1] != run_id:
        return "active_run_id_mismatch"
    if cache.is_run_stale_or_cancelled(doc_id, run_id):
        return "cache_run_stale_or_cancelled"
    return None


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _require_admin(user_info: Optional[Dict[str, Any]], fallback_uid: str = "") -> Dict[str, Any]:
    role = str((user_info or {}).get("role") or "").strip().lower()
    uid = str((user_info or {}).get("user_id") or (user_info or {}).get("id") or fallback_uid or "").strip()
    if role != "admin" and uid not in ("admin", "usr-adm-quizgen"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Quản trị viên hệ thống mới có quyền quản lý Worker xử lý phân tán.",
        )
    return user_info or {"id": uid, "role": "admin", "email": "admin@quizgen.ai"}


def _verify_worker_token(
    db: Session,
    x_worker_token: Optional[str] = Header(default=None, alias="X-Worker-Token"),
    authorization: Optional[str] = Header(default=None),
) -> WorkerTokenDB:
    raw = (x_worker_token or "").strip()
    if not raw and authorization and authorization.lower().startswith("bearer "):
        raw = authorization[7:].strip()
    if not raw:
        raise HTTPException(status_code=401, detail="Thiếu X-Worker-Token xác thực máy trạm Worker.")
    th = _hash_token(raw)
    tok = db.query(WorkerTokenDB).filter(WorkerTokenDB.token_hash == th, WorkerTokenDB.is_active == 1).first()
    if not tok:
        raise HTTPException(status_code=401, detail="Worker Token không hợp lệ hoặc đã bị thu hồi.")
    tok.last_used_at = _utc_now()
    return tok


def _reclaim_expired_leases(db: Session) -> None:
    """Tự động thu hồi các job Worker giữ quá hạn heartbeat để máy khác nhận tiếp."""
    now = _utc_now()
    wp = _get_worker_policy()
    expired = (
        db.query(WorkerUpgradeJobDB)
        .filter(
            WorkerUpgradeJobDB.status == "claimed",
            WorkerUpgradeJobDB.lease_expires_at.isnot(None),
            WorkerUpgradeJobDB.lease_expires_at < now,
        )
        .all()
    )
    for job in expired:
        eff_max = int(job.max_attempts or wp["max_attempts"])
        if int(job.attempts or 0) >= eff_max:
            job.status = "failed"
            job.error_message = "Worker ngắt kết nối giữa chừng quá số lần thử lại tối đa."
            doc = db.execute(select(DocumentDB).filter_by(id=job.document_id)).scalar_one_or_none()
            if doc and doc.active_run_id == job.run_id:
                doc.worker_status = "failed"
        else:
            job.status = "pending"
            job.worker_id = None
            job.lease_token = None
            job.lease_expires_at = None
            job.stage = "requeued_after_lease_expiry"
            doc = db.execute(select(DocumentDB).filter_by(id=job.document_id)).scalar_one_or_none()
            if doc and doc.active_run_id == job.run_id:
                doc.worker_status = "queued"
        job.updated_at = now
    if expired:
        db.commit()


def enqueue_worker_upgrade_job(
    db: Session,
    document_id: str,
    run_id: str,
    bundle_path: str,
    scan_language: str,
    total_slots: int,
    max_attempts: Optional[int] = None,
) -> WorkerUpgradeJobDB:
    """Hủy job cũ (nếu có) và xếp gói bundle mới vào hàng đợi nâng cấp."""
    now = _utc_now()
    wp = _get_worker_policy()
    eff_max_attempts = max(1, int(max_attempts if max_attempts is not None else wp["max_attempts"]))
    db.query(WorkerUpgradeJobDB).filter(
        WorkerUpgradeJobDB.document_id == document_id,
        WorkerUpgradeJobDB.status.in_(["pending", "claimed"]),
    ).update({"status": "cancelled", "updated_at": now}, synchronize_session=False)

    doc_row = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if doc_row and (not doc_row.active_run_id or doc_row.active_run_id == run_id):
        doc_row.worker_status = "queued"
        doc_row.updated_at = now

    job = WorkerUpgradeJobDB(
        id=f"wjob-{uuid4().hex[:12]}",
        document_id=document_id,
        run_id=run_id,
        bundle_path=bundle_path,
        scan_language=scan_language or "auto",
        total_slots=int(total_slots),
        status="pending",
        attempts=0,
        max_attempts=eff_max_attempts,
        progress=0,
        stage="queued",
        created_at=now,
        updated_at=now,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def cancel_worker_jobs_for_document(db: Session, document_id: str) -> int:
    """Đánh dấu hủy ngay các job Worker của document_id để Worker bỏ qua ở heartbeat kế tiếp."""
    now = _utc_now()
    cnt = (
        db.query(WorkerUpgradeJobDB)
        .filter(
            WorkerUpgradeJobDB.document_id == document_id,
            WorkerUpgradeJobDB.status.in_(["pending", "claimed"]),
        )
        .update({"status": "cancelled", "stage": "cancelled_by_user", "updated_at": now}, synchronize_session=False)
    )
    db.commit()
    return int(cnt or 0)


# ==============================================================================
# ADMIN MANAGEMENT & KIT DOWNLOAD ENDPOINTS
# ==============================================================================

class CreateWorkerTokenRequest(BaseModel):
    name: str = Field(default="Máy trạm GPU Worker", min_length=2, max_length=120)


_STAGE_LABELS_VI = {
    "queued": "Đang chờ máy trạm nhận",
    "claimed_by_worker": "Máy trạm đã nhận việc",
    "downloading_bundle": "Đang tải gói ảnh/trang từ máy chủ",
    "loading_ocr_model": "Đang nạp model PaddleOCR",
    "loading_latex_model": "Đang nạp model RapidLaTeXOCR",
    "loading_layout_model": "Đang nạp model PP-DocLayout",
    "uploading_results": "Đang gửi kết quả & đồng bộ RAG",
    "upgraded_ready": "Đã nâng cấp OCR/LaTeX & RAG xong",
    "requeued_after_lease_expiry": "Đã trả về hàng đợi do rớt kết nối",
    "cancelled_by_user": "Đã hủy theo yêu cầu",
    "cancelled_by_admin": "Admin đã hủy tác vụ",
    "revoked_on_worker_moderation": "Thu hồi do vi phạm kiểm duyệt hậu kiểm",
}


def _format_worker_stage_vi(stage: Optional[str], status: str) -> str:
    """Chuyển mã stage kỹ thuật sang mô tả tiếng Việt dễ đọc trên Admin."""
    clean = str(stage or "").strip()
    if clean in _STAGE_LABELS_VI:
        return _STAGE_LABELS_VI[clean]
    if clean.startswith("slot_"):
        parts = clean.split("_")
        if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
            return f"Đang xử lý ảnh/trang {parts[1]}/{parts[2]}"
    if status == "completed":
        return "Đã nâng cấp OCR/LaTeX & RAG xong"
    if status == "pending":
        return "Đang chờ máy trạm nhận"
    if status == "failed":
        return "Xử lý thất bại"
    if status == "cancelled":
        return "Đã hủy"
    return clean or status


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


@router.get("/worker/admin/download-kit/download")
@router.get("/documents/worker/admin/download-kit/download")
def download_worker_kit_zip(
    request: Request,
    token_name: str = Query(default="Máy trạm GPU Worker"),
    server_url: Optional[str] = Query(default=None),
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """
    Đóng gói trọn bộ Script + Config + File `.bat`/`.sh` kèm sẵn Worker Token mới vào `quizgen-worker-kit.zip`
    để Admin tải xuống chạy được ngay trên bất kỳ máy Windows / Linux / Mac nào.
    """
    staff = _require_admin(user_info, fallback_uid=user_id)
    if not WORKER_KIT_SCRIPT_PATH.exists():
        raise HTTPException(status_code=500, detail="Không tìm thấy mã nguồn `quizgen_worker.py` trên máy chủ.")

    raw_token = f"qgw_{secrets.token_hex(20)}"
    tok = WorkerTokenDB(
        id=f"wtok-{uuid4().hex[:10]}",
        name=(token_name or "Máy trạm Worker").strip()[:120],
        token_hash=_hash_token(raw_token),
        token_prefix=raw_token[:12] + "...",
        created_by=str(staff.get("email") or staff.get("id") or "admin"),
        is_active=1,
        created_at=_utc_now(),
    )
    db.add(tok)
    db.commit()

    resolved_base = (server_url or "").strip().rstrip("/")
    if not resolved_base:
        fwd_host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
        raw_host = fwd_host or (request.headers.get("host") or "").strip()
        proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip() or request.url.scheme or "https"
        if fwd_host or (raw_host and not raw_host.startswith("document-service")):
            resolved_base = f"{proto}://{raw_host}/api/v1/documents"
        else:
            env_pub = os.getenv("PUBLIC_API_BASE_URL", "").strip().rstrip("/")
            app_pub = os.getenv("APP_PUBLIC_URL", "").strip().rstrip("/")
            if env_pub:
                resolved_base = env_pub
            elif app_pub:
                resolved_base = f"{app_pub}/api/v1/documents"
            else:
                resolved_base = "http://127.0.0.1:8000/api/v1/documents"

    cfg_payload = {
        "server_url": resolved_base,
        "worker_token": raw_token,
        "poll_interval_seconds": 5,
        "heartbeat_interval_seconds": 4,
        "prefer_gpu": True,
        "enable_latex_ocr": True,
    }
    req_txt = (
        "httpx>=0.27.0\n"
        "Pillow>=10.0.0\n"
        "numpy>=1.24.0,<2.0.0; python_version < \"3.13\"\n"
        "numpy>=2.0.0,<2.4.0; python_version >= \"3.13\"\n"
        "paddleocr>=2.7.0\n"
        "paddlepaddle>=2.6.0\n"
        "rapid-latex-ocr>=0.0.9; python_version < \"3.13\"\n"
        "onnxruntime>=1.17.0\n"
    )
    bat_txt = (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        "cd /d \"%~dp0\"\r\n"
        "echo === QuizGen AI Distributed OCR / LaTeX / GPU Worker ===\r\n"
        "echo [Info] Thu muc cai dat: \"%~dp0\"\r\n"
        "set \"PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True\"\r\n"
        "set \"DISABLE_MODEL_SOURCE_CHECK=True\"\r\n"
        "set \"PIP_NO_CACHE_DIR=1\"\r\n"
        "set \"PIP_PREFER_BINARY=1\"\r\n"
        "set \"PYTHONUTF8=1\"\r\n"
        "set \"PYTHONIOENCODING=utf-8\"\r\n"
        "if not exist \"%~dp0.tmp\" mkdir \"%~dp0.tmp\"\r\n"
        "if not exist \"%~dp0.cache\\paddlex\" mkdir \"%~dp0.cache\\paddlex\"\r\n"
        "if not exist \"%~dp0.cache\\huggingface\" mkdir \"%~dp0.cache\\huggingface\"\r\n"
        "if not exist \"%~dp0.cache\\torch\" mkdir \"%~dp0.cache\\torch\"\r\n"
        "set \"TEMP=%~dp0.tmp\"\r\n"
        "set \"TMP=%~dp0.tmp\"\r\n"
        "set \"PADDLE_PDX_CACHE_HOME=%~dp0.cache\\paddlex\"\r\n"
        "set \"HF_HOME=%~dp0.cache\\huggingface\"\r\n"
        "set \"TORCH_HOME=%~dp0.cache\\torch\"\r\n"
        "set \"PY_BIN=\"\r\n"
        "for %%V in (3.12 3.11 3.10 3.9 3.13) do (\r\n"
        "  if not defined PY_BIN (\r\n"
        "    py -%%V --version >nul 2>&1\r\n"
        "    if not errorlevel 1 set \"PY_BIN=py -%%V\"\r\n"
        "  )\r\n"
        ")\r\n"
        "if not defined PY_BIN (\r\n"
        "  python --version >nul 2>&1\r\n"
        "  if not errorlevel 1 set \"PY_BIN=python\"\r\n"
        ")\r\n"
        "if not defined PY_BIN goto :err_python\r\n"
        "%PY_BIN% -c \"import sys; sys.exit(0 if (3,9)<=sys.version_info[:2]<=(3,13) else 1)\" >nul 2>&1\r\n"
        "if errorlevel 1 goto :err_py_ver\r\n"
        "if not exist \"%~dp0.venv\\Scripts\\python.exe\" goto :create_venv\r\n"
        "\"%~dp0.venv\\Scripts\\python.exe\" -c \"import sys; sys.exit(0 if (3,9)<=sys.version_info[:2]<=(3,13) else 1)\" >nul 2>&1\r\n"
        "if not errorlevel 1 goto :check_deps\r\n"
        "echo [Canh bao] .venv cu dung phien ban Python chua tuong thich -> dang tao lai .venv bang %PY_BIN%...\r\n"
        "rmdir /s /q \"%~dp0.venv\" >nul 2>&1\r\n"
        ":create_venv\r\n"
        "echo [CAI DAT] Dang tao moi truong Python rieng tai \"%~dp0.venv\" ...\r\n"
        "%PY_BIN% -m venv \"%~dp0.venv\"\r\n"
        "if errorlevel 1 goto :err_venv\r\n"
        ":check_deps\r\n"
        "\"%~dp0.venv\\Scripts\\python.exe\" -c \"import sys, httpx, PIL, paddleocr, paddle, onnxruntime; (None if sys.version_info >= (3, 13) else __import__('rapid_latex_ocr'))\" >nul 2>&1\r\n"
        "if not errorlevel 1 goto :run_worker\r\n"
        "echo [CAI DAT] Dang cai thu vien OCR va LaTeX vao .venv - khong chiem o C...\r\n"
        "\"%~dp0.venv\\Scripts\\python.exe\" -m pip install --no-cache-dir --upgrade pip\r\n"
        "if errorlevel 1 goto :err_pip\r\n"
        "\"%~dp0.venv\\Scripts\\python.exe\" -m pip install --no-cache-dir --prefer-binary -r requirements_worker.txt\r\n"
        "if errorlevel 1 goto :err_pip\r\n"
        ":run_worker\r\n"
        "\"%~dp0.venv\\Scripts\\python.exe\" quizgen_worker.py --config worker_config.json %*\r\n"
        "set \"EXIT_CODE=%ERRORLEVEL%\"\r\n"
        "rmdir /s /q \"%~dp0.tmp\" >nul 2>&1\r\n"
        "if not \"%EXIT_CODE%\"==\"0\" echo [LOI] Worker dung voi ma loi %EXIT_CODE%.\r\n"
        "pause\r\n"
        "exit /b %EXIT_CODE%\r\n"
        ":err_python\r\n"
        "echo [LOI] May chua cai Python 3.9 - 3.12 hoac chua them Python vao PATH!\r\n"
        "pause\r\n"
        "exit /b 1\r\n"
        ":err_py_ver\r\n"
        "echo [LOI] Phien ban Python hien tai chua duoc PaddlePaddle ho tro (chi ho tro Python 3.9 - 3.13, khuyen dung 3.11/3.12):\r\n"
        "%PY_BIN% --version\r\n"
        "echo Hay cai Python 3.12 tu python.org (tich Add to PATH) hoac chay: winget install -e --id Python.Python.3.12\r\n"
        "pause\r\n"
        "exit /b 1\r\n"
        ":err_venv\r\n"
        "echo [LOI] Khong tao duoc moi truong ao .venv!\r\n"
        "pause\r\n"
        "exit /b 1\r\n"
        ":err_pip\r\n"
        "echo [LOI] Cai dat thu vien that bai! Kiem tra mang, o dia hoac phien ban Python (khuyen dung Python 3.9 - 3.12).\r\n"
        "rmdir /s /q \"%~dp0.tmp\" >nul 2>&1\r\n"
        "pause\r\n"
        "exit /b 1\r\n"
    )
    sh_txt = (
        "#!/usr/bin/env bash\n"
        "set -e\n"
        "cd \"$(dirname \"$0\")\"\n"
        "WORKER_DIR=\"$(pwd)\"\n"
        "export PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True\n"
        "export DISABLE_MODEL_SOURCE_CHECK=True\n"
        "export PIP_NO_CACHE_DIR=1\n"
        "export PIP_PREFER_BINARY=1\n"
        "mkdir -p \"$WORKER_DIR/.tmp\" \"$WORKER_DIR/.cache/paddlex\" \"$WORKER_DIR/.cache/huggingface\" \"$WORKER_DIR/.cache/torch\"\n"
        "export TMPDIR=\"$WORKER_DIR/.tmp\"\n"
        "export PADDLE_PDX_CACHE_HOME=\"$WORKER_DIR/.cache/paddlex\"\n"
        "export HF_HOME=\"$WORKER_DIR/.cache/huggingface\"\n"
        "export TORCH_HOME=\"$WORKER_DIR/.cache/torch\"\n"
        "PY_BIN=\"python3\"\n"
        "for cand in python3.12 python3.11 python3.10 python3.9 python3.13 python3; do\n"
        "  if command -v \"$cand\" >/dev/null 2>&1; then\n"
        "    if \"$cand\" -c 'import sys; sys.exit(0 if (3,9)<=sys.version_info[:2]<=(3,13) else 1)' 2>/dev/null; then\n"
        "      PY_BIN=\"$cand\"\n"
        "      break\n"
        "    fi\n"
        "  fi\n"
        "done\n"
        "if [ ! -x \"$WORKER_DIR/.venv/bin/python\" ]; then\n"
        "  \"$PY_BIN\" -m venv \"$WORKER_DIR/.venv\"\n"
        "fi\n"
        "\"$WORKER_DIR/.venv/bin/python\" -c \"import sys, httpx, PIL, paddleocr, paddle, onnxruntime; (None if sys.version_info >= (3, 13) else __import__('rapid_latex_ocr'))\" 2>/dev/null || {\n"
        "  \"$WORKER_DIR/.venv/bin/python\" -m pip install --no-cache-dir --upgrade pip\n"
        "  \"$WORKER_DIR/.venv/bin/python\" -m pip install --no-cache-dir --prefer-binary -r requirements_worker.txt\n"
        "}\n"
        "\"$WORKER_DIR/.venv/bin/python\" quizgen_worker.py --config worker_config.json \"$@\"\n"
    )
    readme_txt = (
        "HƯỚNG DẪN CÀI ĐẶT & ĐẶT THƯ MỤC WORKER QUIZGEN AI\n"
        "1. Vị trí nên đặt thư mục:\n"
        "   - Nên giải nén sang ổ đĩa còn nhiều dung lượng trống (VD: D:\\QuizGenWorker),\n"
        "     tránh để ở C:\\ nếu ổ C sắp đầy (bộ thư viện CUDA + model OCR cần khoảng 6–8 GB).\n"
        "2. Cách chạy (1 chạm, cô lập hoàn toàn trong thư mục đã giải nén):\n"
        "   - Windows: Double-click `start_worker.bat`.\n"
        "   - Linux/Mac: chạy `chmod +x start_worker.sh && ./start_worker.sh`.\n"
        "   - Script tự tạo `.venv`, `.tmp`, `.cache` ngay tại thư mục chứa nó và bật `PIP_NO_CACHE_DIR=1`,\n"
        "     nên nếu đặt ở ổ D: thì toàn bộ ~6–8 GB thư viện & model sẽ nằm trên ổ D:, không tốn ổ C:.\n"
        "3. Nếu muốn chuyển thư mục sang ổ đĩa khác:\n"
        "   - Chuyển TRƯỚC khi chạy lần đầu: cắt/dán bình thường, không mất gì.\n"
        "   - Chuyển SAU khi đã cài `.venv`: cắt/dán thư mục sang ổ mới, xóa thư mục `.venv` cũ rồi\n"
        "     bấm chạy lại `start_worker.bat` để dựng lại `.venv` đúng đường dẫn mới\n"
        "     (file `worker_config.json` + Token kết nối vẫn giữ nguyên, không mất).\n"
        "4. Tùy chọn thêm (truyền sau `start_worker.bat` hoặc `quizgen_worker.py`):\n"
        "   - `--setup-gpu`  : Ép thử cài/nâng cấp lại CUDA (`onnxruntime-gpu` + `paddlepaddle-gpu`).\n"
        "   - `--require-gpu`: Chặn chạy nếu máy không sẵn sàng NVIDIA CUDA.\n"
        "5. Kiểm tra kết nối & hàng đợi tại Admin Portal -> Hạ tầng & Tác vụ.\n"
    )

    z_buf = io.BytesIO()
    with zipfile.ZipFile(z_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("quizgen_worker.py", WORKER_KIT_SCRIPT_PATH.read_text(encoding="utf-8"))
        zf.writestr("worker_config.json", json.dumps(cfg_payload, ensure_ascii=False, indent=2))
        zf.writestr("requirements_worker.txt", req_txt)
        zf.writestr("start_worker.bat", bat_txt)
        zf.writestr("start_worker.sh", sh_txt)
        zf.writestr("README_WORKER.txt", readme_txt)

    return Response(
        content=z_buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="quizgen-worker-kit.zip"'},
    )


# ==============================================================================
# DISTRIBUTED WORKER PROTOCOL ENDPOINTS (X-Worker-Token Auth)
# ==============================================================================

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
        if job and job.status == "completed":
            # Tác vụ vừa nộp xong: không phát tín hiệu ABORT nhầm lẫn trong nhịp heartbeat kế tiếp
            node.current_job_id = None
            node.current_doc_id = None
            node.current_doc_name = None
            node.current_progress = 0
        elif not job or job.status != "claimed" or (payload.lease_token and job.lease_token != payload.lease_token):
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
    for cand in candidate_jobs:
        doc = db.execute(select(DocumentDB).filter_by(id=cand.document_id)).scalar_one_or_none()
        if (
            not doc
            or doc.status in ("cancelled", "quarantined", "rejected_final", "appealing", "error")
            or (doc.active_run_id and doc.active_run_id != cand.run_id)
            or not cand.bundle_path
            or not os.path.exists(cand.bundle_path)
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
    if not job.bundle_path or not os.path.exists(job.bundle_path):
        raise HTTPException(status_code=404, detail="Gói dữ liệu bundle không còn tồn tại.")
    return FileResponse(
        path=job.bundle_path,
        media_type="application/zip",
        filename=Path(job.bundle_path).name,
    )


def _atomic_zero_downtime_swap_and_moderate(
    db: Session,
    job: WorkerUpgradeJobDB,
    doc: DocumentDB,
    slot_results: Dict[str, Dict[str, Any]],
    cropped_figures_map: Dict[str, bytes],
    audit_images_map: Optional[Dict[str, bytes]] = None,
) -> Dict[str, Any]:
    """
    Ghép kết quả Worker vào đúng `[[MEDIA_SLOT:...]]`, hậu kiểm duyệt (thu hồi ngay nếu vi phạm),
    hoặc Upsert RAG mới -> Prune RAG cũ -> Atomic Swap PostgreSQL Transaction.
    """
    now = _utc_now()
    stale_reason = _check_fresh_job_and_doc_validity(
        db=db,
        job_id=job.id,
        worker_id=str(job.worker_id or ""),
        lease_token=str(job.lease_token or ""),
        doc_id=doc.id,
        run_id=job.run_id,
        now=now,
    )
    if stale_reason:
        raise StaleWorkerSubmitError(f"Job/document stale before patch: {stale_reason}")

    merged_pages = apply_worker_patch_to_slots(
        document_id=doc.id,
        run_id=job.run_id,
        slot_results=slot_results,
        cropped_figures_map=cropped_figures_map,
    )
    if not merged_pages:
        raise ValueError("Không đọc được bản lưu đệm vị trí `raw_pages_slots.json` hoặc sai phiên bản runId.")

    page_texts = [str(p.get("text") or "") for p in merged_pages]
    full_text = "\n".join(page_texts).strip()
    if len(full_text) < 20:
        raise ValueError("Nội dung sau nâng cấp Worker quá ngắn.")

    # BẮT BUỘC: Hậu kiểm duyệt đầy đủ cả CHỮ (Tesseract/PaddleOCR) lẫn ẢNH (`cropped_figures_map`) từ Worker
    try:
        mod_pol = get_moderation_policy()
        ai_mod_enabled = bool(mod_pol.get("ai_moderation_enabled", True))
        nsfw_mod_enabled = bool(mod_pol.get("nsfw_guard_enabled", True))
    except Exception:
        ai_mod_enabled = True
        nsfw_mod_enabled = True
    screen_res = screen_document_stratified(
        b"",
        ext=Path(doc.name or "doc.pdf").suffix.lstrip(".").lower() or "pdf",
        filename=doc.name or "document",
        current_author=None,
        skip_ai=not ai_mod_enabled,
        parsed_pages_override=page_texts,
    )
    nsfw_scan_map = audit_images_map if audit_images_map else cropped_figures_map
    if screen_res.get("passed", True) and nsfw_mod_enabled and nsfw_scan_map:
        img_screen_res = screen_raw_image_blobs(
            nsfw_scan_map,
            filename=doc.name or "document",
            skip_ai=not ai_mod_enabled,
        )
        if not img_screen_res.get("passed", True):
            screen_res = img_screen_res
    if not screen_res.get("passed", True):
        # Kiểm tra lại trạng thái mới nhất trước khi commit thu hồi
        stale_before_revoke = _check_fresh_job_and_doc_validity(
            db=db,
            job_id=job.id,
            worker_id=str(job.worker_id or ""),
            lease_token=str(job.lease_token or ""),
            doc_id=doc.id,
            run_id=job.run_id,
            now=_utc_now(),
        )
        if stale_before_revoke:
            raise StaleWorkerSubmitError(f"Job/document stale before moderation revoke: {stale_before_revoke}")

        base_reason = screen_res.get("moderation_reason") or "Phát hiện nội dung vi phạm sau khi Worker bóc tách sâu."
        mod_cat = screen_res.get("moderation_category") or "unrelated_junk"
        warning_suffix = ""
        if not bool(screen_res.get("skip_strike")):
            try:
                enf = record_violation_and_enforce(
                    db=db,
                    cache_client=cache,
                    user_id=doc.user_id,
                    user_email=None,
                    role="lecturer",
                    document_id=doc.id,
                    filename=doc.name or doc.id,
                    violation_type=mod_cat,
                    severity=screen_res.get("severity") or "high",
                    detail=base_reason,
                )
                if isinstance(enf, dict) and enf.get("warningMessage"):
                    warning_suffix = f"\n{enf['warningMessage']}"
            except Exception as enf_err:
                logger.warning("[WorkerModeration] record_violation_and_enforce failed for %s: %s", doc.id, enf_err)

        full_rej_msg = f"{base_reason}{warning_suffix}"
        now_rev = _utc_now()
        # Thu hồi ngay lập tức — kể cả khi giáo trình đã chia sẻ lên Thư viện công khai!
        doc.is_shared = 0
        doc.sharing_scope = "private"
        doc.is_approved = 0
        doc.is_active_version = 0
        doc.status = "quarantined"
        doc.progress = 0
        doc.worker_status = "revoked"
        doc.moderation_status = "quarantined"
        doc.moderation_category = mod_cat
        doc.moderation_confidence = int(screen_res.get("moderation_confidence") or 88)
        doc.moderation_reason = full_rej_msg
        doc.error_message = full_rej_msg
        doc.updated_at = now_rev

        _promote_healthy_sibling(db, doc, now_rev)

        if doc.file_path and os.path.exists(doc.file_path):
            try:
                QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
                src_p = Path(doc.file_path)
                q_dest = QUARANTINE_DIR / f"{doc.id}_{src_p.name}"
                if src_p.resolve() != q_dest.resolve():
                    shutil.move(str(src_p), str(q_dest))
                    doc.quarantine_path = str(q_dest)
                    doc.file_path = str(q_dest)
            except Exception as mv_err:
                logger.warning("[WorkerModeration] Quarantine move warning for %s: %s", doc.id, mv_err)

        text_fp = build_text_fingerprint(full_text)
        if doc.file_hash:
            existing_bh = db.execute(select(BlockedDocumentHashDB).filter_by(file_hash=doc.file_hash)).scalar_one_or_none()
            if not existing_bh:
                db.add(
                    BlockedDocumentHashDB(
                        file_hash=doc.file_hash,
                        filename=doc.name,
                        category=doc.moderation_category or "unrelated_junk",
                        reason=doc.moderation_reason,
                        blocked_by="worker_post_ocr_gate",
                        text_simhash=text_fp.get("simhash") or None,
                        text_shingles=text_fp.get("shingles") or None,
                        created_at=now_rev,
                    )
                )

        db.query(DocumentChunkDB).filter_by(document_id=doc.id).delete()
        db.query(DocumentChapterDB).filter_by(document_id=doc.id).delete()
        job.status = "completed"
        job.stage = "revoked_moderation_violation"
        job.progress = 100
        job.completed_at = now_rev
        job.updated_at = now_rev
        db.commit()

        _delete_extracted_images(doc.id)
        try:
            cache.clear_document_cache(doc.id)
            with httpx.Client(timeout=15.0) as client:
                client.delete(
                    f"{RAG_SERVICE_URL}/vectors/document/{doc.id}",
                    headers=_build_rag_headers(doc.user_id),
                )
        except Exception as clean_err:
            logger.warning("[WorkerModeration] RAG/cache cleanup warning for %s: %s", doc.id, clean_err)
        cleanup_worker_artifacts(doc.id, job.bundle_path)
        return {"action": "revoked", "reason": doc.moderation_reason}

    # Cắt lại chunk theo cấu trúc trang & hình mới (mã chunk mang hậu tố -w{attempts} để upsert không đè chéo)
    chunks, chapters_metadata = TextChunker.chunk_by_semantic_blocks(merged_pages, doc.id)
    ver_suffix = f"w{int(job.attempts or 1)}_{uuid4().hex[:4]}"
    page_imgs_lookup = {int(p.get("page_number") or idx + 1): list(p.get("images") or []) for idx, p in enumerate(merged_pages)}

    prepared_chunks: List[Dict[str, Any]] = []
    for idx_c, c in enumerate(chunks):
        new_cid = f"{doc.id}_{ver_suffix}_c{idx_c + 1:04d}"
        c_text = UniversalFontEngine.sanitize_control_chars(str(c.get("text") or ""))
        p_num = int(c.get("page_number") or 1)
        prepared_chunks.append({
            "chunk_id": new_cid,
            "document_id": doc.id,
            "page_number": p_num,
            "chapter": UniversalFontEngine.sanitize_control_chars(str(c.get("chapter") or "Nội dung chung")),
            "text": c_text,
            "char_count": len(c_text),
            "images": [],
            "associated_images": [],
        })
    TextChunker.assign_images_to_chunks(prepared_chunks, page_imgs_lookup)

    old_chunk_ids = [
        str(r[0]) for r in db.query(DocumentChunkDB.id).filter_by(document_id=doc.id).all() if r and r[0]
    ]

    # Zero-Downtime RAG Swap:
    # 1) Upsert toàn bộ chunks mới với silent_reindex=True, replace_existing=False + chunk_offset
    headers = _build_rag_headers(doc.user_id)
    rag_ok = False
    rag_err_msg = ""
    rag_batch_size = 180
    try:
        with httpx.Client(timeout=300.0) as client:
            all_batches_ok = True
            for b_start in range(0, len(prepared_chunks), rag_batch_size):
                b_slice = prepared_chunks[b_start:b_start + rag_batch_size]
                resp = client.post(
                    f"{RAG_SERVICE_URL}/index-chunks",
                    headers=headers,
                    json={
                        "document_id": doc.id,
                        "chunks": b_slice,
                        "chunk_offset": b_start,
                        "replace_existing": False,
                        "silent_reindex": True,
                    },
                )
                if resp.status_code != 200:
                    all_batches_ok = False
                    rag_err_msg = f"/index-chunks HTTP {resp.status_code}: {resp.text[:240]}"
                    break

            if all_batches_ok:
                keep_ids = [c["chunk_id"] for c in prepared_chunks]
                prune_resp = client.post(
                    f"{RAG_SERVICE_URL}/vectors/document/{doc.id}/prune-except",
                    headers=headers,
                    json={"keep_ids": keep_ids},
                )
                if prune_resp.status_code == 200:
                    rag_ok = True
                else:
                    rag_err_msg = f"/prune-except HTTP {prune_resp.status_code}: {prune_resp.text[:240]}"
    except Exception as rag_err:
        rag_err_msg = str(rag_err)
        logger.warning("[WorkerSwap] RAG silent reindex error for %s: %s", doc.id, rag_err)
        rag_ok = False

    if not rag_ok:
        # Không để lại vector trùng lặp nếu /index-chunks hoặc /prune-except thất bại
        if old_chunk_ids:
            try:
                with httpx.Client(timeout=30.0) as client:
                    client.post(
                        f"{RAG_SERVICE_URL}/vectors/document/{doc.id}/prune-except",
                        headers=headers,
                        json={"keep_ids": old_chunk_ids},
                    )
            except Exception as rollback_rag_err:
                logger.warning("[WorkerSwap] Failed to prune partial new vectors for %s: %s", doc.id, rollback_rag_err)
        raise RuntimeError(f"RAG swap thất bại ({rag_err_msg or 'unknown'}), hủy commit để tránh trùng lặp vector.")

    # Kiểm tra lại lease / active_run_id / doc.status ngay trước Transaction commit thay thế DB chunks
    stale_before_commit = _check_fresh_job_and_doc_validity(
        db=db,
        job_id=job.id,
        worker_id=str(job.worker_id or ""),
        lease_token=str(job.lease_token or ""),
        doc_id=doc.id,
        run_id=job.run_id,
        now=_utc_now(),
    )
    if stale_before_commit:
        if old_chunk_ids and not stale_before_commit.startswith("active_run_id_mismatch"):
            try:
                with httpx.Client(timeout=30.0) as client:
                    client.post(
                        f"{RAG_SERVICE_URL}/vectors/document/{doc.id}/prune-except",
                        headers=headers,
                        json={"keep_ids": old_chunk_ids},
                    )
            except Exception as prune_err:
                logger.warning("[WorkerSwap] Stale rollback prune warning for %s: %s", doc.id, prune_err)
        raise StaleWorkerSubmitError(f"Job/document stale before DB chunk swap commit: {stale_before_commit}")

    text_fp = build_text_fingerprint(full_text)
    now_commit = _utc_now()
    # 2) Atomic PostgreSQL Transaction: thay ChapterDB & ChunkDB trong 1 phiên
    db.query(DocumentChunkDB).filter_by(document_id=doc.id).delete()
    db.query(DocumentChapterDB).filter_by(document_id=doc.id).delete()
    db.flush()

    db.add_all([
        DocumentChapterDB(
            id=f"ch-{doc.id}-{ver_suffix}-{ch['chapter_index']}",
            document_id=doc.id,
            chapter_index=ch["chapter_index"],
            title=UniversalFontEngine.sanitize_control_chars(str(ch["title"] or ""))[:250],
            page_start=ch["page_start"],
            page_end=ch["page_end"],
        )
        for ch in chapters_metadata
    ])
    db.add_all([
        DocumentChunkDB(
            id=c["chunk_id"],
            document_id=doc.id,
            page_number=c["page_number"],
            chapter=c["chapter"][:250],
            char_count=c["char_count"],
            text_snippet=c["text"],
            images_json=json.dumps(c["images"]) if c["images"] else None,
        )
        for c in prepared_chunks
    ])

    doc.total_pages = len(merged_pages)
    doc.chapters_count = len(chapters_metadata)
    if text_fp.get("simhash"):
        doc.text_simhash = text_fp["simhash"]
    if text_fp.get("shingles"):
        doc.text_shingles = text_fp["shingles"]
    doc.worker_status = "completed"
    doc.updated_at = now_commit

    job.status = "completed"
    job.progress = 100
    job.stage = "upgraded_ready"
    job.completed_at = now_commit
    job.updated_at = now_commit
    db.commit()

    try:
        cache.clear_document_cache(doc.id)
    except Exception as cache_err:
        logger.warning("[WorkerSwap] Cache clear warning for %s: %s", doc.id, cache_err)
    cleanup_worker_artifacts(doc.id, job.bundle_path)
    return {
        "action": "upgraded",
        "chunksCount": len(prepared_chunks),
        "chaptersCount": len(chapters_metadata),
        "ragUpdated": rag_ok,
        "workerStatus": doc.worker_status,
        "completedAt": now_commit.isoformat(),
    }


@router.post("/worker/jobs/{job_id}/submit")
@router.post("/documents/worker/jobs/{job_id}/submit")
def worker_submit_result_bundle(
    job_id: str,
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
        db.commit()
        raise HTTPException(status_code=400, detail=job.error_message)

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
