import json
import logging
import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import desc, select, update
from sqlalchemy.orm import Session

from ..auth import assert_email_owner, assert_group_owner, require_actor, require_staff_actor
from ..database import get_db
from ..essay_grader import grade_essay_with_ai
from ..models import StudentAttemptDB, StudyAssignmentDB, StudyGroupDB, StudyGroupMemberDB
from .assignments import compute_assignment_window_status, _iso_z

router = APIRouter(prefix="/student", tags=["StudentAttempts"])
logger = logging.getLogger("student-service.attempts")


def _utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _compute_effective_deadline(
    att: StudentAttemptDB,
    a: StudyAssignmentDB,
    grace_seconds: int = 30,
) -> Optional[datetime]:
    candidates: List[datetime] = []
    if att.started_at and int(a.duration_minutes or 0) > 0:
        st = att.started_at.replace(tzinfo=None) if getattr(att.started_at, "tzinfo", None) else att.started_at
        candidates.append(st + timedelta(minutes=int(a.duration_minutes), seconds=grace_seconds))
    close_at = getattr(a, "close_at", None)
    if close_at:
        cl = close_at.replace(tzinfo=None) if getattr(close_at, "tzinfo", None) else close_at
        candidates.append(cl + timedelta(seconds=grace_seconds))
    return min(candidates) if candidates else None


def _compute_server_timing(att: StudentAttemptDB, a: StudyAssignmentDB) -> Dict[str, Any]:
    now = _utc_now_naive()
    raw_deadline = _compute_effective_deadline(att, a, grace_seconds=0)
    rem_sec = max(0, int((raw_deadline - now).total_seconds())) if raw_deadline else max(60, int(a.duration_minutes or 45) * 60)
    return {
        "serverNow": _iso_z(now),
        "deadlineAt": _iso_z(raw_deadline) if raw_deadline else None,
        "remainingSeconds": rem_sec,
    }


def _assert_assignment_staff_access(actor: Dict[str, str], a: StudyAssignmentDB, db: Session) -> None:
    grp = db.execute(select(StudyGroupDB).filter_by(id=a.group_id)).scalar_one_or_none() if a.group_id else None
    if grp:
        assert_group_owner(actor, grp, db)
    else:
        assert_email_owner(actor, a.lecturer_email)


def _normalize_options(raw_options: Any) -> List[str]:
    if not isinstance(raw_options, list):
        return []
    out: List[str] = []
    for o in raw_options:
        if isinstance(o, dict):
            txt = o.get("text") if o.get("text") is not None else (o.get("label") or o.get("id") or "")
            out.append(str(txt))
        else:
            out.append(str(o))
    return out


def _resolve_correct_answer(q: Dict[str, Any]) -> str:
    direct = str(q.get("correctAnswer") or q.get("answer") or q.get("shortAnswer") or "").strip()
    if direct:
        return direct
    cid = str(q.get("correctAnswerId") or "").strip()
    if cid and isinstance(q.get("options"), list):
        for o in q["options"]:
            if isinstance(o, dict) and str(o.get("id") or "").strip() == cid:
                return str(o.get("text") if o.get("text") is not None else (o.get("label") or cid)).strip()
    return ""


