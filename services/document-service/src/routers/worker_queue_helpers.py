# -*- coding: utf-8 -*-
"""Shared helpers, policy, auth & queue ops for distributed Worker Queue."""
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
    """Tự động thu hồi các job Worker giữ quá hạn heartbeat (atomic update, tránh đè job vừa xong)."""
    now = _utc_now()
    wp = _get_worker_policy()
    stmt = (
        select(WorkerUpgradeJobDB)
        .where(
            WorkerUpgradeJobDB.status == "claimed",
            WorkerUpgradeJobDB.lease_expires_at.isnot(None),
            WorkerUpgradeJobDB.lease_expires_at < now,
        )
    )
    try:
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update(skip_locked=True)
    except Exception:
        pass
    expired = db.execute(stmt).scalars().all()
    changed = False
    for job in expired:
        eff_max = int(job.max_attempts or wp["max_attempts"])
        is_exhausted = int(job.attempts or 0) >= eff_max
        values = (
            {
                "status": "failed",
                "error_message": "Worker ngắt kết nối giữa chừng quá số lần thử lại tối đa.",
                "updated_at": now,
            }
            if is_exhausted
            else {
                "status": "pending",
                "worker_id": None,
                "lease_token": None,
                "lease_expires_at": None,
                "stage": "requeued_after_lease_expiry",
                "updated_at": now,
            }
        )
        updated = (
            db.query(WorkerUpgradeJobDB)
            .filter(
                WorkerUpgradeJobDB.id == job.id,
                WorkerUpgradeJobDB.status == "claimed",
                WorkerUpgradeJobDB.lease_expires_at.isnot(None),
                WorkerUpgradeJobDB.lease_expires_at < now,
            )
            .update(values, synchronize_session=False)
        )
        if updated == 1:
            changed = True
            doc = db.execute(select(DocumentDB).filter_by(id=job.document_id)).scalar_one_or_none()
            if doc and doc.active_run_id == job.run_id:
                doc.worker_status = "failed" if is_exhausted else "queued"
    if changed:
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
    "finalizing_swap": "Đang hoàn tất đồng bộ dữ liệu RAG",
    "upgraded_ready": "Đã nâng cấp OCR/LaTeX & RAG xong",
    "requeued_after_lease_expiry": "Đã trả về hàng đợi do rớt kết nối",
    "cancelled_by_user": "Đã hủy theo yêu cầu",
    "cancelled_by_admin": "Admin đã hủy tác vụ",
    "revoked_on_worker_moderation": "Thu hồi do vi phạm kiểm duyệt hậu kiểm",
    "revoked_moderation_violation": "Thu hồi do vi phạm kiểm duyệt hậu kiểm",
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
