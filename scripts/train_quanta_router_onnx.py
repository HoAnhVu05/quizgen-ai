# -*- coding: utf-8 -*-
"""
Huấn luyện & Đánh giá Quanta Semantic Router (Phase 2 + Phase 3 INT8 ONNX) cho QuizGen AI.

Quy trình khép kín (zero leakage vào holdout_test.jsonl):
1. Nạp `train_gold.jsonl` (2,808 mẫu) -> tách có phân tầng `train_fit` (90%) + `val_dev` (10%).
   `holdout_test.jsonl` (399 mẫu) CHỈ dùng để benchmark cuối cùng.
2. Benchmark Baseline: chạy `copilot_router.py` (centroid + lexical rules hiện tại) trên `holdout_test.jsonl`.
3. Phase 2: Trích vector E5 đóng băng (`intfloat/multilingual-e5-small`), train `RouterMLPHead`,
   tinh chỉnh ngưỡng trên `val_dev`, xuất `quanta_router_head_v2.onnx`, benchmark trên `holdout_test.jsonl`.
4. Phase 3: Joint Fine-tuning `intfloat/multilingual-e5-small` + `RouterMLPHead` trên CUDA GPU
   (Multi-task Classification + Supervised Contrastive Loss + Hard-Negative Mode Margin Loss),
   xuất ONNX FP32 -> lượng tử hóa `quanta_router_e5_int8.onnx` -> trích lại vector từ chính INT8 ONNX
   trên CPU để calib lại `quanta_router_head.onnx` (triệt tiêu sai số lượng tử hóa), benchmark + đo latency CPU.
"""

from __future__ import annotations

import argparse
import gc
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import onnxruntime as ort
import torch
import torch.nn as nn
import torch.nn.functional as F
from onnxruntime.quantization import QuantType, quantize_dynamic
from sklearn.metrics import f1_score, recall_score
from sklearn.model_selection import StratifiedShuffleSplit
from tokenizers import Tokenizer
from torch.utils.data import DataLoader, Dataset
from transformers import AutoModel, AutoTokenizer, get_cosine_schedule_with_warmup

ROOT_DIR = Path(__file__).resolve().parent.parent
DATASET_DIR = ROOT_DIR / "services" / "ai-service" / "datasets" / "quanta_router"
OUTPUT_DIR = ROOT_DIR / "services" / "rag-service" / "models" / "quanta_router"

MODES: List[str] = ["casual", "readonly_qa", "action_command"]
DOMAINS: List[str] = [
    "docs_generate",
    "review_bank_export",
    "qgroup",
    "forum",
    "study_groups",
    "billing_support",
    "general",
]
TOOLS: List[str] = [
    "account.manage",
    "billing.read",
    "doc.list",
    "doc.manage",
    "doc.readPages",
    "doc.searchRag",
    "exam.export",
    "exam.generate",
    "exam.list",
    "exam.reviewAction",
    "forum.listPosts",
    "forum.managePost",
    "payment.manage",
    "qgroup.chatManage",
    "qgroup.findContacts",
    "qgroup.friend",
    "qgroup.group",
    "qgroup.sendMessage",
    "studyGroup.list",
    "studyGroup.manage",
    "support.prepareTicket",
    "ui.openView",
    "web.search",
]
SCREENS: List[str] = [
    "upload",
    "generate",
    "review",
    "bank",
    "qgroup",
    "forum",
    "study_groups",
    "support",
    "pricing",
    "profile",
    "dashboard",
    "admin",
    "analytics",
    "other",
]
_PURE_WRITE_TOOL_SET = {
    "ui.openView",
    "doc.manage",
    "exam.generate",
    "exam.reviewAction",
    "exam.export",
    "forum.managePost",
    "qgroup.sendMessage",
    "qgroup.chatManage",
    "qgroup.group",
    "qgroup.friend",
    "studyGroup.manage",
    "account.manage",
    "payment.manage",
    "support.prepareTicket",
}
_PURE_WRITE_INDICES: List[int] = [i for i, t in enumerate(TOOLS) if t in _PURE_WRITE_TOOL_SET]

MODE_TO_IDX = {m: i for i, m in enumerate(MODES)}
DOMAIN_TO_IDX = {d: i for i, d in enumerate(DOMAINS)}
TOOL_TO_IDX = {t: i for i, t in enumerate(TOOLS)}
SCREEN_TO_IDX = {s: i for i, s in enumerate(SCREENS)}

_HOWTO_QA_RE = re.compile(
    r"(?:^\s*(?:làm\s*sao|cách\s*(?:nào|để)?|hướng\s*dẫn)|(?:như\s*thế\s*nào|bằng\s*cách\s*nào)\s*\??\s*$)",
    re.IGNORECASE,
)


def set_seed(seed: int = 42) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            raw = line.strip()
            if raw:
                rows.append(json.loads(raw))
    return rows


def _parse_history_snippet(hist: str) -> Tuple[str, str]:
    clean = re.sub(r"\s+", " ", str(hist or "")).strip()
    if not clean:
        return "", ""
    m = re.split(r"\s*\|\s*Quanta:\s*", clean, maxsplit=1, flags=re.IGNORECASE)
    if len(m) == 2:
        return m[0].strip()[:140], m[1].strip()[:100]
    return clean[:140], ""


def format_query_text(row: Dict[str, Any]) -> str:
    query = re.sub(r"\s+", " ", str(row.get("query") or "")).strip()
    if not query:
        return "query:"
    hist = str(row.get("historySnippet") or "").strip()
    if not hist or len(query) > 120:
        return f"query: {query}"
    prev_user, prev_assistant = _parse_history_snippet(hist)
    parts: List[str] = [f"query: {query}"]
    if prev_user:
        parts.append(f"Ngữ cảnh trước: {prev_user}")
    if prev_assistant:
        parts.append(f"Trợ lý vừa phản hồi: {prev_assistant}")
    return " | ".join(parts)


def encode_screen_onehot(screen: str) -> np.ndarray:
    key = str(screen or "").strip().lower()
    if key == "student_groups":
        key = "study_groups"
    vec = np.zeros(len(SCREENS), dtype=np.float32)
    idx = SCREEN_TO_IDX.get(key, SCREEN_TO_IDX["other"])
    vec[idx] = 1.0
    return vec


def build_label_arrays(rows: Sequence[Dict[str, Any]]) -> Dict[str, np.ndarray]:
    n = len(rows)
    mode_y = np.zeros(n, dtype=np.int64)
    dom_y = np.zeros((n, len(DOMAINS)), dtype=np.float32)
    tool_y = np.zeros((n, len(TOOLS)), dtype=np.float32)
    screen_x = np.zeros((n, len(SCREENS)), dtype=np.float32)

    for i, r in enumerate(rows):
        mode_y[i] = MODE_TO_IDX[str(r.get("mode") or "action_command")]
        for d in r.get("domains") or []:
            if d in DOMAIN_TO_IDX:
                dom_y[i, DOMAIN_TO_IDX[d]] = 1.0
        for t in r.get("tools") or []:
            if t in TOOL_TO_IDX:
                tool_y[i, TOOL_TO_IDX[t]] = 1.0
        screen_x[i] = encode_screen_onehot(str(r.get("currentScreen") or "dashboard"))

    return {"mode": mode_y, "domain": dom_y, "tool": tool_y, "screen": screen_x}


class RouterMLPHead(nn.Module):
    """Multi-head calibrated MLP over L2-normalized 384-d E5 embedding + screen context."""

    def __init__(self, emb_dim: int = 384, screen_dim: int = len(SCREENS), dropout: float = 0.20) -> None:
        super().__init__()
        in_dim = emb_dim + screen_dim
        self.trunk = nn.Sequential(
            nn.Linear(in_dim, 256),
            nn.LayerNorm(256),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(256, 160),
            nn.LayerNorm(160),
            nn.GELU(),
            nn.Dropout(dropout * 0.5),
        )
        self.mode_head = nn.Linear(160, len(MODES))
        self.domain_head = nn.Linear(160, len(DOMAINS))
        self.tool_head = nn.Linear(160, len(TOOLS))
        # Direct linear skip pathways preserve fine-grained E5 lexical/semantic boundaries
        self.mode_skip = nn.Linear(in_dim, len(MODES))
        self.domain_skip = nn.Linear(in_dim, len(DOMAINS))
        self.tool_skip = nn.Linear(in_dim, len(TOOLS))

    def forward(
        self, emb: torch.Tensor, screen: torch.Tensor, return_probs: bool = False
    ) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        x = torch.cat([emb, screen * 0.55], dim=-1)
        h = self.trunk(x)
        m_logits = self.mode_head(h) + self.mode_skip(x)
        d_logits = self.domain_head(h) + self.domain_skip(x)
        t_logits = self.tool_head(h) + self.tool_skip(x)
        if return_probs:
            return F.softmax(m_logits, dim=-1), torch.sigmoid(d_logits), torch.sigmoid(t_logits)
        return m_logits, d_logits, t_logits


