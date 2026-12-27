# -*- coding: utf-8 -*-
"""Document listing, library sharing, admin approve, and usage counter routes."""

from __future__ import annotations

import asyncio
import hashlib
import html
import json
import logging
import os
import re
import shutil
import sys
import time
import unicodedata
import urllib.parse
import zipfile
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
from ..storage_helpers import AUTH_DB_PATH, _format_file_size


logger = logging.getLogger("document-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.get("/")
def root_list_documents(db: Session = Depends(get_db)):
    """Tương thích chuyển hướng root sang danh sách tài liệu"""
    return list_documents(db=db)


@router.get("/documents", tags=["quanta_tool"])
def list_documents(
    user_id: Optional[str] = None,
    email: Optional[str] = None,
    scope: Optional[str] = "my",
    group_by_lineage: bool = True,
    limit: Optional[int] = Query(None, ge=1, le=1000),
    current_user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    """
    Lấy danh sách giáo trình bảo đảm tính riêng tư cho từng tài khoản:
    - scope = 'my': Chỉ lấy giáo trình do chính giảng viên đó tải lên (trừ Admin).
    - scope = 'shared': Ngân hàng giáo trình dùng chung toàn trường / Khoa (chỉ status == 'ready').
    - scope = 'all': Admin xem toàn bộ, hoặc trả về giáo trình cá nhân + giáo trình dùng chung.
    - group_by_lineage = True (mặc định): gom các phiên bản cùng `lineage_id` thành 1 thẻ đại diện.
    """
    from .lineage_dedup import group_documents_by_lineage, parse_similar_meta, resolve_scope_user_ids

    clean_user_id = user_id.strip() if isinstance(user_id, str) and user_id.strip() else None
    clean_email = email.strip().lower() if isinstance(email, str) and email.strip() else None
    clean_scope = scope.strip().lower() if isinstance(scope, str) and scope.strip() else "my"

    effective_user_id = clean_user_id or (current_user_info.get("id") if current_user_info else None)
    is_admin = current_user_info.get("role") == "admin" if current_user_info else False

    query = db.query(DocumentDB)

    if clean_scope == "shared":
        query = query.filter(
            DocumentDB.is_shared == 1,
            DocumentDB.status == "ready",
        )
    elif clean_scope == "my":
        if is_admin:
            if clean_user_id:
                query = query.filter(DocumentDB.user_id == clean_user_id)
            else:
                query = query.filter(~DocumentDB.status.in_(["awaiting_ocr_confirm", "awaiting_lineage_confirm", "quarantined", "appealing", "rejected_final"]))
        else:
            lookup_email = clean_email or (current_user_info.get("email") if current_user_info else None)
            caller_role_l = str((current_user_info or {}).get("role") or "").strip().lower()
            target_uids = resolve_scope_user_ids(effective_user_id, lookup_email, caller_role_l, AUTH_DB_PATH)
            if target_uids:
                query = query.filter(DocumentDB.user_id.in_(target_uids))
            elif clean_user_id:
                query = query.filter(DocumentDB.user_id == clean_user_id)
    elif clean_scope == "all":
        if not is_admin:
            lookup_email = clean_email or (current_user_info.get("email") if current_user_info else None)
            caller_role_l = str((current_user_info or {}).get("role") or "").strip().lower()
            target_uids = resolve_scope_user_ids(effective_user_id, lookup_email, caller_role_l, AUTH_DB_PATH)
            if target_uids:
                query = query.filter(or_(DocumentDB.user_id.in_(target_uids), DocumentDB.is_shared == 1))
        elif clean_user_id:
            query = query.filter(DocumentDB.user_id == clean_user_id)
        else:
            query = query.filter(~DocumentDB.status.in_(["quarantined", "appealing", "rejected_final"]))

    eff_limit = limit if isinstance(limit, int) and not isinstance(limit, bool) else None
    q_ordered = query.order_by(DocumentDB.created_at.desc())
    docs = q_ordered.all() if group_by_lineage else (q_ordered.limit(eff_limit).all() if eff_limit is not None else q_ordered.all())
    worker_job_map = _latest_worker_job_map(db, [d.id for d in docs])

    _active_sts = ("uploading", "screening", "extracting", "embedding")

    def _live_doc_meta(d: DocumentDB) -> Dict[str, Any]:
        db_prog = int(getattr(d, "progress", 0) or 0)
        if str(getattr(d, "status", "") or "").lower() not in _active_sts:
            return {"progress": db_prog, "stage": "", "statusDetail": ""}
        try:
            cached = _main().cache.get_upload_progress(d.id)
            if cached and str(cached.get("status") or "").lower() in _active_sts:
                c_run = str(cached.get("run_id") or "")
                d_run = str(getattr(d, "active_run_id", "") or "")
                if (not c_run) or (not d_run) or (c_run == d_run):
                    return {
                        "progress": max(db_prog, int(cached.get("progress") or 0)),
                        "stage": str(cached.get("stage") or ""),
                        "statusDetail": str(cached.get("status_detail") or ""),
                    }
        except Exception as exc:
            logger.debug("[DocumentService] Live progress cache overlay skipped for %s: %s", d.id, exc)
        return {"progress": db_prog, "stage": "", "statusDetail": ""}

    def _live_doc_progress(d: DocumentDB) -> int:
        return int(_live_doc_meta(d).get("progress") or 0)

    def _serialize_list_doc(d: DocumentDB) -> Dict[str, Any]:
        ver_num = int(getattr(d, "version_number", 1) or 1)
        return {
            "id": d.id,
            "userId": d.user_id,
            "name": d.name,
            "size": d.file_size,
            "totalPages": d.total_pages,
            "chaptersCount": d.chapters_count,
            "status": d.status,
            "progress": _live_doc_progress(d),
            "errorMessage": getattr(d, "error_message", None),
            "scanLanguage": getattr(d, "scan_language", "auto") or "auto",
            "moderationStatus": getattr(d, "moderation_status", None),
            "moderationCategory": getattr(d, "moderation_category", None),
            "moderationReason": getattr(d, "moderation_reason", None),
            "appealStatus": getattr(d, "appeal_status", None),
            "appealReason": getattr(d, "appeal_reason", None),
            "adminReviewNote": getattr(d, "admin_review_note", None),
            "authorName": getattr(d, "author_name", "Giảng viên UTH") or "Giảng viên UTH",
            "subject": getattr(d, "subject", None) or "",
            "major": getattr(d, "major", None) or "",
            "faculty": getattr(d, "faculty", None) or "",
            "university": getattr(d, "university", None) or "",
            "academicLevel": getattr(d, "academic_level", None) or "",
            "isShared": bool(getattr(d, "is_shared", 0)),
            "sharingScope": getattr(d, "sharing_scope", "private") or "private",
            "isApproved": bool(getattr(d, "is_approved", 0)),
            "approvedBy": getattr(d, "approved_by", None),
            "approvedAt": d.approved_at.strftime("%d/%m/%Y, %H:%M") if getattr(d, "approved_at", None) else None,
            "usageCount": getattr(d, "usage_count", 0) or 0,
            "lineageId": getattr(d, "lineage_id", None) or d.id,
            "versionNumber": ver_num,
            "isActiveVersion": bool(getattr(d, "is_active_version", 1)),
            "versionNote": getattr(d, "version_note", None) or "",
            "versionCount": 1,
            "latestVersionNumber": ver_num,
            "similarMeta": parse_similar_meta(getattr(d, "similar_meta_json", None)),
            "pendingVersion": None,
            "ocrMeta": _parse_ocr_meta(getattr(d, "ocr_meta_json", None)),
            **_serialize_worker_fields(d, worker_job_map.get(d.id)),
            "uploadedAt": d.created_at.strftime("%d/%m/%Y, %H:%M") if d.created_at else "Hôm nay"
        }

    if group_by_lineage:
        grouped = group_documents_by_lineage(
            docs,
            _serialize_list_doc,
            _parse_ocr_meta,
            get_live_progress_fn=_live_doc_progress,
            get_live_meta_fn=_live_doc_meta,
        )
        return grouped[:eff_limit] if eff_limit is not None else grouped
    return [_serialize_list_doc(d) for d in docs]


class DocumentShareRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    is_shared: Optional[bool] = None
    sharing_scope: Optional[str] = None
    author_name: Optional[str] = None
    apply_scope: Literal["lineage", "version"] = "lineage"


@router.post("/{document_id}/share")
@router.post(
    "/documents/{document_id}/share",
    tags=["quanta_tool"],
    description="Chia sẻ hoặc thu hồi chia sẻ giáo trình vào Ngân hàng Giáo trình dùng chung.",
)
def toggle_document_share(
    document_id: str,
    payload: Optional[DocumentShareRequest] = Body(default=None),
    current_user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    """
    Chia sẻ hoặc thu hồi chia sẻ giáo trình vào Ngân hàng Giáo trình dùng chung.
    Hỗ trợ kiểm duyệt 2 cấp:
    - Cấp 1 (Hệ thống tự động): Kiểm tra số trang, độ dài, trạng thái xử lý, từ khóa rác trước khi cho phép vào thư viện.
    """
    payload_data = payload.model_dump(exclude_unset=True) if payload is not None else {}
    doc = db.query(DocumentDB).filter(DocumentDB.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài liệu.")

    # Kiểm tra quyền chủ sở hữu hoặc Admin/Trưởng bộ môn trước khi đổi chế độ chia sẻ
    caller_id = current_user_info.get("id") or current_user_info.get("user_id") if current_user_info else None
    if caller_id and not doc.user_id:
        doc.user_id = caller_id
    _assert_doc_write_permission(doc, current_user_info, fallback_user_id=caller_id, action_label="thay đổi chia sẻ")

    if "is_shared" in payload_data and payload_data["is_shared"] is not None:
        target_shared = bool(payload_data["is_shared"])
    elif "isShared" in payload_data and payload_data["isShared"] is not None:
        target_shared = bool(payload_data["isShared"])
    else:
        target_shared = not bool(doc.is_shared)
    req_scope = payload_data.get("sharing_scope") or payload_data.get("sharingScope")
    raw_apply_scope = str(payload_data.get("apply_scope") or payload_data.get("applyScope") or "lineage").strip().lower()
    apply_scope = "version" if raw_apply_scope == "version" else "lineage"
    if target_shared:
        eff_scope = str(req_scope or "department").strip().lower()
        if not eff_scope or eff_scope == "private":
            eff_scope = "department"
    else:
        eff_scope = "private"

    # Cấp 1: Kiểm duyệt tự động trước khi chia sẻ vào Thư viện dùng chung
    if target_shared:
        if doc.status != "ready":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tài liệu đang xử lý bóc tách hoặc chưa sẵn sàng, chưa thể chia sẻ lên Thư viện dùng chung."
            )
        if (doc.total_pages or 0) < 2 and (doc.chapters_count or 0) < 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tài liệu không đạt chuẩn học thuật (dưới 2 trang hoặc không có nội dung học phần hợp lệ) để chia sẻ vào Ngân hàng dùng chung."
            )
        banned_words = ["test", "rác", "spam", "junk", "xxx", "bậy", "troll"]
        name_lower = (doc.name or "").lower()
        if any(w in name_lower.split() for w in banned_words) and len(doc.name) < 10:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tên tài liệu chứa từ khóa thử nghiệm hoặc không phù hợp tiêu chuẩn học thuật. Vui lòng đổi tên tài liệu rõ ràng trước khi chia sẻ."
            )

    if payload_data.get("author_name") or payload_data.get("authorName"):
        doc.author_name = payload_data.get("author_name") or payload_data.get("authorName")

    updated_count = 0
    if apply_scope == "version":
        doc.is_shared = 1 if target_shared else 0
        doc.sharing_scope = eff_scope
        updated_count = 1
    else:
        eff_lineage = getattr(doc, "lineage_id", None) or doc.id
        siblings = (
            db.query(DocumentDB)
            .filter(or_(DocumentDB.lineage_id == eff_lineage, DocumentDB.id == eff_lineage))
            .all()
        )
        for sib in siblings:
            if target_shared:
                if str(getattr(sib, "status", "") or "").lower() == "ready":
                    sib.is_shared = 1
                    sib.sharing_scope = eff_scope
                    updated_count += 1
            else:
                sib.is_shared = 0
                sib.sharing_scope = "private"
                updated_count += 1

    db.commit()
    db.refresh(doc)

    return {
        "status": "success",
        "document_id": doc.id,
        "is_shared": bool(doc.is_shared),
        "sharingScope": doc.sharing_scope,
        "applyScope": apply_scope,
        "updatedCount": updated_count,
        "authorName": doc.author_name,
        "isApproved": bool(getattr(doc, "is_approved", 0)),
        "approvedBy": getattr(doc, "approved_by", None),
        "message": (
            f"Đã chia sẻ {'phiên bản này' if apply_scope == 'version' else f'{updated_count} phiên bản sẵn sàng'} lên Thư viện Dùng chung!"
            if doc.is_shared
            else f"Đã chuyển {'phiên bản này' if apply_scope == 'version' else 'toàn bộ đời sách'} về chế độ Riêng tư."
        ),
    }


@router.post("/documents/{document_id}/approve")
def toggle_document_approve(
    document_id: str,
    payload: Dict[str, Any] = Body(default={}),
    current_user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    """
    Cấp 2: Thẩm định & Đóng dấu bởi Trưởng bộ môn (HOD) hoặc Quản trị viên (Admin).
    Gán huy hiệu: 🛡️ Giáo trình chuẩn — Đã được Trưởng bộ môn phê duyệt.
    """
    role = (current_user_info.get("role") or "").lower() if current_user_info else ""
    if role not in ["head_of_department", "admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Trưởng bộ môn (HOD) hoặc Quản trị viên mới có thẩm quyền thẩm định và đóng dấu phê duyệt giáo trình."
        )

    doc = db.query(DocumentDB).filter(DocumentDB.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài liệu.")

    current_approved = bool(getattr(doc, "is_approved", 0))
    target_approved = payload.get("is_approved", not current_approved)
    doc.is_approved = 1 if target_approved else 0

    if target_approved:
        caller_name = (
            current_user_info.get("full_name") or
            current_user_info.get("fullName") or
            current_user_info.get("email") or
            "Trưởng bộ môn"
        )
        academic_title = current_user_info.get("academic_title") or current_user_info.get("academicTitle") or ""
        doc.approved_by = f"{academic_title} {caller_name}".strip() if academic_title else caller_name
        doc.approved_at = datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        doc.approved_by = None
        doc.approved_at = None

    db.commit()
    db.refresh(doc)

    return {
        "status": "success",
        "document_id": doc.id,
        "isApproved": bool(doc.is_approved),
        "approvedBy": doc.approved_by,
        "approvedAt": doc.approved_at.strftime("%d/%m/%Y, %H:%M") if doc.approved_at else None,
        "message": f"Đã đóng dấu thẩm định giáo trình thành công bởi {doc.approved_by}" if doc.is_approved else "Đã thu hồi con dấu thẩm định giáo trình."
    }


@router.post("/{document_id}/increment-usage")
@router.post("/documents/{document_id}/increment-usage")
def increment_document_usage(
    document_id: str,
    db: Session = Depends(get_db)
):
    """Ghi nhận số lần giáo trình được các giảng viên nạp để biên soạn đề thi (Usage Count)"""
    doc = db.query(DocumentDB).filter(DocumentDB.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài liệu.")
    doc.usage_count = (doc.usage_count or 0) + 1
    db.commit()
    db.refresh(doc)
    return {
        "status": "success",
        "document_id": doc.id,
        "usageCount": doc.usage_count
    }
