# -*- coding: utf-8 -*-
"""
Library Textbook User Report & Admin Moderation Resolution Router.
Cho phép giảng viên/người dùng bấm nút (!) báo cáo giáo trình bị lỗi font/công thức
hoặc lọt nội dung vi phạm trên Thư viện để Admin xem, thu hồi cách ly hoặc cho quét lại.
"""

from __future__ import annotations

import logging
import os
import shutil
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from uuid import uuid4

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

try:
    from ..auth import get_current_user_id, get_optional_user_info
    from ..bundle_builder import cleanup_worker_artifacts
    from ..cache import cache
    from ..database import get_db
    from ..models import (
        BlockedDocumentHashDB,
        DocumentChapterDB,
        DocumentChunkDB,
        DocumentDB,
        DocumentReportDB,
        WorkerUpgradeJobDB,
    )
    from ..policy_config import get_moderation_policy
    from ..storage_helpers import EXTRACTED_IMAGES_DIR, QUARANTINE_DIR, STORAGE_DIR
    from ..text_fingerprint import build_text_fingerprint
except ImportError:
    from auth import get_current_user_id, get_optional_user_info
    from bundle_builder import cleanup_worker_artifacts
    from cache import cache
    from database import get_db
    from models import (
        BlockedDocumentHashDB,
        DocumentChapterDB,
        DocumentChunkDB,
        DocumentDB,
        DocumentReportDB,
        WorkerUpgradeJobDB,
    )
    from policy_config import get_moderation_policy
    from storage_helpers import EXTRACTED_IMAGES_DIR, QUARANTINE_DIR, STORAGE_DIR
    from text_fingerprint import build_text_fingerprint

logger = logging.getLogger("document-service.reports")

router = APIRouter(tags=["Document Library Reports"])

RAG_SERVICE_URL = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/")
if "rag-service" in RAG_SERVICE_URL and not os.path.exists("/.dockerenv"):
    RAG_SERVICE_URL = "http://127.0.0.1:8003"


class CreateDocumentReportRequest(BaseModel):
    category: str = Field(default="font_or_math_error", max_length=60)
    reason: str = Field(..., min_length=5, max_length=1500)
    page_hint: Optional[str] = Field(default=None, max_length=80)
    pageHint: Optional[str] = Field(default=None, max_length=80)


class ResolveDocumentReportRequest(BaseModel):
    action: str = Field(..., pattern="^(quarantine_revoke|retry_ocr|dismiss)$")
    admin_note: Optional[str] = Field(default=None, max_length=1000)
    adminNote: Optional[str] = Field(default=None, max_length=1000)


def _require_staff(user_info: Optional[Dict[str, Any]], fallback_uid: str = "") -> Dict[str, Any]:
    role = str((user_info or {}).get("role") or "").strip().lower()
    uid = str((user_info or {}).get("user_id") or (user_info or {}).get("id") or fallback_uid or "").strip()
    if role not in ("admin", "head_of_department") and uid not in ("admin", "usr-adm-quizgen"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Quản trị viên hoặc Trưởng bộ môn mới có quyền xem và xử lý báo cáo giáo trình.",
        )
    return user_info or {"id": uid, "role": role or "admin", "email": "admin@quizgen.ai"}


