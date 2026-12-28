# -*- coding: utf-8 -*-
"""Pipeline Step 1 & 2A: fast pre-OCR gate, visual scan confirmation, and NSFW image screening."""

from __future__ import annotations

import json
import logging
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from sqlalchemy import select

from .abuse_guard import EXEMPT_ROLES
from .database import SessionLocal
from .doc_progress_helpers import _mark_doc_error, _update_doc_progress
from .models import DocumentDB
from .nsfw_guard import screen_embedded_images_safety
from .parser import DocumentProcessingCancelled
from .policy_config import get_tier_policy
from .storage_helpers import _format_file_size
from .visual_scan_gate import (
    estimate_ocr_duration,
    extract_docx_media_profile,
    inspect_pdf_ocr_and_visual_profile,
    screen_visual_document_with_gemini,
)

logger = logging.getLogger("document-service")


def _main():
    return sys.modules[f"{__package__}.main"]


def run_step1_and_visual_gate(ctx: Dict[str, Any]) -> bool:
    """Return True to continue pipeline, False if stopped/paused/quarantined."""
    document_id = ctx["document_id"]
    storage_file = ctx["storage_file"]
    filename = ctx["filename"]
    ext = ctx["ext"]
    user_id = ctx["user_id"]
    user_email = ctx["user_email"]
    user_role = ctx["user_role"]
    eff_run_id = ctx["eff_run_id"]
    skip_screening = ctx["skip_screening"]
    skip_visual_confirm = ctx["skip_visual_confirm"]
    force_ai_vision = ctx["force_ai_vision"]
    scan_language = ctx["scan_language"]
    active_scan_lang = ctx["active_scan_lang"]
    is_heavy_ocr_lane = ctx["is_heavy_ocr_lane"]
    screen_meta_ready = ctx["screen_meta_ready"]
    visual_pre_meta = ctx["visual_pre_meta"]
    visual_pre_lang = ctx["visual_pre_lang"]
    eff_max_ocr_pages = ctx["eff_max_ocr_pages"]
    eff_confirm_th = ctx["eff_confirm_th"]
    eff_max_ocr_seconds = ctx["eff_max_ocr_seconds"]
    nsfw_enabled = ctx["nsfw_enabled"]
    eff_skip_ai_screening = ctx["eff_skip_ai_screening"]
    _abort_if_cancelled = ctx["_abort_if_cancelled"]
    _quarantine_failed_doc = ctx["_quarantine_failed_doc"]
    _is_run_superseded = ctx["_is_run_superseded"]
    _cleanup_extracted_images = ctx["_cleanup_extracted_images"]
    mod_pol_init = ctx["mod_pol_init"]
    reused_content = b""

    reused_content: bytes = b""

    # ─── BƯỚC 1 & 2A: Tiền lọc nhanh + Quét mật độ ảnh 100% trang & Hỏi xác nhận OCR ─
    if not skip_screening and not skip_visual_confirm:
        _main().cache.set_upload_progress(document_id, progress=16, status="screening", stage="fast_pre_ocr_gate", run_id=eff_run_id)
        raw_bytes_pre = b""
        try:
            _abort_if_cancelled()
            raw_bytes_pre = storage_file.read_bytes()
            fast_res = _main().screen_fast_pre_ocr_gate(raw_bytes_pre, ext=ext, filename=filename)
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
                    _main().cache.set_upload_progress(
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
                        nsfw_img_res = _main().screen_embedded_images_safety(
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

                    with _main()._ocr_active_counter_lock:
                        q_ahead = _main()._ocr_jobs_in_flight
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
                    _main().cache.set_upload_progress(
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
                                nsfw_img_res = _main().screen_embedded_images_safety(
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
                            with _main()._ocr_active_counter_lock:
                                q_ahead = _main()._ocr_jobs_in_flight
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
                            _main().cache.set_upload_progress(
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
                nsfw_img_res = _main().screen_embedded_images_safety(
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
            nsfw_img_res = _main().screen_embedded_images_safety(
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


    ctx["reused_content"] = reused_content
    ctx["active_scan_lang"] = active_scan_lang
    ctx["is_heavy_ocr_lane"] = is_heavy_ocr_lane
    ctx["screen_meta_ready"] = screen_meta_ready
    ctx["visual_pre_meta"] = visual_pre_meta
    ctx["visual_pre_lang"] = visual_pre_lang
    return True
