# -*- coding: utf-8 -*-
"""
Đợt C2 — Router `POST /documents/{id}/resolve-similar` cho trạng thái `awaiting_lineage_confirm`.
Các helper dùng chung đã được tách gọn sang `lineage_helpers.py` và re-export lại tại đây.
"""

from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

try:
    from ..auth import get_optional_user_info
    from ..database import get_db
    from ..models import DocumentDB
    from .lineage_helpers import (
        EXCLUDED_QUOTA_STATUSES,
        PENDING_SIBLING_STATUSES,
        STAFF_ROLES,
        _try_backfill_fingerprint,
        count_distinct_user_lineages,
        find_best_similar_document,
        group_documents_by_lineage,
        parse_similar_meta,
        promote_healthy_sibling,
        resolve_scope_user_ids,
    )
except ImportError:
    from auth import get_optional_user_info
    from database import get_db
    from models import DocumentDB
    from routers.lineage_helpers import (
        EXCLUDED_QUOTA_STATUSES,
        PENDING_SIBLING_STATUSES,
        STAFF_ROLES,
        _try_backfill_fingerprint,
        count_distinct_user_lineages,
        find_best_similar_document,
        group_documents_by_lineage,
        parse_similar_meta,
        promote_healthy_sibling,
        resolve_scope_user_ids,
    )

__all__ = [
    "EXCLUDED_QUOTA_STATUSES",
    "PENDING_SIBLING_STATUSES",
    "STAFF_ROLES",
    "ResolveSimilarRequest",
    "_try_backfill_fingerprint",
    "bind_handlers",
    "count_distinct_user_lineages",
    "find_best_similar_document",
    "group_documents_by_lineage",
    "parse_similar_meta",
    "promote_healthy_sibling",
    "resolve_scope_user_ids",
    "resolve_similar_document",
    "router",
]

logger = logging.getLogger("quizgen.lineage_dedup")
router = APIRouter()

_BOUND: Dict[str, Any] = {}


def bind_handlers(
    *,
    ocr_confirm_lock: threading.Lock,
    auth_db_path: str,
    assert_write_permission: Callable[..., str],
    assign_new_run_id: Callable[..., str],
    process_document_pipeline: Callable[..., Any],
    cache_client: Any,
    storage_dir: Path,
    extracted_images_dir: Path,
    quarantine_dir: Path,
    parse_ocr_meta: Callable[[Any], Optional[Dict[str, Any]]],
) -> None:
    _BOUND.update({
        "lock": ocr_confirm_lock,
        "auth_db_path": auth_db_path,
        "assert_write": assert_write_permission,
        "assign_run_id": assign_new_run_id,
        "pipeline": process_document_pipeline,
        "cache": cache_client,
        "storage_dir": storage_dir,
        "extracted_images_dir": extracted_images_dir,
        "quarantine_dir": quarantine_dir,
        "parse_ocr_meta": parse_ocr_meta,
    })


class ResolveSimilarRequest(BaseModel):
    action: Literal["attach_lineage", "keep_independent", "discard_use_existing"] = Field(...)
    version_note: Optional[str] = None


