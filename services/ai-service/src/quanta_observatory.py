# -*- coding: utf-8 -*-
"""Quanta AI Quality Observatory facade (preserves test patch targets)."""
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

import sys as _sys
from .quanta_observatory_constants import (
    DOMAIN_LABELS, FAIL_CATEGORY_LABELS, REPO_ROOT, _BACKFILL_LOCK, _DOWN_NOTE_RE, _EVO_CANDIDATES,
    _FACTUAL_OR_ACTION_RE, _FILE_PARENTS, _HARD_TOOL_ERROR_RE, _HIST_INCIDENT_RE, _HIST_QUOTA_429_RE,
    _HIST_RAW_LEAK_RE, _HIST_TOOL_ERR_RE, _HIST_UI_MISS_RE, _IMPLICIT_NEGATIVE_RE, _IMPLICIT_POSITIVE_RE,
    _PURE_CALENDAR_TIME_RE, _SYSTEM_ENTITY_RE, _resolve_evo_dir, _utc_now,
)
_SCHEMA_READY = False

def ensure_observatory_schema(engine: Any = None) -> None:
    global _SCHEMA_READY
    target = engine or default_engine
    try:
        QuantaTurnTraceDB.__table__.create(bind=target, checkfirst=True)
        QuantaEvolutionReleaseDB.__table__.create(bind=target, checkfirst=True)
        QuantaEpisodicMemoryDB.__table__.create(bind=target, checkfirst=True)
        with target.begin() as conn:
            dialect = str(getattr(target.dialect, "name", "") or "").lower()
            if dialect == "postgresql":
                conn.execute(text("ALTER TABLE ai.copilot_messages ADD COLUMN IF NOT EXISTS trace_id VARCHAR(80)"))
            else:
                cols = {str(r[1]) for r in conn.execute(text("PRAGMA table_info(copilot_messages)")).fetchall()}
                if cols and "trace_id" not in cols:
                    conn.execute(text("ALTER TABLE copilot_messages ADD COLUMN trace_id VARCHAR(80)"))
        _SCHEMA_READY = True
    except Exception as exc:
        print(f"[OBSERVATORY] Schema ensure warning: {exc}")

def _seed_releases_if_empty(db: Session) -> None:
    """Đồng bộ không phá hủy các mốc nâng cấp mới từ `docs/quanta_evolution/changelog.json` vào DB."""
    ensure_observatory_schema()
    evo_dir = _resolve_evo_dir()
    if not evo_dir:
        return
    changelog_file = evo_dir / "changelog.json"
    if not changelog_file.is_file():
        return
    try:
        data = json.loads(changelog_file.read_text(encoding="utf-8"))
        changed = False
        for item in data.get("releases") or []:
            ver = str(item.get("version") or "").strip()
            if not ver:
                continue
            exists = db.query(QuantaEvolutionReleaseDB).filter(QuantaEvolutionReleaseDB.version == ver).first()
            if exists:
                cur_metrics = dict(exists.metrics or {})
                new_metrics = item.get("metrics") or {}
                merged_metrics = {**new_metrics, **cur_metrics}
                if len(merged_metrics) > len(cur_metrics):
                    exists.metrics = merged_metrics
                    changed = True
                continue
            db.add(
                QuantaEvolutionReleaseDB(
                    id=str(item.get("id") or f"rel-{uuid4().hex[:8]}"),
                    version=ver,
                    title=str(item.get("title") or ver)[:200],
                    summary=str(item.get("summary") or ""),
                    commit_ref=str(item.get("commitRef") or "")[:80],
                    jira_refs=item.get("jiraRefs") or [],
                    metrics=item.get("metrics") or {},
                    fixed_issues=item.get("fixedIssues") or [],
                    gate_status=str(item.get("gateStatus") or "PASSED"),
                )
            )
            changed = True
        if changed:
            db.commit()
    except Exception as exc:
        db.rollback()
        print(f"[OBSERVATORY] Sync changelog warning: {exc}")

def _revoke_episode_by_trace_id(trace_id: str) -> None:
    try:
        try:
            from .quanta_v3.episodic_memory import revoke_verified_episode
        except ImportError:
            try:
                from src.quanta_v3.episodic_memory import revoke_verified_episode
            except ImportError:
                from quanta_v3.episodic_memory import revoke_verified_episode
        revoke_verified_episode(trace_id)
    except Exception as exc:
        print(f"[OBSERVATORY] Could not revoke episode {trace_id}: {exc}")

