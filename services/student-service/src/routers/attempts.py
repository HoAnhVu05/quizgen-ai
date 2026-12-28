# -*- coding: utf-8 -*-
"""Student attempts router facade (review & my-attempts routes + sub-routers)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..auth import assert_email_owner, assert_group_owner, require_actor, require_staff_actor
from ..database import get_db
from ..models import StudentAttemptDB, StudyAssignmentDB, StudyGroupDB
from .assignments import _iso_z
from .attempts_grading import (
    _assert_assignment_staff_access,
    _can_view_score,
    _can_view_solutions,
    _compute_effective_deadline,
    _compute_exam_question_max_scores,
    _compute_server_timing,
    _extract_explicit_question_points,
    _grade_attempt,
    _normalize_options,
    _normalize_question_type,
    _normalize_short,
    _resolve_correct_answer,
    _resolve_question_max_score,
    _strip_answer_fields,
    _utc_now_naive,
)
from . import attempts_monitor as _monitor, attempts_taking as _taking

router = APIRouter(prefix="/student", tags=["StudentAttempts"])
logger = logging.getLogger("student-service.attempts")

def _load_saved_review_items(att: StudentAttemptDB, a: StudyAssignmentDB) -> List[Dict[str, Any]]:
    try:
        questions = json.loads(a.questions_snapshot_json or "[]")
    except Exception:
        questions = []
    q_by_id = {str(q.get("id") or f"q-{idx}"): q for idx, q in enumerate(questions)}

    try:
        saved = json.loads(att.review_json or "[]")
        if isinstance(saved, list) and len(saved) > 0:
            computed_maxes = _compute_exam_question_max_scores(questions) if questions else []
            total_q = len(questions) or len(saved)
            for idx, it in enumerate(saved):
                if isinstance(it, dict):
                    src_q = q_by_id.get(str(it.get("questionId") or f"q-{idx}")) or (questions[idx] if idx < len(questions) else {})
                    if not it.get("questionType") and src_q:
                        it["questionType"] = _normalize_question_type(src_q)
                    if not it.get("sectionTitle") and src_q:
                        it["sectionTitle"] = str(src_q.get("sectionTitle") or "")
                    if not it.get("maxScore"):
                        it["maxScore"] = computed_maxes[idx] if idx < len(computed_maxes) else _resolve_question_max_score(src_q or it, total_q)
                    if it.get("earnedScore") is None:
                        u = it.get("unitEarned")
                        if u is None:
                            u = float(it.get("aiEarnedRatio")) if isinstance(it.get("aiEarnedRatio"), (int, float)) else (1.0 if it.get("isCorrect") else 0.0)
                        it["earnedScore"] = round(float(u) * float(it["maxScore"]), 2)
                    if not it.get("essayRubric") and isinstance(src_q.get("essayRubric"), list):
                        it["essayRubric"] = src_q["essayRubric"]
            return saved
    except (json.JSONDecodeError, TypeError) as err:
        logger.warning("Failed to parse review_json for attempt %s: %s", att.id, err)
    try:
        ans_map = json.loads(att.answers_json or "{}")
    except Exception:
        ans_map = {}
    essay_mode = getattr(a, "essay_grading_mode", "ai") or "ai"
    _, _, items = _grade_attempt(questions, ans_map, essay_grading_mode=essay_mode)
    return items


class ManualGradeItem(BaseModel):
    score: float
    maxScore: Optional[float] = 10.0
    comment: Optional[str] = ""


class ManualGradeReq(BaseModel):
    grades: Dict[str, ManualGradeItem]


@router.post("/attempts/{attempt_id}/grade-manual")
def grade_attempt_manually(
    attempt_id: str,
    req: ManualGradeReq,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    """Giảng viên/Admin tự chấm điểm các câu tự luận (theo thang điểm) và cập nhật tổng điểm bài làm."""
    att = db.execute(select(StudentAttemptDB).filter_by(id=attempt_id)).scalar_one_or_none()
    if not att:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài làm.")
    a = db.execute(select(StudyAssignmentDB).filter_by(id=att.assignment_id)).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài giao.")
    _assert_assignment_staff_access(actor, a, db)

    review_items = _load_saved_review_items(att, a)
    try:
        questions_snap = json.loads(a.questions_snapshot_json or "[]")
    except Exception:
        questions_snap = []
    max_scores = _compute_exam_question_max_scores(questions_snap) if questions_snap else [round(10.0 / max(1, len(review_items)), 2)] * len(review_items)
    total_score = 0.0
    correct_count = 0

    for idx_item, item in enumerate(review_items):
        qid = str(item.get("questionId") or "")
        q_max = float(item.get("maxScore") or (max_scores[idx_item] if idx_item < len(max_scores) else round(10.0 / max(1, len(review_items)), 2)))
        item["maxScore"] = round(q_max, 2)
        if qid in req.grades:
            g = req.grades[qid]
            max_s = max(0.01, q_max)
            val_s = max(0.0, min(max_s, float(g.score)))
            ratio = round(val_s / max_s, 4)
            item["manualScore"] = round(val_s, 2)
            item["manualMaxScore"] = round(max_s, 2)
            item["manualScoreRatio"] = ratio
            item["manualComment"] = (g.comment or "").strip()
            item["manualPending"] = False
            item["unitEarned"] = ratio
            item["earnedScore"] = round(val_s, 2)
            item["isCorrect"] = ratio >= 0.5
            item["aiEarnedRatio"] = ratio
            if item["manualComment"]:
                item["aiFeedback"] = f"Giảng viên chấm {round(val_s, 2)}/{round(max_s, 2)}: {item['manualComment']}"
            else:
                item["aiFeedback"] = f"Giảng viên đã chấm: {round(val_s, 2)}/{round(max_s, 2)} điểm."

        unit = item.get("unitEarned")
        if unit is None:
            unit = float(item.get("aiEarnedRatio")) if isinstance(item.get("aiEarnedRatio"), (int, float)) else (1.0 if item.get("isCorrect") else 0.0)
        item_earned = round(float(unit) * q_max, 2)
        item["earnedScore"] = item_earned
        total_score += item_earned
        if item.get("isCorrect"):
            correct_count += 1

    total = len(review_items)
    new_score = round(min(10.0, total_score), 2) if total > 0 else 0.0
    att.score = new_score
    att.correct_count = correct_count
    att.total_questions = total
    att.review_json = json.dumps(review_items, ensure_ascii=False)
    att.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()

    return {
        "status": "success",
        "score": new_score,
        "correctCount": correct_count,
        "totalQuestions": total,
        "pendingManualGrading": any(bool(it.get("manualPending")) for it in review_items),
        "items": review_items,
    }


@router.get("/attempts/{attempt_id}/review")
def review_attempt(
    attempt_id: str,
    viewer_role: str = Query("student"),
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    att = db.execute(select(StudentAttemptDB).filter_by(id=attempt_id)).scalar_one_or_none()
    if not att:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài làm.")
    a = db.execute(select(StudyAssignmentDB).filter_by(id=att.assignment_id)).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài giao.")

    is_privileged = (actor.get("role") or "").strip().lower() in ("lecturer", "head_of_department", "admin")
    if is_privileged:
        _assert_assignment_staff_access(actor, a, db)
    else:
        assert_email_owner(actor, att.student_email)
        if att.status == "in_progress":
            raise HTTPException(
                status_code=403,
                detail="Không thể xem đáp án khi bài thi đang diễn ra.",
            )

    review_items = _load_saved_review_items(att, a)
    pending_manual = any(bool(it.get("manualPending")) for it in review_items)
    can_score = True if is_privileged else (False if pending_manual else _can_view_score(a))
    can_view = True if is_privileged else (False if (pending_manual and not _can_view_score(a)) else _can_view_solutions(a))
    return {
        "status": "success",
        "review": {
            "attemptId": att.id,
            "assignmentId": a.id,
            "title": a.title,
            "score": att.score if can_score else None,
            "correctCount": att.correct_count if can_score else None,
            "totalQuestions": att.total_questions,
            "durationSeconds": att.duration_seconds,
            "submittedAt": _iso_z(att.submitted_at),
            "canViewScore": can_score,
            "canViewSolutions": can_view,
            "pendingManualGrading": pending_manual,
            "essayGradingMode": getattr(a, "essay_grading_mode", "ai") or "ai",
            "resultPolicy": a.result_policy,
            "items": review_items if can_view else [],
        },
    }


@router.get("/attempts/my")
def list_my_attempts(
    student_email: str = Query(...),
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    assert_email_owner(actor, student_email)
    clean_email = (actor.get("email") or student_email).strip().lower()
    rows = db.execute(
        select(StudentAttemptDB)
        .filter_by(student_email=clean_email)
        .order_by(desc(StudentAttemptDB.submitted_at), desc(StudentAttemptDB.started_at))
    ).scalars().all()
    asg_ids = list({r.assignment_id for r in rows})
    asg_map: Dict[str, StudyAssignmentDB] = {}
    if asg_ids:
        for a in db.execute(select(StudyAssignmentDB).filter(StudyAssignmentDB.id.in_(asg_ids))).scalars().all():
            asg_map[a.id] = a

    out = []
    for r in rows:
        if r.status == "in_progress":
            continue
        a = asg_map.get(r.assignment_id)
        try:
            saved_items = json.loads(r.review_json or "[]")
            pending_manual = isinstance(saved_items, list) and any(bool(it.get("manualPending")) for it in saved_items)
        except Exception:
            pending_manual = False
        can_score = False if pending_manual else (_can_view_score(a) if a else True)
        out.append({
            "attemptId": r.id,
            "assignmentId": r.assignment_id,
            "groupId": r.group_id,
            "title": a.title if a else "Bài ôn tập / Thi thử",
            "mode": a.mode if a else "practice",
            "attemptNumber": r.attempt_number,
            "score": r.score if can_score else None,
            "correctCount": r.correct_count if can_score else None,
            "totalQuestions": r.total_questions,
            "durationSeconds": r.duration_seconds,
            "submittedAt": _iso_z(r.submitted_at),
            "canViewScore": can_score,
            "pendingManualGrading": pending_manual,
            "canViewSolutions": _can_view_solutions(a) if a else True,
        })
    return {"status": "success", "attempts": out}

StartAttemptReq = _taking.StartAttemptReq
SaveAttemptReq = _taking.SaveAttemptReq
SubmitAttemptReq = _monitor.SubmitAttemptReq
start_or_resume_attempt = _taking.start_or_resume_attempt
save_attempt_progress = _taking.save_attempt_progress
live_monitor_assignment = _monitor.live_monitor_assignment
lock_student_attempt = _monitor.lock_student_attempt
abort_practice_attempt = _monitor.abort_practice_attempt
submit_attempt = _monitor.submit_attempt
