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

def _predict_via_onnx_router(
    message: str,
    current_screen: Optional[str] = None,
    history: Optional[List[Dict[str, Any]]] = None,
    has_attachments: bool = False,
    wait_for_screened_caller: bool = False,
) -> Optional[Dict[str, Any]]:
    """
    Gọi `rag-service /router/predict` (Fine-tuned E5 INT8 + Residual Skip Head ONNX).
    Dùng chung kết quả tức thời nếu `route_intent` và `classify_execution_mode` gọi song song.
    Trả None ngay khi bị tắt, test mock centroid, hoặc `rag-service` ngoại tuyến để fallback an toàn.
    """
    if os.getenv("QUANTA_ONNX_ROUTER_ENABLED", "true").strip().lower() in ("0", "false", "no", "off"):
        return None
    if getattr(_cr()._call_rag_embed, "_mock_name", None) or getattr(_cr()._get_domain_centroids, "_mock_name", None):
        return None
    clean_msg = re.sub(r"\s+", " ", (message or "")).strip()
    if not clean_msg or "[QUANTA_INCIDENT_RECOVERY]" in clean_msg:
        return None

    fresh_history = _clean_router_history(filter_fresh_router_history(history, max_gap_minutes=20))
    prev_user = ""
    prev_asst = ""
    if fresh_history and len(clean_msg) <= 120:
        for item in reversed(fresh_history):
            r_role = str(item.get("role") or "").strip().lower()
            txt = str(item.get("content") or "").strip()
            if not txt or txt == clean_msg:
                continue
            if r_role == "user" and not prev_user:
                prev_user = txt[:140]
            elif r_role == "assistant" and not prev_asst:
                prev_asst = txt[:100]
            if prev_user and prev_asst:
                break

    msg_key = _cr()._make_router_cache_key(clean_msg)
    base_key = f"{msg_key}||{prev_user}||{prev_asst}||{int(bool(has_attachments))}"
    scr_norm = (current_screen or "").strip().lower()

    inflight_ev: Optional[threading.Event] = None
    own_ev: Optional[threading.Event] = None
    local_onnx_fn: Optional[Callable[[str, str, Optional[List[Dict[str, Any]]], bool], Dict[str, Any]]] = None
    now = time.time()

    with _cr()._CACHE_LOCK:
        local_onnx_fn = _cr()._LOCAL_ONNX_ROUTER_FN
        if local_onnx_fn is None and _cr()._LOCAL_EMBED_FN is not None:
            return None
        if local_onnx_fn is None and (now - _cr()._ONNX_ROUTER_CACHE["last_fail_ts"]) < 20.0:
            return None
        entries: Dict[str, Any] = _cr()._ONNX_ROUTER_CACHE["entries"]
        # Prune expired (>3s)
        for k_old in [k for k, (ts_old, _) in entries.items() if (now - ts_old) > 3.0]:
            del entries[k_old]

        exact_key = f"{base_key}||{scr_norm or 'dashboard'}"
        if exact_key in entries:
            return entries[exact_key][1]
        inflight_key = exact_key
        if wait_for_screened_caller and not scr_norm:
            for k, (_, val) in entries.items():
                if k.startswith(base_key + "||"):
                    return val
            for ik, ev in _cr()._ONNX_ROUTER_CACHE["inflight"].items():
                if ik.startswith(base_key + "||"):
                    inflight_ev = ev
                    break
        elif inflight_key in _cr()._ONNX_ROUTER_CACHE["inflight"]:
            inflight_ev = _cr()._ONNX_ROUTER_CACHE["inflight"][inflight_key]
        else:
            own_ev = threading.Event()
            _cr()._ONNX_ROUTER_CACHE["inflight"][inflight_key] = own_ev

    if inflight_ev is not None:
        inflight_ev.wait(timeout=0.9)
        with _cr()._CACHE_LOCK:
            if exact_key in _cr()._ONNX_ROUTER_CACHE["entries"]:
                return _cr()._ONNX_ROUTER_CACHE["entries"][exact_key][1]
            if not scr_norm:
                for k, (_, val) in _cr()._ONNX_ROUTER_CACHE["entries"].items():
                    if k.startswith(base_key + "||"):
                        return val

    try:
        query_for_router = _compact_onnx_router_query(clean_msg)
        if local_onnx_fn is not None:
            data = local_onnx_fn(
                query_for_router,
                scr_norm or "dashboard",
                fresh_history or None,
                bool(has_attachments),
            ) or {}
        else:
            import httpx

            url = f"{_rag_base_url()}/router/predict"
            payload = {
                "query": query_for_router,
                "currentScreen": scr_norm or "dashboard",
                "history": fresh_history or None,
                "hasAttachments": bool(has_attachments),
            }
            with httpx.Client(timeout=0.9, headers=_rag_internal_headers()) as client:
                resp = client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json() or {}
        if data.get("status") != "success":
            return None

        with _cr()._CACHE_LOCK:
            entries = _cr()._ONNX_ROUTER_CACHE["entries"]
            if len(entries) >= 64:
                entries.clear()
            entries[f"{base_key}||{scr_norm or 'dashboard'}"] = (time.time(), data)
            _cr()._ONNX_ROUTER_CACHE["last_fail_ts"] = 0.0
        return data
    except Exception as exc:
        logger.debug("[CopilotRouter] ONNX /router/predict unavailable, using fallback: %s", exc)
        with _cr()._CACHE_LOCK:
            _cr()._ONNX_ROUTER_CACHE["last_fail_ts"] = time.time()
        return None
    finally:
        if own_ev is not None:
            with _cr()._CACHE_LOCK:
                if _cr()._ONNX_ROUTER_CACHE["inflight"].get(inflight_key) is own_ev:
                    del _cr()._ONNX_ROUTER_CACHE["inflight"][inflight_key]
            own_ev.set()

