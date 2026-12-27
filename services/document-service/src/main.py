import gc
import hmac
import os
import re
import html
import shutil
import tempfile
import time
import asyncio
from contextlib import asynccontextmanager
import threading
import hashlib
import json
import logging
import unicodedata
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, List, Dict, Optional, Any, Literal
import uuid
from uuid import uuid4

logger = logging.getLogger("document-service")

from fastapi import BackgroundTasks, FastAPI, File, Form, Header, HTTPException, UploadFile, Depends, Query, status, Body, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy import select, or_, text
import httpx
import sqlite3

from .database import engine, Base, get_db, SessionLocal
from .models import (
    DocumentDB,
    DocumentChapterDB,
    DocumentChunkDB,
    DocumentAbuseLogDB,
    BlockedDocumentHashDB,
    DocumentReportDB,
    WorkerTokenDB,
    WorkerNodeDB,
    WorkerUpgradeJobDB,
)
from .parser import DocumentParser, DocumentProcessingCancelled
from .font_engine import UniversalFontEngine
from .chunker import TextChunker, EmptyChunksException
from .metadata_extractor import extract_textbook_metadata_with_ai, _heuristic_extract_metadata, is_valid_university
from .cache import cache
from .auth import get_current_user_id, get_optional_user_id, get_optional_user_info, _is_trusted_gateway
from .pre_screener import (
    check_structural_gate,
    screen_fast_pre_ocr_gate,
    screen_document_stratified,
)

_ORIGINAL_CHECK_STRUCTURAL_GATE = check_structural_gate
from .visual_scan_gate import (
    CONFIRM_OCR_THRESHOLD_PAGES,
    MAX_OCR_REQUIRED_PAGES,
    estimate_ocr_duration,
    extract_docx_media_profile,
    inspect_pdf_ocr_and_visual_profile,
    screen_visual_document_with_gemini,
)
from .nsfw_guard import screen_embedded_images_safety
from .bundle_builder import build_and_save_worker_bundle, cleanup_worker_artifacts
from .text_fingerprint import build_text_fingerprint, is_similar_text
from .policy_config import get_tier_policy, get_moderation_policy
from .abuse_guard import check_upload_allowed, record_violation_and_enforce, EXEMPT_ROLES
from .batch_reprocess import get_document_reprocess_lock

try:
    from dotenv import load_dotenv
    load_dotenv()
    root_env = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../.env"))
    if os.path.exists(root_env):
        load_dotenv(root_env)
except Exception:
    pass

app = FastAPI(
    title="QuizGen AI - Document Service",
    description="Microservice bóc tách giáo trình PDF/Word, phân đoạn ngữ nghĩa và liên kết RAG",
    version="1.0.0"
)

RAG_SERVICE_URL = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003")
if "rag-service" in RAG_SERVICE_URL and not os.path.exists("/.dockerenv"):
    RAG_SERVICE_URL = "http://127.0.0.1:8003"

MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", "100"))
RAG_HTTP_TIMEOUT_SECONDS = float(os.getenv("RAG_HTTP_TIMEOUT_SECONDS", "600"))
from .storage_helpers import (
    STORAGE_DIR, QUARANTINE_DIR, EXTRACTED_IMAGES_DIR, QUESTION_ATTACHMENTS_DIR,
    FORUM_ATTACHMENTS_DIR, QGROUP_ATTACHMENTS_DIR, _format_file_size,
    PAYMENT_DB_PATH, AUTH_DB_PATH
)
DATA_DIR = STORAGE_DIR.parent
TMP_UPLOAD_DIR = STORAGE_DIR / ".tmp_uploads"
TMP_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
from .routers import qgroups as qgroups_router, friends as friends_router, forum as forum_router
from .share_email_helper import (
    is_valid_email,
    parse_recipient_emails,
    send_textbook_share_emails,
    MAX_EMAIL_RECIPIENTS_BATCH,
)


# [SCRUM-99] Tách làn điều phối bảo vệ server 2 vCPU:
# - Làn Nhanh (`fast_semaphore`): DOCX/TXT/PDF văn bản chuẩn
# - Làn OCR (`ocr_semaphore = 1`): Tối đa 1 job OCR nặng chạy tuần tự, luôn chừa 1 nhân CPU cho web/DB
MAX_CONCURRENT_PIPELINES = int(os.getenv("MAX_CONCURRENT_PIPELINES", "3"))
MAX_CONCURRENT_OCR_PIPELINES = int(os.getenv("MAX_CONCURRENT_OCR_PIPELINES", "1"))
pipeline_semaphore = threading.Semaphore(MAX_CONCURRENT_PIPELINES)
ocr_pipeline_semaphore = threading.Semaphore(MAX_CONCURRENT_OCR_PIPELINES)
screening_semaphore = threading.Semaphore(int(os.getenv("MAX_CONCURRENT_SCREENINGS", "6")))
_doc_id_alloc_lock = threading.Lock()
_ocr_confirm_lock = threading.RLock()
_ocr_active_counter_lock = threading.Lock()
_ocr_jobs_in_flight = 0
_last_lazy_ttl_cleanup_ts = 0.0


def _require_admin(user_info: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    role = ((user_info or {}).get("role") or "").strip().lower()
    uid = (user_info or {}).get("user_id") or (user_info or {}).get("id") or ""
    if role != "admin" and uid not in ("admin", "usr-adm-quizgen"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ quản trị viên mới có quyền thực hiện thao tác này.",
        )
    return user_info or {}


def _rag_internal_headers(user_id: Optional[str] = None) -> Dict[str, str]:
    headers: Dict[str, str] = {}
    secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if secret:
        headers["X-Internal-Gateway-Secret"] = secret
    if user_id:
        headers["X-User-Id"] = str(user_id)
    return headers



def get_user_plan_tier(user_id: str, email: Optional[str] = None) -> str:
    """Thẩm định gói cước thực tế của người dùng (hỗ trợ cả scoped_user_id dạng __staff / __stu): PRO_MONTH, PRO_YEAR, ENTERPRISE hoặc FREE."""
    import sys as _sys
    _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    if _repo_root not in _sys.path:
        _sys.path.insert(0, _repo_root)
    from shared.db_compat import open_db_connection, resolve_canonical_account_ids

    canonical_uid, candidate_uids, user_row = resolve_canonical_account_ids(
        user_id,
        email=email,
        auth_db_path=str(AUTH_DB_PATH),
    )
    lookup_uids = [u for u in candidate_uids if u] or ([user_id] if user_id else [])
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)

    # 1. Kiểm tra subscription đang active trong payments (khớp cả base user_id lẫn scoped_user_id)
    try:
        conn = open_db_connection(PAYMENT_DB_PATH, search_path="payments,public", readonly=True, timeout=3.0)
        if conn:
            row = None
            try:
                if lookup_uids:
                    cursor = conn.cursor()
                    ph = ",".join("?" for _ in lookup_uids)
                    cursor.execute(
                        f"""
                        SELECT plan_code, status, expires_at FROM subscriptions
                        WHERE user_id IN ({ph}) AND status = 'active'
                        ORDER BY created_at DESC LIMIT 1
                        """,
                        tuple(lookup_uids),
                    )
                    row = cursor.fetchone()
            finally:
                conn.close()
            if row:
                exp = row["expires_at"]
                not_expired = True
                if exp:
                    try:
                        exp_time = exp if isinstance(exp, datetime) else datetime.fromisoformat(str(exp).replace("Z", "").replace("+00:00", ""))
                        if now_naive > exp_time.replace(tzinfo=None):
                            not_expired = False
                    except Exception:
                        pass
                if not_expired:
                    code = (row["plan_code"] or "").strip().upper()
                    if code in ["PRO", "STANDARD"]:
                        return "PRO_MONTH"
                    if code:
                        return code
    except Exception:
        pass

    # 2. Kiểm tra plan_tier trong bảng auth.users theo canonical_uid
    try:
        row = user_row
        if row is None and canonical_uid:
            conn = open_db_connection(AUTH_DB_PATH, search_path="auth,public", readonly=True, timeout=3.0)
            if conn:
                try:
                    cursor = conn.cursor()
                    cursor.execute("SELECT email, role, plan_tier, plan_expires_at FROM users WHERE id = ?", (canonical_uid,))
                    fetched = cursor.fetchone()
                    if fetched:
                        row = dict(fetched)
                finally:
                    conn.close()
        if row:
            u_email = (row.get("email") or "").strip().lower()
            raw_tier = (row.get("plan_tier") or "").strip().upper()
            if raw_tier in ["PRO", "STANDARD"]:
                raw_tier = "PRO_MONTH"

            if raw_tier == "FREE":
                return "FREE"

            if u_email == "quizgen.ai.team@gmail.com" and not raw_tier:
                return "PRO_YEAR"

            exp = row.get("plan_expires_at")
            if exp:
                try:
                    exp_time = exp if isinstance(exp, datetime) else datetime.fromisoformat(str(exp).replace("Z", "").replace("+00:00", ""))
                    if now_naive > exp_time.replace(tzinfo=None):
                        return "FREE"
                except Exception:
                    pass
            if raw_tier:
                try:
                    p_conn = open_db_connection(PAYMENT_DB_PATH, search_path="payments,public", readonly=True, timeout=2.0)
                    if p_conn:
                        try:
                            p_row = p_conn.execute(
                                "SELECT code FROM plans WHERE UPPER(code) = ? LIMIT 1",
                                (raw_tier,),
                            ).fetchone()
                            if p_row and p_row[0]:
                                return str(p_row[0]).strip().upper()
                        finally:
                            p_conn.close()
                except Exception:
                    pass
                return raw_tier
    except Exception:
        pass

    return "FREE"


def startup_db():
    """Tự động khởi tạo bảng cơ sở dữ liệu nếu chưa tồn tại và nâng cấp schema nếu thiếu cột"""
    try:
        Base.metadata.create_all(bind=engine)
        ts_type = "TIMESTAMP" if str(engine.url).startswith("postgresql") else "DATETIME"
        for tbl, col, col_def in [
            ("documents", "is_approved", "INTEGER DEFAULT 0"),
            ("documents", "approved_by", "VARCHAR(100)"),
            ("documents", "approved_at", ts_type),
            ("documents", "usage_count", "INTEGER DEFAULT 0"),
            ("documents", "subject", "VARCHAR(150)"),
            ("documents", "major", "VARCHAR(150)"),
            ("documents", "faculty", "VARCHAR(150)"),
            ("documents", "university", "VARCHAR(200)"),
            ("documents", "academic_level", "VARCHAR(80)"),
            ("documents", "scan_language", "VARCHAR(20) DEFAULT 'auto'"),
            ("documents", "moderation_status", "VARCHAR(30) DEFAULT 'pending'"),
            ("documents", "moderation_category", "VARCHAR(60)"),
            ("documents", "moderation_reason", "TEXT"),
            ("documents", "moderation_confidence", "INTEGER"),
            ("documents", "quarantine_path", "VARCHAR(500)"),
            ("documents", "appeal_status", "VARCHAR(30)"),
            ("documents", "appeal_reason", "TEXT"),
            ("documents", "appealed_at", ts_type),
            ("documents", "reviewed_by", "VARCHAR(150)"),
            ("documents", "reviewed_at", ts_type),
            ("documents", "admin_review_note", "TEXT"),
            ("documents", "lineage_id", "VARCHAR(50)"),
            ("documents", "version_number", "INTEGER DEFAULT 1"),
            ("documents", "is_active_version", "INTEGER DEFAULT 1"),
            ("documents", "version_note", "VARCHAR(300)"),
            ("documents", "text_simhash", "VARCHAR(20)"),
            ("documents", "text_shingles", "TEXT"),
            ("documents", "ocr_meta_json", "TEXT"),
            ("documents", "similar_meta_json", "TEXT"),
            ("documents", "active_run_id", "VARCHAR(40)"),
            ("documents", "worker_status", "VARCHAR(30) DEFAULT 'none'"),
            ("blocked_file_hashes", "text_simhash", "VARCHAR(20)"),
            ("blocked_file_hashes", "text_shingles", "TEXT"),
            ("document_chunks", "images_json", "TEXT"),
        ]:
            try:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN {col} {col_def}"))
            except Exception:
                pass

        # Đợt C2: đảm bảo cột status trên PostgreSQL đủ dài cho `awaiting_lineage_confirm` (24 ký tự)
        if DATABASE_URL.startswith("postgresql"):
            try:
                with engine.begin() as conn:
                    conn.execute(text("ALTER TABLE documents ALTER COLUMN status TYPE VARCHAR(32)"))
            except Exception as st_err:
                logger.warning(f"[DOCUMENT-SERVICE] Status column widen warning: {st_err}")

        # Phục hồi tự động các tiến trình & tài liệu bị treo mồ côi khi container khởi động lại
        try:
            from .batch_reprocess import recover_orphaned_batch_state
            recover_orphaned_batch_state(cache)
        except Exception as br_err:
            logger.warning(f"[DOCUMENT-SERVICE] Batch state recovery warning: {br_err}")

        db_rec = SessionLocal()
        try:
            # Tự động dọn file vật lý trong Khu cách ly quá 30 ngày (chỉ giữ bản ghi audit DB)
            try:
                purge_cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=30)
                expired_q = (
                    db_rec.query(DocumentDB)
                    .filter(
                        DocumentDB.status.in_(["quarantined", "rejected_final"]),
                        DocumentDB.quarantine_path.isnot(None),
                        DocumentDB.created_at < purge_cutoff,
                    )
                    .all()
                )
                for eq in expired_q:
                    qp = eq.quarantine_path
                    if qp and os.path.exists(qp):
                        try:
                            os.remove(qp)
                        except Exception:
                            pass
                    eq.quarantine_path = None
                    if eq.status == "quarantined":
                        eq.status = "rejected_final"
                if expired_q:
                    db_rec.commit()
            except Exception as q_clean_err:
                db_rec.rollback()
                logger.warning(f"[DOCUMENT-SERVICE] Quarantine TTL cleanup warning: {q_clean_err}")

            # Tự động dọn các tệp `awaiting_ocr_confirm` và `awaiting_lineage_confirm` bị bỏ quên quá 24 giờ
            try:
                ocr_wait_cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=24)
                stale_waits = (
                    db_rec.query(DocumentDB)
                    .filter(
                        DocumentDB.status.in_(["awaiting_ocr_confirm", "awaiting_lineage_confirm"]),
                        DocumentDB.created_at < ocr_wait_cutoff,
                    )
                    .all()
                )
                for sw in stale_waits:
                    if sw.file_path and os.path.exists(sw.file_path):
                        try:
                            os.remove(sw.file_path)
                        except Exception:
                            pass
                    db_rec.delete(sw)
                if stale_waits:
                    db_rec.commit()
            except Exception as sw_err:
                db_rec.rollback()
                logger.warning(f"[DOCUMENT-SERVICE] Stale awaiting_ocr_confirm cleanup warning: {sw_err}")

            orphaned_docs = (
                db_rec.query(DocumentDB)
                .filter(DocumentDB.status.in_(["screening", "uploading", "extracting", "embedding"]))
                .all()
            )
            recovered_count = 0
            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            for o_doc in orphaned_docs:
                chunk_cnt = db_rec.query(DocumentChunkDB).filter_by(document_id=o_doc.id).count()
                if chunk_cnt > 0 and int(o_doc.total_pages or 0) > 0:
                    o_doc.status = "ready"
                    o_doc.progress = 100
                    o_doc.error_message = None
                else:
                    o_doc.status = "error"
                    o_doc.progress = 0
                    o_doc.error_message = (
                        "Tiến trình bị gián đoạn khi máy chủ khởi động lại — bấm biểu tượng cờ lê để xử lý lại."
                    )
                o_doc.updated_at = now_utc
                try:
                    cache.clear_document_cache(o_doc.id)
                except Exception:
                    pass
                recovered_count += 1
            if recovered_count > 0:
                db_rec.commit()
                logger.info(f"[DOCUMENT-SERVICE] Recovered {recovered_count} orphaned in-flight documents on startup.")
        except Exception as rec_err:
            db_rec.rollback()
            logger.warning(f"[DOCUMENT-SERVICE] Orphaned doc recovery warning: {rec_err}")
        finally:
            db_rec.close()

        # Backfill heuristic academic metadata for existing documents missing major/subject
        db = SessionLocal()
        try:
            untagged = db.query(DocumentDB).filter(
                or_(DocumentDB.major.is_(None), DocumentDB.major == "")
            ).all()
            for doc in untagged:
                chunks = (
                    db.query(DocumentChunkDB.text_snippet)
                    .filter_by(document_id=doc.id)
                    .order_by(DocumentChunkDB.page_number)
                    .limit(6)
                    .all()
                )
                sample = "\n".join(c[0] for c in chunks if c and c[0])
                meta = _heuristic_extract_metadata(doc.name or "", sample)
                doc.subject = doc.subject or meta.get("subject") or None
                doc.major = doc.major or meta.get("major") or None
                doc.faculty = doc.faculty or meta.get("faculty") or None
                doc.university = doc.university or meta.get("university") or None
                doc.academic_level = doc.academic_level or meta.get("academicLevel") or None
            # Clean any previously saved garbage university sentence fragments
            dirty_unis = db.query(DocumentDB).filter(
                DocumentDB.university.isnot(None), DocumentDB.university != ""
            ).all()
            cleaned_cnt = 0
            for d_row in dirty_unis:
                if not is_valid_university(d_row.university):
                    d_row.university = None
                    cleaned_cnt += 1
            if untagged or cleaned_cnt:
                db.commit()
        except Exception as bf_err:
            db.rollback()
            logger.warning(f"[DOCUMENT-SERVICE] Metadata backfill warning: {bf_err}")
        finally:
            db.close()
    except Exception as e:
        print(f"[DOCUMENT-SERVICE] DB Startup Warning: {e}")


@asynccontextmanager
async def _document_lifespan(_app: FastAPI):
    startup_db()
    yield


app.router.lifespan_context = _document_lifespan


def _assign_new_run_id(document_id: str, db: Optional[Session] = None) -> str:
    """Cấp phát run_id mới bất biến để chặn triệt để luồng cũ ghi đè sau khi Dừng -> Quét lại."""
    run_id = uuid4().hex[:12]
    cache.clear_cancel_flag(document_id)
    cache.set_active_run_id(document_id, run_id)
    if db is not None:
        d = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
        if d:
            d.active_run_id = run_id
        try:
            db.query(WorkerUpgradeJobDB).filter(
                WorkerUpgradeJobDB.document_id == document_id,
                WorkerUpgradeJobDB.status.in_(["pending", "claimed"]),
            ).update(
                {
                    "status": "cancelled",
                    "stage": "superseded_by_new_run",
                    "updated_at": datetime.now(timezone.utc).replace(tzinfo=None),
                },
                synchronize_session=False,
            )
        except Exception:
            pass
    return run_id


def _update_doc_progress(
    document_id: str,
    progress: int,
    status: str,
    total_pages: Optional[int] = None,
    chapters_count: Optional[int] = None,
    error_message: Optional[str] = None,
    run_id: Optional[str] = None,
):
    """Cập nhật tiến trình và trạng thái xử lý của tài liệu vào CSDL kèm cơ chế tự động thử lại khi SQLite bận"""
    if run_id:
        active_r = cache.get_active_run_id(document_id)
        if active_r and active_r != run_id:
            return
    resolved_status = status
    for attempt in range(5):
        db = SessionLocal()
        try:
            doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
            if doc:
                if run_id and doc.active_run_id and doc.active_run_id != run_id:
                    break
                eff_status = status
                eff_progress = int(progress)
                eff_err = error_message
                _active_sts = ("uploading", "screening", "extracting", "embedding")
                if (
                    eff_status.lower() in _active_sts
                    and str(doc.status or "").lower() in _active_sts
                    and (not run_id or not doc.active_run_id or doc.active_run_id == run_id)
                ):
                    eff_progress = max(int(doc.progress or 0), eff_progress)
                if eff_status == "ready":
                    chunk_cnt = db.query(DocumentChunkDB).filter_by(document_id=document_id).count()
                    if chunk_cnt <= 0:
                        logger.warning(f"[DocumentService] Rejecting status=ready for {document_id}: 0 chunks in DB")
                        eff_status = "error"
                        eff_progress = 0
                        eff_err = eff_err or "Tài liệu chưa có đoạn nội dung (0 chunks) sau xử lý — vui lòng xử lý lại."
                        try:
                            cache.set_upload_progress(document_id, progress=0, status="error", stage="empty_chunks", run_id=run_id)
                        except Exception:
                            pass
                resolved_status = eff_status
                doc.progress = eff_progress
                doc.status = eff_status
                if total_pages is not None:
                    doc.total_pages = total_pages
                if chapters_count is not None:
                    doc.chapters_count = chapters_count
                if eff_err is not None:
                    doc.error_message = eff_err
                doc.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                db.commit()
            break
        except Exception as e:
            db.rollback()
            if attempt < 4:
                time.sleep(0.3 * (attempt + 1))
            else:
                logger.error(f"[DocumentService] Lỗi cập nhật tiến trình {document_id}: {e}")
        finally:
            db.close()
    return resolved_status


def _mark_doc_error(document_id: str, error_msg: str, stage: str = "error", run_id: Optional[str] = None):
    """Đánh dấu trạng thái lỗi và ghi nhận nguyên nhân vào CSDL và cache kèm cơ chế tự động thử lại"""
    if run_id:
        active_r = cache.get_active_run_id(document_id)
        if active_r and active_r != run_id:
            return
    for attempt in range(5):
        db = SessionLocal()
        try:
            doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
            if doc:
                if run_id and doc.active_run_id and doc.active_run_id != run_id:
                    break
                doc.status = "error"
                doc.progress = 0
                doc.error_message = error_msg
                doc.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                db.commit()
            break
        except Exception:
            db.rollback()
            if attempt < 4:
                time.sleep(0.3 * (attempt + 1))
        finally:
            db.close()
    cache.set_upload_progress(document_id, progress=0, status="error", stage=stage, run_id=run_id)


def _parse_ocr_meta(raw: Optional[str]) -> Optional[Dict[str, Any]]:
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def _lazy_cleanup_stale_ocr_waits() -> None:
    """Dọn định kỳ tối đa 30 phút/lần các tệp `awaiting_ocr_confirm` bỏ quên > 24h không cần chờ restart container."""
    global _last_lazy_ttl_cleanup_ts
    now_m = time.monotonic()
    if (now_m - _last_lazy_ttl_cleanup_ts) < 1800.0:
        return
    _last_lazy_ttl_cleanup_ts = now_m
    db_c = SessionLocal()
    try:
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=24)
        stale_rows = (
            db_c.query(DocumentDB)
            .filter(
                DocumentDB.status.in_(["awaiting_ocr_confirm", "awaiting_lineage_confirm"]),
                DocumentDB.created_at < cutoff,
            )
            .all()
        )
        for sw in stale_rows:
            if sw.file_path and os.path.exists(sw.file_path):
                try:
                    os.remove(sw.file_path)
                except Exception:
                    pass
            db_c.delete(sw)
        if stale_rows:
            db_c.commit()
    except Exception:
        db_c.rollback()
    finally:
        db_c.close()


