import json
import os
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from .groups import _emit_study_group_realtime
from ..assignment_notifier import send_assignment_scheduled_emails
from ..auth import assert_email_owner, assert_group_owner, require_actor, require_staff_actor
from ..database import get_db
from ..exam_file_parser import parse_uploaded_exam_file
from ..models import (
    StudentAttemptDB,
    StudyAssignmentDB,
    StudyGroupDB,
    StudyGroupMemberDB,
    StudyGroupMessageDB,
    StudyUploadedExamDraftDB,
)

router = APIRouter(prefix="/student/assignments", tags=["StudyAssignments"])


def _parse_iso_utc(raw: Optional[str]) -> Optional[datetime]:
    if not raw or not str(raw).strip():
        return None
    s = str(raw).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except ValueError:
        return None


def _iso_z(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def compute_assignment_window_status(a: StudyAssignmentDB) -> str:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if a.open_at and now < a.open_at:
        return "upcoming"
    if a.close_at and now > a.close_at:
        return "closed"
    return "open"


def _serialize_assignment(a: StudyAssignmentDB, db: Session, student_email: Optional[str] = None) -> Dict[str, Any]:
    try:
        qs = json.loads(a.questions_snapshot_json or "[]")
    except Exception:
        qs = []
    win_status = compute_assignment_window_status(a)
    can_view_score = a.result_policy != "hidden"
    my_attempts: List[Dict[str, Any]] = []
    if student_email:
        rows = db.execute(
            select(StudentAttemptDB)
            .filter_by(assignment_id=a.id, student_email=student_email.strip().lower())
            .order_by(desc(StudentAttemptDB.attempt_number))
        ).scalars().all()
        is_owner_lecturer = student_email.strip().lower() == (a.lecturer_email or "").strip().lower()
        for r in rows:
            try:
                r_items = json.loads(r.review_json or "[]")
                pending_manual = isinstance(r_items, list) and any(bool(it.get("manualPending")) for it in r_items)
            except Exception:
                pending_manual = False
            row_show_score = is_owner_lecturer or (can_view_score and not pending_manual)
            my_attempts.append({
                "id": r.id,
                "attemptNumber": r.attempt_number,
                "status": r.status,
                "score": r.score if row_show_score else None,
                "correctCount": r.correct_count if row_show_score else None,
                "canViewScore": row_show_score,
                "pendingManualGrading": pending_manual,
                "totalQuestions": r.total_questions,
                "submittedAt": _iso_z(r.submitted_at),
            })

    return {
        "id": a.id,
        "groupId": a.group_id,
        "lecturerEmail": a.lecturer_email,
        "examId": a.exam_id,
        "title": a.title,
        "mode": a.mode,
        "questionCount": len(qs),
        "openAt": _iso_z(a.open_at),
        "closeAt": _iso_z(a.close_at),
        "windowStatus": win_status,
        "durationMinutes": a.duration_minutes,
        "maxAttempts": a.max_attempts,
        "shuffleQuestions": bool(a.shuffle_questions),
        "shuffleOptions": bool(a.shuffle_options),
        "resultPolicy": a.result_policy,
        "essayGradingMode": getattr(a, "essay_grading_mode", "ai") or "ai",
        "allowAiHint": bool(a.allow_ai_hint),
        "createdAt": _iso_z(a.created_at),
        "myAttempts": my_attempts,
    }


class CreateAssignmentReq(BaseModel):
    group_ids: List[str] = []
    group_id: Optional[str] = None
    lecturer_email: str
    exam_id: Optional[str] = ""
    title: str
    mode: Optional[str] = "practice"  # practice | mock_exam
    questions: List[Dict[str, Any]]
    open_at: Optional[str] = None
    close_at: Optional[str] = None
    duration_minutes: Optional[int] = 30
    max_attempts: Optional[int] = 0
    shuffle_questions: Optional[bool] = True
    shuffle_options: Optional[bool] = False
    result_policy: Optional[str] = "after_submit"  # after_submit | after_close | score_only
    essay_grading_mode: Optional[str] = "ai"  # ai | manual
    allow_ai_hint: Optional[bool] = True
    draft_id: Optional[str] = None


@router.post("/parse-uploaded-exam")
async def parse_uploaded_exam(
    group_id: str = Form(...),
    file: UploadFile = File(...),
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    """Quét file đề thi có sẵn (.docx/.pdf/.txt/ảnh) bằng Quanta AI riêng cho Kênh học tập."""
    grp = db.execute(select(StudyGroupDB).filter_by(id=group_id.strip())).scalar_one_or_none()
    if not grp:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    assert_group_owner(actor, grp, db)

    file_name = (file.filename or "de_thi_tai_len").strip()
    raw_bytes = await file.read()
    try:
        parsed = await parse_uploaded_exam_file(file_name, raw_bytes)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve)) from ve
    except RuntimeError as re_err:
        raise HTTPException(status_code=503, detail=str(re_err)) from re_err

    draft_id = f"udraft-{uuid.uuid4().hex[:10]}"
    lecturer_email = (actor.get("email") or grp.lecturer_email or "").strip().lower()
    draft = StudyUploadedExamDraftDB(
        id=draft_id,
        group_id=grp.id,
        lecturer_email=lecturer_email,
        file_name=file_name[:255],
        file_ext=os.path.splitext(file_name)[1].lower()[:16],
        file_size=len(raw_bytes),
        detected_title=str(parsed["detectedTitle"])[:255],
        questions_json=json.dumps(parsed["questions"], ensure_ascii=False),
        type_summary_json=json.dumps(parsed["typeSummary"], ensure_ascii=False),
        question_count=int(parsed["questionCount"]),
        status="parsed",
    )
    db.add(draft)
    db.commit()
    return {
        "success": True,
        "draftId": draft_id,
        "fileName": file_name,
        "detectedTitle": parsed["detectedTitle"],
        "questionCount": parsed["questionCount"],
        "typeSummary": parsed["typeSummary"],
        "questions": parsed["questions"],
    }