def _call_rag_embed(texts: List[str], mode: str = "query", timeout_sec: float = 1.2) -> List[List[float]]:
    with _cr()._CACHE_LOCK:
        local_fn = _cr()._LOCAL_EMBED_FN
    if local_fn is not None:
        return local_fn(texts, mode)

    import httpx

    rag_url = _rag_base_url()
    with httpx.Client(timeout=timeout_sec, headers=_rag_internal_headers()) as client:
        resp = client.post(f"{rag_url}/embed", json={"texts": texts, "mode": mode})
        resp.raise_for_status()
        data = resp.json() or {}
        embs = data.get("embeddings") or []
        if not isinstance(embs, list) or len(embs) != len(texts):
            raise ValueError("Invalid /embed response shape")
        return embs

def _get_domain_centroids() -> Optional[Dict[str, List[float]]]:
    with _cr()._CACHE_LOCK:
        if _cr()._CENTROID_CACHE["centroids"] is not None:
            return _cr()._CENTROID_CACHE["centroids"]
        # Tránh spam HTTP khi rag-service đang tắt (cooldown 20s trừ khi đã tiêm local embed fn)
        if _cr()._LOCAL_EMBED_FN is None and (time.time() - _cr()._CENTROID_CACHE["last_fail_ts"]) < 20.0:
            return None

    ordered_texts: List[str] = []
    slices: List[tuple[str, int, int]] = []
    idx = 0
    for dom in DOMAINS:
        utts = _DOMAIN_PROTOTYPE_UTTERANCES[dom]
        ordered_texts.extend(utts)
        slices.append((dom, idx, idx + len(utts)))
        idx += len(utts)

    try:
        vecs = _cr()._call_rag_embed(ordered_texts, mode="passage", timeout_sec=1.5)
        centroids: Dict[str, List[float]] = {}
        dim = len(vecs[0]) if vecs else 384
        for dom, start, end in slices:
            acc = [0.0] * dim
            for v in vecs[start:end]:
                for j, val in enumerate(v):
                    acc[j] += float(val)
            centroids[dom] = _l2_normalize(acc)

        with _cr()._CACHE_LOCK:
            _cr()._CENTROID_CACHE["centroids"] = centroids
            _cr()._CENTROID_CACHE["last_fail_ts"] = 0.0
        return centroids
    except Exception as exc:
        logger.debug("[CopilotRouter] Centroid warm-up skipped/offline: %s", exc)
        with _cr()._CACHE_LOCK:
            _cr()._CENTROID_CACHE["last_fail_ts"] = time.time()
        return None

