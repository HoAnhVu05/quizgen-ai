# -*- coding: utf-8 -*-
"""Run ID allocation, upload progress persistence, OCR meta, and worker job serializers."""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import SessionLocal
from .models import DocumentChunkDB, DocumentDB, WorkerUpgradeJobDB

logger = logging.getLogger("document-service")


def _main():
    return sys.modules[f"{__package__}.main"]


def _assign_new_run_id(document_id: str, db: Optional[Session] = None) -> str:
    """Cấp phát run_id mới bất biến để chặn triệt để luồng cũ ghi đè sau khi Dừng -> Quét lại."""
    run_id = uuid4().hex[:12]
    _main().cache.clear_cancel_flag(document_id)
    _main().cache.set_active_run_id(document_id, run_id)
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
        active_r = _main().cache.get_active_run_id(document_id)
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
                            _main().cache.set_upload_progress(document_id, progress=0, status="error", stage="empty_chunks", run_id=run_id)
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
        active_r = _main().cache.get_active_run_id(document_id)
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
    _main().cache.set_upload_progress(document_id, progress=0, status="error", stage=stage, run_id=run_id)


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
    m = _main()
    now_m = time.monotonic()
    if (now_m - m._last_lazy_ttl_cleanup_ts) < 1800.0:
        return
    m._last_lazy_ttl_cleanup_ts = now_m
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
