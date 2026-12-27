# -*- coding: utf-8 -*-
"""Balanced Semantic Intent Router facade (keeps sha1 helper & mutable hooks)."""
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

import sys as _sys
from .copilot_router_data import (CORE_TOOLS, DOMAINS, DOMAIN_SCREENS, DOMAIN_TOOLS, SCREEN_TO_DOMAIN, _DOMAIN_LEXICAL_PATTERNS, _DOMAIN_PROTOTYPE_UTTERANCES, _ONNX_DOMAIN_BRIDGE, _ONNX_TOOL_BRIDGE)
from .copilot_router_mode_data import (_ACTION_PROTOTYPE_UTTERANCES, _CASUAL_PROTOTYPE_UTTERANCES, _CLEAR_CASUAL_SAFEGUARD_RE, _CLEAR_IMPERATIVE_ACTION_RE, _CLEAR_READONLY_QA_RE, _COMPOUND_ACTION_GUARD_RE, _DOMAIN_OR_ACTION_GUARD_RE, _MODE_PROTOTYPE_UTTERANCES, _READONLY_PROTOTYPE_UTTERANCES, _ROUTER_HISTORY_MAX_GAP_SECONDS, _clean_router_history, _compact_onnx_router_query, _cosine, _l2_normalize, _parse_iso_ts, _rag_base_url, _rag_internal_headers, _strip_router_internal_note, filter_fresh_router_history)

_CACHE_LOCK = threading.Lock()
_CENTROID_CACHE: Dict[str, Any] = {
    "centroids": None,
    "model": "",
    "last_fail_ts": 0.0,
}
_MODE_CENTROID_CACHE: Dict[str, Any] = {
    "centroids": None,
    "last_fail_ts": 0.0,
}
_ONNX_ROUTER_CACHE: Dict[str, Any] = {
    "last_fail_ts": 0.0,
    "entries": {},  # key -> (ts, payload)
    "inflight": {},  # base_key -> threading.Event
}
_LOCAL_EMBED_FN: Optional[Callable[[List[str], str], List[List[float]]]] = None
_LOCAL_ONNX_ROUTER_FN: Optional[Callable[[str, str, Optional[List[Dict[str, Any]]], bool], Dict[str, Any]]] = None


def set_local_embed_fn(fn: Optional[Callable[[List[str], str], List[List[float]]]]) -> None:
    """Tiêm hàm embed cục bộ (dùng cho test/benchmark không cần HTTP server) và xóa cache centroid."""
    global _LOCAL_EMBED_FN
    with _CACHE_LOCK:
        _LOCAL_EMBED_FN = fn
        _CENTROID_CACHE["centroids"] = None
        _CENTROID_CACHE["model"] = ""
        _CENTROID_CACHE["last_fail_ts"] = 0.0
        _MODE_CENTROID_CACHE["centroids"] = None
        _MODE_CENTROID_CACHE["last_fail_ts"] = 0.0
        _ONNX_ROUTER_CACHE["last_fail_ts"] = 0.0
        _ONNX_ROUTER_CACHE["entries"].clear()
        _ONNX_ROUTER_CACHE["inflight"].clear()


def set_local_onnx_router_fn(
    fn: Optional[Callable[[str, str, Optional[List[Dict[str, Any]]], bool], Dict[str, Any]]],
) -> None:
    """Tiêm hàm predict ONNX Router cục bộ (dùng cho release gate/test offline không cần HTTP server)."""
    global _LOCAL_ONNX_ROUTER_FN
    with _CACHE_LOCK:
        _LOCAL_ONNX_ROUTER_FN = fn
        _ONNX_ROUTER_CACHE["last_fail_ts"] = 0.0
        _ONNX_ROUTER_CACHE["entries"].clear()
        _ONNX_ROUTER_CACHE["inflight"].clear()


def _make_router_cache_key(clean_msg: str) -> str:
    if len(clean_msg) <= 420:
        return clean_msg
    digest = hashlib.sha1(clean_msg.encode("utf-8"), usedforsecurity=False).hexdigest()[:16]
    return f"len{len(clean_msg)}:{digest}"

from . import copilot_router_engine as _cr_engine, copilot_router_intent as _cr_intent
_cr_engine._CR_FACADE_MOD = _sys.modules[__name__]
_cr_intent._CR_FACADE_MOD = _sys.modules[__name__]
from .copilot_router_engine import (_build_router_query_text, _call_rag_embed, _get_domain_centroids, _get_mode_centroids, _predict_via_onnx_router, classify_execution_mode)
from .copilot_router_intent import route_intent
