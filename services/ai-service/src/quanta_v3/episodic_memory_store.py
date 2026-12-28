# -*- coding: utf-8 -*-
"""Storage, DB/frozen loaders & scoring helpers for Quanta episodic memory."""

from __future__ import annotations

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
import sys
from sqlalchemy import desc, or_

_THIS_FILE = Path(__file__).resolve()


def _em():
    return sys.modules.get(f"{__package__}.episodic_memory") or sys.modules[__name__]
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
        SessionLocal, QuantaTurnTraceDB, QuantaEpisodicMemoryDB = _em()._import_db_models()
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
        SessionLocal, _, QuantaEpisodicMemoryDB = _em()._import_db_models()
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
        SessionLocal, _, QuantaEpisodicMemoryDB = _em()._import_db_models()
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