def process_document_pipeline(
    document_id: str,
    file_path: str,
    filename: str,
    ext: str,
    user_id: str,
    force_ai_vision: bool = False,
    cancel_check: Optional[Callable[[], bool]] = None,
    skip_ai_metadata: bool = False,
    skip_screening: bool = False,
    scan_language: str = "auto",
    user_role: str = "lecturer",
    user_email: Optional[str] = None,
    max_ocr_pages: Optional[int] = None,
    max_ocr_seconds: Optional[float] = None,
    use_ocr_lane: bool = False,
    skip_visual_confirm: bool = False,
    skip_dup_check: bool = False,
    run_id: Optional[str] = None,
    preserve_active_version: bool = False,
):
    """
    Quy trình xử lý tài liệu 1 luồng + Async Worker Upgrade:
    - Bước 1 (15-18%): Tiền lọc chữ + annots/PDF scan + 100% ảnh nhúng (NSFW ONNX + Contact Sheet 3x3).
    - Bước 2 (20-48%): Bóc tách văn bản / Tesseract OCR + phát hiện trùng xuyên định dạng Word<->PDF.
    - Bước 3 (50-65%): ONNX + Gemini Policy Combiner + SimHash/Shingle.
    - Bước 4 (68-100%): TextChunker -> DB -> ChromaDB RAG -> Ready & Đóng gói bundle cho GPU Worker.
    """
    global _ocr_jobs_in_flight
    eff_run_id = run_id or cache.get_active_run_id(document_id)
    storage_file = Path(file_path)
    if not storage_file.exists():
        _mark_doc_error(document_id, "Tệp tài liệu vật lý không tồn tại trên máy chủ.", stage="file_missing", run_id=eff_run_id)
        return

    mod_pol_init = get_moderation_policy()
    eff_max_ocr_pages = int(
        max_ocr_pages if max_ocr_pages is not None else mod_pol_init.get("max_ocr_pages_per_doc", MAX_OCR_REQUIRED_PAGES)
    )
    eff_confirm_th = int(mod_pol_init.get("confirm_ocr_threshold_pages", CONFIRM_OCR_THRESHOLD_PAGES))
    eff_max_ocr_seconds = float(
        max_ocr_seconds if max_ocr_seconds is not None else mod_pol_init.get("ocr_max_seconds_per_doc", 1800)
    )
    nsfw_enabled = bool(mod_pol_init.get("nsfw_guard_enabled", True))
    ai_mod_enabled = bool(mod_pol_init.get("ai_moderation_enabled", True))
    eff_skip_ai_screening = bool(skip_ai_metadata) or (not ai_mod_enabled)
    worker_dispatch_on = bool(mod_pol_init.get("worker_dispatch_enabled", True))
    worker_max_att = int(mod_pol_init.get("worker_max_attempts", 3)) if bool(mod_pol_init.get("worker_auto_retry_on_fail", True)) else 1

    def _is_run_superseded() -> bool:
        if eff_run_id:
            active_now = cache.get_active_run_id(document_id)
            if active_now and active_now != eff_run_id:
                return True
        return False

    def _cleanup_extracted_images() -> None:
        try:
            if EXTRACTED_IMAGES_DIR.exists():
                for img_f in EXTRACTED_IMAGES_DIR.glob(f"{document_id}_*"):
                    try:
                        img_f.unlink()
                    except Exception:
                        pass
        except Exception:
            pass

    def _abort_if_cancelled() -> None:
        if _is_run_superseded():
            # Phiên xử lý cũ nhường chỗ cho phiên mới: thoát êm, tuyệt đối không ghi đè DB/Cache của phiên mới!
            raise DocumentProcessingCancelled("Đã nhường chỗ cho phiên xử lý mới")
        is_cancelled = bool(cancel_check()) if cancel_check else cache.is_cancel_requested(document_id)
        if not is_cancelled:
            return
        _cleanup_extracted_images()
        db_cancel = SessionLocal()
        try:
            c_doc = db_cancel.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
            if c_doc and (not eff_run_id or not c_doc.active_run_id or c_doc.active_run_id == eff_run_id):
                c_doc.status = "cancelled"
                c_doc.progress = 0
                c_doc.error_message = "Đã dừng xử lý theo yêu cầu người dùng."
                c_doc.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                db_cancel.commit()
        except Exception:
            db_cancel.rollback()
        finally:
            db_cancel.close()
        try:
            cache.clear_document_cache(document_id)
        except Exception:
            pass
        raise DocumentProcessingCancelled("Đã dừng xử lý theo yêu cầu")

    active_scan_lang = (scan_language or "auto").strip().lower()
    screen_meta_ready = False
    is_heavy_ocr_lane = bool(use_ocr_lane)
    visual_pre_meta: Optional[Dict[str, Any]] = None
    visual_pre_lang: Optional[str] = None

    def _quarantine_failed_doc(res_obj: Dict[str, Any], text_fp: Optional[Dict[str, str]] = None) -> None:
        if _is_run_superseded():
            return
        _cleanup_extracted_images()
        rej_reason = res_obj.get("moderation_reason") or "Tài liệu không đạt quy chuẩn học liệu của hệ thống."
        mod_cat = res_obj.get("moderation_category") or "unrelated_junk"
        mod_conf = int(res_obj.get("moderation_confidence") or 85)
        severity = res_obj.get("severity") or "low"
        skip_strike = bool(res_obj.get("skip_strike"))
        now_q = datetime.now(timezone.utc).replace(tzinfo=None)

        db_q = SessionLocal()
        try:
            q_doc = db_q.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
            if q_doc and eff_run_id and q_doc.active_run_id and q_doc.active_run_id != eff_run_id:
                return

            q_dest = QUARANTINE_DIR / f"{document_id}_{Path(filename).name}"
            try:
                QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
                if storage_file.exists() and storage_file.resolve() != q_dest.resolve():
                    shutil.move(str(storage_file), str(q_dest))
            except Exception:
                q_dest = storage_file

            warning_suffix = ""
            if not skip_strike:
                enf = record_violation_and_enforce(
                    db=db_q,
                    cache_client=cache,
                    user_id=user_id,
                    user_email=user_email,
                    role=user_role,
                    document_id=document_id,
                    filename=filename,
                    violation_type=mod_cat,
                    severity=severity,
                    detail=rej_reason,
                )
                if isinstance(enf, dict) and enf.get("warningMessage"):
                    warning_suffix = f"\n{enf['warningMessage']}"

            full_rej_msg = f"{rej_reason}{warning_suffix}"
            q_doc = db_q.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
            if q_doc and (not eff_run_id or not q_doc.active_run_id or q_doc.active_run_id == eff_run_id):
                q_doc.status = "quarantined"
                q_doc.progress = 0
                q_doc.is_shared = 0
                q_doc.is_approved = 0
                q_doc.is_active_version = 0
                q_doc.file_path = str(q_dest)
                q_doc.quarantine_path = str(q_dest)
                q_doc.moderation_status = "quarantined"
                q_doc.moderation_category = mod_cat
                q_doc.moderation_reason = full_rej_msg
                q_doc.moderation_confidence = mod_conf
                q_doc.error_message = full_rej_msg
                try:
                    from .routers.lineage_dedup import promote_healthy_sibling
                    promote_healthy_sibling(db_q, q_doc, now_q)
                except Exception as prom_err:
                    logger.warning(f"[PreScreener] Sibling promotion warning for {document_id}: {prom_err}")
                if text_fp:
                    if text_fp.get("simhash"):
                        q_doc.text_simhash = text_fp["simhash"]
                    if text_fp.get("shingles"):
                        q_doc.text_shingles = text_fp["shingles"]
                q_doc.updated_at = now_q
                db_q.commit()
        except Exception as q_db_err:
            db_q.rollback()
            logger.warning(f"[PreScreener] DB quarantine save warning for {document_id}: {q_db_err}")
        finally:
            db_q.close()

        cache.set_upload_progress(document_id, progress=0, status="quarantined", stage="quarantined", run_id=eff_run_id)

    reused_content: bytes = b""

    # ─── BƯỚC 1 & 2A: Tiền lọc nhanh + Quét mật độ ảnh 100% trang & Hỏi xác nhận OCR ─
    if not skip_screening and not skip_visual_confirm:
        cache.set_upload_progress(document_id, progress=16, status="screening", stage="fast_pre_ocr_gate", run_id=eff_run_id)
        raw_bytes_pre = b""
        try:
            _abort_if_cancelled()
            raw_bytes_pre = storage_file.read_bytes()
            fast_res = screen_fast_pre_ocr_gate(raw_bytes_pre, ext=ext, filename=filename)
            if not fast_res.get("passed", True):
                _quarantine_failed_doc(fast_res)
                return

            fast_prof = fast_res.get("profile") or {}
            if ext == "pdf":
                pdf_vis = inspect_pdf_ocr_and_visual_profile(
                    raw_bytes_pre,
                    max_ocr_limit=eff_max_ocr_pages,
                    confirm_threshold=eff_confirm_th,
                    file_path=str(storage_file),
                )
                if pdf_vis.get("exceedsOcrPageLimit"):
                    _cleanup_extracted_images()
                    if storage_file.exists():
                        try:
                            storage_file.unlink()
                        except Exception:
                            pass
                    _mark_doc_error(
                        document_id,
                        f"Tài liệu PDF có {pdf_vis.get('ocrNeededPages', 0)} trang ảnh scan / lỗi mã hóa cần OCR, vượt quá giới hạn tối đa {pdf_vis.get('maxOcrLimit', eff_max_ocr_pages)} trang cho tác vụ OCR trên máy chủ. Vui lòng tách nhỏ tệp hoặc dùng bản PDF văn bản gốc.",
                        stage="ocr_page_limit_exceeded",
                        run_id=eff_run_id,
                    )
                    return

                if pdf_vis.get("requiresOcrConfirmation"):
                    cache.set_upload_progress(
                        document_id,
                        progress=18,
                        status="screening",
                        stage="visual_defense_check",
                        total_pages=int(pdf_vis.get("totalPages") or 0),
                        run_id=eff_run_id,
                    )
                    vis_res = screen_visual_document_with_gemini(
                        filename=filename,
                        visual_info=pdf_vis,
                        skip_ai=eff_skip_ai_screening,
                    )
                    if not vis_res.get("passed", True):
                        _quarantine_failed_doc(vis_res)
                        return

                    if nsfw_enabled:
                        _abort_if_cancelled()
                        nsfw_img_res = screen_embedded_images_safety(
                            raw_bytes_pre,
                            ext=ext,
                            filename=filename,
                            skip_ai=eff_skip_ai_screening,
                            file_path=str(storage_file),
                        )
                        if not nsfw_img_res.get("passed", True):
                            _quarantine_failed_doc(nsfw_img_res)
                            return

                    if _is_run_superseded():
                        return

                    with _ocr_active_counter_lock:
                        q_ahead = _ocr_jobs_in_flight
                    est = estimate_ocr_duration(int(pdf_vis.get("ocrNeededPages") or pdf_vis.get("totalPages") or 1), queue_ahead=q_ahead)
                    ocr_meta_payload = {
                        "kind": pdf_vis.get("kind") or "scanned_pdf",
                        "totalPages": int(pdf_vis.get("totalPages") or 0),
                        "textOkPages": int(pdf_vis.get("textOkPages") or 0),
                        "imageScanPages": int(pdf_vis.get("imageScanPages") or 0),
                        "brokenCmapPages": int(pdf_vis.get("brokenCmapPages") or 0),
                        "ocrNeededPages": int(pdf_vis.get("ocrNeededPages") or 0),
                        "maxOcrLimit": int(pdf_vis.get("maxOcrLimit") or eff_max_ocr_pages),
                        **est,
                        "verifiedMeta": vis_res.get("metadata") or {},
                        "detectedLanguage": vis_res.get("detected_language") or "auto",
                    }
                    db_wait = SessionLocal()
                    try:
                        w_doc = db_wait.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
                        if w_doc and (not eff_run_id or not w_doc.active_run_id or w_doc.active_run_id == eff_run_id):
                            w_doc.status = "awaiting_ocr_confirm"
                            w_doc.progress = 18
                            w_doc.total_pages = int(pdf_vis.get("totalPages") or 0)
                            w_doc.moderation_status = "visual_verified"
                            w_doc.moderation_category = vis_res.get("moderation_category") or "academic_reference"
                            w_doc.moderation_confidence = int(vis_res.get("moderation_confidence") or 85)
                            w_doc.ocr_meta_json = json.dumps(ocr_meta_payload, ensure_ascii=False)
                            w_meta = vis_res.get("metadata") or {}
                            if w_meta:
                                w_doc.subject = w_doc.subject or w_meta.get("subject")
                                w_doc.major = w_doc.major or w_meta.get("major")
                                w_doc.faculty = w_doc.faculty or w_meta.get("faculty")
                                w_doc.university = w_doc.university or w_meta.get("university")
                                w_doc.academic_level = w_doc.academic_level or w_meta.get("academicLevel")
                            det_l = str(vis_res.get("detected_language") or "auto").strip().lower()
                            if (w_doc.scan_language or "auto") == "auto" and det_l in ("vi", "en", "zh", "zh-tw", "ja", "ko", "ru", "de", "fr"):
                                w_doc.scan_language = det_l
                            w_doc.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                            db_wait.commit()
                    except Exception:
                        db_wait.rollback()
                    finally:
                        db_wait.close()
                    cache.set_upload_progress(
                        document_id,
                        progress=18,
                        status="awaiting_ocr_confirm",
                        stage="awaiting_ocr_confirm",
                        total_pages=int(pdf_vis.get("totalPages") or 0),
                        run_id=eff_run_id,
                    )
                    return

                # Nếu là file PDF chữ sạch nhưng có >= 2 trang ảnh nghi vấn HOẶC >= 1 trang có nét bút vẽ Annotation (Ink/FreeText)
                if (
                    len(pdf_vis.get("anomalyPageIndices") or []) >= 2
                    or len(pdf_vis.get("annotPageIndices") or []) >= 1
                ) and pdf_vis.get("thumbnailsJpeg"):
                    vis_res = screen_visual_document_with_gemini(
                        filename=filename,
                        visual_info=pdf_vis,
                        skip_ai=eff_skip_ai_screening,
                    )
                    if not vis_res.get("passed", True):
                        if not vis_res.get("visionUnavailable"):
                            _quarantine_failed_doc(vis_res)
                            return
                        logger.warning(
                            "[DocumentService] Vision verification unavailable for clean_text PDF %s; falling back to text/ONNX gate.",
                            document_id,
                        )
                    else:
                        visual_pre_meta = vis_res.get("metadata") or None
                        visual_pre_lang = vis_res.get("detected_language") or None

            elif ext == "docx":
                docx_chars = int(fast_prof.get("total_chars") or 0)
                docx_vis = extract_docx_media_profile(
                    raw_bytes_pre,
                    text_chars=docx_chars,
                    max_ocr_limit=eff_max_ocr_pages,
                    file_path=str(storage_file),
                )
                if docx_vis.get("exceedsOcrPageLimit"):
                    if storage_file.exists():
                        try:
                            storage_file.unlink()
                        except Exception:
                            pass
                    _mark_doc_error(
                        document_id,
                        f"Tệp Word chứa {docx_vis.get('largeImageCount', 0)} ảnh trang scan, vượt quá giới hạn tối đa {eff_max_ocr_pages} trang ảnh OCR.",
                        stage="ocr_page_limit_exceeded",
                        run_id=eff_run_id,
                    )
                    return
                if docx_vis.get("suspectedVisualHeavy") and docx_vis.get("thumbnailsJpeg"):
                    large_cnt = int(docx_vis.get("largeImageCount") or 0)
                    docx_vis_payload = {
                        "totalPages": max(1, large_cnt),
                        "ocrNeededPages": large_cnt,
                        "anomalyPageIndices": [],
                        "thumbnailsJpeg": docx_vis.get("thumbnailsJpeg") or [],
                        "existingTextSample": str(fast_prof.get("sample_text") or "")[:2200],
                    }
                    vis_res = screen_visual_document_with_gemini(
                        filename=filename,
                        visual_info=docx_vis_payload,
                        skip_ai=eff_skip_ai_screening,
                    )
                    if not vis_res.get("passed", True):
                        _quarantine_failed_doc(vis_res)
                        return
                    visual_pre_meta = vis_res.get("metadata") or None
                    visual_pre_lang = vis_res.get("detected_language") or None
                    is_hybrid_ocr_docx = large_cnt >= 2 and docx_chars < max(350, large_cnt * 140)
                    if docx_chars < 50 or is_hybrid_ocr_docx:
                        is_heavy_ocr_lane = True
                        if large_cnt >= eff_confirm_th:
                            if nsfw_enabled:
                                _abort_if_cancelled()
                                nsfw_img_res = screen_embedded_images_safety(
                                    raw_bytes_pre,
                                    ext=ext,
                                    filename=filename,
                                    skip_ai=eff_skip_ai_screening,
                                    file_path=str(storage_file),
                                )
                                if not nsfw_img_res.get("passed", True):
                                    _quarantine_failed_doc(nsfw_img_res)
                                    return
                            if _is_run_superseded():
                                return
                            with _ocr_active_counter_lock:
                                q_ahead = _ocr_jobs_in_flight
                            est = estimate_ocr_duration(large_cnt, queue_ahead=q_ahead)
                            docx_meta_payload = {
                                "kind": "scanned_docx" if docx_chars < 50 else "hybrid_docx",
                                "totalPages": max(1, large_cnt),
                                "textOkPages": 0 if docx_chars < 50 else 1,
                                "imageScanPages": large_cnt,
                                "brokenCmapPages": 0,
                                "ocrNeededPages": large_cnt,
                                "maxOcrLimit": eff_max_ocr_pages,
                                **est,
                                "verifiedMeta": visual_pre_meta or {},
                                "detectedLanguage": visual_pre_lang or "auto",
                            }
                            db_wait = SessionLocal()
                            try:
                                w_doc = db_wait.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
                                if w_doc and (not eff_run_id or not w_doc.active_run_id or w_doc.active_run_id == eff_run_id):
                                    w_doc.status = "awaiting_ocr_confirm"
                                    w_doc.progress = 18
                                    w_doc.total_pages = max(1, large_cnt)
                                    w_doc.moderation_status = "visual_verified"
                                    w_doc.moderation_category = vis_res.get("moderation_category") or "academic_reference"
                                    w_doc.moderation_confidence = int(vis_res.get("moderation_confidence") or 85)
                                    w_doc.ocr_meta_json = json.dumps(docx_meta_payload, ensure_ascii=False)
                                    w_doc.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                                    db_wait.commit()
                            except Exception:
                                db_wait.rollback()
                            finally:
                                db_wait.close()
                            cache.set_upload_progress(
                                document_id,
                                progress=18,
                                status="awaiting_ocr_confirm",
                                stage="awaiting_ocr_confirm",
                                total_pages=max(1, large_cnt),
                                run_id=eff_run_id,
                            )
                            return
            # Bịt lỗ hổng dán lén 1-N ảnh 18+ vào giáo trình chữ sạch: quét 100% ảnh nhúng qua ONNX + Contact Sheet 3x3
            if nsfw_enabled and ext in ("pdf", "docx"):
                _abort_if_cancelled()
                nsfw_img_res = screen_embedded_images_safety(
                    raw_bytes_pre,
                    ext=ext,
                    filename=filename,
                    skip_ai=eff_skip_ai_screening,
                    file_path=str(storage_file),
                )
                if not nsfw_img_res.get("passed", True):
                    _quarantine_failed_doc(nsfw_img_res)
                    return

            reused_content = raw_bytes_pre
        except DocumentProcessingCancelled:
            return
        except Exception as fast_err:
            logger.exception(f"[FastPreGate] Safety gate failed for {document_id}: {fast_err}")
            _mark_doc_error(
                document_id,
                f"Lỗi kiểm tra an toàn & cấu trúc tài liệu: {str(fast_err)[:220]}",
                stage="safety_gate_error",
                run_id=eff_run_id,
            )
            return
        finally:
            raw_bytes_pre = b""
    elif not skip_screening and skip_visual_confirm and nsfw_enabled and ext in ("pdf", "docx"):
        # Khi quay lại từ confirm-ocr, KHÔNG BAO GIỜ bỏ qua screen_embedded_images_safety nếu nsfw_guard_enabled=True
        try:
            _abort_if_cancelled()
            nsfw_img_res = screen_embedded_images_safety(
                b"",
                ext=ext,
                filename=filename,
                skip_ai=eff_skip_ai_screening,
                file_path=str(storage_file),
            )
            if not nsfw_img_res.get("passed", True):
                _quarantine_failed_doc(nsfw_img_res)
                return
        except DocumentProcessingCancelled:
            return
        except Exception as nsfw_err:
            logger.exception(f"[FastPreGate] Post-confirm NSFW gate failed for {document_id}: {nsfw_err}")
            _mark_doc_error(
                document_id,
                f"Lỗi kiểm tra an toàn hình ảnh tài liệu: {str(nsfw_err)[:220]}",
                stage="nsfw_gate_error",
                run_id=eff_run_id,
            )
            return

    if active_scan_lang == "auto" and visual_pre_lang in ("vi", "en", "zh", "ja", "ko", "ru", "de", "fr"):
        active_scan_lang = visual_pre_lang

    # ─── BƯỚC 2: Bóc tách văn bản 1 lần duy nhất (Tách Fast Lane vs OCR Lane) ─
    active_sem = ocr_pipeline_semaphore if is_heavy_ocr_lane else pipeline_semaphore
    cache.set_upload_progress(
        document_id,
        progress=20,
        status="extracting",
        stage="queued_ocr_lane" if is_heavy_ocr_lane else "queued_pipeline",
        run_id=eff_run_id,
    )
    active_sem.acquire()
    if is_heavy_ocr_lane:
        with _ocr_active_counter_lock:
            _ocr_jobs_in_flight += 1
    try:
        _abort_if_cancelled()
        try:
            content = reused_content if reused_content else storage_file.read_bytes()
        except Exception as e:
            _mark_doc_error(document_id, f"Không thể đọc tệp vật lý: {str(e)}", stage="file_read_error", run_id=eff_run_id)
            return
        finally:
            reused_content = b""

        cache.set_upload_progress(document_id, progress=25, status="extracting", stage="parsing_file", run_id=eff_run_id)
        _update_doc_progress(document_id, progress=25, status="extracting", run_id=eff_run_id)
        last_db_write = [time.monotonic()]
        high_water = [25]

        def _parse_progress(pct: int, stage: str) -> None:
            safe_pct = max(high_water[0], min(48, int(pct)))
            high_water[0] = safe_pct
            cache.set_upload_progress(document_id, progress=safe_pct, status="extracting", stage=stage, run_id=eff_run_id)
            now_m = time.monotonic()
            if (now_m - last_db_write[0]) >= 3.0 or safe_pct >= 48:
                last_db_write[0] = now_m
                _update_doc_progress(document_id, progress=safe_pct, status="extracting", run_id=eff_run_id)

        docx_parse_warnings: List[str] = []
        docx_parse_meta: Dict[str, Any] = {}
        try:
            if ext == "pdf":
                pages = DocumentParser.parse_pdf(
                    content,
                    extract_images_dir=EXTRACTED_IMAGES_DIR,
                    document_id=document_id,
                    force_ai_vision=force_ai_vision,
                    progress_cb=_parse_progress,
                    cancel_check=cancel_check,
                    scan_language=active_scan_lang,
                    max_ocr_pages=eff_max_ocr_pages,
                    max_ocr_seconds=eff_max_ocr_seconds,
                )
            elif ext == "txt":
                pages = DocumentParser.parse_txt(content)
            else:
                pages = DocumentParser.parse_docx(
                    content,
                    extract_images_dir=EXTRACTED_IMAGES_DIR,
                    document_id=document_id,
                    scan_language=active_scan_lang,
                    progress_cb=_parse_progress,
                    cancel_check=cancel_check,
                    max_ocr_pages=eff_max_ocr_pages,
                    max_ocr_seconds=eff_max_ocr_seconds,
                    warnings_out=docx_parse_warnings,
                    meta_out=docx_parse_meta,
                )
        except DocumentProcessingCancelled:
            _abort_if_cancelled()
            raise
        except Exception as e:
            _mark_doc_error(document_id, f"Lỗi bóc tách nội dung: {str(e)}", stage="parsing_error", run_id=eff_run_id)
            return

        if not pages:
            _mark_doc_error(document_id, "Tài liệu không có nội dung văn bản để bóc tách.", stage="empty_content", run_id=eff_run_id)
            return

        _abort_if_cancelled()

        parsed_page_texts = [
            str(p.get("text", "") if isinstance(p, dict) else getattr(p, "text", str(p)))
            for p in pages
        ]
        full_clean_text = "\n".join(parsed_page_texts)
        text_fp = build_text_fingerprint(full_clean_text)

        # ─── BƯỚC 3: Kiểm duyệt ONNX + Gemini Policy Combiner 1 lần duy nhất trên text sạch ─
        if not skip_screening:
            cache.set_upload_progress(document_id, progress=52, status="screening", stage="screening_safety_academic", run_id=eff_run_id)
            _update_doc_progress(document_id, progress=52, status="screening", total_pages=len(pages), run_id=eff_run_id)

            # Đối chiếu SimHash/Shingle với: (1) danh sách tệp vi phạm bị chặn vĩnh viễn & (2) Kho sách sạch (chống Word xuất PDF trùng nội dung)
            blocked_sim_hit = None
            clean_dup_hit = None
            try:
                if text_fp.get("simhash") and text_fp.get("shingles"):
                    mod_pol = get_moderation_policy()
                    sim_thr = float(mod_pol.get("simhash_threshold_pct", 85))
                    sh_thr = float(mod_pol.get("shingle_threshold_pct", 75))
                    db_sim = SessionLocal()
                    try:
                        blocked_rows = (
                            db_sim.query(BlockedDocumentHashDB)
                            .filter(BlockedDocumentHashDB.text_simhash.isnot(None))
                            .all()
                        )
                        for b_row in blocked_rows:
                            matched, score = is_similar_text(
                                text_fp,
                                {"simhash": b_row.text_simhash, "shingles": b_row.text_shingles},
                                simhash_threshold_pct=sim_thr,
                                shingle_threshold_pct=sh_thr,
                            )
                            if matched:
                                blocked_sim_hit = (b_row.filename or b_row.file_hash[:12], score)
                                break

                        if not blocked_sim_hit and not skip_dup_check:
                            cur_doc_obj = db_sim.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
                            cur_lineage = getattr(cur_doc_obj, "lineage_id", None) if cur_doc_obj else None
                            is_explicit_child = bool(cur_doc_obj and cur_lineage and cur_lineage != cur_doc_obj.id)
                            if not is_explicit_child:
                                from .routers.lineage_dedup import find_best_similar_document
                                cont_thr = float(mod_pol.get("containment_threshold_pct", 70))
                                clean_dup_hit = find_best_similar_document(
                                    db_sim,
                                    document_id=document_id,
                                    text_fp=text_fp,
                                    user_id=user_id,
                                    user_email=user_email,
                                    user_role=user_role,
                                    cur_lineage=cur_lineage,
                                    sim_thr=sim_thr,
                                    sh_thr=sh_thr,
                                    cont_thr=cont_thr,
                                    auth_db_path=AUTH_DB_PATH,
                                    new_page_count=len(pages),
                                )
                    finally:
                        db_sim.close()
            except Exception as sim_err:
                logger.warning(f"[PreScreener] Similarity check warning for {document_id}: {sim_err}")

            if clean_dup_hit:
                # Đợt C2: KHÔNG unlink tệp vật lý, KHÔNG đánh status='error'!
                # Tạm dừng ở `awaiting_lineage_confirm` để giảng viên chọn ghép Đời sách / lưu độc lập / hủy.
                sim_json = json.dumps(clean_dup_hit, ensure_ascii=False)
                db_wait = SessionLocal()
                try:
                    w_doc = db_wait.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
                    if w_doc and (not eff_run_id or not w_doc.active_run_id or w_doc.active_run_id == eff_run_id):
                        w_doc.status = "awaiting_lineage_confirm"
                        w_doc.progress = 55
                        w_doc.total_pages = len(pages)
                        w_doc.error_message = None
                        w_doc.similar_meta_json = sim_json
                        if text_fp.get("simhash"):
                            w_doc.text_simhash = text_fp["simhash"]
                        if text_fp.get("shingles"):
                            w_doc.text_shingles = text_fp["shingles"]
                        w_doc.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                        db_wait.commit()
                except Exception as w_err:
                    db_wait.rollback()
                    logger.warning(f"[LineageDedup] Pause save warning for {document_id}: {w_err}")
                finally:
                    db_wait.close()
                cache.set_upload_progress(
                    document_id,
                    progress=55,
                    status="awaiting_lineage_confirm",
                    stage="awaiting_lineage_confirm",
                    total_pages=len(pages),
                    run_id=eff_run_id,
                )
                return

            screening_semaphore.acquire()
            try:
                _abort_if_cancelled()
                screen_res = screen_document_stratified(
                    content,
                    ext=ext,
                    filename=filename,
                    current_author=None,
                    skip_ai=eff_skip_ai_screening,
                    parsed_pages_override=parsed_page_texts,
                )
            except DocumentProcessingCancelled:
                raise
            except Exception as scr_err:
                logger.warning(f"[PreScreener] Hold fallback on warning for {document_id}: {scr_err}")
                screen_res = {
                    "passed": False,
                    "skip_strike": True,
                    "moderation_status": "quarantined",
                    "moderation_category": "unrelated_junk",
                    "moderation_reason": "Hệ thống kiểm duyệt tạm gián đoạn khi kiểm tra tệp, tạm chuyển vào Khu cách ly chờ rà soát.",
                    "moderation_confidence": 55,
                    "severity": "low",
                    "metadata": {},
                }
            finally:
                screening_semaphore.release()
                content = b""

            if not screen_res.get("passed", True):
                # Nguyên tắc công bằng: chỉ phạt tội đối phó nếu tương đồng tệp cấm VÀ tái thẩm định ONNX+Gemini vẫn FAIL
                if blocked_sim_hit:
                    ref_name, sim_pct = blocked_sim_hit
                    screen_res["moderation_category"] = "repeat_evasion_similar"
                    screen_res["severity"] = "high"
                    screen_res["skip_strike"] = False
                    orig_reason = screen_res.get("moderation_reason") or "Tài liệu vẫn chứa nội dung không đạt chuẩn."
                    screen_res["moderation_reason"] = (
                        f"Phát hiện dấu hiệu chỉnh sửa lặt vặt đối phó từ tệp vi phạm trước đó ('{ref_name}', tương đồng {sim_pct:.1f}%) và nội dung vẫn không đạt chuẩn. {orig_reason}"
                    )
                _quarantine_failed_doc(screen_res, text_fp=text_fp)
                return

            det_lang = str(screen_res.get("detected_language") or "auto").strip().lower()
            if active_scan_lang == "auto" and det_lang in ("zh", "zh-tw", "ja", "ko", "ru", "de", "fr"):
                active_scan_lang = det_lang

            scr_meta = screen_res.get("metadata") or {}
            db_pass = SessionLocal()
            try:
                p_doc = db_pass.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
                if p_doc and (not eff_run_id or not p_doc.active_run_id or p_doc.active_run_id == eff_run_id):
                    p_doc.moderation_status = screen_res.get("moderation_status") or "approved"
                    p_doc.moderation_category = screen_res.get("moderation_category")
                    p_doc.moderation_confidence = int(screen_res.get("moderation_confidence") or 85)
                    p_doc.moderation_reason = screen_res.get("moderation_reason")
                    if text_fp.get("simhash"):
                        p_doc.text_simhash = text_fp["simhash"]
                    if text_fp.get("shingles"):
                        p_doc.text_shingles = text_fp["shingles"]
                    if active_scan_lang != "auto":
                        p_doc.scan_language = active_scan_lang
                    if scr_meta:
                        p_doc.subject = p_doc.subject or scr_meta.get("subject")
                        p_doc.major = p_doc.major or scr_meta.get("major")
                        p_doc.faculty = p_doc.faculty or scr_meta.get("faculty")
                        p_doc.university = p_doc.university or scr_meta.get("university")
                        p_doc.academic_level = p_doc.academic_level or scr_meta.get("academicLevel")
                        if scr_meta.get("author") and (not p_doc.author_name or p_doc.author_name.strip() == "Giảng viên UTH"):
                            p_doc.author_name = scr_meta["author"]
                        screen_meta_ready = bool(scr_meta.get("subject") and scr_meta.get("major"))
                    db_pass.commit()
            except Exception:
                db_pass.rollback()
            finally:
                db_pass.close()
        else:
            # Admin duyệt cưỡng bức từ khu cách ly: vẫn lưu fingerprint sạch cho Đời sách / đối chiếu
            db_fp = SessionLocal()
            try:
                f_doc = db_fp.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
                if f_doc and (not eff_run_id or not f_doc.active_run_id or f_doc.active_run_id == eff_run_id) and (text_fp.get("simhash") or text_fp.get("shingles")):
                    f_doc.text_simhash = text_fp.get("simhash") or f_doc.text_simhash
                    f_doc.text_shingles = text_fp.get("shingles") or f_doc.text_shingles
                    db_fp.commit()
            except Exception:
                db_fp.rollback()
            finally:
                db_fp.close()

        # Metadata dự phòng nếu chưa có đầy đủ từ Bước 3
        try:
            opening_sample = "\n".join(parsed_page_texts[:5])
            _db_meta = SessionLocal()
            try:
                _doc_row = _db_meta.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
                if _doc_row and (not eff_run_id or not _doc_row.active_run_id or _doc_row.active_run_id == eff_run_id):
                    already_tagged = bool(
                        _doc_row.major
                        and _doc_row.subject
                        and _doc_row.major != "Đa ngành / Đại cương"
                    )
                    if visual_pre_meta:
                        _doc_row.subject = _doc_row.subject or visual_pre_meta.get("subject")
                        _doc_row.major = (
                            visual_pre_meta.get("major")
                            if (not _doc_row.major or _doc_row.major == "Đa ngành / Đại cương") and visual_pre_meta.get("major")
                            else _doc_row.major
                        )
                        _doc_row.faculty = _doc_row.faculty or visual_pre_meta.get("faculty")
                        _doc_row.university = _doc_row.university or visual_pre_meta.get("university")
                        _doc_row.academic_level = _doc_row.academic_level or visual_pre_meta.get("academicLevel")
                        if visual_pre_meta.get("subject") and visual_pre_meta.get("major"):
                            screen_meta_ready = True
                    if skip_ai_metadata or screen_meta_ready or already_tagged:
                        ai_meta = _heuristic_extract_metadata(_doc_row.name or storage_file.name, opening_sample)
                        _doc_row.subject = _doc_row.subject or ai_meta.get("subject")
                        _doc_row.major = (
                            ai_meta.get("major")
                            if (not _doc_row.major or _doc_row.major == "Đa ngành / Đại cương") and ai_meta.get("major")
                            else _doc_row.major
                        )
                        _doc_row.faculty = _doc_row.faculty or ai_meta.get("faculty")
                        _doc_row.university = _doc_row.university or ai_meta.get("university")
                        _doc_row.academic_level = _doc_row.academic_level or ai_meta.get("academicLevel")
                    else:
                        ai_meta = extract_textbook_metadata_with_ai(
                            filename=_doc_row.name or storage_file.name,
                            sample_text=opening_sample,
                            current_author=_doc_row.author_name,
                        )
                        _doc_row.subject = ai_meta.get("subject") or _doc_row.subject
                        _doc_row.major = ai_meta.get("major") or _doc_row.major
                        _doc_row.faculty = ai_meta.get("faculty") or _doc_row.faculty
                        _doc_row.university = ai_meta.get("university") or _doc_row.university
                        _doc_row.academic_level = ai_meta.get("academicLevel") or _doc_row.academic_level
                    if (
                        ai_meta.get("author")
                        and (not _doc_row.author_name or _doc_row.author_name.strip() == "Giảng viên UTH")
                    ):
                        _doc_row.author_name = ai_meta["author"]
                    _db_meta.commit()
            except Exception as meta_err:
                _db_meta.rollback()
                logger.warning(f"[DocumentService] AI metadata tagging skipped for {document_id}: {meta_err}")
            finally:
                _db_meta.close()
        except Exception as outer_meta_err:
            logger.warning(f"[DocumentService] Opening sample metadata warning: {outer_meta_err}")

        _abort_if_cancelled()

        # ─── BƯỚC 4: Phân đoạn ngữ nghĩa -> Lưu DB -> RAG ChromaDB ──────────────
        cache.set_upload_progress(document_id, progress=65, status="extracting", stage="chunking", total_pages=len(pages), run_id=eff_run_id)
        _update_doc_progress(document_id, progress=65, status="extracting", total_pages=len(pages), run_id=eff_run_id)
        try:
            chunks, chapters_metadata = TextChunker.chunk_by_semantic_blocks(pages, document_id)
        except EmptyChunksException as e:
            _mark_doc_error(document_id, str(e), stage="chunking_failed", run_id=eff_run_id)
            return
        except Exception as e:
            _mark_doc_error(document_id, f"Lỗi phân đoạn ngữ nghĩa: {str(e)}", stage="chunking_error", run_id=eff_run_id)
            return

        if not chunks:
            _mark_doc_error(document_id, "Tài liệu không tạo ra đoạn trích (chunk) hợp lệ nào sau khi phân đoạn.", stage="empty_chunks", run_id=eff_run_id)
            return

        _abort_if_cancelled()

        cache.set_upload_progress(document_id, progress=75, status="embedding", stage="saving_metadata", total_pages=len(pages), run_id=eff_run_id)
        _update_doc_progress(document_id, progress=75, status="embedding", total_pages=len(pages), chapters_count=len(chapters_metadata), run_id=eff_run_id)

        for db_attempt in range(5):
            _abort_if_cancelled()
            db = SessionLocal()
            try:
                doc_guard = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
                if doc_guard and eff_run_id and doc_guard.active_run_id and doc_guard.active_run_id != eff_run_id:
                    raise DocumentProcessingCancelled("Đã nhường chỗ cho phiên xử lý mới")
                # Xóa các mục cũ nếu có
                db.query(DocumentChapterDB).filter_by(document_id=document_id).delete()
                db.query(DocumentChunkDB).filter_by(document_id=document_id).delete()

                chapters_db = [
                    DocumentChapterDB(
                        id=f"ch-{document_id}-{ch['chapter_index']}",
                        document_id=document_id,
                        chapter_index=ch["chapter_index"],
                        title=UniversalFontEngine.sanitize_control_chars(str(ch["title"] or "")),
                        page_start=ch["page_start"],
                        page_end=ch["page_end"]
                    )
                    for ch in chapters_metadata
                ]
                db.add_all(chapters_db)

                chunks_db = [
                    DocumentChunkDB(
                        id=c["chunk_id"],
                        document_id=document_id,
                        page_number=c["page_number"],
                        chapter=UniversalFontEngine.sanitize_control_chars(str(c["chapter"] or "")),
                        char_count=c["char_count"],
                        text_snippet=UniversalFontEngine.sanitize_control_chars(str(c["text"] or "")),
                        images_json=json.dumps(c.get("images", [])) if c.get("images") else None
                    )
                    for c in chunks
                ]
                db.add_all(chunks_db)
                db.commit()

                # Đã lưu metadata vào CSDL, tiếp tục chuyển sang Pha 4 để lập chỉ mục vector RAG
                cache.set_upload_progress(document_id, progress=75, status="embedding", stage="indexing_vectors", total_pages=len(pages), chapters_count=len(chapters_metadata), run_id=eff_run_id)
                _update_doc_progress(document_id, progress=75, status="embedding", total_pages=len(pages), chapters_count=len(chapters_metadata), run_id=eff_run_id)
                break
            except DocumentProcessingCancelled:
                db.rollback()
                raise
            except Exception as e:
                db.rollback()
                if db_attempt < 4:
                    time.sleep(0.5 * (db_attempt + 1))
                else:
                    _mark_doc_error(document_id, f"Lỗi lưu trữ metadata vào CSDL: {str(e)}", stage="db_save_error", run_id=eff_run_id)
                    return
            finally:
                db.close()

        # Pha 4: Chuyển tiếp các chunks sang RAG Service để lập chỉ mục vector (ChromaDB)
        _abort_if_cancelled()
        cache.set_upload_progress(document_id, progress=85, status="embedding", stage="indexing_vectors", total_pages=len(pages), chapters_count=len(chapters_metadata), run_id=eff_run_id)
        _update_doc_progress(document_id, progress=85, status="embedding", run_id=eff_run_id)

        headers = _rag_internal_headers(user_id)

        # Chia lô 180 chunks/request để sách dày >1.000 trang (~2.500+ chunks) không bị ReadTimeout và retry lặp lại
        rag_batch_size = 180
        rag_success = True
        last_rag_error = ""
        total_chunks_cnt = len(chunks)

        for batch_start in range(0, total_chunks_cnt, rag_batch_size):
            batch_slice = chunks[batch_start:batch_start + rag_batch_size]
            batch_ok = False
            for attempt in range(1, 4):
                _abort_if_cancelled()
                try:
                    with httpx.Client(timeout=RAG_HTTP_TIMEOUT_SECONDS) as client:
                        res = client.post(
                            f"{RAG_SERVICE_URL}/index-chunks",
                            headers=headers,
                            json={
                                "document_id": document_id,
                                "chunks": batch_slice,
                                "chunk_offset": batch_start,
                                "replace_existing": (batch_start == 0),
                            }
                        )
                        if res.status_code == 200:
                            batch_ok = True
                            break
                        last_rag_error = f"RAG Service phản hồi lỗi ({res.status_code}): {res.text}"
                except Exception as e:
                    last_rag_error = f"Lỗi kết nối RAG Service ({RAG_SERVICE_URL}): {str(e)}"
                if attempt < 3:
                    time.sleep(2 ** (attempt - 1))
            if not batch_ok:
                rag_success = False
                break
            pct_now = min(98, 85 + int(((batch_start + len(batch_slice)) / max(1, total_chunks_cnt)) * 13))
            cache.set_upload_progress(document_id, progress=pct_now, status="embedding", stage="indexing_vectors", total_pages=len(pages), chapters_count=len(chapters_metadata), run_id=eff_run_id)
            _update_doc_progress(document_id, progress=pct_now, status="embedding", run_id=eff_run_id)

        if rag_success:
            logger.info(f"[DocumentService] True Readiness achieved: Vector indexing completed for document {document_id}")

        # Pha 5: Hoàn tất Sẵn Sàng Thật Sự + Đóng gói bundle cho Distributed GPU Worker (nếu có phần khó)
        if rag_success:
            _abort_if_cancelled()
            bundle_res: Dict[str, Any] = {"hasBundle": False}
            if worker_dispatch_on and eff_run_id and ext in ("pdf", "docx"):
                bundle_src_bytes = b""
                try:
                    bundle_src_bytes = content if content else (storage_file.read_bytes() if storage_file.exists() else b"")
                    if bundle_src_bytes:
                        bundle_res = build_and_save_worker_bundle(
                            document_id=document_id,
                            run_id=eff_run_id,
                            ext=ext,
                            file_bytes=bundle_src_bytes,
                            parsed_pages=pages,
                            scan_language=active_scan_lang,
                        )
                except Exception as b_err:
                    logger.warning(f"[WorkerBundle] Non-fatal bundle packaging warning for {document_id}: {b_err}")
                finally:
                    bundle_src_bytes = b""

            should_save_ocr_or_parse_meta = (
                bool(docx_parse_warnings)
                or bool(docx_parse_meta)
                or (not skip_screening and (is_heavy_ocr_lane or skip_visual_confirm))
            )
            if should_save_ocr_or_parse_meta:
                db_ocr_done = SessionLocal()
                try:
                    od = db_ocr_done.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
                    if od and (not eff_run_id or not od.active_run_id or od.active_run_id == eff_run_id):
                        existing_om = _parse_ocr_meta(getattr(od, "ocr_meta_json", None)) or {}
                        if is_heavy_ocr_lane or skip_visual_confirm or docx_parse_meta.get("docxOcrPages"):
                            empty_pages = sum(1 for t in parsed_page_texts if len((t or "").strip()) < 20)
                            existing_om["completedOcrPages"] = int(
                                docx_parse_meta.get("docxOcrPages") or max(0, len(pages) - empty_pages)
                            )
                            existing_om["totalPages"] = len(pages)
                            existing_om["ocrCompletedAt"] = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%d/%m/%Y %H:%M")
                            if "ocrWarning" not in existing_om:
                                existing_om["ocrWarning"] = True
                        if docx_parse_meta.get("unsupportedMathTypeCount"):
                            existing_om["unsupportedMathTypeCount"] = int(docx_parse_meta["unsupportedMathTypeCount"])
                        if docx_parse_warnings:
                            existing_om["parseWarnings"] = list(docx_parse_warnings)
                        od.ocr_meta_json = json.dumps(existing_om, ensure_ascii=False)
                        db_ocr_done.commit()
                except Exception:
                    db_ocr_done.rollback()
                finally:
                    db_ocr_done.close()
            final_doc_status = _update_doc_progress(document_id, progress=100, status="ready", error_message=None, run_id=eff_run_id)
            if worker_dispatch_on and bundle_res.get("hasBundle") and bundle_res.get("bundlePath") and eff_run_id:
                db_wq = SessionLocal()
                try:
                    from .routers.worker_queue import enqueue_worker_upgrade_job
                    q_doc = db_wq.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
                    if q_doc and (not q_doc.active_run_id or q_doc.active_run_id == eff_run_id):
                        enqueue_worker_upgrade_job(
                            db=db_wq,
                            document_id=document_id,
                            run_id=eff_run_id,
                            bundle_path=bundle_res["bundlePath"],
                            scan_language=active_scan_lang,
                            total_slots=int(bundle_res.get("totalSlots") or 0),
                            max_attempts=worker_max_att,
                        )
                except Exception as wq_err:
                    db_wq.rollback()
                    logger.warning(f"[WorkerQueue] Enqueue warning for {document_id}: {wq_err}")
                finally:
                    db_wq.close()

            # Nếu là phiên bản mới trong Đời sách (Lineage), đặt bản mới làm mặc định chỉ sau khi sẵn sàng 100%
            if not preserve_active_version:
                db_lin = SessionLocal()
                try:
                    ready_doc = db_lin.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
                    if (
                        ready_doc
                        and getattr(ready_doc, "lineage_id", None)
                        and (not eff_run_id or not ready_doc.active_run_id or ready_doc.active_run_id == eff_run_id)
                    ):
                        siblings = (
                            db_lin.query(DocumentDB)
                            .filter(or_(DocumentDB.lineage_id == ready_doc.lineage_id, DocumentDB.id == ready_doc.lineage_id))
                            .all()
                        )
                        prev_active = max(
                            [s for s in siblings if s.id != ready_doc.id and int(getattr(s, "is_active_version", 0) or 0) == 1],
                            key=lambda s: (int(getattr(s, "version_number", 1) or 1), getattr(s, "created_at", None) or datetime.min),
                            default=None,
                        )
                        if prev_active is None:
                            prev_active = max(
                                [s for s in siblings if s.id != ready_doc.id and str(getattr(s, "status", "") or "").lower() == "ready"],
                                key=lambda s: (int(getattr(s, "version_number", 1) or 1), getattr(s, "created_at", None) or datetime.min),
                                default=None,
                            )
                        prev_scope = str(getattr(prev_active, "sharing_scope", "private") or "private").strip().lower() if prev_active else "private"
                        prev_is_public = bool(prev_active and int(getattr(prev_active, "is_shared", 0) or 0) == 1 and prev_scope != "private")
                        if str(getattr(ready_doc, "status", "") or "").lower() == "ready":
                            if prev_is_public:
                                ready_doc.is_shared = 1
                                ready_doc.sharing_scope = prev_scope
                                ready_doc.is_approved = int(getattr(prev_active, "is_approved", 0) or 0)
                            for sib in siblings:
                                sib.is_active_version = 1 if sib.id == ready_doc.id else 0
                            db_lin.commit()
                except Exception as lin_err:
                    db_lin.rollback()
                    logger.warning(f"[Lineage] Active version promotion warning for {document_id}: {lin_err}")
                finally:
                    db_lin.close()
            if final_doc_status == "ready":
                cache.set_upload_progress(document_id, progress=100, status="ready", stage="completed", total_pages=len(pages), chapters_count=len(chapters_metadata), run_id=eff_run_id)
        else:
            _mark_doc_error(document_id, last_rag_error, stage="rag_error", run_id=eff_run_id)
    except DocumentProcessingCancelled:
        logger.info(f"[DocumentService] Pipeline stopped cleanly on cancel request: {document_id}")
        return
    finally:
        if is_heavy_ocr_lane:
            with _ocr_active_counter_lock:
                _ocr_jobs_in_flight = max(0, _ocr_jobs_in_flight - 1)
        active_sem.release()
        try:
            active_now = cache.get_active_run_id(document_id) if eff_run_id else None
            if not eff_run_id or not active_now or active_now == eff_run_id:
                cache.clear_cancel_flag(document_id)
        except Exception:
            pass
        gc.collect()


