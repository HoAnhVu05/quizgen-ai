# -*- coding: utf-8 -*-
"""
Router Đời sách (Book Lineage / Versioning):
- Lưu từng phiên bản (v1, v2, v3...) như các tài liệu độc lập nối chung `lineage_id` để giảng viên
  có thể chọn bất kỳ phiên bản nào dùng trực tiếp.
- RÀNG BUỘC QUYỀN: CHỈ chủ sở hữu tệp (`doc.user_id == caller_id`) hoặc Admin mới thấy & bấm được
  nút "Đặt làm bản mặc định". Người xem thư viện dùng chung KHÔNG được phép đổi bản mặc định.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

try:
    from ..auth import get_current_user_id, get_optional_user_info
    from ..database import get_db
    from ..models import DocumentDB
except ImportError:
    from auth import get_current_user_id, get_optional_user_info
    from database import get_db
    from models import DocumentDB

router = APIRouter()


def _serialize_version(d: DocumentDB, caller_uid: Optional[str]) -> Dict[str, Any]:
    return {
        "id": d.id,
        "userId": d.user_id,
        "name": d.name,
        "size": d.file_size,
        "totalPages": int(d.total_pages or 0),
        "chaptersCount": int(d.chapters_count or 0),
        "status": d.status,
        "progress": int(d.progress or 0),
        "lineageId": getattr(d, "lineage_id", None) or d.id,
        "versionNumber": int(getattr(d, "version_number", 1) or 1),
        "isActiveVersion": bool(getattr(d, "is_active_version", 1)),
        "versionNote": getattr(d, "version_note", None) or "",
        "isShared": bool(getattr(d, "is_shared", 0)),
        "sharingScope": getattr(d, "sharing_scope", "private") or "private",
        "authorName": getattr(d, "author_name", None) or "Giảng viên UTH",
        "isOwner": bool(caller_uid and d.user_id == caller_uid),
        "uploadedAt": d.created_at.strftime("%d/%m/%Y, %H:%M") if d.created_at else "Hôm nay",
    }


@router.get(
    "/{document_id}/versions",
    tags=["quanta_tool"],
    description="Lấy cây phiên bản (Đời sách) nối chung với giáo trình hiện tại.",
)
@router.get("/documents/{document_id}/versions")
def list_document_versions(
    document_id: str,
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Lấy toàn bộ cây phiên bản (Đời sách) nối chung với tài liệu hiện tại."""
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài liệu.")

    caller_uid = str((user_info or {}).get("id") or (user_info or {}).get("user_id") or "").strip() or None
    caller_role = str((user_info or {}).get("role") or "").strip().lower()
    is_admin = caller_role == "admin"

    # Kiểm tra quyền xem cơ bản (chủ sở hữu, tài liệu chia sẻ công khai, hoặc Admin)
    if not is_admin and not getattr(doc, "is_shared", 0) and (not caller_uid or doc.user_id != caller_uid):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Bạn không có quyền xem tài liệu riêng tư này.")

    eff_lineage = getattr(doc, "lineage_id", None) or doc.id
    siblings = (
        db.query(DocumentDB)
        .filter(
            or_(DocumentDB.lineage_id == eff_lineage, DocumentDB.id == eff_lineage),
            ~DocumentDB.status.in_(["awaiting_ocr_confirm", "awaiting_lineage_confirm", "cancelled", "quarantined", "appealing", "rejected_final"]),
        )
        .order_by(DocumentDB.version_number.asc(), DocumentDB.created_at.asc())
        .all()
    )

    visible_versions: List[Dict[str, Any]] = []
    root_owner_id = doc.user_id
    for item in siblings:
        if int(getattr(item, "version_number", 1) or 1) == 1:
            root_owner_id = item.user_id
        if is_admin or (caller_uid and item.user_id == caller_uid) or bool(getattr(item, "is_shared", 0)):
            visible_versions.append(_serialize_version(item, caller_uid))

    can_set_default = bool(caller_uid and (caller_uid == root_owner_id or caller_uid == doc.user_id or is_admin))
    return {
        "lineageId": eff_lineage,
        "documentId": document_id,
        "rootOwnerId": root_owner_id,
        "canSetDefault": can_set_default,
        "versions": visible_versions,
    }


@router.post("/{document_id}/set-default-version")
@router.post("/documents/{document_id}/set-default-version")
def set_default_document_version(
    document_id: str,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """CHỈ chủ sở hữu (hoặc Admin) mới được đặt phiên bản làm bản mặc định trong Đời sách."""
    target = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy phiên bản tài liệu.")

    caller_role = str((user_info or {}).get("role") or "").strip().lower()
    if target.user_id != user_id and caller_role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ chủ sở hữu tệp (người tải lên) mới có quyền đặt phiên bản làm bản mặc định.",
        )

    if target.status in (
        "awaiting_ocr_confirm",
        "awaiting_lineage_confirm",
        "cancelled",
        "quarantined",
        "appealing",
        "rejected_final",
        "error",
        "uploading",
        "screening",
        "extracting",
        "embedding",
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Không thể đặt phiên bản chưa hoàn tất, đang lỗi hoặc bị cách ly làm bản mặc định.",
        )

    eff_lineage = getattr(target, "lineage_id", None) or target.id
    siblings = (
        db.query(DocumentDB)
        .filter(or_(DocumentDB.lineage_id == eff_lineage, DocumentDB.id == eff_lineage))
        .all()
    )
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    for sib in siblings:
        if not getattr(sib, "lineage_id", None):
            sib.lineage_id = eff_lineage
        sib.is_active_version = 1 if sib.id == target.id else 0
        sib.updated_at = now_utc

    db.commit()
    return {
        "status": "success",
        "lineageId": eff_lineage,
        "activeDocumentId": target.id,
        "activeVersionNumber": int(getattr(target, "version_number", 1) or 1),
        "message": f"Đã đặt phiên bản v{int(getattr(target, 'version_number', 1) or 1)} ('{target.name}') làm bản mặc định.",
    }