def _record_episode_from_trace(
    trace_dict: Dict[str, Any],
    correction_note: str = "",
    auto_promote: bool = False,
) -> None:
    """Đẩy trace đã kiểm chứng sang Quanta v3 Episodic Memory (an toàn với lỗi import/IO)."""
    try:
        try:
            from .quanta_v3.episodic_memory import record_verified_episode
        except ImportError:
            try:
                from src.quanta_v3.episodic_memory import record_verified_episode
            except ImportError:
                from quanta_v3.episodic_memory import record_verified_episode
        record_verified_episode(trace_dict, correction_note=correction_note, auto_promote=auto_promote)
    except Exception as exc:
        print(f"[OBSERVATORY] Could not record verified episode: {exc}")

def freeze_trace_to_gate(db: Session, trace_id: str) -> Dict[str, Any]:
    ensure_observatory_schema()
    row = db.query(QuantaTurnTraceDB).filter(QuantaTurnTraceDB.id == trace_id).first()
    if not row:
        raise KeyError("Không tìm thấy trace_id")
    row.frozen_in_gate = True
    if row.resolution_status == "OPEN":
        row.resolution_status = "FROZEN_GATE"
    db.commit()

    case_entry = {
        "id": f"frozen-{row.id}",
        "traceId": row.id,
        "domain": (row.domains or ["general"])[0],
        "screen": row.screen or "dashboard",
        "query": row.user_query,
        "failCategory": row.fail_category or "",
        "diagnosisNote": row.diagnosis_note or "",
        "frozenAt": _utc_now().replace(microsecond=0).isoformat() + "Z",
    }

    evo_dir = _resolve_evo_dir()
    if evo_dir:
        try:
            f_path = evo_dir / "frozen_cases.json"
            existing = json.loads(f_path.read_text(encoding="utf-8")) if f_path.is_file() else {"frozenCases": []}
            cases = existing.get("frozenCases") or []
            if not any(c.get("traceId") == row.id for c in cases):
                cases.append(case_entry)
                f_path.write_text(json.dumps({"frozenCases": cases}, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:
            print(f"[OBSERVATORY] Could not write frozen_cases.json: {exc}")

    serialized = _serialize_trace(row)
    # Chống tự đầu độc Episodic Memory: KHÔNG BAO GIỜ promote trace FAIL/SUSPECT thành ACTIVE episode khi chưa có expectedPlan chuẩn
    if str(row.verdict or "").upper() == "PASS":
        _record_episode_from_trace(serialized, correction_note=str(row.diagnosis_note or ""))
    else:
        _revoke_episode_by_trace_id(str(row.id))
    return {"trace": serialized, "frozenCase": case_entry}

def resolve_trace(
    db: Session,
    trace_id: str,
    resolution_status: str = "FIXED",
    fixed_version: str = "",
    expected_plan: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    ensure_observatory_schema()
    row = db.query(QuantaTurnTraceDB).filter(QuantaTurnTraceDB.id == trace_id).first()
    if not row:
        raise KeyError("Không tìm thấy trace_id")
    clean_st = (resolution_status or "FIXED").strip().upper()
    if clean_st not in ("OPEN", "FROZEN_GATE", "FIXED", "IGNORED"):
        raise ValueError("Trạng thái resolutionStatus không hợp lệ")
    row.resolution_status = clean_st
    if fixed_version.strip():
        row.fixed_version = fixed_version.strip()[:40]
    db.commit()
    serialized = _serialize_trace(row)
    if clean_st == "FIXED":
        has_verified_plan = isinstance(expected_plan, list) and len(expected_plan) > 0
        if str(row.verdict or "").upper() == "PASS" or has_verified_plan:
            if has_verified_plan:
                serialized["executedPlan"] = expected_plan
            note = f"Fixed in {row.fixed_version}: {row.diagnosis_note or ''}".strip(": ")
            _record_episode_from_trace(serialized, correction_note=note)
        else:
            _revoke_episode_by_trace_id(str(row.id))
    return serialized

def get_release_gate_report(db: Session) -> Dict[str, Any]:
    ensure_observatory_schema()
    frozen_cnt = db.query(QuantaTurnTraceDB).filter(QuantaTurnTraceDB.frozen_in_gate.is_(True)).count()
    evo_dir = _resolve_evo_dir()
    report: Dict[str, Any] = {
        "gateVersion": "v2.0",
        "overallStatus": "PASSED",
        "checks": [],
        "thresholds": {},
        "frozenCasesCount": frozen_cnt,
    }
    if evo_dir and (evo_dir / "latest_gate.json").is_file():
        try:
            parsed = json.loads((evo_dir / "latest_gate.json").read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                report.update(parsed)
                report["frozenCasesCount"] = max(int(parsed.get("frozenCasesCount") or 0), frozen_cnt)
        except Exception:
            pass
    return report

def get_evolution_history(db: Session) -> List[Dict[str, Any]]:
    _seed_releases_if_empty(db)
    rows = db.query(QuantaEvolutionReleaseDB).order_by(QuantaEvolutionReleaseDB.created_at.asc()).all()
    return [
        {
            "id": r.id,
            "version": r.version,
            "title": r.title,
            "summary": r.summary or "",
            "commitRef": r.commit_ref or "",
            "jiraRefs": r.jira_refs or [],
            "metrics": r.metrics or {},
            "fixedIssues": r.fixed_issues or [],
            "gateStatus": r.gate_status or "PASSED",
            "createdAt": r.created_at.isoformat() if r.created_at else "",
        }
        for r in rows
    ]

def upsert_evolution_release(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    _seed_releases_if_empty(db)
    ver = str(payload.get("version") or "").strip()
    title = str(payload.get("title") or "").strip()
    if not ver or not title:
        raise ValueError("version và title là bắt buộc")
    row = db.query(QuantaEvolutionReleaseDB).filter(QuantaEvolutionReleaseDB.version == ver).first()
    if not row:
        row = QuantaEvolutionReleaseDB(
            id=f"rel-{uuid4().hex[:8]}",
            version=ver[:40],
            title=title[:200],
            summary=str(payload.get("summary") or ""),
            commit_ref=str(payload.get("commitRef") or "")[:80],
            jira_refs=payload.get("jiraRefs") or [],
            metrics=payload.get("metrics") or {},
            fixed_issues=payload.get("fixedIssues") or [],
            gate_status=str(payload.get("gateStatus") or "PASSED"),
        )
        db.add(row)
    else:
        row.title = title[:200]
        row.summary = str(payload.get("summary") or row.summary or "")
        if payload.get("commitRef"):
            row.commit_ref = str(payload["commitRef"])[:80]
        if payload.get("jiraRefs") is not None:
            row.jira_refs = payload["jiraRefs"]
        if payload.get("metrics") is not None:
            row.metrics = payload["metrics"]
        if payload.get("fixedIssues") is not None:
            row.fixed_issues = payload["fixedIssues"]
        if payload.get("gateStatus"):
            row.gate_status = str(payload["gateStatus"])
    db.commit()
    return {
        "id": row.id,
        "version": row.version,
        "title": row.title,
        "summary": row.summary or "",
        "commitRef": row.commit_ref or "",
        "jiraRefs": row.jira_refs or [],
        "metrics": row.metrics or {},
        "fixedIssues": row.fixed_issues or [],
        "gateStatus": row.gate_status,
        "createdAt": row.created_at.isoformat() if row.created_at else "",
    }

from . import quanta_observatory_analytics as _obs_analytics, quanta_observatory_eval as _obs_eval, quanta_observatory_traces as _obs_traces
_obs_analytics._OBS_FACADE_MOD = _sys.modules[__name__]
_obs_eval._OBS_FACADE_MOD = _sys.modules[__name__]
_obs_traces._OBS_FACADE_MOD = _sys.modules[__name__]
from .quanta_observatory_eval import (
    _apply_implicit_user_signal, _apply_piggyback_prev_eval, evaluate_quanta_turn,
    record_observatory_turn, record_user_feedback,
)
from .quanta_observatory_analytics import (
    _classify_domains_fast, _detect_historical_telemetry, _load_user_email_map,
    _percentile_int, backfill_traces_from_history, get_observatory_overview,
)
from .quanta_observatory_traces import _serialize_trace, list_observatory_traces