@router.post("")
def create_study_assignments(
    req: CreateAssignmentReq,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    target_group_ids = [g.strip() for g in (req.group_ids or []) if g and g.strip()]
    if not target_group_ids and req.group_id and req.group_id.strip():
        target_group_ids = [req.group_id.strip()]
    if not target_group_ids:
        raise HTTPException(status_code=400, detail="Vui lòng chọn ít nhất 1 nhóm học tập để giao bài.")
    if not req.questions:
        raise HTTPException(status_code=400, detail="Đề thi chưa có câu hỏi nào.")

    open_dt = _parse_iso_utc(req.open_at)
    dur_mins = max(1, min(300, int(req.duration_minutes or 30)))
    is_mock = req.mode == "mock_exam"
    if is_mock:
        base_open = open_dt or datetime.now(timezone.utc).replace(tzinfo=None)
        close_dt = base_open + timedelta(minutes=dur_mins)
    else:
        close_dt = _parse_iso_utc(req.close_at)
        if open_dt and close_dt and close_dt <= open_dt:
            raise HTTPException(status_code=400, detail="Thời gian đóng bài phải sau thời gian mở bài.")

    snap_json = json.dumps(req.questions, ensure_ascii=False)
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    is_future_open = bool(open_dt and open_dt > now_utc)
    need_30m_reminder = bool(is_future_open and open_dt and (open_dt - now_utc) > timedelta(minutes=30))
    created: List[Dict[str, Any]] = []
    notify_tasks: List[Dict[str, Any]] = []
    for gid in target_group_ids:
        grp = db.execute(select(StudyGroupDB).filter_by(id=gid)).scalar_one_or_none()
        if not grp:
            continue
        assert_group_owner(actor, grp, db)
        owner_email = (actor.get("email") or grp.lecturer_email or req.lecturer_email).strip().lower()
        asg_id = f"asg-{uuid.uuid4().hex[:10]}"
        item = StudyAssignmentDB(
            id=asg_id,
            group_id=gid,
            lecturer_email=owner_email,
            exam_id=(req.exam_id or "").strip(),
            title=req.title.strip(),
            mode="mock_exam" if is_mock else "practice",
            questions_snapshot_json=snap_json,
            open_at=open_dt,
            close_at=close_dt,
            duration_minutes=dur_mins,
            max_attempts=max(0, int(req.max_attempts or 0)),
            shuffle_questions=bool(req.shuffle_questions),
            shuffle_options=bool(req.shuffle_options),
            result_policy=req.result_policy if req.result_policy in ("after_submit", "after_close", "score_only", "hidden") else "after_submit",
            essay_grading_mode="manual" if (req.essay_grading_mode or "").strip().lower() == "manual" else "ai",
            allow_ai_hint=bool(req.allow_ai_hint),
            reminder_30m_sent=not need_30m_reminder,
        )
        db.add(item)
        # Ghi thẻ bài giao trực tiếp vào student.study_group_messages (tách bạch khỏi document-service)
        db.add(
            StudyGroupMessageDB(
                id=f"sgmsg-{uuid.uuid4().hex[:12]}",
                group_id=gid,
                sender_id=(actor.get("user_id") or "").strip(),
                sender_email=owner_email,
                sender_name=grp.lecturer_name or owner_email.split("@")[0],
                sender_title="Giảng viên",
                sender_role="owner_lecturer" if owner_email == (grp.lecturer_email or "").strip().lower() else "co_lecturer",
                text=f"📚 Đã giao bài {'thi thử' if is_mock else 'luyện tập'}: {req.title.strip()} ({len(req.questions)} câu · {dur_mins} phút)",
                attachment_json=json.dumps({
                    "type": "study_assignment",
                    "id": asg_id,
                    "name": req.title.strip(),
                    "mode": "mock_exam" if is_mock else "practice",
                    "durationMinutes": dur_mins,
                    "questionCount": len(req.questions),
                }, ensure_ascii=False),
                is_pinned=False,
            )
        )
        serialized = _serialize_assignment(item, db)
        created.append(serialized)
        members = db.execute(
            select(StudyGroupMemberDB).filter_by(group_id=gid, status="approved")
        ).scalars().all()
        stu_emails = sorted({
            (m.student_email or "").strip().lower()
            for m in members
            if (getattr(m, "member_role", "student") or "student") == "student"
            and (m.student_email or "").strip().lower() not in ("", owner_email, (grp.lecturer_email or "").strip().lower())
        })
        notify_tasks.append({
            "groupId": gid,
            "groupName": grp.name,
            "subjectName": grp.subject or "",
            "lecturerName": grp.lecturer_name or owner_email.split("@")[0],
            "lecturerEmail": owner_email,
            "studentEmails": stu_emails,
            "assignment": serialized,
            "openDt": open_dt,
            "closeDt": close_dt,
        })
    db.commit()
    for nt in notify_tasks:
        _emit_study_group_realtime(
            db,
            nt["groupId"],
            actor.get("email") or req.lecturer_email,
            actor_email=actor.get("email"),
        )
        # Phát popup realtime tới toàn bộ sinh viên trong nhóm
        if nt["studentEmails"]:
            try:
                import os as _os, sys as _sys
                _repo_root = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "..", ".."))
                if _repo_root not in _sys.path:
                    _sys.path.insert(0, _repo_root)
                from shared.realtime_events import publish_realtime_event
                asg_d = nt["assignment"]
                publish_realtime_event(
                    event_type="study.assignment.created",
                    payload={
                        "assignmentId": asg_d["id"],
                        "groupId": nt["groupId"],
                        "groupName": nt["groupName"],
                        "subject": nt["subjectName"],
                        "lecturerName": nt["lecturerName"],
                        "lecturerEmail": nt["lecturerEmail"],
                        "title": asg_d["title"],
                        "mode": asg_d["mode"],
                        "questionCount": asg_d["questionCount"],
                        "durationMinutes": asg_d["durationMinutes"],
                        "openAt": asg_d["openAt"],
                        "closeAt": asg_d["closeAt"],
                        "windowStatus": asg_d["windowStatus"],
                    },
                    target_emails=nt["studentEmails"],
                    actor_email=actor.get("email") or "",
                )
            except Exception:
                pass
            # Gửi email ngay lập tức cho tất cả sinh viên (trừ giảng viên) cả khi mở làm liền lẫn hẹn giờ mở đề
            asg_d = nt["assignment"]
            threading.Thread(
                target=send_assignment_scheduled_emails,
                kwargs={
                    "student_emails": nt["studentEmails"],
                    "group_id": nt["groupId"],
                    "assignment_id": asg_d["id"],
                    "group_name": nt["groupName"],
                    "subject_name": nt["subjectName"],
                    "lecturer_name": nt["lecturerName"],
                    "lecturer_email": nt["lecturerEmail"],
                    "title": asg_d["title"],
                    "mode": asg_d["mode"],
                    "question_count": int(asg_d["questionCount"] or 0),
                    "duration_minutes": int(asg_d["durationMinutes"] or 30),
                    "open_at": nt["openDt"],
                    "close_at": nt["closeDt"],
                },
                daemon=True,
            ).start()
    return {"status": "success", "assignments": created}


