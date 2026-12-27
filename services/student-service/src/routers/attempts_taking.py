# -*- coding: utf-8 -*-
"""Student attempt start/resume and save progress routes."""

from __future__ import annotations

import json
import logging
import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..auth import assert_email_owner, require_actor
from ..database import get_db
from ..models import StudentAttemptDB, StudyAssignmentDB, StudyGroupDB, StudyGroupMemberDB
from .assignments import _iso_z, compute_assignment_window_status
from .attempts_grading import (
    _compute_effective_deadline,
    _compute_server_timing,
    _strip_answer_fields,
    _utc_now_naive,
)

router = APIRouter(prefix="/student", tags=["StudentAttempts"])
logger = logging.getLogger("student-service.attempts")


def _load_saved_review_items(att: StudentAttemptDB, a: StudyAssignmentDB) -> List[Dict[str, Any]]:
    from .attempts import _load_saved_review_items as _fn
    return _fn(att, a)


class StartAttemptReq(BaseModel):
    student_id: Optional[str] = ""
    student_email: str
    student_name: Optional[str] = ""


class SaveAttemptReq(BaseModel):
    answers: Optional[Dict[str, str]] = None
    current_question_index: Optional[int] = None
    flagged_ids: Optional[List[str]] = None
    out_count: Optional[int] = None
    violation_event: Optional[Dict[str, Any]] = None


class SubmitAttemptReq(BaseModel):
    answers: Optional[Dict[str, str]] = None
    auto_submitted: Optional[bool] = False


