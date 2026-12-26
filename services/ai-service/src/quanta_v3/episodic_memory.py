# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Episodic Few-Shot Memory (`episodic_memory.py`):
- Truy xuất các ca mẫu đã kiểm chứng (verified episodes) từ:
  1) `docs/quanta_evolution/frozen_cases.json` (hỗ trợ cả local repo & Docker `/app/docs/quanta_evolution/frozen_cases.json`, cache theo `mtime`)
  2) `QuantaTurnTraceDB` (các bản ghi `frozen_in_gate=True`, `resolution_status='FIXED'`, hoặc `verdict='PASS'` có `user_feedback='up'`).
- Xếp hạng theo độ tương đồng ngữ nghĩa qua `RAG_SERVICE_URL/embed` (timeout ngắn 0.8s)
  và tự động fallback sang điểm từ khóa + miền + màn hình nếu `rag-service` ngoại tuyến.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import re
import threading
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import httpx
from sqlalchemy import desc, or_

_THIS_FILE = Path(__file__).resolve()
_AI_SERVICE_DIR = _THIS_FILE.parents[2] if len(_THIS_FILE.parents) > 2 else _THIS_FILE.parent
_REPO_ROOT = _THIS_FILE.parents[4] if len(_THIS_FILE.parents) > 4 else _AI_SERVICE_DIR

_FROZEN_CANDIDATES = [
    _REPO_ROOT / "docs" / "quanta_evolution" / "frozen_cases.json",
    Path("/app/docs/quanta_evolution/frozen_cases.json"),
    _AI_SERVICE_DIR / "docs" / "quanta_evolution" / "frozen_cases.json",
]

_FROZEN_LOCK = threading.Lock()
_FROZEN_CACHE: Dict[str, Any] = {"path": "", "mtime": -1.0, "items": []}
_RUNTIME_EPISODES_LOCK = threading.Lock()
_RUNTIME_EPISODES_CACHE: Dict[str, Any] = {"path": "", "mtime": -1.0, "items": []}


def resolve_runtime_episodes_path() -> Path:
    env_p = os.getenv("QUANTA_EPISODES_PATH", "").strip()
    if env_p:
        return Path(env_p)
    if Path("/app/data").is_dir() or os.path.exists("/.dockerenv"):
        return Path("/app/data/quanta_episodes.jsonl")
    return _AI_SERVICE_DIR / "data" / "quanta_episodes.jsonl"


def _rag_base_url() -> str:
    base = os.getenv("RAG_SERVICE_URL", "").strip()
    if not base:
        base = "http://rag-service:8003" if os.path.exists("/.dockerenv") else "http://127.0.0.1:8003"
    return base.rstrip("/")


def _import_db_models():
    try:
        from ..database import SessionLocal
        from ..models import QuantaEpisodicMemoryDB, QuantaTurnTraceDB
    except (ImportError, ValueError):
        try:
            from src.database import SessionLocal
            from src.models import QuantaEpisodicMemoryDB, QuantaTurnTraceDB
        except ImportError:
            from database import SessionLocal
            from models import QuantaEpisodicMemoryDB, QuantaTurnTraceDB
    return SessionLocal, QuantaTurnTraceDB, QuantaEpisodicMemoryDB


def _rag_embed_url() -> str:
    base = os.getenv("RAG_SERVICE_URL", "").strip()
    if not base:
        base = "http://rag-service:8003" if os.path.exists("/.dockerenv") else "http://127.0.0.1:8003"
    return base.rstrip("/") + "/embed"


def _strip_accents(s: str) -> str:
    nfd = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").replace("đ", "d").strip()


def _tokenize(s: str) -> set[str]:
    return {t for t in re.split(r"[^a-z0-9_]+", _strip_accents(s)) if len(t) >= 2}