@router.post(
    "/{document_id}/resolve-similar",
    tags=["quanta_tool"],
    description="Giải quyết tài liệu đang tạm dừng do nội dung gần giống: ghép vào Đời sách, lưu độc lập hoặc hủy dùng bản cũ.",
)
@router.post("/documents/{document_id}/resolve-similar")
def resolve_similar_document(
    document_id: str,
    payload: ResolveSimilarRequest,
    background_tasks: BackgroundTasks,
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    lock = _BOUND["lock"]
    assert_write = _BOUND["assert_write"]
    assign_run_id = _BOUND["assign_run_id"]
    pipeline_fn = _BOUND["pipeline"]
    cache = _BOUND["cache"]
    auth_db_path = _BOUND["auth_db_path"]

    with lock:
        doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài liệu.")

        caller_uid = assert_write(doc, user_info, action_label="xác nhận trùng lặp cho")
        caller_role = str((user_info or {}).get("role") or "lecturer").strip().lower()
        caller_email = str((user_info or {}).get("email") or "").strip().lower() or None

        if doc.status != "awaiting_lineage_confirm":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Tài liệu không ở trạng thái chờ xác nhận trùng lặp (hiện tại: '{doc.status}').",
            )

        sim_meta = parse_similar_meta(getattr(doc, "similar_meta_json", None)) or {}
        matched_doc_id = str(sim_meta.get("matchedDocId") or "").strip()
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

        if payload.action == "discard_use_existing":
            phys_paths = {getattr(doc, "file_path", None), getattr(doc, "quarantine_path", None)}
            for p_str in phys_paths:
                if p_str and os.path.exists(p_str):
                    try:
                        os.remove(p_str)
                    except Exception as exc:
                        logger.warning("[LineageDedup] Failed to delete temp file %s: %s", p_str, exc)
            for folder in (_BOUND["extracted_images_dir"], _BOUND["storage_dir"], _BOUND["quarantine_dir"]):
                try:
                    if folder.exists():
                        for f_item in folder.glob(f"{document_id}_*"):
                            if f_item.is_file():
                                f_item.unlink()
                except Exception as exc:
                    logger.warning("[LineageDedup] Cleanup glob warning in %s for %s: %s", folder, document_id, exc)
            try:
                cache.set_cancel_flag(document_id)
                cache.clear_document_cache(document_id)
            except Exception as exc:
                logger.warning("[LineageDedup] Cache clear warning for %s: %s", document_id, exc)
            db.delete(doc)
            db.commit()
            return {
                "ok": True,
                "status": "discarded",
                "action": "discard_use_existing",
                "documentId": document_id,
                "existingDocId": matched_doc_id,
                "message": "Đã hủy tệp tải lên trùng lặp và chuyển sang giáo trình đã có.",
            }

        storage_path = Path(str(doc.file_path or ""))
        if not storage_path.exists():
            doc.status = "error"
            doc.error_message = "Không tìm thấy tệp gốc để tiếp tục xử lý (có thể đã hết hạn chờ 24 giờ)."
            doc.updated_at = now_utc
            db.commit()
            raise HTTPException(status_code=404, detail=doc.error_message)

        clean_note = (payload.version_note or "").strip()[:300] or None
        if payload.action == "attach_lineage":
            if not matched_doc_id:
                raise HTTPException(status_code=400, detail="Thiếu thông tin giáo trình gốc để ghép vào Đời sách.")
            matched_doc = db.execute(select(DocumentDB).filter_by(id=matched_doc_id)).scalar_one_or_none()
            if not matched_doc:
                raise HTTPException(status_code=404, detail="Giáo trình gốc không còn tồn tại để ghép Đời sách.")

            scope_uids = set(resolve_scope_user_ids(caller_uid, caller_email, caller_role, auth_db_path))
            is_staff = caller_role in STAFF_ROLES
            if not is_staff and matched_doc.user_id not in scope_uids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Bạn chỉ có thể ghép phiên bản mới vào Đời sách do chính bạn sở hữu.",
                )

            eff_lineage = getattr(matched_doc, "lineage_id", None) or matched_doc.id
            if not getattr(matched_doc, "lineage_id", None):
                matched_doc.lineage_id = eff_lineage
            siblings = (
                db.query(DocumentDB)
                .filter(or_(DocumentDB.lineage_id == eff_lineage, DocumentDB.id == eff_lineage))
                .all()
            )
            max_ver = max([int(getattr(s, "version_number", 1) or 1) for s in siblings] + [1])
            doc.lineage_id = eff_lineage
            doc.version_number = max_ver + 1
            doc.is_active_version = 0
            doc.is_shared = 0
            doc.sharing_scope = "private"
            if clean_note:
                doc.version_note = clean_note
        else:
            # keep_independent
            doc.lineage_id = doc.id
            doc.version_number = 1
            doc.is_active_version = 1
            if clean_note:
                doc.version_note = clean_note

        doc.similar_meta_json = None
        doc.status = "extracting"
        doc.progress = 55
        doc.error_message = None
        doc.updated_at = now_utc
        new_run_id = assign_run_id(doc.id, db=db)
        db.commit()

        ext = Path(doc.name or str(storage_path)).suffix.lower().lstrip(".") or "pdf"
        cache.clear_cancel_flag(doc.id)
        cache.set_upload_progress(doc.id, progress=55, status="extracting", stage="resuming_after_similar_confirm", run_id=new_run_id)
        background_tasks.add_task(
            pipeline_fn,
            doc.id,
            str(storage_path),
            doc.name,
            ext,
            doc.user_id,
            scan_language=getattr(doc, "scan_language", "auto") or "auto",
            user_role=caller_role or "lecturer",
            user_email=caller_email,
            skip_visual_confirm=True,
            skip_dup_check=True,
            run_id=new_run_id,
        )
        return {
            "ok": True,
            "status": "extracting",
            "action": payload.action,
            "documentId": doc.id,
            "lineageId": doc.lineage_id,
            "versionNumber": int(doc.version_number or 1),
            "existingDocId": matched_doc_id or None,
            "message": (
                f"Đang tiếp tục xử lý và thêm làm phiên bản v{int(doc.version_number or 1)} vào Đời sách."
                if payload.action == "attach_lineage"
                else "Đang tiếp tục xử lý và lưu thành giáo trình mới độc lập."
            ),
        }
