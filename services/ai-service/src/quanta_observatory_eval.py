# -*- coding: utf-8 -*-
"""4-signal turn evaluator, trace recorder, and feedback handler."""
from __future__ import annotations

import json
import os
import re
import threading
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import desc, text
from sqlalchemy.orm import Session

try:
    from .database import Base, engine as default_engine
    from .models import CopilotChatMessageDB, QuantaEpisodicMemoryDB, QuantaEvolutionReleaseDB, QuantaTurnTraceDB
    from .copilot_router import DOMAINS, SCREEN_TO_DOMAIN, _DOMAIN_LEXICAL_PATTERNS
    from .quanta_trace_auditor import audit_turn_advanced_signals, is_implicit_frustration_or_correction
except ImportError:
    from src.database import Base, engine as default_engine
    from src.models import CopilotChatMessageDB, QuantaEpisodicMemoryDB, QuantaEvolutionReleaseDB, QuantaTurnTraceDB
    from src.copilot_router import DOMAINS, SCREEN_TO_DOMAIN, _DOMAIN_LEXICAL_PATTERNS
    from src.quanta_trace_auditor import audit_turn_advanced_signals, is_implicit_frustration_or_correction

import sys
from .quanta_observatory_constants import (
    DOMAIN_LABELS, FAIL_CATEGORY_LABELS, REPO_ROOT, _BACKFILL_LOCK, _DOWN_NOTE_RE, _EVO_CANDIDATES,
    _FACTUAL_OR_ACTION_RE, _FILE_PARENTS, _HARD_TOOL_ERROR_RE, _HIST_INCIDENT_RE, _HIST_QUOTA_429_RE,
    _HIST_RAW_LEAK_RE, _HIST_TOOL_ERR_RE, _HIST_UI_MISS_RE, _IMPLICIT_NEGATIVE_RE, _IMPLICIT_POSITIVE_RE,
    _PURE_CALENDAR_TIME_RE, _SYSTEM_ENTITY_RE, _resolve_evo_dir, _utc_now,
)

from .quanta_observatory_traces import _serialize_trace

_OBS_FACADE_MOD = None
def _obs():
    if _OBS_FACADE_MOD is not None:
        return _OBS_FACADE_MOD
    from . import quanta_observatory as _o
    return _o