def _load_frozen_cases_sync() -> List[Dict[str, Any]]:
    chosen: Optional[Path] = None
    for cand in _FROZEN_CANDIDATES:
        try:
            if cand.is_file():
                chosen = cand
                break
        except OSError:
            continue
    if chosen is None:
        return []

    try:
        mtime = chosen.stat().st_mtime
    except OSError:
        return []

    with _FROZEN_LOCK:
        if _FROZEN_CACHE["path"] == str(chosen) and _FROZEN_CACHE["mtime"] == mtime:
            return list(_FROZEN_CACHE["items"])
        try:
            with chosen.open("r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except Exception:
            raw = {}

        raw_list = raw.get("frozenCases") if isinstance(raw, dict) else (raw if isinstance(raw, list) else [])
        episodes: List[Dict[str, Any]] = []
        for idx, item in enumerate(raw_list or []):
            if not isinstance(item, dict):
                continue
            q = str(item.get("userQuery") or item.get("query") or item.get("user_query") or "").strip()
            if not q:
                continue
            called_tools = item.get("calledTools") or item.get("called_tools") or []
            act_types = item.get("actionTypes") or item.get("action_types") or []
            exp_plan = item.get("expectedPlan") or item.get("plan")
            if not (called_tools or act_types or exp_plan):
                continue
            episodes.append({
                "id": str(item.get("id") or f"frozen-{idx}"),
                "source": "frozen_cases",
                "userQuery": q,
                "screen": str(item.get("screen") or ""),
                "domains": item.get("domains") if isinstance(item.get("domains"), list) else [],
                "calledTools": called_tools,
                "actionTypes": act_types,
                "expectedPlan": exp_plan,
                "assistantReply": str(item.get("assistantReply") or item.get("reply") or "")[:360],
            })
        _FROZEN_CACHE["path"] = str(chosen)
        _FROZEN_CACHE["mtime"] = mtime
        _FROZEN_CACHE["items"] = episodes
        return list(episodes)


def _load_db_episodes_and_revoked_sync(limit: int = 80) -> tuple[List[Dict[str, Any]], set[str]]:
    try:
        SessionLocal, QuantaTurnTraceDB, QuantaEpisodicMemoryDB = _import_db_models()
    except Exception:
        return [], set()

    db = SessionLocal()
    episodes: List[Dict[str, Any]] = []
    revoked_queries: set[str] = set()
    try:
        # 1. Primary source of truth: ai.quanta_episodic_memories (ACTIVE only; REVOKED actively suppressed)
        try:
            rev_rows = db.query(QuantaEpisodicMemoryDB.user_query).filter(QuantaEpisodicMemoryDB.status == "REVOKED").all()
            revoked_queries = {_strip_accents(str(x[0] or "")) for x in rev_rows if x and x[0]}
            ep_rows = (
                db.query(QuantaEpisodicMemoryDB)
                .filter(QuantaEpisodicMemoryDB.status == "ACTIVE")
                .order_by(desc(QuantaEpisodicMemoryDB.updated_at), desc(QuantaEpisodicMemoryDB.created_at))
                .limit(limit)
                .all()
            )
            for r in ep_rows:
                q = str(getattr(r, "user_query", "") or "").strip()
                if not q:
                    continue
                episodes.append({
                    "id": str(getattr(r, "id", "")),
                    "traceId": str(getattr(r, "trace_id", "") or ""),
                    "source": str(getattr(r, "source", "auto_verified") or "auto_verified"),
                    "userQuery": q,
                    "screen": "",
                    "domains": list(getattr(r, "domains", None) or []),
                    "calledTools": list(getattr(r, "called_tools", None) or []),
                    "actionTypes": [],
                    "correctionNote": str(getattr(r, "correction_note", "") or ""),
                    "assistantReply": "",
                })
        except Exception:
            pass

        # 2. Supplementary recent verified traces — CHỈ lấy verdict == "PASS" và không bị thu hồi
        rows = (
            db.query(QuantaTurnTraceDB)
            .filter(
                QuantaTurnTraceDB.verdict == "PASS",
                or_(
                    QuantaTurnTraceDB.frozen_in_gate.is_(True),
                    QuantaTurnTraceDB.resolution_status == "FIXED",
                    QuantaTurnTraceDB.user_feedback == "up",
                ),
                or_(
                    QuantaTurnTraceDB.user_feedback.is_(None),
                    QuantaTurnTraceDB.user_feedback != "down",
                ),
            )
            .order_by(desc(QuantaTurnTraceDB.created_at))
            .limit(limit)
            .all()
        )
        for r in rows:
            q = str(getattr(r, "user_query", "") or "").strip()
            if not q or _strip_accents(q) in revoked_queries:
                continue
            called = getattr(r, "called_tools", None) or []
            actions = getattr(r, "action_types", None) or []
            episodes.append({
                "id": str(getattr(r, "id", "")),
                "source": "observatory_trace",
                "userQuery": q,
                "screen": str(getattr(r, "screen", "") or ""),
                "domains": list(getattr(r, "domains", None) or []),
                "calledTools": list(called) if isinstance(called, list) else [],
                "actionTypes": list(actions) if isinstance(actions, list) else [],
                "assistantReply": str(getattr(r, "assistant_reply", "") or "")[:360],
            })
    except Exception:
        return episodes, revoked_queries
    finally:
        db.close()
    return episodes, revoked_queries


def _load_revoked_episode_queries_sync() -> set[str]:
    try:
        SessionLocal, _, QuantaEpisodicMemoryDB = _import_db_models()
    except Exception:
        return set()
    db = SessionLocal()
    try:
        rev_rows = db.query(QuantaEpisodicMemoryDB.user_query).filter(QuantaEpisodicMemoryDB.status == "REVOKED").all()
        return {_strip_accents(str(x[0] or "")) for x in rev_rows if x and x[0]}
    except Exception:
        return set()
    finally:
        db.close()


def _load_db_episodes_sync(limit: int = 80) -> List[Dict[str, Any]]:
    eps, _ = _load_db_episodes_and_revoked_sync(limit=limit)
    return eps


def _increment_episode_usage_sync(episode_ids: List[str]) -> None:
    clean_ids = [str(eid).strip() for eid in episode_ids if str(eid or "").strip()]
    if not clean_ids:
        return
    try:
        SessionLocal, _, QuantaEpisodicMemoryDB = _import_db_models()
        db = SessionLocal()
        try:
            db.query(QuantaEpisodicMemoryDB).filter(
                QuantaEpisodicMemoryDB.id.in_(clean_ids)
            ).update(
                {QuantaEpisodicMemoryDB.usage_count: QuantaEpisodicMemoryDB.usage_count + 1},
                synchronize_session=False,
            )
            db.commit()
        finally:
            db.close()
    except Exception:
        return


def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return dot / (na * nb)


async def _embed_texts(texts: List[str]) -> Optional[List[List[float]]]:
    if not texts:
        return None
    try:
        async with httpx.AsyncClient(timeout=0.8) as client:
            resp = await client.post(_rag_embed_url(), json={"texts": texts, "mode": "query"})
            if resp.status_code != 200:
                return None
            data = resp.json()
            vecs = data.get("embeddings") if isinstance(data, dict) else None
            if isinstance(vecs, list) and len(vecs) == len(texts):
                return vecs
    except Exception:
        return None
    return None


def _lexical_score(
    query_tokens: set[str],
    domains: set[str],
    screen: str,
    ep: Dict[str, Any],
) -> float:
    ep_tokens = _tokenize(str(ep.get("userQuery") or ""))
    if not query_tokens or not ep_tokens:
        overlap = 0.0
    else:
        inter = len(query_tokens & ep_tokens)
        union = len(query_tokens | ep_tokens)
        overlap = inter / max(1, union)

    if overlap <= 0.0:
        return 0.0

    ep_domains = set(ep.get("domains") or [])
    dom_bonus = 0.15 if (domains and ep_domains and (domains & ep_domains)) else 0.0
    scr_bonus = 0.08 if (screen and ep.get("screen") == screen) else 0.0
    frozen_bonus = 0.05 if ep.get("source") == "frozen_cases" else 0.0
    return overlap + dom_bonus + scr_bonus + frozen_bonus


def _load_runtime_episodes_sync(limit: int = 100) -> List[Dict[str, Any]]:
    ep_path = resolve_runtime_episodes_path()
    try:
        if not ep_path.is_file():
            return []
        mtime = ep_path.stat().st_mtime
    except OSError:
        return []

    with _RUNTIME_EPISODES_LOCK:
        if _RUNTIME_EPISODES_CACHE["path"] == str(ep_path) and _RUNTIME_EPISODES_CACHE["mtime"] == mtime:
            return list(_RUNTIME_EPISODES_CACHE["items"])
        episodes: List[Dict[str, Any]] = []
        try:
            with ep_path.open("r", encoding="utf-8") as fh:
                for raw_line in fh:
                    line = raw_line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                    except Exception:
                        continue
                    if not isinstance(item, dict):
                        continue
                    q = str(item.get("userQuery") or item.get("user_query") or item.get("query") or "").strip()
                    if not q:
                        continue
                    episodes.append(item)
        except Exception:
            episodes = []
        episodes.reverse()
        episodes = episodes[:limit]
        _RUNTIME_EPISODES_CACHE["path"] = str(ep_path)
        _RUNTIME_EPISODES_CACHE["mtime"] = mtime
        _RUNTIME_EPISODES_CACHE["items"] = episodes
        return list(episodes)


_EPISODE_GREETING_ONLY_RE = re.compile(
    r"^\s*(?:xin\s*)?(?:chào(?:\s+(?:bạn|em|quanta|thầy|cô|anh|chị))?|hello|hi|hey|"
    r"cảm\s*ơn(?:\s+(?:bạn|em|quanta|nhiều))?|thank(?:s|\s+you)?|ok(?:e|ela)?|ừ|uhm|dạ|vâng)\s*[!?.~]*\s*$",
    re.IGNORECASE,
)


def _atomic_write_jsonl(target_path: Path, rows: List[Dict[str, Any]]) -> None:
    import tempfile

    target_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=str(target_path.parent),
        prefix=f".{target_path.name}.",
        suffix=".tmp",
        delete=False,
    ) as tmp_fh:
        for row in rows:
            tmp_fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        tmp_name = tmp_fh.name
    os.replace(tmp_name, target_path)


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


