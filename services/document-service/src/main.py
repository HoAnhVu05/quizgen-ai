# -*- coding: utf-8 -*-
"""QuizGen AI - Document Service entrypoint (modularized)."""

import asyncio
import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from fastapi import FastAPI
from sqlalchemy import or_, select, text

logger = logging.getLogger("document-service")
try:
    from dotenv import load_dotenv
    load_dotenv()
    root_env = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../.env"))
    if os.path.exists(root_env):
        load_dotenv(root_env)
except (ImportError, OSError) as exc:
    logger.debug("Skipped .env preload: %s", exc)

from .abuse_guard import EXEMPT_ROLES, check_upload_allowed, record_violation_and_enforce
from .auth import _is_trusted_gateway, get_current_user_id, get_optional_user_id, get_optional_user_info
from .batch_reprocess import get_document_reprocess_lock
from .bundle_builder import build_and_save_worker_bundle, cleanup_worker_artifacts
from .cache import cache
from .chunker import EmptyChunksException, TextChunker
from .database import Base, DATABASE_URL, SessionLocal, engine, get_db
from .font_engine import UniversalFontEngine
from .metadata_extractor import _heuristic_extract_metadata, extract_textbook_metadata_with_ai, is_valid_university
from .models import (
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
from .nsfw_guard import screen_embedded_images_safety
from .parser import DocumentParser, DocumentProcessingCancelled
from .policy_config import get_moderation_policy, get_tier_policy
from .pre_screener import check_structural_gate, screen_document_stratified, screen_fast_pre_ocr_gate
from .share_email_helper import (
    MAX_EMAIL_RECIPIENTS_BATCH,
    is_valid_email,
    parse_recipient_emails,
    send_textbook_share_emails,
)
from .storage_helpers import (
    AUTH_DB_PATH,
    EXTRACTED_IMAGES_DIR,
    FORUM_ATTACHMENTS_DIR,
    PAYMENT_DB_PATH,
    QGROUP_ATTACHMENTS_DIR,
    QUARANTINE_DIR,
    QUESTION_ATTACHMENTS_DIR,
    STORAGE_DIR,
    _format_file_size,
)
from .text_fingerprint import build_text_fingerprint, is_similar_text
from .visual_scan_gate import (
    CONFIRM_OCR_THRESHOLD_PAGES,
    MAX_OCR_REQUIRED_PAGES,
    estimate_ocr_duration,
    extract_docx_media_profile,
    inspect_pdf_ocr_and_visual_profile,
    screen_visual_document_with_gemini,
)

_ORIGINAL_CHECK_STRUCTURAL_GATE = check_structural_gate

app = FastAPI(
    title="QuizGen AI - Document Service",
    description="Microservice bóc tách giáo trình PDF/Word, phân đoạn ngữ nghĩa và liên kết RAG",
    version="1.0.0",
)

RAG_SERVICE_URL = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003")
if "rag-service" in RAG_SERVICE_URL and not os.path.exists("/.dockerenv"):
    RAG_SERVICE_URL = "http://127.0.0.1:8003"

MAX_UPLOAD_SIZE_MB = int(os.getenv("MAX_UPLOAD_SIZE_MB", "100"))
RAG_HTTP_TIMEOUT_SECONDS = float(os.getenv("RAG_HTTP_TIMEOUT_SECONDS", "600"))
DATA_DIR = STORAGE_DIR.parent
TMP_UPLOAD_DIR = STORAGE_DIR / ".tmp_uploads"
TMP_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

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

from .doc_common import (  # noqa: E402
    _assert_doc_read_permission,
    _assert_doc_write_permission,
    _extract_caller_identity,
    _get_system_max_upload_mb,
    _is_doc_owner_or_staff,
    _rag_internal_headers,
    _require_admin,
    _resolve_document_physical_path,
    get_user_plan_tier,
)
from .doc_progress_helpers import (  # noqa: E402
    _assign_new_run_id,
    _latest_worker_job_map,
    _lazy_cleanup_stale_ocr_waits,
    _mark_doc_error,
    _parse_ocr_meta,
    _serialize_worker_fields,
    _update_doc_progress,
)
from .doc_reprocess_sync import _reprocess_single_document_sync, _resolve_doc_physical_path  # noqa: E402
from .doc_upload_finalize import _build_upload_accepted_payload, _finalize_upload_from_disk_sync  # noqa: E402
from .doc_upload_gate import _check_structural_gate_file, _create_temp_upload_file, _precheck_upload_sync  # noqa: E402
from .pipeline_stage_index import process_document_pipeline  # noqa: E402


def _dispatch_pipeline(*args, **kwargs):
    """Late-bound dispatcher so unittest patch.object(doc_main, 'process_document_pipeline') intercepts router calls."""
    return process_document_pipeline(*args, **kwargs)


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
            ("documents", "moderation_confidence", "INTEGER"), ("documents", "moderation_evidence_json", "TEXT"),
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
            ("documents", "worker_status", "VARCHAR(30) DEFAULT 'none'"), ("blocked_file_hashes", "text_simhash", "VARCHAR(20)"),
            ("blocked_file_hashes", "text_shingles", "TEXT"),
            ("document_chunks", "images_json", "TEXT"),
        ]:
            try:
                with engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {tbl} ADD COLUMN {col} {col_def}"))
            except Exception as exc:
                logger.debug("Schema column %s.%s skipped: %s", tbl, col, exc)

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
                        except OSError as exc:
                            logger.warning("Failed to remove expired quarantine file %s: %s", qp, exc)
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
                        except OSError as exc:
                            logger.warning("Failed to remove stale awaiting file %s: %s", sw.file_path, exc)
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
                except Exception as exc:
                    logger.warning("Failed to clear doc cache for %s: %s", o_doc.id, exc)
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



