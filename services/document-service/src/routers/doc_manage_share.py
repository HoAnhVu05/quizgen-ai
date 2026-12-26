# -*- coding: utf-8 -*-
"""Document delete, operational diagnostics, preflight health, and share-email routes."""

from __future__ import annotations

import asyncio, hashlib, html, json, logging, os, re, shutil, sys, time, unicodedata, urllib.parse, zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional
from uuid import uuid4

import httpx
from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from ..auth import get_current_user_id, get_optional_user_id, get_optional_user_info
from ..database import SessionLocal, get_db
from ..doc_common import (
    _assert_doc_read_permission,
    _assert_doc_write_permission,
    _extract_caller_identity,
    _is_doc_owner_or_staff,
    _rag_internal_headers,
    _require_admin,
    _resolve_document_physical_path,
    get_user_plan_tier,
)
from ..doc_progress_helpers import (
    _assign_new_run_id,
    _latest_worker_job_map,
    _lazy_cleanup_stale_ocr_waits,
    _mark_doc_error,
    _parse_ocr_meta,
    _serialize_worker_fields,
    _update_doc_progress,
)
from ..models import (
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
from ..bundle_builder import cleanup_worker_artifacts
from ..storage_helpers import _format_file_size
from ..share_email_helper import MAX_EMAIL_RECIPIENTS_BATCH, is_valid_email, parse_recipient_emails, send_textbook_share_emails

logger = logging.getLogger("document-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.delete("/{document_id}")
@router.delete(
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

    with _main()._ocr_confirm_lock:
        doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
        if not doc:
            try:
                _main().cache.clear_document_cache(document_id)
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
            from .worker_queue import cancel_worker_jobs_for_document
            for tid in target_ids:
                _main().cache.set_cancel_flag(tid)
                tombstone = f"deleted-{uuid4().hex[:8]}"
                _main().cache.set_active_run_id(tid, tombstone)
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
            with httpx.Client(timeout=_main().RAG_HTTP_TIMEOUT_SECONDS) as client:
                if not re.fullmatch(r"[A-Za-z0-9._-]+", tid) or ".." in tid:
                    raise ValueError("Invalid document identifier")
                res = client.delete(f"{_main().RAG_SERVICE_URL}/vectors/document/{tid}", headers=headers)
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
            _main().cache.clear_document_cache(tid)
        except Exception as exc:
            logger.debug(f"[DeleteDoc] Cache clear warning for {tid}: {exc}")

    # 3. Xóa tệp vật lý trên ổ đĩa (kho chính, khu cách ly & extracted_images)
    for phys_p in phys_paths:
        if phys_p and os.path.exists(phys_p):
            try:
                os.remove(phys_p)
            except Exception as exc:
                logger.warning(f"[DeleteDoc] Failed removing file {phys_p}: {exc}")
    for folder in (_main().EXTRACTED_IMAGES_DIR, _main().STORAGE_DIR, _main().QUARANTINE_DIR):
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
    with _main()._ocr_confirm_lock:
        if clean_scope == "version" and was_active:
            from .lineage_dedup import promote_healthy_sibling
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


@router.get("/operational/diagnostics")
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
            res = client.get(f"{_main().RAG_SERVICE_URL}/health")
            if res.status_code == 200:
                rag_online = True
                rag_latency_ms = round((time.perf_counter() - t0) * 1000, 2)
    except Exception:
        pass

    storage_size_bytes = 0
    file_count = 0
    if _main().STORAGE_DIR.exists():
        files = list(_main().STORAGE_DIR.glob("*"))
        file_count = len(files)
        storage_size_bytes = sum(f.stat().st_size for f in files if f.is_file())

    return {
        "service": "document-service",
        "status": "healthy" if rag_online else "degraded",
        "timestamp": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        "storage": {
            "directory": str(_main().STORAGE_DIR),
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
            "url": _main().RAG_SERVICE_URL,
            "online": rag_online,
            "pingLatencyMs": rag_latency_ms
        },
        "redisCache": {
            "connected": _main().cache.is_connected,
            "mode": "redis" if _main().cache.is_connected else "in-memory-fallback"
        }
    }


@router.get("/{document_id}/preflight")
@router.get(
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


@router.post("/{document_id}/share-email")
@router.post(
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
    allowed, _ = _main().cache.check_ai_rate_limit(user_id=f"share_email:{sender_id}", limit=5, window_seconds=60)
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
        matched = list(_main().STORAGE_DIR.glob(f"{doc.id}_*"))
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