async def retrieve_episodic_examples(
    query: str,
    domains: Optional[List[str]] = None,
    screen: str = "",
    top_k: int = 3,
) -> List[Dict[str, Any]]:
    """
    Truy xuất top-k ca mẫu tương đồng nhất cho `query`.
    Ưu tiên vector similarity qua `rag-service /embed`, tự động fallback sang lexical scoring.
    """
    clean_q = (query or "").strip()
    if not clean_q or top_k <= 0:
        return []

    frozen_eps, runtime_eps, db_eps, revoked_set = await asyncio.gather(
        asyncio.to_thread(_load_frozen_cases_sync),
        asyncio.to_thread(_load_runtime_episodes_sync, 80),
        asyncio.to_thread(_load_db_episodes_sync, 60),
        asyncio.to_thread(_load_revoked_episode_queries_sync),
    )
    revoked_set = set(revoked_set or ())

    # Deduplicate by normalized userQuery and suppress any REVOKED episodes from Postgres across ALL sources
    candidates: List[Dict[str, Any]] = []
    seen_q: set[str] = set()
    for ep in frozen_eps + db_eps + runtime_eps:
        if ep.get("status") == "REVOKED":
            rev_q = _strip_accents(str(ep.get("userQuery") or ""))
            if rev_q:
                revoked_set.add(rev_q)
            continue
        nq = _strip_accents(str(ep.get("userQuery") or ""))
        if not nq or nq in seen_q or nq in revoked_set:
            continue
        seen_q.add(nq)
        candidates.append(ep)

    if not candidates:
        return []

    q_tokens = _tokenize(clean_q)
    dom_set = set(domains or [])

    # Pre-filter top 16 bằng lexical để tránh embed quá nhiều
    pre_scored = sorted(
        candidates,
        key=lambda e: _lexical_score(q_tokens, dom_set, screen, e),
        reverse=True,
    )[:16]

    vecs = await _embed_texts([clean_q] + [str(e.get("userQuery") or "") for e in pre_scored])
    scored: List[tuple[float, Dict[str, Any]]] = []
    if vecs and len(vecs) == len(pre_scored) + 1:
        q_vec = vecs[0]
        for ep, ep_vec in zip(pre_scored, vecs[1:]):
            sem = _cosine(q_vec, ep_vec)
            lex = _lexical_score(q_tokens, dom_set, screen, ep)
            if sem < 0.42 and lex <= 0.0:
                continue
            scored.append((0.72 * sem + 0.28 * lex, ep))
    else:
        for ep in pre_scored:
            lex = _lexical_score(q_tokens, dom_set, screen, ep)
            if lex > 0.0:
                scored.append((lex, ep))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    picked = [
        {**ep, "score": round(score, 4)}
        for score, ep in scored[:top_k]
        if score >= 0.24
    ]
    used_db_ids = [
        str(ep.get("id"))
        for ep in picked
        if ep.get("id") and ep.get("source") not in ("frozen_gate", "observatory_trace")
    ]
    if used_db_ids:
        threading.Thread(target=_increment_episode_usage_sync, args=(used_db_ids,), daemon=True).start()
    return picked


def format_episodic_prompt_block(episodes: List[Dict[str, Any]]) -> str:
    """Định dạng danh sách ca mẫu thành khối hướng dẫn gọn để chèn vào Phase 1 Planner prompt."""
    if not episodes:
        return ""
    lines = ["CÁC CA MẪU ĐÃ KIỂM CHỨNG GẦN NHẤT (EPISODIC MEMORY):"]
    for idx, ep in enumerate(episodes, start=1):
        q = str(ep.get("userQuery") or "")[:180]
        tools_used = [
            str(t.get("name") if isinstance(t, dict) else t)
            for t in (ep.get("calledTools") or [])[:5]
        ]
        acts = [str(a) for a in (ep.get("actionTypes") or [])[:4]]
        plan_hint = ep.get("expectedPlan")
        detail = f"plan={json.dumps(plan_hint, ensure_ascii=False)}" if plan_hint else f"tools={tools_used}, actions={acts}"
        note = str(ep.get("correctionNote") or "").strip()
        if note:
            detail += f", note={note[:100]}"
        lines.append(f"- Ca {idx}: Yêu cầu=\"{q}\" -> {detail}")
    return "\n".join(lines)
