# -*- coding: utf-8 -*-
"""Record, revoke & backfill verified episodes for Quanta episodic memory."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, or_

from .episodic_memory_store import (
    _EPISODE_GREETING_ONLY_RE,
    _RUNTIME_EPISODES_CACHE,
    _RUNTIME_EPISODES_LOCK,
    _atomic_write_jsonl,
    _import_db_models,
    _load_runtime_episodes_sync,
    _strip_accents,
    _tokenize,
    resolve_runtime_episodes_path,
)

def is_eligible_episode_trace(trace_data: Dict[str, Any]) -> bool:
    """Bộ lọc sạch chống nhiễu trước khi tự động đưa 1 trace thực chiến vào Episodic Memory."""
    if not isinstance(trace_data, dict):
        return False
    q = str(trace_data.get("userQuery") or trace_data.get("user_query") or trace_data.get("query") or "").strip()
    if len(q) < 8 or "[QUANTA_INCIDENT_RECOVERY]" in q or _EPISODE_GREETING_ONLY_RE.match(q):
        return False
    if str(trace_data.get("userFeedback") or trace_data.get("user_feedback") or "").strip().lower() == "down":
        return False
    if bool(trace_data.get("incidentTriggered") or trace_data.get("incident_triggered")):
        return False

    frozen = bool(trace_data.get("frozenInGate") or trace_data.get("frozen_in_gate"))
    res_status = str(trace_data.get("resolutionStatus") or trace_data.get("resolution_status") or "").strip().upper()
    is_curated = frozen or res_status == "FIXED"

    verdict = str(trace_data.get("verdict") or "").strip().upper()
    auto_score = int(trace_data.get("autoScore") if trace_data.get("autoScore") is not None else trace_data.get("auto_score") or 0)
    tool_errors = [e for e in (trace_data.get("toolErrors") or trace_data.get("tool_errors") or []) if e]
    verifier_flags = [f for f in (trace_data.get("verifierFlags") or trace_data.get("verifier_flags") or []) if f]
    called_tools = list(trace_data.get("calledTools") or trace_data.get("called_tools") or [])

    if not is_curated:
        if verdict != "PASS" or auto_score < 85:
            return False
        if tool_errors or verifier_flags:
            return False
        if not called_tools:
            return False
        if any(isinstance(t, dict) and t.get("ok") is False for t in called_tools):
            return False
    return True


def _episode_tool_signature(called_tools: List[Any]) -> str:
    names: List[str] = []
    for t in called_tools or []:
        if isinstance(t, dict):
            nm = str(t.get("name") or t.get("tool") or "").strip()
        else:
            nm = str(t or "").strip()
        if nm:
            names.append(nm)
    return "|".join(names[:6])


def _compact_executed_plan(raw_plan: Any) -> Any:
    if not isinstance(raw_plan, list) or not raw_plan:
        return None
    compact: List[Dict[str, Any]] = []
    for st in raw_plan[:6]:
        if not isinstance(st, dict) or not st.get("tool"):
            continue
        args = st.get("args") if isinstance(st.get("args"), dict) else {}
        compact.append({"id": st.get("id") or f"s{len(compact)+1}", "tool": st.get("tool"), "args": args})
    return compact or None


def record_verified_episode(
    trace_data: Dict[str, Any],
    correction_note: str = "",
    auto_promote: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Khép kín vòng lặp Observatory -> Episodic Memory:
    Lưu ca đã kiểm chứng (PASS sạch tự động hoặc freeze/fixed) một cách atomic vào runtime JSONL
    (`/app/data/quanta_episodes.jsonl` hoặc local `data/quanta_episodes.jsonl`).
    """
    if not isinstance(trace_data, dict):
        return None
    if auto_promote and not is_eligible_episode_trace(trace_data):
        return None
    q = str(trace_data.get("userQuery") or trace_data.get("user_query") or trace_data.get("query") or "").strip()
    if not q:
        return None

    import hashlib

    trace_id = str(trace_data.get("traceId") or trace_data.get("id") or "").strip()
    q_digest = hashlib.sha1(q.encode("utf-8"), usedforsecurity=False).hexdigest()[:12]
    ep_id = str(trace_data.get("id") or (f"ep-{trace_id}" if trace_id else f"ep-{q_digest}")).strip()
    note = str(correction_note or trace_data.get("diagnosisNote") or trace_data.get("diagnosis_note") or "").strip()
    called_list = list(trace_data.get("calledTools") or trace_data.get("called_tools") or [])
    expected_plan = (
        trace_data.get("expectedPlan")
        or trace_data.get("plan")
        or _compact_executed_plan(trace_data.get("executedPlan"))
    )

    episode: Dict[str, Any] = {
        "id": ep_id,
        "traceId": trace_id,
        "source": "runtime_episode",
        "userQuery": q,
        "screen": str(trace_data.get("screen") or "dashboard"),
        "domains": list(trace_data.get("domains") or []),
        "calledTools": called_list,
        "actionTypes": list(trace_data.get("actionTypes") or trace_data.get("action_types") or []),
        "expectedPlan": expected_plan,
        "assistantReply": str(trace_data.get("assistantReply") or trace_data.get("assistant_reply") or "")[:360],
        "correctionNote": note[:400],
        "resolutionStatus": str(trace_data.get("resolutionStatus") or trace_data.get("resolution_status") or ""),
        "recordedAt": datetime.now(timezone.utc).isoformat(),
    }

    norm_q = _strip_accents(q)
    tool_sig = _episode_tool_signature(called_list)

    ep_path = resolve_runtime_episodes_path()
    with _RUNTIME_EPISODES_LOCK:
        try:
            ep_path.parent.mkdir(parents=True, exist_ok=True)
            existing_lines: List[Dict[str, Any]] = []
            if ep_path.is_file():
                with ep_path.open("r", encoding="utf-8") as fh:
                    for raw_line in fh:
                        s = raw_line.strip()
                        if not s:
                            continue
                        try:
                            obj = json.loads(s)
                            if isinstance(obj, dict):
                                existing_lines.append(obj)
                        except Exception:
                            continue
            replaced = False
            for idx, ex in enumerate(existing_lines):
                same_id = (trace_id and ex.get("traceId") == trace_id) or ex.get("id") == ep_id
                same_sig = (
                    _strip_accents(str(ex.get("userQuery") or "")) == norm_q
                    and _episode_tool_signature(ex.get("calledTools") or []) == tool_sig
                )
                if same_id or same_sig:
                    existing_lines[idx] = episode
                    replaced = True
                    break
            if not replaced:
                existing_lines.append(episode)
            _atomic_write_jsonl(ep_path, existing_lines[-500:])
            _RUNTIME_EPISODES_CACHE["path"] = ""
            _RUNTIME_EPISODES_CACHE["mtime"] = -1.0
        except OSError:
            return None

    # 2-way sync: best-effort persist into Postgres ai.quanta_episodic_memories when DB is reachable
    try:
        SessionLocal, _, QuantaEpisodicMemoryDB = _import_db_models()
        db = SessionLocal()
        try:
            existing_ep = db.query(QuantaEpisodicMemoryDB).filter(QuantaEpisodicMemoryDB.id == ep_id).first()
            if existing_ep is None:
                plan_sum = json.dumps(expected_plan, ensure_ascii=False)[:2000] if expected_plan else _episode_tool_signature(called_list)
                src = "admin_fixed" if (note or episode["resolutionStatus"].upper() == "FIXED") else "auto_verified"
                db.add(QuantaEpisodicMemoryDB(
                    id=ep_id[:120],
                    trace_id=(trace_id or None),
                    user_query=q,
                    domains=episode["domains"],
                    route_mode=str(trace_data.get("routeMode") or trace_data.get("route_mode") or "")[:50],
                    called_tools=called_list,
                    plan_summary=plan_sum,
                    correction_note=note[:2000],
                    status="ACTIVE",
                    source=src,
                    quality_score=int(trace_data.get("autoScore") if trace_data.get("autoScore") is not None else 90),
                    usage_count=0,
                    created_at=datetime.now(timezone.utc).replace(tzinfo=None),
                    updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
                ))
                db.commit()
            elif str(existing_ep.status or "").upper() == "REVOKED":
                existing_ep.status = "ACTIVE"
                existing_ep.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
    except Exception:
        pass

    return episode