def _normalize_question_type(q: Dict[str, Any]) -> str:
    raw = str(q.get("questionType") or q.get("type") or "").strip().upper()
    has_options = len(_normalize_options(q.get("options"))) > 0
    if isinstance(q.get("matchingPairs"), list) and len(q["matchingPairs"]) > 0:
        return "MATCHING"
    if isinstance(q.get("orderingItems"), list) and len(q["orderingItems"]) > 0:
        return "ORDERING"
    if isinstance(q.get("blanks"), list) and len(q["blanks"]) > 0:
        return "FILL_IN_BLANKS"
    if isinstance(q.get("statements"), list) and len(q["statements"]) > 0:
        return "TRUE_FALSE_GROUP"
    if raw in ("ORDERING", "SEQUENCE", "SORTING"):
        return "ORDERING"
    if raw in ("FILL_IN_BLANKS", "CLOZE_BLANKS"):
        return "FILL_IN_BLANKS"
    if raw in ("ESSAY", "WRITTEN", "TU_LUAN"):
        return "ESSAY"
    if not has_options and (
        q.get("sampleAnswer")
        or q.get("essayRubric")
        or q.get("answerLines")
        or str(q.get("answerMode") or "").upper() == "WRITTEN"
    ):
        return "ESSAY"
    mapping = {
        "MULTIPLE_CHOICE": "SINGLE_CHOICE",
        "SINGLE_CHOICE": "SINGLE_CHOICE",
        "MCQ": "SINGLE_CHOICE",
        "MULTIPLE_RESPONSE": "MULTIPLE_RESPONSE",
        "MULTI_SELECT": "MULTIPLE_RESPONSE",
        "TRUE_FALSE_GROUP": "TRUE_FALSE_GROUP",
        "TRUE_FALSE": "TRUE_FALSE_GROUP",
        "SHORT_ANSWER": "SHORT_ANSWER",
        "FILL_IN_BLANK": "SHORT_ANSWER",
        "MATCHING": "MATCHING",
        "ESSAY": "ESSAY",
        "GROUP_PASSAGE": "GROUP_PASSAGE",
        "READING": "GROUP_PASSAGE",
    }
    if raw in mapping:
        mapped = mapping[raw]
        if mapped == "SINGLE_CHOICE" and not has_options:
            return "SHORT_ANSWER" if q.get("shortAnswer") not in (None, "") else "ESSAY"
        return mapped
    if isinstance(q.get("correctAnswerIds"), list) and len(q["correctAnswerIds"]) > 0:
        return "MULTIPLE_RESPONSE"
    if isinstance(q.get("passageData"), dict) and q["passageData"].get("content"):
        return "GROUP_PASSAGE"
    if q.get("shortAnswer") not in (None, "") and not has_options:
        return "SHORT_ANSWER"
    if not has_options:
        return "ESSAY"
    return "SINGLE_CHOICE"


def _strip_answer_fields(q: Dict[str, Any], idx: int) -> Dict[str, Any]:
    qtype = _normalize_question_type(q)
    out: Dict[str, Any] = {
        "id": str(q.get("id") or f"q-{idx}"),
        "type": qtype,
        "questionType": qtype,
        "content": str(q.get("content") or q.get("question") or ""),
        "options": _normalize_options(q.get("options")),
        "difficulty": str(q.get("difficulty") or q.get("bloomLevel") or ""),
        "points": q.get("points"),
        "sectionId": str(q.get("sectionId") or ""),
        "sectionTitle": str(q.get("sectionTitle") or ""),
        "sectionOrder": q.get("sectionOrder"),
        "hasFormula": bool(q.get("hasFormula")),
        "hasImage": bool(q.get("hasImage") or q.get("imageUrl")),
        "imageUrl": str(q.get("imageUrl") or ""),
        "imageCaption": str(q.get("imageCaption") or ""),
        "imageWidthPct": q.get("imageWidthPct"),
        "imageAlign": q.get("imageAlign") or "center",
        "audioUrl": str(q.get("audioUrl") or ""),
    }
    if isinstance(q.get("passageData"), dict):
        p = q["passageData"]
        out["passageData"] = {
            "id": str(p.get("id") or ""),
            "title": str(p.get("title") or ""),
            "content": str(p.get("content") or ""),
            "isCloze": bool(p.get("isCloze")),
            "hasImage": bool(p.get("hasImage") or p.get("imageUrl")),
            "imageUrl": str(p.get("imageUrl") or ""),
            "imageCaption": str(p.get("imageCaption") or ""),
            "audioUrl": str(p.get("audioUrl") or ""),
        }
    if isinstance(q.get("orderingItems"), list) and len(q["orderingItems"]) > 0:
        raw_items = [str(it.get("text") if isinstance(it, dict) else it) for it in q["orderingItems"]]
        # Xáo trộn cố định theo thứ tự chữ cái nếu không truyền sẵn shuffledOrderingItems để tránh lộ thứ tự gốc
        out["orderingItems"] = sorted(raw_items) if len(raw_items) > 1 else raw_items
    if isinstance(q.get("blanks"), list) and len(q["blanks"]) > 0:
        out["blanks"] = [
            {
                "id": str(b.get("id") or f"b-{bidx}") if isinstance(b, dict) else f"b-{bidx}",
                "label": str(b.get("label") or f"Chỗ trống {bidx + 1}") if isinstance(b, dict) else f"Chỗ trống {bidx + 1}",
            }
            for bidx, b in enumerate(q["blanks"])
        ]
    if isinstance(q.get("statements"), list):
        out["statements"] = [
            {
                "id": str(s.get("id") or f"s-{sidx}"),
                "label": str(s.get("label") or chr(97 + sidx)),
                "text": str(s.get("text") or ""),
            }
            for sidx, s in enumerate(q["statements"])
            if isinstance(s, dict)
        ]
    if isinstance(q.get("matchingPairs"), list):
        pairs = [p for p in q["matchingPairs"] if isinstance(p, dict)]
        out["matchingLeft"] = [
            {"id": str(p.get("id") or f"m-{pidx}"), "text": str(p.get("leftText") or "")}
            for pidx, p in enumerate(pairs)
        ]
        right_opts = sorted({str(p.get("rightText") or "") for p in pairs if str(p.get("rightText") or "").strip()})
        out["matchingRightOptions"] = right_opts
    return out


