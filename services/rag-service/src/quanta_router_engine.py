# -*- coding: utf-8 -*-
"""
Dedicated ONNX INT8 Semantic Intent Router Engine for Quanta (`rag-service`).

Architecture Guarantees:
1. Completely isolated from `MultilingualE5SmallONNX` / ChromaDB textbook RAG embeddings:
   uses dedicated `quanta_router_e5_int8.onnx` + `quanta_router_head.onnx` + `tokenizer.json`.
2. Hardware-safe CPU ORT limits (`intra_op_num_threads <= 3`, `enable_mem_pattern = False`,
   `enable_cpu_mem_arena = False`) matching `embedding_engine.py`.
3. Graceful lazy singleton: if router model artifacts are absent, `predict_route()` returns
   `{"status": "unavailable"}` so `ai-service` cleanly falls back to baseline routing.
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

logger = logging.getLogger("quizgen.rag.quanta_router")

_PURE_WRITE_TOOLS = {
    "ui.openView",
    "doc.manage",
    "exam.generate",
    "exam.reviewAction",
    "exam.export",
    "forum.managePost",
    "qgroup.sendMessage",
    "qgroup.setMute",
    "qgroup.chatManage",
    "qgroup.group",
    "qgroup.friend",
    "studyGroup.manage",
    "account.manage",
    "payment.manage",
    "support.prepareTicket",
}

def _trim_window_head(text: str, max_chars: int = 340) -> str:
    if len(text) <= max_chars:
        return text
    cut = text.rfind(" ", max_chars // 2, max_chars + 1)
    return text[: cut if cut > 0 else max_chars].strip()


def _trim_window_tail(text: str, max_chars: int = 340) -> str:
    if len(text) <= max_chars:
        return text
    start = len(text) - max_chars
    cut = text.find(" ", start, start + max_chars // 3)
    return text[(cut + 1) if cut != -1 else start :].strip()


def _split_query_windows(clean_msg: str, trigger_len: int = 420, win_len: int = 340) -> List[str]:
    """Tách văn bản dài (>420 ký tự) thành tối đa 3 cửa sổ (đầu, giữa nếu >1000, cuối) để giữ trọn lệnh ngắn."""
    if len(clean_msg) <= trigger_len:
        return [clean_msg]
    head = _trim_window_head(clean_msg, win_len)
    tail = _trim_window_tail(clean_msg, win_len)
    windows: List[str] = [head]
    if len(clean_msg) > 1000:
        mid_center = len(clean_msg) // 2
        half = win_len // 2
        mid_slice = clean_msg[max(0, mid_center - half) : min(len(clean_msg), mid_center + half)].strip()
        if mid_slice and mid_slice != head and mid_slice != tail:
            windows.append(mid_slice)
    if tail and tail != head:
        windows.append(tail)
    return windows


def _resolve_router_model_dir() -> Optional[Path]:
    candidates: List[Path] = []
    env_dir = (os.getenv("QUANTA_ROUTER_MODEL_DIR") or "").strip()
    if env_dir:
        candidates.append(Path(env_dir))
    candidates.append(Path("/app/data/models/quanta_router"))
    candidates.append(Path("/app/models/quanta_router"))
    candidates.append(Path(__file__).resolve().parent.parent / "models" / "quanta_router")

    for cand in candidates:
        if (
            (cand / "router_config.json").is_file()
            and (cand / "quanta_router_e5_int8.onnx").is_file()
            and (cand / "quanta_router_head.onnx").is_file()
            and (cand / "tokenizer.json").is_file()
        ):
            return cand
    return None


def _parse_iso_ts(raw_val: Any) -> Optional[datetime]:
    txt = str(raw_val or "").strip()
    if not txt:
        return None
    try:
        dt = datetime.fromisoformat(txt.replace("Z", "+00:00"))
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except Exception:
        return None


def filter_fresh_router_history(
    history: Optional[Sequence[Dict[str, Any]]],
    max_gap_minutes: int = 20,
    now_utc: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """Đồng bộ quy tắc cắt ngữ cảnh quá hạn (>20 phút) với ai-service."""
    if not history:
        return []
    tail = [item for item in list(history)[-6:] if isinstance(item, dict)]
    if not tail:
        return []
    ref_dt = now_utc or datetime.now(timezone.utc).replace(tzinfo=None)
    if ref_dt.tzinfo is not None:
        ref_dt = ref_dt.astimezone(timezone.utc).replace(tzinfo=None)
    max_gap_sec = max(60, int(max_gap_minutes) * 60)

    kept_rev: List[Dict[str, Any]] = []
    anchor_dt = ref_dt
    for item in reversed(tail):
        ts = _parse_iso_ts(item.get("createdAt") or item.get("created_at") or item.get("timestamp"))
        if ts is not None:
            if abs((anchor_dt - ts).total_seconds()) > max_gap_sec:
                break
            anchor_dt = ts
        kept_rev.append(item)
    kept_rev.reverse()
    return kept_rev


_INTERNAL_CONTEXT_NOTE_RE = re.compile(r"\n?\(Ghi chú ngữ cảnh nội bộ[^)]*\)", re.IGNORECASE)


def _clean_router_hist_text(raw: Any) -> str:
    txt = _INTERNAL_CONTEXT_NOTE_RE.sub("", str(raw or ""))
    return re.sub(r"\s+", " ", txt).strip()


def _build_query_text(query: str, history: Optional[Sequence[Dict[str, Any]]] = None) -> str:
    clean_msg = re.sub(r"\s+", " ", str(query or "")).strip()
    if not clean_msg:
        return "query:"
    fresh_history = filter_fresh_router_history(history, max_gap_minutes=20)
    if not fresh_history or len(clean_msg) > 120:
        return f"query: {clean_msg}"

    prev_user = ""
    prev_assistant = ""
    for item in reversed(fresh_history):
        if not isinstance(item, dict):
            continue
        role = str(item.get("role") or "").strip().lower()
        txt = _clean_router_hist_text(item.get("content"))
        if not txt or txt == clean_msg:
            continue
        if role == "user" and not prev_user:
            prev_user = txt[:140]
        elif role == "assistant" and not prev_assistant:
            prev_assistant = txt[:100]
        if prev_user and prev_assistant:
            break

    parts: List[str] = [f"query: {clean_msg}"]
    if prev_user:
        parts.append(f"Ngữ cảnh trước: {prev_user}")
    if prev_assistant:
        parts.append(f"Trợ lý vừa phản hồi: {prev_assistant}")
    return " | ".join(parts)


def _build_query_windows(query: str, history: Optional[Sequence[Dict[str, Any]]] = None) -> List[str]:
    clean_msg = re.sub(r"\s+", " ", str(query or "")).strip()
    if not clean_msg:
        return ["query:"]
    if len(clean_msg) <= 420:
        return [_build_query_text(clean_msg, history=history)]
    return [f"query: {win}" for win in _split_query_windows(clean_msg, trigger_len=420, win_len=340)]


class QuantaRouterEngine:
    """Thread-safe lazy ONNX Runtime inference engine for Quanta Intent Router."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._infer_lock = threading.Lock()
        self._initialized = False
        self._available = False
        self._model_dir: Optional[Path] = None
        self._config: Dict[str, Any] = {}
        self._e5_sess: Any = None
        self._head_sess: Any = None
        self._e5_input_names: set[str] = set()
        self._tokenizer: Any = None
        self._screen_to_idx: Dict[str, int] = {}
        self._pure_write_indices: List[int] = []

    def _ensure_loaded(self) -> bool:
        if self._initialized:
            return self._available
        with self._lock:
            if self._initialized:
                return self._available
            try:
                model_dir = _resolve_router_model_dir()
                if model_dir is None:
                    logger.info("[QuantaRouterEngine] Router ONNX artifacts not found; running in fallback mode.")
                    self._available = False
                    self._initialized = True
                    return False

                import onnxruntime as ort
                from tokenizers import Tokenizer

                with open(model_dir / "router_config.json", "r", encoding="utf-8") as f:
                    cfg = json.load(f)

                so = ort.SessionOptions()
                so.log_severity_level = 3
                so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
                so.enable_mem_pattern = False
                so.enable_cpu_mem_arena = False
                cpu_cores = os.cpu_count() or 4
                so.intra_op_num_threads = min(3, max(2, cpu_cores // 4))
                so.inter_op_num_threads = 1
                so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL

                e5_file = model_dir / str((cfg.get("artifacts") or {}).get("e5_int8") or "quanta_router_e5_int8.onnx")
                head_file = model_dir / str((cfg.get("artifacts") or {}).get("head_v3") or "quanta_router_head.onnx")
                tok_file = model_dir / str((cfg.get("artifacts") or {}).get("tokenizer") or "tokenizer.json")

                e5_sess = ort.InferenceSession(str(e5_file), providers=["CPUExecutionProvider"], sess_options=so)
                head_sess = ort.InferenceSession(str(head_file), providers=["CPUExecutionProvider"], sess_options=so)
                tok = Tokenizer.from_file(str(tok_file))
                max_len = int(cfg.get("max_length") or 128)
                tok.enable_truncation(max_length=max_len)
                tok.enable_padding()

                screens = [str(s) for s in (cfg.get("screens") or [])]
                tools = [str(t) for t in (cfg.get("tools") or [])]

                self._config = cfg
                self._model_dir = model_dir
                self._e5_sess = e5_sess
                self._head_sess = head_sess
                self._e5_input_names = {inp.name for inp in e5_sess.get_inputs()}
                self._tokenizer = tok
                self._screen_to_idx = {s: idx for idx, s in enumerate(screens)}
                self._pure_write_indices = [idx for idx, t in enumerate(tools) if t in _PURE_WRITE_TOOLS]
                self._available = True
                logger.info(
                    "[QuantaRouterEngine] Loaded %s from %s (%d modes, %d domains, %d tools).",
                    cfg.get("version", "onnx-router"),
                    model_dir,
                    len(cfg.get("modes") or []),
                    len(cfg.get("domains") or []),
                    len(tools),
                )
            except Exception as exc:
                logger.warning("[QuantaRouterEngine] Failed to initialize ONNX router: %s", exc)
                self._available = False
            finally:
                self._initialized = True
            return self._available

    def get_stats(self) -> Dict[str, Any]:
        ok = self._ensure_loaded()
        return {
            "available": ok,
            "version": self._config.get("version") if ok else None,
            "modelDir": str(self._model_dir) if self._model_dir else None,
        }

    def _encode_screen(self, current_screen: str) -> np.ndarray:
        screens = self._config.get("screens") or []
        vec = np.zeros((1, len(screens)), dtype=np.float32)
        key = str(current_screen or "dashboard").strip().lower()
        if key == "student_groups" and key not in self._screen_to_idx:
            key = "study_groups"
        if key == "study_groups" and key not in self._screen_to_idx:
            key = "qgroup"
        idx = self._screen_to_idx.get(key, self._screen_to_idx.get("other", len(screens) - 1))
        if 0 <= idx < len(screens):
            vec[0, idx] = 1.0
        return vec

    def predict_route(
        self,
        query: str,
        current_screen: str = "dashboard",
        history: Optional[Sequence[Dict[str, Any]]] = None,
        has_attachments: bool = False,
    ) -> Dict[str, Any]:
        if not self._ensure_loaded():
            return {"status": "unavailable"}

        t0 = time.perf_counter()
        clean_msg = re.sub(r"\s+", " ", str(query or "")).strip()
        domains = [str(d) for d in self._config["domains"]]
        formatted_windows = _build_query_windows(query, history=history)
        topic_pair_mode = False
        if (
            clean_msg
            and len(clean_msg) <= 120
            and len(formatted_windows) == 1
            and " | " in formatted_windows[0]
            and len(clean_msg.split()) >= 3
        ):
            formatted_windows = [f"query: {clean_msg}", formatted_windows[0]]
            topic_pair_mode = True

        scr_vec = self._encode_screen(current_screen)
        scr_batch = np.repeat(scr_vec, len(formatted_windows), axis=0) if len(formatted_windows) > 1 else scr_vec

        with self._infer_lock:
            encs = self._tokenizer.encode_batch(formatted_windows)
            ids = np.array([e.ids for e in encs], dtype=np.int64)
            mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
            feeds: Dict[str, Any] = {}
            if "input_ids" in self._e5_input_names:
                feeds["input_ids"] = ids
            if "attention_mask" in self._e5_input_names:
                feeds["attention_mask"] = mask
            if "token_type_ids" in self._e5_input_names:
                feeds["token_type_ids"] = np.zeros_like(ids, dtype=np.int64)

            token_embs = self._e5_sess.run(None, feeds)[0]
            mask_exp = np.expand_dims(mask, -1).astype(np.float32)
            pooled = (token_embs * mask_exp).sum(axis=1) / np.clip(mask_exp.sum(axis=1), 1e-9, None)
            norms = np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12, None)
            emb = (pooled / norms).astype(np.float32)

            m_probs, d_probs, t_probs = self._head_sess.run(None, {"emb": emb, "screen": scr_batch})

        if topic_pair_mode and len(m_probs) >= 2:
            solo_dp_max = float(np.max(d_probs[0]))
            solo_tp_max = float(np.max(t_probs[0]))
            solo_dom = domains[int(np.argmax(d_probs[0]))]
            ctx_dom = domains[int(np.argmax(d_probs[1]))]
            is_clear_cross_domain = (
                solo_dom != ctx_dom
                and ((solo_dp_max >= 0.85 and solo_tp_max >= 0.70) or (solo_dp_max >= 0.70 and solo_tp_max >= 0.98))
            )
            pick_idx = 0 if is_clear_cross_domain else 1
            mp_raw = m_probs[pick_idx]
            mp = mp_raw / np.clip(float(np.sum(mp_raw)), 1e-9, None)
            dp = d_probs[pick_idx]
            tp = t_probs[pick_idx]
        else:
            # Post-head max pooling across windows: preserves short commands in head/tail of long pastes
            mp_raw = np.max(m_probs, axis=0)
            mp = mp_raw / np.clip(float(np.sum(mp_raw)), 1e-9, None)
            dp = np.max(d_probs, axis=0)
            tp = np.max(t_probs, axis=0)

        modes = [str(m) for m in self._config["modes"]]
        tools = [str(t) for t in self._config["tools"]]
        th = self._config.get("thresholds") or {}

        action_floor = float(th.get("action_floor", 0.42))
        action_margin = float(th.get("action_margin", 0.25))
        action_min = float(th.get("action_min", 0.14))
        write_gate = float(th.get("write_prob_gate", 0.35))
        qa_min_prob = float(th.get("qa_min_prob", 0.88))
        qa_min_margin = float(th.get("qa_min_margin", 0.70))
        casual_min_prob = th.get("casual_min_prob")
        casual_min_margin = th.get("casual_min_margin")
        dom_thresh = float(th.get("dom_thresh", 0.50))
        tool_thresh = float(th.get("tool_thresh", 0.05))

        pred_mode_idx = int(np.argmax(mp))
        action_idx = modes.index("action_command") if "action_command" in modes else 2
        qa_idx = modes.index("readonly_qa") if "readonly_qa" in modes else 1
        casual_idx = modes.index("casual") if "casual" in modes else 0
        escalated = False

        max_write_prob = float(np.max(tp[self._pure_write_indices])) if self._pure_write_indices else 0.0
        if has_attachments:
            pred_mode_idx = action_idx
        elif pred_mode_idx != action_idx:
            close_action = mp[action_idx] >= action_floor and (mp[pred_mode_idx] - mp[action_idx]) < action_margin
            coherent_write = mp[action_idx] >= action_min and max_write_prob >= write_gate and pred_mode_idx != casual_idx
            if close_action or coherent_write:
                pred_mode_idx = action_idx
            elif pred_mode_idx == qa_idx:
                # Confidence Margin Gate: chỉ chạy làn nhanh readonly_qa khi xác suất thật sự áp đảo;
                # nếu nằm trong vùng lưỡng lự, chuyển lên Phase 1 Planner (giữ gọn 5-8 tool của miền).
                qa_p = float(mp[qa_idx])
                act_p = float(mp[action_idx])
                if not (qa_p >= qa_min_prob and (qa_p - act_p) >= qa_min_margin):
                    pred_mode_idx = action_idx
                    escalated = True
            elif pred_mode_idx == casual_idx and casual_min_prob is not None and casual_min_margin is not None:
                cas_p = float(mp[casual_idx])
                act_p = float(mp[action_idx])
                if not (cas_p >= float(casual_min_prob) and (cas_p - act_p) >= float(casual_min_margin)):
                    pred_mode_idx = action_idx
                    escalated = True

        chosen_mode = modes[pred_mode_idx]

        chosen_domains = [domains[i] for i in range(len(domains)) if float(dp[i]) >= dom_thresh]
        if not chosen_domains:
            chosen_domains = [domains[int(np.argmax(dp))]]
        chosen_domains.sort(key=lambda d: float(dp[domains.index(d)]), reverse=True)

        if chosen_mode == "casual":
            chosen_tools: List[str] = []
        else:
            chosen_tools = [tools[i] for i in range(len(tools)) if float(tp[i]) >= tool_thresh]
            if not chosen_tools:
                chosen_tools = [tools[int(np.argmax(tp))]]
            chosen_tools.sort(key=lambda t: float(tp[tools.index(t)]), reverse=True)

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "status": "success",
            "version": self._config.get("version", "v3.4-onnx-router-int8"),
            "mode": chosen_mode,
            "modeProbs": {modes[i]: round(float(mp[i]), 5) for i in range(len(modes))},
            "domains": chosen_domains,
            "domainProbs": {domains[i]: round(float(dp[i]), 5) for i in range(len(domains))},
            "predictedTools": chosen_tools,
            "toolProbs": {tools[i]: round(float(tp[i]), 5) for i in range(len(tools))},
            "escalated": escalated,
            "windowCount": len(formatted_windows),
            "latencyMs": latency_ms,
        }


quanta_router_engine = QuantaRouterEngine()
