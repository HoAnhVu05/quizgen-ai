# -*- coding: utf-8 -*-
"""Attempt timing, question normalization, answer stripping, and auto-grading helpers."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import assert_email_owner, assert_group_owner
from ..essay_grader import grade_essay_with_ai
from ..models import StudentAttemptDB, StudyAssignmentDB, StudyGroupDB
from .assignments import _iso_z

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
