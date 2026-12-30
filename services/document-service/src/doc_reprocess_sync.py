# -*- coding: utf-8 -*-
"""Synchronous single-document font healing and RAG reprocess helper."""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath
from typing import Any, Callable, Dict, List, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .batch_reprocess import get_document_reprocess_lock
from .bundle_builder import build_and_save_worker_bundle
from .chunker import TextChunker
from .database import SessionLocal
from .doc_common import _rag_internal_headers
from .doc_progress_helpers import _assign_new_run_id, _mark_doc_error, _update_doc_progress
from .font_engine import UniversalFontEngine
from .models import DocumentChapterDB, DocumentChunkDB, DocumentDB, WorkerUpgradeJobDB
from .parser import DocumentParser, DocumentProcessingCancelled
from .visual_scan_gate import MAX_OCR_REQUIRED_PAGES

logger = logging.getLogger("document-service")


def _main():
    return sys.modules[f"{__package__}.main"]


def _resolve_doc_physical_path(doc: DocumentDB) -> Optional[str]:
    candidates: List[Path] = []
    if doc.file_path:
        p = Path(doc.file_path)
        candidates.append(p)
        candidates.append(_main().STORAGE_DIR / PureWindowsPath(doc.file_path).name)
        candidates.append(_main().STORAGE_DIR / p.name)
    candidates.extend(_main().STORAGE_DIR.glob(f"{doc.id}_*"))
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
            _main().cache.clear_cancel_flag(doc_id)
            _main().cache.set_active_run_id(doc_id, eff_run_id)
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
            return _main().cache.is_run_stale_or_cancelled(doc_id, eff_run_id)

        mod_pol = _main().get_moderation_policy()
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
            _main().cache.set_upload_progress(doc_id, progress=45, status="embedding", stage="chunk_text_cleanup", run_id=eff_run_id)
            _update_doc_progress(doc_id, progress=45, status="embedding", run_id=eff_run_id)
            rag_payload_chunks = []
            page_text_groups: Dict[int, List[str]] = {}
            page_img_groups: Dict[int, List[Dict[str, Any]]] = {}
            for c in old_chunks:
                cleaned = _main().DocumentParser._clean_text(c.text_snippet or "")
                c.text_snippet = cleaned
                c.char_count = len(cleaned)
                c.chapter = _main().DocumentParser._clean_text(c.chapter or "")
                pno = int(c.page_number or 1)
                rag_payload_chunks.append({
                    "chunk_id": c.id,
                    "page_number": c.page_number,
                    "chapter": c.chapter,
                    "char_count": c.char_count,
                    "text": cleaned,
                    "document_name": doc.name or "Giáo trình",
                })
                page_text_groups.setdefault(pno, []).append(cleaned)
                if getattr(c, "images_json", None):
                    try:
                        parsed_ims = json.loads(c.images_json)
                        if isinstance(parsed_ims, list):
                            page_img_groups.setdefault(pno, []).extend(im for im in parsed_ims if isinstance(im, dict))
                    except Exception:
                        pass
            after_eval_fast = VietnameseLexicalScorer.assess_text("\n".join(c["text"] for c in rag_payload_chunks))
            db.commit()

            if _eff_cancel():
                raise DocumentProcessingCancelled("Đã dừng xử lý lại theo yêu cầu")
            _main().cache.set_upload_progress(doc_id, progress=85, status="embedding", stage="indexing_vectors", run_id=eff_run_id)
            _update_doc_progress(doc_id, progress=85, status="embedding", run_id=eff_run_id)
            headers = _rag_internal_headers(doc.user_id or "system")
            try:
                with httpx.Client(timeout=_main().RAG_HTTP_TIMEOUT_SECONDS) as client:
                    for b_start in range(0, len(rag_payload_chunks), 180):
                        if _eff_cancel():
                            raise DocumentProcessingCancelled("Đã dừng xử lý lại theo yêu cầu")
                        resp = client.post(
                            f"{_main().RAG_SERVICE_URL}/index-chunks",
                            headers=headers,
                            json={
                                "document_id": doc_id,
                                "chunks": rag_payload_chunks[b_start:b_start + 180],
                                "chunk_offset": b_start,
                                "replace_existing": False,
                            },
                        )
                        if resp.status_code != 200:
                            raise RuntimeError(f"RAG Service phản hồi lỗi ({resp.status_code}): {resp.text[:250]}")
                    client.post(
                        f"{_main().RAG_SERVICE_URL}/vectors/document/{doc_id}/prune-except",
                        headers=headers,
                        json={"keep_ids": [c["chunk_id"] for c in rag_payload_chunks]},
                    )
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
                    def _dedup_page_imgs(raw_ims: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
                        seen: set = set()
                        out_ims: List[Dict[str, Any]] = []
                        for im in raw_ims:
                            key = str(im.get("sha256") or im.get("id") or im.get("url") or "")
                            if key and key in seen:
                                continue
                            if key:
                                seen.add(key)
                            out_ims.append(im)
                        return out_ims

                    parsed_pages_recon = [
                        {"page_number": pno, "text": "\n".join(txts), "images": _dedup_page_imgs(page_img_groups.get(pno, []))}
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
                _main().cache.set_upload_progress(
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
            _main().process_document_pipeline(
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
