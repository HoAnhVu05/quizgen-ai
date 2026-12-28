# -*- coding: utf-8 -*-
"""Observatory backfill, overview metrics, and trace listing."""
from __future__ import annotations

import json
import os
import re
import threading
import time
import weakref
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

from .quanta_observatory_constants import (
    DOMAIN_LABELS, FAIL_CATEGORY_LABELS, REPO_ROOT, _BACKFILL_LOCK, _DOWN_NOTE_RE, _EVO_CANDIDATES,
    _FACTUAL_OR_ACTION_RE, _FILE_PARENTS, _HARD_TOOL_ERROR_RE, _HIST_INCIDENT_RE, _HIST_QUOTA_429_RE,
    _HIST_RAW_LEAK_RE, _HIST_TOOL_ERR_RE, _HIST_UI_MISS_RE, _IMPLICIT_NEGATIVE_RE, _IMPLICIT_POSITIVE_RE,
    _PURE_CALENDAR_TIME_RE, _SYSTEM_ENTITY_RE, _resolve_evo_dir, _utc_now,
)

from .quanta_observatory_eval import evaluate_quanta_turn
from .quanta_observatory_engine_stats import (
    ACTIVE_DOMAINS,
    build_engine_health,
    build_model_breakdown,
    build_router_breakdown,
    build_tool_health,
    is_backfill_trace,
)

_LAST_BACKFILL_TS_BY_BIND: "weakref.WeakKeyDictionary[Any, float]" = weakref.WeakKeyDictionary()
_LAST_BACKFILL_TS_BY_URL: Dict[str, float] = {}
_BACKFILL_TTL_SECONDS = 600.0


def _get_backfill_ts(bind: Any) -> Optional[float]:
    if bind is None:
        return None
    try:
        return _LAST_BACKFILL_TS_BY_BIND.get(bind)
    except TypeError:
        return _LAST_BACKFILL_TS_BY_URL.get(str(getattr(bind, "url", id(bind))))


def _set_backfill_ts(bind: Any, ts: float) -> None:
    if bind is None:
        return
    try:
        _LAST_BACKFILL_TS_BY_BIND[bind] = ts
    except TypeError:
        _LAST_BACKFILL_TS_BY_URL[str(getattr(bind, "url", id(bind)))] = ts

_OBS_FACADE_MOD = None
def _obs():
    if _OBS_FACADE_MOD is not None:
        return _OBS_FACADE_MOD
    from . import quanta_observatory as _o
    return _o

def _percentile_int(vals: List[int], pct: float) -> int:
    if not vals:
        return 0
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, int(round((pct / 100.0) * (len(s) - 1)))))
    return int(s[idx])

def _classify_domains_fast(user_query: str, current_screen: str) -> List[str]:
    text_clean = re.sub(r"\s+", " ", (user_query or "")).strip()
    scores: Dict[str, int] = {dom: len(pat.findall(text_clean)) for dom, pat in _DOMAIN_LEXICAL_PATTERNS.items()}
    scr_dom = SCREEN_TO_DOMAIN.get((current_screen or "").strip().lower(), "")
    if scr_dom and scores.get(scr_dom, 0) > 0:
        scores[scr_dom] += 1
    ranked = sorted(DOMAINS, key=lambda d: scores[d], reverse=True)
    chosen = [d for d in ranked if scores[d] > 0][:2]
    if not chosen:
        chosen = [scr_dom] if scr_dom else ["general"]
    return chosen

def _load_user_email_map(db: Session) -> Dict[str, str]:
    try:
        rows = db.execute(text("SELECT id, email FROM auth.users")).fetchall()
        return {str(r[0]): str(r[1] or "") for r in rows if r and r[0]}
    except Exception:
        return {}

def _detect_historical_telemetry(
    user_query: str,
    reply_text: str,
    actions: Any,
    rag_sources: Any,
) -> Dict[str, Any]:
    act_list = actions if isinstance(actions, list) else []
    rag_list = rag_sources if isinstance(rag_sources, list) else []
    action_types = [str(a.get("type") or "") for a in act_list if isinstance(a, dict) and a.get("type")]
    called_tools: List[Dict[str, Any]] = [{"name": f"ui_action:{at}", "ok": True} for at in action_types]
    if rag_list:
        called_tools.append({"name": "search_textbook_rag", "ok": True})

    tool_errors: List[str] = []
    verifier_flags: List[str] = []
    incident_triggered = "[QUANTA_INCIDENT_RECOVERY]" in (user_query or "")
    is_429 = bool(_HIST_QUOTA_429_RE.search(reply_text or ""))
    if is_429:
        tool_errors.append("quota_429:historical_429")
    if _HIST_INCIDENT_RE.search(reply_text or ""):
        incident_triggered = True
        tool_errors.append("frontend_incident:historical_reply")
    if _HIST_UI_MISS_RE.search(reply_text or ""):
        tool_errors.append("execute_virtual_hands:UI_ELEMENT_NOT_FOUND")
    if _HIST_TOOL_ERR_RE.search(reply_text or ""):
        tool_errors.append("historical_backend_error")
    if _HIST_RAW_LEAK_RE.search(reply_text or ""):
        verifier_flags.append("historical_raw_leak")

    return {
        "historicalBackfill": True,
        "calledTools": called_tools,
        "toolErrors": tool_errors,
        "actionTypes": action_types,
        "verifierFlags": verifier_flags,
        "incidentTriggered": incident_triggered,
        "isQuota429": is_429,
        "latencyMs": 0,
    }