@router.get("/lecturer-alerts")
def get_lecturer_seb_alerts(
    lecturer_email: str = Query(...),
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    """Lấy danh sách cảnh báo thoát web (SEB) tích lũy cho Giảng viên nắm quyền bài thi."""
    assert_email_owner(actor, lecturer_email)
    clean_email = (actor.get("email") or lecturer_email).strip().lower()
    co_group_ids = db.execute(
        select(StudyGroupMemberDB.group_id).filter_by(
            student_email=clean_email,
            member_role="co_lecturer",
            status="approved",
        )
    ).scalars().all()
    if co_group_ids:
        asg_rows = db.execute(
            select(StudyAssignmentDB).filter(
                or_(StudyAssignmentDB.lecturer_email == clean_email, StudyAssignmentDB.group_id.in_(list(set(co_group_ids))))
            )
        ).scalars().all()
    else:
        asg_rows = db.execute(
            select(StudyAssignmentDB).filter_by(lecturer_email=clean_email)
        ).scalars().all()
    if not asg_rows:
        return {"status": "success", "alerts": []}

    asg_map = {a.id: a for a in asg_rows}
    attempts = db.execute(
        select(StudentAttemptDB)
        .filter(
            StudentAttemptDB.assignment_id.in_(list(asg_map.keys())),
            StudentAttemptDB.out_count > 0,
        )
        .order_by(desc(StudentAttemptDB.last_out_at))
        .limit(50)
    ).scalars().all()

    alerts = []
    for att in attempts:
        a = asg_map.get(att.assignment_id)
        alerts.append({
            "attemptId": att.id,
            "assignmentId": att.assignment_id,
            "assignmentTitle": a.title if a else "Bài kiểm tra",
            "groupId": att.group_id,
            "studentName": att.student_name or att.student_email.split("@")[0],
            "studentEmail": att.student_email,
            "outCount": int(att.out_count or 0),
            "status": att.status,
            "lastOutAt": _iso_z(att.last_out_at),
        })
    return {"status": "success", "alerts": alerts}


@router.get("/group/{group_id}")
def list_group_assignments(
    group_id: str,
    student_email: str = Query(""),
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    actor_role = (actor.get("role") or "").strip().lower()
    is_staff = actor_role in ("lecturer", "head_of_department", "admin", "super_admin")
    if not is_staff and student_email.strip():
        assert_email_owner(actor, student_email)

    grp = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if grp and actor_role not in ("admin", "super_admin"):
        is_owner = (actor.get("email") and actor["email"] == (grp.lecturer_email or "").lower()) or (
            actor.get("user_id") and actor["user_id"] == (grp.lecturer_id or "")
        )
        if not is_owner:
            actor_email = (actor.get("email") or student_email or "").strip().lower()
            mem = db.execute(
                select(StudyGroupMemberDB).filter_by(group_id=group_id, student_email=actor_email, status="approved")
            ).scalar_one_or_none() if actor_email else None
            if not mem and not grp.is_public:
                raise HTTPException(status_code=403, detail="Bạn chưa là thành viên được duyệt trong nhóm học tập này.")
    rows = db.execute(
        select(StudyAssignmentDB)
        .filter_by(group_id=group_id)
        .order_by(desc(StudyAssignmentDB.created_at))
    ).scalars().all()
    viewer_email = (student_email.strip() or None) if is_staff else ((actor.get("email") or student_email).strip().lower() or None)
    return {
        "status": "success",
        "assignments": [_serialize_assignment(a, db, viewer_email) for a in rows],
    }


class ToggleCloseReq(BaseModel):
    action: str = "close"  # close | reopen


def _assert_assignment_staff(actor: Dict[str, str], a: StudyAssignmentDB, db: Session) -> None:
    grp = db.execute(select(StudyGroupDB).filter_by(id=a.group_id)).scalar_one_or_none() if a.group_id else None
    if grp:
        assert_group_owner(actor, grp, db)
    else:
        assert_email_owner(actor, a.lecturer_email)


@router.post("/{assignment_id}/toggle-close")
def toggle_close_assignment(
    assignment_id: str,
    req: ToggleCloseReq,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    a = db.execute(select(StudyAssignmentDB).filter_by(id=assignment_id)).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài giao.")
    _assert_assignment_staff(actor, a, db)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if req.action == "reopen":
        if a.mode == "mock_exam":
            a.close_at = now + timedelta(minutes=int(a.duration_minutes or 30))
        else:
            a.close_at = None
    else:
        a.close_at = now
    db.commit()
    db.refresh(a)
    return {
        "status": "success",
        "windowStatus": compute_assignment_window_status(a),
        "closeAt": _iso_z(a.close_at),
    }


@router.delete("/{assignment_id}")
def delete_assignment(
    assignment_id: str,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    a = db.execute(select(StudyAssignmentDB).filter_by(id=assignment_id)).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài giao.")
    _assert_assignment_staff(actor, a, db)
    gid = a.group_id
    lec_email = a.lecturer_email
    # Xóa luôn thẻ tin nhắn bài thi trong luồng chat của nhóm học tập
    msg_rows = db.execute(
        select(StudyGroupMessageDB).filter(
            StudyGroupMessageDB.group_id == gid,
            StudyGroupMessageDB.attachment_json.isnot(None),
        )
    ).scalars().all()
    for msg in msg_rows:
        try:
            att = json.loads(msg.attachment_json or "{}")
        except Exception:
            att = {}
        if isinstance(att, dict) and att.get("type") == "study_assignment" and str(att.get("id") or "") == assignment_id:
            db.delete(msg)

    grp = db.execute(select(StudyGroupDB).filter_by(id=gid)).scalar_one_or_none()
    db.delete(a)
    db.commit()
    _emit_study_group_realtime(
        db,
        gid,
        (grp.lecturer_email if grp else lec_email) or "",
        actor_email=actor.get("email"),
    )
    return {"status": "success", "message": "Đã xóa bài giao."}


@router.get("/{assignment_id}/analytics")
def get_assignment_analytics(
    assignment_id: str,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    a = db.execute(select(StudyAssignmentDB).filter_by(id=assignment_id)).scalar_one_or_none()
    if not a:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài giao.")
    _assert_assignment_staff(actor, a, db)
    try:
        questions = json.loads(a.questions_snapshot_json or "[]")
    except Exception:
        questions = []

    attempts = db.execute(
        select(StudentAttemptDB)
        .filter_by(assignment_id=assignment_id)
        .order_by(desc(StudentAttemptDB.submitted_at))
    ).scalars().all()
    submitted = [att for att in attempts if att.status in ("submitted", "auto_submitted")]

    scores = [float(att.score) for att in submitted if att.score is not None]
    wrong_counts: Dict[str, int] = {}
    for att in submitted:
        try:
            ans_map = json.loads(att.answers_json or "{}")
        except Exception:
            ans_map = {}
        for idx, q in enumerate(questions):
            qid = str(q.get("id") or f"q-{idx}")
            correct = str(q.get("correctAnswer") or q.get("answer") or "").strip().lower()
            chosen = str(ans_map.get(qid) or "").strip().lower()
            if correct and chosen != correct:
                wrong_counts[qid] = wrong_counts.get(qid, 0) + 1

    top_wrong = []
    for idx, q in enumerate(questions):
        qid = str(q.get("id") or f"q-{idx}")
        wc = wrong_counts.get(qid, 0)
        if wc > 0:
            top_wrong.append({
                "questionId": qid,
                "content": str(q.get("content") or q.get("question") or "")[:160],
                "wrongCount": wc,
                "wrongRate": round((wc / len(submitted)) * 100, 1) if submitted else 0.0,
            })
    top_wrong.sort(key=lambda x: -x["wrongCount"])

    submissions_list = [
        {
            "attemptId": att.id,
            "studentEmail": att.student_email,
            "studentName": att.student_name or att.student_email.split("@")[0],
            "attemptNumber": att.attempt_number,
            "score": att.score,
            "correctCount": att.correct_count,
            "totalQuestions": att.total_questions,
            "durationSeconds": att.duration_seconds,
            "submittedAt": _iso_z(att.submitted_at),
        }
        for att in submitted
    ]
    avg_score = round(sum(scores) / len(scores), 2) if scores else 0.0

    return {
        "status": "success",
        "assignment": _serialize_assignment(a, db),
        "submissionCount": len(submitted),
        "averageScore": avg_score,
        "summary": {
            "totalAttempts": len(submitted),
            "avgScore": avg_score,
            "maxScore": round(max(scores), 2) if scores else 0.0,
            "minScore": round(min(scores), 2) if scores else 0.0,
        },
        "submissions": submissions_list,
        "studentScores": submissions_list,
        "topWrongQuestions": top_wrong[:10],
    }
