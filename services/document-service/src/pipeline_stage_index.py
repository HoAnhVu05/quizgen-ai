# -*- coding: utf-8 -*-
"""Pipeline Step 4 (chunk, DB persist, RAG indexing, lineage promotion) & pipeline orchestrator."""

from __future__ import annotations

import gc
import json
import logging
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx
from sqlalchemy import or_, select

from .bundle_builder import build_and_save_worker_bundle
from .chunker import EmptyChunksException, TextChunker
from .database import SessionLocal
from .doc_common import _rag_internal_headers
from .doc_progress_helpers import _mark_doc_error, _parse_ocr_meta, _update_doc_progress
from .font_engine import UniversalFontEngine
from .models import DocumentChapterDB, DocumentChunkDB, DocumentDB
from .parser import DocumentProcessingCancelled
from .pipeline_helpers import build_pipeline_callbacks, resolve_pipeline_policy
from .pipeline_stage_extract import run_step2_and_step3
from .pipeline_stage_screen import run_step1_and_visual_gate

logger = logging.getLogger("document-service")


def _main():
    return sys.modules[f"{__package__}.main"]


def run_step4_chunk_and_index(ctx: Dict[str, Any]) -> None:
    document_id = ctx["document_id"]
    storage_file = ctx["storage_file"]
    filename = ctx["filename"]
    ext = ctx["ext"]
    user_id = ctx["user_id"]
    eff_run_id = ctx["eff_run_id"]
    pages = ctx["pages"]
    text_fp = ctx["text_fp"]
    preserve_active_version = ctx["preserve_active_version"]
    active_scan_lang = ctx["active_scan_lang"]
    is_heavy_ocr_lane = ctx["is_heavy_ocr_lane"]
    skip_visual_confirm = ctx["skip_visual_confirm"]
    skip_screening = ctx["skip_screening"]
    content = ctx.get("content", b"")
    docx_parse_meta = ctx.get("docx_parse_meta", {})
    docx_parse_warnings = ctx.get("docx_parse_warnings", [])
    parsed_page_texts = ctx.get("parsed_page_texts", [])
    worker_dispatch_on = ctx["worker_dispatch_on"]
    worker_max_att = ctx["worker_max_att"]
    _abort_if_cancelled = ctx["_abort_if_cancelled"]
    _is_run_superseded = ctx["_is_run_superseded"]
    RAG_SERVICE_URL = _main().RAG_SERVICE_URL
    RAG_HTTP_TIMEOUT_SECONDS = _main().RAG_HTTP_TIMEOUT_SECONDS

    # ─── BƯỚC 4: Phân đoạn ngữ nghĩa -> Lưu DB -> RAG ChromaDB ──────────────
    _main().cache.set_upload_progress(document_id, progress=65, status="extracting", stage="chunking", total_pages=len(pages), run_id=eff_run_id)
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

    _main().cache.set_upload_progress(document_id, progress=75, status="embedding", stage="saving_metadata", total_pages=len(pages), run_id=eff_run_id)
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
            _main().cache.set_upload_progress(document_id, progress=75, status="embedding", stage="indexing_vectors", total_pages=len(pages), chapters_count=len(chapters_metadata), run_id=eff_run_id)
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
    _main().cache.set_upload_progress(document_id, progress=85, status="embedding", stage="indexing_vectors", total_pages=len(pages), chapters_count=len(chapters_metadata), run_id=eff_run_id)
    _update_doc_progress(document_id, progress=85, status="embedding", run_id=eff_run_id)

    headers = _rag_internal_headers(user_id)

    # Chia lô 180 chunks/request: 2-phase (upsert replace_existing=False rồi mới prune-except cuối cùng)
    rag_batch_size, rag_success, last_rag_error, total_chunks_cnt = 180, True, "", len(chunks)
    sanitized_payload = [
        {**c, "chapter": UniversalFontEngine.sanitize_control_chars(str(c["chapter"] or "")),
         "text": UniversalFontEngine.sanitize_control_chars(str(c["text"] or "")), "document_name": filename}
        for c in chunks
    ]
    for batch_start in range(0, total_chunks_cnt, rag_batch_size):
        batch_slice = sanitized_payload[batch_start:batch_start + rag_batch_size]
        batch_ok = False
        for attempt in range(1, 4):
            _abort_if_cancelled()
            try:
                with httpx.Client(timeout=RAG_HTTP_TIMEOUT_SECONDS) as client:
                    res = client.post(
                        f"{RAG_SERVICE_URL}/index-chunks", headers=headers,
                        json={"document_id": document_id, "chunks": batch_slice, "chunk_offset": batch_start, "replace_existing": False},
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
        _main().cache.set_upload_progress(document_id, progress=pct_now, status="embedding", stage="indexing_vectors", total_pages=len(pages), chapters_count=len(chapters_metadata), run_id=eff_run_id)
        _update_doc_progress(document_id, progress=pct_now, status="embedding", run_id=eff_run_id)

    if rag_success:
        try:
            with httpx.Client(timeout=60.0) as client:
                client.post(f"{RAG_SERVICE_URL}/vectors/document/{document_id}/prune-except", headers=headers, json={"keep_ids": [c["chunk_id"] for c in sanitized_payload]})
        except Exception as pe:
            logger.warning(f"[DocumentService] Post-index prune warning for {document_id}: {pe}")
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
            _main().cache.set_upload_progress(document_id, progress=100, status="ready", stage="completed", total_pages=len(pages), chapters_count=len(chapters_metadata), run_id=eff_run_id)
    else:
        _mark_doc_error(document_id, last_rag_error, stage="rag_error", run_id=eff_run_id)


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
    """Single-stream document processing pipeline + Async Worker Upgrade."""
    m = _main()
    eff_run_id = run_id or m.cache.get_active_run_id(document_id)
    storage_file = Path(file_path)
    if not storage_file.exists():
        _mark_doc_error(document_id, "Tệp tài liệu vật lý không tồn tại trên máy chủ.", stage="file_missing", run_id=eff_run_id)
        return

    policy = resolve_pipeline_policy(max_ocr_pages, max_ocr_seconds, skip_ai_metadata)
    _is_run_superseded, _cleanup_extracted_images, _abort_if_cancelled, _quarantine_failed_doc = build_pipeline_callbacks(
        document_id=document_id,
        storage_file=storage_file,
        filename=filename,
        user_id=user_id,
        user_email=user_email,
        user_role=user_role,
        eff_run_id=eff_run_id,
        cancel_check=cancel_check,
    )

    ctx: Dict[str, Any] = {
        **policy,
        "document_id": document_id,
        "file_path": file_path,
        "storage_file": storage_file,
        "filename": filename,
        "ext": ext,
        "user_id": user_id,
        "user_email": user_email,
        "user_role": user_role,
        "force_ai_vision": force_ai_vision,
        "skip_ai_metadata": skip_ai_metadata,
        "skip_screening": skip_screening,
        "scan_language": scan_language,
        "active_scan_lang": (scan_language or "auto").strip().lower(),
        "is_heavy_ocr_lane": bool(use_ocr_lane),
        "screen_meta_ready": False,
        "visual_pre_meta": None,
        "visual_pre_lang": None,
        "skip_visual_confirm": skip_visual_confirm,
        "skip_dup_check": skip_dup_check,
        "eff_run_id": eff_run_id,
        "preserve_active_version": preserve_active_version,
        "reused_content": b"",
        "cancel_check": cancel_check,
        "_is_run_superseded": _is_run_superseded,
        "_cleanup_extracted_images": _cleanup_extracted_images,
        "_abort_if_cancelled": _abort_if_cancelled,
        "_quarantine_failed_doc": _quarantine_failed_doc,
    }

    if not run_step1_and_visual_gate(ctx):
        return

    is_heavy_ocr_lane = bool(ctx["is_heavy_ocr_lane"])
    active_sem = m.ocr_pipeline_semaphore if is_heavy_ocr_lane else m.pipeline_semaphore
    m.cache.set_upload_progress(
        document_id,
        progress=20,
        status="extracting",
        stage="queued_ocr_lane" if is_heavy_ocr_lane else "queued_pipeline",
        run_id=eff_run_id,
    )
    active_sem.acquire()
    if is_heavy_ocr_lane:
        with m._ocr_active_counter_lock:
            m._ocr_jobs_in_flight += 1
    try:
        if not run_step2_and_step3(ctx):
            return
        run_step4_chunk_and_index(ctx)
    except DocumentProcessingCancelled:
        logger.info(f"[DocumentService] Pipeline stopped cleanly on cancel request: {document_id}")
        return
    finally:
        if is_heavy_ocr_lane:
            with m._ocr_active_counter_lock:
                m._ocr_jobs_in_flight = max(0, m._ocr_jobs_in_flight - 1)
        active_sem.release()
        try:
            active_now = m.cache.get_active_run_id(document_id) if eff_run_id else None
            if not eff_run_id or not active_now or active_now == eff_run_id:
                m.cache.clear_cancel_flag(document_id)
        except Exception:
            pass
        gc.collect()