def _build_router_query_text(message: str, history: Optional[List[Dict[str, Any]]] = None) -> str:
    clean_msg = re.sub(r"\s+", " ", (message or "")).strip()
    fresh_history = _clean_router_history(filter_fresh_router_history(history, max_gap_minutes=20))
    if not fresh_history or len(clean_msg) > 120:
        return clean_msg
    prev_user_msgs: List[str] = []
    for item in reversed(fresh_history):
        if isinstance(item, dict) and item.get("role") == "user":
            txt = str(item.get("content") or "").strip()
            if txt and txt != clean_msg:
                prev_user_msgs.append(txt[:140])
                if len(prev_user_msgs) >= 1:
                    break
    if prev_user_msgs:
        return f"{clean_msg} | Ngữ cảnh trước: {prev_user_msgs[0]}"
    return clean_msg

def _get_mode_centroids() -> Optional[Dict[str, List[float]]]:
    with _cr()._CACHE_LOCK:
        if _cr()._MODE_CENTROID_CACHE["centroids"] is not None:
            return _cr()._MODE_CENTROID_CACHE["centroids"]
        if _cr()._LOCAL_EMBED_FN is None and (time.time() - _cr()._MODE_CENTROID_CACHE["last_fail_ts"]) < 20.0:
            return None

    ordered: List[str] = []
    slices: List[tuple[str, int, int]] = []
    idx = 0
    for m_key in ("casual", "readonly_qa", "action_command"):
        utts = _MODE_PROTOTYPE_UTTERANCES[m_key]
        ordered.extend(utts)
        slices.append((m_key, idx, idx + len(utts)))
        idx += len(utts)

    try:
        vecs = _cr()._call_rag_embed(ordered, mode="passage", timeout_sec=1.5)
        centroids: Dict[str, List[float]] = {}
        dim = len(vecs[0]) if vecs else 384
        for m_key, start, end in slices:
            acc = [0.0] * dim
            for v in vecs[start:end]:
                for j, val in enumerate(v):
                    acc[j] += float(val)
            centroids[m_key] = _l2_normalize(acc)
        with _cr()._CACHE_LOCK:
            _cr()._MODE_CENTROID_CACHE["centroids"] = centroids
            _cr()._MODE_CENTROID_CACHE["last_fail_ts"] = 0.0
        return centroids
    except Exception as exc:
        logger.debug("[CopilotRouter] Mode centroid warm-up skipped/offline: %s", exc)
        with _cr()._CACHE_LOCK:
            _cr()._MODE_CENTROID_CACHE["last_fail_ts"] = time.time()
        return None