@router.post("/assignments/{assignment_id}/start")
def start_or_resume_attempt(
    assignment_id: str,
    req: StartAttemptReq,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    actor_role = (actor.get("role") or "").strip().lower()
    if actor_role in ("lecturer", "head_of_department"):
        raise HTTPException(
            status_code=403,
            detail="Tài khoản Giảng viên không nộp bài với tư cách Sinh viên. Hãy sử dụng tính năng Giám sát / Thống kê lớp.",
        )
    assert_email_owner(actor, req.student_email)
    a = db.execute(select(StudyAssignmentDB).filter_by(id=assignment_id)).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài ôn tập / thi thử.")
    grp = db.execute(select(StudyGroupDB).filter_by(id=a.group_id)).scalar_one_or_none()
    if grp and grp.is_archived:
        raise HTTPException(status_code=403, detail="Nhóm học tập này đã đóng lưu trữ, không thể bắt đầu bài thi.")

    clean_email = (actor.get("email") or req.student_email).strip().lower()
    mem = db.execute(
        select(StudyGroupMemberDB).filter_by(group_id=a.group_id, student_email=clean_email, status="approved")
    ).scalar_one_or_none()
    if not mem:
        raise HTTPException(status_code=403, detail="Bạn chưa là thành viên được duyệt trong nhóm học tập này.")

    win = compute_assignment_window_status(a)
    if win == "upcoming":
        raise HTTPException(status_code=403, detail="Bài này chưa đến giờ mở. Vui lòng chờ đến thời gian quy định.")
    if win == "closed":
        raise HTTPException(status_code=403, detail="Bài này đã hết hạn mở.")

    existing_attempts = db.execute(
        select(StudentAttemptDB)
        .filter_by(assignment_id=assignment_id, student_email=clean_email)
        .order_by(desc(StudentAttemptDB.attempt_number))
    ).scalars().all()

    try:
        questions = json.loads(a.questions_snapshot_json or "[]")
    except Exception:
        questions = []

    in_prog = next((att for att in existing_attempts if att.status == "in_progress"), None)
    if in_prog:
        try:
            order_ids = json.loads(in_prog.question_order_json or "[]")
            ans_map = json.loads(in_prog.answers_json or "{}")
            flagged_ids = json.loads(in_prog.flagged_json or "[]")
        except (json.JSONDecodeError, TypeError):
            order_ids, ans_map, flagged_ids = [], {}, []
        q_by_id = {str(q.get("id") or f"q-{i}"): _strip_answer_fields(q, i) for i, q in enumerate(questions)}
        ordered_qs = [q_by_id[qid] for qid in order_ids if qid in q_by_id] or [
            _strip_answer_fields(q, i) for i, q in enumerate(questions)
        ]
        timing = _compute_server_timing(in_prog, a)
        return {
            "status": "success",
            "attempt": {
                "id": in_prog.id,
                "assignmentId": a.id,
                "title": a.title,
                "mode": a.mode,
                "attemptNumber": in_prog.attempt_number,
                "durationMinutes": a.duration_minutes,
                "startedAt": _iso_z(in_prog.started_at),
                **timing,
                "outCount": int(in_prog.out_count or 0),
                "flaggedIds": flagged_ids if isinstance(flagged_ids, list) else [],
                "currentQuestionIndex": max(1, int(in_prog.current_question_index or 1)),
                "answers": ans_map,
                "questions": ordered_qs,
                "allowAiHint": bool(a.allow_ai_hint),
            },
        }

    if any(att.status == "locked_by_admin" for att in existing_attempts):
        raise HTTPException(status_code=403, detail="Bài thi của bạn đã bị Quản trị viên khóa do vi phạm quy chế phòng thi.")

    submitted_count = sum(1 for att in existing_attempts if att.status in ("submitted", "auto_submitted", "locked_by_admin"))
    if a.max_attempts > 0 and submitted_count >= a.max_attempts:
        raise HTTPException(status_code=403, detail=f"Bạn đã dùng hết {a.max_attempts} lượt làm bài cho phép.")

    q_items = [_strip_answer_fields(q, i) for i, q in enumerate(questions)]
    if a.shuffle_questions:
        random.shuffle(q_items)
    if a.shuffle_options:
        for item in q_items:
            if isinstance(item.get("options"), list) and len(item["options"]) > 1:
                random.shuffle(item["options"])

    att = StudentAttemptDB(
        id=f"att-{uuid.uuid4().hex[:10]}",
        assignment_id=a.id,
        group_id=a.group_id,
        student_id=(req.student_id or "").strip(),
        student_email=clean_email,
        student_name=(req.student_name or clean_email.split("@")[0]).strip(),
        attempt_number=len(existing_attempts) + 1,
        status="in_progress",
        answers_json="{}",
        question_order_json=json.dumps([q["id"] for q in q_items]),
        total_questions=len(questions),
    )
    db.add(att)
    db.commit()
    db.refresh(att)
    timing = _compute_server_timing(att, a)
    return {
        "status": "success",
        "attempt": {
            "id": att.id,
            "assignmentId": a.id,
            "title": a.title,
            "mode": a.mode,
            "attemptNumber": att.attempt_number,
            "durationMinutes": a.duration_minutes,
            "startedAt": _iso_z(att.started_at),
            **timing,
            "outCount": 0,
            "flaggedIds": [],
            "currentQuestionIndex": 1,
            "answers": {},
            "questions": q_items,
            "allowAiHint": bool(a.allow_ai_hint),
        },
    }


@router.put("/attempts/{attempt_id}/save")
def save_attempt_progress(
    attempt_id: str,
    req: SaveAttemptReq,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    att = db.execute(select(StudentAttemptDB).filter_by(id=attempt_id)).scalar_one_or_none()
    if not att:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên làm bài.")
    assert_email_owner(actor, att.student_email)
    if att.status == "locked_by_admin":
        return {"status": "locked_by_admin", "locked": True, "detail": "Bài thi của bạn đã bị Quản trị viên khóa do vi phạm quy chế phòng thi."}
    if att.status != "in_progress":
        return {"status": "already_submitted"}

    a = db.execute(select(StudyAssignmentDB).filter_by(id=att.assignment_id)).scalar_one_or_none()
    now = _utc_now_naive()
    if a:
        eff_deadline = _compute_effective_deadline(att, a, grace_seconds=30)
        if eff_deadline and now > eff_deadline:
            raise HTTPException(
                status_code=409,
                detail="Đã quá thời hạn làm bài trên máy chủ. Không thể cập nhật thêm đáp án.",
            )

    if req.answers is not None:
        att.answers_json = json.dumps(req.answers, ensure_ascii=False)
    if req.current_question_index is not None and req.current_question_index >= 1:
        att.current_question_index = int(req.current_question_index)
    if req.flagged_ids is not None:
        att.flagged_json = json.dumps(req.flagged_ids, ensure_ascii=False)
    if req.violation_event:
        att.out_count = int(att.out_count or 0) + 1
        att.last_out_at = now
        try:
            logs = json.loads(att.violation_logs_json or "[]")
        except (json.JSONDecodeError, TypeError):
            logs = []
        logs.append({
            "type": str(req.violation_event.get("type") or "tab_blur"),
            "detail": str(req.violation_event.get("detail") or "Rời khỏi màn hình làm bài"),
            "questionIndex": int(req.violation_event.get("questionIndex") or att.current_question_index or 1),
            "at": _iso_z(now),
        })
        att.violation_logs_json = json.dumps(logs[-50:], ensure_ascii=False)
    elif req.out_count is not None:
        att.out_count = max(int(att.out_count or 0), int(req.out_count))

    att.updated_at = now
    db.commit()
    timing = _compute_server_timing(att, a) if a else {"serverNow": _iso_z(now), "deadlineAt": None, "remainingSeconds": None}
    return {"status": "success", "outCount": int(att.out_count or 0), **timing}
