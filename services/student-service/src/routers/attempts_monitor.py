# -*- coding: utf-8 -*-
"""Student attempt live-monitor, lock, abort, and submit routes."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import desc, select, update
from sqlalchemy.orm import Session

from ..auth import assert_email_owner, require_actor, require_staff_actor
from ..database import get_db
from ..models import StudentAttemptDB, StudyAssignmentDB, StudyGroupMemberDB
from .assignments import _iso_z
from .attempts_taking import _load_saved_review_items
from .attempts_grading import (
    _assert_assignment_staff_access,
    _can_view_score,
    _can_view_solutions,
    _compute_effective_deadline,
    _compute_exam_question_max_scores,
    _compute_server_timing,
    _grade_attempt,
    _normalize_question_type,
    _utc_now_naive,
)

router = APIRouter(prefix="/student", tags=["StudentAttempts"])
logger = logging.getLogger("student-service.attempts")


class SubmitAttemptReq(BaseModel):
    answers: Optional[Dict[str, str]] = None
    auto_submitted: Optional[bool] = False


@router.get("/assignments/{assignment_id}/live-monitor")
def live_monitor_assignment(
    assignment_id: str,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    """Giảng viên theo dõi tiến độ làm bài và cảnh báo thoát trang (SEB monitor) theo thời gian thực."""
    a = db.execute(select(StudyAssignmentDB).filter_by(id=assignment_id)).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài kiểm tra.")
    _assert_assignment_staff_access(actor, a, db)

    attempts = db.execute(
        select(StudentAttemptDB)
        .filter_by(assignment_id=assignment_id)
        .order_by(desc(StudentAttemptDB.updated_at), desc(StudentAttemptDB.started_at))
    ).scalars().all()

    students = []
    active_count = 0
    submitted_count = 0
    warning_count = 0
    for att in attempts:
        try:
            ans_map = json.loads(att.answers_json or "{}")
        except Exception:
            ans_map = {}
        try:
            flagged = json.loads(att.flagged_json or "[]")
        except Exception:
            flagged = []
        try:
            logs = json.loads(att.violation_logs_json or "[]")
        except Exception:
            logs = []

        out_cnt = int(att.out_count or 0)
        if att.status == "in_progress":
            active_count += 1
        else:
            submitted_count += 1
        if out_cnt > 0:
            warning_count += 1

        students.append({
            "attemptId": att.id,
            "studentName": att.student_name or att.student_email.split("@")[0],
            "studentEmail": att.student_email,
            "attemptNumber": att.attempt_number,
            "status": att.status,
            "currentQuestionIndex": int(att.current_question_index or 1),
            "answeredCount": len([v for v in ans_map.values() if str(v).strip()]),
            "totalQuestions": int(att.total_questions or 0),
            "flaggedCount": len(flagged),
            "outCount": out_cnt,
            "hasWarning": out_cnt > 0,
            "lastOutAt": _iso_z(att.last_out_at),
            "violations": logs[-10:],
            "score": att.score,
            "startedAt": _iso_z(att.started_at),
            "updatedAt": _iso_z(att.updated_at or att.started_at),
        })

    return {
        "status": "success",
        "assignment": {
            "id": a.id,
            "title": a.title,
            "mode": a.mode,
            "durationMinutes": a.duration_minutes,
        },
        "summary": {
            "total": len(students),
            "activeCount": active_count,
            "submittedCount": submitted_count,
            "warningCount": warning_count,
        },
        "students": students,
    }


@router.post("/attempts/{attempt_id}/lock")
def lock_student_attempt(
    attempt_id: str,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    """Admin hoặc Giảng viên chủ nhiệm khóa bài thi của thí sinh ngay lập tức khi vượt ngưỡng vi phạm SEB (> 2 lần)."""
    att = db.execute(select(StudentAttemptDB).filter_by(id=attempt_id)).scalar_one_or_none()
    if not att:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên làm bài.")
    a = db.execute(select(StudyAssignmentDB).filter_by(id=att.assignment_id)).scalar_one_or_none()
    if a:
        _assert_assignment_staff_access(actor, a, db)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if a:
        try:
            questions = json.loads(a.questions_snapshot_json or "[]")
            ans_map = json.loads(att.answers_json or "{}")
        except Exception:
            questions, ans_map = [], {}
        essay_mode = getattr(a, "essay_grading_mode", "ai") or "ai"
        score, correct_count, review_items = _grade_attempt(questions, ans_map, essay_grading_mode=essay_mode)
        att.score = score
        att.correct_count = correct_count
        att.total_questions = len(questions)
        att.review_json = json.dumps(review_items, ensure_ascii=False)
    att.status = "locked_by_admin"
    if not att.submitted_at:
        att.submitted_at = now
    att.updated_at = now
    try:
        logs = json.loads(att.violation_logs_json or "[]")
    except Exception:
        logs = []
    logs.append({
        "type": "locked_by_admin",
        "detail": "Quản trị viên đã khóa bài thi do vi phạm quy chế phòng thi",
        "questionIndex": int(att.current_question_index or 1),
        "at": _iso_z(now),
    })
    att.violation_logs_json = json.dumps(logs[-50:], ensure_ascii=False)
    db.commit()
    return {
        "status": "success",
        "attemptStatus": "locked_by_admin",
        "score": att.score,
    }


@router.delete("/attempts/{attempt_id}")
def abort_practice_attempt(
    attempt_id: str,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    """Hủy phiên ôn luyện đang làm dở (chỉ áp dụng cho chế độ practice) để không tính là 1 lượt làm bài."""
    att = db.execute(select(StudentAttemptDB).filter_by(id=attempt_id)).scalar_one_or_none()
    if not att:
        return {"status": "aborted"}
    assert_email_owner(actor, att.student_email)
    a = db.execute(select(StudyAssignmentDB).filter_by(id=att.assignment_id)).scalar_one_or_none()
    if a and (a.mode or "practice") != "practice":
        raise HTTPException(status_code=403, detail="Không thể hủy bỏ bài thi thử đang làm.")
    if att.status != "in_progress":
        raise HTTPException(status_code=400, detail="Bài làm đã được nộp, không thể hủy.")
    db.delete(att)
    db.commit()
    return {"status": "aborted"}


@router.post("/attempts/{attempt_id}/submit")
def submit_attempt(
    attempt_id: str,
    req: SubmitAttemptReq,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    att = db.execute(select(StudentAttemptDB).filter_by(id=attempt_id)).scalar_one_or_none()
    if not att:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên làm bài.")
    assert_email_owner(actor, att.student_email)
    if att.status == "locked_by_admin":
        raise HTTPException(status_code=423, detail="Bài thi của bạn đã bị Quản trị viên khóa do vi phạm quy chế phòng thi.")
    a = db.execute(select(StudyAssignmentDB).filter_by(id=att.assignment_id)).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài giao.")

    essay_mode = getattr(a, "essay_grading_mode", "ai") or "ai"

    def _build_submit_response(row: StudentAttemptDB, items: List[Dict[str, Any]], duplicate: bool = False):
        pending_manual = any(bool(it.get("manualPending")) for it in items)
        can_score = False if pending_manual else _can_view_score(a)
        can_view = _can_view_solutions(a)
        return {
            "status": "success",
            "alreadySubmitted": duplicate,
            "result": {
                "attemptId": row.id,
                "score": row.score if can_score else None,
                "correctCount": row.correct_count if can_score else None,
                "totalQuestions": row.total_questions,
                "durationSeconds": row.duration_seconds,
                "canViewScore": can_score,
                "canViewSolutions": can_view,
                "pendingManualGrading": pending_manual,
                "essayGradingMode": essay_mode,
                "resultPolicy": a.result_policy,
                "reviewItems": items if can_view else [],
            },
        }

    # Chống nộp đúp idempotent: đã nộp thì trả nguyên kết quả cũ (không ghi đè, không gọi lại Gemini)
    if att.status in ("submitted", "auto_submitted"):
        existing_items = _load_saved_review_items(att, a)
        return _build_submit_response(att, existing_items, duplicate=True)

    now = _utc_now_naive()
    eff_deadline = _compute_effective_deadline(att, a, grace_seconds=30)
    is_late = bool(eff_deadline and now > eff_deadline)

    # Atomic claim chuyển trạng thái in_progress -> submitted/auto_submitted
    target_status = "auto_submitted" if (req.auto_submitted or is_late) else "submitted"
    claim_res = db.execute(
        update(StudentAttemptDB)
        .where(StudentAttemptDB.id == attempt_id, StudentAttemptDB.status == "in_progress")
        .values(status=target_status, submitted_at=now, updated_at=now)
    )
    if (claim_res.rowcount or 0) == 0:
        db.rollback()
        refreshed = db.execute(select(StudentAttemptDB).filter_by(id=attempt_id)).scalar_one_or_none()
        if refreshed and refreshed.status in ("submitted", "auto_submitted"):
            return _build_submit_response(refreshed, _load_saved_review_items(refreshed, a), duplicate=True)
        raise HTTPException(status_code=409, detail="Phiên làm bài đã được xử lý trước đó.")

    db.refresh(att)
    # Quá hạn thì KHÔNG ghi đè bằng đáp án gửi trễ, chấm bằng bản đã lưu cuối cùng hợp lệ
    if req.answers is not None and not is_late:
        att.answers_json = json.dumps(req.answers, ensure_ascii=False)
    try:
        questions = json.loads(a.questions_snapshot_json or "[]")
        ans_map = json.loads(att.answers_json or "{}")
    except (json.JSONDecodeError, TypeError):
        questions, ans_map = [], {}

    score, correct_count, review_items = _grade_attempt(questions, ans_map, essay_grading_mode=essay_mode)
    att.score = score
    att.correct_count = correct_count
    att.total_questions = len(questions)
    att.review_json = json.dumps(review_items, ensure_ascii=False)
    if att.started_at:
        att.duration_seconds = max(0, int((now - att.started_at).total_seconds()))
    db.commit()
    return _build_submit_response(att, review_items, duplicate=False)
