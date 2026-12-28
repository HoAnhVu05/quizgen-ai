# -*- coding: utf-8 -*-
from __future__ import annotations

import hashlib
import logging
import math
import os
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Set

logger = logging.getLogger("quizgen.ai.router")

from .copilot_router_data import (CORE_TOOLS, DOMAINS, DOMAIN_SCREENS, DOMAIN_TOOLS, SCREEN_TO_DOMAIN, _DOMAIN_LEXICAL_PATTERNS, _DOMAIN_PROTOTYPE_UTTERANCES, _ONNX_DOMAIN_BRIDGE, _ONNX_TOOL_BRIDGE)
from .copilot_router_mode_data import (_ACTION_PROTOTYPE_UTTERANCES, _CASUAL_PROTOTYPE_UTTERANCES, _CLEAR_CASUAL_SAFEGUARD_RE, _CLEAR_IMPERATIVE_ACTION_RE, _CLEAR_READONLY_QA_RE, _COMPOUND_ACTION_GUARD_RE, _DOMAIN_OR_ACTION_GUARD_RE, _MODE_PROTOTYPE_UTTERANCES, _READONLY_PROTOTYPE_UTTERANCES, _clean_router_history, _compact_onnx_router_query, _cosine, _l2_normalize, _rag_base_url, _rag_internal_headers, _strip_router_internal_note, filter_fresh_router_history)

_CR_FACADE_MOD = None
def _cr():
    if _CR_FACADE_MOD is not None:
        return _CR_FACADE_MOD
    from . import copilot_router as _c
    return _c

from .copilot_router_engine import _build_router_query_text

