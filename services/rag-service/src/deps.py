# -*- coding: utf-8 -*-
"""Shared auth dependencies and DB helpers for rag-service."""

from __future__ import annotations

import hmac
import os
from typing import Any, Dict, Optional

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
