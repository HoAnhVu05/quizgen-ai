# -*- coding: utf-8 -*-
"""Document chunk listing and cache clearing endpoints for rag-service."""

from __future__ import annotations

import sys
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..auth import get_optional_user_info
from ..cache import cache
from ..database import get_db
from ..deps import _require_internal_or_staff, _verify_document_chunk_access

router = APIRouter()


def _main():
    pkg = __package__.rsplit(".", 1)[0]
    return sys.modules[f"{pkg}.main"]


@router.get("/documents/{document_id}/chunks")
def get_document_chunks(
    document_id: str,
    request: Request,
    limit: int = 20,
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Lấy danh sách các chunk đã lập chỉ mục của một tài liệu (có kiểm tra quyền & kiểm duyệt)."""
    _verify_document_chunk_access(document_id, request, user_info, db)
    try:
        if not isinstance(limit, int) or limit < 1:
            limit = 20
        chunks = _main().vector_store.get_chunks_by_document(document_id=document_id, limit=limit)
        if not chunks:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Không tìm thấy đoạn trích nào cho tài liệu '{document_id}' trong kho vector ChromaDB.",
            )
        return {
            "documentId": document_id,
            "document_id": document_id,
            "totalChunks": len(chunks),
            "total_retrieved": len(chunks),
            "chunks": chunks,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Lỗi khi lấy chunks của tài liệu {document_id}: {str(e)}",
        )


@router.delete("/documents/{document_id}/cache", dependencies=[Depends(_require_internal_or_staff)])
def clear_document_cache(document_id: str):
    """Làm sạch toàn bộ cache (Redis & in-memory) của một tài liệu cụ thể"""
    try:
        cleared = cache.clear_document_cache(document_id)
        return {
            "status": "success",
            "documentId": document_id,
            "clearedKeys": cleared,
            "message": f"Đã làm sạch {cleared} khóa cache của tài liệu {document_id}.",
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Lỗi khi làm sạch cache: {str(e)}",
        )
