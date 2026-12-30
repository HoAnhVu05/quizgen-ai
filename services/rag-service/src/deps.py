# -*- coding: utf-8 -*-
"""Shared auth dependencies and DB helpers for rag-service."""

from __future__ import annotations

import hmac
import os
from typing import Any, Dict, Optional

import httpx
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import get_optional_user_info
from .models import VectorIndexDB

_BLOCKED_DOC_STATUSES = {"quarantined", "appealing", "rejected_final", "cancelled", "awaiting_ocr_confirm"}


def _require_internal_service(
    request: Request,
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
) -> None:
    """Bảo vệ các endpoint nội bộ của RAG Service trước truy cập trái phép ở Production."""
    expected_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    provided_secret = (request.headers.get("x-internal-gateway-secret") or "").strip()

    if expected_secret and provided_secret:
        if hmac.compare_digest(provided_secret.encode("utf-8"), expected_secret.encode("utf-8")):
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="X-Internal-Gateway-Secret không hợp lệ.",
        )

    role = str((user_info or {}).get("role") or "").strip().lower()
    if role in ("admin", "staff", "internal"):
        return

    env = os.getenv("ENVIRONMENT", "development").strip().lower()
    if env in ("development", "dev", "local") or not expected_secret:
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Endpoint nội bộ của RAG Service yêu cầu xác thực nội bộ hoặc quyền quản trị.",
    )


_require_internal_or_staff = _require_internal_service


def _get_primary_vector_index(
    db: Session,
    document_id: str,
    deduplicate: bool = False,
) -> Optional[VectorIndexDB]:
    """Lấy bản ghi chỉ mục chính theo `document_id` (tự dọn các dòng trùng cũ khi cần)."""
    rows = list(
        db.execute(
            select(VectorIndexDB)
            .where(VectorIndexDB.document_id == document_id)
            .order_by(VectorIndexDB.indexed_at.desc().nullslast())
        )
        .scalars()
        .all()
    )
    if not rows:
        return None
    if deduplicate and len(rows) > 1:
        for stale in rows[1:]:
            db.delete(stale)
    return rows[0]


def _resolve_document_service_url() -> str:
    raw = os.getenv("DOCUMENT_SERVICE_URL", "").strip()
    if raw:
        return raw.rstrip("/")
    if os.path.exists("/.dockerenv") or os.getenv("CHROMA_PERSIST_DIR", "").startswith("/app"):
        return "http://document-service:8002"
    return "http://127.0.0.1:8002"


def _verify_document_chunk_access(
    document_id: str,
    request: Request,
    user_info: Optional[Dict[str, Any]],
    db: Session,
) -> None:
    """Xác thực quyền đọc & trạng thái kiểm duyệt (chặn bypass tài liệu cách ly/riêng tư)."""
    is_dev = os.getenv("ENVIRONMENT", "development").strip().lower() in ("development", "dev", "local")
    expected_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    provided_secret = (request.headers.get("x-internal-gateway-secret") or "").strip()
    is_internal = bool(
        expected_secret
        and provided_secret
        and hmac.compare_digest(provided_secret.encode("utf-8"), expected_secret.encode("utf-8"))
    )
    actor_id = str((user_info or {}).get("user_id") or (user_info or {}).get("id") or "").strip() or None
    actor_role = str((user_info or {}).get("role") or "").strip().lower()
    is_staff = is_internal or actor_role in ("admin", "super_admin", "head_of_department", "staff", "internal")

    if not is_dev and not is_internal and not actor_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Yêu cầu xác thực để truy xuất đoạn trích tài liệu.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    fwd_headers: Dict[str, str] = {}
    for hdr in ("authorization", "x-user-id", "x-user-role", "x-user-email", "x-internal-gateway-secret"):
        val = request.headers.get(hdr)
        if val:
            fwd_headers[hdr] = val

    doc_svc_url = _resolve_document_service_url()
    try:
        with httpx.Client(timeout=2.5) as client:
            res = client.get(f"{doc_svc_url}/documents/{document_id}", headers=fwd_headers)
        if res.status_code == 401 and not is_dev:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Yêu cầu xác thực để truy xuất đoạn trích tài liệu.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if res.status_code == 403:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Bạn không có quyền truy cập giáo trình riêng tư của giảng viên khác.",
            )
        if res.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Không tìm thấy tài liệu có mã {document_id}.",
            )
        if res.status_code == 200:
            doc_meta = res.json() or {}
            doc_status = str(doc_meta.get("status") or "").strip().lower()
            if doc_status in _BLOCKED_DOC_STATUSES:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Tài liệu chưa qua kiểm duyệt hoặc chưa hoàn tất xác nhận OCR.",
                )
            is_shared = bool(doc_meta.get("isShared") or doc_meta.get("is_shared")) or (
                str(doc_meta.get("sharingScope") or doc_meta.get("sharing_scope") or "private").strip().lower() != "private"
            )
            doc_owner = str(doc_meta.get("userId") or doc_meta.get("user_id") or "").strip()
            if not is_shared and not is_staff and doc_owner and actor_id and actor_id != doc_owner:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Bạn không có quyền truy cập giáo trình riêng tư của giảng viên khác.",
                )
            return
    except HTTPException:
        raise
    except httpx.RequestError:
        pass

    index_row = _get_primary_vector_index(db, document_id, deduplicate=False)
    if index_row:
        idx_status = str(index_row.status or "").strip().lower()
        if idx_status in _BLOCKED_DOC_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tài liệu chưa qua kiểm duyệt hoặc chưa hoàn tất xác nhận OCR.",
            )
        if index_row.user_id and not is_staff:
            if not actor_id or actor_id != index_row.user_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Bạn không có quyền truy cập đoạn trích của tài liệu này.",
                )
    elif not is_dev and not is_internal:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Không thể xác minh quyền truy cập tài liệu.",
        )
