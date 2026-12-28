# -*- coding: utf-8 -*-
"""Document metadata update and AI metadata analysis routes."""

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
from ..storage_helpers import _format_file_size
from ..metadata_extractor import _heuristic_extract_metadata, extract_textbook_metadata_with_ai, is_valid_university

logger = logging.getLogger("document-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


class UpdateDocMetaRequest(BaseModel):
    name: Optional[str] = None
    is_shared: Optional[bool] = None
    sharing_scope: Optional[str] = None
    author_name: Optional[str] = None
    subject: Optional[str] = None
    major: Optional[str] = None
    faculty: Optional[str] = None
    university: Optional[str] = None
    academic_level: Optional[str] = None

@router.patch("/{document_id}")
@router.put("/{document_id}")
@router.patch(
    "/documents/{document_id}",
    tags=["quanta_tool"],
    description="Cập nhật siêu dữ liệu giáo trình (tên, tác giả, môn học, khoa, trường, chế độ chia sẻ).",
)
@router.put("/documents/{document_id}")
def update_document_metadata(
    document_id: str,
    req: UpdateDocMetaRequest,
    current_user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    """Admin hoặc chủ sở hữu chỉnh sửa metadata giáo trình (Tên, Tác giả, Ngành, Khoa, Trường, Phạm vi chia sẻ)"""
    doc = db.query(DocumentDB).filter(DocumentDB.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")

    caller_id = (current_user_info or {}).get("id") or (current_user_info or {}).get("user_id")
    _assert_doc_write_permission(doc, current_user_info, fallback_user_id=caller_id, action_label="chỉnh sửa thông tin")

    if req.name is not None and req.name.strip():
        doc.name = req.name.strip()
    if req.is_shared is not None:
        doc.is_shared = 1 if req.is_shared else 0
    if req.sharing_scope is not None:
        doc.sharing_scope = req.sharing_scope
    if req.author_name is not None:
        doc.author_name = req.author_name.strip()
    if req.subject is not None:
        doc.subject = req.subject.strip()
    if req.major is not None:
        doc.major = req.major.strip()
    if req.faculty is not None:
        doc.faculty = req.faculty.strip()
    if req.university is not None:
        doc.university = req.university.strip()
    if req.academic_level is not None:
        doc.academic_level = req.academic_level.strip()

    db.commit()
    db.refresh(doc)
    return {
        "status": "success",
        "message": "Đã cập nhật thông tin tài liệu thành công.",
        "document": {
            "id": doc.id,
            "name": doc.name,
            "isShared": bool(doc.is_shared),
            "sharingScope": doc.sharing_scope,
            "authorName": doc.author_name,
            "subject": doc.subject or "",
            "major": doc.major or "",
            "faculty": doc.faculty or "",
            "university": doc.university or "",
            "academicLevel": doc.academic_level or "",
        }
    }


@router.post("/{document_id}/analyze-metadata")
@router.post("/documents/{document_id}/analyze-metadata")
def analyze_document_metadata(
    document_id: str,
    current_user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Dùng AI đọc các trang đầu giáo trình để đánh dấu Ngành, Khoa, Trường, Tác giả, Môn học."""
    doc = db.query(DocumentDB).filter(DocumentDB.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")

    caller_id = (current_user_info or {}).get("id") or (current_user_info or {}).get("user_id")
    _assert_doc_write_permission(doc, current_user_info, fallback_user_id=caller_id, action_label="chỉnh sửa thông tin")

    chunks = (
        db.query(DocumentChunkDB.text_snippet)
        .filter_by(document_id=document_id)
        .order_by(DocumentChunkDB.page_number)
        .limit(8)
        .all()
    )
    sample = "\n".join(c[0] for c in chunks if c and c[0])
    ai_meta = extract_textbook_metadata_with_ai(
        filename=doc.name or "",
        sample_text=sample,
        current_author=doc.author_name,
    )
    doc.subject = ai_meta.get("subject") or doc.subject
    doc.major = ai_meta.get("major") or doc.major
    doc.faculty = ai_meta.get("faculty") or doc.faculty
    doc.university = ai_meta.get("university") or doc.university
    doc.academic_level = ai_meta.get("academicLevel") or doc.academic_level
    if ai_meta.get("author") and (not doc.author_name or doc.author_name.strip() == "Giảng viên UTH"):
        doc.author_name = ai_meta["author"]
    db.commit()
    db.refresh(doc)
    return {
        "status": "success",
        "message": "AI đã phân loại lại thông tin học thuật của giáo trình.",
        "document": {
            "id": doc.id,
            "name": doc.name,
            "authorName": doc.author_name,
            "subject": doc.subject or "",
            "major": doc.major or "",
            "faculty": doc.faculty or "",
            "university": doc.university or "",
            "academicLevel": doc.academic_level or "",
        },
    }
