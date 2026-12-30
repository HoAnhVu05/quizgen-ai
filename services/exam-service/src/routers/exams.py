# -*- coding: utf-8 -*-
"""Saved exam CRUD and download endpoints."""

from __future__ import annotations

import io
import json
import logging
import os
import re
import sys
import unicodedata
import uuid
import zipfile
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..exam_formatters import (
    _assert_exam_staff_access,
    _resolve_exam_owner_aliases,
    _upsert_exam_questions_to_db,
    _vn_now,
    format_exam_response,
    format_question_response,
)
from ..exporters.bundle_exporter import ExamBundleExporter
from ..exporters.pdf_exporter import PDFExamExporter
from ..exporters.qti_exporter import QTIExporter
from ..exporters.word_exporter import WordExamExporter
from ..models import CreateExamRecordRequest, ExamAuditLogDB, ExamDB, ExamVariantDB, QuestionDB, SystemActivityDB
from ..shuffler import ExamShuffler

logger = logging.getLogger("exam-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.post("/api/v1/exams/save", status_code=status.HTTP_201_CREATED)
@router.post("/exams/save", status_code=status.HTTP_201_CREATED)
@router.post("/save", status_code=status.HTTP_201_CREATED)
@router.post("/exams", status_code=status.HTTP_201_CREATED)
def save_exam_record(
    payload: CreateExamRecordRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    role = _assert_exam_staff_access(current_user, "lưu đề thi vào Kho Đề")
    owner_aliases = _resolve_exam_owner_aliases(current_user)
    eid = payload.id or f"exam-{uuid.uuid4().hex[:8]}"
    # Không tin userId giả mạo từ client khi không phải admin/super_admin
    if role in ("admin", "super_admin"):
        user_id = payload.get_user_id() or current_user["user_id"]
    else:
        user_id = str(current_user["user_id"])
    title = payload.get_title()
    subject = payload.get_subject()
    faculty = payload.get_faculty()
    university = payload.get_university()
    duration = payload.get_duration()
    codes = payload.get_exam_codes()
    q_ids = payload.get_question_ids()
    export_fmt = payload.format or "docx"

    # 1. Upsert bài thi đã kiểm duyệt vào DB exams.exams (tránh tạo bản ghi trùng khi xuất nhiều định dạng)
    resolved_questions = list(payload.questions) if payload.questions else []
    if resolved_questions:
        _upsert_exam_questions_to_db(db, resolved_questions, user_id, owner_aliases=owner_aliases, role=role)
    elif q_ids:
        db_q = db.query(QuestionDB).filter(QuestionDB.id.in_(q_ids))
        if role == "lecturer":
            db_q = db_q.filter(QuestionDB.created_by.in_(owner_aliases))
        db_qs = db_q.all()
        by_id = {q.id: format_question_response(q) for q in db_qs}
        resolved_questions = [by_id[qid] for qid in q_ids if qid in by_id]

    existing_exam = db.query(ExamDB).filter(ExamDB.id == eid).first()
    lower_aliases = {a.lower() for a in owner_aliases}
    if existing_exam and role == "lecturer" and str(existing_exam.user_id or "").strip().lower() not in lower_aliases:
        raise HTTPException(status_code=403, detail="Bạn không có quyền ghi đè đề thi của giảng viên khác.")
    if not resolved_questions and existing_exam and existing_exam.questions_snapshot:
        existing_snap = existing_exam.questions_snapshot
        if isinstance(existing_snap, str):
            try:
                existing_snap = json.loads(existing_snap or "[]")
            except Exception:
                existing_snap = []
        if isinstance(existing_snap, list) and existing_snap:
            resolved_questions = existing_snap
    if not resolved_questions:
        raise HTTPException(
            status_code=400,
            detail="Đề thi lưu kho bắt buộc phải có ít nhất 1 câu hỏi chi tiết (`questions` hoặc `selected_question_ids` hợp lệ).",
        )

    effective_q_ids = q_ids or [str(q.get("id") or "") for q in resolved_questions if isinstance(q, dict) and q.get("id")]
    if existing_exam:
        existing_exam.title = title
        existing_exam.subject = subject
        existing_exam.faculty = faculty
        existing_exam.university = university
        existing_exam.duration_minutes = duration
        existing_exam.exam_codes = codes
        existing_exam.selected_question_ids = effective_q_ids
        existing_exam.questions_snapshot = resolved_questions
        existing_exam.format = export_fmt
        new_exam = existing_exam
        db.query(ExamVariantDB).filter(ExamVariantDB.exam_id == eid).delete()
    else:
        new_exam = ExamDB(
            id=eid,
            user_id=user_id,
            title=title,
            subject=subject,
            faculty=faculty,
            university=university,
            duration_minutes=duration,
            exam_codes=codes,
            selected_question_ids=effective_q_ids,
            questions_snapshot=resolved_questions,
            format=export_fmt,
            created_at=datetime.now(timezone.utc).replace(tzinfo=None)
        )
        db.add(new_exam)

    # 2. Lưu chi tiết các biến thể mã đề vào DB exams.exam_variants
    variants_to_save = payload.variants
    if not variants_to_save and resolved_questions and len(codes) > 1:
        try:
            shuffled = ExamShuffler.generate_variants(
                questions=resolved_questions,
                exam_code_count=len(codes),
                base_exam_code=int(codes[0]) if codes[0].isdigit() else 101
            )
            variants_to_save = shuffled.get("variants", [])
        except Exception as e:
            print(f"[EXAM-SERVICE] Shuffler warning: {e}")

    if variants_to_save:
        for v in variants_to_save:
            var_id = f"var-{uuid.uuid4().hex[:8]}"
            var_code = str(v.get("examCode") or v.get("exam_code") or "101")
            var_questions = v.get("questions", [])
            q_seq = [q.get("id") for q in var_questions] if var_questions else q_ids
            ans_keys = v.get("answerKey") or v.get("answer_keys") or []
            
            db_variant = ExamVariantDB(
                id=var_id,
                exam_id=eid,
                exam_code=var_code,
                question_sequence=q_seq,
                options_permutation=[{q.get("id"): [opt.get("id") for opt in (q.get("options") or []) if isinstance(opt, dict)]} for q in var_questions if isinstance(q, dict)] if var_questions else [],
                answer_keys=ans_keys,
                created_at=datetime.now(timezone.utc).replace(tzinfo=None)
            )
            db.add(db_variant)

    # 3. Ghi log kiểm toán exam_audit_logs
    try:
        exam_audit = ExamAuditLogDB(
            id=f"exam-audit-{datetime.now(timezone.utc).replace(tzinfo=None).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4]}",
            exam_id=eid,
            user_id=user_id,
            action="create",
            details={"title": payload.title, "exam_codes": payload.get_exam_codes(), "question_count": len(payload.get_question_ids())},
            performed_at=datetime.now(timezone.utc).replace(tzinfo=None)
        )
        db.add(exam_audit)
    except Exception as audit_err:
        logger.warning("[EXAM-SERVICE] Failed to record exam audit log: %s", audit_err)

    # 4. Ghi log hoạt động khảo thí vào DB system_activities
    try:
        act_id = f"act-{uuid.uuid4().hex[:8]}"
        db.add(SystemActivityDB(
            id=act_id,
            user_id=user_id,
            action_type="save_exam",
            title=f"Lưu đề thi kiểm duyệt: {title}",
            detail=f"{subject} - {len(q_ids)} câu hỏi - {len(codes)} mã đề ({export_fmt.upper()})",
            icon_name="CheckCircle2",
            badge_color="text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
            created_at=datetime.now(timezone.utc).replace(tzinfo=None)
        ))
    except Exception as act_err:
        logger.warning("[EXAM-SERVICE] Failed to record save_exam activity: %s", act_err)

    db.commit()
    db.refresh(new_exam)

    return {
        "status": "success",
        "message": "Đã lưu bài thi đã kiểm duyệt thành công vào CSDL exams.exams.",
        "exam": format_exam_response(new_exam),
        "savedAt": new_exam.created_at.isoformat()
    }


@router.get(
    "/exams",
    tags=["quanta_tool"],
    description="Lấy danh sách các gói đề thi đã lưu của giảng viên.",
)
@router.get("/api/v1/exams")
def list_exams(
    user_id: Optional[str] = Query(None, description="Lọc theo mã định danh giảng viên"),
    keyword: Optional[str] = Query(None, description="Tìm kiếm đề thi theo tiêu đề hoặc môn học"),
    limit: int = Query(20, ge=1, le=100),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    role = _assert_exam_staff_access(current_user, "xem danh sách đề thi Giảng viên")
    query = db.query(ExamDB)
    
    # Giảng viên chỉ xem đề thi của chính mình; Admin / Trưởng bộ môn có thể lọc theo user_id hoặc xem tất cả
    if role == "lecturer":
        query = query.filter(ExamDB.user_id.in_(_resolve_exam_owner_aliases(current_user)))
    elif role in ("head_of_department", "admin", "super_admin"):
        if user_id:
            query = query.filter(ExamDB.user_id == user_id)
    else:
        query = query.filter(ExamDB.user_id.in_(_resolve_exam_owner_aliases(current_user)))
    ordered = query.order_by(desc(ExamDB.created_at))
    kw_clean = keyword.strip() if isinstance(keyword, str) else ""
    if kw_clean:
        def _fold(s: str) -> str:
            nfd = unicodedata.normalize("NFD", (s or "").lower())
            return "".join(c for c in nfd if unicodedata.category(c) != "Mn").replace("đ", "d")
        kw_f = _fold(kw_clean)
        all_rows = ordered.all()
        exams = [e for e in all_rows if kw_f in _fold(f"{e.title or ''} {e.subject or ''}")][:limit]
    else:
        exams = ordered.limit(limit).all()
    return [format_exam_response(e) for e in exams]

@router.get(
    "/exams/{exam_id}",
    tags=["quanta_tool"],
    description="Xem chi tiết gói đề thi gồm các mã đề biến thể, đáp án và câu hỏi.",
)
@router.get("/api/v1/exams/{exam_id}")
def get_exam(
    exam_id: str,
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = _assert_exam_staff_access(current_user, "xem chi tiết đề thi Giảng viên")
    exam = db.query(ExamDB).filter(ExamDB.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi gói đề thi.")
    owner_aliases = _resolve_exam_owner_aliases(
        current_user,
        x_user_email=x_user_email,
        x_internal_gateway_secret=x_internal_gateway_secret,
        x_forwarded_host=x_forwarded_host,
    )
    lower_aliases = {a.lower() for a in owner_aliases}
    if role == "lecturer" and str(exam.user_id or "").strip().lower() not in lower_aliases:
        raise HTTPException(status_code=403, detail="Bạn không có quyền xem chi tiết đề thi của giảng viên khác.")
    res = format_exam_response(exam)
    # Trả về chi tiết các biến thể mã đề và câu hỏi kèm theo để Frontend tái tạo trực quan
    variants = db.query(ExamVariantDB).filter(ExamVariantDB.exam_id == exam_id).all()
    res["variants"] = [
        {
            "id": v.id,
            "examCode": v.exam_code,
            "questionSequence": v.question_sequence if isinstance(v.question_sequence, list) else json.loads(v.question_sequence or "[]"),
            "answerKey": v.answer_keys if isinstance(v.answer_keys, list) else json.loads(v.answer_keys or "[]")
        }
        for v in variants
    ]
    snap = getattr(exam, "questions_snapshot", None)
    if isinstance(snap, str):
        try:
            snap = json.loads(snap or "[]")
        except Exception:
            snap = []
    if isinstance(snap, list) and len(snap) > 0:
        res["questions"] = snap
    else:
        q_ids = res.get("selectedQuestionIds", [])
        if q_ids:
            q_rows = db.query(QuestionDB).filter(QuestionDB.id.in_(q_ids)).all()
            q_map = {q.id: format_question_response(q) for q in q_rows}
            res["questions"] = [q_map[qid] for qid in q_ids if qid in q_map]
        else:
            res["questions"] = []
    return res

@router.delete(
    "/exams/{exam_id}",
    tags=["quanta_tool"],
    description="Xóa một gói đề thi đã lưu của giảng viên.",
)
@router.delete("/api/v1/exams/{exam_id}")
def delete_saved_exam(
    exam_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Xóa bản ghi gói đề thi với kiểm soát phân quyền (RBAC)."""
    role = _assert_exam_staff_access(current_user, "xóa đề thi Giảng viên")
    exam = db.query(ExamDB).filter(ExamDB.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài thi cần xóa.")

    lower_aliases = {a.lower() for a in _resolve_exam_owner_aliases(current_user)}
    if role == "lecturer" and str(exam.user_id or "").strip().lower() not in lower_aliases:
        raise HTTPException(status_code=403, detail="Bạn không có quyền xóa đề thi của giảng viên khác.")

    # Đợt C3: Ghi nhật ký xóa sang bảng độc lập `SystemActivityDB` (tránh lỗi FK CASCADE trên `exam_audit_logs.exam_id`)
    db.add(SystemActivityDB(
        id=f"act-del-{uuid.uuid4().hex[:8]}",
        user_id=str(current_user["user_id"]),
        action_type="delete_exam",
        title=f"Xóa gói đề thi: {exam.title or exam_id}",
        detail=f"{exam.subject or 'Đề thi'} (ID: {exam_id})",
        icon_name="Trash2",
        badge_color="text-rose-400 bg-rose-500/10 border-rose-500/20",
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
    ))
    db.delete(exam)
    db.commit()
    return {"status": "success", "message": f"Đã xóa thành công bài thi {exam_id}."}