def _get_system_max_upload_mb() -> Optional[int]:
    try:
        return int(get_tier_policy("PRO_MONTH").get("max_mb", 50))
    except Exception:
        return None


@app.get("/health")
async def health():
    """Kiểm tra sức khỏe dịch vụ và thông số cấu hình"""
    sys_max = _get_system_max_upload_mb()
    return {
        "status": "healthy",
        "service": "document-service",
        "maxUploadSizeMb": sys_max if sys_max is not None else MAX_UPLOAD_SIZE_MB,
        "ragServiceUrl": RAG_SERVICE_URL,
        "storageDir": str(STORAGE_DIR)
    }


def _check_structural_gate_file(
    file_path: Path,
    filename: str,
    ext: str,
    total_bytes: int,
    max_bytes: int,
    max_pdf_pages: int,
) -> Dict[str, Any]:
    """Tầng 0 trên đĩa (0MB RAM đệm): kiểm tra magic byte, ZIP-bomb DOCX, PDF mật khẩu & DoS trang."""
    if check_structural_gate is not _ORIGINAL_CHECK_STRUCTURAL_GATE:
        return check_structural_gate(file_path.read_bytes(), filename, ext, max_bytes, max_pdf_pages)

    if total_bytes <= 0 or not file_path.exists():
        return {
            "ok": False,
            "error": "Tệp rỗng (0 bytes). Vui lòng chọn tệp có nội dung hợp lệ.",
            "severity": "low",
            "violation_type": "empty_file",
        }
    if total_bytes > max_bytes:
        mb = round(max_bytes / (1024 * 1024))
        return {
            "ok": False,
            "error": f"Kích thước tệp vượt quá giới hạn dung lượng của gói ({mb} MB).",
            "severity": "low",
            "violation_type": "oversize_file",
        }

    ext_l = (ext or "").strip().lower()
    with open(file_path, "rb") as fh:
        head_bytes = fh.read(4096)

    if ext_l == "pdf":
        if not head_bytes.startswith(b"%PDF"):
            return {
                "ok": False,
                "error": "Cấu trúc tệp PDF không hợp lệ hoặc đã bị đổi phần mở rộng.",
                "severity": "low",
                "violation_type": "invalid_magic_byte",
            }
        try:
            from . import pre_screener as _ps_mod
            fitz_mod = getattr(_ps_mod, "fitz", None)
        except Exception:
            fitz_mod = None
        if fitz_mod is not None and hasattr(fitz_mod, "open"):
            pdf_doc = None
            try:
                pdf_doc = fitz_mod.open(str(file_path))
                if pdf_doc.is_encrypted and not pdf_doc.authenticate(""):
                    return {
                        "ok": False,
                        "error": "Tài liệu PDF đang được bảo vệ bằng mật khẩu. Vui lòng gỡ mật khẩu trước khi tải lên.",
                        "severity": "low",
                        "violation_type": "encrypted_pdf",
                    }
                page_count = len(pdf_doc)
                if page_count <= 0:
                    return {
                        "ok": False,
                        "error": "Tệp PDF không chứa trang nào hợp lệ.",
                        "severity": "low",
                        "violation_type": "empty_pdf",
                    }
                if page_count > max_pdf_pages:
                    return {
                        "ok": False,
                        "error": f"Tệp PDF có {page_count} trang, vượt quá ngưỡng an toàn hệ thống ({max_pdf_pages} trang).",
                        "severity": "high",
                        "violation_type": "page_bomb_pdf",
                    }
                return {"ok": True, "page_count": page_count}
            except Exception as exc:
                return {
                    "ok": False,
                    "error": f"Không thể mở cấu trúc tệp PDF: {str(exc)[:140]}",
                    "severity": "low",
                    "violation_type": "corrupted_pdf",
                }
            finally:
                if pdf_doc is not None:
                    try:
                        pdf_doc.close()
                    except Exception:
                        pass
        return {"ok": True, "page_count": 0}

    if ext_l == "docx":
        if not head_bytes.startswith(b"PK\x03\x04"):
            return {
                "ok": False,
                "error": "Cấu trúc tệp Word (.docx) không hợp lệ.",
                "severity": "low",
                "violation_type": "invalid_magic_byte",
            }
        try:
            from .pre_screener import (
                MAX_DOCX_UNCOMPRESSED_BYTES,
                MAX_DOCX_ZIP_ENTRIES,
                MAX_DOCX_ZIP_RATIO,
            )
            with zipfile.ZipFile(str(file_path)) as zf:
                infos = zf.infolist()
                if len(infos) > MAX_DOCX_ZIP_ENTRIES:
                    return {
                        "ok": False,
                        "error": "Tệp Word chứa quá nhiều thành phần nén bất thường (nghi vấn ZIP-bomb).",
                        "severity": "critical",
                        "violation_type": "zip_bomb_docx",
                    }
                total_uncompressed = sum(max(0, int(i.file_size)) for i in infos)
                ratio = total_uncompressed / max(1, total_bytes)
                if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES or ratio > MAX_DOCX_ZIP_RATIO:
                    return {
                        "ok": False,
                        "error": "Tệp Word có tỷ lệ giải nén bất thường vượt ngưỡng an toàn (ZIP-bomb).",
                        "severity": "critical",
                        "violation_type": "zip_bomb_docx",
                    }
        except zipfile.BadZipFile:
            return {
                "ok": False,
                "error": "Tệp DOCX bị hỏng cấu trúc lưu trữ ZIP.",
                "severity": "low",
                "violation_type": "corrupted_docx",
            }
        return {"ok": True, "page_count": 0}

    if ext_l == "txt":
        if b"\x00" in head_bytes and not head_bytes.startswith((b"\xff\xfe", b"\xfe\xff")):
            return {
                "ok": False,
                "error": "Tệp văn bản (.txt) chứa dữ liệu nhị phân không hợp lệ.",
                "severity": "low",
                "violation_type": "binary_disguised_txt",
            }
        return {"ok": True, "page_count": 1}

    return {
        "ok": False,
        "error": f"Định dạng '.{ext_l}' không được hỗ trợ.",
        "severity": "low",
        "violation_type": "unsupported_ext",
    }


