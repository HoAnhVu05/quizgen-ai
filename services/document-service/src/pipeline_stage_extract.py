# -*- coding: utf-8 -*-
"""Pipeline Step 2 & 3: text/OCR extraction, duplicate fingerprint check, ONNX/AI moderation."""

from __future__ import annotations

import json
import logging
import shutil
import time
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import select

from .abuse_guard import EXEMPT_ROLES
from .database import SessionLocal
from .doc_progress_helpers import _mark_doc_error, _update_doc_progress
from .metadata_extractor import _heuristic_extract_metadata, extract_textbook_metadata_with_ai, is_valid_university
from .models import BlockedDocumentHashDB, DocumentDB
from .parser import DocumentProcessingCancelled
from .pre_screener import screen_document_stratified
from .storage_helpers import AUTH_DB_PATH
from .text_fingerprint import build_text_fingerprint, is_similar_text

logger = logging.getLogger("document-service")


def _main():
    return sys.modules[f"{__package__}.main"]


def run_step2_and_step3(ctx: Dict[str, Any]) -> bool:
    """Return True to continue to Step 4 chunking/indexing, False if pipeline exited early."""
    document_id = ctx["document_id"]
    storage_file = ctx["storage_file"]
    filename = ctx["filename"]
    ext = ctx["ext"]
    user_id = ctx["user_id"]
    user_email = ctx["user_email"]
    user_role = ctx["user_role"]
    eff_run_id = ctx["eff_run_id"]
    skip_screening = ctx["skip_screening"]
    skip_dup_check = ctx["skip_dup_check"]
    skip_ai_metadata = ctx["skip_ai_metadata"]
    force_ai_vision = ctx["force_ai_vision"]
    active_scan_lang = ctx["active_scan_lang"]
    is_heavy_ocr_lane = ctx["is_heavy_ocr_lane"]
    screen_meta_ready = ctx["screen_meta_ready"]
    visual_pre_meta = ctx["visual_pre_meta"]
    eff_max_ocr_pages = ctx["eff_max_ocr_pages"]
    eff_max_ocr_seconds = ctx["eff_max_ocr_seconds"]
    eff_skip_ai_screening = ctx["eff_skip_ai_screening"]
    mod_pol_init = ctx["mod_pol_init"]
    reused_content = ctx["reused_content"]
    _abort_if_cancelled = ctx["_abort_if_cancelled"]
    _quarantine_failed_doc = ctx["_quarantine_failed_doc"]
    _is_run_superseded = ctx["_is_run_superseded"]
    _cleanup_extracted_images = ctx["_cleanup_extracted_images"]
    cancel_check = ctx["cancel_check"]
    screening_semaphore = _main().screening_semaphore
    pages: List[Dict[str, Any]] = []
    text_fp: Dict[str, Any] = {}

    _abort_if_cancelled()
    try:
        content = reused_content if reused_content else storage_file.read_bytes()
    except Exception as e:
        _mark_doc_error(document_id, f"Không thể đọc tệp vật lý: {str(e)}", stage="file_read_error", run_id=eff_run_id)
        return
    finally:
        reused_content = b""

    _main().cache.set_upload_progress(document_id, progress=25, status="extracting", stage="parsing_file", run_id=eff_run_id)
    _update_doc_progress(document_id, progress=25, status="extracting", run_id=eff_run_id)
    last_db_write = [time.monotonic()]
    high_water = [25]

    def _parse_progress(pct: int, stage: str) -> None:
        safe_pct = max(high_water[0], min(48, int(pct)))
        high_water[0] = safe_pct
        _main().cache.set_upload_progress(document_id, progress=safe_pct, status="extracting", stage=stage, run_id=eff_run_id)
        now_m = time.monotonic()
        if (now_m - last_db_write[0]) >= 3.0 or safe_pct >= 48:
            last_db_write[0] = now_m
            _update_doc_progress(document_id, progress=safe_pct, status="extracting", run_id=eff_run_id)

    docx_parse_warnings: List[str] = []
    docx_parse_meta: Dict[str, Any] = {}
    try:
        if ext == "pdf":
            pages = _main().DocumentParser.parse_pdf(
                content,
                extract_images_dir=_main().EXTRACTED_IMAGES_DIR,
                document_id=document_id,
                force_ai_vision=force_ai_vision,
                progress_cb=_parse_progress,
                cancel_check=cancel_check,
                scan_language=active_scan_lang,
                max_ocr_pages=eff_max_ocr_pages,
                max_ocr_seconds=eff_max_ocr_seconds,
            )
        elif ext == "txt":
            pages = _main().DocumentParser.parse_txt(content)
        else:
            pages = _main().DocumentParser.parse_docx(
                content,
                extract_images_dir=_main().EXTRACTED_IMAGES_DIR,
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
        _main().cache.set_upload_progress(document_id, progress=52, status="screening", stage="screening_safety_academic", run_id=eff_run_id)
        _update_doc_progress(document_id, progress=52, status="screening", total_pages=len(pages), run_id=eff_run_id)

        # Đối chiếu SimHash/Shingle với: (1) danh sách tệp vi phạm bị chặn vĩnh viễn & (2) Kho sách sạch (chống Word xuất PDF trùng nội dung)
        blocked_sim_hit = None
        clean_dup_hit = None
        try:
            if text_fp.get("simhash") and text_fp.get("shingles"):
                mod_pol = _main().get_moderation_policy()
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
            _main().cache.set_upload_progress(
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
                from .moderation_evidence import build_moderation_evidence
                existing_ev = screen_res.get("moderation_evidence") if isinstance(screen_res.get("moderation_evidence"), dict) else {}
                rebuilt = build_moderation_evidence({}, screen_res, blocked_sim_hit=blocked_sim_hit)
                rebuilt["items"].extend(existing_ev.get("items") or [])
                screen_res["moderation_evidence"] = rebuilt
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


    ctx["reused_content"] = reused_content
    ctx["pages"] = pages
    ctx["text_fp"] = text_fp
    ctx["active_scan_lang"] = active_scan_lang
    ctx["content"] = content
    ctx["docx_parse_warnings"] = docx_parse_warnings
    ctx["docx_parse_meta"] = docx_parse_meta
    ctx["parsed_page_texts"] = parsed_page_texts
    return True