class RouterHeadExportWrapper(nn.Module):
    """Wrapper exporting temperature-scaled probabilities directly for ONNX Runtime."""

    def __init__(
        self,
        head: RouterMLPHead,
        temp_mode: float = 1.0,
        temp_dom: float = 1.0,
        temp_tool: float = 1.0,
    ) -> None:
        super().__init__()
        self.head = head
        self.register_buffer("temp_mode", torch.tensor(float(temp_mode), dtype=torch.float32))
        self.register_buffer("temp_dom", torch.tensor(float(temp_dom), dtype=torch.float32))
        self.register_buffer("temp_tool", torch.tensor(float(temp_tool), dtype=torch.float32))

    def forward(self, emb: torch.Tensor, screen: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
        m_l, d_l, t_l = self.head(emb, screen, return_probs=False)
        return (
            F.softmax(m_l / self.temp_mode, dim=-1),
            torch.sigmoid(d_l / self.temp_dom),
            torch.sigmoid(t_l / self.temp_tool),
        )


def fit_temperature_scaling(
    head: RouterMLPHead,
    dev_embs: np.ndarray,
    dev_lbl: Dict[str, np.ndarray],
    device: torch.device,
) -> Dict[str, float]:
    """Hiệu chuẩn Temperature Scaling hậu kiểm trên val_dev (giảm overconfidence của MLP/E5)."""
    head.eval()
    emb_t = torch.from_numpy(dev_embs).float().to(device)
    scr_t = torch.from_numpy(dev_lbl["screen"]).float().to(device)
    m_t = torch.from_numpy(dev_lbl["mode"]).long().to(device)
    d_t = torch.from_numpy(dev_lbl["domain"]).float().to(device)
    t_t = torch.from_numpy(dev_lbl["tool"]).float().to(device)
    with torch.no_grad():
        m_l, d_l, t_l = head(emb_t, scr_t, return_probs=False)
        best_tm, best_m_nll = 1.0, float("inf")
        for cand in (0.85, 1.0, 1.15, 1.30, 1.50, 1.75, 2.00, 2.30):
            nll = float(F.cross_entropy(m_l / cand, m_t).item())
            if nll < best_m_nll:
                best_m_nll, best_tm = nll, cand
        best_td, best_d_nll = 1.0, float("inf")
        for cand in (0.85, 1.0, 1.15, 1.35, 1.60, 1.90):
            nll = float(F.binary_cross_entropy_with_logits(d_l / cand, d_t).item())
            if nll < best_d_nll:
                best_d_nll, best_td = nll, cand
        best_tt, best_t_nll = 1.0, float("inf")
        for cand in (0.85, 1.0, 1.15, 1.35, 1.60, 1.90):
            nll = float(F.binary_cross_entropy_with_logits(t_l / cand, t_t).item())
            if nll < best_t_nll:
                best_t_nll, best_tt = nll, cand
    return {"mode": round(best_tm, 3), "domain": round(best_td, 3), "tool": round(best_tt, 3)}


class VectorDataset(Dataset):
    def __init__(
        self,
        embs: np.ndarray,
        screens: np.ndarray,
        modes: np.ndarray,
        domains: np.ndarray,
        tools: np.ndarray,
    ) -> None:
        self.embs = torch.from_numpy(embs).float()
        self.screens = torch.from_numpy(screens).float()
        self.modes = torch.from_numpy(modes).long()
        self.domains = torch.from_numpy(domains).float()
        self.tools = torch.from_numpy(tools).float()

    def __len__(self) -> int:
        return len(self.modes)

    def __getitem__(self, idx: int) -> Tuple[torch.Tensor, ...]:
        return self.embs[idx], self.screens[idx], self.modes[idx], self.domains[idx], self.tools[idx]


class JointTextDataset(Dataset):
    def __init__(
        self,
        texts: Sequence[str],
        screens: np.ndarray,
        modes: np.ndarray,
        domains: np.ndarray,
        tools: np.ndarray,
    ) -> None:
        self.texts = list(texts)
        self.screens = screens
        self.modes = modes
        self.domains = domains
        self.tools = tools

    def __len__(self) -> int:
        return len(self.texts)

    def __getitem__(self, idx: int) -> Dict[str, Any]:
        return {
            "text": self.texts[idx],
            "screen": self.screens[idx],
            "mode": int(self.modes[idx]),
            "domain": self.domains[idx],
            "tool": self.tools[idx],
        }


def compute_metrics(
    rows: Sequence[Dict[str, Any]],
    labels: Dict[str, np.ndarray],
    pred_modes: np.ndarray,
    pred_domains: np.ndarray,
    pred_tools: np.ndarray,
    *,
    tag: str,
) -> Dict[str, Any]:
    y_m = labels["mode"]
    y_d = labels["domain"].astype(int)
    y_t = labels["tool"].astype(int)

    mode_acc = float(np.mean(pred_modes == y_m))
    action_idx = MODE_TO_IDX["action_command"]
    casual_idx = MODE_TO_IDX["casual"]
    readonly_idx = MODE_TO_IDX["readonly_qa"]

    act_mask = y_m == action_idx
    action_miss = float(np.mean(pred_modes[act_mask] != action_idx)) if np.any(act_mask) else 0.0

    howto_indices = [
        i for i, r in enumerate(rows)
        if y_m[i] == readonly_idx and _HOWTO_QA_RE.search(str(r.get("query") or ""))
    ]
    howto_false_action = (
        float(np.mean([pred_modes[i] == action_idx for i in howto_indices]))
        if howto_indices
        else 0.0
    )

    dom_macro_f1 = float(f1_score(y_d, pred_domains, average="macro", zero_division=0))
    dom_micro_f1 = float(f1_score(y_d, pred_domains, average="micro", zero_division=0))
    dom_exact = float(np.mean(np.all(pred_domains == y_d, axis=1)))

    # Tool recall computed primarily on samples that actually require tools (non-casual), plus all
    non_empty = np.sum(y_t, axis=1) > 0
    tool_micro_recall = float(recall_score(y_t[non_empty], pred_tools[non_empty], average="micro", zero_division=0))
    tool_macro_recall = float(recall_score(y_t[non_empty], pred_tools[non_empty], average="macro", zero_division=0))
    tool_micro_f1 = float(f1_score(y_t[non_empty], pred_tools[non_empty], average="micro", zero_division=0))

    full_recall_hits = np.all((y_t[non_empty] == 0) | (pred_tools[non_empty] == 1), axis=1)
    sample_full_tool_recall = float(np.mean(full_recall_hits))
    avg_tools_non_casual = float(np.mean(np.sum(pred_tools[non_empty], axis=1)))
    avg_gold_tools_non_casual = float(np.mean(np.sum(y_t[non_empty], axis=1)))

    per_tool_recall: Dict[str, float] = {}
    per_tool_f1: Dict[str, float] = {}
    for j, t_name in enumerate(TOOLS):
        sup = int(np.sum(y_t[:, j]))
        if sup > 0:
            per_tool_recall[t_name] = round(float(recall_score(y_t[:, j], pred_tools[:, j], zero_division=0)), 4)
            per_tool_f1[t_name] = round(float(f1_score(y_t[:, j], pred_tools[:, j], zero_division=0)), 4)
    min_tool_rec = min(per_tool_recall.values()) if per_tool_recall else 0.0

    # Confusion details
    cm: Dict[str, Dict[str, int]] = {m: {m2: 0 for m2 in MODES} for m in MODES}
    for yt, yp in zip(y_m, pred_modes):
        cm[MODES[int(yt)]][MODES[int(yp)]] += 1

    return {
        "tag": tag,
        "count": len(rows),
        "mode_acc": round(mode_acc, 4),
        "action_misclassified_rate": round(action_miss, 4),
        "howto_false_action_rate": round(howto_false_action, 4),
        "howto_count": len(howto_indices),
        "domain_macro_f1": round(dom_macro_f1, 4),
        "domain_micro_f1": round(dom_micro_f1, 4),
        "domain_exact_match": round(dom_exact, 4),
        "tool_micro_recall": round(tool_micro_recall, 4),
        "tool_macro_recall": round(tool_macro_recall, 4),
        "tool_micro_f1": round(tool_micro_f1, 4),
        "min_tool_recall": round(min_tool_rec, 4),
        "sample_full_tool_recall": round(sample_full_tool_recall, 4),
        "avg_pred_tools": round(avg_tools_non_casual, 2),
        "avg_gold_tools": round(avg_gold_tools_non_casual, 2),
        "per_tool_recall": per_tool_recall,
        "per_tool_f1": per_tool_f1,
        "mode_confusion": cm,
        "passed_gates": (
            mode_acc >= 0.97
            and action_miss < 0.01
            and howto_false_action < 0.02
            and dom_macro_f1 >= 0.95
            and tool_micro_recall >= 0.99
            and tool_macro_recall >= 0.96
        ),
    }


def decode_predictions(
    mode_probs: np.ndarray,
    dom_probs: np.ndarray,
    tool_probs: np.ndarray,
    *,
    action_floor: float = 0.42,
    action_margin: float = 0.25,
    action_min: float = 0.14,
    write_prob_gate: float = 0.35,
    qa_min_prob: Optional[float] = None,
    qa_min_margin: Optional[float] = None,
    casual_min_prob: Optional[float] = None,
    casual_min_margin: Optional[float] = None,
    dom_thresh: float = 0.42,
    tool_thresh: float = 0.25,
    **_: Any,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    pred_modes = np.argmax(mode_probs, axis=1)
    action_idx = MODE_TO_IDX["action_command"]
    qa_idx = MODE_TO_IDX["readonly_qa"]
    casual_idx = MODE_TO_IDX["casual"]
    for i in range(len(pred_modes)):
        max_write_prob = float(np.max(tool_probs[i, _PURE_WRITE_INDICES])) if _PURE_WRITE_INDICES else 0.0
        if pred_modes[i] != action_idx:
            close_action = mode_probs[i, action_idx] >= action_floor and (mode_probs[i, pred_modes[i]] - mode_probs[i, action_idx]) < action_margin
            coherent_write = mode_probs[i, action_idx] >= action_min and max_write_prob >= write_prob_gate and pred_modes[i] != casual_idx
            if close_action or coherent_write:
                pred_modes[i] = action_idx
            elif pred_modes[i] == qa_idx and qa_min_prob is not None and qa_min_margin is not None:
                if not (mode_probs[i, qa_idx] >= qa_min_prob and (mode_probs[i, qa_idx] - mode_probs[i, action_idx]) >= qa_min_margin):
                    pred_modes[i] = action_idx
            elif pred_modes[i] == casual_idx and casual_min_prob is not None and casual_min_margin is not None:
                if not (mode_probs[i, casual_idx] >= casual_min_prob and (mode_probs[i, casual_idx] - mode_probs[i, action_idx]) >= casual_min_margin):
                    pred_modes[i] = action_idx

    pred_doms = (dom_probs >= dom_thresh).astype(int)
    for i in range(len(pred_doms)):
        if np.sum(pred_doms[i]) == 0:
            pred_doms[i, int(np.argmax(dom_probs[i]))] = 1

    pred_tools = (tool_probs >= tool_thresh).astype(int)
    for i in range(len(pred_tools)):
        if pred_modes[i] == casual_idx:
            pred_tools[i, :] = 0
        elif np.sum(pred_tools[i]) == 0:
            pred_tools[i, int(np.argmax(tool_probs[i]))] = 1

    return pred_modes, pred_doms, pred_tools


def tune_thresholds_on_dev(
    rows: Sequence[Dict[str, Any]],
    labels: Dict[str, np.ndarray],
    mode_probs: np.ndarray,
    dom_probs: np.ndarray,
    tool_probs: np.ndarray,
) -> Dict[str, float]:
    best_action_floor = 0.42
    best_mode_score = -1.0
    for af in (0.50, 0.44, 0.38, 0.32, 0.28):
        pm, _, _ = decode_predictions(mode_probs, dom_probs, tool_probs, action_floor=af, dom_thresh=0.45, tool_thresh=0.25)
        m = compute_metrics(rows, labels, pm, np.zeros_like(labels["domain"], dtype=int), np.zeros_like(labels["tool"], dtype=int), tag="dev")
        penalty = 2.5 * max(0.0, m["action_misclassified_rate"] - 0.008) + 1.5 * max(0.0, m["howto_false_action_rate"] - 0.015)
        score = m["mode_acc"] - penalty
        if score > best_mode_score:
            best_mode_score = score
            best_action_floor = af

    best_dom_th = 0.45
    best_dom_f1 = -1.0
    for dt in np.linspace(0.30, 0.65, 15):
        _, pd, _ = decode_predictions(mode_probs, dom_probs, tool_probs, action_floor=best_action_floor, dom_thresh=float(dt), tool_thresh=0.25)
        f1 = float(f1_score(labels["domain"].astype(int), pd, average="macro", zero_division=0))
        if f1 > best_dom_f1:
            best_dom_f1 = f1
            best_dom_th = round(float(dt), 3)

    # Choose highest tool threshold that achieves >= 0.992 tool micro recall on dev (keeps prompt compact!)
    best_tool_th = 0.08
    found_target = False
    for tt in sorted(np.linspace(0.05, 0.55, 51), reverse=True):
        pm, pd, pt = decode_predictions(mode_probs, dom_probs, tool_probs, action_floor=best_action_floor, dom_thresh=best_dom_th, tool_thresh=float(tt))
        m = compute_metrics(rows, labels, pm, pd, pt, tag="dev")
        if m["tool_micro_recall"] >= 0.992 and m["sample_full_tool_recall"] >= 0.980:
            best_tool_th = round(float(tt), 3)
            found_target = True
            break
    if not found_target:
        # Fallback: pick highest threshold hitting >= 0.985 recall, else lowest tested floor (0.06)
        for tt in sorted(np.linspace(0.05, 0.45, 41), reverse=True):
            pm, pd, pt = decode_predictions(mode_probs, dom_probs, tool_probs, action_floor=best_action_floor, dom_thresh=best_dom_th, tool_thresh=float(tt))
            m = compute_metrics(rows, labels, pm, pd, pt, tag="dev")
            if m["tool_micro_recall"] >= 0.988:
                best_tool_th = round(float(tt), 3)
                found_target = True
                break
        if not found_target:
            best_tool_th = 0.06

    # Calibrate Confidence Margin Gate (qa_min_prob, qa_min_margin) on dev so low-confidence
    # readonly_qa escalates cleanly to Phase 1 Planner instead of stalling action commands.
    action_idx = MODE_TO_IDX["action_command"]
    qa_idx = MODE_TO_IDX["readonly_qa"]
    best_qa_prob, best_qa_margin = 0.88, 0.70
    best_gate_score = -1.0
    pm_base, _, _ = decode_predictions(
        mode_probs,
        dom_probs,
        tool_probs,
        action_floor=best_action_floor,
        dom_thresh=best_dom_th,
        tool_thresh=best_tool_th,
    )
    true_modes = labels["mode"]
    for qp, qm in ((0.84, 0.58), (0.86, 0.62), (0.88, 0.68), (0.90, 0.74), (0.92, 0.78)):
        pm_gated = pm_base.copy()
        for i in range(len(pm_gated)):
            if pm_gated[i] == qa_idx:
                qa_p = float(mode_probs[i, qa_idx])
                act_p = float(mode_probs[i, action_idx])
                if not (qa_p >= qp and (qa_p - act_p) >= qm):
                    pm_gated[i] = action_idx
        act_mask = true_modes == action_idx
        qa_mask = true_modes == qa_idx
        act_miss = float(np.mean(pm_gated[act_mask] != action_idx)) if np.any(act_mask) else 0.0
        qa_kept = float(np.mean(pm_gated[qa_mask] == qa_idx)) if np.any(qa_mask) else 1.0
        # Penalize leaking true action_command into readonly_qa while preserving confident genuine QAs.
        score = qa_kept - 3.5 * act_miss - 0.02 * (qp - 0.84)
        if score > best_gate_score:
            best_gate_score = score
            best_qa_prob, best_qa_margin = qp, qm

    casual_idx = MODE_TO_IDX["casual"]
    best_cas_prob, best_cas_margin = 0.84, 0.60
    best_cas_score = -1.0
    for cp, cm_val in ((0.80, 0.52), (0.84, 0.60), (0.88, 0.68), (0.90, 0.74)):
        pm_c = pm_base.copy()
        for i in range(len(pm_c)):
            if pm_c[i] == casual_idx:
                cas_p = float(mode_probs[i, casual_idx])
                act_p = float(mode_probs[i, action_idx])
                if not (cas_p >= cp and (cas_p - act_p) >= cm_val):
                    pm_c[i] = action_idx
        act_mask = true_modes == action_idx
        cas_mask = true_modes == casual_idx
        act_miss_c = float(np.mean(pm_c[act_mask] != action_idx)) if np.any(act_mask) else 0.0
        cas_kept = float(np.mean(pm_c[cas_mask] == casual_idx)) if np.any(cas_mask) else 1.0
        score_c = cas_kept - 4.0 * act_miss_c - 0.02 * (cp - 0.80)
        if score_c > best_cas_score:
            best_cas_score = score_c
            best_cas_prob, best_cas_margin = cp, cm_val

    return {
        "action_floor": best_action_floor,
        "action_margin": 0.25,
        "action_min": 0.14,
        "write_prob_gate": 0.35,
        "qa_min_prob": best_qa_prob,
        "qa_min_margin": best_qa_margin,
        "casual_min_prob": best_cas_prob,
        "casual_min_margin": best_cas_margin,
        "dom_thresh": best_dom_th,
        "tool_thresh": best_tool_th,
    }


@torch.no_grad()
def encode_texts_pytorch(
    model: AutoModel,
    tokenizer: AutoTokenizer,
    texts: Sequence[str],
    device: torch.device,
    batch_size: int = 64,
    max_length: int = 128,
) -> np.ndarray:
    model.eval()
    all_vecs: List[np.ndarray] = []
    for start in range(0, len(texts), batch_size):
        batch = list(texts[start : start + batch_size])
        enc = tokenizer(
            batch,
            padding=True,
            truncation=True,
            max_length=max_length,
            return_tensors="pt",
        ).to(device)
        out = model(**enc)
        mask = enc["attention_mask"].unsqueeze(-1).float()
        pooled = (out.last_hidden_state * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)
        normed = F.normalize(pooled, p=2, dim=1)
        all_vecs.append(normed.cpu().numpy().astype(np.float32))
    return np.vstack(all_vecs)


def encode_texts_onnx_cpu(
    ort_session: ort.InferenceSession,
    tok: Tokenizer,
    texts: Sequence[str],
    batch_size: int = 32,
) -> Tuple[np.ndarray, float]:
    input_names = {inp.name for inp in ort_session.get_inputs()}
    all_vecs: List[np.ndarray] = []
    latencies: List[float] = []
    for start in range(0, len(texts), batch_size):
        batch = list(texts[start : start + batch_size])
        t0 = time.perf_counter()
        encs = tok.encode_batch(batch)
        ids = np.array([e.ids for e in encs], dtype=np.int64)
        mask = np.array([e.attention_mask for e in encs], dtype=np.int64)
        feeds: Dict[str, Any] = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in input_names:
            feeds["token_type_ids"] = np.zeros_like(ids, dtype=np.int64)
        token_embs = ort_session.run(None, feeds)[0]
        mask_exp = np.expand_dims(mask, -1).astype(np.float32)
        pooled = (token_embs * mask_exp).sum(axis=1) / np.clip(mask_exp.sum(axis=1), 1e-9, None)
        norms = np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12, None)
        normed = (pooled / norms).astype(np.float32)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(dt_ms / len(batch))
        all_vecs.append(normed)
    return np.vstack(all_vecs), float(np.mean(latencies))


def train_head_only(
    train_embs: np.ndarray,
    train_lbl: Dict[str, np.ndarray],
    dev_embs: np.ndarray,
    dev_lbl: Dict[str, np.ndarray],
    *,
    device: torch.device,
    epochs: int = 45,
    lr: float = 1.5e-3,
    screen_dropout: float = 0.35,
    init_state: Optional[Dict[str, torch.Tensor]] = None,
) -> RouterMLPHead:
    head = RouterMLPHead(dropout=0.22).to(device)
    if init_state is not None:
        head.load_state_dict(init_state)
    ds = VectorDataset(train_embs, train_lbl["screen"], train_lbl["mode"], train_lbl["domain"], train_lbl["tool"])
    loader = DataLoader(ds, batch_size=64, shuffle=True)

    # Slight extra positive weight for tools to prioritize Recall >= 99% (including rarer narrow tools)
    pos_counts = np.clip(train_lbl["tool"].sum(axis=0), 1.0, None)
    neg_counts = len(train_lbl["tool"]) - pos_counts
    tool_pos_weight = torch.tensor(np.clip(neg_counts / pos_counts, 1.8, 9.0), dtype=torch.float32, device=device)
    dom_pos = np.clip(train_lbl["domain"].sum(axis=0), 1.0, None)
    dom_pos_weight = torch.tensor(np.clip((len(train_lbl["domain"]) - dom_pos) / dom_pos, 1.0, 4.5), dtype=torch.float32, device=device)

    mode_weights = torch.tensor([1.10, 1.05, 1.40], dtype=torch.float32, device=device)
    ce_loss = nn.CrossEntropyLoss(weight=mode_weights, label_smoothing=0.02)
    dom_bce = nn.BCEWithLogitsLoss(pos_weight=dom_pos_weight)
    tool_bce = nn.BCEWithLogitsLoss(pos_weight=tool_pos_weight)

    opt = torch.optim.AdamW(head.parameters(), lr=lr, weight_decay=2e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=epochs)

    dev_emb_t = torch.from_numpy(dev_embs).float().to(device)
    dev_scr_t = torch.from_numpy(dev_lbl["screen"]).float().to(device)

    best_score = -1.0
    best_state = {k: v.cpu().clone() for k, v in head.state_dict().items()}

    for _ep in range(epochs):
        head.train()
        for b_emb, b_scr, b_m, b_d, b_t in loader:
            b_emb, b_scr, b_m, b_d, b_t = b_emb.to(device), b_scr.to(device), b_m.to(device), b_d.to(device), b_t.to(device)
            if screen_dropout > 0:
                keep = (torch.rand(len(b_scr), 1, device=device) > screen_dropout).float()
                b_scr = b_scr * keep
            opt.zero_grad()
            m_l, d_l, t_l = head(b_emb, b_scr)
            loss = 1.90 * ce_loss(m_l, b_m) + 1.30 * dom_bce(d_l, b_d) + 1.50 * tool_bce(t_l, b_t)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(head.parameters(), 2.0)
            opt.step()
        sched.step()

        head.eval()
        with torch.no_grad():
            mp, dp, tp = head(dev_emb_t, dev_scr_t, return_probs=True)
            mp_np, dp_np, tp_np = mp.cpu().numpy(), dp.cpu().numpy(), tp.cpu().numpy()
        pm = np.argmax(mp_np, axis=1)
        pd = (dp_np >= 0.45).astype(int)
        pt = (tp_np >= 0.30).astype(int)
        m_acc = float(np.mean(pm == dev_lbl["mode"]))
        d_f1 = float(f1_score(dev_lbl["domain"].astype(int), pd, average="macro", zero_division=0))
        non_empty = np.sum(dev_lbl["tool"], axis=1) > 0
        t_rec = float(recall_score(dev_lbl["tool"][non_empty].astype(int), pt[non_empty], average="micro", zero_division=0))
        t_f1 = float(f1_score(dev_lbl["tool"][non_empty].astype(int), pt[non_empty], average="micro", zero_division=0))
        composite = 0.40 * m_acc + 0.30 * d_f1 + 0.20 * t_rec + 0.10 * t_f1
        if composite > best_score:
            best_score = composite
            best_state = {k: v.cpu().clone() for k, v in head.state_dict().items()}

    head.load_state_dict(best_state)
    head.eval()
    return head


def supervised_contrastive_loss(
    embs: torch.Tensor,
    modes: torch.Tensor,
    domains: torch.Tensor,
    tools: torch.Tensor,
    temp: float = 0.08,
) -> torch.Tensor:
    """Multi-label supervised contrastive loss: same-mode queries with domain+tool overlap pull together; different modes push apart."""
    same_mode = (modes.unsqueeze(0) == modes.unsqueeze(1)).float()
    dom_norm = F.normalize(domains, p=2, dim=1)
    dom_sim = torch.matmul(dom_norm, dom_norm.T)
    tool_sum = tools.sum(dim=1, keepdim=True)
    tool_norm = F.normalize(tools + 1e-6, p=2, dim=1)
    tool_sim = torch.matmul(tool_norm, tool_norm.T)
    # Casual has empty tools: let dom_sim carry similarity for casual pairs
    both_casual = ((tool_sum == 0) & (tool_sum.T == 0)).float()
    pair_sim = same_mode * torch.where(both_casual > 0.5, dom_sim, 0.45 * dom_sim + 0.55 * tool_sim)

    n = embs.size(0)
    eye = torch.eye(n, device=embs.device)
    logits_mask = 1.0 - eye
    pos_weight = pair_sim * (pair_sim >= 0.40).float() * logits_mask

    sim = torch.matmul(embs, embs.T) / temp
    sim_max, _ = torch.max(sim * logits_mask - 1e4 * eye, dim=1, keepdim=True)
    logits = sim - sim_max.detach()
    exp_logits = torch.exp(logits) * logits_mask
    log_prob = logits - torch.log(exp_logits.sum(dim=1, keepdim=True).clamp(min=1e-9))

    pos_per_row = pos_weight.sum(dim=1).clamp(min=1e-9)
    valid = (pos_weight > 0).any(dim=1)
    if not torch.any(valid):
        return torch.tensor(0.0, device=embs.device)
    mean_log_prob_pos = (pos_weight[valid] * log_prob[valid]).sum(dim=1) / pos_per_row[valid]
    return -mean_log_prob_pos.mean()


def run_baseline_eval(rows: Sequence[Dict[str, Any]], labels: Dict[str, np.ndarray], model: AutoModel, tokenizer: AutoTokenizer, device: torch.device) -> Dict[str, Any]:
    ai_root = str(ROOT_DIR / "services" / "ai-service")
    if ai_root not in sys.path:
        sys.path.insert(0, ai_root)
    import src.copilot_router as copilot_router
    from src.quanta_v3.tools_catalog import select_planner_tools

    def local_embed(texts: Sequence[str], mode: str = "query") -> List[List[float]]:
        prefixed = [
            t if (str(t).startswith("query:") or str(t).startswith("passage:")) else f"{mode}: {t}"
            for t in texts
        ]
        vecs = encode_texts_pytorch(model, tokenizer, prefixed, device=device, batch_size=32, max_length=128)
        return vecs.tolist()

    copilot_router.set_local_embed_fn(local_embed)
    pred_m = np.zeros(len(rows), dtype=np.int64)
    pred_d = np.zeros((len(rows), len(DOMAINS)), dtype=int)
    pred_t = np.zeros((len(rows), len(TOOLS)), dtype=int)

    for i, r in enumerate(rows):
        q = str(r.get("query") or "")
        scr = str(r.get("currentScreen") or "dashboard")
        hist_str = str(r.get("historySnippet") or "").strip()
        if hist_str:
            pu, pa = _parse_history_snippet(hist_str)
            hist = []
            if pu:
                hist.append({"role": "user", "content": pu})
            if pa:
                hist.append({"role": "assistant", "content": pa})
        else:
            hist = None
        m_info = copilot_router.classify_execution_mode(q, history=hist, has_attachments=False)
        r_info = copilot_router.route_intent(q, current_screen=scr, history=hist)

        pred_m[i] = MODE_TO_IDX[m_info["mode"]]
        for d in r_info.get("domains") or []:
            if d in DOMAIN_TO_IDX:
                pred_d[i, DOMAIN_TO_IDX[d]] = 1

        if m_info["mode"] != "casual":
            domains_arg = None if r_info.get("route_mode") == "fallback_all" else r_info.get("domains")
            selected = select_planner_tools(domains=domains_arg, current_screen=scr, message=q, route_mode=r_info.get("route_mode"))
            for t_name in selected:
                if t_name in TOOL_TO_IDX:
                    pred_t[i, TOOL_TO_IDX[t_name]] = 1

    return compute_metrics(rows, labels, pred_m, pred_d, pred_t, tag="baseline_centroids_regex")


def export_head_onnx(
    head: RouterMLPHead,
    path: Path,
    temps: Optional[Dict[str, float]] = None,
) -> None:
    head_cpu = head.cpu().eval()
    t_cfg = temps or {}
    wrapper = RouterHeadExportWrapper(
        head_cpu,
        temp_mode=float(t_cfg.get("mode", 1.0)),
        temp_dom=float(t_cfg.get("domain", 1.0)),
        temp_tool=float(t_cfg.get("tool", 1.0)),
    ).eval()
    dummy_emb = torch.randn(2, 384, dtype=torch.float32)
    dummy_scr = torch.zeros(2, len(SCREENS), dtype=torch.float32)
    torch.onnx.export(
        wrapper,
        (dummy_emb, dummy_scr),
        str(path),
        input_names=["emb", "screen"],
        output_names=["mode_probs", "domain_probs", "tool_probs"],
        dynamic_axes={
            "emb": {0: "batch"},
            "screen": {0: "batch"},
            "mode_probs": {0: "batch"},
            "domain_probs": {0: "batch"},
            "tool_probs": {0: "batch"},
        },
        opset_version=14,
        do_constant_folding=True,
        dynamo=False,
    )


def export_and_quantize_e5(model_dir: Path, out_dir: Path, *, export_fp32_only: bool = False, quantize_only: bool = False) -> Path:
    import onnx

    fp32_path = out_dir / "_tmp_quanta_router_e5_fp32.onnx"
    inferred_tmp = out_dir / "_tmp_quanta_router_e5_fp32-inferred.onnx"
    int8_path = out_dir / "quanta_router_e5_int8.onnx"

    if not quantize_only:
        model_cpu = AutoModel.from_pretrained(str(model_dir), local_files_only=True).cpu().eval()

        class E5EncoderExport(nn.Module):
            def __init__(self, enc: AutoModel) -> None:
                super().__init__()
                self.enc = enc

            def forward(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
                out = self.enc(input_ids=input_ids, attention_mask=attention_mask)
                return out.last_hidden_state

        wrapper = E5EncoderExport(model_cpu).eval()
        dummy_ids = torch.ones(2, 16, dtype=torch.long)
        dummy_mask = torch.ones(2, 16, dtype=torch.long)

        with torch.no_grad():
            torch.onnx.export(
                wrapper,
                (dummy_ids, dummy_mask),
                str(fp32_path),
                input_names=["input_ids", "attention_mask"],
                output_names=["last_hidden_state"],
                dynamic_axes={
                    "input_ids": {0: "batch", 1: "seq"},
                    "attention_mask": {0: "batch", 1: "seq"},
                    "last_hidden_state": {0: "batch", 1: "seq"},
                },
                opset_version=14,
                do_constant_folding=True,
                dynamo=False,
            )
        del model_cpu, wrapper
        gc.collect()
        if export_fp32_only:
            return fp32_path

    ort_tmp = out_dir / "_ort_tmp"
    ort_tmp.mkdir(parents=True, exist_ok=True)
    old_tempdir = tempfile.tempdir
    old_env_temp, old_env_tmp = os.environ.get("TEMP"), os.environ.get("TMP")
    os.environ["TEMP"] = str(ort_tmp)
    os.environ["TMP"] = str(ort_tmp)
    tempfile.tempdir = str(ort_tmp)
    try:
        # Pure C++ file-to-file shape inference (avoids Python bytes MemoryError)
        onnx.shape_inference.infer_shapes_path(str(fp32_path), str(inferred_tmp))
        # Load already shape-inferred model and write INT8 cleanly
        proto = onnx.load(str(inferred_tmp))
        quantize_dynamic(
            model_input=proto,
            model_output=str(int8_path),
            weight_type=QuantType.QInt8,
        )
        del proto
    finally:
        tempfile.tempdir = old_tempdir
        if old_env_temp is not None:
            os.environ["TEMP"] = old_env_temp
        if old_env_tmp is not None:
            os.environ["TMP"] = old_env_tmp
        shutil.rmtree(ort_tmp, ignore_errors=True)
    gc.collect()
    for p in (fp32_path, inferred_tmp):
        try:
            if p.exists():
                p.unlink()
        except Exception:
            pass
    return int8_path


def run_onnx_head(head_sess: ort.InferenceSession, embs: np.ndarray, screens: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    m_p, d_p, t_p = head_sess.run(None, {"emb": embs.astype(np.float32), "screen": screens.astype(np.float32)})
    return m_p, d_p, t_p


def benchmark_single_query_latency(e5_sess: ort.InferenceSession, head_sess: ort.InferenceSession, tok: Tokenizer, texts: Sequence[str], screens: np.ndarray) -> Dict[str, float]:
    times_ms: List[float] = []
    input_names = {inp.name for inp in e5_sess.get_inputs()}
    sample_n = min(100, len(texts))
    # warmup
    for i in range(5):
        enc = tok.encode(texts[i])
        ids = np.array([enc.ids], dtype=np.int64)
        mask = np.array([enc.attention_mask], dtype=np.int64)
        feeds = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in input_names:
            feeds["token_type_ids"] = np.zeros_like(ids, dtype=np.int64)
        _ = e5_sess.run(None, feeds)[0]

    for i in range(sample_n):
        t0 = time.perf_counter()
        enc = tok.encode(texts[i])
        ids = np.array([enc.ids], dtype=np.int64)
        mask = np.array([enc.attention_mask], dtype=np.int64)
        feeds = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in input_names:
            feeds["token_type_ids"] = np.zeros_like(ids, dtype=np.int64)
        tok_embs = e5_sess.run(None, feeds)[0]
        mask_exp = np.expand_dims(mask, -1).astype(np.float32)
        pooled = (tok_embs * mask_exp).sum(axis=1) / np.clip(mask_exp.sum(axis=1), 1e-9, None)
        emb = (pooled / np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-12, None)).astype(np.float32)
        _ = head_sess.run(None, {"emb": emb, "screen": screens[i : i + 1].astype(np.float32)})
        times_ms.append((time.perf_counter() - t0) * 1000.0)

    arr = np.array(times_ms)
    return {
        "p50_ms": round(float(np.percentile(arr, 50)), 2),
        "p95_ms": round(float(np.percentile(arr, 95)), 2),
        "mean_ms": round(float(np.mean(arr)), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Train & Benchmark Quanta Router ONNX (Pha 2 + Pha 3 INT8)")
    parser.add_argument("--epochs", type=int, default=14, help="Pha 3 fine-tune epochs on GPU")
    parser.add_argument("--batch-size", type=int, default=24, help="Pha 3 GPU batch size")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--export-only", type=str, default="", help="Internal isolated subprocess export from HF dir")
    parser.add_argument("--export-fp32-only", type=str, default="", help="Step A: export FP32 ONNX only")
    parser.add_argument("--quantize-only", action="store_true", help="Step B: quantize existing FP32 ONNX only")
    parser.add_argument("--finalize-from-saved", action="store_true", help="Quantize saved _tmp_best_e5/_tmp fp32 and finish eval")
    args = parser.parse_args()

    if args.export_fp32_only:
        out_path = export_and_quantize_e5(Path(args.export_fp32_only), OUTPUT_DIR, export_fp32_only=True)
        print(f"[RouterTrainer] Isolated FP32 ONNX exported: {out_path}", flush=True)
        return
    if args.quantize_only:
        out_path = export_and_quantize_e5(OUTPUT_DIR, OUTPUT_DIR, quantize_only=True)
        print(f"[RouterTrainer] Isolated ONNX INT8 quantized: {out_path}", flush=True)
        return
    if args.export_only:
        subprocess.run([sys.executable, "-u", __file__, "--export-fp32-only", args.export_only], check=True)
        subprocess.run([sys.executable, "-u", __file__, "--quantize-only"], check=True)
        return

    set_seed(args.seed)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"[RouterTrainer] Device: {device} | CUDA: {torch.cuda.get_device_name(0) if device.type == 'cuda' else 'CPU'}")

    train_all = load_jsonl(DATASET_DIR / "train_gold.jsonl")
    holdout_rows = load_jsonl(DATASET_DIR / "holdout_test.jsonl")
    print(f"[RouterTrainer] Loaded train_gold={len(train_all)}, holdout_test={len(holdout_rows)}")

    # Stratified split of train_gold -> train_fit (90%) + val_dev (10%) prioritizing rarest tool/domain
    from collections import Counter as _Counter
    _t_freq = _Counter(t for r in train_all for t in (r.get("tools") or []))
    _d_freq = _Counter(d for r in train_all for d in (r.get("domains") or ["general"]))
    strat_key: List[str] = []
    for r in train_all:
        ts = [t for t in (r.get("tools") or []) if t in TOOL_TO_IDX]
        if ts:
            rarest_t = min(ts, key=lambda x: (_t_freq.get(x, 999999), x))
            strat_key.append(f"{r['mode']}__t:{rarest_t}")
        else:
            ds = [d for d in (r.get("domains") or []) if d in DOMAIN_TO_IDX] or ["general"]
            rarest_d = min(ds, key=lambda x: (_d_freq.get(x, 999999), x))
            strat_key.append(f"{r['mode']}__d:{rarest_d}")
    _sk_freq = _Counter(strat_key)
    strat_key = [k if _sk_freq[k] >= 2 else str(train_all[idx]["mode"]) for idx, k in enumerate(strat_key)]
    splitter = StratifiedShuffleSplit(n_splits=1, test_size=0.10, random_state=args.seed)
    fit_idx, dev_idx = next(splitter.split(train_all, strat_key))
    fit_rows = [train_all[i] for i in fit_idx]
    dev_rows = [train_all[i] for i in dev_idx]

    fit_lbl = build_label_arrays(fit_rows)
    dev_lbl = build_label_arrays(dev_rows)
    hold_lbl = build_label_arrays(holdout_rows)

    fit_texts = [format_query_text(r) for r in fit_rows]
    dev_texts = [format_query_text(r) for r in dev_rows]
    hold_texts = [format_query_text(r) for r in holdout_rows]

    tokenizer = AutoTokenizer.from_pretrained("intfloat/multilingual-e5-small", local_files_only=True)
    base_e5 = AutoModel.from_pretrained("intfloat/multilingual-e5-small", local_files_only=True).to(device)

    # Save tokenizer.json cleanly to model dir
    from huggingface_hub import hf_hub_download
    tok_cache = Path(hf_hub_download("intfloat/multilingual-e5-small", "tokenizer.json", local_files_only=True))
    shutil.copy2(tok_cache, OUTPUT_DIR / "tokenizer.json")

    # 1. BASELINE EVAL ON HOLDOUT
    print(f"\n=== STEP 1: BASELINE EVAL ON HOLDOUT ({len(holdout_rows)}) ===", flush=True)
    baseline_metrics = run_baseline_eval(holdout_rows, hold_lbl, base_e5, tokenizer, device)
    print(json.dumps(baseline_metrics, ensure_ascii=False, indent=2), flush=True)

    # 2. PHA 2: FROZEN E5 + CALIBRATED MLP HEAD ONNX
    print("\n=== STEP 2: PHASE 2 (FROZEN E5 + MLP HEAD ONNX) ===", flush=True)
    fit_embs_p2 = encode_texts_pytorch(base_e5, tokenizer, fit_texts, device)
    dev_embs_p2 = encode_texts_pytorch(base_e5, tokenizer, dev_texts, device)
    hold_embs_p2 = encode_texts_pytorch(base_e5, tokenizer, hold_texts, device)

    head_p2_path = OUTPUT_DIR / "quanta_router_head_v2.onnx"
    if not (args.finalize_from_saved and head_p2_path.exists()):
        head_p2 = train_head_only(fit_embs_p2, fit_lbl, dev_embs_p2, dev_lbl, device=device, epochs=50)
        export_head_onnx(head_p2, head_p2_path)
    else:
        head_p2 = None

    sess_p2 = ort.InferenceSession(str(head_p2_path), providers=["CPUExecutionProvider"])
    dm_p, dd_p, dt_p = run_onnx_head(sess_p2, dev_embs_p2, dev_lbl["screen"])
    th_p2 = tune_thresholds_on_dev(dev_rows, dev_lbl, dm_p, dd_p, dt_p)
    hm_p, hd_p, ht_p = run_onnx_head(sess_p2, hold_embs_p2, hold_lbl["screen"])
    pm2, pd2, pt2 = decode_predictions(hm_p, hd_p, ht_p, **th_p2)
    phase2_metrics = compute_metrics(holdout_rows, hold_lbl, pm2, pd2, pt2, tag="phase2_frozen_e5_head")
    phase2_metrics["thresholds"] = th_p2
    print(json.dumps(phase2_metrics, ensure_ascii=False, indent=2), flush=True)

    # Free base_e5 before Phase 3 so VRAM + CPU RAM stay clean
    del base_e5, sess_p2
    gc.collect()
    if device.type == "cuda":
        torch.cuda.empty_cache()

    tmp_best_dir = OUTPUT_DIR / "_tmp_best_e5"
    tmp_head_pt = OUTPUT_DIR / "_tmp_best_head.pt"
    train_secs = 0.0

    if args.finalize_from_saved:
        print("\n=== STEP 3: FINALIZE SAVED PHASE 3 CHECKPOINT -> INT8 ONNX ===", flush=True)
        fp32_cached = OUTPUT_DIR / "_tmp_quanta_router_e5_fp32.onnx"
        int8_path = OUTPUT_DIR / "quanta_router_e5_int8.onnx"
        if fp32_cached.exists() and fp32_cached.stat().st_size > 100_000_000:
            subprocess.run([sys.executable, "-u", __file__, "--quantize-only"], check=True)
        elif int8_path.exists() and tmp_best_dir.exists() and int8_path.stat().st_mtime >= tmp_best_dir.stat().st_mtime:
            print(f"[RouterTrainer] Using freshly quantized INT8 ONNX: {int8_path}", flush=True)
        else:
            subprocess.run([sys.executable, "-u", __file__, "--export-only", str(tmp_best_dir)], check=True)
        if tmp_best_dir.exists():
            shutil.rmtree(tmp_best_dir)
        if tmp_head_pt.exists():
            tmp_head_pt.unlink()
    else:
        # 3. PHA 3: JOINT FINE-TUNING E5 + HEAD ON GTX 1050 TI CUDA
        print("\n=== STEP 3: PHASE 3 (GPU FINE-TUNE E5 + CONTRASTIVE + INT8 ONNX) ===", flush=True)
        ft_e5 = AutoModel.from_pretrained("intfloat/multilingual-e5-small", local_files_only=True).to(device)
        ft_head = RouterMLPHead(dropout=0.16).to(device)
        if head_p2 is not None:
            ft_head.load_state_dict(head_p2.state_dict())
            del head_p2

        joint_ds = JointTextDataset(fit_texts, fit_lbl["screen"], fit_lbl["mode"], fit_lbl["domain"], fit_lbl["tool"])

        def collate_fn(batch: List[Dict[str, Any]]) -> Dict[str, Any]:
            texts = [b["text"] for b in batch]
            enc = tokenizer(texts, padding=True, truncation=True, max_length=128, return_tensors="pt")
            return {
                "input_ids": enc["input_ids"],
                "attention_mask": enc["attention_mask"],
                "screen": torch.tensor(np.stack([b["screen"] for b in batch]), dtype=torch.float32),
                "mode": torch.tensor([b["mode"] for b in batch], dtype=torch.long),
                "domain": torch.tensor(np.stack([b["domain"] for b in batch]), dtype=torch.float32),
                "tool": torch.tensor(np.stack([b["tool"] for b in batch]), dtype=torch.float32),
            }

        pos_counts = np.clip(fit_lbl["tool"].sum(axis=0), 1.0, None)
        neg_counts = len(fit_lbl["tool"]) - pos_counts
        tool_pos_weight = torch.tensor(np.clip(neg_counts / pos_counts, 1.6, 8.0), dtype=torch.float32, device=device)
        dom_pos = np.clip(fit_lbl["domain"].sum(axis=0), 1.0, None)
        dom_pos_weight = torch.tensor(np.clip((len(fit_lbl["domain"]) - dom_pos) / dom_pos, 1.0, 4.0), dtype=torch.float32, device=device)

        # Gentle sqrt inverse-frequency sampler on fit_rows (capped 1.65x to keep mode boundary balanced!)
        median_t = float(np.median(pos_counts)) if len(pos_counts) else 150.0
        sample_weights: List[float] = []
        for idx_r in range(len(fit_rows)):
            active_t = np.where(fit_lbl["tool"][idx_r] > 0.5)[0]
            if len(active_t) > 0:
                min_cnt = float(np.min(pos_counts[active_t]))
                w = float(np.clip(np.sqrt(median_t / max(1.0, min_cnt)), 1.0, 1.65))
            else:
                w = 1.0
            sample_weights.append(w)
        sampler = torch.utils.data.WeightedRandomSampler(
            torch.DoubleTensor(sample_weights), num_samples=len(fit_rows), replacement=True
        )
        train_loader = DataLoader(joint_ds, batch_size=args.batch_size, sampler=sampler, collate_fn=collate_fn)
        total_steps = max(1, len(train_loader) * args.epochs)

        mode_weights = torch.tensor([1.10, 1.05, 1.40], dtype=torch.float32, device=device)
        ce_loss = nn.CrossEntropyLoss(weight=mode_weights, label_smoothing=0.02)
        dom_bce = nn.BCEWithLogitsLoss(pos_weight=dom_pos_weight)
        tool_bce = nn.BCEWithLogitsLoss(pos_weight=tool_pos_weight)

        optimizer = torch.optim.AdamW(
            [
                {"params": ft_e5.parameters(), "lr": 4.5e-5, "weight_decay": 0.02},
                {"params": ft_head.parameters(), "lr": 6.5e-4, "weight_decay": 2e-4},
            ]
        )
        scheduler = get_cosine_schedule_with_warmup(optimizer, num_warmup_steps=max(1, int(0.08 * total_steps)), num_training_steps=total_steps)
        use_amp = device.type == "cuda"
        scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

        if tmp_best_dir.exists():
            shutil.rmtree(tmp_best_dir)
        tmp_best_dir.mkdir(parents=True, exist_ok=True)

        best_dev_score = -1.0

        t_train_start = time.perf_counter()
        for ep in range(1, args.epochs + 1):
            ft_e5.train()
            ft_head.train()
            ep_loss = 0.0
            for batch in train_loader:
                input_ids = batch["input_ids"].to(device)
                attention_mask = batch["attention_mask"].to(device)
                b_scr = batch["screen"].to(device)
                b_m = batch["mode"].to(device)
                b_d = batch["domain"].to(device)
                b_t = batch["tool"].to(device)

                keep = (torch.rand(len(b_scr), 1, device=device) > 0.40).float()
                b_scr_drop = b_scr * keep

                optimizer.zero_grad(set_to_none=True)
                with torch.amp.autocast("cuda", enabled=use_amp):
                    out = ft_e5(input_ids=input_ids, attention_mask=attention_mask)
                    mask = attention_mask.unsqueeze(-1).float()
                    pooled = (out.last_hidden_state * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)
                    emb = F.normalize(pooled.float(), p=2, dim=1)

                    m_l, d_l, t_l = ft_head(emb, b_scr_drop)
                    loss_cls = 2.25 * ce_loss(m_l, b_m) + 1.40 * dom_bce(d_l, b_d) + 1.55 * tool_bce(t_l, b_t)
                    loss_con = supervised_contrastive_loss(emb, b_m, b_d, b_t, temp=0.08)
                    loss = loss_cls + 0.35 * loss_con

                scaler.scale(loss).backward()
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(list(ft_e5.parameters()) + list(ft_head.parameters()), 1.5)
                scaler.step(optimizer)
                scaler.update()
                scheduler.step()
                ep_loss += float(loss.item())

            dev_embs_ep = encode_texts_pytorch(ft_e5, tokenizer, dev_texts, device)
            ft_head.eval()
            with torch.no_grad():
                dmp, ddp, dtp = ft_head(
                    torch.from_numpy(dev_embs_ep).float().to(device),
                    torch.from_numpy(dev_lbl["screen"]).float().to(device),
                    return_probs=True,
                )
                dmp_np, ddp_np, dtp_np = dmp.cpu().numpy(), ddp.cpu().numpy(), dtp.cpu().numpy()
            pm_d, pd_d, pt_d = decode_predictions(dmp_np, ddp_np, dtp_np, action_floor=0.45, dom_thresh=0.45, tool_thresh=0.22)
            m_dev = compute_metrics(dev_rows, dev_lbl, pm_d, pd_d, pt_d, tag=f"ep{ep}_dev")
            dev_score = (
                0.42 * m_dev["mode_acc"]
                + 0.28 * m_dev["domain_macro_f1"]
                + 0.20 * m_dev["tool_micro_recall"]
                + 0.10 * m_dev["tool_micro_f1"]
                - 0.50 * m_dev["action_misclassified_rate"]
            )
            print(
                f"[Epoch {ep}/{args.epochs}] loss={ep_loss/len(train_loader):.4f} | "
                f"dev_mode={m_dev['mode_acc']:.4f} dev_domF1={m_dev['domain_macro_f1']:.4f} "
                f"dev_toolRec={m_dev['tool_micro_recall']:.4f} dev_actMiss={m_dev['action_misclassified_rate']:.4f}",
                flush=True,
            )
            if dev_score > best_dev_score:
                best_dev_score = dev_score
                ft_e5.save_pretrained(str(tmp_best_dir))
                torch.save(ft_head.state_dict(), str(tmp_head_pt))

        train_secs = round(time.perf_counter() - t_train_start, 2)
        print(f"[RouterTrainer] Fine-tuning completed in {train_secs}s (best dev composite={best_dev_score:.4f})", flush=True)

        del ft_e5, ft_head, optimizer, scheduler, scaler, train_loader, joint_ds
        gc.collect()
        if device.type == "cuda":
            torch.cuda.empty_cache()

        print("[RouterTrainer] Exporting fine-tuned E5 ONNX + INT8 Dynamic Quantization (isolated subprocess)...", flush=True)
        subprocess.run([sys.executable, "-u", __file__, "--export-only", str(tmp_best_dir)], check=True)
        int8_path = OUTPUT_DIR / "quanta_router_e5_int8.onnx"
        if tmp_best_dir.exists():
            shutil.rmtree(tmp_best_dir)

    # Load INT8 ONNX session on CPU (exact production runtime!)
    so = ort.SessionOptions()
    so.log_severity_level = 3
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.intra_op_num_threads = 3
    so.inter_op_num_threads = 1
    e5_int8_sess = ort.InferenceSession(str(int8_path), providers=["CPUExecutionProvider"], sess_options=so)

    tok_fast = Tokenizer.from_file(str(OUTPUT_DIR / "tokenizer.json"))
    tok_fast.enable_truncation(max_length=128)
    tok_fast.enable_padding()

    # Re-extract exact INT8 ONNX embeddings & recalibrate final head against INT8 drift (warm-starting Phase 3 head)!
    print("[RouterTrainer] Extracting INT8 ONNX embeddings & recalibrating Head ONNX (warm-start)...")
    fit_embs_int8, _ = encode_texts_onnx_cpu(e5_int8_sess, tok_fast, fit_texts, batch_size=32)
    dev_embs_int8, _ = encode_texts_onnx_cpu(e5_int8_sess, tok_fast, dev_texts, batch_size=32)
    hold_embs_int8, _ = encode_texts_onnx_cpu(e5_int8_sess, tok_fast, hold_texts, batch_size=32)

    warm_head_state = torch.load(str(tmp_head_pt), map_location="cpu", weights_only=True) if tmp_head_pt.exists() else None
    if tmp_head_pt.exists():
        tmp_head_pt.unlink()
    final_head = train_head_only(
        fit_embs_int8,
        fit_lbl,
        dev_embs_int8,
        dev_lbl,
        device=device,
        epochs=45,
        lr=5.0e-4 if warm_head_state is not None else 1.2e-3,
        screen_dropout=0.35,
        init_state=warm_head_state,
    )
    temps_p3 = fit_temperature_scaling(final_head, dev_embs_int8, dev_lbl, device)
    print(f"[RouterTrainer] Val-Dev Temperature Scaling: {temps_p3}", flush=True)
    final_head_path = OUTPUT_DIR / "quanta_router_head.onnx"
    export_head_onnx(final_head, final_head_path, temps=temps_p3)

    final_head_sess = ort.InferenceSession(str(final_head_path), providers=["CPUExecutionProvider"])
    dm3, dd3, dt3 = run_onnx_head(final_head_sess, dev_embs_int8, dev_lbl["screen"])
    th_p3 = tune_thresholds_on_dev(dev_rows, dev_lbl, dm3, dd3, dt3)

    hm3, hd3, ht3 = run_onnx_head(final_head_sess, hold_embs_int8, hold_lbl["screen"])
    pm3, pd3, pt3 = decode_predictions(hm3, hd3, ht3, **th_p3)
    phase3_metrics = compute_metrics(holdout_rows, hold_lbl, pm3, pd3, pt3, tag="phase3_finetuned_e5_int8_head")
    phase3_metrics["thresholds"] = th_p3
    # Compare 3-head mode filtering vs pure 1-head tool threshold ablation
    pt_single = (ht3 >= th_p3["tool_thresh"]).astype(int)
    non_empty_h = np.sum(hold_lbl["tool"], axis=1) > 0
    single_rec = float(recall_score(hold_lbl["tool"][non_empty_h].astype(int), pt_single[non_empty_h], average="micro", zero_division=0))
    single_avg_t = float(np.mean(np.sum(pt_single, axis=1)))
    three_avg_t = float(np.mean(np.sum(pt3, axis=1)))
    phase3_metrics["ablation_single_head_tool_only"] = {
        "single_head_micro_recall_non_casual": round(single_rec, 4),
        "single_head_avg_tools_all_rows": round(single_avg_t, 2),
        "three_head_avg_tools_all_rows": round(three_avg_t, 2),
    }

    latency_cpu = benchmark_single_query_latency(e5_int8_sess, final_head_sess, tok_fast, hold_texts, hold_lbl["screen"])
    phase3_metrics["cpu_latency_single_query"] = latency_cpu

    print(f"\n=== STEP 4: PHASE 3 INT8 ONNX HOLDOUT BENCHMARK ({len(holdout_rows)}) ===")
    print(json.dumps(phase3_metrics, ensure_ascii=False, indent=2))

    # Inspect holdout errors cleanly
    misses: List[Dict[str, Any]] = []
    for i, r in enumerate(holdout_rows):
        gold_m = MODES[int(hold_lbl["mode"][i])]
        pred_m_s = MODES[int(pm3[i])]
        gold_tools = set(r.get("tools") or [])
        pred_tools_s = {TOOLS[j] for j in range(len(TOOLS)) if pt3[i, j] == 1}
        missing_tools = sorted(gold_tools - pred_tools_s)
        if gold_m != pred_m_s or missing_tools:
            misses.append(
                {
                    "query": r["query"],
                    "screen": r.get("currentScreen"),
                    "gold_mode": gold_m,
                    "pred_mode": pred_m_s,
                    "missing_tools": missing_tools,
                    "pred_tools": sorted(pred_tools_s),
                }
            )
    print(f"\n[Holdout Diagnostic] Mode errors or Missing Gold Tools count: {len(misses)} / {len(holdout_rows)}")
    for item in misses[:15]:
        print("  MISS:", json.dumps(item, ensure_ascii=False))

    clean_holdout_metrics: Optional[Dict[str, Any]] = None
    clean_holdout_path = DATASET_DIR / "holdout_test.v33_clean.jsonl"
    if clean_holdout_path.is_file():
        clean_rows = load_jsonl(clean_holdout_path)
        clean_lbl = build_label_arrays(clean_rows)
        clean_texts = [format_query_text(r) for r in clean_rows]
        clean_embs, _ = encode_texts_onnx_cpu(e5_int8_sess, tok_fast, clean_texts, batch_size=32)
        cm3, cd3, ct3 = run_onnx_head(final_head_sess, clean_embs, clean_lbl["screen"])
        pc_m, pc_d, pc_t = decode_predictions(cm3, cd3, ct3, **th_p3)
        clean_holdout_metrics = compute_metrics(clean_rows, clean_lbl, pc_m, pc_d, pc_t, tag="phase3_v33_clean_holdout")
        print(f"\n=== STEP 4B: PHASE 3 CLEAN HOLDOUT ({len(clean_rows)}) ===")
        print(json.dumps(clean_holdout_metrics, ensure_ascii=False, indent=2))

    unseen_wild_metrics: Optional[Dict[str, Any]] = None
    unseen_wild_path = DATASET_DIR / "unseen_wild_eval.jsonl"
    if unseen_wild_path.is_file():
        wild_rows = load_jsonl(unseen_wild_path)
        wild_lbl = build_label_arrays(wild_rows)
        wild_texts = [format_query_text(r) for r in wild_rows]
        wild_embs, _ = encode_texts_onnx_cpu(e5_int8_sess, tok_fast, wild_texts, batch_size=32)
        wm3, wd3, wt3 = run_onnx_head(final_head_sess, wild_embs, wild_lbl["screen"])
        pw_m, pw_d, pw_t = decode_predictions(wm3, wd3, wt3, **th_p3)
        unseen_wild_metrics = compute_metrics(wild_rows, wild_lbl, pw_m, pw_d, pw_t, tag="phase3_unseen_wild_eval")
        print(f"\n=== STEP 4C: PHASE 3 UNSEEN WILD EVAL (READ-ONLY, {len(wild_rows)}) ===")
        print(json.dumps(unseen_wild_metrics, ensure_ascii=False, indent=2))

    router_config = {
        "version": "v3.4-onnx-router-int8",
        "max_length": 128,
        "modes": MODES,
        "domains": DOMAINS,
        "tools": TOOLS,
        "screens": SCREENS,
        "screen_scale": 0.55,
        "temperature_scaling": temps_p3,
        "thresholds": th_p3,
        "artifacts": {
            "e5_int8": "quanta_router_e5_int8.onnx",
            "head_v3": "quanta_router_head.onnx",
            "tokenizer": "tokenizer.json",
        },
        "dataset_counts": {
            "train_fit": len(fit_rows),
            "val_dev": len(dev_rows),
            "holdout_test": len(holdout_rows),
            "total_gold": len(train_all) + len(holdout_rows),
        },
        "benchmarks_holdout": {
            "baseline": baseline_metrics,
            "phase2": phase2_metrics,
            "phase3": phase3_metrics,
            **({"phase3_clean_holdout": clean_holdout_metrics} if clean_holdout_metrics else {}),
            **({"phase3_unseen_wild_eval": unseen_wild_metrics} if unseen_wild_metrics else {}),
        },
        "train_seconds_gpu": train_secs,
    }
    with open(OUTPUT_DIR / "router_config.json", "w", encoding="utf-8") as f:
        json.dump(router_config, f, ensure_ascii=False, indent=2)

    print(f"\n[RouterTrainer] Saved artifacts to {OUTPUT_DIR}")
    for p in sorted(OUTPUT_DIR.iterdir()):
        print(f"  - {p.name}: {p.stat().st_size / (1024*1024):.2f} MB")


if __name__ == "__main__":
    main()