def classify_execution_mode(
    message: str,
    history: Optional[List[Dict[str, Any]]] = None,
    has_attachments: bool = False,
) -> Dict[str, Any]:
    """
    Phân loại ngữ nghĩa 3 lớp bằng ONNX E5 (`casual` | `readonly_qa` | `action_command`),
    áp dụng chốt chặn an toàn cho câu ghép hành động (vd: "làm bài thơ rồi đăng diễn đàn")
    và nguyên tắc Fail-Open: khi mơ hồ hoặc lệnh ngắn nối ngữ cảnh thì trả `action_command`.
    """
    clean_msg = re.sub(r"\s+", " ", (message or "")).strip()
    if not clean_msg or has_attachments:
        return {
            "mode": "action_command",
            "casualScore": 0.0,
            "qaScore": 0.0,
            "actionScore": 1.0,
            "margin": -1.0,
            "source": "fail_open",
        }

    is_howto_qa = bool(
        re.search(r"(?:^\s*(?:làm\s*sao|cách\s*(?:nào|để)?|hướng\s*dẫn)|(?:như\s*thế\s*nào|bằng\s*cách\s*nào)\s*\??\s*$)", clean_msg, re.IGNORECASE)
    )
    has_compound_or_imperative = not is_howto_qa and bool(
        _CLEAR_IMPERATIVE_ACTION_RE.search(clean_msg) or _COMPOUND_ACTION_GUARD_RE.search(clean_msg)
    )

    onnx_pred = _cr()._predict_via_onnx_router(
        clean_msg,
        current_screen=None,
        history=history,
        has_attachments=has_attachments,
        wait_for_screened_caller=True,
    )
    if onnx_pred and onnx_pred.get("mode") in ("casual", "readonly_qa", "action_command"):
        m_probs = onnx_pred.get("modeProbs") or {}
        casual_score = float(m_probs.get("casual", 0.0))
        qa_score = float(m_probs.get("readonly_qa", 0.0))
        action_score = float(m_probs.get("action_command", 0.0))
        # Pure model decision: do NOT override ONNX Router with regex crutches
        chosen_mode = str(onnx_pred["mode"])
        return {
            "mode": chosen_mode,
            "casualScore": casual_score,
            "qaScore": qa_score,
            "actionScore": action_score,
            "margin": round(qa_score - action_score, 5),
            "escalated": bool(onnx_pred.get("escalated")),
            "source": "onnx_router_int8",
        }

    mode_centroids = _cr()._get_mode_centroids()
    if mode_centroids is not None and all(k in mode_centroids for k in ("casual", "readonly_qa", "action_command")):
        try:
            q_txt = _build_router_query_text(clean_msg, history=history)
            q_vec = _l2_normalize(_cr()._call_rag_embed([q_txt], mode="query", timeout_sec=0.45)[0])
            casual_score = round(_cosine(q_vec, mode_centroids["casual"]), 5)
            qa_score = round(_cosine(q_vec, mode_centroids["readonly_qa"]), 5)
            action_score = round(_cosine(q_vec, mode_centroids["action_command"]), 5)
            margin_qa_act = round(qa_score - action_score, 5)
            margin_cas_other = round(casual_score - max(qa_score, action_score), 5)

            has_domain_or_action = bool(_DOMAIN_OR_ACTION_GUARD_RE.search(clean_msg))
            is_short_followup = (
                len(clean_msg) <= 22
                and "?" not in clean_msg
                and not _CLEAR_READONLY_QA_RE.search(clean_msg)
                and not (_CLEAR_CASUAL_SAFEGUARD_RE.search(clean_msg) and not has_domain_or_action)
            )

            # Câu ghép/mệnh lệnh tường minh luôn ưu tiên action_command (giữ nguyên điểm ONNX thực tế trong metadata)
            if has_compound_or_imperative:
                return {
                    "mode": "action_command",
                    "casualScore": casual_score,
                    "qaScore": qa_score,
                    "actionScore": action_score,
                    "margin": margin_qa_act,
                    "source": "onnx_e5" if action_score >= max(casual_score, qa_score) else "imperative_guard",
                }

            if not has_domain_or_action and not is_short_followup and (
                margin_cas_other >= 0.015 or (_CLEAR_CASUAL_SAFEGUARD_RE.search(clean_msg) and margin_cas_other >= -0.01)
            ):
                return {
                    "mode": "casual",
                    "casualScore": casual_score,
                    "qaScore": qa_score,
                    "actionScore": action_score,
                    "margin": margin_cas_other,
                    "source": "onnx_e5",
                }

            if (margin_qa_act >= 0.012 or (_CLEAR_READONLY_QA_RE.search(clean_msg) and margin_qa_act >= -0.015)) and not is_short_followup and qa_score >= casual_score:
                return {
                    "mode": "readonly_qa",
                    "casualScore": casual_score,
                    "qaScore": qa_score,
                    "actionScore": action_score,
                    "margin": margin_qa_act,
                    "source": "onnx_e5",
                }

            return {
                "mode": "action_command",
                "casualScore": casual_score,
                "qaScore": qa_score,
                "actionScore": action_score,
                "margin": margin_qa_act,
                "source": "onnx_e5",
            }
        except Exception as exc:
            logger.debug("[CopilotRouter] Mode classify fallback: %s", exc)

    if has_compound_or_imperative:
        return {
            "mode": "action_command",
            "casualScore": 0.0,
            "qaScore": 0.0,
            "actionScore": 1.0,
            "margin": -1.0,
            "source": "imperative_guard",
        }

    if _CLEAR_CASUAL_SAFEGUARD_RE.search(clean_msg) and not _DOMAIN_OR_ACTION_GUARD_RE.search(clean_msg):
        return {
            "mode": "casual",
            "casualScore": 0.75,
            "qaScore": 0.15,
            "actionScore": 0.10,
            "margin": 0.60,
            "source": "offline_casual",
        }
    if _CLEAR_READONLY_QA_RE.search(clean_msg) and not _CLEAR_IMPERATIVE_ACTION_RE.search(clean_msg):
        return {
            "mode": "readonly_qa",
            "casualScore": 0.10,
            "qaScore": 0.65,
            "actionScore": 0.25,
            "margin": 0.40,
            "source": "offline_qa",
        }
    return {
        "mode": "action_command",
        "casualScore": 0.10,
        "qaScore": 0.35,
        "actionScore": 0.55,
        "margin": -0.20,
        "source": "offline_fail_open",
    }
