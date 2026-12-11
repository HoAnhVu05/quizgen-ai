import json
import random
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import StudentAttemptDB, StudyAssignmentDB, StudyGroupDB, StudyGroupMemberDB
from .assignments import compute_assignment_window_status, _iso_z

router = APIRouter(prefix="/student", tags=["StudentAttempts"])


def _strip_answer_fields(q: Dict[str, Any], idx: int) -> Dict[str, Any]:
    return {
        "id": str(q.get("id") or f"q-{idx}"),
        "type": q.get("type") or "multiple_choice",
        "content": q.get("content") or q.get("question") or "",
        "options": q.get("options") or [],
        "difficulty": q.get("difficulty") or "",
    }


def _can_view_solutions(a: StudyAssignmentDB) -> bool:
    if a.result_policy == "score_only":
        return False
    if a.result_policy == "after_close":
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        return bool(a.close_at and now >= a.close_at)
    return True


def _grade_attempt(questions: List[Dict[str, Any]], ans_map: Dict[str, str]) -> tuple[float, int, List[Dict[str, Any]]]:
    correct_count = 0
    review_items: List[Dict[str, Any]] = []
    for idx, q in enumerate(questions):
        qid = str(q.get("id") or f"q-{idx}")
        correct_ans = str(q.get("correctAnswer") or q.get("answer") or "").strip()
        chosen = str(ans_map.get(qid) or "").strip()
        is_correct = bool(correct_ans and chosen.lower() == correct_ans.lower())
        if is_correct:
            correct_count += 1
        review_items.append({
            "questionId": qid,
            "content": q.get("content") or q.get("question") or "",
            "options": q.get("options") or [],
            "chosenAnswer": chosen,
            "correctAnswer": correct_ans,
            "isCorrect": is_correct,
            "explanation": q.get("explanation") or q.get("solution") or "",
        })
    total = len(questions)
    score = round((correct_count / total) * 10.0, 2) if total > 0 else 0.0
    return score, correct_count, review_items


class StartAttemptReq(BaseModel):
    student_id: Optional[str] = ""
    student_email: str
    student_name: Optional[str] = ""


class SaveAttemptReq(BaseModel):
    answers: Dict[str, str]


class SubmitAttemptReq(BaseModel):
    answers: Optional[Dict[str, str]] = None
    auto_submitted: Optional[bool] = False


@router.post("/assignments/{assignment_id}/start")
def start_or_resume_attempt(assignment_id: str, req: StartAttemptReq, db: Session = Depends(get_db)):
    a = db.execute(select(StudyAssignmentDB).filter_by(id=assignment_id)).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài ôn tập / thi thử.")

    clean_email = req.student_email.strip().lower()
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
        except Exception:
            order_ids, ans_map = [], {}
        q_by_id = {str(q.get("id") or f"q-{i}"): _strip_answer_fields(q, i) for i, q in enumerate(questions)}
        ordered_qs = [q_by_id[qid] for qid in order_ids if qid in q_by_id] or [
            _strip_answer_fields(q, i) for i, q in enumerate(questions)
        ]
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
                "answers": ans_map,
                "questions": ordered_qs,
                "allowAiHint": bool(a.allow_ai_hint),
            },
        }

    submitted_count = sum(1 for att in existing_attempts if att.status in ("submitted", "auto_submitted"))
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
            "answers": {},
            "questions": q_items,
            "allowAiHint": bool(a.allow_ai_hint),
        },
    }


@router.put("/attempts/{attempt_id}/save")
def save_attempt_progress(attempt_id: str, req: SaveAttemptReq, db: Session = Depends(get_db)):
    att = db.execute(select(StudentAttemptDB).filter_by(id=attempt_id)).scalar_one_or_none()
    if not att:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên làm bài.")
    if att.status != "in_progress":
        return {"status": "already_submitted"}
    att.answers_json = json.dumps(req.answers or {}, ensure_ascii=False)
    db.commit()
    return {"status": "success"}


@router.post("/attempts/{attempt_id}/submit")
def submit_attempt(attempt_id: str, req: SubmitAttemptReq, db: Session = Depends(get_db)):
    att = db.execute(select(StudentAttemptDB).filter_by(id=attempt_id)).scalar_one_or_none()
    if not att:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiên làm bài.")
    a = db.execute(select(StudyAssignmentDB).filter_by(id=att.assignment_id)).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài giao.")

    if req.answers is not None:
        att.answers_json = json.dumps(req.answers, ensure_ascii=False)
    try:
        questions = json.loads(a.questions_snapshot_json or "[]")
        ans_map = json.loads(att.answers_json or "{}")
    except Exception:
        questions, ans_map = [], {}

    score, correct_count, review_items = _grade_attempt(questions, ans_map)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    att.score = score
    att.correct_count = correct_count
    att.total_questions = len(questions)
    att.status = "auto_submitted" if req.auto_submitted else "submitted"
    att.submitted_at = now
    if att.started_at:
        att.duration_seconds = max(0, int((now - att.started_at).total_seconds()))
    db.commit()

    can_view = _can_view_solutions(a)
    return {
        "status": "success",
        "result": {
            "attemptId": att.id,
            "score": att.score,
            "correctCount": att.correct_count,
            "totalQuestions": att.total_questions,
            "durationSeconds": att.duration_seconds,
            "canViewSolutions": can_view,
            "resultPolicy": a.result_policy,
            "reviewItems": review_items if can_view else [],
        },
    }


@router.get("/attempts/{attempt_id}/review")
def review_attempt(attempt_id: str, db: Session = Depends(get_db)):
    att = db.execute(select(StudentAttemptDB).filter_by(id=attempt_id)).scalar_one_or_none()
    if not att:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài làm.")
    a = db.execute(select(StudyAssignmentDB).filter_by(id=att.assignment_id)).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài giao.")

    try:
        questions = json.loads(a.questions_snapshot_json or "[]")
        ans_map = json.loads(att.answers_json or "{}")
    except Exception:
        questions, ans_map = [], {}

    _, _, review_items = _grade_attempt(questions, ans_map)
    can_view = _can_view_solutions(a)
    return {
        "status": "success",
        "review": {
            "attemptId": att.id,
            "assignmentId": a.id,
            "title": a.title,
            "score": att.score,
            "correctCount": att.correct_count,
            "totalQuestions": att.total_questions,
            "durationSeconds": att.duration_seconds,
            "submittedAt": _iso_z(att.submitted_at),
            "canViewSolutions": can_view,
            "resultPolicy": a.result_policy,
            "items": review_items if can_view else [],
        },
    }


@router.get("/attempts/my")
def list_my_attempts(student_email: str = Query(...), db: Session = Depends(get_db)):
    clean_email = student_email.strip().lower()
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
        out.append({
            "attemptId": r.id,
            "assignmentId": r.assignment_id,
            "groupId": r.group_id,
            "title": a.title if a else "Bài ôn tập / Thi thử",
            "mode": a.mode if a else "practice",
            "attemptNumber": r.attempt_number,
            "score": r.score,
            "correctCount": r.correct_count,
            "totalQuestions": r.total_questions,
            "durationSeconds": r.duration_seconds,
            "submittedAt": _iso_z(r.submitted_at),
            "canViewSolutions": _can_view_solutions(a) if a else True,
        })
    return {"status": "success", "attempts": out}