def _serialize_report(r: DocumentReportDB, doc: Optional[DocumentDB] = None) -> Dict[str, Any]:
    return {
        "id": r.id,
        "documentId": r.document_id,
        "documentName": r.document_name or (doc.name if doc else "Giáo trình"),
        "reporterUserId": r.reporter_user_id,
        "reporterEmail": r.reporter_email,
        "reporterName": r.reporter_name,
        "category": r.category,
        "reason": r.reason,
        "pageHint": r.page_hint,
        "status": r.status,
        "adminNote": r.admin_note,
        "resolvedBy": r.resolved_by,
        "createdAt": r.created_at.isoformat() if r.created_at else None,
        "resolvedAt": r.resolved_at.isoformat() if r.resolved_at else None,
        "docStatus": doc.status if doc else "deleted",
        "docIsShared": bool(getattr(doc, "is_shared", 0)) if doc else False,
        "docHasFile": bool(doc and doc.file_path and os.path.exists(doc.file_path)),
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
                    logger.warning("[Reports] Cannot unlink image %s: %s", img_f, exc)
    except Exception as exc:
        logger.warning("[Reports] Extracted image cleanup warning for %s: %s", doc_id, exc)


def _promote_healthy_sibling(db: Session, doc: DocumentDB, now_utc: datetime) -> Optional[str]:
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
        healthy_sib.updated_at = now_utc
        return healthy_sib.id
    return None


def _resolve_existing_doc_file(doc: DocumentDB) -> Optional[Path]:
    candidates = []
    if getattr(doc, "file_path", None):
        candidates.append(Path(doc.file_path))
    candidates.extend(STORAGE_DIR.glob(f"{doc.id}_*"))
    for cand in candidates:
        if cand and cand.exists() and cand.is_file():
            return cand
    return None


def _wipe_rag_and_cache(doc_id: str, user_id: Optional[str] = None) -> None:
    try:
        cache.clear_document_cache(doc_id)
    except Exception as exc:
        logger.warning("[Reports] Cache cleanup warning for %s: %s", doc_id, exc)
    try:
        with httpx.Client(timeout=15.0) as client:
            client.delete(
                f"{RAG_SERVICE_URL}/vectors/document/{doc_id}",
                headers=_build_rag_headers(user_id),
            )
    except Exception as exc:
        logger.warning("[Reports] RAG cleanup warning for %s: %s", doc_id, exc)


@router.post("/{document_id}/report")
@router.post("/documents/{document_id}/report")
def report_library_document(
    document_id: str,
    payload: CreateDocumentReportRequest,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Báo cáo giáo trình bị lỗi font/công thức hoặc vi phạm nội dung từ Thư viện."""
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Không tìm thấy giáo trình để báo cáo.")

    uid = str((user_info or {}).get("user_id") or (user_info or {}).get("id") or user_id or "").strip()
    if not uid:
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập để gửi báo cáo giáo trình.")

    existing_open = (
        db.query(DocumentReportDB)
        .filter(
            DocumentReportDB.document_id == document_id,
            DocumentReportDB.reporter_user_id == uid,
            DocumentReportDB.status == "open",
        )
        .first()
    )
    if existing_open:
        raise HTTPException(
            status_code=409,
            detail="Bạn đã gửi báo cáo cho giáo trình này và Quản trị viên đang xem xét.",
        )

    clean_cat = (payload.category or "font_or_math_error").strip().lower()[:60]
    if clean_cat not in (
        "font_or_math_error",
        "inappropriate_18plus",
        "junk_non_academic",
        "wrong_metadata_duplicate",
        "other",
    ):
        clean_cat = "other"

    hint = (payload.pageHint if payload.pageHint is not None else payload.page_hint) or None
    if hint:
        hint = hint.strip()[:80] or None

    report_row = DocumentReportDB(
        id=f"rep-{uuid4().hex[:12]}",
        document_id=doc.id,
        document_name=doc.name,
        reporter_user_id=uid,
        reporter_email=str((user_info or {}).get("email") or "").strip() or None,
        reporter_name=str((user_info or {}).get("name") or (user_info or {}).get("full_name") or "").strip() or None,
        category=clean_cat,
        reason=payload.reason.strip(),
        page_hint=hint,
        status="open",
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db.add(report_row)
    db.commit()
    db.refresh(report_row)
    return {
        "status": "success",
        "message": "Đã gửi báo cáo giáo trình tới Quản trị viên để xem xét.",
        "report": _serialize_report(report_row, doc),
    }


@router.get("/reports")
@router.get("/documents/reports")
def list_document_reports(
    status_filter: Optional[str] = Query(default="all"),
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Danh sách báo cáo giáo trình từ người dùng dành cho Admin / Trưởng bộ môn."""
    _require_staff(user_info, fallback_uid=user_id)
    q = db.query(DocumentReportDB)
    clean_filter = (status_filter or "all").strip().lower()
    if clean_filter == "open":
        q = q.filter(DocumentReportDB.status == "open")
    elif clean_filter == "resolved":
        q = q.filter(DocumentReportDB.status != "open")

    rows = q.order_by(DocumentReportDB.created_at.desc()).limit(200).all()
    doc_ids = list({r.document_id for r in rows if r.document_id})
    docs_map: Dict[str, DocumentDB] = {}
    if doc_ids:
        for d in db.query(DocumentDB).filter(DocumentDB.id.in_(doc_ids)).all():
            docs_map[d.id] = d

    open_count = db.query(DocumentReportDB).filter(DocumentReportDB.status == "open").count()
    return {
        "status": "success",
        "openCount": open_count,
        "total": len(rows),
        "reports": [_serialize_report(r, docs_map.get(r.document_id)) for r in rows],
    }


@router.post("/reports/{report_id}/resolve")
@router.post("/documents/reports/{report_id}/resolve")
def resolve_document_report(
    report_id: str,
    payload: ResolveDocumentReportRequest,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Admin xử lý báo cáo: Thu hồi & cách ly, Hủy qua Worker/Quét lại, hoặc Bỏ qua báo cáo."""
    staff = _require_staff(user_info, fallback_uid=user_id)
    actor_label = str(staff.get("email") or staff.get("id") or "admin")

    report = db.execute(select(DocumentReportDB).filter_by(id=report_id)).scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Không tìm thấy báo cáo.")

    doc = db.execute(select(DocumentDB).filter_by(id=report.document_id)).scalar_one_or_none()
    note = (payload.adminNote if payload.adminNote is not None else payload.admin_note) or None
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    retry_ocr_launch: Optional[Dict[str, Any]] = None

    if payload.action == "quarantine_revoke":
        if doc:
            # Chặn & hủy mọi tiến trình đang chạy trước khi xóa chunks/vectors
            new_run_id = f"revoked-{uuid4().hex[:10]}"
            try:
                cache.set_cancel_flag(doc.id)
                cache.set_active_run_id(doc.id, new_run_id)
            except Exception as exc:
                logger.warning("[Reports] Cancel/run rotation warning for %s: %s", doc.id, exc)

            doc.active_run_id = new_run_id
            doc.is_shared = 0
            doc.sharing_scope = "private"
            doc.is_approved = 0
            doc.is_active_version = 0
            doc.status = "quarantined"
            doc.progress = 0
            doc.moderation_status = "quarantined"
            doc.moderation_category = report.category if report.category in ("inappropriate_18plus", "junk_non_academic") else "unrelated_junk"
            doc.moderation_reason = f"Thu hồi từ báo cáo người dùng ({report.category}): {report.reason[:300]}"
            doc.admin_review_note = note or doc.moderation_reason
            doc.error_message = doc.moderation_reason
            doc.reviewed_by = actor_label
            doc.reviewed_at = now_utc
            doc.worker_status = "revoked"
            doc.updated_at = now_utc

            _promote_healthy_sibling(db, doc, now_utc)

            # Ghi nhận dấu vân tay tệp/văn bản nếu vi phạm 18+ hoặc tài liệu rác trước khi xóa chunks
            if report.category in ("inappropriate_18plus", "junk_non_academic"):
                simhash_val = getattr(doc, "text_simhash", None)
                shingles_val = getattr(doc, "text_shingles", None)
                if not simhash_val:
                    try:
                        chunk_rows = (
                            db.query(DocumentChunkDB.text_snippet)
                            .filter_by(document_id=doc.id)
                            .order_by(DocumentChunkDB.page_number)
                            .limit(120)
                            .all()
                        )
                        joined_txt = "\n".join(str(r[0] or "") for r in chunk_rows if r and r[0])
                        if len(joined_txt.strip()) >= 40:
                            fp = build_text_fingerprint(joined_txt)
                            simhash_val = fp.get("simhash") or None
                            shingles_val = fp.get("shingles") or None
                    except Exception as fp_err:
                        logger.warning("[Reports] Text fingerprint warning for %s: %s", doc.id, fp_err)

                if getattr(doc, "file_hash", None):
                    try:
                        existing_bh = db.execute(
                            select(BlockedDocumentHashDB).filter_by(file_hash=doc.file_hash)
                        ).scalar_one_or_none()
                        if not existing_bh:
                            db.add(
                                BlockedDocumentHashDB(
                                    file_hash=doc.file_hash,
                                    filename=doc.name,
                                    category=doc.moderation_category or "unrelated_junk",
                                    reason=doc.moderation_reason,
                                    blocked_by=actor_label,
                                    text_simhash=simhash_val,
                                    text_shingles=shingles_val,
                                    created_at=now_utc,
                                )
                            )
                    except Exception as bh_err:
                        logger.warning("[Reports] BlockedDocumentHashDB insert warning for %s: %s", doc.id, bh_err)

            # Di chuyển file sang khu cách ly nếu còn file gốc
            if doc.file_path and os.path.exists(doc.file_path):
                try:
                    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
                    src_p = Path(doc.file_path)
                    q_dest = QUARANTINE_DIR / f"{doc.id}_{src_p.name}"
                    if src_p.resolve() != q_dest.resolve():
                        shutil.move(str(src_p), str(q_dest))
                        doc.quarantine_path = str(q_dest)
                        doc.file_path = str(q_dest)
                except Exception as mv_err:
                    logger.warning("[Reports] Quarantine move warning for %s: %s", doc.id, mv_err)

            db.query(DocumentChunkDB).filter_by(document_id=doc.id).delete()
            db.query(DocumentChapterDB).filter_by(document_id=doc.id).delete()
            db.query(WorkerUpgradeJobDB).filter(
                WorkerUpgradeJobDB.document_id == doc.id,
                WorkerUpgradeJobDB.status.in_(["pending", "claimed"]),
            ).update({"status": "cancelled", "stage": "revoked_from_report", "updated_at": now_utc}, synchronize_session=False)
            _delete_extracted_images(doc.id)
            cleanup_worker_artifacts(doc.id)
            _wipe_rag_and_cache(doc.id)
        report.status = "resolved_quarantined"
        msg = "Đã thu hồi giáo trình khỏi Thư viện, chuyển vào Khu cách ly và xóa Vector RAG."
    elif payload.action == "retry_ocr":
        if not doc:
            raise HTTPException(status_code=404, detail="Tài liệu liên kết với báo cáo không còn tồn tại.")
        if doc.status in ("quarantined", "rejected_final", "appealing"):
            raise HTTPException(
                status_code=400,
                detail="Tài liệu đang ở Khu cách ly hoặc đã bị từ chối vĩnh viễn, không thể chạy quét OCR lại từ báo cáo.",
            )
        phys_file = _resolve_existing_doc_file(doc)
        if not phys_file:
            raise HTTPException(
                status_code=400,
                detail="Không tìm thấy tệp gốc trên máy chủ để kích hoạt quét lại OCR.",
            )

        from . import quarantine as _quarantine_mod

        runner = getattr(_quarantine_mod, "_pipeline_runner", None)
        if runner is not None:
            new_run_id = uuid4().hex[:12]
            doc.status = "extracting"
            doc.progress = 15
            doc.error_message = None
            doc.active_run_id = new_run_id
            doc.updated_at = now_utc
            db.query(WorkerUpgradeJobDB).filter(
                WorkerUpgradeJobDB.document_id == doc.id,
                WorkerUpgradeJobDB.status.in_(["pending", "claimed"]),
            ).update({"status": "cancelled", "stage": "cancelled_on_report_retry", "updated_at": now_utc}, synchronize_session=False)

            try:
                mod_pol = get_moderation_policy()
                max_ocr_pages = int(
                    mod_pol.get("max_ocr_pages_per_doc")
                    or mod_pol.get("max_ocr_pages")
                    or min(int(mod_pol.get("max_pdf_pages") or 300), 600)
                )
                max_ocr_seconds = float(mod_pol.get("ocr_max_seconds_per_doc") or 1800.0)
            except Exception:
                max_ocr_pages = 300
                max_ocr_seconds = 1800.0

            ext = doc.name.rsplit(".", 1)[-1].lower() if "." in (doc.name or "") else phys_file.suffix.lstrip(".").lower() or "pdf"
            scan_lang = getattr(doc, "scan_language", "auto") or "auto"
            retry_ocr_launch = {
                "runner": runner,
                "doc_id": doc.id,
                "new_run_id": new_run_id,
                "kwargs": {
                    "document_id": doc.id,
                    "file_path": str(phys_file),
                    "filename": doc.name,
                    "ext": ext,
                    "user_id": doc.user_id,
                    "force_ai_vision": True,
                    "skip_screening": True,
                    "scan_language": scan_lang,
                    "cancel_check": (lambda d_id=doc.id, r_id=new_run_id: getattr(cache, "is_run_stale_or_cancelled", lambda _x, _r=None: False)(d_id, r_id)),
                    "max_ocr_pages": max_ocr_pages,
                    "max_ocr_seconds": max_ocr_seconds,
                    "run_id": new_run_id,
                },
            }
            msg = f"Đã kích hoạt quét lại OCR/phục hồi font cho giáo trình '{doc.name}'."
        else:
            msg = "Đã đánh dấu báo cáo chờ quét lại OCR (pipeline nền chưa gắn kết trong môi trường này — Admin cần chạy lại thủ công trên Quản lý học liệu)."
        report.status = "resolved_reprocessed"
    else:
        report.status = "dismissed"
        msg = "Đã đánh dấu bỏ qua báo cáo."

    report.admin_note = note
    report.resolved_by = actor_label
    report.resolved_at = now_utc
    db.commit()
    db.refresh(report)

    if retry_ocr_launch is not None:
        r_doc_id = retry_ocr_launch["doc_id"]
        r_run_id = retry_ocr_launch["new_run_id"]
        try:
            cache.clear_cancel_flag(r_doc_id)
            cache.set_active_run_id(r_doc_id, r_run_id)
        except Exception as exc:
            logger.warning("[Reports] Cache run setup warning for %s: %s", r_doc_id, exc)
        cache.set_upload_progress(r_doc_id, progress=15, status="extracting", stage="report_retry_ocr", run_id=r_run_id)
        threading.Thread(
            target=retry_ocr_launch["runner"],
            kwargs=retry_ocr_launch["kwargs"],
            daemon=True,
            name=f"report-retry-ocr-{r_doc_id}",
        ).start()
        db.refresh(report)

    return {
        "status": "success",
        "message": msg,
        "report": _serialize_report(report, doc),
    }
