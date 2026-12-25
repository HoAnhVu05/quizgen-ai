# -*- coding: utf-8 -*-
"""
Layer C — Planning-Only Tool Choice Recorder (`scripts/record_quanta_tool_choice.py`):
- CHỈ chạy bước lập kế hoạch Phase 1 (1 lượt LLM call/run), KHÔNG thực thi tool, KHÔNG chạy Narrator.
- Mỗi câu trong `tests/fixtures/quanta_tool_choice_cases.json` chạy `--runs` lần (mặc định 3 lần),
  giãn nhịp `--delay-sec` (tối thiểu 3.0s) và dùng xoay key sẵn có / `QUANTA_EVAL_ONLY_API_KEY`.
- Báo cáo tỷ lệ đúng (accuracyPct) và tỷ lệ ổn định (stabilityPct) theo từng cặp công cụ.
- Tự động dừng sớm (fail-fast) nếu gặp 3 lỗi hạ tầng Gemini liên tiếp; KHÔNG nuốt lỗi.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import os
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
AI_ROOT = REPO_ROOT / "services" / "ai-service"
for p in (str(REPO_ROOT), str(AI_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

DEFAULT_FIXTURES = REPO_ROOT / "tests" / "fixtures" / "quanta_tool_choice_cases.json"
DEFAULT_OUT = REPO_ROOT / "docs" / "quanta_evolution" / "tool_choice_report.json"

TRANSIENT_TOKENS = (
    "RATE_LIMIT_COOLDOWN",
    "GEMINI_SERVICE_UNAVAILABLE",
    "429",
    "RESOURCE_EXHAUSTED",
    "504",
    "DEADLINE_EXCEEDED",
    "503",
    "502",
    "UNAVAILABLE",
)


def _load_env() -> None:
    env_p = REPO_ROOT / ".env"
    if not env_p.is_file():
        return
    for line in env_p.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _extract_choice_label(tool_name: str, args: Dict[str, Any]) -> Tuple[str, str]:
    act = str(
        args.get("action")
        or args.get("operation")
        or args.get("mode")
        or args.get("reviewAction")
        or args.get("actionType")
        or ""
    ).strip()
    return (f"{tool_name}:{act}" if act else tool_name, tool_name)


def _matches_spec(spec: str, full_label: str, base_tool: str) -> bool:
    if ":" in spec:
        return full_label == spec
    return base_tool == spec or full_label == spec


def _score_run(selected: List[Dict[str, str]], expected: Sequence[str], forbidden: Sequence[str]) -> bool:
    if not selected:
        return False
    for s in selected:
        for fspec in forbidden:
            if _matches_spec(fspec, s["full"], s["tool"]):
                return False
    if not expected:
        return True
    return any(_matches_spec(espec, s["full"], s["tool"]) for s in selected for espec in expected)


def _load_local_onnx_router_engine() -> Any:
    rag_engine_path = REPO_ROOT / "services" / "rag-service" / "src" / "quanta_router_engine.py"
    spec = importlib.util.spec_from_file_location("quanta_router_engine_tc_rec", str(rag_engine_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {rag_engine_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    engine = mod.quanta_router_engine
    stats = engine.get_stats()
    if not stats.get("available"):
        raise RuntimeError(f"ONNX Router artifacts unavailable: {stats}")
    return engine


def _build_planner_call_inputs(case: Dict[str, Any]) -> Tuple[str, List[Any], Dict[str, Any]]:
    from src.copilot_router import route_intent
    from src.quanta_v3.planner_prompt import _build_planner_prompt
    from src.quanta_v3.planner_tool_calling import append_tool_calling_addendum, build_planner_genai_tools

    msg = str(case["message"])
    screen = str(case.get("currentScreen") or "dashboard")
    role = str(case.get("role") or "head_of_department")
    route_info = route_intent(msg, current_screen=screen)
    snapshot = {
        "userId": "usr-tc-eval",
        "userEmail": "tc@uth.edu.vn",
        "role": role,
        "currentScreen": screen,
        "step3QuestionsCount": 0,
        "step4QuestionsCount": 0,
        "documentsSummary": {"count": 2},
        "examsSummary": {"count": 1},
        "quotaSummary": {"exhausted": False},
    }
    sys_prompt = _build_planner_prompt(
        snapshot,
        "",
        [],
        route_info=route_info,
        user_message=msg,
        native_tool_calling=True,
    )
    sys_prompt = append_tool_calling_addendum(sys_prompt)
    tools = build_planner_genai_tools(
        domains=route_info.get("domains"),
        current_screen=screen,
        user_message=msg,
        route_mode=route_info.get("route_mode"),
        predicted_tools=route_info.get("predicted_tools"),
        openapi_bridge=None,
        relevant_openapi=[],
        user_role=role,
    )
    return sys_prompt, tools, route_info


async def _run_recorder(
    fixtures_path: Path,
    out_path: Path,
    runs: int,
    delay_sec: float,
    case_filter: Optional[set],
    max_cases: int,
    use_local_onnx: bool = True,
    dry_run: bool = False,
) -> int:
    _load_env()
    from src import copilot_router

    eff_delay = max(3.0, float(delay_sec))
    cases = json.loads(fixtures_path.read_text(encoding="utf-8"))
    if case_filter:
        cases = [c for c in cases if str(c.get("id") or "").upper() in case_filter]
    if max_cases > 0:
        cases = cases[:max_cases]

    if use_local_onnx:
        engine = _load_local_onnx_router_engine()
        copilot_router.set_local_onnx_router_fn(
            lambda q, scr, hist, att: engine.predict_route(q, current_screen=scr, history=hist, has_attachments=att)
        )
    try:
        route_mode_counts: Counter[str] = Counter()
        if dry_run:
            for case in cases:
                _sp, _tl, ri = _build_planner_call_inputs(case)
                route_mode_counts[str(ri.get("route_mode") or "unknown")] += 1
            print(f"[TC-REC] Dry run OK: {len(cases)} cases, local_onnx={use_local_onnx}, routeModeCounts={dict(route_mode_counts)}", flush=True)
            if use_local_onnx and route_mode_counts.get("onnx_router_int8", 0) != len(cases):
                return 1
            return 0

        from google.genai import types
        from src.generator import QuestionGenerator
        from src.quanta_v3.llm_runtime import _extract_function_calls, _generate_step_with_fallback
        from src.quanta_v3.planner_recovery import normalize_planner_fn_name
        from src.quanta_v3.shared_runtime_store import clear_all_model_cooldowns
        from src.quanta_v3.tools_catalog import _normalize_legacy_name

        try:
            clear_all_model_cooldowns()
        except Exception:
            pass

        gen = QuestionGenerator()
        override_keys = [k.strip() for k in os.getenv("QUANTA_EVAL_ONLY_API_KEY", "").split(",") if k.strip()]
        if override_keys:
            gen._env_path = ""
            gen.api_keys = override_keys
            gen._loaded_keys_snapshot = list(override_keys)
            gen.current_key_idx = 0
            gen.model = None
        if not getattr(gen, "model", None):
            gen._init_model()

        results: List[Dict[str, Any]] = []
        pair_stats: Dict[str, Dict[str, int]] = defaultdict(lambda: {"cases": 0, "accurateCases": 0, "stableCases": 0, "runsTotal": 0, "runsAccurate": 0})
        consecutive_infra = 0
        aborted_reason = ""

        for case in cases:
            cid = str(case["id"])
            pair = str(case["pair"])
            msg = str(case["message"])
            expected = list(case.get("expectedTools") or [])
            forbidden = list(case.get("forbiddenTools") or [])
            sys_prompt, tools, route_info = _build_planner_call_inputs(case)
            r_mode = str(route_info.get("route_mode") or "unknown")
            route_mode_counts[r_mode] += 1
            contents = [types.Content(role="user", parts=[types.Part(text=msg)])]

            run_records: List[Dict[str, Any]] = []
            signatures: List[Tuple[str, ...]] = []
            infra_hit = False

            for r_idx in range(runs):
                try:
                    resp = await asyncio.to_thread(
                        _generate_step_with_fallback,
                        gen,
                        sys_prompt,
                        contents,
                        tools,
                        tool_mode="ANY",
                        token_tally={"prompt": 0, "completion": 0},
                        fast_json=False,
                        model_role="planner",
                    )
                    fcs = _extract_function_calls(resp)
                    selected = []
                    for fc in fcs:
                        norm_n = normalize_planner_fn_name(getattr(fc, "name", ""))
                        if not norm_n:
                            continue
                        canon_t = norm_n if norm_n.startswith("__planner_") else _normalize_legacy_name(norm_n)
                        full_lbl, base_t = _extract_choice_label(canon_t, dict(getattr(fc, "args", None) or {}))
                        selected.append({"full": full_lbl, "tool": base_t})
                    acc = _score_run(selected, expected, forbidden)
                    sig = tuple(sorted(s["full"] for s in selected))
                    signatures.append(sig)
                    run_records.append({"run": r_idx + 1, "selected": [s["full"] for s in selected], "accurate": acc, "error": ""})
                except Exception as exc:
                    err_s = f"{type(exc).__name__}: {exc}"
                    is_infra = any(tok in err_s for tok in TRANSIENT_TOKENS)
                    run_records.append({"run": r_idx + 1, "selected": [], "accurate": False, "error": err_s[:240]})
                    signatures.append((f"ERROR:{type(exc).__name__}",))
                    if is_infra:
                        infra_hit = True
                await asyncio.sleep(eff_delay)

            if all(r["error"] for r in run_records) and infra_hit:
                consecutive_infra += 1
            else:
                consecutive_infra = 0

            case_stable = len(set(signatures)) == 1 and not any(r["error"] for r in run_records)
            case_accurate = all(r["accurate"] for r in run_records)
            ps = pair_stats[pair]
            ps["cases"] += 1
            ps["accurateCases"] += 1 if case_accurate else 0
            ps["stableCases"] += 1 if case_stable else 0
            ps["runsTotal"] += len(run_records)
            ps["runsAccurate"] += sum(1 for r in run_records if r["accurate"])

            status_lbl = "OK" if (case_accurate and case_stable) else ("UNSTABLE" if any(r["accurate"] for r in run_records) else "MISS")
            print(f"[{status_lbl}] {cid} ({pair}, {r_mode}): runs={[r['selected'] for r in run_records]}", flush=True)
            results.append({
                "id": cid,
                "pair": pair,
                "routeMode": r_mode,
                "message": msg,
                "expectedTools": expected,
                "forbiddenTools": forbidden,
                "stable": case_stable,
                "allRunsAccurate": case_accurate,
                "runs": run_records,
            })

            if len(results) % 5 == 0:
                _write_report(out_path, cases, results, pair_stats, runs, eff_delay, aborted_reason, use_local_onnx, dict(route_mode_counts))

            if consecutive_infra >= 3:
                aborted_reason = "CONSECUTIVE_INFRA_GEMINI_ERRORS"
                print("[TC-REC] FAIL-FAST: 3 consecutive infra errors — aborting cleanly.", flush=True)
                break

        report = _write_report(out_path, cases, results, pair_stats, runs, eff_delay, aborted_reason, use_local_onnx, dict(route_mode_counts))
        print(f"\n[TC-REC] Saved {len(results)}/{len(cases)} cases routeModeCounts={dict(route_mode_counts)} -> {out_path}", flush=True)
        print(f"[TC-REC] perPair={json.dumps(report['perPair'], ensure_ascii=False)}", flush=True)
        print(f"[TC-REC] below90Pairs={report['below90Pairs']}", flush=True)
        return 0 if (not aborted_reason and not report["below90Pairs"]) else 1
    finally:
        if use_local_onnx:
            copilot_router.set_local_onnx_router_fn(None)


def _write_report(
    out_path: Path,
    cases: List[Dict[str, Any]],
    results: List[Dict[str, Any]],
    pair_stats: Dict[str, Dict[str, int]],
    runs: int,
    eff_delay: float,
    aborted_reason: str,
    use_local_onnx: bool = True,
    route_mode_counts: Optional[Dict[str, int]] = None,
) -> Dict[str, Any]:
    per_pair: Dict[str, Dict[str, Any]] = {}
    below_90: List[str] = []
    for pair_name, st in sorted(pair_stats.items()):
        acc_pct = round(st["runsAccurate"] / st["runsTotal"] * 100.0, 2) if st["runsTotal"] else 0.0
        stab_pct = round(st["stableCases"] / st["cases"] * 100.0, 2) if st["cases"] else 0.0
        per_pair[pair_name] = {
            **st,
            "accuracyPct": acc_pct,
            "stabilityPct": stab_pct,
        }
        if acc_pct < 90.0 or stab_pct < 90.0:
            below_90.append(pair_name)
    report = {
        "suite": "quanta_tool_choice_recorder",
        "executedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "plannedCases": len(cases),
        "completedCases": len(results),
        "runsPerCase": runs,
        "delaySec": eff_delay,
        "localOnnxRouterEnabled": bool(use_local_onnx),
        "routeModeCounts": dict(route_mode_counts or {}),
        "abortedReason": aborted_reason or None,
        "perPair": per_pair,
        "below90Pairs": below_90,
        "results": results,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fixtures", default=str(DEFAULT_FIXTURES))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--delay-sec", type=float, default=3.0)
    parser.add_argument("--cases", default="")
    parser.add_argument("--max-cases", type=int, default=0)
    parser.add_argument("--no-local-onnx", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    cfilter = {c.strip().upper() for c in args.cases.split(",") if c.strip()} if args.cases else None
    return asyncio.run(_run_recorder(Path(args.fixtures), Path(args.out), args.runs, args.delay_sec, cfilter, args.max_cases, use_local_onnx=not args.no_local_onnx, dry_run=args.dry_run))


if __name__ == "__main__":
    raise SystemExit(main())
