# -*- coding: utf-8 -*-
"""Observatory trace serializer and paginated listing."""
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

from .quanta_observatory_constants import (
    DOMAIN_LABELS, FAIL_CATEGORY_LABELS, REPO_ROOT, _BACKFILL_LOCK, _DOWN_NOTE_RE, _EVO_CANDIDATES,
    _FACTUAL_OR_ACTION_RE, _FILE_PARENTS, _HARD_TOOL_ERROR_RE, _HIST_INCIDENT_RE, _HIST_QUOTA_429_RE,
    _HIST_RAW_LEAK_RE, _HIST_TOOL_ERR_RE, _HIST_UI_MISS_RE, _IMPLICIT_NEGATIVE_RE, _IMPLICIT_POSITIVE_RE,
    _PURE_CALENDAR_TIME_RE, _SYSTEM_ENTITY_RE, _resolve_evo_dir, _utc_now,
)

_OBS_FACADE_MOD = None
def _obs():
    if _OBS_FACADE_MOD is not None:
        return _OBS_FACADE_MOD
    from . import quanta_observatory as _o
    return _o

def _serialize_trace(r: QuantaTurnTraceDB) -> Dict[str, Any]:
    return {
        "id": r.id,
        "userId": r.user_id,
        "userEmail": r.user_email or "",
        "screen": r.screen or "dashboard",
        "userQuery": r.user_query,
        "assistantReply": r.assistant_reply,
        "routeMode": r.route_mode or "fallback_all",
        "domains": r.domains or [],
        "toolCount": int(r.tool_count or 0),
        "calledTools": r.called_tools or [],
        "toolErrors": r.tool_errors or [],
        "actionTypes": r.action_types or [],
        "latencyMs": int(r.latency_ms or 0),
        "promptTokens": int(r.prompt_tokens or 0),
        "completionTokens": int(r.completion_tokens or 0),
        "modelName": r.model_name or "",
        "verifierFlags": r.verifier_flags or [],
        "incidentTriggered": bool(r.incident_triggered),
        "autoScore": int(r.auto_score or 0),
        "verdict": r.verdict,
        "failCategory": r.fail_category or "",
        "failCategoryLabel": FAIL_CATEGORY_LABELS.get(r.fail_category or "", ""),
        "diagnosisNote": r.diagnosis_note or "",
        "userFeedback": r.user_feedback or "",
        "feedbackReason": r.feedback_reason or "",
        "resolutionStatus": r.resolution_status or "OPEN",
        "frozenInGate": bool(r.frozen_in_gate),
        "fixedVersion": r.fixed_version or "",
        "createdAt": r.created_at.isoformat() if r.created_at else "",
    }

def list_observatory_traces(
    db: Session,
    verdict: Optional[str] = None,
    domain: Optional[str] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    user_email: Optional[str] = None,
    days: Optional[int] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    feedback: Optional[str] = None,
    fail_category: Optional[str] = None,
    incident_only: Optional[bool] = None,
    limit: int = 40,
    offset: int = 0,
    max_limit: int = 100,
) -> Dict[str, Any]:
    _obs().ensure_observatory_schema()
    _obs().backfill_traces_from_history(db)
    q = db.query(QuantaTurnTraceDB)
    if verdict and verdict.upper() in ("PASS", "SUSPECT", "FAIL"):
        q = q.filter(QuantaTurnTraceDB.verdict == verdict.upper())
    elif verdict and verdict.upper() == "ISSUES":
        q = q.filter(QuantaTurnTraceDB.verdict.in_(["FAIL", "SUSPECT"]))
    if status and status.upper() in ("OPEN", "FROZEN_GATE", "FIXED", "IGNORED"):
        q = q.filter(QuantaTurnTraceDB.resolution_status == status.upper())
    if user_email and user_email.strip():
        q = q.filter(QuantaTurnTraceDB.user_email.ilike(f"%{user_email.strip()}%"))
    if days is not None and int(days) > 0:
        since_dt = _utc_now() - timedelta(days=max(1, min(365, int(days))))
        q = q.filter(QuantaTurnTraceDB.created_at >= since_dt)
    if date_from and date_from.strip():
        try:
            df = datetime.fromisoformat(date_from.strip().replace("Z", "+00:00"))
            if df.tzinfo is not None:
                df = df.astimezone(timezone.utc).replace(tzinfo=None)
            q = q.filter(QuantaTurnTraceDB.created_at >= df)
        except ValueError:
            pass
    if date_to and date_to.strip():
        try:
            dt_end = datetime.fromisoformat(date_to.strip().replace("Z", "+00:00"))
            if dt_end.tzinfo is not None:
                dt_end = dt_end.astimezone(timezone.utc).replace(tzinfo=None)
            q = q.filter(QuantaTurnTraceDB.created_at <= dt_end)
        except ValueError:
            pass
    fb_clean = str(feedback or "").strip().lower()
    if fb_clean in ("up", "down"):
        q = q.filter(QuantaTurnTraceDB.user_feedback == fb_clean)
    elif fb_clean == "none":
        q = q.filter((QuantaTurnTraceDB.user_feedback == "") | (QuantaTurnTraceDB.user_feedback.is_(None)))
    if fail_category and fail_category.strip():
        q = q.filter(QuantaTurnTraceDB.fail_category == fail_category.strip())
    if incident_only is True:
        q = q.filter(QuantaTurnTraceDB.incident_triggered.is_(True))
    if search and search.strip():
        like_pat = f"%{search.strip()}%"
        q = q.filter(
            (QuantaTurnTraceDB.user_query.ilike(like_pat))
            | (QuantaTurnTraceDB.user_email.ilike(like_pat))
            | (QuantaTurnTraceDB.diagnosis_note.ilike(like_pat))
        )

    scan_cap = max(300, min(2000, int(max_limit or 100) * 2))
    rows = q.order_by(desc(QuantaTurnTraceDB.created_at)).limit(scan_cap).all()
    if domain and domain.strip():
        dom_f = domain.strip()
        rows = [r for r in rows if isinstance(r.domains, list) and dom_f in r.domains]

    total = len(rows)
    cap = max(1, min(max(1, int(max_limit or 100)), int(limit or 40)))
    off = max(0, int(offset or 0))
    return {
        "total": total,
        "items": [_serialize_trace(r) for r in rows[off : off + cap]],
    }