from .routers import (  # noqa: E402
    chunk_upload as chunk_upload_router,
    doc_batch_reprocess as doc_batch_reprocess_router,
    doc_catalog as doc_catalog_router,
    doc_manage_share as doc_manage_share_router,
    doc_media_internal as doc_media_internal_router,
    doc_metadata as doc_metadata_router,
    doc_ocr_control as doc_ocr_control_router,
    doc_read_detail as doc_read_detail_router,
    doc_reprocess_routes as doc_reprocess_routes_router,
    doc_upload_progress as doc_upload_progress_router,
    forum as forum_router,
    friends as friends_router,
    lineage as lineage_router,
    lineage_dedup as lineage_dedup_router,
    qgroups as qgroups_router,
    quarantine as quarantine_router,
    r2_upload as r2_upload_router,
    reports as reports_router,
    worker_queue as worker_queue_router,
)

# Register routers in EXACT original route order (static routes before dynamic /{document_id})
app.include_router(doc_upload_progress_router.router)
app.include_router(doc_batch_reprocess_router.router)
app.include_router(doc_ocr_control_router.router)
app.include_router(doc_catalog_router.router)
app.include_router(doc_metadata_router.router)
app.include_router(qgroups_router.router)
app.include_router(friends_router.router)
app.include_router(forum_router.router)

quarantine_router.bind_pipeline_runner(_dispatch_pipeline)
lineage_dedup_router.bind_handlers(
    ocr_confirm_lock=_ocr_confirm_lock,
    auth_db_path=AUTH_DB_PATH,
    assert_write_permission=_assert_doc_write_permission,
    assign_new_run_id=_assign_new_run_id,
    process_document_pipeline=_dispatch_pipeline,
    cache_client=cache,
    storage_dir=STORAGE_DIR,
    extracted_images_dir=EXTRACTED_IMAGES_DIR,
    quarantine_dir=QUARANTINE_DIR,
    parse_ocr_meta=_parse_ocr_meta,
)
_upload_deps = dict(
    tmp_upload_dir=TMP_UPLOAD_DIR, precheck_upload_sync=_precheck_upload_sync,
    create_temp_upload_file=_create_temp_upload_file, finalize_upload_from_disk_sync=_finalize_upload_from_disk_sync,
    build_accepted_payload=_build_upload_accepted_payload, process_document_pipeline=_dispatch_pipeline, cache_client=cache,
)
chunk_upload_router.bind_upload_handlers(**_upload_deps)
r2_upload_router.bind_r2_upload_handlers(**_upload_deps)
app.include_router(quarantine_router.router)
app.include_router(lineage_router.router)
app.include_router(lineage_dedup_router.router)
app.include_router(reports_router.router)
app.include_router(worker_queue_router.router)
app.include_router(chunk_upload_router.router)
app.include_router(r2_upload_router.router)

app.include_router(doc_media_internal_router.router)
app.include_router(doc_read_detail_router.router)
app.include_router(doc_manage_share_router.router)
app.include_router(doc_reprocess_routes_router.router)

# Backward-compatible handler re-exports
DocumentShareRequest = doc_catalog_router.DocumentShareRequest
toggle_document_share = doc_catalog_router.toggle_document_share
toggle_document_approve = doc_catalog_router.toggle_document_approve
increment_document_usage = doc_catalog_router.increment_document_usage
list_documents = doc_catalog_router.list_documents
upload_document = doc_upload_progress_router.upload_document
get_document_progress = doc_upload_progress_router.get_document_progress
retry_document_pipeline = doc_upload_progress_router.retry_document_pipeline
BatchReprocessRequest = doc_batch_reprocess_router.BatchReprocessRequest
OcrConfirmRequest = doc_ocr_control_router.OcrConfirmRequest
confirm_document_ocr = doc_ocr_control_router.confirm_document_ocr
cancel_document_pipeline = doc_ocr_control_router.cancel_document_pipeline
retry_scan_document = doc_ocr_control_router.retry_scan_document
UpdateDocMetaRequest = doc_metadata_router.UpdateDocMetaRequest
update_document_metadata = doc_metadata_router.update_document_metadata
analyze_document_metadata = doc_metadata_router.analyze_document_metadata
get_document = doc_read_detail_router.get_document
get_document_chapters = doc_read_detail_router.get_document_chapters
download_document_file = doc_read_detail_router.download_document_file
get_document_chunks = doc_read_detail_router.get_document_chunks
delete_document = doc_manage_share_router.delete_document
get_operational_diagnostics = doc_manage_share_router.get_operational_diagnostics
get_document_preflight_health = doc_manage_share_router.get_document_preflight_health
ShareEmailPayload = doc_manage_share_router.ShareEmailPayload
share_document_via_email = doc_manage_share_router.share_document_via_email
reprocess_document_font_and_rag = doc_reprocess_routes_router.reprocess_document_font_and_rag
batch_reprocess_corrupted_documents = doc_reprocess_routes_router.batch_reprocess_corrupted_documents