def route_intent(
    message: str,
    current_screen: str = "dashboard",
    history: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Phân luồng ý định đa miền cân bằng:
    - Trả về `domains` (1..3 miền), `allowed_tools` (hoặc None nếu fallback toàn bộ),
      `allowed_screens` (để lọc Tầng 1 Zone Map), và `route_mode` (`semantic_e5`, `lexical_only`, `fallback_all`).
    """
    raw_msg = (message or "").strip()
    if not raw_msg:
        return {
            "domains": list(DOMAINS),
            "allowed_tools": None,
            "allowed_screens": None,
            "route_mode": "fallback_all",
            "confidence": 0.0,
            "scores": {},
        }

    # Incident recovery -> giữ đủ toàn bộ công cụ an toàn
    if "[QUANTA_INCIDENT_RECOVERY]" in raw_msg:
        return {
            "domains": list(DOMAINS),
            "allowed_tools": None,
            "allowed_screens": None,
            "route_mode": "fallback_all",
            "confidence": 1.0,
            "scores": {},
        }

    onnx_pred = _cr()._predict_via_onnx_router(
        raw_msg,
        current_screen=current_screen,
        history=history,
        has_attachments=False,
        wait_for_screened_caller=False,
    )
    if onnx_pred and isinstance(onnx_pred.get("domains"), list) and onnx_pred["domains"]:
        raw_doms = [str(d) for d in onnx_pred["domains"]]
        expanded_doms: List[str] = []
        for d in raw_doms:
            for mapped_d in _ONNX_DOMAIN_BRIDGE.get(d, (d,)):
                if mapped_d in DOMAINS and mapped_d not in expanded_doms:
                    expanded_doms.append(mapped_d)
        scr_low = (current_screen or "").strip().lower()
        is_legacy_v31 = str(onnx_pred.get("version") or "").startswith("v3.1")
        if (scr_low in ("study_groups", "student_groups") or (is_legacy_v31 and "qgroup_forum" in raw_doms)) and "study_groups" not in expanded_doms:
            expanded_doms.append("study_groups")
        chosen = expanded_doms or ["general"]
        d_probs = onnx_pred.get("domainProbs") or {}
        predicted_tools = [_ONNX_TOOL_BRIDGE.get(str(t), str(t)) for t in (onnx_pred.get("predictedTools") or [])]
        raw_tool_probs = onnx_pred.get("toolProbs") or {}
        tool_probs = {_ONNX_TOOL_BRIDGE.get(str(k), str(k)): v for k, v in raw_tool_probs.items()}
        allowed_tools: Set[str] = set(CORE_TOOLS)
        allowed_screens: Set[str] = set()
        if scr_low:
            allowed_screens.add(scr_low)
        for dom in chosen[:3]:
            allowed_tools.update(DOMAIN_TOOLS.get(dom, ()))
            allowed_screens.update(DOMAIN_SCREENS.get(dom, ()))
        if "general" in chosen[:3]:
            allowed_screens = set()
        def _compat_prob(dom_key: str) -> float:
            if dom_key in d_probs:
                return float(d_probs[dom_key])
            if dom_key in ("qgroup", "forum"):
                return float(d_probs.get("qgroup_forum", 0.0))
            if dom_key == "general":
                return float(d_probs.get("general_admin", 0.0))
            return 0.0
        domain_probs_map = {d: round(_compat_prob(d), 5) for d in DOMAINS}
        top_p = max((_compat_prob(d) for d in chosen), default=0.5)
        return {
            "domains": chosen,
            "allowed_tools": sorted(allowed_tools),
            "allowed_screens": sorted(allowed_screens) if allowed_screens else None,
            "predicted_tools": predicted_tools,
            "tool_probs": tool_probs,
            "domain_probs": domain_probs_map,
            "mode": str(onnx_pred.get("mode") or ""),
            "mode_probs": dict(onnx_pred.get("modeProbs") or {}),
            "router_version": str(onnx_pred.get("version") or ""),
            "route_mode": "onnx_router_int8",
            "confidence": round(top_p, 4),
            "scores": domain_probs_map,
            "latencyMs": onnx_pred.get("latencyMs"),
        }

    query_text = _build_router_query_text(raw_msg, history=history)
    lex_hits: Dict[str, int] = {
        dom: len(pat.findall(query_text))
        for dom, pat in _DOMAIN_LEXICAL_PATTERNS.items()
    }
    screen_domain = SCREEN_TO_DOMAIN.get((current_screen or "").strip().lower(), "")

    centroids = _cr()._get_domain_centroids()
    sem_scores: Dict[str, float] = {}
    used_semantic = False

    if centroids is not None:
        try:
            q_vec = _l2_normalize(_cr()._call_rag_embed([query_text], mode="query", timeout_sec=0.45)[0])
            for dom in DOMAINS:
                sem_scores[dom] = _cosine(q_vec, centroids[dom])
            used_semantic = True
        except Exception as exc:
            logger.debug("[CopilotRouter] Query embed fallback to lexical: %s", exc)
            used_semantic = False

    raw_scores: Dict[str, float] = {}
    for dom in DOMAINS:
        base = sem_scores.get(dom, 0.5)
        lex_bonus = min(0.09, 0.045 * lex_hits[dom])
        raw_scores[dom] = base + lex_bonus

    raw_ranked = sorted(DOMAINS, key=lambda d: raw_scores[d], reverse=True)
    raw_spread = raw_scores[raw_ranked[0]] - raw_scores[raw_ranked[2]]

    if used_semantic and raw_spread < 0.012 and len(raw_msg.split()) > 4 and max(lex_hits.values()) == 0:
        return {
            "domains": list(DOMAINS),
            "allowed_tools": None,
            "allowed_screens": None,
            "route_mode": "fallback_all",
            "confidence": round(raw_spread, 4),
            "scores": {d: round(raw_scores[d], 5) for d in DOMAINS},
        }

    is_short_or_ambiguous = (len(raw_msg.split()) <= 4 and max(lex_hits.values()) == 0) or (raw_spread < 0.025)

    # Chỉ dùng màn hình hiện tại làm tie-breaker khi câu ngắn/mơ hồ; câu rõ ý để nội dung tự quyết định ~100%
    combined_scores: Dict[str, float] = {}
    for dom in DOMAINS:
        scr_bonus = 0.025 if (dom == screen_domain and is_short_or_ambiguous) else 0.0
        combined_scores[dom] = round(raw_scores[dom] + scr_bonus, 5)

    ranked = sorted(DOMAINS, key=lambda d: combined_scores[d], reverse=True)
    s1 = combined_scores[ranked[0]]
    s2 = combined_scores[ranked[1]]
    s_med = combined_scores[ranked[2]]
    spread = s1 - s_med

    if used_semantic:
        # Nếu E5 thấy cả 5 miền gần như ngang nhau -> trả đủ 30 tools để tránh cắt nhầm
        if spread < 0.015 and max(lex_hits.values()) == 0:
            return {
                "domains": list(DOMAINS),
                "allowed_tools": None,
                "allowed_screens": None,
                "route_mode": "fallback_all",
                "confidence": round(spread, 4),
                "scores": combined_scores,
            }
        chosen: List[str] = [ranked[0]]
        if (s1 - s2) <= max(0.022, 0.38 * spread):
            chosen.append(ranked[1])
        # Bổ sung miền nếu có tín hiệu từ khóa rõ ràng (ví dụ: lấy đề bước 4 + gửi sang Q-Group)
        for dom in ranked:
            if lex_hits[dom] > 0 and dom not in chosen and len(chosen) < 3:
                chosen.append(dom)
        route_mode = "semantic_e5"
    else:
        # Offline fallback: chỉ lọc khi từ khóa khớp đúng 1–2 miền; nếu 0 hoặc >=3 miền -> fallback đủ 30 tools
        active_lex = [dom for dom in ranked if lex_hits[dom] > 0]
        if not active_lex or len(active_lex) >= 3:
            return {
                "domains": list(DOMAINS),
                "allowed_tools": None,
                "allowed_screens": None,
                "route_mode": "fallback_all",
                "confidence": 0.0,
                "scores": combined_scores,
            }
        chosen = active_lex[:2]
        route_mode = "lexical_fallback"

    allowed_tools: Set[str] = set(CORE_TOOLS)
    allowed_screens: Set[str] = set()
    if current_screen:
        allowed_screens.add(str(current_screen).strip().lower())

    for dom in chosen:
        allowed_tools.update(DOMAIN_TOOLS.get(dom, ()))
        allowed_screens.update(DOMAIN_SCREENS.get(dom, ()))

    if "general" in chosen:
        allowed_screens = set()  # Empty set -> None => show full Tier 1 zone map when general/navigation active

    return {
        "domains": chosen,
        "allowed_tools": sorted(allowed_tools),
        "allowed_screens": sorted(allowed_screens) if allowed_screens else None,
        "route_mode": route_mode,
        "confidence": round(spread, 4),
        "scores": combined_scores,
    }
