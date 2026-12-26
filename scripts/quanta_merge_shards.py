# -*- coding: utf-8 -*-
"""
Đợt 6B — Merge multiple shard capability_report.json & dom_sweep_report.json files
into the single canonical reports under docs/quanta_evolution/.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

REQUIRED_VERBS = ["navigate", "wait_for", "select_item", "click", "type", "set_value"]


def _prefer_verified_entry(old: Dict[str, Any] | None, new: Dict[str, Any]) -> Dict[str, Any]:
    if not old:
        return new
    old_pass = old.get("status") == "PASS"
    new_pass = new.get("status") == "PASS"
    if old_pass and not new_pass:
        return old
    if new_pass and not old_pass:
        return new
    old_act = str(old.get("action") or "").lower()
    new_act = str(new.get("action") or "").lower()
    # Ưu tiên giữ action tương tác thật thay vì wait_for / observe
    if old_act not in ("", "wait_for", "observe") and new_act in ("", "wait_for", "observe"):
        return old
    if new_act not in ("", "wait_for", "observe") and old_act in ("", "wait_for", "observe"):
        return new
    return new


def merge_capability_reports(
    shard_paths: List[Path],
    out_path: Path,
    *,
    cleanup_ok: bool,
    wall_duration_sec: float | None = None,
) -> Dict[str, Any]:
    cases: List[Dict[str, Any]] = []
    verified: Dict[str, Dict[str, Any]] = {}
    verb_status: Dict[str, str] = {v: "SKIP" for v in REQUIRED_VERBS}
    page_errors: List[str] = []
    http_500s: List[str] = []
    gemini_calls = 0
    total_dur = 0.0
    base_url = "http://localhost:3000"
    shard_meta: List[Dict[str, Any]] = []

    for sp in shard_paths:
        data = json.loads(sp.read_text(encoding="utf-8"))
        base_url = str(data.get("baseUrl") or base_url)
        total_dur += float(data.get("durationSec") or 0.0)
        gemini_calls += int(data.get("geminiCalls") or 0)
        page_errors.extend(list(data.get("pageErrors") or []))
        http_500s.extend(list(data.get("http500s") or []))
        cases.extend(list(data.get("cases") or []))
        shard_meta.append({
            "shard": data.get("shard") or sp.stem,
            "file": sp.name,
            "passed": int((data.get("summary") or {}).get("passed") or 0),
            "failed": int((data.get("summary") or {}).get("failed") or 0),
            "total": int((data.get("summary") or {}).get("total") or 0),
            "durationSec": float(data.get("durationSec") or 0.0),
            "geminiCalls": int(data.get("geminiCalls") or 0),
            "overallStatus": str((data.get("summary") or {}).get("overallStatus") or "FAIL"),
        })
        for eid, rec in (data.get("verifiedElements") or {}).items():
            if isinstance(rec, dict):
                verified[eid] = _prefer_verified_entry(verified.get(eid), rec)
        for v, st in (data.get("verbMatrix") or {}).items():
            if v not in verb_status:
                continue
            if st == "FAIL" or verb_status[v] == "FAIL":
                verb_status[v] = "FAIL"
            elif st == "PASS":
                verb_status[v] = "PASS"

    passed = sum(1 for r in cases if r.get("status") == "PASS")
    failed = sum(1 for r in cases if r.get("status") == "FAIL")
    skipped = sum(1 for r in cases if r.get("status") == "SKIP")
    verbs_ok = all(v == "PASS" for v in verb_status.values())
    all_shards_ok = all(m["overallStatus"] == "PASS" for m in shard_meta)
    overall_ok = (
        failed == 0
        and passed > 0
        and verbs_ok
        and bool(cleanup_ok)
        and not page_errors
        and not http_500s
        and all_shards_ok
    )

    pipeline_count = sum(1 for v in verified.values() if str(v.get("via") or "").startswith("pipeline:"))
    pipeline_be_fe = sum(
        1 for v in verified.values()
        if str(v.get("via") or "").startswith("pipeline:") and v.get("via") != "pipeline:be_guard+fe_treerunner"
    )
    pipeline_guarded = sum(1 for v in verified.values() if v.get("via") == "pipeline:be_guard+fe_treerunner")
    observe_count = sum(1 for v in verified.values() if v.get("action") == "observe")

    merged: Dict[str, Any] = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "runner": "scripts/run_quanta_capability_runner.py --merge-shards",
        "shards": shard_meta,
        "geminiCalls": gemini_calls,
        "baseUrl": base_url,
        "durationSec": round(wall_duration_sec if wall_duration_sec is not None else total_dur, 2),
        "cumulativeShardDurationSec": round(total_dur, 2),
        "summary": {
            "total": len(cases),
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "overallStatus": "PASS" if overall_ok else "FAIL",
        },
        "verbMatrix": verb_status,
        "verifiedElementsCount": len(verified),
        "pipelineVerifiedCount": pipeline_count,
        "pipelineBeFeCount": pipeline_be_fe,
        "pipelineGuardedCount": pipeline_guarded,
        "observeCount": observe_count,
        "verifiedElements": dict(sorted(verified.items())),
        "cleanupOk": bool(cleanup_ok),
        "pageErrors": page_errors,
        "http500s": http_500s,
        "cases": cases,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    return merged


def merge_dom_sweeps(sweep_paths: List[Path], out_path: Path) -> Dict[str, Any]:
    states: List[Dict[str, Any]] = []
    findings: List[Dict[str, Any]] = []
    seen_findings: set[tuple[str, str, str, str]] = set()
    dyn_checks: List[Dict[str, Any]] = []
    seen_dyn: set[tuple[str, str, str]] = set()
    missing_tid = 0
    missing_map = 0
    total_interactive = 0

    for sp in sweep_paths:
        if not sp.exists():
            continue
        data = json.loads(sp.read_text(encoding="utf-8"))
        st_list = data.get("statesSwept") or data.get("states") or []
        if isinstance(st_list, list):
            states.extend(st_list)
        total_interactive += int(
            data.get("totalInteractiveSeen")
            or sum(int(st.get("interactiveCount") or 0) for st in st_list if isinstance(st, dict))
        )
        for f in data.get("findings") or []:
            key = (
                str(f.get("kind") or ""),
                str(f.get("screen") or ""),
                str(f.get("testId") or ""),
                str(f.get("selector") or f.get("tag") or ""),
            )
            if key in seen_findings:
                continue
            seen_findings.add(key)
            findings.append(f)
            if f.get("kind") in ("MISSING_TESTID", "MISSING_DATA_TESTID"):
                missing_tid += 1
            elif f.get("kind") == "MISSING_IN_UI_MAP":
                missing_map += 1
        for dc in data.get("dynamicRecordChecks") or []:
            dk = (str(dc.get("screen") or ""), str(dc.get("check") or ""), str(dc.get("selector") or ""))
            if dk in seen_dyn:
                continue
            seen_dyn.add(dk)
            dyn_checks.append(dc)

    merged: Dict[str, Any] = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "statesSweptCount": len(states),
        "totalInteractiveSeen": total_interactive,
        "missingTestIdCount": missing_tid,
        "missingInUiMapCount": missing_map,
        "dynamicRecordChecks": dyn_checks,
        "statesSwept": states,
        "findings": findings,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    return merged