def evaluate_quanta_turn(
    user_query: str,
    reply_text: str,
    routing: Optional[Dict[str, Any]] = None,
    telemetry: Optional[Dict[str, Any]] = None,
    usage: Optional[Dict[str, Any]] = None,
    prev_trace: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Chấm điểm tự động lượt trả lời theo Tín hiệu 1 (Execution Truth)."""
    r = routing or {}
    t = telemetry or {}
    called = t.get("calledTools") or []
    tool_errors = [str(e) for e in (t.get("toolErrors") or []) if e]
    verifier_flags = [str(f) for f in (t.get("verifierFlags") or []) if f]
    incident_triggered = bool(t.get("incidentTriggered")) or ("[QUANTA_INCIDENT_RECOVERY]" in (user_query or ""))
    is_429 = bool(t.get("isQuota429")) or any("quota_429" in e or "429" in e for e in tool_errors)
    route_mode = str(r.get("routeMode") or "fallback_all")

    score = 100
    fail_cat = ""
    notes: List[str] = []

    if is_429:
        score -= 70
        fail_cat = "quota_429"
        notes.append("Chạm giới hạn Quota Gemini (429)")

    if incident_triggered:
        score -= 55
        if not fail_cat:
            fail_cat = "frontend_incident"
        notes.append("Bàn tay ảo trên trình duyệt gặp sự cố và kích hoạt Incident Recovery")

    if any("UI_ELEMENT_NOT_FOUND" in e or "INVALID_UI_TARGET_IS_ZONE" in e for e in tool_errors):
        score -= 45
        if not fail_cat:
            fail_cat = "ui_lookup_miss"
        notes.append("Gọi nhầm ID nút hoặc tên Zone khi điều khiển UI")
    elif any(e.startswith("agent_exception:") for e in tool_errors):
        score -= 60
        if not fail_cat:
            fail_cat = "tool_error"
        notes.append("Ngoại lệ trong vòng lặp Agentic ReAct")
    elif any(_HARD_TOOL_ERROR_RE.search(e.split(":", 1)[-1] if ":" in e and not e.startswith("HTTP_") else e) or e.startswith(("HTTP_4", "HTTP_5")) for e in tool_errors):
        score -= 45
        if not fail_cat:
            fail_cat = "tool_error"
        notes.append(f"Lỗi thực thi công cụ / API nghiêm trọng: {', '.join(tool_errors[:2])}")
    elif tool_errors:
        score -= 20
        if not fail_cat:
            fail_cat = "tool_error"
        notes.append(f"Tool trả về mã kiểm soát: {', '.join(tool_errors[:2])}")

    if verifier_flags:
        real_sanitized = any(str(f) not in ("ui_whitelist_sanitized", "fallback_model") for f in verifier_flags)
        if real_sanitized:
            score -= 25
            if not fail_cat:
                fail_cat = "verifier_sanitized"
            notes.append("Verifier phải cắt vá câu trả lời (rò mã nội bộ hoặc link chưa xác thực)")
        elif "ui_whitelist_sanitized" in verifier_flags:
            score -= 5
            notes.append("Đã tự động che mã ID nội bộ trước khi hiển thị")

    sig_counts = Counter(
        (str(c.get("name") or ""), str(c.get("argsSig") or ""))
        for c in called
        if isinstance(c, dict) and c.get("argsSig")
    )
    has_sig_events = bool(sig_counts)
    if has_sig_events:
        max_repeat = max(sig_counts.values(), default=0)
    else:
        tool_name_counts = Counter(str(c.get("name") or "") for c in called if isinstance(c, dict))
        max_repeat = max(tool_name_counts.values(), default=0)
    failed_repeat = max(
        Counter(
            (str(c.get("name") or ""), str(c.get("errorCode") or ""))
            for c in called
            if isinstance(c, dict) and not c.get("ok", True)
        ).values(),
        default=0,
    )
    if max_repeat >= 3 or failed_repeat >= 2:
        score -= 25
        if not fail_cat:
            fail_cat = "routing_miss"
        if failed_repeat >= 2:
            notes.append(f"Lặp lại lệnh lỗi cùng mã {failed_repeat} lần liên tiếp")
        else:
            notes.append(f"Lặp lại một lời gọi tool y hệt {max_repeat} lần liên tiếp")

    is_historical_clean_answer = (
        bool(t.get("historicalBackfill"))
        and not tool_errors
        and not verifier_flags
        and not incident_triggered
        and len((reply_text or "").strip()) >= 25
    )
    is_pure_time_answer = bool(
        _PURE_CALENDAR_TIME_RE.search(user_query or "")
        and not _SYSTEM_ENTITY_RE.search(user_query or "")
        and len((reply_text or "").strip()) >= 15
    )
    is_valid_cancel_turn = (
        str(r.get("v3Path") or route_mode or "") in ("resume_flow", "cancel_noop")
        and bool(re.match(r"^\s*hủy\s+thao\s+tác\b", user_query or "", re.IGNORECASE))
    ) or (
        bool(re.match(r"^\s*hủy\s+thao\s+tác\s*:", user_query or "", re.IGNORECASE))
        and "đã hủy" in (reply_text or "").lower()
    )
    act_types_set = {str(x).strip().lower() for x in (t.get("actionTypes") or []) if x}
    is_gate_or_clarify = bool(act_types_set & {"confirmation_required", "disambiguation_choices"})
    if (
        not called
        and not is_historical_clean_answer
        and not is_pure_time_answer
        and not is_valid_cancel_turn
        and not is_gate_or_clarify
        and route_mode != "casual_bypass"
        and _FACTUAL_OR_ACTION_RE.search(user_query or "")
        and "giới hạn theo gói" not in (reply_text or "").lower()
    ):
        score -= 22
        if not fail_cat:
            fail_cat = "empty_tool_miss"
        notes.append("Câu hỏi đòi hỏi dữ liệu/thao tác nhưng không gọi tool nào")

    adv_delta, adv_cat, adv_notes = audit_turn_advanced_signals(
        user_query, reply_text, routing=r, telemetry=t, usage=usage, prev_trace=prev_trace
    )
    if adv_delta:
        score += adv_delta
        if adv_cat and (not fail_cat or fail_cat == "empty_tool_miss"):
            fail_cat = adv_cat
        notes.extend(adv_notes)

    score = max(0, min(100, score))
    if score < 60:
        verdict = "FAIL"
    elif score < 85:
        verdict = "SUSPECT"
    else:
        verdict = "PASS"

    return {
        "autoScore": score,
        "verdict": verdict,
        "failCategory": fail_cat,
        "diagnosisNote": "; ".join(notes) if notes else "Thực thi sạch, không phát hiện bất thường.",
        "incidentTriggered": incident_triggered,
    }

def _apply_implicit_user_signal(db: Session, user_id: str, new_query: str) -> None:
    """Tín hiệu 2: Nếu user phản đối hoặc gửi lại y hệt câu trước trong 120s, đánh FAIL lượt ngay trước."""
    q_clean = re.sub(r"\s+", " ", (new_query or "")).strip()
    if not q_clean or re.match(r"^\s*hủy\s+thao\s+tác\s*:", q_clean, re.IGNORECASE):
        return
    prev = (
        db.query(QuantaTurnTraceDB)
        .filter(QuantaTurnTraceDB.user_id == user_id)
        .order_by(desc(QuantaTurnTraceDB.created_at))
        .first()
    )
    if not prev:
        return

    now = _utc_now()
    age_sec = (now - (prev.created_at or now)).total_seconds()
    if age_sec > 900:
        return

    if "[QUANTA_INCIDENT_RECOVERY]" in q_clean:
        prev.incident_triggered = True
        prev.auto_score = min(int(prev.auto_score or 100), 40)
        prev.verdict = "FAIL"
        prev.fail_category = prev.fail_category or "frontend_incident"
        prev.diagnosis_note = f"{prev.diagnosis_note or ''} | Lượt kế tiếp Frontend báo Incident Recovery.".strip(" |")
        _obs()._revoke_episode_by_trace_id(str(prev.id))
        return

    prev_q_clean = re.sub(r"\s+", " ", str(prev.user_query or "")).strip().lower()
    is_repeat = len(q_clean) >= 12 and q_clean.lower() == prev_q_clean and age_sec <= 120
    if _IMPLICIT_NEGATIVE_RE.search(q_clean) or is_implicit_frustration_or_correction(q_clean) or is_repeat:
        if prev.user_feedback != "up":
            prev.auto_score = min(int(prev.auto_score or 100), 25)
            prev.verdict = "FAIL"
            prev.fail_category = "user_rejected"
            reason = "User lặp lại y nguyên câu hỏi sau <120s" if is_repeat else f"User phản hồi không đạt ở lượt sau: '{q_clean[:80]}'"
            prev.diagnosis_note = f"{prev.diagnosis_note or ''} | {reason}".strip(" |")
            _obs()._revoke_episode_by_trace_id(str(prev.id))
    elif _IMPLICIT_POSITIVE_RE.match(q_clean) and prev.verdict == "PASS":
        prev.auto_score = min(100, max(int(prev.auto_score or 95), 98))

def _apply_piggyback_prev_eval(db: Session, user_id: str, prev_eval: Optional[Dict[str, Any]]) -> bool:
    """Piggyback AI Judge: chỉ hạ PASS -> SUSPECT khi LLM xác nhận lượt trước chưa làm hài lòng user (CẤM lật FAIL -> PASS)."""
    if not isinstance(prev_eval, dict) or prev_eval.get("satisfied") is not False:
        return False
    prev = (
        db.query(QuantaTurnTraceDB)
        .filter(QuantaTurnTraceDB.user_id == user_id)
        .order_by(desc(QuantaTurnTraceDB.created_at))
        .first()
    )
    if not prev:
        return False
    now = _utc_now()
    if (now - (prev.created_at or now)).total_seconds() > 900:
        return False
    if prev.verdict != "PASS" or prev.user_feedback == "up":
        return False

    reason = str(prev_eval.get("reason") or "Phản hồi lượt sau cho thấy chưa đạt kỳ vọng.").strip()[:140]
    prev.auto_score = max(0, int(prev.auto_score or 100) - 25)
    prev.verdict = "SUSPECT"
    flags = list(prev.verifier_flags or [])
    if "ai_prev_turn_unsatisfied" not in flags:
        flags.append("ai_prev_turn_unsatisfied")
    prev.verifier_flags = flags
    prev.fail_category = prev.fail_category or "ai_prev_turn_unsatisfied"
    prev.diagnosis_note = f"{prev.diagnosis_note or ''} | [Piggyback AI Judge] {reason}".strip(" |")
    _obs()._revoke_episode_by_trace_id(str(prev.id))
    return True

def record_observatory_turn(
    db: Session,
    user_id: str,
    user_email: str,
    message: str,
    context: Optional[Dict[str, Any]],
    final_event: Dict[str, Any],
    trace_id: Optional[str] = None,
) -> Optional[str]:
    _obs().ensure_observatory_schema()
    tid = trace_id or f"tr-{uuid4().hex[:14]}"
    try:
        _apply_implicit_user_signal(db, user_id, message)
        telemetry = final_event.get("telemetry") or {}
        _apply_piggyback_prev_eval(db, user_id, telemetry.get("prevEval"))
        prev_row = (
            db.query(QuantaTurnTraceDB)
            .filter(QuantaTurnTraceDB.user_id == user_id)
            .order_by(desc(QuantaTurnTraceDB.created_at))
            .first()
        )
        prev_trace_ctx: Optional[Dict[str, Any]] = None
        if prev_row and (_utc_now() - (prev_row.created_at or _utc_now())).total_seconds() <= 180:
            prev_trace_ctx = {"actionTypes": list(prev_row.action_types or [])}
        routing = final_event.get("routing") or {}
        usage = final_event.get("usage") or {}
        reply_text = str(final_event.get("reply") or "").strip()

        ev = evaluate_quanta_turn(message, reply_text, routing=routing, telemetry=telemetry, usage=usage, prev_trace=prev_trace_ctx)
        row = QuantaTurnTraceDB(
            id=tid,
            user_id=str(user_id),
            user_email=str(user_email or (context or {}).get("userEmail") or "")[:160],
            screen=str((context or {}).get("currentScreen") or "dashboard")[:50],
            user_query=(message or "")[:4000],
            assistant_reply=reply_text[:6000],
            route_mode=str(routing.get("routeMode") or "fallback_all")[:40],
            domains=routing.get("domains") or [],
            tool_count=int(routing.get("toolCount") or 0),
            called_tools=telemetry.get("calledTools") or [],
            tool_errors=telemetry.get("toolErrors") or [],
            action_types=telemetry.get("actionTypes") or [],
            latency_ms=int(telemetry.get("latencyMs") or 0),
            prompt_tokens=int(usage.get("promptTokens") or 0),
            completion_tokens=int(usage.get("completionTokens") or 0),
            model_name=str(usage.get("model") or "gemini-2.5-flash")[:80],
            verifier_flags=telemetry.get("verifierFlags") or [],
            incident_triggered=bool(ev["incidentTriggered"]),
            auto_score=int(ev["autoScore"]),
            verdict=str(ev["verdict"]),
            fail_category=str(ev["failCategory"]),
            diagnosis_note=str(ev["diagnosisNote"]),
            resolution_status="OPEN",
            created_at=_utc_now(),
        )
        db.add(row)
        db.commit()
        if str(ev.get("verdict") or "") == "PASS" and int(ev.get("autoScore") or 0) >= 85:
            ep_payload = _serialize_trace(row)
            if isinstance(telemetry.get("executedPlan"), list) and telemetry.get("executedPlan"):
                ep_payload["executedPlan"] = telemetry.get("executedPlan")
            _obs()._record_episode_from_trace(ep_payload, auto_promote=True)
        return tid
    except Exception as exc:
        db.rollback()
        print(f"[OBSERVATORY] Record trace warning: {exc}")
        return None

def record_user_feedback(db: Session, user_id: str, trace_id: str, vote: str, reason: str = "") -> Dict[str, Any]:
    _obs().ensure_observatory_schema()
    clean_vote = (vote or "").strip().lower()
    if clean_vote == "none":
        clean_vote = ""
    if clean_vote not in ("up", "down", ""):
        raise ValueError("vote phải là 'up', 'down' hoặc 'none'")
    row = db.query(QuantaTurnTraceDB).filter(QuantaTurnTraceDB.id == trace_id).first()
    if not row:
        raise KeyError("Không tìm thấy trace_id tương ứng")
    if str(row.user_id) != str(user_id):
        raise PermissionError("Không có quyền đánh giá lượt chat của tài khoản khác")

    prev_vote = str(row.user_feedback or "").strip().lower()
    row.user_feedback = clean_vote
    row.feedback_reason = "" if clean_vote == "" else (reason or "").strip()[:255]
    if clean_vote == "":
        if row.fail_category == "user_rejected":
            has_tool_errors = bool(row.tool_errors)
            has_incident = bool(getattr(row, "incident_triggered", False))
            if not has_tool_errors and not has_incident:
                row.verdict = "PASS"
                row.fail_category = ""
                if int(row.auto_score or 0) <= 20:
                    row.auto_score = 90
            cleaned_note = _DOWN_NOTE_RE.sub("", f" | {row.diagnosis_note or ''}").strip(" |")
            row.diagnosis_note = cleaned_note
        if prev_vote == "up" and not bool(getattr(row, "frozen_in_gate", False)):
            _obs()._revoke_episode_by_trace_id(str(row.id))
    elif clean_vote == "down":
        row.verdict = "FAIL"
        row.fail_category = row.fail_category or "user_rejected"
        row.auto_score = min(int(row.auto_score or 100), 20)
        base_note = _DOWN_NOTE_RE.sub("", f" | {row.diagnosis_note or ''}").strip(" |")
        suffix = f"User bấm 👎 ({row.feedback_reason})" if row.feedback_reason else "User bấm 👎 đánh giá chưa đạt"
        row.diagnosis_note = f"{base_note} | {suffix}".strip(" |")
        _obs()._revoke_episode_by_trace_id(str(row.id))
    else:
        if row.fail_category == "user_rejected" or row.verdict == "SUSPECT":
            row.verdict = "PASS"
            row.fail_category = ""
            row.auto_score = max(int(row.auto_score or 85), 95)
            row.diagnosis_note = _DOWN_NOTE_RE.sub("", f" | {row.diagnosis_note or ''}").strip(" |")
    db.commit()
    if clean_vote == "up" and row.verdict == "PASS":
        _obs()._record_episode_from_trace(_serialize_trace(row), auto_promote=True)
    return {"traceId": row.id, "userFeedback": row.user_feedback, "verdict": row.verdict}
