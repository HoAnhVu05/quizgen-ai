# -*- coding: utf-8 -*-
"""Question review and batch approval endpoints."""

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



@router.post("/questions/batch-approve", tags=["quanta_tool"])
def batch_approve(
    payload: BatchApproveRequest, 
    request: Request,
    x_user_id: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    """[SCRUM-58] Phê duyệt hàng loạt câu hỏi và lưu vết audit log cho từng câu hỏi"""
    raw_ids = [str(qid).strip() for qid in (payload.get_ids() or []) if str(qid).strip()]
    target_ids = list(dict.fromkeys(raw_ids))
    if not target_ids:
        return {"message": "Không có câu hỏi nào cần phê duyệt.", "approvedIds": [], "skippedIds": []}

    lecturer = payload.lecturerId or x_user_id or get_optional_user_id(authorization=request.headers.get("Authorization"), x_user_id=x_user_id) or "lecturer"
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    # Chỉ ghi audit log & update đối với các câu hỏi thực sự tồn tại trong bảng questions để tránh FK violation (500)
    existing_ids = {
        row[0]
        for row in db.query(QuestionDB.id).filter(QuestionDB.id.in_(target_ids)).all()
    }
    valid_ids = [qid for qid in target_ids if qid in existing_ids]
    skipped_ids = [qid for qid in target_ids if qid not in existing_ids]

    for qid in valid_ids:
        record_question_audit_log(
            db=db,
            question_id=qid,
            lecturer_id=lecturer,
            action="approve",
            previous_state={"status": "pending"},
            new_state={"status": "approved"},
            change_summary="Phê duyệt hàng loạt qua giao diện thẩm định Khảo thí",
            field_changes={"status": {"old": "pending", "new": "approved"}},
            edit_reason="Phê duyệt hàng loạt theo ma trận đề thi",
            ip_address=client_ip,
            user_agent=user_agent
        )

    updated_count = 0
    if valid_ids:
        updated_count = db.query(QuestionDB).filter(
            QuestionDB.id.in_(valid_ids)
        ).update({"status": "approved", "updated_at": datetime.now(timezone.utc).replace(tzinfo=None)}, synchronize_session=False)

    db.commit()
    return {
        "message": f"Đã phê duyệt thành công {updated_count} câu hỏi.",
        "approvedIds": valid_ids,
        "skippedIds": skipped_ids,
    }

@router.patch(
    "/questions/{question_id}/status",
    tags=["quanta_tool"],
    description="Cập nhật trạng thái phê duyệt câu hỏi (pending, approved, rejected).",
)
def update_status(
    question_id: str, 
    payload: QuestionStatusUpdate, 
    request: Request,
    x_user_id: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    """[SCRUM-58] Cập nhật trạng thái câu hỏi và ghi nhận audit log"""
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Câu hỏi không tồn tại.")

    old_status = q.status
    q.status = payload.status
    q.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

    # Xác định action
    if payload.status == "approved":
        act_action = "approve"
        summary = f"Phê duyệt câu hỏi kiểm định (từ '{old_status}' sang 'approved')"
    elif payload.status == "rejected":
        act_action = "reject"
        summary = f"Từ chối câu hỏi kiểm định (từ '{old_status}' sang 'rejected')"
    else:
        act_action = "status_change"
        summary = f"Chuyển trạng thái câu hỏi từ '{old_status}' sang '{payload.status}'"

    lecturer = payload.lecturer_id or payload.lecturerId or x_user_id or get_optional_user_id(authorization=request.headers.get("Authorization"), x_user_id=x_user_id) or "lecturer"
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    # Ghi nhận vết khảo thí
    record_question_audit_log(
        db=db,
        question_id=q.id,
        lecturer_id=lecturer,
        action=act_action,
        previous_state={"status": old_status},
        new_state={"status": q.status},
        change_summary=summary,
        field_changes={"status": {"old": old_status, "new": q.status}},
        edit_reason=payload.reason,
        ip_address=client_ip,
        user_agent=user_agent
    )

    # Ghi nhật ký hệ thống chung nếu approved
    if payload.status == "approved":
        try:
            act = SystemActivityDB(
                id=f"act-{datetime.now(timezone.utc).replace(tzinfo=None).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4]}",
                user_id=lecturer,
                action_type="approve_question",
                title="Phê duyệt câu hỏi kiểm định",
                detail=f"Đã duyệt câu hỏi: {q.question_text[:50]}...",
                icon_name="CheckCircle2",
                badge_color="text-emerald-400 bg-emerald-500/10 border-emerald-500/20"
            )
            db.add(act)
        except Exception as act_err:
            logger.warning("[EXAM-SERVICE] Failed to record approve activity: %s", act_err)

    db.commit()
    db.refresh(q)
    return {"message": "Cập nhật trạng thái thành công.", "question": format_question_response(q)}


@router.post("/questions/{question_id}/review", tags=["quanta_tool"])
def review_question(
    question_id: str,
    payload: QuestionReviewRequest,
    request: Request,
    x_user_id: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    """[SCRUM-58] Endpoint khảo thí chuyên sâu cho giảng viên đánh giá, để lại nhận xét và điều chỉnh Bloom"""
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi.")

    old_status = q.status
    old_bloom = q.bloom_level
    field_changes: Dict[str, Any] = {}

    if payload.action == "approve":
        q.status = "approved"
        field_changes["status"] = {"old": old_status, "new": "approved"}
    elif payload.action == "reject":
        q.status = "rejected"
        field_changes["status"] = {"old": old_status, "new": "rejected"}

    new_bloom = payload.bloom_level or payload.bloomLevel
    if new_bloom and new_bloom != q.bloom_level:
        field_changes["bloomLevel"] = {"old": old_bloom, "new": new_bloom}
        q.bloom_level = new_bloom

    lecturer = payload.lecturer_id or payload.lecturerId or x_user_id or get_optional_user_id(authorization=request.headers.get("Authorization"), x_user_id=x_user_id) or "lecturer"
    reason = payload.edit_reason or payload.editReason or payload.comment or "Đánh giá chuyên môn từ giảng viên"
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    log_entry = record_question_audit_log(
        db=db,
        question_id=q.id,
        lecturer_id=lecturer,
        action=payload.action,
        previous_state={"status": old_status, "bloom_level": old_bloom},
        new_state={"status": q.status, "bloom_level": q.bloom_level},
        change_summary=f"Khảo thí viên thực hiện '{payload.action}' kèm nhận xét chuyên môn",
        field_changes=field_changes,
        edit_reason=reason,
        ip_address=client_ip,
        user_agent=user_agent
    )

    q.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(q)
    return {
        "status": "success",
        "question": format_question_response(q),
        "auditLog": format_audit_log_response(log_entry)
    }