def revoke_verified_episode(trace_id: str) -> bool:
    """Xóa 1 ca mẫu khỏi runtime JSONL và đánh dấu REVOKED trong Postgres khi user 👎 hoặc phát hiện FAIL."""
    tid = (trace_id or "").strip()
    if not tid:
        return False
    db_removed = False
    try:
        SessionLocal, _, QuantaEpisodicMemoryDB = _import_db_models()
        db = SessionLocal()
        try:
            rows = db.query(QuantaEpisodicMemoryDB).filter(
                or_(QuantaEpisodicMemoryDB.trace_id == tid, QuantaEpisodicMemoryDB.id == f"ep-{tid}", QuantaEpisodicMemoryDB.id == tid)
            ).all()
            for r in rows:
                if r.status != "REVOKED":
                    r.status = "REVOKED"
                    r.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
                    db_removed = True
            if db_removed:
                db.commit()
        except Exception:
            db.rollback()
        finally:
            db.close()
    except Exception:
        pass
    ep_path = resolve_runtime_episodes_path()
    with _RUNTIME_EPISODES_LOCK:
        if not ep_path.is_file():
            return db_removed
        try:
            kept: List[Dict[str, Any]] = []
            removed = False
            with ep_path.open("r", encoding="utf-8") as fh:
                for raw_line in fh:
                    s = raw_line.strip()
                    if not s:
                        continue
                    try:
                        obj = json.loads(s)
                    except Exception:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    if obj.get("traceId") == tid or obj.get("id") == f"ep-{tid}" or obj.get("id") == tid:
                        removed = True
                        continue
                    kept.append(obj)
            if removed:
                _atomic_write_jsonl(ep_path, kept)
                _RUNTIME_EPISODES_CACHE["path"] = ""
                _RUNTIME_EPISODES_CACHE["mtime"] = -1.0
            return removed or db_removed
        except OSError:
            return db_removed