def _precheck_upload_sync(
    user_id: str,
    claimed_role: str,
    caller_email: Optional[str],
    parent_document_id: Optional[str] = None,
) -> Dict[str, Any]:
    plan_tier = get_user_plan_tier(user_id, caller_email)
    real_role = check_upload_allowed(user_id, claimed_role, cache, plan_tier)
    tier_policy = get_tier_policy(plan_tier, real_role)
    mod_policy = get_moderation_policy()
    max_allowed_docs = int(tier_policy.get("max_docs", 3))
    max_upload_mb = int(tier_policy.get("max_mb", 15))
    max_quarantined_allowed = int(mod_policy.get("max_quarantined_files", 10))
    max_pdf_pages = int(mod_policy.get("max_pdf_pages", 2000))
    pending_ocr_limit = int(mod_policy.get("pending_ocr_confirm_limit", 3))

    _lazy_cleanup_stale_ocr_waits()

    db_pre = SessionLocal()
    try:
        from .routers.lineage_dedup import count_distinct_user_lineages, resolve_scope_user_ids
        scope_uids = resolve_scope_user_ids(user_id, caller_email, real_role, AUTH_DB_PATH)
        clean_parent_id = parent_document_id.strip() if isinstance(parent_document_id, str) and parent_document_id.strip() else None
        is_valid_new_version = False
        if clean_parent_id:
            p_doc = db_pre.execute(select(DocumentDB).filter_by(id=clean_parent_id)).scalar_one_or_none()
            if p_doc and (p_doc.user_id in scope_uids or real_role in EXEMPT_ROLES):
                is_valid_new_version = True
        if not is_valid_new_version:
            current_doc_count = count_distinct_user_lineages(db_pre, scope_uids)
            if current_doc_count >= max_allowed_docs:
                raise HTTPException(
                    status_code=status.HTTP_402_PAYMENT_REQUIRED,
                    detail=f"Tài khoản gói {plan_tier} đã đạt giới hạn tối đa {max_allowed_docs} giáo trình (hiện có: {current_doc_count} tài liệu). Vui lòng nâng cấp lên Gói PRO để nạp giáo trình không giới hạn!"
                )

        pending_ocr_waits = db_pre.query(DocumentDB).filter(
            DocumentDB.user_id == user_id,
            DocumentDB.status == "awaiting_ocr_confirm",
        ).count()
        if pending_ocr_waits >= pending_ocr_limit and real_role not in EXEMPT_ROLES:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Bạn đang có {pending_ocr_waits}/{pending_ocr_limit} tệp scan chờ xác nhận quét OCR. Vui lòng bấm Chấp nhận hoặc Hủy bớt tệp đang chờ trước khi tải thêm tệp mới."
            )

        quarantined_cnt = db_pre.query(DocumentDB).filter(
            DocumentDB.user_id == user_id,
            DocumentDB.status.in_(["quarantined", "appealing"]),
        ).count()
        if quarantined_cnt >= max_quarantined_allowed and real_role not in EXEMPT_ROLES:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Bạn đang có quá nhiều tệp bị cách ly chưa xử lý (tối đa {max_quarantined_allowed} tệp). Vui lòng xóa bớt tệp lỗi hoặc chờ Quản trị viên xét duyệt khiếu nại."
            )
    finally:
        db_pre.close()

    return {
        "plan_tier": plan_tier,
        "real_role": real_role,
        "max_upload_mb": max_upload_mb,
        "max_pdf_pages": max_pdf_pages,
    }


def _create_temp_upload_file(ext: str) -> Any:
    TMP_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    return tempfile.NamedTemporaryFile(
        mode="wb",
        prefix="up_",
        suffix=f".{ext}",
        dir=str(TMP_UPLOAD_DIR),
        delete=False,
    )


def _finalize_upload_from_disk_sync(
    tmp_path: Path,
    total_bytes: int,
    file_hash: str,
    filename: str,
    ext: str,
    max_bytes: int,
    max_pdf_pages: int,
    user_id: str,
    real_role: str,
    caller_email: Optional[str],
    scan_language: str,
    parent_document_id: Optional[str],
    version_note: Optional[str],
) -> Dict[str, Any]:
    struct_check = _check_structural_gate_file(
        tmp_path,
        filename,
        ext,
        total_bytes,
        max_bytes,
        max_pdf_pages,
    )
    db_fin = SessionLocal()
    try:
        if not struct_check.get("ok"):
            sev = struct_check.get("severity") or "low"
            err_msg = struct_check.get("error") or "Cấu trúc tệp không hợp lệ."
            if sev in ("high", "critical"):
                enf = record_violation_and_enforce(
                    db_fin,
                    cache,
                    user_id,
                    caller_email,
                    real_role,
                    None,
                    filename,
                    struct_check.get("violation_type") or "structural_attack",
                    sev,
                    err_msg,
                )
                if isinstance(enf, dict) and enf.get("warningMessage"):
                    err_msg = f"{err_msg} ({enf['warningMessage']})"
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=err_msg,
            )

        global_blocked = None
        try:
            global_blocked = db_fin.execute(select(BlockedDocumentHashDB).filter_by(file_hash=file_hash)).scalar_one_or_none()
        except Exception:
            try:
                db_fin.rollback()
            except Exception:
                pass
            global_blocked = None
        if global_blocked and real_role != "admin":
            enf = record_violation_and_enforce(
                db_fin,
                cache,
                user_id,
                caller_email,
                real_role,
                None,
                filename,
                "repeat_blocked_hash",
                "high",
                f"Tải lên tệp '{filename}' trùng SHA-256 với tệp vi phạm đã bị Admin từ chối vĩnh viễn.",
            )
            warn_txt = f" {enf['warningMessage']}" if isinstance(enf, dict) and enf.get("warningMessage") else ""
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Tệp này trùng khớp với nội dung vi phạm đã bị Quản trị viên từ chối vĩnh viễn và không thể tải lên lại.{warn_txt}",
            )

        blocked_dup = db_fin.query(DocumentDB).filter(
            DocumentDB.user_id == user_id,
            DocumentDB.file_hash == file_hash,
            DocumentDB.status.in_(["quarantined", "appealing", "rejected_final"]),
        ).first()
        if blocked_dup:
            enf = record_violation_and_enforce(
                db_fin,
                cache,
                user_id,
                caller_email,
                real_role,
                blocked_dup.id,
                filename,
                "repeat_blocked_hash",
                "high",
                f"Tải lại tệp '{filename}' trùng khớp SHA-256 với tệp đã bị chặn trước đó ({blocked_dup.id}).",
            )
            warn_txt = f" {enf['warningMessage']}" if isinstance(enf, dict) and enf.get("warningMessage") else ""
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Tệp '{filename}' giống hệt nội dung tệp đang bị chặn trước đó ('{blocked_dup.name}'). Vui lòng dùng nút Khiếu nại ở tài liệu đó nếu bạn cho rằng hệ thống lọc nhầm.{warn_txt}",
            )

        existing_doc = (
            db_fin.query(DocumentDB)
            .filter(
                DocumentDB.file_hash == file_hash,
                ~DocumentDB.status.in_(["error", "cancelled", "awaiting_ocr_confirm", "awaiting_lineage_confirm", "quarantined", "rejected_final"]),
                or_(
                    DocumentDB.user_id == user_id,
                    DocumentDB.is_shared == 1,
                    DocumentDB.sharing_scope == "public",
                ),
            )
            .order_by(DocumentDB.is_shared.asc(), DocumentDB.created_at.desc())
            .first()
        )
        if existing_doc:
            is_shared_dup = existing_doc.user_id != user_id
            dup_scope_label = "Thư viện giáo trình dùng chung" if is_shared_dup else "Kho giáo trình cá nhân của bạn"
            return {
                "duplicate_response": {
                    "status": "duplicate",
                    "isDuplicate": True,
                    "duplicateType": "exact",
                    "duplicateScope": "shared" if is_shared_dup else "personal",
                    "existingDocId": existing_doc.id,
                    "existingDocName": existing_doc.name,
                    "message": f"Tài liệu này đã tồn tại trong {dup_scope_label} với tên '{existing_doc.name}' (trùng khớp 100% nội dung SHA-256). Không thể tải bản trùng lặp.",
                    "document": {
                        "id": existing_doc.id,
                        "userId": existing_doc.user_id,
                        "name": existing_doc.name,
                        "size": existing_doc.file_size,
                        "totalPages": existing_doc.total_pages,
                        "chaptersCount": existing_doc.chapters_count,
                        "status": existing_doc.status,
                        "progress": existing_doc.progress,
                        "fileHash": file_hash,
                        "isShared": bool(getattr(existing_doc, "is_shared", 0)),
                        "lineageId": getattr(existing_doc, "lineage_id", None) or existing_doc.id,
                        "versionNumber": int(getattr(existing_doc, "version_number", 1) or 1),
                        "isActiveVersion": bool(getattr(existing_doc, "is_active_version", 1)),
                        "isDuplicate": True,
                        "duplicateType": "exact",
                        "uploadedAt": "Tái sử dụng (Deduplicated)",
                    },
                }
            }

        target_lineage_id = None
        next_version_number = 1
        initial_is_active = 1
        parent_shared = 0
        parent_scope = "private"
        clean_parent_id = parent_document_id.strip() if isinstance(parent_document_id, str) and parent_document_id.strip() else None
        clean_ver_note = version_note.strip()[:300] if isinstance(version_note, str) and version_note.strip() else None
        if clean_parent_id:
            parent_doc = db_fin.execute(select(DocumentDB).filter_by(id=clean_parent_id)).scalar_one_or_none()
            if not parent_doc:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy giáo trình gốc để nối Đời sách.")
            from .routers.lineage_dedup import resolve_scope_user_ids
            scope_uids = resolve_scope_user_ids(user_id, None, real_role, AUTH_DB_PATH)
            if parent_doc.user_id not in scope_uids and real_role != "admin":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Chỉ chủ sở hữu tệp gốc mới có quyền cập nhật phiên bản mới vào Đời sách này.",
                )
            target_lineage_id = getattr(parent_doc, "lineage_id", None) or parent_doc.id
            if not getattr(parent_doc, "lineage_id", None):
                parent_doc.lineage_id = target_lineage_id
            siblings = (
                db_fin.query(DocumentDB)
                .filter(or_(DocumentDB.lineage_id == target_lineage_id, DocumentDB.id == target_lineage_id))
                .all()
            )
            max_ver = max([int(getattr(s, "version_number", 1) or 1) for s in siblings] + [1])
            next_version_number = max_ver + 1
            initial_is_active = 0
            # Đợt C2: phiên bản mới giữ riêng tư khi đang xử lý; chỉ đồng bộ chia sẻ khi đạt `ready`
            parent_shared = 0
            parent_scope = "private"

        clean_scan_lang = (scan_language or "auto").strip().lower()
        if clean_scan_lang not in ("auto", "vi", "en", "zh", "zh-tw", "ja", "ko", "ru", "de", "fr"):
            clean_scan_lang = "auto"

        file_size_str = _format_file_size(total_bytes)
        STORAGE_DIR.mkdir(parents=True, exist_ok=True)

        # Đợt C2: Sinh ID giáo trình theo UUID để không bao giờ tái sử dụng ID cũ đã xóa gây đụng vector ChromaDB
        doc_id = ""
        storage_file: Optional[Path] = None
        new_run_id = ""
        with _doc_id_alloc_lock:
            for _attempt in range(4):
                candidate_id = f"tb-{uuid4().hex[:10]}"
                eff_lineage = target_lineage_id or candidate_id
                cand_storage = STORAGE_DIR / f"{candidate_id}_{filename}"
                doc_record = DocumentDB(
                    id=candidate_id,
                    user_id=user_id,
                    name=filename,
                    file_path=str(cand_storage),
                    file_size=file_size_str,
                    file_hash=file_hash,
                    total_pages=0,
                    chapters_count=0,
                    status="screening",
                    progress=15,
                    scan_language=clean_scan_lang,
                    moderation_status="pending",
                    lineage_id=eff_lineage,
                    version_number=next_version_number,
                    is_active_version=initial_is_active,
                    version_note=clean_ver_note,
                    is_shared=parent_shared,
                    sharing_scope=parent_scope,
                    created_at=datetime.now(timezone.utc).replace(tzinfo=None),
                )
                try:
                    db_fin.add(doc_record)
                    db_fin.flush()
                    new_run_id = _assign_new_run_id(candidate_id, db=db_fin)
                    os.replace(str(tmp_path), str(cand_storage))
                    db_fin.commit()
                    doc_id = candidate_id
                    storage_file = cand_storage
                    break
                except IntegrityError:
                    db_fin.rollback()
                except OSError:
                    # Fallback nếu khác filesystem: commit sau khi shutil.move
                    shutil.move(str(tmp_path), str(cand_storage))
                    db_fin.commit()
                    doc_id = candidate_id
                    storage_file = cand_storage
                    break

        if not doc_id or storage_file is None:
            raise HTTPException(status_code=500, detail="Không thể cấp phát mã định danh tài liệu duy nhất.")

        return {
            "duplicate_response": None,
            "doc_id": doc_id,
            "storage_file": str(storage_file),
            "file_size_str": file_size_str,
            "clean_scan_lang": clean_scan_lang,
            "eff_lineage": target_lineage_id or doc_id,
            "next_version_number": next_version_number,
            "initial_is_active": initial_is_active,
            "clean_ver_note": clean_ver_note,
            "new_run_id": new_run_id,
        }
    finally:
        db_fin.close()


