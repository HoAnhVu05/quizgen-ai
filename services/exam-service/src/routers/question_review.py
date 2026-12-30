# -*- coding: utf-8 -*-
"""Question review and batch approval endpoints."""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..exam_formatters import (
    _assert_exam_staff_access,
    _resolve_exam_owner_aliases,
    format_audit_log_response,
    format_question_response,
    record_question_audit_log,
)
from ..models import (
    BatchApproveRequest,
    QuestionDB,
    QuestionReviewRequest,
    QuestionStatusUpdate,
    SystemActivityDB,
)

logger = logging.getLogger("exam-service")
router = APIRouter()

_VALID_Q_STATUSES = ("pending", "approved", "rejected")
_VALID_REVIEW_ACTIONS = ("approve", "reject", "inline_edit", "regenerate", "update_bloom", "comment")


@router.post("/questions/batch-approve", tags=["quanta_tool"])
def batch_approve(
    payload: BatchApproveRequest,
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """[SCRUM-58] Phê duyệt hàng loạt câu hỏi và lưu vết audit log cho từng câu hỏi"""
    role = _assert_exam_staff_access(current_user, "phê duyệt hàng loạt câu hỏi")
    raw_ids = [str(qid).strip() for qid in (payload.get_ids() or []) if str(qid).strip()]
    target_ids = list(dict.fromkeys(raw_ids))
    if not target_ids:
        return {"message": "Không có câu hỏi nào cần phê duyệt.", "approvedIds": [], "skippedIds": []}

    lecturer = str(current_user["user_id"])
    lower_aliases = {a.lower() for a in _resolve_exam_owner_aliases(current_user)}
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    existing_rows = db.query(QuestionDB.id, QuestionDB.created_by).filter(QuestionDB.id.in_(target_ids)).all()
    if role == "lecturer":
        for _qid, owner in existing_rows:
            if owner and str(owner).strip().lower() not in lower_aliases:
                raise HTTPException(status_code=403, detail="Bạn không có quyền phê duyệt câu hỏi của giảng viên khác.")
    existing_ids = {row[0] for row in existing_rows}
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
            user_agent=user_agent,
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
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """[SCRUM-58] Cập nhật trạng thái câu hỏi và ghi nhận audit log"""
    role = _assert_exam_staff_access(current_user, "cập nhật trạng thái câu hỏi")
    if payload.status not in _VALID_Q_STATUSES:
        raise HTTPException(status_code=400, detail=f"Trạng thái không hợp lệ. Chỉ chấp nhận: {', '.join(_VALID_Q_STATUSES)}.")
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Câu hỏi không tồn tại.")
    lower_aliases = {a.lower() for a in _resolve_exam_owner_aliases(current_user)}
    if role == "lecturer" and q.created_by and str(q.created_by).strip().lower() not in lower_aliases:
        raise HTTPException(status_code=403, detail="Bạn không có quyền cập nhật câu hỏi của giảng viên khác.")

    old_status = q.status
    q.status = payload.status
    q.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

    if payload.status == "approved":
        act_action = "approve"
        summary = f"Phê duyệt câu hỏi kiểm định (từ '{old_status}' sang 'approved')"
    elif payload.status == "rejected":
        act_action = "reject"
        summary = f"Từ chối câu hỏi kiểm định (từ '{old_status}' sang 'rejected')"
    else:
        act_action = "status_change"
        summary = f"Chuyển trạng thái câu hỏi từ '{old_status}' sang '{payload.status}'"

    lecturer = str(current_user["user_id"])
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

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
        user_agent=user_agent,
    )

    if payload.status == "approved":
        try:
            act = SystemActivityDB(
                id=f"act-{datetime.now(timezone.utc).replace(tzinfo=None).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4]}",
                user_id=lecturer,
                action_type="approve_question",
                title="Phê duyệt câu hỏi kiểm định",
                detail=f"Đã duyệt câu hỏi: {q.question_text[:50]}...",
                icon_name="CheckCircle2",
                badge_color="text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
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
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """[SCRUM-58] Endpoint khảo thí chuyên sâu cho giảng viên đánh giá, để lại nhận xét và điều chỉnh Bloom"""
    role = _assert_exam_staff_access(current_user, "thẩm định câu hỏi")
    if payload.action not in _VALID_REVIEW_ACTIONS:
        raise HTTPException(status_code=400, detail=f"Hành động review không hợp lệ. Chỉ chấp nhận: {', '.join(_VALID_REVIEW_ACTIONS)}.")
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi.")
    lower_aliases = {a.lower() for a in _resolve_exam_owner_aliases(current_user)}
    if role == "lecturer" and q.created_by and str(q.created_by).strip().lower() not in lower_aliases:
        raise HTTPException(status_code=403, detail="Bạn không có quyền thẩm định câu hỏi của giảng viên khác.")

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

    lecturer = str(current_user["user_id"])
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
        user_agent=user_agent,
    )

    q.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(q)
    return {
        "status": "success",
        "question": format_question_response(q),
        "auditLog": format_audit_log_response(log_entry),
    }