def backfill_verified_episodes_from_traces(db: Any, limit: int = 250) -> int:
    """Đồng bộ ngược các trace PASS sạch có sẵn trong `QuantaTurnTraceDB` vào runtime JSONL."""
    try:
        _, QuantaTurnTraceDB, _ = _import_db_models()
    except Exception:
        return 0
    try:
        rows = (
            db.query(QuantaTurnTraceDB)
            .filter(
                or_(
                    QuantaTurnTraceDB.frozen_in_gate.is_(True),
                    QuantaTurnTraceDB.resolution_status == "FIXED",
                    (QuantaTurnTraceDB.verdict == "PASS") & (QuantaTurnTraceDB.auto_score >= 85),
                )
            )
            .order_by(desc(QuantaTurnTraceDB.created_at))
            .limit(max(1, min(500, int(limit or 250))))
            .all()
        )
    except Exception:
        return 0

    existing_trace_ids: set[str] = set()
    for ep in _load_runtime_episodes_sync(limit=500):
        tid = str(ep.get("traceId") or "").strip()
        if tid:
            existing_trace_ids.add(tid)

    promoted = 0
    for r in reversed(rows):
        tid = str(getattr(r, "id", "") or "").strip()
        if not tid or tid in existing_trace_ids:
            continue
        payload = {
            "id": tid,
            "traceId": tid,
            "userQuery": getattr(r, "user_query", "") or "",
            "screen": getattr(r, "screen", "") or "dashboard",
            "domains": list(getattr(r, "domains", None) or []),
            "calledTools": list(getattr(r, "called_tools", None) or []),
            "toolErrors": list(getattr(r, "tool_errors", None) or []),
            "actionTypes": list(getattr(r, "action_types", None) or []),
            "verifierFlags": list(getattr(r, "verifier_flags", None) or []),
            "incidentTriggered": bool(getattr(r, "incident_triggered", False)),
            "autoScore": int(getattr(r, "auto_score", 0) or 0),
            "verdict": str(getattr(r, "verdict", "") or ""),
            "userFeedback": str(getattr(r, "user_feedback", "") or ""),
            "resolutionStatus": str(getattr(r, "resolution_status", "") or ""),
            "frozenInGate": bool(getattr(r, "frozen_in_gate", False)),
            "diagnosisNote": str(getattr(r, "diagnosis_note", "") or ""),
            "assistantReply": str(getattr(r, "assistant_reply", "") or ""),
        }
        if record_verified_episode(payload, auto_promote=True):
            existing_trace_ids.add(tid)
            promoted += 1
    return promoted