def _build_upload_accepted_payload(fin: Dict[str, Any], filename: str, user_id: str) -> Dict[str, Any]:
    return {
        "message": "Đã tiếp nhận tệp. Hệ thống đang chạy quy trình kiểm duyệt & bóc tách 1 lần duy nhất.",
        "document": {
            "id": fin["doc_id"],
            "userId": user_id,
            "name": filename,
            "size": fin["file_size_str"],
            "totalPages": 0,
            "chaptersCount": 0,
            "status": "screening",
            "progress": 15,
            "scanLanguage": fin["clean_scan_lang"],
            "moderationStatus": "pending",
            "lineageId": fin["eff_lineage"],
            "versionNumber": fin["next_version_number"],
            "isActiveVersion": bool(fin["initial_is_active"]),
            "versionNote": fin["clean_ver_note"] or "",
            "uploadedAt": "Vừa xong",
        },
    }


@app.post("/upload", status_code=status.HTTP_202_ACCEPTED)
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
    cache.set_upload_progress(doc_id, progress=15, status="screening", stage="queued_screening", run_id=new_run_id)

    background_tasks.add_task(
        process_document_pipeline,
        document_id=doc_id,
        file_path=storage_file_str,
        filename=filename,
        ext=ext,
        user_id=user_id,
        skip_screening=False,
        scan_language=clean_scan_lang,
        user_role=real_role,
        user_email=caller_email,
        cancel_check=lambda d_id=doc_id, r_id=new_run_id: cache.is_run_stale_or_cancelled(d_id, r_id),
        run_id=new_run_id,
    )

    return _build_upload_accepted_payload(fin, filename, user_id)


def _latest_worker_job_map(db: Session, doc_ids: List[str]) -> Dict[str, WorkerUpgradeJobDB]:
    """Lấy bản ghi WorkerUpgradeJobDB mới nhất cho mỗi document_id để đồng bộ trạng thái nâng cấp lên UI."""
    if not doc_ids:
        return {}
    rows = (
        db.query(WorkerUpgradeJobDB)
        .filter(WorkerUpgradeJobDB.document_id.in_(doc_ids))
        .order_by(WorkerUpgradeJobDB.created_at.desc())
        .all()
    )
    out: Dict[str, WorkerUpgradeJobDB] = {}
    for row in rows:
        if row.document_id and row.document_id not in out:
            out[row.document_id] = row
    return out


def _serialize_worker_fields(doc: DocumentDB, latest_job: Optional[WorkerUpgradeJobDB] = None) -> Dict[str, Any]:
    w_status = getattr(doc, "worker_status", None) or "none"
    w_prog: Optional[int] = None
    w_stage: Optional[str] = None
    w_completed_at: Optional[str] = None
    if latest_job is not None:
        w_prog = int(latest_job.progress or 0)
        w_stage = latest_job.stage
        if latest_job.completed_at:
            w_completed_at = latest_job.completed_at.isoformat()
    elif w_status == "completed":
        w_prog = 100
    return {
        "workerStatus": w_status,
        "workerProgress": w_prog,
        "workerStage": w_stage,
        "workerCompletedAt": w_completed_at,
    }


@app.get("/{document_id}/progress")
@app.get("/progress/{document_id}")
@app.get("/documents/{document_id}/progress", tags=["quanta_tool"])
def get_document_progress(document_id: str, db: Session = Depends(get_db)):
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy giáo trình.")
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
        from .routers.lineage_dedup import parse_similar_meta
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
    cached = cache.get_upload_progress(document_id)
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


def _extract_caller_identity(
    user_info: Optional[Dict[str, Any]],
    fallback_user_id: Optional[str] = None,
) -> tuple:
    uid = str(
        ((user_info or {}).get("user_id") or (user_info or {}).get("id") or fallback_user_id or "")
    ).strip()
    role = str((user_info or {}).get("role") or "").strip().lower()
    email = str((user_info or {}).get("email") or "").strip().lower()
    return uid, role, email


def _is_doc_owner_or_staff(
    doc: DocumentDB,
    user_info: Optional[Dict[str, Any]],
    fallback_user_id: Optional[str] = None,
) -> tuple:
    uid, role, email = _extract_caller_identity(user_info, fallback_user_id)
    is_staff = role in ("admin", "super_admin", "head_of_department") or uid in ("admin", "usr-adm-quizgen")
    doc_uid = str(doc.user_id or "").strip()
    base_uid = uid[:-7] if uid.endswith("__staff") else uid
    base_doc_uid = doc_uid[:-7] if doc_uid.endswith("__staff") else doc_uid
    dev_aliases = {"lec-001", "usr-lec-001", "usr-lec-003", "usr-lec-005"}
    is_owner = bool(
        uid
        and doc_uid
        and (
            doc_uid == uid
            or (not uid.endswith("__stu") and not doc_uid.endswith("__stu") and base_uid and base_uid == base_doc_uid)
            or (email and doc_uid.lower() == email)
            or ({doc_uid, uid}.issubset(dev_aliases))
        )
    )
    return uid, is_staff, is_owner


def _assert_doc_write_permission(
    doc: DocumentDB,
    user_info: Optional[Dict[str, Any]],
    fallback_user_id: Optional[str] = None,
    action_label: str = "thao tác trên",
) -> str:
    uid, is_staff, is_owner = _is_doc_owner_or_staff(doc, user_info, fallback_user_id)
    if is_staff or is_owner:
        return uid or str(doc.user_id or "system")
    is_dev_env = os.getenv("ENVIRONMENT", "development").lower() in ("development", "dev", "local")
    if not uid and is_dev_env and (not doc.user_id or doc.user_id in ("lec-001", "usr-lec-001", "usr-lec-003", "usr-lec-005", "admin")):
        return "lec-001"
    if not uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập để thực hiện thao tác này.",
        )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Bạn không có quyền {action_label} tài liệu của giảng viên khác.",
    )


def _assert_doc_read_permission(
    doc: DocumentDB,
    user_info: Optional[Dict[str, Any]],
    require_auth_for_private_in_prod: bool = False,
) -> None:
    doc_scope = str(getattr(doc, "sharing_scope", "private") or "private").strip().lower()
    doc_status = str(getattr(doc, "status", "ready") or "ready").strip().lower()
    is_shared_doc = bool(getattr(doc, "is_shared", 0)) and doc_scope != "private" and doc_status == "ready"
    uid, is_staff, is_owner = _is_doc_owner_or_staff(doc, user_info)
    if is_staff or is_owner or is_shared_doc:
        return
    if uid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bạn không có quyền truy cập giáo trình riêng tư của giảng viên khác.",
        )
    is_dev_env = os.getenv("ENVIRONMENT", "development").lower() in ("development", "dev", "local")
    if require_auth_for_private_in_prod and not is_dev_env:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Yêu cầu xác thực để tải tài liệu riêng tư.",
        )