def backfill_traces_from_history(db: Session, max_messages: int = 10000, force: bool = False) -> int:
    """
    Idempotent backfill từ bảng lịch sử `ai.copilot_messages` sang `ai.quanta_turn_traces`
    để Admin Portal Quanta Observatory hiển thị đầy đủ dữ liệu thực chiến trước đó.
    """
    _obs().ensure_observatory_schema()
    with _BACKFILL_LOCK:
        bind = db.get_bind()
        now_mono = time.monotonic()
        last_ts = _get_backfill_ts(bind)
        if not force and last_ts is not None and (now_mono - last_ts) < _BACKFILL_TTL_SECONDS:
            return 0
        try:
            asst_ids = {
                str(r[0])
                for r in db.query(CopilotChatMessageDB.id).filter(CopilotChatMessageDB.role == "assistant").all()
            }
            if not asst_ids:
                _set_backfill_ts(bind, time.monotonic())
                return 0
            existing_rows = db.query(
                QuantaTurnTraceDB.id,
                QuantaTurnTraceDB.user_id,
                QuantaTurnTraceDB.user_query,
                QuantaTurnTraceDB.created_at,
            ).all()
            existing_ids = {str(r[0]) for r in existing_rows}
            expected_hist_ids = {f"hist-{aid}"[:80] for aid in asst_ids}
            if expected_hist_ids.issubset(existing_ids):
                _set_backfill_ts(bind, time.monotonic())
                return 0
            live_signatures = {
                (str(r[1]), re.sub(r"\s+", " ", str(r[2] or "")).strip()[:120], (r[3] or _utc_now()).strftime("%Y%m%d%H%M"))
                for r in existing_rows
                if not str(r[0]).startswith("hist-")
            }
            user_email_map = _load_user_email_map(db)

            all_msgs: List[CopilotChatMessageDB] = (
                db.query(CopilotChatMessageDB)
                .order_by(CopilotChatMessageDB.user_id.asc(), CopilotChatMessageDB.created_at.asc(), CopilotChatMessageDB.id.asc())
                .limit(max_messages)
                .all()
            )

            msgs_by_user: Dict[str, List[CopilotChatMessageDB]] = {}
            for m in all_msgs:
                msgs_by_user.setdefault(str(m.user_id), []).append(m)

            new_rows: List[QuantaTurnTraceDB] = []
            for uid, u_msgs in msgs_by_user.items():
                pending_user: Optional[CopilotChatMessageDB] = None
                prev_trace_row: Optional[QuantaTurnTraceDB] = None
                user_email = user_email_map.get(uid, "")

                for msg in u_msgs:
                    role_clean = (msg.role or "").strip().lower()
                    if role_clean == "user":
                        u_txt = re.sub(r"\s+", " ", (msg.content or "")).strip()
                        if prev_trace_row and u_txt:
                            msg_ts = msg.created_at or _utc_now()
                            prev_ts = prev_trace_row.created_at or msg_ts
                            age_sec = max(0.0, (msg_ts - prev_ts).total_seconds())
                            if age_sec <= 900:
                                if "[QUANTA_INCIDENT_RECOVERY]" in u_txt:
                                    prev_trace_row.incident_triggered = True
                                    prev_trace_row.auto_score = min(int(prev_trace_row.auto_score or 100), 40)
                                    prev_trace_row.verdict = "FAIL"
                                    prev_trace_row.fail_category = prev_trace_row.fail_category or "frontend_incident"
                                    prev_trace_row.diagnosis_note = (
                                        f"{prev_trace_row.diagnosis_note or ''} | Lượt kế tiếp Frontend báo Incident Recovery.".strip(" |")
                                    )
                                else:
                                    prev_q = re.sub(r"\s+", " ", str(prev_trace_row.user_query or "")).strip().lower()
                                    is_repeat = len(u_txt) >= 12 and u_txt.lower() == prev_q and age_sec <= 120
                                    if _IMPLICIT_NEGATIVE_RE.search(u_txt) or is_repeat:
                                        prev_trace_row.auto_score = min(int(prev_trace_row.auto_score or 100), 25)
                                        prev_trace_row.verdict = "FAIL"
                                        prev_trace_row.fail_category = "user_rejected"
                                        reason = (
                                            "User lặp lại y nguyên câu hỏi sau <120s"
                                            if is_repeat
                                            else f"User phản hồi không đạt ở lượt sau: '{u_txt[:80]}'"
                                        )
                                        prev_trace_row.diagnosis_note = f"{prev_trace_row.diagnosis_note or ''} | {reason}".strip(" |")
                                    elif _IMPLICIT_POSITIVE_RE.match(u_txt) and prev_trace_row.verdict == "PASS":
                                        prev_trace_row.auto_score = min(100, max(int(prev_trace_row.auto_score or 95), 98))
                        pending_user = msg
                        continue

                    if role_clean != "assistant":
                        continue

                    tid = f"hist-{msg.id}"[:80]
                    q_text = (pending_user.content if pending_user else "") or "[Phản hồi chủ động / Lịch sử hệ thống]"
                    screen = (
                        (pending_user.screen if pending_user and pending_user.screen else None)
                        or msg.screen
                        or "dashboard"
                    )
                    reply_text = str(msg.content or "").strip()
                    created_ts = msg.created_at or (pending_user.created_at if pending_user else None) or _utc_now()
                    sig = (uid, re.sub(r"\s+", " ", q_text).strip()[:120], created_ts.strftime("%Y%m%d%H%M"))
                    pending_user = None

                    if tid in existing_ids or sig in live_signatures:
                        continue

                    domains = _classify_domains_fast(q_text, screen)
                    routing = {"domains": domains, "routeMode": "lexical_backfill", "toolCount": 0}
                    telemetry = _detect_historical_telemetry(q_text, reply_text, msg.actions, msg.rag_sources)
                    ev = evaluate_quanta_turn(q_text, reply_text, routing=routing, telemetry=telemetry)

                    row = QuantaTurnTraceDB(
                        id=tid,
                        user_id=uid[:120],
                        user_email=user_email[:160],
                        screen=str(screen)[:50],
                        user_query=q_text[:4000],
                        assistant_reply=reply_text[:6000],
                        route_mode="lexical_backfill",
                        domains=domains,
                        tool_count=len(telemetry["calledTools"]),
                        called_tools=telemetry["calledTools"],
                        tool_errors=telemetry["toolErrors"],
                        action_types=telemetry["actionTypes"],
                        latency_ms=0,
                        prompt_tokens=max(12, len(q_text) // 4),
                        completion_tokens=max(12, len(reply_text) // 4),
                        model_name="historical-chat-log",
                        verifier_flags=telemetry["verifierFlags"],
                        incident_triggered=bool(ev["incidentTriggered"]),
                        auto_score=int(ev["autoScore"]),
                        verdict=str(ev["verdict"]),
                        fail_category=str(ev["failCategory"]),
                        diagnosis_note=str(ev["diagnosisNote"]),
                        resolution_status="OPEN",
                        created_at=created_ts,
                    )
                    new_rows.append(row)
                    existing_ids.add(tid)
                    prev_trace_row = row

            if new_rows:
                db.add_all(new_rows)
                db.commit()
            _set_backfill_ts(bind, time.monotonic())
            return len(new_rows)
        except Exception as exc:
            db.rollback()
            print(f"[OBSERVATORY] History backfill warning: {exc}")
            return 0

def _has_quota_429(r: QuantaTurnTraceDB) -> bool:
    if str(r.fail_category or "") == "quota_429":
        return True
    return any("quota_429" in str(e or "") for e in (r.tool_errors or [])) if isinstance(r.tool_errors, list) else False

def get_observatory_overview(db: Session, days: int = 14, include_backfill: bool = False) -> Dict[str, Any]:
    _obs().ensure_observatory_schema()
    _obs().backfill_traces_from_history(db)
    since = _utc_now() - timedelta(days=max(1, min(90, int(days or 14))))
    all_rows: List[QuantaTurnTraceDB] = (
        db.query(QuantaTurnTraceDB).filter(QuantaTurnTraceDB.created_at >= since).order_by(QuantaTurnTraceDB.created_at.asc()).all()
    )
    live_rows = [r for r in all_rows if not is_backfill_trace(r)]
    backfill_rows = [r for r in all_rows if is_backfill_trace(r)]
    rows = all_rows if include_backfill else live_rows

    total = len(rows)
    pass_cnt = sum(1 for r in rows if r.verdict == "PASS")
    suspect_cnt = sum(1 for r in rows if r.verdict == "SUSPECT")
    fail_cnt = sum(1 for r in rows if r.verdict == "FAIL")
    inc_cnt = sum(1 for r in rows if r.incident_triggered)
    upvote_cnt = sum(1 for r in rows if r.user_feedback == "up")
    downvote_cnt = sum(1 for r in rows if r.user_feedback == "down")
    quota_429_cnt = sum(1 for r in rows if _has_quota_429(r))
    open_fail_cnt = sum(1 for r in rows if r.verdict in ("FAIL", "SUSPECT") and r.resolution_status == "OPEN")
    frozen_cnt = db.query(QuantaTurnTraceDB).filter(QuantaTurnTraceDB.frozen_in_gate.is_(True)).count()
    fallback_all_cnt = sum(1 for r in live_rows if str(r.route_mode or "") == "fallback_all")
    lats = [int(r.latency_ms or 0) for r in rows if (r.latency_ms or 0) > 0]
    toks = [int(r.prompt_tokens or 0) for r in rows if (r.prompt_tokens or 0) > 0]
    total_tokens = sum(int(r.prompt_tokens or 0) + int(r.completion_tokens or 0) for r in rows)

    by_day: Dict[str, Dict[str, int]] = {}
    for r in rows:
        slot = by_day.setdefault((r.created_at or _utc_now()).strftime("%d/%m"), {"total": 0, "pass": 0, "suspect": 0, "fail": 0})
        slot["total"] += 1
        slot["pass" if r.verdict == "PASS" else ("suspect" if r.verdict == "SUSPECT" else "fail")] += 1
    daily_trend = [
        {"date": d, **s, "passRatePct": round(100.0 * s["pass"] / max(1, s["total"]), 1)}
        for d, s in by_day.items()
    ]
    cat_counts: Counter = Counter(r.fail_category for r in rows if r.fail_category)
    failure_breakdown = [{"category": cat, "label": FAIL_CATEGORY_LABELS.get(cat, cat), "count": cnt} for cat, cnt in cat_counts.most_common()]

    dom_stats: Dict[str, Dict[str, int]] = {d: {"total": 0, "pass": 0, "fail": 0} for d in ACTIVE_DOMAINS}
    for r in rows:
        doms = r.domains if isinstance(r.domains, list) and r.domains else ["general"]
        primary = str(doms[0])
        if primary == "general_admin":
            primary = "general"
        elif primary == "qgroup_forum":
            primary = "qgroup"
        if primary not in dom_stats:
            primary = "general"
        dom_stats[primary]["total"] += 1
        if r.verdict == "PASS":
            dom_stats[primary]["pass"] += 1
        elif r.verdict == "FAIL":
            dom_stats[primary]["fail"] += 1
    domain_breakdown = [
        {
            "domain": d, "label": DOMAIN_LABELS[d], **st,
            "passRatePct": round(100.0 * st["pass"] / st["total"], 1) if st["total"] > 0 else None,
        }
        for d, st in dom_stats.items()
    ]

    return {
        "windowDays": int(days),
        "includeBackfill": bool(include_backfill),
        "kpis": {
            "totalTurns": total, "liveTurnsCount": len(live_rows), "backfillTurnsCount": len(backfill_rows),
            "passCount": pass_cnt, "suspectCount": suspect_cnt, "failCount": fail_cnt,
            "passRatePct": round(100.0 * pass_cnt / total, 1) if total > 0 else 0.0,
            "incidentCount": inc_cnt, "dislikeCount": downvote_cnt,
            "userUpvoteCount": upvote_cnt, "userDownvoteCount": downvote_cnt,
            "quota429Count": quota_429_cnt, "openIssuesCount": open_fail_cnt, "frozenCasesCount": frozen_cnt,
            "avgLatencyMs": int(round(sum(lats) / len(lats))) if lats else 0,
            "p50LatencyMs": _percentile_int(lats, 50), "p95LatencyMs": _percentile_int(lats, 95),
            "avgPromptTokens": int(round(sum(toks) / len(toks))) if toks else 0, "totalTokens": total_tokens,
            "fallbackAllCount": fallback_all_cnt,
            "fallbackAllRatePct": round(100.0 * fallback_all_cnt / len(live_rows), 1) if live_rows else 0.0,
        },
        "dailyTrend": daily_trend,
        "failureBreakdown": failure_breakdown,
        "domainBreakdown": domain_breakdown,
        "engineHealth": build_engine_health(db),
        "modelBreakdown": build_model_breakdown(live_rows, _percentile_int),
        "routerBreakdown": build_router_breakdown(live_rows),
        "toolHealth": build_tool_health(rows, top_n=8),
    }
