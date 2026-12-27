# -*- coding: utf-8 -*-
"""Question bank CRUD endpoints."""

from __future__ import annotations

import io
import json
import logging
import os
import random
import re
import sqlite3
import sys
import unicodedata
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from ..auth import _is_trusted_gateway, get_current_user, get_current_user_id, get_optional_user_id
from ..database import DATABASE_URL, get_db
from ..exam_bloom import BLOOM_LEVEL_STANDARDS, calculate_bloom_taxonomy_stats
from ..exam_formatters import (
    STAFF_EXAM_ROLES,
    _assert_exam_staff_access,
    _format_inspect_question_item,
    _merge_question_extra_metadata,
    _reject_if_student_request,
    _resolve_exam_owner_aliases,
    _resolve_questions,
    _strip_accents_exam,
    _upsert_exam_questions_to_db,
    _vn_now,
    format_audit_log_response,
    format_exam_response,
    format_question_response,
    record_question_audit_log,
)
from ..exporters.bundle_exporter import ExamBundleExporter
from ..exporters.pdf_exporter import PDFExamExporter
from ..exporters.qti_exporter import QTIExporter
from ..exporters.word_exporter import WordExamExporter
from ..models import (
    ActivityResponse,
    BatchApproveRequest,
    BloomLevelStat,
    BloomTaxonomyResponse,
    CreateExamRecordRequest,
    ExamAuditLogDB,
    ExamDB,
    ExamVariantDB,
    ExportBundleRequest,
    ExportDocxRequest,
    ExportOmrRequest,
    ExportPdfRequest,
    ExportQtiRequest,
    GenerateVariantsRequest,
    LearningOutcomeDB,
    OptionSchema,
    QuestionAuditLogDB,
    QuestionAuditLogResponse,
    QuestionCreateSchema,
    QuestionDB,
    QuestionReviewRequest,
    QuestionStatusUpdate,
    QuestionUpdateSchema,
    SCHEMA_NAME,
    SubjectDB,
    SubjectResponse,
    SystemActivityDB,
    UnifiedExportRequest,
    UserWorkspaceSyncDB,
    WorkspaceSyncRequest,
)
from ..shuffler import ExamShuffler