@app.post("/documents/{document_id}/retry")
@app.post("/documents/retry/{document_id}")
def retry_document_pipeline(
    document_id: str,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    with _ocr_confirm_lock:
        doc = db.query(DocumentDB).filter_by(id=document_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Không tìm thấy giáo trình.")

        _assert_doc_write_permission(doc, user_info, fallback_user_id=user_id, action_label="chạy lại")

        if doc.status in ("quarantined", "appealing", "rejected_final"):
            raise HTTPException(
                status_code=400,
                detail="Tài liệu đang bị cách ly hoặc chưa qua kiểm duyệt quy chuẩn, không thể chạy lại tự động — vui lòng dùng luồng Khiếu nại/Duyệt Admin.",
            )

        target_path = doc.file_path
        if not target_path or not os.path.exists(target_path):
            alt_path = STORAGE_DIR / os.path.basename(doc.file_path) if doc.file_path else None
            if alt_path and alt_path.exists():
                target_path = str(alt_path)
                doc.file_path = str(alt_path)
            else:
                matched = list(STORAGE_DIR.glob(f"{doc.id}_*"))
                if matched:
                    target_path = str(matched[0])
                    doc.file_path = target_path
                else:
                    raise HTTPException(status_code=400, detail="Tệp vật lý không còn lưu trên máy chủ.")

        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        doc.status = "extracting"
        doc.progress = 15
        doc.error_message = None
        doc.created_at = now_utc
        doc.updated_at = now_utc
        new_run_id = _assign_new_run_id(doc.id, db=db)
        db.commit()

    cache.set_upload_progress(document_id, progress=15, status="extracting", stage="queued", run_id=new_run_id)
    ext = doc.name.rsplit(".", 1)[-1].lower() if "." in doc.name else "pdf"
    background_tasks.add_task(
        process_document_pipeline,
        document_id=doc.id,
        file_path=target_path,
        filename=doc.name,
        ext=ext,
        user_id=doc.user_id,
        cancel_check=lambda d_id=doc.id, r_id=new_run_id: cache.is_run_stale_or_cancelled(d_id, r_id),
        run_id=new_run_id,
    )
    return {
        "status": "success",
        "message": f"Đã kích hoạt tái xử lý giáo trình '{doc.name}' thành công.",
        "document_id": doc.id
    }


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
    from .batch_reprocess import (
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
        cache_client=cache,
        session_factory=SessionLocal,
        reprocess_fn=_reprocess_single_document_sync,
        mode=clean_mode,
        scope=clean_scope,
        doc_ids=clean_doc_ids,
    )


@app.post("/reprocess-corrupted/start")
@app.post("/documents/reprocess-corrupted/start")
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


@app.post("/admin/batch-reprocess")
@app.post("/documents/admin/batch-reprocess")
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


@app.post("/reprocess-rag/start")
@app.post("/documents/reprocess-rag/start")
async def start_batch_reprocess_rag(
    max_docs: int = Query(200, ge=1, le=500),
    user_info: Optional[Dict] = Depends(get_optional_user_info),
):
    """Khởi chạy worker nền chạy lại bóc tách & lập chỉ mục vector RAG toàn kho."""
    actor_role = ((user_info or {}).get("role") or "").strip().lower()
    if actor_role != "admin":
        raise HTTPException(status_code=403, detail="Chỉ quản trị viên mới có quyền quét sửa lỗi hàng loạt toàn hệ thống.")
    return await _run_batch_reprocess_start(max_docs=max_docs, mode="rag", scope="all")


@app.get("/reprocess-corrupted/status")
@app.get("/documents/reprocess-corrupted/status")
async def get_batch_reprocess_corrupted_status(
    user_info: Optional[Dict] = Depends(get_optional_user_info),
):
    """Trả về trạng thái & % tiến trình quét sửa lỗi font toàn kho cho Admin."""
    from .batch_reprocess import read_batch_reprocess_status

    actor_role = ((user_info or {}).get("role") or "").strip().lower()
    if actor_role != "admin":
        raise HTTPException(status_code=403, detail="Chỉ quản trị viên mới có quyền xem tiến trình phục hồi font.")

    return read_batch_reprocess_status(cache)


@app.post("/reprocess-corrupted/cancel")
@app.post("/documents/reprocess-corrupted/cancel")
async def cancel_batch_reprocess_corrupted_documents(
    user_info: Optional[Dict] = Depends(get_optional_user_info),
):
    """Dừng khẩn cấp tiến trình Quét Font & Đồng bộ RAG đang chạy và mở khóa UI cho Admin."""
    from .batch_reprocess import cancel_batch_reprocess_job

    actor_role = ((user_info or {}).get("role") or "").strip().lower()
    if actor_role != "admin":
        raise HTTPException(status_code=403, detail="Chỉ quản trị viên mới có quyền dừng tiến trình phục hồi font.")

    return cancel_batch_reprocess_job(cache)


class OcrConfirmRequest(BaseModel):
    action: str = "proceed"  # "proceed" | "cancel"


@app.post("/{document_id}/confirm-ocr")
@app.post("/documents/{document_id}/confirm-ocr")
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

    with _ocr_confirm_lock:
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
            cache.set_cancel_flag(document_id)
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
            cache.set_upload_progress(document_id, progress=0, status="cancelled", stage="canceled")
            return {
                "status": "cancelled",
                "documentId": doc.id,
                "message": f"Đã hủy quét OCR cho '{doc.name}'.",
            }

        # Action == proceed: kiểm tra lại quota thực tế tại thời điểm xác nhận (theo Đời sách)
        from .routers.lineage_dedup import count_distinct_user_lineages, resolve_scope_user_ids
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
        mod_pol = get_moderation_policy()
        ocr_max_pages = int(mod_pol.get("max_ocr_pages_per_doc", MAX_OCR_REQUIRED_PAGES))
        ocr_max_sec = float(mod_pol.get("ocr_max_seconds_per_doc", 1800))
        cache.set_upload_progress(
            document_id,
            progress=20,
            status="extracting",
            stage="queued_ocr_lane",
            total_pages=int(doc.total_pages or 0),
            run_id=new_run_id,
        )
        background_tasks.add_task(
            process_document_pipeline,
            document_id=doc.id,
            file_path=str(storage_path),
            filename=doc.name or storage_path.name,
            ext=ext,
            user_id=owner_uid,
            cancel_check=lambda d_id=doc.id, r_id=new_run_id: cache.is_run_stale_or_cancelled(d_id, r_id),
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


@app.post("/{document_id}/cancel")
@app.post("/documents/{document_id}/cancel")
def cancel_document_pipeline(
    document_id: str,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    with _ocr_confirm_lock:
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
            from .routers.worker_queue import cancel_worker_jobs_for_document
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

        cache.set_cancel_flag(document_id)
        uid, role, _ = _extract_caller_identity(user_info, fallback_user_id=user_id)
        is_staff_stop = role in ("admin", "head_of_department") and str(doc.user_id or "") != uid
        cancel_run_tombstone = f"cancelled-{uuid4().hex[:8]}"
        cache.set_active_run_id(document_id, cancel_run_tombstone)
        doc.active_run_id = cancel_run_tombstone
        doc.status = "cancelled"
        doc.progress = 0
        doc.worker_status = "cancelled"
        doc.error_message = "Tác vụ đã được dừng bởi Quản trị viên." if is_staff_stop else "Đã dừng quét theo yêu cầu của bạn."
        doc.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        from .routers.worker_queue import cancel_worker_jobs_for_document
        cancel_worker_jobs_for_document(db, document_id)
        cleanup_worker_artifacts(document_id)
        db.commit()
        cache.set_upload_progress(document_id, progress=0, status="cancelled", stage="canceled")
        return {
            "status": "cancelled",
            "message": f"Đã dừng xử lý giáo trình '{doc.name}'.",
            "document_id": doc.id,
            "documentId": doc.id,
        }


@app.post("/{document_id}/retry-scan")
@app.post("/documents/{document_id}/retry-scan")
def retry_scan_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Chạy quét lại giáo trình đã bị dừng (`cancelled`) hoặc lỗi (`error`) nếu tệp gốc vẫn còn trên máy chủ."""
    with _ocr_confirm_lock:
        doc = db.query(DocumentDB).filter_by(id=document_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Không tìm thấy giáo trình.")
        _assert_doc_write_permission(doc, user_info, fallback_user_id=user_id, action_label="quét lại tài liệu")

        if doc.status not in ("cancelled", "error"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Tài liệu hiện ở trạng thái '{doc.status}', chỉ có thể quét lại khi đã hủy hoặc gặp lỗi.",
            )

        from .routers.lineage_dedup import count_distinct_user_lineages, resolve_scope_user_ids
        owner_uid = doc.user_id or user_id
        owner_role = str((user_info or {}).get("role") or "").strip().lower()
        owner_email = str((user_info or {}).get("email") or "").strip().lower() or None
        plan_tier = get_user_plan_tier(owner_uid, owner_email)
        check_upload_allowed(owner_uid, owner_role or "lecturer", cache, plan_tier=plan_tier)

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
        mod_pol = get_moderation_policy()
        ocr_max_pages = int(mod_pol.get("max_ocr_pages_per_doc", MAX_OCR_REQUIRED_PAGES))
        ocr_max_sec = float(mod_pol.get("ocr_max_seconds_per_doc", 1800))
        cache.set_upload_progress(
            document_id,
            progress=10,
            status="screening",
            stage="retry_scan",
            total_pages=int(doc.total_pages or 0),
            run_id=new_run_id,
        )
        background_tasks.add_task(
            process_document_pipeline,
            document_id=doc.id,
            file_path=str(storage_path),
            filename=doc.name or storage_path.name,
            ext=ext,
            user_id=owner_uid,
            cancel_check=lambda d_id=doc.id, r_id=new_run_id: cache.is_run_stale_or_cancelled(d_id, r_id),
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


@app.get("/")
def root_list_documents(db: Session = Depends(get_db)):
    """Tương thích chuyển hướng root sang danh sách tài liệu"""
    return list_documents(db=db)


@app.get("/documents", tags=["quanta_tool"])
def list_documents(
    user_id: Optional[str] = None,
    email: Optional[str] = None,
    scope: Optional[str] = "my",
    group_by_lineage: bool = True,
    limit: Optional[int] = Query(None, ge=1, le=1000),
    current_user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    """
    Lấy danh sách giáo trình bảo đảm tính riêng tư cho từng tài khoản:
    - scope = 'my': Chỉ lấy giáo trình do chính giảng viên đó tải lên (trừ Admin).
    - scope = 'shared': Ngân hàng giáo trình dùng chung toàn trường / Khoa (chỉ status == 'ready').
    - scope = 'all': Admin xem toàn bộ, hoặc trả về giáo trình cá nhân + giáo trình dùng chung.
    - group_by_lineage = True (mặc định): gom các phiên bản cùng `lineage_id` thành 1 thẻ đại diện.
    """
    from .routers.lineage_dedup import group_documents_by_lineage, parse_similar_meta, resolve_scope_user_ids

    clean_user_id = user_id.strip() if isinstance(user_id, str) and user_id.strip() else None
    clean_email = email.strip().lower() if isinstance(email, str) and email.strip() else None
    clean_scope = scope.strip().lower() if isinstance(scope, str) and scope.strip() else "my"

    effective_user_id = clean_user_id or (current_user_info.get("id") if current_user_info else None)
    is_admin = current_user_info.get("role") == "admin" if current_user_info else False

    query = db.query(DocumentDB)

    if clean_scope == "shared":
        query = query.filter(
            DocumentDB.is_shared == 1,
            DocumentDB.status == "ready",
        )
    elif clean_scope == "my":
        if is_admin:
            if clean_user_id:
                query = query.filter(DocumentDB.user_id == clean_user_id)
            else:
                query = query.filter(~DocumentDB.status.in_(["awaiting_ocr_confirm", "awaiting_lineage_confirm", "quarantined", "appealing", "rejected_final"]))
        else:
            lookup_email = clean_email or (current_user_info.get("email") if current_user_info else None)
            caller_role_l = str((current_user_info or {}).get("role") or "").strip().lower()
            target_uids = resolve_scope_user_ids(effective_user_id, lookup_email, caller_role_l, AUTH_DB_PATH)
            if target_uids:
                query = query.filter(DocumentDB.user_id.in_(target_uids))
            elif clean_user_id:
                query = query.filter(DocumentDB.user_id == clean_user_id)
    elif clean_scope == "all":
        if not is_admin:
            lookup_email = clean_email or (current_user_info.get("email") if current_user_info else None)
            caller_role_l = str((current_user_info or {}).get("role") or "").strip().lower()
            target_uids = resolve_scope_user_ids(effective_user_id, lookup_email, caller_role_l, AUTH_DB_PATH)
            if target_uids:
                query = query.filter(or_(DocumentDB.user_id.in_(target_uids), DocumentDB.is_shared == 1))
        elif clean_user_id:
            query = query.filter(DocumentDB.user_id == clean_user_id)
        else:
            query = query.filter(~DocumentDB.status.in_(["quarantined", "appealing", "rejected_final"]))

    eff_limit = limit if isinstance(limit, int) and not isinstance(limit, bool) else None
    q_ordered = query.order_by(DocumentDB.created_at.desc())
    docs = q_ordered.all() if group_by_lineage else (q_ordered.limit(eff_limit).all() if eff_limit is not None else q_ordered.all())
    worker_job_map = _latest_worker_job_map(db, [d.id for d in docs])

    _active_sts = ("uploading", "screening", "extracting", "embedding")

    def _live_doc_meta(d: DocumentDB) -> Dict[str, Any]:
        db_prog = int(getattr(d, "progress", 0) or 0)
        if str(getattr(d, "status", "") or "").lower() not in _active_sts:
            return {"progress": db_prog, "stage": "", "statusDetail": ""}
        try:
            cached = cache.get_upload_progress(d.id)
            if cached and str(cached.get("status") or "").lower() in _active_sts:
                c_run = str(cached.get("run_id") or "")
                d_run = str(getattr(d, "active_run_id", "") or "")
                if (not c_run) or (not d_run) or (c_run == d_run):
                    return {
                        "progress": max(db_prog, int(cached.get("progress") or 0)),
                        "stage": str(cached.get("stage") or ""),
                        "statusDetail": str(cached.get("status_detail") or ""),
                    }
        except Exception as exc:
            logger.debug("[DocumentService] Live progress cache overlay skipped for %s: %s", d.id, exc)
        return {"progress": db_prog, "stage": "", "statusDetail": ""}

    def _live_doc_progress(d: DocumentDB) -> int:
        return int(_live_doc_meta(d).get("progress") or 0)

    def _serialize_list_doc(d: DocumentDB) -> Dict[str, Any]:
        ver_num = int(getattr(d, "version_number", 1) or 1)
        return {
            "id": d.id,
            "userId": d.user_id,
            "name": d.name,
            "size": d.file_size,
            "totalPages": d.total_pages,
            "chaptersCount": d.chapters_count,
            "status": d.status,
            "progress": _live_doc_progress(d),
            "errorMessage": getattr(d, "error_message", None),
            "scanLanguage": getattr(d, "scan_language", "auto") or "auto",
            "moderationStatus": getattr(d, "moderation_status", None),
            "moderationCategory": getattr(d, "moderation_category", None),
            "moderationReason": getattr(d, "moderation_reason", None),
            "appealStatus": getattr(d, "appeal_status", None),
            "appealReason": getattr(d, "appeal_reason", None),
            "adminReviewNote": getattr(d, "admin_review_note", None),
            "authorName": getattr(d, "author_name", "Giảng viên UTH") or "Giảng viên UTH",
            "subject": getattr(d, "subject", None) or "",
            "major": getattr(d, "major", None) or "",
            "faculty": getattr(d, "faculty", None) or "",
            "university": getattr(d, "university", None) or "",
            "academicLevel": getattr(d, "academic_level", None) or "",
            "isShared": bool(getattr(d, "is_shared", 0)),
            "sharingScope": getattr(d, "sharing_scope", "private") or "private",
            "isApproved": bool(getattr(d, "is_approved", 0)),
            "approvedBy": getattr(d, "approved_by", None),
            "approvedAt": d.approved_at.strftime("%d/%m/%Y, %H:%M") if getattr(d, "approved_at", None) else None,
            "usageCount": getattr(d, "usage_count", 0) or 0,
            "lineageId": getattr(d, "lineage_id", None) or d.id,
            "versionNumber": ver_num,
            "isActiveVersion": bool(getattr(d, "is_active_version", 1)),
            "versionNote": getattr(d, "version_note", None) or "",
            "versionCount": 1,
            "latestVersionNumber": ver_num,
            "similarMeta": parse_similar_meta(getattr(d, "similar_meta_json", None)),
            "pendingVersion": None,
            "ocrMeta": _parse_ocr_meta(getattr(d, "ocr_meta_json", None)),
            **_serialize_worker_fields(d, worker_job_map.get(d.id)),
            "uploadedAt": d.created_at.strftime("%d/%m/%Y, %H:%M") if d.created_at else "Hôm nay"
        }

    if group_by_lineage:
        grouped = group_documents_by_lineage(
            docs,
            _serialize_list_doc,
            _parse_ocr_meta,
            get_live_progress_fn=_live_doc_progress,
            get_live_meta_fn=_live_doc_meta,
        )
        return grouped[:eff_limit] if eff_limit is not None else grouped
    return [_serialize_list_doc(d) for d in docs]


class DocumentShareRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    is_shared: Optional[bool] = None
    sharing_scope: Optional[str] = None
    author_name: Optional[str] = None
    apply_scope: Literal["lineage", "version"] = "lineage"


@app.post("/{document_id}/share")
@app.post(
    "/documents/{document_id}/share",
    tags=["quanta_tool"],
    description="Chia sẻ hoặc thu hồi chia sẻ giáo trình vào Ngân hàng Giáo trình dùng chung.",
)
def toggle_document_share(
    document_id: str,
    payload: Optional[DocumentShareRequest] = Body(default=None),
    current_user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    """
    Chia sẻ hoặc thu hồi chia sẻ giáo trình vào Ngân hàng Giáo trình dùng chung.
    Hỗ trợ kiểm duyệt 2 cấp:
    - Cấp 1 (Hệ thống tự động): Kiểm tra số trang, độ dài, trạng thái xử lý, từ khóa rác trước khi cho phép vào thư viện.
    """
    payload_data = payload.model_dump(exclude_unset=True) if payload is not None else {}
    doc = db.query(DocumentDB).filter(DocumentDB.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài liệu.")

    # Kiểm tra quyền chủ sở hữu hoặc Admin/Trưởng bộ môn trước khi đổi chế độ chia sẻ
    caller_id = current_user_info.get("id") or current_user_info.get("user_id") if current_user_info else None
    if caller_id and not doc.user_id:
        doc.user_id = caller_id
    _assert_doc_write_permission(doc, current_user_info, fallback_user_id=caller_id, action_label="thay đổi chia sẻ")

    if "is_shared" in payload_data and payload_data["is_shared"] is not None:
        target_shared = bool(payload_data["is_shared"])
    elif "isShared" in payload_data and payload_data["isShared"] is not None:
        target_shared = bool(payload_data["isShared"])
    else:
        target_shared = not bool(doc.is_shared)
    req_scope = payload_data.get("sharing_scope") or payload_data.get("sharingScope")
    raw_apply_scope = str(payload_data.get("apply_scope") or payload_data.get("applyScope") or "lineage").strip().lower()
    apply_scope = "version" if raw_apply_scope == "version" else "lineage"
    if target_shared:
        eff_scope = str(req_scope or "department").strip().lower()
        if not eff_scope or eff_scope == "private":
            eff_scope = "department"
    else:
        eff_scope = "private"

    # Cấp 1: Kiểm duyệt tự động trước khi chia sẻ vào Thư viện dùng chung
    if target_shared:
        if doc.status != "ready":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tài liệu đang xử lý bóc tách hoặc chưa sẵn sàng, chưa thể chia sẻ lên Thư viện dùng chung."
            )
        if (doc.total_pages or 0) < 2 and (doc.chapters_count or 0) < 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tài liệu không đạt chuẩn học thuật (dưới 2 trang hoặc không có nội dung học phần hợp lệ) để chia sẻ vào Ngân hàng dùng chung."
            )
        banned_words = ["test", "rác", "spam", "junk", "xxx", "bậy", "troll"]
        name_lower = (doc.name or "").lower()
        if any(w in name_lower.split() for w in banned_words) and len(doc.name) < 10:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tên tài liệu chứa từ khóa thử nghiệm hoặc không phù hợp tiêu chuẩn học thuật. Vui lòng đổi tên tài liệu rõ ràng trước khi chia sẻ."
            )

    if payload_data.get("author_name") or payload_data.get("authorName"):
        doc.author_name = payload_data.get("author_name") or payload_data.get("authorName")

    updated_count = 0
    if apply_scope == "version":
        doc.is_shared = 1 if target_shared else 0
        doc.sharing_scope = eff_scope
        updated_count = 1
    else:
        eff_lineage = getattr(doc, "lineage_id", None) or doc.id
        siblings = (
            db.query(DocumentDB)
            .filter(or_(DocumentDB.lineage_id == eff_lineage, DocumentDB.id == eff_lineage))
            .all()
        )
        for sib in siblings:
            if target_shared:
                if str(getattr(sib, "status", "") or "").lower() == "ready":
                    sib.is_shared = 1
                    sib.sharing_scope = eff_scope
                    updated_count += 1
            else:
                sib.is_shared = 0
                sib.sharing_scope = "private"
                updated_count += 1

    db.commit()
    db.refresh(doc)

    return {
        "status": "success",
        "document_id": doc.id,
        "is_shared": bool(doc.is_shared),
        "sharingScope": doc.sharing_scope,
        "applyScope": apply_scope,
        "updatedCount": updated_count,
        "authorName": doc.author_name,
        "isApproved": bool(getattr(doc, "is_approved", 0)),
        "approvedBy": getattr(doc, "approved_by", None),
        "message": (
            f"Đã chia sẻ {'phiên bản này' if apply_scope == 'version' else f'{updated_count} phiên bản sẵn sàng'} lên Thư viện Dùng chung!"
            if doc.is_shared
            else f"Đã chuyển {'phiên bản này' if apply_scope == 'version' else 'toàn bộ đời sách'} về chế độ Riêng tư."
        ),
    }


@app.post("/documents/{document_id}/approve")
def toggle_document_approve(
    document_id: str,
    payload: Dict[str, Any] = Body(default={}),
    current_user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    """
    Cấp 2: Thẩm định & Đóng dấu bởi Trưởng bộ môn (HOD) hoặc Quản trị viên (Admin).
    Gán huy hiệu: 🛡️ Giáo trình chuẩn — Đã được Trưởng bộ môn phê duyệt.
    """
    role = (current_user_info.get("role") or "").lower() if current_user_info else ""
    if role not in ["head_of_department", "admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Trưởng bộ môn (HOD) hoặc Quản trị viên mới có thẩm quyền thẩm định và đóng dấu phê duyệt giáo trình."
        )

    doc = db.query(DocumentDB).filter(DocumentDB.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài liệu.")

    current_approved = bool(getattr(doc, "is_approved", 0))
    target_approved = payload.get("is_approved", not current_approved)
    doc.is_approved = 1 if target_approved else 0

    if target_approved:
        caller_name = (
            current_user_info.get("full_name") or
            current_user_info.get("fullName") or
            current_user_info.get("email") or
            "Trưởng bộ môn"
        )
        academic_title = current_user_info.get("academic_title") or current_user_info.get("academicTitle") or ""
        doc.approved_by = f"{academic_title} {caller_name}".strip() if academic_title else caller_name
        doc.approved_at = datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        doc.approved_by = None
        doc.approved_at = None

    db.commit()
    db.refresh(doc)

    return {
        "status": "success",
        "document_id": doc.id,
        "isApproved": bool(doc.is_approved),
        "approvedBy": doc.approved_by,
        "approvedAt": doc.approved_at.strftime("%d/%m/%Y, %H:%M") if doc.approved_at else None,
        "message": f"Đã đóng dấu thẩm định giáo trình thành công bởi {doc.approved_by}" if doc.is_approved else "Đã thu hồi con dấu thẩm định giáo trình."
    }


@app.post("/{document_id}/increment-usage")
@app.post("/documents/{document_id}/increment-usage")
def increment_document_usage(
    document_id: str,
    db: Session = Depends(get_db)
):
    """Ghi nhận số lần giáo trình được các giảng viên nạp để biên soạn đề thi (Usage Count)"""
    doc = db.query(DocumentDB).filter(DocumentDB.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài liệu.")
    doc.usage_count = (doc.usage_count or 0) + 1
    db.commit()
    db.refresh(doc)
    return {
        "status": "success",
        "document_id": doc.id,
        "usageCount": doc.usage_count
    }

class UpdateDocMetaRequest(BaseModel):
    name: Optional[str] = None
    is_shared: Optional[bool] = None
    sharing_scope: Optional[str] = None
    author_name: Optional[str] = None
    subject: Optional[str] = None
    major: Optional[str] = None
    faculty: Optional[str] = None
    university: Optional[str] = None
    academic_level: Optional[str] = None

@app.patch("/{document_id}")
@app.put("/{document_id}")
@app.patch(
    "/documents/{document_id}",
    tags=["quanta_tool"],
    description="Cập nhật siêu dữ liệu giáo trình (tên, tác giả, môn học, khoa, trường, chế độ chia sẻ).",
)
@app.put("/documents/{document_id}")
def update_document_metadata(
    document_id: str,
    req: UpdateDocMetaRequest,
    current_user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    """Admin hoặc chủ sở hữu chỉnh sửa metadata giáo trình (Tên, Tác giả, Ngành, Khoa, Trường, Phạm vi chia sẻ)"""
    doc = db.query(DocumentDB).filter(DocumentDB.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")

    caller_id = (current_user_info or {}).get("id") or (current_user_info or {}).get("user_id")
    _assert_doc_write_permission(doc, current_user_info, fallback_user_id=caller_id, action_label="chỉnh sửa thông tin")

    if req.name is not None and req.name.strip():
        doc.name = req.name.strip()
    if req.is_shared is not None:
        doc.is_shared = 1 if req.is_shared else 0
    if req.sharing_scope is not None:
        doc.sharing_scope = req.sharing_scope
    if req.author_name is not None:
        doc.author_name = req.author_name.strip()
    if req.subject is not None:
        doc.subject = req.subject.strip()
    if req.major is not None:
        doc.major = req.major.strip()
    if req.faculty is not None:
        doc.faculty = req.faculty.strip()
    if req.university is not None:
        doc.university = req.university.strip()
    if req.academic_level is not None:
        doc.academic_level = req.academic_level.strip()

    db.commit()
    db.refresh(doc)
    return {
        "status": "success",
        "message": "Đã cập nhật thông tin tài liệu thành công.",
        "document": {
            "id": doc.id,
            "name": doc.name,
            "isShared": bool(doc.is_shared),
            "sharingScope": doc.sharing_scope,
            "authorName": doc.author_name,
            "subject": doc.subject or "",
            "major": doc.major or "",
            "faculty": doc.faculty or "",
            "university": doc.university or "",
            "academicLevel": doc.academic_level or "",
        }
    }


@app.post("/{document_id}/analyze-metadata")
@app.post("/documents/{document_id}/analyze-metadata")
def analyze_document_metadata(
    document_id: str,
    current_user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Dùng AI đọc các trang đầu giáo trình để đánh dấu Ngành, Khoa, Trường, Tác giả, Môn học."""
    doc = db.query(DocumentDB).filter(DocumentDB.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")

    caller_id = (current_user_info or {}).get("id") or (current_user_info or {}).get("user_id")
    _assert_doc_write_permission(doc, current_user_info, fallback_user_id=caller_id, action_label="chỉnh sửa thông tin")

    chunks = (
        db.query(DocumentChunkDB.text_snippet)
        .filter_by(document_id=document_id)
        .order_by(DocumentChunkDB.page_number)
        .limit(8)
        .all()
    )
    sample = "\n".join(c[0] for c in chunks if c and c[0])
    ai_meta = extract_textbook_metadata_with_ai(
        filename=doc.name or "",
        sample_text=sample,
        current_author=doc.author_name,
    )
    doc.subject = ai_meta.get("subject") or doc.subject
    doc.major = ai_meta.get("major") or doc.major
    doc.faculty = ai_meta.get("faculty") or doc.faculty
    doc.university = ai_meta.get("university") or doc.university
    doc.academic_level = ai_meta.get("academicLevel") or doc.academic_level
    if ai_meta.get("author") and (not doc.author_name or doc.author_name.strip() == "Giảng viên UTH"):
        doc.author_name = ai_meta["author"]
    db.commit()
    db.refresh(doc)
    return {
        "status": "success",
        "message": "AI đã phân loại lại thông tin học thuật của giáo trình.",
        "document": {
            "id": doc.id,
            "name": doc.name,
            "authorName": doc.author_name,
            "subject": doc.subject or "",
            "major": doc.major or "",
            "faculty": doc.faculty or "",
            "university": doc.university or "",
            "academicLevel": doc.academic_level or "",
        },
    }



app.include_router(qgroups_router.router)
app.include_router(friends_router.router)
app.include_router(forum_router.router)
from .routers import quarantine as quarantine_router
from .routers import lineage as lineage_router
from .routers import lineage_dedup as lineage_dedup_router
from .routers import reports as reports_router
from .routers import worker_queue as worker_queue_router
from .routers import chunk_upload as chunk_upload_router
quarantine_router.bind_pipeline_runner(process_document_pipeline)
lineage_dedup_router.bind_handlers(
    ocr_confirm_lock=_ocr_confirm_lock,
    auth_db_path=AUTH_DB_PATH,
    assert_write_permission=_assert_doc_write_permission,
    assign_new_run_id=_assign_new_run_id,
    process_document_pipeline=process_document_pipeline,
    cache_client=cache,
    storage_dir=STORAGE_DIR,
    extracted_images_dir=EXTRACTED_IMAGES_DIR,
    quarantine_dir=QUARANTINE_DIR,
    parse_ocr_meta=_parse_ocr_meta,
)
chunk_upload_router.bind_upload_handlers(
    tmp_upload_dir=TMP_UPLOAD_DIR,
    precheck_upload_sync=_precheck_upload_sync,
    create_temp_upload_file=_create_temp_upload_file,
    finalize_upload_from_disk_sync=_finalize_upload_from_disk_sync,
    build_accepted_payload=_build_upload_accepted_payload,
    process_document_pipeline=process_document_pipeline,
    cache_client=cache,
)
app.include_router(quarantine_router.router)
app.include_router(lineage_router.router)
app.include_router(lineage_dedup_router.router)
app.include_router(reports_router.router)
app.include_router(worker_queue_router.router)
app.include_router(chunk_upload_router.router)

# =========================================================================
# QUẢN LÝ HÌNH ẢNH HỌC LIỆU VÀ CÂU HỎI (EXTRACTED IMAGES & QUESTION UPLOAD)
# =========================================================================
@app.get("/images/{file_name}")
@app.get("/documents/images/{file_name}")
def get_extracted_image(file_name: str):
    import urllib.parse
    raw_name = file_name
    unquoted = urllib.parse.unquote(file_name)
    # 1. Tìm trực tiếp theo tên tệp trong các thư mục học liệu
    candidate_dirs = [
        EXTRACTED_IMAGES_DIR,
        QUESTION_ATTACHMENTS_DIR,
        FORUM_ATTACHMENTS_DIR,
        DATA_DIR / "uploads",
        DATA_DIR
    ]
    
    target_path = None
    names_to_try = [unquoted, raw_name]
    stem_name = Path(unquoted).stem
    for ext in ["", ".png", ".jpg", ".jpeg", ".webp", ".svg"]:
        for n in [unquoted, raw_name, f"{stem_name}{ext}" if ext else ""]:
            if not n or "/" in n or "\\" in n or ".." in n or Path(n).name != n:
                continue
            for c_dir in candidate_dirs:
                base_res = c_dir.resolve()
                cand = (base_res / n).resolve()
                if os.path.commonpath([str(cand), str(base_res)]) == str(base_res) and cand.exists() and cand.is_file():
                    target_path = cand
                    break
            if target_path:
                break
        if target_path:
            break

    # Nếu tìm thấy tệp ảnh vật lý, trả về tệp nguyên bản
    if target_path and target_path.exists() and target_path.is_file():
        import mimetypes
        ext = target_path.suffix.lower()
        safe_inline_exts = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
        content_type, _ = mimetypes.guess_type(target_path.name)
        if ext not in safe_inline_exts:
            disp_type = "attachment"
        else:
            disp_type = "inline"
        return FileResponse(
            path=str(target_path),
            media_type=content_type or "application/octet-stream",
            content_disposition_type=disp_type,
            headers={
                "Access-Control-Allow-Origin": "*",
                "X-Content-Type-Options": "nosniff",
            },
        )
    
    # 2. Nếu tệp chưa trích xuất hoặc đang chờ biên tập, trả về SVG Placeholder học thuật chuyên nghiệp
    raw_stem = re.sub(r"[\x00-\x1f\x7f<>\"'&]", " ", Path(unquoted).stem.replace("_", " ").replace("-", " "))
    clean_stem = re.sub(r"\s+", " ", raw_stem).strip()
    if len(clean_stem) > 50:
        clean_stem = clean_stem[:47] + "..."
    safe_stem = html.escape(clean_stem, quote=True)
    
    svg_content = f"""<svg xmlns="http://www.w3.org/2000/svg" width="560" height="170" viewBox="0 0 560 170" fill="none">
  <rect width="560" height="170" rx="10" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.5" stroke-dasharray="6 4"/>
  <rect x="250" y="24" width="60" height="46" rx="8" fill="#F1F5F9" stroke="#94A3B8" stroke-width="1.5"/>
  <circle cx="266" cy="40" r="5" fill="#64748B"/>
  <path d="M256 60l14-14 12 12 10-10 12 12" stroke="#64748B" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="280" y="104" text-anchor="middle" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif" font-size="13" font-weight="600" fill="#1E293B">Sơ đồ minh họa đính kèm: {safe_stem}</text>
  <text x="280" y="128" text-anchor="middle" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif" font-size="11" fill="#64748B">(Hình ảnh giáo trình — Bấm vào câu hỏi để vẽ trong Studio hoặc tải ảnh mới lên)</text>
</svg>"""
    return Response(
        content=svg_content,
        media_type="image/svg+xml",
        headers={
            "Content-Type": "image/svg+xml; charset=utf-8",
            "Content-Security-Policy": "sandbox",
            "X-Content-Type-Options": "nosniff",
            "Access-Control-Allow-Origin": "*",
            "Cache-Control": "no-cache"
        }
    )


@app.post("/questions/upload-image")
@app.post("/documents/questions/upload-image")
async def upload_question_image(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Tên file ảnh không hợp lệ")
    
    safe_basename = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(file.filename).name) or "upload.png"
    clean_name = f"qimg_{int(time.time()*1000)}_{safe_basename}"
    base_dir = QUESTION_ATTACHMENTS_DIR.resolve()
    target_path = (base_dir / clean_name).resolve()
    if target_path.parent != base_dir:
        raise HTTPException(status_code=400, detail="Đường dẫn file ảnh không hợp lệ")
    content = await file.read()
    target_path.write_bytes(content)
    
    return {
        "status": "success",
        "fileName": file.filename,
        "savedName": clean_name,
        "imageUrl": f"/api/v1/documents/images/{clean_name}",
        "url": f"/api/v1/documents/images/{clean_name}",
        "isImage": True
    }


def _resolve_document_physical_path(doc: DocumentDB) -> Optional[str]:
    """Xác định đường dẫn tệp gốc trên storage (hỗ trợ chuẩn hóa cả đường dẫn Windows cũ lẫn STORAGE_DIR)."""
    raw_path = str(getattr(doc, "file_path", "") or "").strip()
    if raw_path:
        norm_path = raw_path.replace("\\", "/")
        if os.path.exists(raw_path):
            return raw_path
        if os.path.exists(norm_path):
            return norm_path
        base_name = os.path.basename(norm_path)
        if base_name:
            alt_path = STORAGE_DIR / base_name
            if alt_path.exists():
                return str(alt_path)
    matched = list(STORAGE_DIR.glob(f"{doc.id}_*"))
    if matched and matched[0].exists():
        return str(matched[0])
    return None


def _require_internal_doc_caller(
    x_internal_gateway_secret: Optional[str],
    x_forwarded_host: Optional[str],
    x_user_role: Optional[str],
) -> None:
    if not _is_trusted_gateway(x_internal_gateway_secret):
        raise HTTPException(status_code=403, detail="Forbidden: Invalid internal gateway secret.")
    if x_forwarded_host and (x_user_role or "").strip().lower() not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Forbidden: Internal document endpoint.")


def _escape_like_pattern(val: str, esc: str = "!") -> str:
    return str(val or "").replace(esc, esc + esc).replace("%", f"{esc}%").replace("_", f"{esc}_")


def _strip_accents_doc(val: str) -> str:
    nfd = unicodedata.normalize("NFD", (val or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").replace("đ", "d").strip()


class InternalBatchMetaRequest(BaseModel):
    documentIds: Optional[List[str]] = None
    includeChapters: bool = False
    enforceAccess: bool = False


class InternalSearchTopicRequest(BaseModel):
    query: str = ""
    documentIds: Optional[List[str]] = None
    matchMode: str = "all_words"
    returnAllChapters: bool = False
    limit: int = 40


def _build_internal_caller_info(
    x_user_id: Optional[str],
    x_user_email: Optional[str],
    x_user_role: Optional[str],
) -> Dict[str, Any]:
    return {
        "id": (x_user_id or "").strip(),
        "user_id": (x_user_id or "").strip(),
        "email": (x_user_email or "").strip().lower(),
        "role": (x_user_role or "lecturer").strip().lower(),
    }


def _can_caller_read_doc_internal(doc: DocumentDB, caller_info: Dict[str, Any]) -> bool:
    is_shared = bool(getattr(doc, "is_shared", 0)) or (
        str(getattr(doc, "sharing_scope", "private") or "private").strip().lower() != "private"
    )
    if is_shared:
        return True
    _, is_staff, is_owner = _is_doc_owner_or_staff(doc, caller_info)
    return bool(is_staff or is_owner)


@app.post("/documents/internal/batch-meta")
def internal_batch_document_meta(
    payload: InternalBatchMetaRequest,
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    db: Session = Depends(get_db),
):
    """Lấy metadata hàng loạt giáo trình qua HTTP nội bộ cho ai-service."""
    _require_internal_doc_caller(x_internal_gateway_secret, x_forwarded_host, x_user_role)
    caller_info = _build_internal_caller_info(x_user_id, x_user_email, x_user_role)
    clean_ids = [str(d).strip() for d in (payload.documentIds or []) if str(d or "").strip()]

    q = db.query(DocumentDB)
    if clean_ids:
        q = q.filter(DocumentDB.id.in_(clean_ids))
    else:
        q = q.filter(~DocumentDB.status.in_(["cancelled", "rejected_final", "quarantined", "appealing"]))
    rows = q.order_by(DocumentDB.is_shared.desc(), DocumentDB.created_at.desc()).limit(500).all()

    should_enforce = payload.enforceAccess or bool(caller_info["user_id"] or caller_info["email"])
    docs_map: Dict[str, Dict[str, Any]] = {}
    accessible_ids: List[str] = []

    chap_by_doc: Dict[str, List[Dict[str, Any]]] = {}
    if payload.includeChapters and rows:
        row_ids = [d.id for d in rows]
        ch_rows = (
            db.query(DocumentChapterDB)
            .filter(DocumentChapterDB.document_id.in_(row_ids))
            .order_by(DocumentChapterDB.document_id.asc(), DocumentChapterDB.chapter_index.asc())
            .all()
        )
        for ch in ch_rows:
            chap_by_doc.setdefault(ch.document_id, []).append(
                {
                    "chapter_index": ch.chapter_index,
                    "chapterIndex": ch.chapter_index,
                    "title": ch.title,
                    "page_start": ch.page_start,
                    "pageStart": ch.page_start,
                    "page_end": ch.page_end,
                    "pageEnd": ch.page_end,
                }
            )

    for d in rows:
        if should_enforce and not _can_caller_read_doc_internal(d, caller_info):
            continue
        is_shared = bool(getattr(d, "is_shared", 0))
        entry: Dict[str, Any] = {
            "id": d.id,
            "name": d.name,
            "userId": d.user_id,
            "isShared": is_shared,
            "subject": getattr(d, "subject", None) or "",
            "status": d.status,
            "totalPages": d.total_pages or 0,
            "chaptersCount": d.chapters_count or 0,
            "authorName": getattr(d, "author_name", None) or "",
        }
        if payload.includeChapters:
            entry["chapters"] = chap_by_doc.get(d.id, [])
        docs_map[d.id] = entry
        accessible_ids.append(d.id)

    return {"documents": docs_map, "accessibleIds": accessible_ids}


@app.post("/documents/internal/search-topic")
def internal_search_topic(
    payload: InternalSearchTopicRequest,
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    db: Session = Depends(get_db),
):
    """Tìm kiếm chủ đề theo mục lục chương và đoạn trích văn bản qua HTTP nội bộ."""
    _require_internal_doc_caller(x_internal_gateway_secret, x_forwarded_host, x_user_role)
    caller_info = _build_internal_caller_info(x_user_id, x_user_email, x_user_role)
    limit = max(1, min(120, int(payload.limit or 40)))
    clean_ids = [str(d).strip() for d in (payload.documentIds or []) if str(d or "").strip()]

    q_docs = db.query(DocumentDB).filter(
        ~DocumentDB.status.in_(["quarantined", "appealing", "rejected_final", "cancelled", "awaiting_ocr_confirm", "awaiting_lineage_confirm"])
    )
    if clean_ids:
        q_docs = q_docs.filter(DocumentDB.id.in_(clean_ids))
    candidate_docs = q_docs.limit(400).all()
    accessible_docs = [d for d in candidate_docs if _can_caller_read_doc_internal(d, caller_info)]
    if not accessible_docs:
        return {"query": payload.query, "chapterMatches": [], "chunkMatches": [], "chunkHitCounts": {}}

    doc_name_map = {d.id: d.name for d in accessible_docs}
    acc_ids = list(doc_name_map.keys())
    raw_query = (payload.query or "").strip()
    q_norm = _strip_accents_doc(raw_query)
    q_tokens = [t for t in re.split(r"[^a-z0-9]+", q_norm) if len(t) >= 2]

    # 1. Chapter matches
    ch_rows = (
        db.query(DocumentChapterDB)
        .filter(DocumentChapterDB.document_id.in_(acc_ids))
        .order_by(DocumentChapterDB.document_id.asc(), DocumentChapterDB.chapter_index.asc())
        .all()
    )
    chapter_matches: List[Dict[str, Any]] = []
    for ch in ch_rows:
        t_str = str(ch.title or "").strip()
        if not t_str:
            continue
        if payload.returnAllChapters or not q_norm:
            matched_ch = True
        else:
            t_norm = _strip_accents_doc(t_str)
            matched_ch = (q_norm in t_norm) or (bool(q_tokens) and all(tok in t_norm for tok in q_tokens))
        if matched_ch:
            chapter_matches.append(
                {
                    "documentId": ch.document_id,
                    "documentName": doc_name_map.get(ch.document_id, ""),
                    "chapterIndex": ch.chapter_index,
                    "title": t_str,
                    "pageStart": ch.page_start,
                    "pageEnd": ch.page_end,
                }
            )
            if len(chapter_matches) >= 400:
                break

    # 2. Chunk lexical matches
    chunk_matches: List[Dict[str, Any]] = []
    chunk_hit_counts: Dict[str, int] = {}
    clean_kw = " ".join(raw_query.lower().split())
    if clean_kw:
        mode = (payload.matchMode or "all_words").strip().lower()
        q_chunks = db.query(DocumentChunkDB).filter(DocumentChunkDB.document_id.in_(acc_ids))
        if mode == "any_token":
            anchor_toks = sorted(set(q_tokens), key=len, reverse=True)[:4]
            if anchor_toks:
                q_chunks = q_chunks.filter(
                    or_(
                        *[
                            DocumentChunkDB.text_snippet.ilike(f"%{_escape_like_pattern(t)}%", escape="!")
                            for t in anchor_toks
                        ]
                    )
                )
            else:
                q_chunks = q_chunks.filter(
                    DocumentChunkDB.text_snippet.ilike(f"%{_escape_like_pattern(clean_kw)}%", escape="!")
                )
        elif mode == "exact_phrase":
            pat = f"%{_escape_like_pattern(clean_kw)}%"
            q_chunks = q_chunks.filter(
                or_(
                    DocumentChunkDB.text_snippet.ilike(pat, escape="!"),
                    DocumentChunkDB.chapter.ilike(pat, escape="!"),
                )
            )
        else:
            words = [w for w in clean_kw.split() if len(w) >= 3]
            if len(words) >= 4:
                top_words = sorted(set(words), key=lambda w: (-len(w), w))[:4]
                for w in top_words:
                    q_chunks = q_chunks.filter(
                        DocumentChunkDB.text_snippet.ilike(f"%{_escape_like_pattern(w)}%", escape="!")
                    )
            else:
                pat = f"%{_escape_like_pattern(clean_kw)}%"
                q_chunks = q_chunks.filter(
                    or_(
                        DocumentChunkDB.text_snippet.ilike(pat, escape="!"),
                        DocumentChunkDB.chapter.ilike(pat, escape="!"),
                    )
                )

        matched_rows = (
            q_chunks.order_by(DocumentChunkDB.document_id.asc(), DocumentChunkDB.page_number.asc())
            .limit(max(limit, 80))
            .all()
        )
        for ch_row in matched_rows:
            chunk_hit_counts[ch_row.document_id] = chunk_hit_counts.get(ch_row.document_id, 0) + 1
        for ch_row in matched_rows[:limit]:
            chunk_matches.append(
                {
                    "documentId": ch_row.document_id,
                    "documentName": doc_name_map.get(ch_row.document_id, ""),
                    "chapter": ch_row.chapter or "",
                    "pageNumber": ch_row.page_number,
                    "textSnippet": ch_row.text_snippet or "",
                    "hitCount": chunk_hit_counts.get(ch_row.document_id, 1),
                }
            )

    return {
        "query": raw_query,
        "chapterMatches": chapter_matches,
        "chunkMatches": chunk_matches,
        "chunkHitCounts": chunk_hit_counts,
    }


@app.get("/{document_id}")
@app.get(
    "/documents/{document_id}",
    tags=["quanta_tool"],
    description="Lấy thông tin chi tiết một giáo trình cùng danh sách chương mục đã nhận diện.",
)
def get_document(
    document_id: str,
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Lấy thông tin chi tiết một giáo trình kèm danh sách các chương mục đã nhận diện"""
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Không tìm thấy tài liệu có mã {document_id}")
    _assert_doc_read_permission(doc, user_info, require_auth_for_private_in_prod=False)

    chapters = (
        db.query(DocumentChapterDB.title)
        .filter_by(document_id=document_id)
        .order_by(DocumentChapterDB.chapter_index)
        .all()
    )
    raw_titles = [c[0] for c in chapters]
    clean_titles = [t for t in raw_titles if not TextChunker._is_junk_chapter_title(t)]
    final_chapters = clean_titles if clean_titles else raw_titles
    return {
        "id": doc.id,
        "userId": doc.user_id,
        "name": doc.name,
        "size": doc.file_size,
        "totalPages": doc.total_pages,
        "chaptersCount": len(final_chapters) if final_chapters else doc.chapters_count,
        "chapters": final_chapters,
        "status": doc.status,
        "progress": doc.progress,
        "authorName": getattr(doc, "author_name", "Giảng viên UTH") or "Giảng viên UTH",
        "subject": getattr(doc, "subject", None) or "",
        "major": getattr(doc, "major", None) or "",
        "faculty": getattr(doc, "faculty", None) or "",
        "university": getattr(doc, "university", None) or "",
        "academicLevel": getattr(doc, "academic_level", None) or "",
        "isShared": bool(getattr(doc, "is_shared", 0)),
        "sharingScope": getattr(doc, "sharing_scope", "private") or "private",
        "isApproved": bool(getattr(doc, "is_approved", 0)),
        "approvedBy": getattr(doc, "approved_by", None),
        "approvedAt": doc.approved_at.strftime("%d/%m/%Y, %H:%M") if getattr(doc, "approved_at", None) else None,
        "usageCount": getattr(doc, "usage_count", 0) or 0,
        "lineageId": getattr(doc, "lineage_id", None) or doc.id,
        "versionNumber": int(getattr(doc, "version_number", 1) or 1),
        "isActiveVersion": bool(getattr(doc, "is_active_version", 1)),
        "versionNote": getattr(doc, "version_note", None) or "",
        "ocrMeta": _parse_ocr_meta(getattr(doc, "ocr_meta_json", None)),
        "similarMeta": (lambda r: json.loads(r) if isinstance(r, str) and r.strip().startswith("{") else None)(getattr(doc, "similar_meta_json", None)),
        "hasOriginalFile": bool(_resolve_document_physical_path(doc)),
        "uploadedAt": doc.created_at.strftime("%d/%m/%Y, %H:%M") if doc.created_at else "Hôm nay"
    }


@app.get("/{document_id}/chapters")
@app.get(
    "/documents/{document_id}/chapters",
    tags=["quanta_tool"],
    description="Lấy danh sách mục lục chương kèm số trang bắt đầu và kết thúc của giáo trình.",
)
def get_document_chapters(
    document_id: str,
    include_junk: bool = Query(False),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Trả về chi tiết các chương của giáo trình kèm chapter_index, page_start, page_end."""
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Không tìm thấy tài liệu có mã {document_id}")
    _assert_doc_read_permission(doc, user_info, require_auth_for_private_in_prod=False)

    raw_chapters = (
        db.query(DocumentChapterDB)
        .filter_by(document_id=document_id)
        .order_by(DocumentChapterDB.chapter_index.asc())
        .all()
    )
    filtered_chapters = (
        raw_chapters
        if include_junk
        else [c for c in raw_chapters if not TextChunker._is_junk_chapter_title(c.title)]
    )
    final_chapters = filtered_chapters if filtered_chapters else raw_chapters

    return {
        "documentId": doc.id,
        "documentName": doc.name,
        "userId": doc.user_id,
        "isShared": bool(getattr(doc, "is_shared", 0)),
        "totalPages": doc.total_pages or 0,
        "chaptersCount": len(final_chapters),
        "chapters": [
            {
                "id": c.id,
                "chapter_index": c.chapter_index,
                "chapterIndex": c.chapter_index,
                "title": c.title,
                "page_start": c.page_start,
                "pageStart": c.page_start,
                "page_end": c.page_end,
                "pageEnd": c.page_end,
            }
            for c in final_chapters
        ],
    }


@app.get("/{document_id}/download")
@app.get("/documents/{document_id}/download")
@app.get("/{document_id}/stream")
@app.get("/documents/{document_id}/stream")
def download_document_file(
    document_id: str, 
    inline: Optional[bool] = Query(False),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    """Tải xuống hoặc xem trực tuyến (inline stream) tệp giáo trình gốc (PDF/Word) từ máy chủ lưu trữ"""
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy bản ghi tài liệu.")

    _assert_doc_read_permission(doc, user_info, require_auth_for_private_in_prod=True)

    if doc.status in ("quarantined", "appealing", "rejected_final", "cancelled", "awaiting_ocr_confirm", "awaiting_lineage_confirm"):
        raise HTTPException(
            status_code=400,
            detail="Tài liệu đang bị cách ly, đã hủy hoặc chưa xác nhận kiểm duyệt/OCR — vui lòng hoàn tất xác nhận hoặc dùng luồng Khiếu nại/Duyệt Admin.",
        )

    target_path = _resolve_document_physical_path(doc)

    if not target_path or not os.path.exists(target_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tệp tài liệu gốc không tồn tại trên hệ thống lưu trữ.")

    media_type = "application/pdf" if (doc.name or "").lower().endswith(".pdf") else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    disp_type = "inline" if inline else "attachment"
    return FileResponse(
        path=target_path,
        filename=doc.name,
        media_type=media_type,
        content_disposition_type=disp_type
    )


@app.get("/{document_id}/chunks")
@app.get(
    "/documents/{document_id}/chunks",
    tags=["quanta_tool"],
    description="Truy xuất danh sách đoạn trích ngữ nghĩa (chunks) của giáo trình theo trang, chương hoặc từ khóa.",
)
def get_document_chunks(
    document_id: str,
    page_start: Optional[int] = Query(None, description="Lọc từ số trang bắt đầu"),
    page_end: Optional[int] = Query(None, description="Lọc đến số trang kết thúc"),
    chapter: Optional[str] = Query(None, description="Lọc theo tên chương hoặc đề mục"),
    keyword: Optional[str] = Query(None, description="Tìm kiếm từ khóa trong nội dung đoạn trích"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    """
    Truy xuất và xem trước danh sách các đoạn trích ngữ nghĩa (chunks):
    - Hỗ trợ lọc theo dải trang (page_start, page_end)
    - Hỗ trợ lọc theo chương/mục học phần
    - Hỗ trợ tìm kiếm từ khóa full-text trong đoạn trích
    - Hỗ trợ phân trang limit/offset
    """
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Không tìm thấy tài liệu có mã {document_id}")
    _assert_doc_read_permission(doc, user_info, require_auth_for_private_in_prod=False)
    if doc.status in ("quarantined", "appealing", "rejected_final", "cancelled", "awaiting_ocr_confirm", "awaiting_lineage_confirm"):
        raise HTTPException(status_code=400, detail="Tài liệu chưa qua kiểm duyệt hoặc chưa hoàn tất xác nhận OCR.")

    query = db.query(DocumentChunkDB).filter_by(document_id=document_id)

    if page_start is not None:
        query = query.filter(DocumentChunkDB.page_number >= page_start)
    if page_end is not None:
        query = query.filter(DocumentChunkDB.page_number <= page_end)
    if chapter:
        query = query.filter(DocumentChunkDB.chapter.ilike(f"%{chapter.strip()}%"))
    if keyword:
        query = query.filter(DocumentChunkDB.text_snippet.ilike(f"%{keyword.strip()}%"))

    total_matched = query.count()
    chunks = query.order_by(DocumentChunkDB.page_number.asc(), DocumentChunkDB.id.asc()).offset(offset).limit(limit).all()
    latest_job = _latest_worker_job_map(db, [document_id]).get(document_id)
    w_fields = _serialize_worker_fields(doc, latest_job)

    return {
        "documentId": document_id,
        "documentName": doc.name,
        "totalPages": int(doc.total_pages or 0),
        "chaptersCount": int(doc.chapters_count or 0),
        "updatedAt": doc.updated_at.isoformat() if getattr(doc, "updated_at", None) else None,
        **w_fields,
        "totalChunks": total_matched,
        "returnedChunks": len(chunks),
        "limit": limit,
        "offset": offset,
        "filters": {
            "pageStart": page_start,
            "pageEnd": page_end,
            "chapter": chapter,
            "keyword": keyword
        },
        "chunks": [
            {
                "chunkId": c.id,
                "pageNumber": c.page_number,
                "chapter": c.chapter,
                "charCount": c.char_count,
                "text": c.text_snippet,
                "textSnippet": c.text_snippet[:400],
                "images": json.loads(c.images_json) if getattr(c, "images_json", None) and c.images_json else [],
                "associated_images": json.loads(c.images_json) if getattr(c, "images_json", None) and c.images_json else []
            }
            for c in chunks
        ]
    }


@app.delete("/{document_id}")
@app.delete(
    "/documents/{document_id}",
    tags=["quanta_tool"],
    description="Xóa hoàn toàn giáo trình khỏi cơ sở dữ liệu, tệp lưu trữ và chỉ mục vector RAG.",
)
def delete_document(
    document_id: str,
    scope: str = Query("version", description="version: chỉ xóa phiên bản này; lineage: xóa toàn bộ Đời sách"),
    user_info: Optional[Dict] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    """Xóa một phiên bản (tự promote bản healthy kế cận) hoặc toàn bộ Đời sách (tệp vật lý, DB, vector RAG)."""
    current_uid = user_info.get("user_id") or user_info.get("id") if user_info else None
    clean_scope = str(scope or "version").strip().lower()
    if clean_scope not in ("version", "lineage"):
        clean_scope = "version"

    with _ocr_confirm_lock:
        doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
        if not doc:
            try:
                cache.clear_document_cache(document_id)
            except Exception as exc:
                logger.debug(f"[DeleteDoc] Cache clear warning for missing {document_id}: {exc}")
            return {
                "status": "success",
                "message": f"Tài liệu {document_id} đã được dọn dẹp sạch sẽ.",
                "documentId": document_id,
                "deletedIds": [],
                "deletedVectors": 0,
            }

        _assert_doc_write_permission(doc, user_info, action_label="xóa")

        safe_doc_id = str(doc.id or "").strip()
        doc_name = doc.name
        eff_lineage = getattr(doc, "lineage_id", None) or doc.id
        if clean_scope == "lineage":
            targets = (
                db.query(DocumentDB)
                .filter(or_(DocumentDB.lineage_id == eff_lineage, DocumentDB.id == eff_lineage))
                .all()
            )
            for t in targets:
                _assert_doc_write_permission(t, user_info, action_label="xóa")
        else:
            targets = [doc]

        target_ids = [str(t.id or "").strip() for t in targets if t.id]
        was_active = bool(int(getattr(doc, "is_active_version", 0) or 0) == 1)
        phys_paths = set()
        for t in targets:
            phys_paths.add(getattr(t, "file_path", None))
            phys_paths.add(getattr(t, "quarantine_path", None))

        # Dựng cờ hủy ngay + đổi tombstone run_id để cả luồng Server cũ lẫn Worker đều dừng ngay lập tức
        try:
            from .routers.worker_queue import cancel_worker_jobs_for_document
            for tid in target_ids:
                cache.set_cancel_flag(tid)
                tombstone = f"deleted-{uuid4().hex[:8]}"
                cache.set_active_run_id(tid, tombstone)
                cancel_worker_jobs_for_document(db, tid)
                cleanup_worker_artifacts(tid)
            for t in targets:
                t.active_run_id = f"deleted-{uuid4().hex[:8]}"
            db.commit()
        except Exception as exc:
            logger.warning(f"[DeleteDoc] Tombstone/worker cancel warning for {safe_doc_id}: {exc}")
            try:
                db.rollback()
            except Exception as rb_exc:
                logger.debug(f"[DeleteDoc] Rollback warning: {rb_exc}")

    deleted_vectors = 0
    rag_warning = None

    # 1. Gọi sang RAG Service xóa vector trong ChromaDB (kèm X-Internal-Gateway-Secret + X-User-Id)
    headers = _rag_internal_headers(current_uid)
    for tid in target_ids:
        try:
            with httpx.Client(timeout=RAG_HTTP_TIMEOUT_SECONDS) as client:
                if not re.fullmatch(r"[A-Za-z0-9._-]+", tid) or ".." in tid:
                    raise ValueError("Invalid document identifier")
                res = client.delete(f"{RAG_SERVICE_URL}/vectors/document/{tid}", headers=headers)
                if res.status_code == 200:
                    payload = res.json()
                    deleted_vectors += int(payload.get("deletedCount", payload.get("deleted_chunks_count", 0)) or 0)
                else:
                    rag_warning = f"RAG service trả về mã {res.status_code} khi xóa vector."
        except Exception as e:
            rag_warning = f"Không thể kết nối RAG service để dọn dẹp vector: {str(e)}"

    # 2. Dọn dẹp cache tiến trình upload và metadata của document-service
    for tid in target_ids:
        try:
            cache.clear_document_cache(tid)
        except Exception as exc:
            logger.debug(f"[DeleteDoc] Cache clear warning for {tid}: {exc}")

    # 3. Xóa tệp vật lý trên ổ đĩa (kho chính, khu cách ly & extracted_images)
    for phys_p in phys_paths:
        if phys_p and os.path.exists(phys_p):
            try:
                os.remove(phys_p)
            except Exception as exc:
                logger.warning(f"[DeleteDoc] Failed removing file {phys_p}: {exc}")
    for folder in (EXTRACTED_IMAGES_DIR, STORAGE_DIR, QUARANTINE_DIR):
        try:
            if folder.exists():
                for tid in target_ids:
                    for f_item in folder.glob(f"{tid}_*"):
                        try:
                            if f_item.is_file():
                                f_item.unlink()
                        except Exception as exc:
                            logger.debug(f"[DeleteDoc] Glob unlink warning {f_item}: {exc}")
        except Exception as exc:
            logger.debug(f"[DeleteDoc] Folder scan warning {folder}: {exc}")

    # 4. Xóa các bản ghi liên quan trong CSDL + tự động promote bản healthy kế cận khi xóa bản active
    promoted_doc_id = None
    with _ocr_confirm_lock:
        if clean_scope == "version" and was_active:
            from .routers.lineage_dedup import promote_healthy_sibling
            doc_ref = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
            if doc_ref:
                winner = promote_healthy_sibling(db, doc_ref)
                if winner:
                    promoted_doc_id = winner.id
        for tid in target_ids:
            db.query(WorkerUpgradeJobDB).filter_by(document_id=tid).delete(synchronize_session=False)
            db.query(DocumentReportDB).filter_by(document_id=tid).delete(synchronize_session=False)
            doc_del = db.execute(select(DocumentDB).filter_by(id=tid)).scalar_one_or_none()
            if doc_del:
                db.delete(doc_del)
        db.commit()

    return {
        "status": "success",
        "scope": clean_scope,
        "message": (
            f"Đã xóa toàn bộ Đời sách '{doc_name}' ({len(target_ids)} phiên bản)."
            if clean_scope == "lineage"
            else f"Đã xóa thành công tài liệu {doc_name}."
        ),
        "documentId": document_id,
        "deletedIds": target_ids,
        "promotedDocumentId": promoted_doc_id,
        "deletedVectors": deleted_vectors,
        "warning": rag_warning,
    }


@app.get("/operational/diagnostics")
def get_operational_diagnostics(db: Session = Depends(get_db)):
    """Kiểm tra toàn diện trạng thái vận hành của Document Service"""
    total_docs = db.query(DocumentDB).count()
    ready_docs = db.query(DocumentDB).filter_by(status="ready").count()
    processing_docs = db.query(DocumentDB).filter(DocumentDB.status.in_(["extracting", "embedding"])).count()
    error_docs = db.query(DocumentDB).filter_by(status="error").count()

    rag_online = False
    rag_latency_ms = None
    try:
        t0 = time.perf_counter()
        with httpx.Client(timeout=2.0) as client:
            res = client.get(f"{RAG_SERVICE_URL}/health")
            if res.status_code == 200:
                rag_online = True
                rag_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    except Exception:
        pass

    storage_size_bytes = 0
    file_count = 0
    if STORAGE_DIR.exists():
        files = list(STORAGE_DIR.glob("*"))
        file_count = len(files)
        storage_size_bytes = sum(f.stat().st_size for f in files if f.is_file())

    return {
        "service": "document-service",
        "status": "healthy" if rag_online else "degraded",
        "timestamp": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        "storage": {
            "directory": str(STORAGE_DIR),
            "totalFiles": file_count,
            "totalSizeBytes": storage_size_bytes,
            "formattedSize": _format_file_size(storage_size_bytes)
        },
        "documents": {
            "total": total_docs,
            "ready": ready_docs,
            "processing": processing_docs,
            "error": error_docs
        },
        "ragIntegration": {
            "url": RAG_SERVICE_URL,
            "online": rag_online,
            "pingLatencyMs": rag_latency_ms
        },
        "redisCache": {
            "connected": cache.is_connected,
            "mode": "redis" if cache.is_connected else "in-memory-fallback"
        }
    }


@app.get("/{document_id}/preflight")
@app.get(
    "/documents/{document_id}/preflight",
    tags=["quanta_tool"],
    description="Kiểm tra nhanh sức khỏe học liệu (số đoạn trích, ký tự và hình ảnh) theo chương.",
)
def get_document_preflight_health(
    document_id: str,
    chapters: Optional[str] = Query(None, description="Danh sách chương mục phân tách bằng '||'"),
    db: Session = Depends(get_db),
):
    """
    Kiểm tra nhanh sức khỏe học liệu (0 token AI, ~10-30ms SQL thuần):
    đếm số đoạn trích khả dụng, tổng ký tự và số hình ảnh thực tế trong phạm vi chương chọn.
    """
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Không tìm thấy tài liệu {document_id}")

    all_chunks = db.query(DocumentChunkDB).filter_by(document_id=document_id).all()
    selected_ch_list = [c.strip().lower() for c in (chapters or "").split("||") if c.strip()] if chapters else []

    if selected_ch_list and not any("toàn bộ" in ch for ch in selected_ch_list):
        matched_chunks = [
            c for c in all_chunks
            if any(
                sel in (c.chapter or "").lower() or (c.chapter or "").lower() in sel
                for sel in selected_ch_list
            )
        ]
        if not matched_chunks:
            matched_chunks = all_chunks
    else:
        matched_chunks = all_chunks

    total_chars = 0
    seen_image_urls = set()
    for ch in matched_chunks:
        txt = ch.text_snippet or ""
        total_chars += int(ch.char_count or len(txt))
        raw_imgs = getattr(ch, "images_json", None)
        if raw_imgs:
            try:
                imgs = json.loads(raw_imgs)
                if isinstance(imgs, list):
                    for im in imgs:
                        if isinstance(im, dict):
                            url_key = im.get("url") or im.get("image_url") or im.get("id") or im.get("path")
                            if url_key:
                                seen_image_urls.add(str(url_key))
            except Exception:
                pass

    total_chunks = len(matched_chunks)
    total_images = len(seen_image_urls)
    estimated_max_questions = min(80, max(5, total_chunks * 4)) if total_chunks > 0 else 0
    health_status = "empty" if total_chunks == 0 else ("low_context" if total_chars < 1500 else "ok")

    return {
        "documentId": document_id,
        "totalChunks": total_chunks,
        "totalChars": total_chars,
        "totalImages": total_images,
        "estimatedMaxQuestions": estimated_max_questions,
        "status": health_status,
    }


class ShareEmailPayload(BaseModel):
    recipient_email: Optional[str] = None
    recipient_emails: Optional[List[str]] = None
    message: Optional[str] = ""
    attach_file: Optional[bool] = False


@app.post("/{document_id}/share-email")
@app.post(
    "/documents/{document_id}/share-email",
    tags=["quanta_tool"],
    description="Gửi chia sẻ giáo trình qua email tới một hoặc nhiều đồng nghiệp.",
)
async def share_document_via_email(
    document_id: str,
    payload: ShareEmailPayload,
    user_info: Optional[Dict] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Gửi chia sẻ giáo trình thật qua máy chủ SMTP (.env) tới 1 hoặc nhiều email đồng nghiệp (tối đa 15 email/lần)."""
    recipients = parse_recipient_emails(payload.recipient_email, payload.recipient_emails)
    if not recipients:
        raise HTTPException(status_code=400, detail="Vui lòng nhập ít nhất 1 địa chỉ email người nhận.")
    if len(recipients) > MAX_EMAIL_RECIPIENTS_BATCH:
        raise HTTPException(
            status_code=400,
            detail=f"Mỗi lần gửi tối đa {MAX_EMAIL_RECIPIENTS_BATCH} email để đảm bảo tốc độ và không bị giới hạn SMTP.",
        )
    invalid = [addr for addr in recipients if not is_valid_email(addr)]
    if invalid:
        raise HTTPException(
            status_code=400,
            detail=f"Địa chỉ email không hợp lệ: {', '.join(invalid[:3])}",
        )

    sender_id = (user_info or {}).get("user_id") or "guest"
    allowed, _ = cache.check_ai_rate_limit(user_id=f"share_email:{sender_id}", limit=5, window_seconds=60)
    if not allowed:
        raise HTTPException(status_code=429, detail="Bạn gửi email quá nhanh (tối đa 5 thư/phút). Vui lòng thử lại sau.")

    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu giáo trình.")

    if not user_info or not (user_info.get("user_id") or user_info.get("id") or user_info.get("email")):
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập để chia sẻ giáo trình qua email.")

    doc_scope = str(getattr(doc, "sharing_scope", "private") or "private").strip().lower()
    doc_status = str(getattr(doc, "status", "ready") or "ready").strip().lower()
    is_shared_doc = bool(getattr(doc, "is_shared", 0)) and doc_scope != "private" and doc_status == "ready"
    sender_email = ((user_info or {}).get("email") or "").strip()
    if not is_shared_doc:
        _assert_doc_read_permission(doc, user_info, require_auth_for_private_in_prod=True)

    if str(getattr(doc, "status", "") or "").lower() != "ready":
        raise HTTPException(
            status_code=400,
            detail="Phiên bản giáo trình này chưa ở trạng thái sẵn sàng (ready) nên chưa thể gửi chia sẻ qua email.",
        )

    target_path = doc.file_path if (doc.file_path and os.path.exists(doc.file_path)) else None
    if not target_path:
        matched = list(STORAGE_DIR.glob(f"{doc.id}_*"))
        if matched and matched[0].exists():
            target_path = str(matched[0])

    sender_name = (user_info or {}).get("full_name") or (sender_email.split("@")[0] if sender_email else "Giảng viên QuizGen AI")

    try:
        result = await asyncio.to_thread(
            send_textbook_share_emails,
            recipient_emails=recipients,
            doc_id=doc.id,
            doc_name=doc.name,
            total_pages=int(doc.total_pages or 0),
            chapters_count=int(doc.chapters_count or 0),
            file_size_label=doc.file_size or "N/A",
            sender_name=sender_name,
            sender_email=sender_email,
            note_message=payload.message or "",
            is_shared=is_shared_doc,
            attach_file=bool(payload.attach_file),
            file_path=target_path,
            version_number=int(getattr(doc, "version_number", 1) or 1),
        )
        if not result.get("sent"):
            raise HTTPException(status_code=502, detail="Không thể gửi email tới bất kỳ người nhận nào qua SMTP.")
        return {"status": "success", **result}
    except HTTPException:
        raise
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Không thể gửi email qua SMTP: {str(exc)}")


def _resolve_doc_physical_path(doc: DocumentDB) -> Optional[str]:
    candidates: List[Path] = []
    if doc.file_path:
        p = Path(doc.file_path)
        candidates.append(p)
        candidates.append(STORAGE_DIR / p.name)
    candidates.extend(STORAGE_DIR.glob(f"{doc.id}_*"))
    for c in candidates:
        if c and c.exists() and c.is_file():
            return str(c)
    return None


def _reprocess_single_document_sync(
    doc_id: str,
    db: Session,
    mode: str = "unified",
    force_ai_vision: bool = False,
    force_reparse: bool = False,
    cancel_check: Optional[Callable[[], bool]] = None,
    run_id: Optional[str] = None,
) -> Dict[str, Any]:
    from .batch_reprocess import _has_vertical_type3_fragmentation
    from .vietnamese_lexical_scorer import VietnameseLexicalScorer

    clean_mode = (
        "force_reparse"
        if mode == "force_reparse"
        else ("rag" if mode == "rag" else ("font" if mode == "font" else "unified"))
    )

    with get_document_reprocess_lock(doc_id):
        doc = db.execute(select(DocumentDB).filter_by(id=doc_id)).scalar_one_or_none()
        if not doc:
            raise ValueError(f"Không tìm thấy tài liệu {doc_id}")
        if doc.status in ("quarantined", "rejected_final", "appealing"):
            raise ValueError("Tài liệu đang bị cách ly hoặc khiếu nại, không thể xử lý lại tự động.")
        if cancel_check and cancel_check():
            raise DocumentProcessingCancelled("Đã dừng xử lý lại theo yêu cầu")

        eff_run_id = run_id
        if not eff_run_id:
            eff_run_id = _assign_new_run_id(doc_id, db=db)
            db.commit()
        else:
            cache.clear_cancel_flag(doc_id)
            cache.set_active_run_id(doc_id, eff_run_id)
            doc.active_run_id = eff_run_id
            try:
                db.query(WorkerUpgradeJobDB).filter(
                    WorkerUpgradeJobDB.document_id == doc_id,
                    WorkerUpgradeJobDB.status.in_(["pending", "claimed"]),
                ).update(
                    {
                        "status": "cancelled",
                        "stage": "superseded_by_new_run",
                        "updated_at": datetime.now(timezone.utc).replace(tzinfo=None),
                    },
                    synchronize_session=False,
                )
            except Exception:
                pass
            db.commit()

        def _eff_cancel() -> bool:
            if cancel_check and cancel_check():
                return True
            return cache.is_run_stale_or_cancelled(doc_id, eff_run_id)

        mod_pol = get_moderation_policy()
        eff_max_ocr_pages = int(mod_pol.get("max_ocr_pages_per_doc", MAX_OCR_REQUIRED_PAGES))
        eff_max_ocr_seconds = float(mod_pol.get("ocr_max_seconds_per_doc", 1800))
        worker_dispatch_on = bool(mod_pol.get("worker_dispatch_enabled", True))
        worker_max_att = int(mod_pol.get("worker_max_attempts", 3)) if bool(mod_pol.get("worker_auto_retry_on_fail", True)) else 1

        old_chunks = db.query(DocumentChunkDB).filter_by(document_id=doc_id).order_by(DocumentChunkDB.page_number).all()
        sample_before = "\n".join((c.text_snippet or "") for c in old_chunks)
        before_eval = VietnameseLexicalScorer.assess_text(sample_before)
        has_legacy_artifact = bool(
            re.search(
                r"THễNG|CễNG|HểA|TRèNH|NểI|THệY|ễN|ađ(?:ed|itional|ress)|"
                r"\b(?:dịng|phịng|lịng|vịng|địi|cịi|trịng|nịi)\b|"
                r"[\ue000-\uf8ff\u25a1\ufffd]",
                sample_before,
                re.IGNORECASE,
            )
        )
        is_db_already_clean = bool(
            old_chunks
            and doc.status == "ready"
            and int(doc.total_pages or 0) > 0
            and not before_eval.get("needs_ocr")
            and int(before_eval.get("broken_tokens", 0) or 0) < 4
            and not _has_vertical_type3_fragmentation(sample_before)
            and not has_legacy_artifact
        )

        phys_path = _resolve_doc_physical_path(doc)
        ext = (Path(doc.name or "").suffix or Path(phys_path or "").suffix).lstrip(".").lower() or "pdf"

        def _run_chunk_cleanup_fallback() -> Optional[Dict[str, Any]]:
            if not old_chunks:
                return None
            if _eff_cancel():
                raise DocumentProcessingCancelled("Đã dừng xử lý lại theo yêu cầu")
            cache.set_upload_progress(doc_id, progress=45, status="embedding", stage="chunk_text_cleanup", run_id=eff_run_id)
            _update_doc_progress(doc_id, progress=45, status="embedding", run_id=eff_run_id)
            rag_payload_chunks = []
            page_text_groups: Dict[int, List[str]] = {}
            for c in old_chunks:
                cleaned = DocumentParser._clean_text(c.text_snippet or "")
                c.text_snippet = cleaned
                c.char_count = len(cleaned)
                c.chapter = DocumentParser._clean_text(c.chapter or "")
                rag_payload_chunks.append({
                    "chunk_id": c.id,
                    "page_number": c.page_number,
                    "chapter": c.chapter,
                    "char_count": c.char_count,
                    "text": cleaned,
                })
                page_text_groups.setdefault(int(c.page_number or 1), []).append(cleaned)
            after_eval_fast = VietnameseLexicalScorer.assess_text("\n".join(c["text"] for c in rag_payload_chunks))
            db.commit()

            if _eff_cancel():
                raise DocumentProcessingCancelled("Đã dừng xử lý lại theo yêu cầu")
            cache.set_upload_progress(doc_id, progress=85, status="embedding", stage="indexing_vectors", run_id=eff_run_id)
            _update_doc_progress(doc_id, progress=85, status="embedding", run_id=eff_run_id)
            headers = _rag_internal_headers(doc.user_id or "system")
            try:
                with httpx.Client(timeout=RAG_HTTP_TIMEOUT_SECONDS) as client:
                    for b_start in range(0, len(rag_payload_chunks), 180):
                        if _eff_cancel():
                            raise DocumentProcessingCancelled("Đã dừng xử lý lại theo yêu cầu")
                        resp = client.post(
                            f"{RAG_SERVICE_URL}/index-chunks",
                            headers=headers,
                            json={
                                "document_id": doc_id,
                                "chunks": rag_payload_chunks[b_start:b_start + 180],
                                "chunk_offset": b_start,
                                "replace_existing": (b_start == 0),
                            },
                        )
                        if resp.status_code != 200:
                            raise RuntimeError(f"RAG Service phản hồi lỗi ({resp.status_code}): {resp.text[:250]}")
            except DocumentProcessingCancelled:
                raise
            except Exception as rag_err:
                err_msg = f"Đồng bộ RAG thất bại: {str(rag_err)}"
                logger.error(f"[Reprocess] RAG reindex failed for {doc_id}: {rag_err}")
                _mark_doc_error(doc_id, err_msg, stage="rag_error", run_id=eff_run_id)
                raise RuntimeError(err_msg) from rag_err

            # Luồng thống nhất ("unified"): tự động đóng gói & đẩy Worker bundle nếu có phần phức tạp/scan/ảnh
            worker_dispatched = False
            if (
                clean_mode == "unified"
                and worker_dispatch_on
                and phys_path
                and os.path.exists(phys_path)
                and ext in ("pdf", "docx")
            ):
                try:
                    parsed_pages_recon = [
                        {"page_number": pno, "text": "\n".join(txts), "images": []}
                        for pno, txts in sorted(page_text_groups.items())
                    ]
                    b_bytes = Path(phys_path).read_bytes()
                    try:
                        bundle_res = build_and_save_worker_bundle(
                            document_id=doc_id,
                            run_id=eff_run_id,
                            ext=ext,
                            file_bytes=b_bytes,
                            parsed_pages=parsed_pages_recon,
                            scan_language=getattr(doc, "scan_language", "auto") or "auto",
                        )
                    finally:
                        b_bytes = b""
                    if bundle_res.get("hasBundle") and bundle_res.get("bundlePath"):
                        from .routers.worker_queue import enqueue_worker_upgrade_job
                        enqueue_worker_upgrade_job(
                            db=db,
                            document_id=doc_id,
                            run_id=eff_run_id,
                            bundle_path=bundle_res["bundlePath"],
                            scan_language=getattr(doc, "scan_language", "auto") or "auto",
                            total_slots=int(bundle_res.get("totalSlots") or 0),
                            max_attempts=worker_max_att,
                        )
                        worker_dispatched = True
                except Exception as wq_err:
                    logger.warning(f"[Reprocess] Non-fatal worker dispatch warning for {doc_id}: {wq_err}")

            final_reproc_status = _update_doc_progress(doc_id, progress=100, status="ready", error_message=None, run_id=eff_run_id)
            if final_reproc_status == "ready":
                cache.set_upload_progress(
                    doc_id,
                    progress=100,
                    status="ready",
                    stage="completed",
                    total_pages=int(doc.total_pages or 0),
                    chapters_count=int(doc.chapters_count or 0),
                    run_id=eff_run_id,
                )
            return {
                "document_id": doc_id,
                "mode": "chunk_text_cleanup",
                "workerDispatched": worker_dispatched,
                "totalPages": int(doc.total_pages or 0),
                "chaptersCount": int(doc.chapters_count or 0),
                "chunksCount": len(rag_payload_chunks),
                "beforeCorruptedRatio": before_eval.get("corrupted_ratio", 0.0),
                "afterCorruptedRatio": after_eval_fast.get("corrupted_ratio", 0.0),
            }

        # Trong chế độ đồng bộ hàng loạt/unified, nếu toàn bộ DB chunks của cuốn đã đạt chuẩn 100% -> đồng bộ nhanh RAG + Worker (nếu unified)
        if is_db_already_clean and not force_reparse and not force_ai_vision and clean_mode != "force_reparse":
            res_fast = _run_chunk_cleanup_fallback()
            if res_fast is not None:
                res_fast["mode"] = "fast_clean_unified_sync" if clean_mode == "unified" else "fast_clean_rag_sync"
                return res_fast

        # Tài liệu có lỗi font/Type3/0 trang/cũ hoặc được yêu cầu bóc tách lại trực tiếp -> chạy full pipeline từ file gốc
        if phys_path:
            process_document_pipeline(
                doc.id,
                phys_path,
                doc.name or Path(phys_path).name,
                ext,
                doc.user_id or "system",
                force_ai_vision=force_ai_vision,
                cancel_check=_eff_cancel,
                skip_ai_metadata=True,
                skip_screening=True,
                scan_language=getattr(doc, "scan_language", "auto") or "auto",
                max_ocr_pages=eff_max_ocr_pages,
                max_ocr_seconds=eff_max_ocr_seconds,
                run_id=eff_run_id,
                preserve_active_version=True,
            )
            db.expire_all()
            updated_doc = db.execute(select(DocumentDB).filter_by(id=doc_id)).scalar_one_or_none()
            if updated_doc and updated_doc.status == "error":
                raise RuntimeError(updated_doc.error_message or "Không thể xử lý lại tài liệu.")
            if updated_doc and updated_doc.status == "cancelled":
                raise DocumentProcessingCancelled("Đã dừng xử lý lại theo yêu cầu")
            updated_chunks = db.query(DocumentChunkDB).filter_by(document_id=doc_id).order_by(DocumentChunkDB.page_number).all()
            sample_after = "\n".join((c.text_snippet or "") for c in updated_chunks)
            after_eval = VietnameseLexicalScorer.assess_text(sample_after)
            return {
                "document_id": doc_id,
                "mode": "vision_ai_reprocess" if force_ai_vision else f"deep_{clean_mode}_reprocess",
                "totalPages": int(updated_doc.total_pages or 0) if updated_doc else 0,
                "chaptersCount": int(updated_doc.chapters_count or 0) if updated_doc else 0,
                "chunksCount": len(updated_chunks),
                "beforeCorruptedRatio": before_eval.get("corrupted_ratio", 0.0),
                "afterCorruptedRatio": after_eval.get("corrupted_ratio", 0.0),
            }

        fallback_res = _run_chunk_cleanup_fallback()
        if fallback_res is not None:
            return fallback_res
        raise ValueError("Không tìm thấy tệp gốc trên máy chủ và tài liệu chưa có dữ liệu đoạn trích.")


@app.post("/{document_id}/reprocess")
@app.post("/documents/{document_id}/reprocess")
@app.post("/admin/reprocess/{document_id}")
@app.post("/documents/admin/reprocess/{document_id}")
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

    allowed, _ = cache.check_ai_rate_limit(user_id=f"reprocess:{actor_id}", limit=20, window_seconds=60)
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
        from . import batch_reprocess as _br_mod
        _prio_fn = getattr(_br_mod, "prioritize_document_in_batch", None)
        if callable(_prio_fn):
            prio_res = _prio_fn(document_id, cache, skip_in_batch=True)
            if priority and isinstance(prio_res, dict) and prio_res.get("prioritized"):
                logger.info(f"[Reprocess] Priority single-doc run skipped {document_id} in active batch.")
    except Exception:
        pass

    with _ocr_confirm_lock:
        new_run_id = _assign_new_run_id(document_id, db=db)
        if background:
            doc.status = "extracting"
            doc.progress = 15
            doc.error_message = None
            doc.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()

    def _run_with_own_session() -> Dict[str, Any]:
        own_db = SessionLocal()
        try:
            return _reprocess_single_document_sync(
                document_id,
                own_db,
                clean_mode,
                force_ai_vision=force_ai_vision,
                force_reparse=force_reparse,
                cancel_check=lambda d_id=document_id, r_id=new_run_id: cache.is_run_stale_or_cancelled(d_id, r_id),
                run_id=new_run_id,
            )
        finally:
            own_db.close()

    if background:
        cache.set_upload_progress(document_id, progress=15, status="extracting", stage=f"reprocess_{clean_mode}", run_id=new_run_id)

        def _bg_job() -> None:
            try:
                _run_with_own_session()
            except DocumentProcessingCancelled:
                logger.info(f"[Reprocess BG] {document_id} ({clean_mode}) cancelled cleanly.")
            except Exception as bg_err:
                logger.error(f"[Reprocess BG] {document_id} ({clean_mode}) failed: {bg_err}")
                _mark_doc_error(document_id, str(bg_err), stage=f"reprocess_{clean_mode}_error", run_id=new_run_id)

        threading.Thread(target=_bg_job, daemon=True, name=f"reprocess-{clean_mode}-{document_id}").start()
        return {"status": "started", "document_id": document_id, "mode": clean_mode, "progress": 15, "run_id": new_run_id}

    try:
        stats = await asyncio.to_thread(_run_with_own_session)
        return {"status": "success", **stats}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Không thể xử lý lại tài liệu: {str(exc)}")


@app.post("/reprocess-corrupted")
@app.post("/documents/reprocess-corrupted")
async def batch_reprocess_corrupted_documents(
    max_docs: int = Query(10, ge=1, le=50),
    user_info: Optional[Dict] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Quét hàng loạt các giáo trình cũ trong DB bị lỗi font / lệch CMap tiếng Việt và tự động phục hồi + re-index RAG."""
    from .batch_reprocess import collect_corrupted_document_candidates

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
