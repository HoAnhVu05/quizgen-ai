# -*- coding: utf-8 -*-
"""Đợt 10 — Benchmark độc lập Quanta ONNX INT8 Router (holdout 710 + unseen 300 + 5 lát cắt + 4 tầng + nén schema)."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from sklearn.metrics import f1_score, recall_score

ROOT_DIR = Path(__file__).resolve().parent.parent
RAG_DIR, AI_DIR = ROOT_DIR / "services" / "rag-service", ROOT_DIR / "services" / "ai-service"
DATASET_DIR = AI_DIR / "datasets" / "quanta_router"
for p in (str(RAG_DIR), str(AI_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

DOMAINS = ["docs_generate", "review_bank_export", "qgroup", "forum", "study_groups", "billing_support", "general"]
TIERS = ("tier_0_casual", "tier_1_focused", "tier_2_multi_domain", "tier_3_full_23")
SLICE_RANGES = (("1_single_dom", 1, 60), ("2_multi_dom", 61, 130), ("3_short_cas", 131, 200), ("4_boundary", 201, 270), ("5_wild_noise", 271, 300))


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _slice_of_wild_row(row: Dict[str, Any]) -> str:
    m = re.search(r"(\d+)$", str(row.get("id") or ""))
    if m:
        num = int(m.group(1))
        for name, lo, hi in SLICE_RANGES:
            if lo <= num <= hi:
                return name
    return "unknown"


def _parse_history_arg(hist_snippet: str) -> Optional[List[Dict[str, str]]]:
    s = str(hist_snippet or "").strip()
    if not s:
        return None
    parts = re.split(r"\s*\|\s*Quanta:\s*", s, maxsplit=1, flags=re.IGNORECASE)
    out: List[Dict[str, str]] = []
    if parts[0].strip():
        out.append({"role": "user", "content": parts[0].strip()})
    if len(parts) == 2 and parts[1].strip():
        out.append({"role": "assistant", "content": parts[1].strip()})
    return out or None


def _compute_slice_metrics(
    rows: List[Dict[str, Any]],
    preds: List[Dict[str, Any]],
    latencies: Optional[List[float]] = None,
    esc_stats: Optional[List[Tuple[str, List[str]]]] = None,
) -> Dict[str, Any]:
    n = len(rows)
    if n == 0:
        return {"count": 0}
    mode_ok = action_total = action_miss = dom_full_ok = dom_exact_ok = tool_full_ok = non_cas_n = tool_sum = 0
    y_dom_all: List[List[int]] = []
    p_dom_all: List[List[int]] = []
    y_tool_flat: List[int] = []
    p_tool_flat: List[int] = []
    tool_universe = sorted({t for r in rows for t in (r.get("tools") or [])} | {t for pr in preds for t in (pr.get("predictedTools") or [])})

    for r, pr in zip(rows, preds):
        gm, pm = str(r.get("mode") or ""), str(pr.get("mode") or "")
        mode_ok += int(gm == pm)
        if gm == "action_command":
            action_total += 1
            action_miss += int(pm != "action_command")
        g_doms, p_doms = set(r.get("domains") or []), set(pr.get("domains") or [])
        dom_full_ok += int(g_doms.issubset(p_doms))
        dom_exact_ok += int(g_doms == p_doms)
        y_dom_all.append([1 if d in g_doms else 0 for d in DOMAINS])
        p_dom_all.append([1 if d in p_doms else 0 for d in DOMAINS])
        g_tools, p_tools = set(r.get("tools") or []), set(pr.get("predictedTools") or [])
        if gm != "casual" or g_tools:
            non_cas_n += 1
            tool_sum += len(p_tools)
            tool_full_ok += int(g_tools.issubset(p_tools))
            if tool_universe:
                y_tool_flat.extend(1 if t in g_tools else 0 for t in tool_universe)
                p_tool_flat.extend(1 if t in p_tools else 0 for t in tool_universe)

    out: Dict[str, Any] = {
        "count": n,
        "mode_acc": round(mode_ok / n, 4),
        "action_misclassified_rate": round(action_miss / action_total, 4) if action_total else 0.0,
        "domain_macro_f1": round(float(f1_score(np.array(y_dom_all), np.array(p_dom_all), average="macro", zero_division=0)), 4),
        "domain_full_recall": round(dom_full_ok / n, 4),
        "domain_exact": round(dom_exact_ok / n, 4),
        "tool_micro_recall": round(float(recall_score(y_tool_flat, p_tool_flat, zero_division=0)), 4) if y_tool_flat else 1.0,
        "tool_micro_f1": round(float(f1_score(y_tool_flat, p_tool_flat, zero_division=0)), 4) if y_tool_flat else 1.0,
        "tool_full_recall": round(tool_full_ok / non_cas_n, 4) if non_cas_n else 1.0,
        "avg_tools": round(tool_sum / non_cas_n, 2) if non_cas_n else 0.0,
    }
    if latencies:
        arr = np.array(latencies, dtype=np.float64)
        out.update({"p50_ms": round(float(np.percentile(arr, 50)), 2), "p95_ms": round(float(np.percentile(arr, 95)), 2), "mean_ms": round(float(np.mean(arr)), 2)})
    if esc_stats:
        tier_cnt = Counter(tier for tier, _ in esc_stats)
        all_t_sum = sum(len(tsel) for _, tsel in esc_stats)
        esc_full_ok = esc_non_cas = 0
        ey_flat: List[int] = []
        ep_flat: List[int] = []
        for r, (_tier, tsel) in zip(rows, esc_stats):
            g_tools, s_tools = set(r.get("tools") or []), set(tsel)
            if str(r.get("mode") or "") != "casual" or g_tools:
                esc_non_cas += 1
                esc_full_ok += int(g_tools.issubset(s_tools))
                if tool_universe:
                    ey_flat.extend(1 if t in g_tools else 0 for t in tool_universe)
                    ep_flat.extend(1 if t in s_tools else 0 for t in tool_universe)
        out["escalation"] = {
            "tier_counts": {k: int(tier_cnt.get(k, 0)) for k in TIERS},
            "tier_pct": {k: round(tier_cnt.get(k, 0) / n, 4) for k in TIERS},
            "avg_selected_tools_all": round(all_t_sum / n, 2),
            "post_esc_tool_full_recall": round(esc_full_ok / esc_non_cas, 4) if esc_non_cas else 1.0,
            "post_esc_tool_micro_recall": round(float(recall_score(ey_flat, ep_flat, zero_division=0)), 4) if ey_flat else 1.0,
        }
    return out


def _eval_with_escalation(rows: List[Dict[str, Any]], preds: List[Dict[str, Any]]) -> List[Tuple[str, List[str]]]:
    from src.quanta_v3.tools_catalog import select_planner_tools

    stats: List[Tuple[str, List[str]]] = []
    for r, pr in zip(rows, preds):
        ri = {
            "domains": list(pr.get("domains") or []), "route_mode": "onnx_router_int8",
            "mode": str(pr.get("mode") or ""), "mode_probs": dict(pr.get("modeProbs") or {}),
            "domain_probs": dict(pr.get("domainProbs") or {}), "tool_probs": dict(pr.get("toolProbs") or {}),
            "predicted_tools": list(pr.get("predictedTools") or []), "router_version": str(pr.get("version") or ""),
        }
        sel = select_planner_tools(
            domains=ri["domains"], current_screen=str(r.get("currentScreen") or "dashboard"),
            message=str(r.get("query") or ""), route_mode="onnx_router_int8",
            predicted_tools=ri["predicted_tools"], user_role="lecturer", route_info=ri,
        )
        stats.append((str(ri.get("escalationTier") or ""), sorted(sel.keys())))
    return stats


def _measure_tools_schema() -> Dict[str, Any]:
    from src.quanta_v3.tools_catalog import get_v3_tool_declarations

    decls = [d.model_dump(exclude_none=True) for d in get_v3_tool_declarations().function_declarations]
    raw = json.dumps(decls, ensure_ascii=False)
    per_tool = sorted(((d["name"], len(json.dumps(d, ensure_ascii=False))) for d in decls), key=lambda kv: -kv[1])
    return {"tool_count": len(decls), "total_chars": len(raw), "est_tokens": round(len(raw) / 3.5), "per_tool_chars": dict(per_tool)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--out", default=str(ROOT_DIR / "docs" / "quanta_evolution" / "dot10_router_benchmark.json"))
    ap.add_argument("--with-escalation", action="store_true")
    ap.add_argument("--measure-tools-schema", action="store_true")
    ap.add_argument("--schema-key", default="before_compression")
    args = ap.parse_args()

    model_dir = Path(args.model_dir).resolve()
    os.environ["QUANTA_ROUTER_MODEL_DIR"] = str(model_dir)
    from src.quanta_router_engine import QuantaRouterEngine

    eng = QuantaRouterEngine()
    assert eng._ensure_loaded(), f"Failed to load ONNX router from {model_dir}"
    e5_path = model_dir / "quanta_router_e5_int8.onnx"
    e5_mb = round(e5_path.stat().st_size / (1024 * 1024), 2) if e5_path.is_file() else 0.0
    for _ in range(3):
        eng.predict_route("Chào Quanta", current_screen="dashboard")

    hold_rows, wild_rows = _load_jsonl(DATASET_DIR / "holdout_test.jsonl"), _load_jsonl(DATASET_DIR / "unseen_wild_eval.jsonl")

    def run_set(rows: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[float]]:
        preds = [eng.predict_route(str(r.get("query") or ""), str(r.get("currentScreen") or "dashboard"), _parse_history_arg(str(r.get("historySnippet") or ""))) for r in rows]
        return preds, [float(p.get("latencyMs") or 0.0) for p in preds]

    h_preds, h_lats = run_set(hold_rows)
    w_preds, w_lats = run_set(wild_rows)
    h_esc = _eval_with_escalation(hold_rows, h_preds) if args.with_escalation else None
    w_esc = _eval_with_escalation(wild_rows, w_preds) if args.with_escalation else None
    slices = {
        sn: _compute_slice_metrics([wild_rows[i] for i in idx], [w_preds[i] for i in idx], [w_lats[i] for i in idx], [w_esc[i] for i in idx] if w_esc else None)
        for sn, _, _ in SLICE_RANGES for idx in [[i for i, r in enumerate(wild_rows) if _slice_of_wild_row(r) == sn]]
    }
    entry = {
        "model_dir": str(model_dir), "version": eng._config.get("version"), "e5_int8_mb": e5_mb,
        "holdout_test": _compute_slice_metrics(hold_rows, h_preds, h_lats, h_esc),
        "unseen_wild_eval": _compute_slice_metrics(wild_rows, w_preds, w_lats, w_esc),
        "unseen_slices": slices,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    full = json.loads(out_path.read_text(encoding="utf-8")) if out_path.is_file() else {}
    full[args.label] = entry
    if args.measure_tools_schema:
        si = _measure_tools_schema()
        full.setdefault("tools_schema_compression", {})[args.schema_key] = si
        print(f"[SCHEMA {args.schema_key}] tools={si['tool_count']} chars={si['total_chars']} est_tokens={si['est_tokens']}")
    out_path.write_text(json.dumps(full, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[BENCH {args.label}] version={entry['version']} e5_mb={e5_mb}")
    print("  HOLDOUT:", json.dumps(entry["holdout_test"], ensure_ascii=False))
    print("  UNSEEN :", json.dumps(entry["unseen_wild_eval"], ensure_ascii=False))
    for k, v in slices.items():
        print(f"    {k}: mode={v['mode_acc']} domFull={v['domain_full_recall']} toolFull={v['tool_full_recall']} avgT={v['avg_tools']}")


if __name__ == "__main__":
    main()
