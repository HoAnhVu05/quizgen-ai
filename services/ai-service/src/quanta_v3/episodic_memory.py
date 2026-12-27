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


from .episodic_memory_store import (
    _FROZEN_CACHE,
    _FROZEN_CANDIDATES,
    _FROZEN_LOCK,
    _RUNTIME_EPISODES_CACHE,
    _RUNTIME_EPISODES_LOCK,
    _atomic_write_jsonl,
    _cosine,
    _embed_texts,
    _import_db_models,
    _increment_episode_usage_sync,
    _lexical_score,
    _load_db_episodes_and_revoked_sync,
    _load_db_episodes_sync,
    _load_frozen_cases_sync,
    _load_revoked_episode_queries_sync,
    _load_runtime_episodes_sync,
    _rag_base_url,
    _rag_embed_url,
    _strip_accents,
    _tokenize,
    resolve_runtime_episodes_path,
)
from .episodic_memory_record import (
    _compact_executed_plan,
    _episode_tool_signature,
    backfill_verified_episodes_from_traces,
    is_eligible_episode_trace,
    record_verified_episode,
    revoke_verified_episode,
)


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