logger = logging.getLogger("exam-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]



@router.get("/questions", tags=["quanta_tool"])
@router.get("/bank", tags=["quanta_tool"])
def list_questions(
    request: Request,
    search: Optional[str] = None,
    status: Optional[str] = Query(None, description="pending, approved, rejected"),
    chapter: Optional[str] = Query(None),
    bloomLevel: Optional[str] = Query(None),
    bloom_level: Optional[str] = Query(None),
    textbookName: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None, description="Lọc theo người tạo câu hỏi"),
    limit: Optional[int] = Query(None, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user_id: Optional[str] = Depends(get_optional_user_id),
    db: Session = Depends(get_db)
):
    _reject_if_student_request(request, "xem Ngân hàng câu hỏi Giảng viên")
    query = db.query(QuestionDB)
    target_user_id = user_id or (current_user_id if current_user_id and current_user_id != "usr-lec-001" else user_id)
    if target_user_id:
        query = query.filter(QuestionDB.created_by == target_user_id)
    if status and status != "all":
        query = query.filter(QuestionDB.status == status)
    if chapter:
        query = query.filter(QuestionDB.chapter == chapter)
    b_level = bloomLevel or bloom_level
    if b_level and b_level != "all":
        query = query.filter(QuestionDB.bloom_level == b_level)
    if textbookName:
        query = query.filter(QuestionDB.textbook_name.ilike(f"%{textbookName}%"))

    if search:
        query = query.filter(
            (QuestionDB.question_text.ilike(f"%{search}%")) |
            (QuestionDB.chapter.ilike(f"%{search}%"))
        )

    query = query.order_by(desc(QuestionDB.created_at))
    if offset:
        query = query.offset(offset)
    if limit:
        query = query.limit(limit)

    items = query.all()
    return [format_question_response(q) for q in items]


@router.post(
    "/questions",
    status_code=status.HTTP_201_CREATED,
    tags=["quanta_tool"],
    description="Tạo mới một câu hỏi trắc nghiệm vào Ngân hàng câu hỏi giảng viên.",
)
def create_question(
    payload: QuestionCreateSchema,
    current_user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    qid = payload.id or f"q-{uuid.uuid4().hex[:8]}"
    options_data = [opt.model_dump() for opt in payload.options]

    new_q = QuestionDB(
        id=qid,
        document_id=payload.documentId or payload.document_id,
        source_chunk_id=payload.get_source_chunk_id(),
        textbook_name=payload.get_textbook_name(),
        chapter=payload.chapter or "Chương 1",
        bloom_level=payload.get_bloom_level(),
        question_text=payload.get_question_text(),
        options=options_data,
        correct_answer_id=payload.get_correct_answer_id(),
        explanation=payload.explanation or "",
        confidence_score=payload.get_confidence_score(),
        status=payload.status or "pending",
        image_url=payload.get_image_url(),
        has_formula=payload.get_has_formula(),
        image_caption=payload.get_image_caption(),
        extra_metadata=_merge_question_extra_metadata({}, payload) or None,
        created_by=payload.created_by or current_user_id
    )
    db.add(new_q)
    db.commit()
    db.refresh(new_q)
    return format_question_response(new_q)


@router.get("/questions/{question_id}", tags=["quanta_tool"])
def get_question(question_id: str, request: Request, db: Session = Depends(get_db)):
    _reject_if_student_request(request, "xem chi tiết câu hỏi trong Ngân hàng Giảng viên")
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi với ID tương ứng.")
    return format_question_response(q)


@router.put(
    "/questions/{question_id}",
    tags=["quanta_tool"],
    description="Cập nhật nội dung, đáp án, giải thích hoặc mức độ Bloom của câu hỏi.",
)
def update_question(
    question_id: str, 
    payload: QuestionUpdateSchema, 
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
    x_user_id: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    """
    [SCRUM-58] Cập nhật câu hỏi và tự động ghi nhận vết chỉnh sửa của giảng viên vào exams.question_audit_logs.
    Tính toán diff chi tiết (field_changes), lưu previous_state/new_state và tạo change_summary.
    """
    _reject_if_student_request(request, "chỉnh sửa câu hỏi Ngân hàng Giảng viên")
    _assert_exam_staff_access(current_user, "chỉnh sửa câu hỏi Ngân hàng Giảng viên")
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        creator_uid = (
            payload.lecturer_id
            or payload.lecturerId
            or current_user.get("user_id")
            or x_user_id
            or get_optional_user_id(authorization=request.headers.get("Authorization"), x_user_id=x_user_id)
            or "lecturer"
        )
        opts_data = [opt.model_dump() for opt in (payload.options or [])]
        q = QuestionDB(
            id=question_id,
            source_chunk_id=payload.sourceChunkId or payload.source_chunk_id or "chunk-ai",
            textbook_name=payload.textbookName or payload.textbook_name or "Giáo trình chuẩn",
            chapter=payload.chapter or "Chương tổng hợp",
            bloom_level=payload.get_bloom_level() or "Thông hiểu",
            question_text=payload.get_question_text() or "",
            options=opts_data,
            correct_answer_id=payload.get_correct_answer_id() or "",
            explanation=payload.explanation or "",
            confidence_score=payload.get_confidence_score() or 95,
            status=payload.status or "pending",
            image_url=payload.imageUrl or payload.image_url,
            has_formula=bool(payload.hasFormula if payload.hasFormula is not None else payload.has_formula),
            image_caption=payload.imageCaption or payload.image_caption,
            extra_metadata=_merge_question_extra_metadata({}, payload) or None,
            created_by=creator_uid,
        )
        db.add(q)
        db.commit()
        db.refresh(q)
        return {
            "status": "success",
            "message": "Đã lưu và cập nhật câu hỏi mới vào CSDL.",
            "question": format_question_response(q),
        }

    # 1. Chụp lại snapshot trạng thái trước khi sửa
    previous_state = {
        "question": q.question_text,
        "options": q.options,
        "correctAnswerId": q.correct_answer_id,
        "explanation": q.explanation,
        "bloomLevel": q.bloom_level,
        "confidenceScore": q.confidence_score,
        "status": q.status
    }

    # 2. Phát hiện và ghi nhận các trường có thay đổi (field_changes)
    field_changes: Dict[str, Any] = {}
    changes_desc = []

    new_q_text = payload.get_question_text()
    if new_q_text is not None and new_q_text != q.question_text:
        field_changes["question"] = {"old": q.question_text, "new": new_q_text}
        changes_desc.append("nội dung câu hỏi")
        q.question_text = new_q_text

    if payload.options is not None:
        opts_dict = [opt.model_dump() for opt in payload.options]
        if opts_dict != q.options:
            field_changes["options"] = {"old": q.options, "new": opts_dict}
            changes_desc.append("các lựa chọn trả lời")
            q.options = opts_dict

    new_corr = payload.get_correct_answer_id()
    if new_corr is not None and new_corr != q.correct_answer_id:
        field_changes["correctAnswerId"] = {"old": q.correct_answer_id, "new": new_corr}
        changes_desc.append(f"đáp án đúng ({q.correct_answer_id} -> {new_corr})")
        q.correct_answer_id = new_corr

    if payload.explanation is not None and payload.explanation != q.explanation:
        field_changes["explanation"] = {"old": q.explanation, "new": payload.explanation}
        changes_desc.append("lời giải thích chi tiết")
        q.explanation = payload.explanation

    new_bloom = payload.get_bloom_level()
    if new_bloom is not None and new_bloom != q.bloom_level:
        field_changes["bloomLevel"] = {"old": q.bloom_level, "new": new_bloom}
        changes_desc.append(f"mức nhận thức Bloom ({q.bloom_level} -> {new_bloom})")
        q.bloom_level = new_bloom

    new_conf = payload.get_confidence_score()
    if new_conf is not None and new_conf != q.confidence_score:
        field_changes["confidenceScore"] = {"old": q.confidence_score, "new": new_conf}
        q.confidence_score = new_conf

    new_img = payload.imageUrl if payload.imageUrl is not None else payload.image_url
    if new_img is not None and new_img != q.image_url:
        field_changes["image_url"] = {"old": q.image_url, "new": new_img}
        changes_desc.append("hình vẽ sơ đồ")
        q.image_url = new_img

    new_formula = payload.hasFormula if payload.hasFormula is not None else payload.has_formula
    if new_formula is not None and new_formula != q.has_formula:
        field_changes["has_formula"] = {"old": q.has_formula, "new": new_formula}
        changes_desc.append("cờ công thức LaTeX")
        q.has_formula = new_formula

    new_caption = payload.imageCaption if payload.imageCaption is not None else payload.image_caption
    if new_caption is not None and new_caption != q.image_caption:
        field_changes["image_caption"] = {"old": q.image_caption, "new": new_caption}
        changes_desc.append("chú thích hình vẽ")
        q.image_caption = new_caption

    old_meta = dict(q.extra_metadata) if isinstance(q.extra_metadata, dict) else {}
    merged_meta = _merge_question_extra_metadata(old_meta, payload)
    if merged_meta != old_meta:
        field_changes["extra_metadata"] = {"old": old_meta, "new": merged_meta}
        changes_desc.append("cấu trúc đa định dạng")
        q.extra_metadata = merged_meta or None

    # 3. Snapshot trạng thái mới
    new_state = {
        "question": q.question_text,
        "options": q.options,
        "correctAnswerId": q.correct_answer_id,
        "explanation": q.explanation,
        "bloomLevel": q.bloom_level,
        "confidenceScore": q.confidence_score,
        "status": q.status
    }

    # 4. Xác định action & tạo change summary
    if payload.action:
        action_name = payload.action
    elif "bloomLevel" in field_changes and len(field_changes) == 1:
        action_name = "update_bloom"
    else:
        action_name = "inline_edit"

    if changes_desc:
        summary = f"Giảng viên chỉnh sửa {', '.join(changes_desc)}"
    else:
        summary = "Hiệu chỉnh và xác nhận nội dung câu hỏi"

    # 5. Lưu vào question_audit_logs
    lecturer = payload.get_lecturer_id() or x_user_id or get_optional_user_id(authorization=request.headers.get("Authorization"), x_user_id=x_user_id) or "lecturer"
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    record_question_audit_log(
        db=db,
        question_id=q.id,
        lecturer_id=lecturer,
        action=action_name,
        previous_state=previous_state,
        new_state=new_state,
        change_summary=summary,
        field_changes=field_changes,
        edit_reason=payload.get_edit_reason(),
        ip_address=client_ip,
        user_agent=user_agent
    )

    q.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(q)
    return format_question_response(q)
