# -*- coding: utf-8 -*-
"""Workspace sync and internal exam inspection endpoints."""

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



@router.get("/exams/workspace/sync")
@router.get("/api/v1/exams/workspace/sync")
def get_workspace_sync(
    user_id: Optional[str] = Query(None),
    owner_ids: Optional[str] = Query(None),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Lấy trạng thái câu hỏi & cấu hình đề thi đang làm dở theo tài khoản để đồng bộ xuyên trình duyệt."""
    _assert_exam_staff_access(current_user, "đồng bộ không gian soạn đề Giảng viên")
    aliases = _resolve_exam_owner_aliases(
        current_user,
        x_user_email=x_user_email,
        x_internal_gateway_secret=x_internal_gateway_secret,
        x_forwarded_host=x_forwarded_host,
        owner_ids_csv=owner_ids,
        explicit_user_id=user_id,
    )
    if not aliases:
        return {"questions": [], "examMeta": None, "updatedAtMs": 0, "source": "empty"}

    lower_aliases = [a.lower() for a in aliases]
    sync_row = (
        db.query(UserWorkspaceSyncDB)
        .filter(func.lower(UserWorkspaceSyncDB.user_id).in_(lower_aliases))
        .order_by(desc(UserWorkspaceSyncDB.updated_at_ms))
        .first()
    )
    if sync_row:
        qs = sync_row.questions_json
        if isinstance(qs, str):
            try:
                qs = json.loads(qs or "[]")
            except Exception:
                qs = []
        meta = sync_row.exam_meta_json
        if isinstance(meta, str):
            try:
                meta = json.loads(meta or "null")
            except Exception:
                meta = None
        if isinstance(qs, list) and (len(qs) > 0 or (sync_row.updated_at_ms or 0) > 0):
            return {
                "questions": qs,
                "examMeta": meta,
                "updatedAtMs": int(sync_row.updated_at_ms or 0),
                "source": "workspace",
            }

    # Fallback: Nếu tài khoản chưa từng sync workspace nhưng đã có đề lưu trong ExamDB
    latest_exam = (
        db.query(ExamDB)
        .filter(func.lower(ExamDB.user_id).in_(lower_aliases))
        .order_by(desc(ExamDB.created_at))
        .first()
    )
    if latest_exam:
        snap = getattr(latest_exam, "questions_snapshot", None)
        if isinstance(snap, str):
            try:
                snap = json.loads(snap or "[]")
            except Exception:
                snap = []
        fallback_qs = snap if isinstance(snap, list) and len(snap) > 0 else []
        if not fallback_qs and latest_exam.selected_question_ids:
            q_ids = latest_exam.selected_question_ids
            q_rows = db.query(QuestionDB).filter(QuestionDB.id.in_(q_ids)).all()
            q_map = {q.id: format_question_response(q) for q in q_rows}
            fallback_qs = [q_map[qid] for qid in q_ids if qid in q_map]
        if fallback_qs:
            return {
                "questions": fallback_qs,
                "examMeta": {
                    "examTitle": latest_exam.title,
                    "subjectName": latest_exam.subject,
                    "facultyName": latest_exam.faculty,
                    "universityName": latest_exam.university,
                    "examDuration": latest_exam.duration_minutes,
                    "examCodeCount": len(latest_exam.exam_codes or []) or 4,
                },
                "updatedAtMs": int(latest_exam.created_at.timestamp() * 1000) if latest_exam.created_at else 1,
                "source": "saved_exam",
            }

    return {"questions": [], "examMeta": None, "updatedAtMs": 0, "source": "empty"}


@router.put("/exams/workspace/sync")
@router.put("/api/v1/exams/workspace/sync")
def upsert_workspace_sync(
    payload: WorkspaceSyncRequest,
    user_id: Optional[str] = Query(None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Lưu trạng thái câu hỏi & cấu hình đề thi đang làm dở của giảng viên lên DB để đồng bộ mọi trình duyệt."""
    _assert_exam_staff_access(current_user, "lưu đồng bộ không gian soạn đề Giảng viên")
    target_uid = (current_user.get("user_id") or user_id or "").strip()
    if not target_uid:
        raise HTTPException(status_code=400, detail="Thiếu mã người dùng để đồng bộ.")

    now_ms = int(datetime.now(timezone.utc).replace(tzinfo=None).timestamp() * 1000)
    incoming_ms = int(payload.clientUpdatedAt or now_ms)
    row = db.query(UserWorkspaceSyncDB).filter(UserWorkspaceSyncDB.user_id == target_uid).first()
    if row:
        if payload.questions is not None:
            row.questions_json = payload.questions
        if payload.examMeta is not None:
            row.exam_meta_json = payload.examMeta
        row.updated_at_ms = max(incoming_ms, int(row.updated_at_ms or 0) + 1) if payload.clientUpdatedAt is None else incoming_ms
        row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        row = UserWorkspaceSyncDB(
            user_id=target_uid,
            questions_json=payload.questions if payload.questions is not None else [],
            exam_meta_json=payload.examMeta,
            updated_at_ms=incoming_ms,
            updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        db.add(row)
    db.commit()
    return {
        "status": "ok",
        "updatedAtMs": int(row.updated_at_ms or 0),
        "questionCount": len(row.questions_json or []),
    }


@router.get("/exams/internal/inspect")
@router.get("/api/v1/exams/internal/inspect")
def internal_inspect_exam(
    exam_id: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=500),
    fallback_latest: bool = Query(False),
    owner_ids: Optional[str] = Query(None),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """API nội bộ cho ai-service tra cứu chi tiết đề thi, câu hỏi và đáp án theo ID hoặc từ khóa."""
    if not _is_trusted_gateway(x_internal_gateway_secret):
        raise HTTPException(status_code=403, detail="Forbidden: Invalid internal gateway secret.")
    role = _assert_exam_staff_access(current_user, "xem chi tiết đề thi Giảng viên")
    if x_forwarded_host and role not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Forbidden: Internal exam inspect endpoint.")

    aliases = _resolve_exam_owner_aliases(
        current_user,
        x_user_email=x_user_email,
        x_internal_gateway_secret=x_internal_gateway_secret,
        x_forwarded_host=x_forwarded_host,
        owner_ids_csv=owner_ids,
    )
    lower_aliases = [a.lower() for a in aliases]

    base_q = db.query(ExamDB)
    if role == "lecturer" and lower_aliases:
        base_q = base_q.filter(func.lower(ExamDB.user_id).in_(lower_aliases))

    matched_exams: List[ExamDB] = []
    clean_eid = (exam_id or "").strip()
    clean_kw = (keyword or "").strip()
    if clean_eid:
        ex_one = base_q.filter(ExamDB.id == clean_eid).first()
        if ex_one:
            matched_exams = [ex_one]
    elif clean_kw:
        candidates = base_q.order_by(desc(ExamDB.created_at)).limit(80).all()
        kw_norm = _strip_accents_exam(clean_kw)
        kw_toks = [t for t in re.split(r"[^a-z0-9]+", kw_norm) if len(t) >= 2]
        scored: List[tuple] = []
        for idx, cand in enumerate(candidates):
            hay = _strip_accents_exam(f"{cand.title or ''} {cand.subject or ''}")
            if not hay:
                continue
            if kw_norm == hay:
                sc = 1.0
            elif kw_norm in hay:
                sc = 0.9
            elif kw_toks:
                hits = sum(1 for t in kw_toks if t in hay)
                cov = hits / len(kw_toks)
                sc = cov * 0.85 if (hits >= (1 if len(kw_toks) <= 1 else 2) and cov >= 0.55) else 0.0
            else:
                sc = 0.0
            if sc > 0.0:
                scored.append((-sc, idx, cand))
        scored.sort(key=lambda x: (x[0], x[1]))
        matched_exams = [x[2] for x in scored[:5]]
    elif fallback_latest:
        ex_latest = base_q.order_by(desc(ExamDB.created_at)).first()
        if ex_latest:
            matched_exams = [ex_latest]

    if not matched_exams:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi gói đề thi.")

    exam = matched_exams[0]
    res = format_exam_response(exam)
    variants = (
        db.query(ExamVariantDB)
        .filter(ExamVariantDB.exam_id == exam.id)
        .order_by(ExamVariantDB.exam_code.asc())
        .limit(6)
        .all()
    )
    variant_list = [
        {
            "id": v.id,
            "examCode": v.exam_code,
            "questionSequence": v.question_sequence if isinstance(v.question_sequence, list) else json.loads(v.question_sequence or "[]"),
            "answerKey": v.answer_keys if isinstance(v.answer_keys, list) else json.loads(v.answer_keys or "[]"),
        }
        for v in variants
    ]
    answer_keys = variant_list[0]["answerKey"][:limit] if variant_list else []
    variant_codes = [v["examCode"] for v in variant_list if v.get("examCode")]

    detailed_qs: List[Dict[str, Any]] = []
    q_ids = res.get("selectedQuestionIds", [])
    if q_ids:
        sub_ids = [str(qid) for qid in q_ids[:limit] if qid]
        if sub_ids:
            q_rows = db.query(QuestionDB).filter(QuestionDB.id.in_(sub_ids)).all()
            q_map = {q.id: _format_inspect_question_item(q) for q in q_rows}
            detailed_qs = [q_map[qid] for qid in sub_ids if qid in q_map]
    if not detailed_qs:
        snap = getattr(exam, "questions_snapshot", None)
        if isinstance(snap, str):
            try:
                snap = json.loads(snap or "[]")
            except Exception:
                snap = []
        if isinstance(snap, list):
            detailed_qs = [_format_inspect_question_item(q) for q in snap[:limit] if isinstance(q, dict)]

    exam_codes = res.get("examCodes") or variant_codes
    total_questions = len(q_ids) if q_ids else len(detailed_qs)

    return {
        "exam": {
            "id": exam.id,
            "userId": exam.user_id,
            "title": exam.title,
            "subject": exam.subject,
            "faculty": exam.faculty,
            "university": exam.university,
            "durationMinutes": exam.duration_minutes,
            "format": exam.format,
            "createdAt": res.get("createdAt"),
            "examCodes": exam_codes,
            "totalQuestions": total_questions,
        },
        "questions": detailed_qs,
        "answerKeys": answer_keys,
        "variants": variant_list,
        "otherMatches": [
            {"id": m.id, "title": m.title, "subject": m.subject}
            for m in matched_exams[1:]
        ],
    }