def _can_view_score(a: StudyAssignmentDB) -> bool:
    return a.result_policy != "hidden"


def _can_view_solutions(a: StudyAssignmentDB) -> bool:
    if a.result_policy in ("score_only", "hidden"):
        return False
    if a.result_policy == "after_close":
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        return bool(a.close_at and now >= a.close_at)
    return True


def _normalize_short(val: Any) -> str:
    s = " ".join(str(val or "").strip().lower().split())
    # Chuẩn hóa dấu phẩy thập phân kiểu Việt Nam (3,5 -> 3.5) nếu là số
    if s and all(ch in "0123456789,-.+ " for ch in s):
        s = s.replace(",", ".").replace(" ", "")
    return s


def _extract_explicit_question_points(q: Dict[str, Any]) -> Optional[float]:
    pts = q.get("points")
    try:
        if pts is not None and float(pts) > 0:
            return float(pts)
    except Exception:
        pass
    rubric = q.get("essayRubric")
    if isinstance(rubric, list) and len(rubric) > 0:
        try:
            r_sum = sum(float(r.get("score") or 0) for r in rubric if isinstance(r, dict))
            if r_sum > 0:
                return r_sum
        except Exception:
            pass
    return None


def _compute_exam_question_max_scores(questions: List[Dict[str, Any]]) -> List[float]:
    """Phân bổ điểm tối đa từng câu dựa theo cấu hình points/rubric của cả bộ đề trên thang 10."""
    n = len(questions)
    if n == 0:
        return []
    explicit = [_extract_explicit_question_points(q) for q in questions]
    has_any = any(p is not None for p in explicit)
    if not has_any:
        eq = round(10.0 / n, 2)
        return [eq] * n

    sum_explicit = sum(p for p in explicit if p is not None)
    unspecified_count = sum(1 for p in explicit if p is None)

    if unspecified_count == 0:
        if abs(sum_explicit - 10.0) <= 0.05:
            return [round(float(p), 2) for p in explicit]  # type: ignore[arg-type]
        scale = 10.0 / sum_explicit if sum_explicit > 0 else 1.0
        return [round(float(p) * scale, 2) for p in explicit]  # type: ignore[arg-type]

    remaining_pool = max(0.0, 10.0 - sum_explicit)
    per_unspec = remaining_pool / unspecified_count if remaining_pool > 0 else (10.0 / n)
    if remaining_pool <= 0:
        # Tổng điểm gán tay đã >= 10, scale toàn bộ về thang 10
        raw = [p if p is not None else (10.0 / n) for p in explicit]
        tot = sum(raw)
        return [round((r / tot) * 10.0, 2) for r in raw]
    return [round(p if p is not None else per_unspec, 2) for p in explicit]


