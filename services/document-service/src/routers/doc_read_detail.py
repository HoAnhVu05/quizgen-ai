# -*- coding: utf-8 -*-
"""Document detail, chapters, download/stream, and chunks routes."""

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
from ..chunker import TextChunker
from ..storage_helpers import _format_file_size


logger = logging.getLogger("document-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.get("/{document_id}")
@router.get(
    "/documents/{document_id}",
    tags=["quanta_tool"],
    description="Lấy thông tin chi tiết một giáo trình cùng danh sách chương mục đã nhận diện.",
)
def get_document(
    document_id: str,
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Lấy thông tin chi tiết một giáo trình kèm danh sách các chương mục đã nhận diện"""
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Không tìm thấy tài liệu có mã {document_id}")
    _assert_doc_read_permission(doc, user_info, require_auth_for_private_in_prod=True)

    chapters = (
        db.query(DocumentChapterDB.title)
        .filter_by(document_id=document_id)
        .order_by(DocumentChapterDB.chapter_index)
        .all()
    )
    raw_titles = [c[0] for c in chapters]
    clean_titles = [t for t in raw_titles if not TextChunker._is_junk_chapter_title(t)]
    final_chapters = clean_titles if clean_titles else raw_titles
    return {
        "id": doc.id,
        "userId": doc.user_id,
        "name": doc.name,
        "size": doc.file_size,
        "totalPages": doc.total_pages,
        "chaptersCount": len(final_chapters) if final_chapters else doc.chapters_count,
        "chapters": final_chapters,
        "status": doc.status,
        "progress": doc.progress,
        "authorName": getattr(doc, "author_name", "Giảng viên UTH") or "Giảng viên UTH",
        "subject": getattr(doc, "subject", None) or "",
        "major": getattr(doc, "major", None) or "",
        "faculty": getattr(doc, "faculty", None) or "",
        "university": getattr(doc, "university", None) or "",
        "academicLevel": getattr(doc, "academic_level", None) or "",
        "isShared": bool(getattr(doc, "is_shared", 0)),
        "sharingScope": getattr(doc, "sharing_scope", "private") or "private",
        "isApproved": bool(getattr(doc, "is_approved", 0)),
        "approvedBy": getattr(doc, "approved_by", None),
        "approvedAt": doc.approved_at.strftime("%d/%m/%Y, %H:%M") if getattr(doc, "approved_at", None) else None,
        "usageCount": getattr(doc, "usage_count", 0) or 0,
        "lineageId": getattr(doc, "lineage_id", None) or doc.id,
        "versionNumber": int(getattr(doc, "version_number", 1) or 1),
        "isActiveVersion": bool(getattr(doc, "is_active_version", 1)),
        "versionNote": getattr(doc, "version_note", None) or "",
        "ocrMeta": _parse_ocr_meta(getattr(doc, "ocr_meta_json", None)),
        "similarMeta": (lambda r: json.loads(r) if isinstance(r, str) and r.strip().startswith("{") else None)(getattr(doc, "similar_meta_json", None)),
        "hasOriginalFile": bool(_resolve_document_physical_path(doc)),
        "uploadedAt": doc.created_at.strftime("%d/%m/%Y, %H:%M") if doc.created_at else "Hôm nay"
    }


@router.get("/{document_id}/chapters")
@router.get(
    "/documents/{document_id}/chapters",
    tags=["quanta_tool"],
    description="Lấy danh sách mục lục chương kèm số trang bắt đầu và kết thúc của giáo trình.",
)
def get_document_chapters(
    document_id: str,
    include_junk: bool = Query(False),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Trả về chi tiết các chương của giáo trình kèm chapter_index, page_start, page_end."""
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Không tìm thấy tài liệu có mã {document_id}")
    _assert_doc_read_permission(doc, user_info, require_auth_for_private_in_prod=True)

    raw_chapters = (
        db.query(DocumentChapterDB)
        .filter_by(document_id=document_id)
        .order_by(DocumentChapterDB.chapter_index.asc())
        .all()
    )
    filtered_chapters = (
        raw_chapters
        if include_junk
        else [c for c in raw_chapters if not TextChunker._is_junk_chapter_title(c.title)]
    )
    final_chapters = filtered_chapters if filtered_chapters else raw_chapters

    return {
        "documentId": doc.id,
        "documentName": doc.name,
        "userId": doc.user_id,
        "isShared": bool(getattr(doc, "is_shared", 0)),
        "totalPages": doc.total_pages or 0,
        "chaptersCount": len(final_chapters),
        "chapters": [
            {
                "id": c.id,
                "chapter_index": c.chapter_index,
                "chapterIndex": c.chapter_index,
                "title": c.title,
                "page_start": c.page_start,
                "pageStart": c.page_start,
                "page_end": c.page_end,
                "pageEnd": c.page_end,
            }
            for c in final_chapters
        ],
    }


@router.get("/{document_id}/download")
@router.get("/documents/{document_id}/download")
@router.get("/{document_id}/stream")
@router.get("/documents/{document_id}/stream")
def download_document_file(
    document_id: str,
    request: Request,
    inline: Optional[bool] = Query(False),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    """Tải xuống hoặc xem trực tuyến (inline stream) tệp giáo trình gốc (PDF/Word) từ máy chủ lưu trữ"""
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy bản ghi tài liệu.")

    _assert_doc_read_permission(doc, user_info, require_auth_for_private_in_prod=True)

    is_stream_route = request.url.path.rstrip("/").endswith("/stream")
    if not inline and not is_stream_route:
        _uid, is_staff, is_owner = _is_doc_owner_or_staff(doc, user_info)
        if not (is_owner or is_staff):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tài liệu chia sẻ chỉ hỗ trợ xem trực tuyến, không cho phép tải tệp gốc.",
            )

    if doc.status in ("quarantined", "appealing", "rejected_final", "cancelled", "awaiting_ocr_confirm", "awaiting_lineage_confirm"):
        raise HTTPException(
            status_code=400,
            detail="Tài liệu đang bị cách ly, đã hủy hoặc chưa xác nhận kiểm duyệt/OCR — vui lòng hoàn tất xác nhận hoặc dùng luồng Khiếu nại/Duyệt Admin.",
        )

    target_path = _resolve_document_physical_path(doc)

    if not target_path or not os.path.exists(target_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tệp tài liệu gốc không tồn tại trên hệ thống lưu trữ.")

    _MEDIA_TYPE_MAP = {
        ".pdf": "application/pdf",
        ".txt": "text/plain; charset=utf-8",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }
    ext_key = Path(target_path).suffix.lower() or Path(doc.name or "").suffix.lower()
    media_type = _MEDIA_TYPE_MAP.get(ext_key, "application/octet-stream")
    disp_type = "inline" if (inline or is_stream_route) else "attachment"
    return FileResponse(
        path=target_path,
        filename=doc.name,
        media_type=media_type,
        content_disposition_type=disp_type
    )


@router.get("/{document_id}/chunks")
@router.get(
    "/documents/{document_id}/chunks",
    tags=["quanta_tool"],
    description="Truy xuất danh sách đoạn trích ngữ nghĩa (chunks) của giáo trình theo trang, chương hoặc từ khóa.",
)
def get_document_chunks(
    document_id: str,
    page_start: Optional[int] = Query(None, description="Lọc từ số trang bắt đầu"),
    page_end: Optional[int] = Query(None, description="Lọc đến số trang kết thúc"),
    chapter: Optional[str] = Query(None, description="Lọc theo tên chương hoặc đề mục"),
    keyword: Optional[str] = Query(None, description="Tìm kiếm từ khóa trong nội dung đoạn trích"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    """
    Truy xuất và xem trước danh sách các đoạn trích ngữ nghĩa (chunks):
    - Hỗ trợ lọc theo dải trang (page_start, page_end)
    - Hỗ trợ lọc theo chương/mục học phần
    - Hỗ trợ tìm kiếm từ khóa full-text trong đoạn trích
    - Hỗ trợ phân trang limit/offset
    """
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Không tìm thấy tài liệu có mã {document_id}")
    _assert_doc_read_permission(doc, user_info, require_auth_for_private_in_prod=True)
    if doc.status in ("quarantined", "appealing", "rejected_final", "cancelled", "awaiting_ocr_confirm", "awaiting_lineage_confirm"):
        raise HTTPException(status_code=400, detail="Tài liệu chưa qua kiểm duyệt hoặc chưa hoàn tất xác nhận OCR.")

    query = db.query(DocumentChunkDB).filter_by(document_id=document_id)

    if page_start is not None:
        query = query.filter(DocumentChunkDB.page_number >= page_start)
    if page_end is not None:
        query = query.filter(DocumentChunkDB.page_number <= page_end)
    if chapter:
        query = query.filter(DocumentChunkDB.chapter.ilike(f"%{chapter.strip()}%"))
    if keyword:
        query = query.filter(DocumentChunkDB.text_snippet.ilike(f"%{keyword.strip()}%"))

    total_matched = query.count()
    chunks = query.order_by(DocumentChunkDB.page_number.asc(), DocumentChunkDB.id.asc()).offset(offset).limit(limit).all()
    latest_job = _latest_worker_job_map(db, [document_id]).get(document_id)
    w_fields = _serialize_worker_fields(doc, latest_job)

    return {
        "documentId": document_id,
        "documentName": doc.name,
        "totalPages": int(doc.total_pages or 0),
        "chaptersCount": int(doc.chapters_count or 0),
        "updatedAt": doc.updated_at.isoformat() if getattr(doc, "updated_at", None) else None,
        **w_fields,
        "totalChunks": total_matched,
        "returnedChunks": len(chunks),
        "limit": limit,
        "offset": offset,
        "filters": {
            "pageStart": page_start,
            "pageEnd": page_end,
            "chapter": chapter,
            "keyword": keyword
        },
        "chunks": [
            {
                "chunkId": c.id,
                "pageNumber": c.page_number,
                "chapter": c.chapter,
                "charCount": c.char_count,
                "text": c.text_snippet,
                "textSnippet": c.text_snippet[:400],
                "images": json.loads(c.images_json) if getattr(c, "images_json", None) and c.images_json else [],
                "associated_images": json.loads(c.images_json) if getattr(c, "images_json", None) and c.images_json else []
            }
            for c in chunks
        ]
    }
