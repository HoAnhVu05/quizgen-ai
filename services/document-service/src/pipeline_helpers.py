# -*- coding: utf-8 -*-
"""Pipeline cancellation, cleanup, and quarantine helpers for document-service."""

from __future__ import annotations

import logging
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from sqlalchemy import select

from .abuse_guard import record_violation_and_enforce
from .database import SessionLocal
from .models import DocumentDB
from .parser import DocumentProcessingCancelled
from .visual_scan_gate import CONFIRM_OCR_THRESHOLD_PAGES, MAX_OCR_REQUIRED_PAGES

logger = logging.getLogger("document-service")


def _main():
    return sys.modules[f"{__package__}.main"]


def build_pipeline_callbacks(
    document_id: str,
    storage_file: Path,
    filename: str,
    user_id: str,
    user_email: Optional[str],
    user_role: str,
    eff_run_id: Optional[str],
    cancel_check: Optional[Callable[[], bool]],
):
    def _is_run_superseded() -> bool:
        if eff_run_id:
            active_now = _main().cache.get_active_run_id(document_id)
            if active_now and active_now != eff_run_id:
                return True
        return False

    def _cleanup_extracted_images() -> None:
        try:
            if _main().EXTRACTED_IMAGES_DIR.exists():
                for img_f in _main().EXTRACTED_IMAGES_DIR.glob(f"{document_id}_*"):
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
        is_cancelled = bool(cancel_check()) if cancel_check else _main().cache.is_cancel_requested(document_id)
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
            _main().cache.clear_document_cache(document_id)
        except Exception:
            pass
        raise DocumentProcessingCancelled("Đã dừng xử lý theo yêu cầu")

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

            q_dest = _main().QUARANTINE_DIR / f"{document_id}_{Path(filename).name}"
            try:
                _main().QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
                if storage_file.exists() and storage_file.resolve() != q_dest.resolve():
                    shutil.move(str(storage_file), str(q_dest))
            except Exception:
                q_dest = storage_file

            warning_suffix = ""
            if not skip_strike:
                enf = record_violation_and_enforce(
                    db=db_q,
                    cache_client=_main().cache,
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
                try:
                    import json as _json
                    from .moderation_evidence import build_moderation_evidence
                    ev_payload = res_obj.get("moderation_evidence") or build_moderation_evidence({}, res_obj)
                    q_doc.moderation_evidence_json = _json.dumps(ev_payload, ensure_ascii=False)
                except Exception as ev_err:
                    logger.debug(f"[PreScreener] Evidence JSON serialize skipped for {document_id}: {ev_err}")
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

        _main().cache.set_upload_progress(document_id, progress=0, status="quarantined", stage="quarantined", run_id=eff_run_id)

    return _is_run_superseded, _cleanup_extracted_images, _abort_if_cancelled, _quarantine_failed_doc


def resolve_pipeline_policy(
    max_ocr_pages: Optional[int],
    max_ocr_seconds: Optional[float],
    skip_ai_metadata: bool,
) -> Dict[str, Any]:
    mod_pol_init = _main().get_moderation_policy()
    return {
        "mod_pol_init": mod_pol_init,
        "eff_max_ocr_pages": int(
            max_ocr_pages if max_ocr_pages is not None else mod_pol_init.get("max_ocr_pages_per_doc", MAX_OCR_REQUIRED_PAGES)
        ),
        "eff_confirm_th": int(mod_pol_init.get("confirm_ocr_threshold_pages", CONFIRM_OCR_THRESHOLD_PAGES)),
        "eff_max_ocr_seconds": float(
            max_ocr_seconds if max_ocr_seconds is not None else mod_pol_init.get("ocr_max_seconds_per_doc", 1800)
        ),
        "nsfw_enabled": bool(mod_pol_init.get("nsfw_guard_enabled", True)),
        "ai_mod_enabled": bool(mod_pol_init.get("ai_moderation_enabled", True)),
        "eff_skip_ai_screening": bool(skip_ai_metadata) or (not bool(mod_pol_init.get("ai_moderation_enabled", True))),
        "worker_dispatch_on": bool(mod_pol_init.get("worker_dispatch_enabled", True)),
        "worker_max_att": int(mod_pol_init.get("worker_max_attempts", 3)) if bool(mod_pol_init.get("worker_auto_retry_on_fail", True)) else 1,
    }