def _resolve_question_max_score(q: Dict[str, Any], total_questions: int) -> float:
    p = _extract_explicit_question_points(q)
    if p is not None:
        return round(p, 2)
    return round(10.0 / max(1, total_questions), 2)


def _grade_attempt(
    questions: List[Dict[str, Any]],
    ans_map: Dict[str, str],
    essay_grading_mode: str = "ai",
) -> tuple[float, int, List[Dict[str, Any]]]:
    correct_count = 0
    total_score = 0.0
    max_scores = _compute_exam_question_max_scores(questions)
    review_items: List[Dict[str, Any]] = []
    for idx, q in enumerate(questions):
        qid = str(q.get("id") or f"q-{idx}")
        qtype = _normalize_question_type(q)
        chosen_raw = str(ans_map.get(qid) or "").strip()
        is_correct = False
        unit_earned = 0.0
        correct_display = _resolve_correct_answer(q)

        if qtype == "TRUE_FALSE_GROUP" and isinstance(q.get("statements"), list) and len(q["statements"]) > 0:
            stmts = [s for s in q["statements"] if isinstance(s, dict)]
            try:
                chosen_obj = json.loads(chosen_raw) if chosen_raw.startswith("{") else {}
            except Exception:
                chosen_obj = {}
            matched = 0
            corr_parts: List[str] = []
            for sidx, s in enumerate(stmts):
                sid = str(s.get("id") or f"s-{sidx}")
                slabel = str(s.get("label") or chr(97 + sidx))
                expected = bool(s.get("isCorrect"))
                corr_parts.append(f"{slabel}: {'Đúng' if expected else 'Sai'}")
                user_val = chosen_obj.get(sid) if sid in chosen_obj else chosen_obj.get(slabel)
                if isinstance(user_val, bool) and user_val == expected:
                    matched += 1
            correct_display = " | ".join(corr_parts)
            unit_earned = matched / len(stmts) if stmts else 0.0
            is_correct = matched == len(stmts)
        elif qtype == "MATCHING" and isinstance(q.get("matchingPairs"), list) and len(q["matchingPairs"]) > 0:
            pairs = [p for p in q["matchingPairs"] if isinstance(p, dict)]
            try:
                chosen_obj = json.loads(chosen_raw) if chosen_raw.startswith("{") else {}
            except Exception:
                chosen_obj = {}
            matched = 0
            corr_parts = []
            for pidx, p in enumerate(pairs):
                pid = str(p.get("id") or f"m-{pidx}")
                expected_r = str(p.get("rightText") or "").strip()
                corr_parts.append(f"{p.get('leftText', '')} → {expected_r}")
                if str(chosen_obj.get(pid) or "").strip().lower() == expected_r.lower():
                    matched += 1
            correct_display = " | ".join(corr_parts)
            unit_earned = matched / len(pairs) if pairs else 0.0
            is_correct = matched == len(pairs)
        elif qtype == "MULTIPLE_RESPONSE":
            cids = [str(x).strip() for x in (q.get("correctAnswerIds") or []) if str(x).strip()]
            opts_raw = q.get("options") if isinstance(q.get("options"), list) else []
            expected_texts = set()
            for o in opts_raw:
                if isinstance(o, dict) and str(o.get("id") or "").strip() in cids:
                    expected_texts.add(str(o.get("text") or o.get("label") or o.get("id") or "").strip().lower())
            if not expected_texts and correct_display:
                expected_texts = {x.strip().lower() for x in correct_display.split(",") if x.strip()}
            try:
                parsed = json.loads(chosen_raw) if chosen_raw.startswith("[") else [x.strip() for x in chosen_raw.split(",") if x.strip()]
            except Exception:
                parsed = []
            chosen_set = {str(x).strip().lower() for x in parsed if str(x).strip()}
            correct_display = ", ".join(sorted(expected_texts)) if expected_texts else correct_display
            is_correct = bool(expected_texts and chosen_set == expected_texts)
            unit_earned = 1.0 if is_correct else 0.0
        elif qtype == "ORDERING" and isinstance(q.get("orderingItems"), list) and len(q["orderingItems"]) > 0:
            expected_seq = [str(it.get("text") if isinstance(it, dict) else it).strip() for it in q["orderingItems"]]
            try:
                chosen_seq = json.loads(chosen_raw) if chosen_raw.startswith("[") else []
            except Exception:
                chosen_seq = []
            matched = sum(
                1
                for e_item, c_item in zip(expected_seq, chosen_seq)
                if str(c_item).strip().lower() == e_item.lower()
            )
            correct_display = " → ".join(expected_seq)
            unit_earned = matched / len(expected_seq) if expected_seq else 0.0
            is_correct = matched == len(expected_seq) and len(chosen_seq) == len(expected_seq)
        elif qtype == "FILL_IN_BLANKS" and isinstance(q.get("blanks"), list) and len(q["blanks"]) > 0:
            blanks = [b for b in q["blanks"] if isinstance(b, dict)]
            try:
                chosen_obj = json.loads(chosen_raw) if chosen_raw.startswith("{") else {}
            except Exception:
                chosen_obj = {}
            matched = 0
            corr_parts = []
            for bidx, b in enumerate(blanks):
                bid = str(b.get("id") or f"b-{bidx}")
                expected_b = str(b.get("answer") or b.get("text") or "").strip()
                corr_parts.append(f"({bidx + 1}) {expected_b}")
                if _normalize_short(chosen_obj.get(bid)) == _normalize_short(expected_b) and expected_b:
                    matched += 1
            correct_display = " | ".join(corr_parts)
            unit_earned = matched / len(blanks) if blanks else 0.0
            is_correct = matched == len(blanks)
        elif qtype == "SHORT_ANSWER":
            expected_norm = _normalize_short(q.get("shortAnswer") if q.get("shortAnswer") is not None else correct_display)
            chosen_norm = _normalize_short(chosen_raw)
            correct_display = str(q.get("shortAnswer") if q.get("shortAnswer") is not None else correct_display)
            is_correct = bool(expected_norm and chosen_norm == expected_norm)
            unit_earned = 1.0 if is_correct else 0.0
        elif qtype == "ESSAY":
            correct_display = str(q.get("sampleAnswer") or correct_display or "Chấm tự luận theo tiêu chí Giảng viên")
            if essay_grading_mode == "manual":
                ai_res = {"ratio": 0.0, "is_correct": False, "feedback": "Chờ Giảng viên chấm điểm tự luận."}
                unit_earned = 0.0
                is_correct = False
            else:
                ai_res = grade_essay_with_ai(q, chosen_raw)
                unit_earned = float(ai_res.get("ratio", 0.0))
                is_correct = bool(ai_res.get("is_correct"))
        else:
            is_correct = bool(correct_display and chosen_raw.lower() == correct_display.lower())
            unit_earned = 1.0 if is_correct else 0.0

        q_max = max_scores[idx] if idx < len(max_scores) else round(10.0 / max(1, len(questions)), 2)
        earned_pts = round(unit_earned * q_max, 2)
        if is_correct:
            correct_count += 1
        total_score += earned_pts
        review_item: Dict[str, Any] = {
            "questionId": qid,
            "questionType": qtype,
            "sectionTitle": str(q.get("sectionTitle") or ""),
            "content": str(q.get("content") or q.get("question") or ""),
            "options": _normalize_options(q.get("options")),
            "chosenAnswer": chosen_raw,
            "correctAnswer": correct_display,
            "isCorrect": is_correct,
            "unitEarned": round(unit_earned, 4),
            "earnedScore": earned_pts,
            "points": q.get("points"),
            "maxScore": q_max,
            "essayRubric": q.get("essayRubric") if isinstance(q.get("essayRubric"), list) else [],
            "explanation": str(q.get("explanation") or q.get("solution") or ""),
        }
        if qtype == "ESSAY":
            review_item["aiFeedback"] = ai_res.get("feedback", "")
            review_item["aiEarnedRatio"] = unit_earned
            if essay_grading_mode == "manual":
                review_item["manualPending"] = True
        review_items.append(review_item)
    score = round(min(10.0, total_score), 2) if len(questions) > 0 else 0.0
    return score, correct_count, review_items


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
