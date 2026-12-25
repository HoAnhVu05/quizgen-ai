# -*- coding: utf-8 -*-
"""
Quanta AI Pre-Release Acceptance Gate (`scripts/quanta_release_gate.py`):
Chạy toàn bộ các cổng kiểm duyệt trước khi Deploy:
1. Static UI Map Gate (`check_ui_address_map.cjs --strict-all`)
2. TypeScript Static Type-Check (`npx tsc --noEmit`)
3. Frontend Unit Tests (`npm test`)
4. Layer 1 FE↔BE Contract Tests (`tests/contracts`)
5. Backend Unittest (`tests/backend`)
6. Kiểm tra tập lỗi đã đóng băng (`docs/quanta_evolution/frozen_cases.json`) qua:
   - Real local ONNX Router (`QuantaRouterEngine` + `copilot_router.route_intent` + `classify_execution_mode`) — CẤM `fallback_all` silent pass và CẤM `0/0`
   - `PAUSED_CONFIRM` Gate (`PlanExecutor` + temp SQLite `FlowSessionStore`)
   - Cross-Screen Closed-World UI Lookup (`_build_closed_world_ui_facts`)
   - Leak Sanitizer (`sanitize_ui_leaks` + `verify_and_sanitize_reply`)
   - Schema-Driven Exam `topicQuery` & Content-Verified Book Reconciliation (`exam_exec.exec_exam_generate`)
Cập nhật báo cáo vào `docs/quanta_evolution/latest_gate.json`.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
EVO_DIR = REPO_ROOT / "docs" / "quanta_evolution"


def _run_cmd(cmd: List[str], timeout_sec: int = 360) -> Dict[str, Any]:
    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_sec,
    )
    elapsed = round(time.perf_counter() - t0, 2)
    return {
        "ok": proc.returncode == 0,
        "code": proc.returncode,
        "elapsedSec": elapsed,
        "outputTail": (proc.stdout + "\n" + proc.stderr).strip()[-600:],
    }


def _load_local_onnx_router_engine() -> Any:
    rag_engine_path = REPO_ROOT / "services" / "rag-service" / "src" / "quanta_router_engine.py"
    spec = importlib.util.spec_from_file_location("quanta_router_engine_release_gate", str(rag_engine_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {rag_engine_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    engine = mod.quanta_router_engine
    stats = engine.get_stats()
    if not stats.get("available"):
        raise RuntimeError(f"ONNX Router artifacts unavailable: {stats}")
    return engine


async def _run_paused_confirm_case(case: Dict[str, Any], PlanExecutor: Any, FlowSessionStore: Any) -> str | None:
    tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp_db.close()
    try:
        store = FlowSessionStore(sqlite_path=tmp_db.name)
        executor = PlanExecutor(session_store=store)
        exec_calls: List[str] = []

        async def _fake_exec(name: str, raw_args: Dict[str, Any], context: Dict[str, Any], user_message: str, generator: Any = None) -> Dict[str, Any]:
            exec_calls.append(name)
            return {"ok": True, "id": "", "items": [], "url": "", "error": ""}

        step = {
            "id": "s1",
            "tool": str(case.get("tool") or ""),
            "args": dict(case.get("args") or {}),
        }
        with mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_exec):
            res = await executor.execute_plan(
                steps=[step],
                snapshot={"userId": f"u-gate-{case.get('id', 'x')}", "userEmail": "gate@uth.edu.vn"},
                context={"currentScreen": str(case.get("screen") or "dashboard")},
                user_message=str(case.get("userMessage") or ""),
            )

        exp_status = str(case.get("expectedStatus") or "paused_confirm")
        exp_danger = str(case.get("expectedDangerLevel") or "danger")
        if res.status != exp_status:
            return f"status={res.status} expected={exp_status}"
        if exec_calls:
            return f"tool executed prematurely: {exec_calls}"
        if not res.actions or res.actions[-1].get("type") != "confirmation_required":
            return f"missing confirmation_required action: {res.actions}"
        got_danger = str((res.actions[-1].get("data") or {}).get("dangerLevel") or "")
        if got_danger != exp_danger:
            return f"dangerLevel={got_danger} expected={exp_danger}"
        return None
    finally:
        Path(tmp_db.name).unlink(missing_ok=True)


def _check_frozen_cases() -> Dict[str, Any]:
    frozen_file = EVO_DIR / "frozen_cases.json"
    cases: List[Dict[str, Any]] = []
    if frozen_file.is_file():
        try:
            cases = json.loads(frozen_file.read_text(encoding="utf-8")).get("frozenCases") or []
        except Exception:
            cases = []

    if not cases:
        return {
            "totalFrozen": 0,
            "passed": 0,
            "failedIds": ["EMPTY_FROZEN_CASES"],
            "failureReasons": {"EMPTY_FROZEN_CASES": "frozen_cases.json has 0 cases"},
            "ok": False,
        }

    ai_root = str(REPO_ROOT / "services" / "ai-service")
    if ai_root not in sys.path:
        sys.path.insert(0, ai_root)
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(1, str(REPO_ROOT))

    from src import copilot_router  # noqa: WPS433
    from src.quanta_v3 import FlowSessionStore, PlanExecutor, sanitize_ui_leaks  # noqa: WPS433
    from src.quanta_v3.executors import exam_exec  # noqa: WPS433
    from src.quanta_v3.tools_catalog import V3_TOOLS  # noqa: WPS433
    from src.quanta_v3.llm_runtime import verify_and_sanitize_reply  # noqa: WPS433
    from src.quanta_v3.orchestrator import _build_closed_world_ui_facts  # noqa: WPS433

    engine = _load_local_onnx_router_engine()

    passed = 0
    failed_ids: List[str] = []
    failure_reasons: Dict[str, str] = {}

    copilot_router.set_local_onnx_router_fn(
        lambda q, scr, hist, att: engine.predict_route(q, current_screen=scr, history=hist, has_attachments=att)
    )
    try:
        for c in cases:
            cid = str(c.get("id") or c.get("query") or "unknown")[:48]
            cat = str(c.get("category") or "").strip().lower()
            err_reason: str | None = None

            if cat in ("router_long_prompt", "router_polite_imperative", ""):
                q = str(c.get("query") or "")
                scr = str(c.get("screen") or "dashboard")
                res = copilot_router.route_intent(q, current_screen=scr, history=[])
                mode_res = copilot_router.classify_execution_mode(q, history=[])
                doms = res.get("domains") or []
                route_mode = str(res.get("route_mode") or "")

                if route_mode == "fallback_all" and not c.get("allowFallbackAll"):
                    err_reason = "route_mode=fallback_all is banned in release gate"
                else:
                    exp_dom = str(c.get("domain") or "").strip()
                    exp_doms_any = [str(d).strip() for d in (c.get("expectedDomainsAny") or []) if str(d).strip()]
                    if exp_dom and exp_dom not in doms:
                        err_reason = f"expected domain '{exp_dom}' not in {doms}"
                    elif exp_doms_any and not any(d in doms for d in exp_doms_any):
                        err_reason = f"none of {exp_doms_any} in domains={doms}"

                if err_reason is None and c.get("expectedMode"):
                    exp_mode = str(c["expectedMode"])
                    got_mode = str(mode_res.get("mode") or "")
                    if got_mode != exp_mode:
                        err_reason = f"executionMode={got_mode} expected={exp_mode}"

                if err_reason is None and c.get("expectedToolsAny"):
                    pred_tools = set(res.get("predicted_tools") or [])
                    exp_tools = [str(t) for t in c["expectedToolsAny"]]
                    if not any(t in pred_tools for t in exp_tools):
                        err_reason = f"none of {exp_tools} in predicted_tools={sorted(pred_tools)}"

            elif cat == "paused_confirm":
                err_reason = asyncio.run(_run_paused_confirm_case(c, PlanExecutor, FlowSessionStore))

            elif cat == "ui_lookup":
                q = str(c.get("query") or "")
                scr = str(c.get("screen") or "dashboard")
                role = str(c.get("userRole") or "lecturer")
                facts = _build_closed_world_ui_facts(q, scr, user_role=role)
                for req_tok in (c.get("mustIncludeAll") or []):
                    if str(req_tok) not in facts:
                        err_reason = f"missing required UI fact '{req_tok}'"
                        break
                if err_reason is None:
                    facts_low = facts.lower()
                    for bad_tok in (c.get("mustNotInclude") or []):
                        if str(bad_tok).lower() in facts_low:
                            err_reason = f"forbidden UI token leaked: '{bad_tok}'"
                            break

            elif cat == "leak_sanitizer":
                raw = str(c.get("rawText") or "")
                acts = list(c.get("actions") or [])
                umsg = str(c.get("userMessage") or "")
                cleaned_wl, _ = sanitize_ui_leaks(raw)
                cleaned_ver = verify_and_sanitize_reply(raw, acts, umsg)
                mode = str(c.get("sanitizerMode") or "verifier").strip().lower()
                for bad_tok in (c.get("mustNotInclude") or []):
                    low = str(bad_tok).lower()
                    if mode == "ui_leaks":
                        if low in cleaned_wl.lower() or low in cleaned_ver.lower():
                            err_reason = f"leak survived sanitizer: '{bad_tok}'"
                            break
                    else:
                        if low in cleaned_ver.lower():
                            err_reason = f"leak survived verifier: '{bad_tok}'"
                            break

            elif cat == "colloquial_topic":
                q = str(c.get("query") or "")
                exp_topic = str(c.get("expectedTopic") or "")
                if hasattr(exam_exec, "_EXAM_TOPIC_FILLERS") or "topicQuery" not in V3_TOOLS["exam.generate"]["schema"].properties:
                    err_reason = "legacy _EXAM_TOPIC_FILLERS present or topicQuery missing from schema"
                else:
                    gate_docs = [
                        {"id": "doc-vl1", "user_id": "lec-1", "name": "Vật lý 1 - 2010.pdf", "subject": "Vật lý", "is_shared": 1, "status": "ready"},
                        {"id": "doc-lsd", "user_id": "lec-1", "name": "GIÁO TRÌNH LỊCH SƯ ĐẢNG.pdf", "subject": "Lịch sử Đảng", "is_shared": 1, "status": "ready"},
                    ]
                    gate_ctx = {"userId": "lec-1", "userEmail": "gv@uth.edu.vn", "activeBookId": "doc-vl1", "activeBookName": "Vật lý 1 - 2010.pdf"}

                    async def _run_topic_gate():
                        with mock.patch("src.quanta_v3.executors.exam_exec._fetch_accessible_docs_http", mock.AsyncMock(return_value=gate_docs)), \
                             mock.patch("src.quanta_v3.executors.exam_exec.http_get_json", mock.AsyncMock(return_value={"chapters": []})), \
                             mock.patch("src.quanta_v3.executors.exam_exec.http_post_json", mock.AsyncMock(return_value={"chapterMatches": [], "chunkMatches": []})):
                            if not exp_topic:
                                return await exam_exec.exec_exam_generate({"bookId": "doc-vl1", "questionCount": 5}, gate_ctx, q), True
                            blk = await exam_exec.exec_exam_generate({"bookId": "doc-vl1", "topicQuery": "Giải tích", "questionCount": 10}, gate_ctx, q)
                            ok_cv = await exam_exec.exec_exam_generate({"bookId": "doc-lsd", "topicQuery": "Bác Hồ", "questionCount": 20}, {**gate_ctx, "_contentVerifiedBookIds": ["doc-lsd"]}, "sinh đề nói về Bác Hồ, sau đó giao lúc 9h")
                            return blk, ok_cv

                    r1, r2 = asyncio.run(_run_topic_gate())
                    if not exp_topic and not r1.get("ok"):
                        err_reason = f"colloquial follow-up unexpectedly blocked: {r1.get('error')}"
                    elif exp_topic and (r1.get("error") != "NO_BOOK_MATCHING_TOPIC" or not (isinstance(r2, dict) and r2.get("ok"))):
                        err_reason = f"schema topicQuery reconcile failed: blk={r1.get('error')} cv={getattr(r2, 'get', lambda _k: None)('error')}"

            else:
                err_reason = f"unsupported frozen case category '{cat}'"

            if err_reason is None:
                passed += 1
            else:
                failed_ids.append(cid)
                failure_reasons[cid] = err_reason
    finally:
        copilot_router.set_local_onnx_router_fn(None)

    return {
        "totalFrozen": len(cases),
        "passed": passed,
        "failedIds": failed_ids,
        "failureReasons": failure_reasons,
        "ok": len(cases) > 0 and len(failed_ids) == 0,
    }


def _build_live_eval_check(report_arg: str, fallback_iso: str) -> Dict[str, Any] | None:
    raw_arg = (report_arg or "").strip()
    if not raw_arg:
        return None

    default_target = ">=90.0% pass, 100% leak-free"
    check_name = "Đánh giá Live Traces & Benchmark tự nhiên (Quanta Observatory + Gemini)"
    cand = Path(raw_arg)
    if not cand.is_absolute():
        cand = REPO_ROOT / cand
    if not cand.is_file():
        return {
            "id": "live_traces_eval",
            "name": check_name,
            "status": "FAILED",
            "value": f"MISSING_REPORT ({raw_arg})",
            "target": default_target,
            "executedAt": fallback_iso,
        }
    try:
        data = json.loads(cand.read_text(encoding="utf-8"))
    except Exception:
        return {
            "id": "live_traces_eval",
            "name": check_name,
            "status": "FAILED",
            "value": f"INVALID_REPORT_JSON ({raw_arg})",
            "target": default_target,
            "executedAt": fallback_iso,
        }
    if not isinstance(data, dict):
        return {
            "id": "live_traces_eval",
            "name": check_name,
            "status": "FAILED",
            "value": f"INVALID_REPORT_FORMAT ({raw_arg})",
            "target": default_target,
            "executedAt": fallback_iso,
        }

    raw_status = str(data.get("status") or "").strip().upper()
    total_cases = int(data.get("totalCases") or len(data.get("results") or data.get("cases") or []))
    passed_cases = int(data.get("passed") or 0)
    leaked_count = int(data.get("leakedCount") or 0)
    pass_rate = data.get("passRatePct")
    leak_free = data.get("leakFreeRatePct")
    min_pass = max(90.0, float(data.get("minPassRatePct") or 90.0))

    if leak_free is not None and float(leak_free) < 100.0 and leaked_count == 0:
        leaked_count = 1

    meets_metrics = (
        total_cases > 0
        and leaked_count == 0
        and pass_rate is not None
        and float(pass_rate) >= min_pass
    )
    if raw_status in ("", "PASSED") and meets_metrics:
        status = "PASSED"
    else:
        status = "FAILED"

    if pass_rate is not None:
        leak_part = f" | Leak-free {leak_free}%" if leak_free is not None else ""
        leak_cnt_part = f" | Leaked {leaked_count}" if leaked_count > 0 else ""
        value = f"{passed_cases}/{total_cases} passed ({pass_rate}%{leak_part}{leak_cnt_part})"
    else:
        mode_tag = str(data.get("mode") or raw_status or "NOT_RUN").strip()
        value = f"{mode_tag} ({total_cases} cases)"

    return {
        "id": "live_traces_eval",
        "name": check_name,
        "status": status,
        "value": value,
        "target": str(data.get("target") or f">={min_pass}% pass, 100% leak-free"),
        "executedAt": str(data.get("executedAt") or data.get("generatedAt") or fallback_iso),
    }


_LEGACY_STALE_REASONS: Dict[str, str] = {
    "balanced_router_and_agent": "Cần Gemini API key thật để chạy lại 18 ca live router & agent.",
    "rag_e5_retrieval": "Cần tập 153 chunks giáo trình đầy đủ trên môi trường VM/Corpus gốc.",
    "vm_resource_budget": "Cần benchmark tải 10 luồng đồng thời đo Peak RSS trên cấu hình VM triển khai.",
    "mass_fuzz_1m": "Cần harness fuzz nặng 1.000.000 lượt chạy riêng ngoài cổng kiểm nhanh.",
    "e5_scale_3k": "Cần corpus 3.069 truy vấn ONNX E5 quy mô lớn trên VM.",
    "live_vm_blind_gemini": "Cần Gemini API key thật và 65 ca blind/adversarial VM.",
}


def compute_overall_gate_status(all_ok: bool, stale_checks_count: int) -> str:
    """Xác định trạng thái tổng cổng kiểm phát hành một cách trung thực."""
    if not all_ok:
        return "BLOCKED"
    if stale_checks_count > 0:
        return "PASSED_WITH_STALE"
    return "PASSED"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", default="v3.2")
    parser.add_argument("--live-eval-report", default="", help="Optional path to live_eval_report.json")
    args = parser.parse_args()

    checks: List[Dict[str, Any]] = []
    all_ok = True

    steps = [
        ("ui_address_map", "Quanta UI Address Map (--strict-all)", ["cmd", "/c", "npm run check:ui-map"], "0 lỗi"),
        ("capability_coverage", "Quanta Capability Coverage A1 (--scope=lecturer --strict)", ["cmd", "/c", "node scripts/check_capability_coverage.cjs --scope=lecturer --strict"], "0 chưa xác nhận"),
        ("typescript_check", "TypeScript Static Type-Check", ["cmd", "/c", "npx tsc --noEmit"], "0 lỗi"),
        ("frontend_vitest", "Frontend Unit Tests (Vitest)", ["cmd", "/c", "npm test"], "100% pass"),
        ("contract_tests", "Layer 1 FE↔BE Contract Tests (tests/contracts)", [sys.executable, "-m", "unittest", "discover", "-s", "tests/contracts"], "100% pass"),
        ("backend_unittest", "Backend Unit Tests (unittest)", [sys.executable, "-m", "unittest", "discover", "-s", "tests/backend"], "100% pass"),
    ]

    for cid, cname, cmd, target in steps:
        res = _run_cmd(cmd)
        status = "PASSED" if res["ok"] else "FAILED"
        if not res["ok"]:
            all_ok = False
        checks.append({
            "id": cid,
            "name": cname,
            "status": status,
            "value": f"{status} ({res['elapsedSec']}s)",
            "target": target,
            **({"outputTail": res["outputTail"]} if not res["ok"] else {}),
        })

    frozen_res = _check_frozen_cases()
    if not frozen_res["ok"]:
        all_ok = False
    checks.append({
        "id": "frozen_regression",
        "name": "Ca lỗi thực tế đã đóng băng (ONNX + PAUSED_CONFIRM + UI Lookup + Sanitizer)",
        "status": "PASSED" if frozen_res["ok"] else "FAILED",
        "value": f"{frozen_res['passed']}/{frozen_res['totalFrozen']} passed",
        "target": "100% frozen cases pass (>=1 case, no fallback_all)",
        **({"failedIds": frozen_res["failedIds"], "failureReasons": frozen_res["failureReasons"]} if not frozen_res["ok"] else {}),
    })

    now_iso = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0).isoformat() + "Z"
    live_eval_check = _build_live_eval_check(args.live_eval_report, now_iso)
    if live_eval_check is not None:
        if live_eval_check["status"] != "PASSED":
            all_ok = False
        checks.append(live_eval_check)

    EVO_DIR.mkdir(parents=True, exist_ok=True)
    gate_path = EVO_DIR / "latest_gate.json"
    prev = json.loads(gate_path.read_text(encoding="utf-8")) if gate_path.is_file() else {}
    legacy_ids = (
        "balanced_router_and_agent",
        "rag_e5_retrieval",
        "vm_resource_budget",
        "mass_fuzz_1m",
        "e5_scale_3k",
        "live_vm_blind_gemini",
    )
    prev_by_id = {
        str(c.get("id")): c
        for c in (prev.get("checks") or [])
        if isinstance(c, dict) and c.get("id")
    }
    stale_checks: List[Dict[str, Any]] = []
    for lid in legacy_ids:
        old = prev_by_id.get(lid)
        if not old:
            stale_checks.append({
                "id": lid,
                "name": lid,
                "status": "NOT_RUN",
                "value": f"NOT_RUN in {args.version}",
                "target": "Cần chạy lại benchmark nặng",
            })
            continue
        orig_ver = str(old.get("staleFromVersion") or prev.get("gateVersion") or "v2.1").strip()
        orig_at = str(old.get("lastExecutedAt") or prev.get("executedAt") or "").strip()
        orig_val = str(old.get("originalValue") or old.get("value") or "").strip()
        orig_tag = f"[Chưa chạy lại ở {args.version} | số cũ {orig_ver}" + (f" @ {orig_at[:10]}" if orig_at else "") + "]"
        stale_reason = _LEGACY_STALE_REASONS.get(lid, "Chưa có harness offline để chạy lại tự động trong cổng kiểm nhanh.")
        stale_checks.append({
            "id": lid,
            "name": old.get("name") or lid,
            "status": "STALE",
            "value": f"{orig_tag} {orig_val}".strip(),
            "originalValue": orig_val,
            "target": old.get("target") or "",
            "staleFromVersion": orig_ver,
            "lastExecutedAt": orig_at,
            "staleReason": stale_reason,
        })

    stale_count = sum(1 for c in stale_checks if c.get("status") in ("STALE", "NOT_RUN"))
    overall_status = compute_overall_gate_status(all_ok, stale_count)
    report = {
        "gateVersion": args.version,
        "executedAt": now_iso,
        "overallStatus": overall_status,
        "executedChecksCount": len(checks),
        "staleChecksCount": stale_count,
        "thresholds": prev.get("thresholds") or {
            "minPolicyPassRatePct": 100.0,
            "minRouterDomainRecallPct": 90.0,
            "minOverallAgentPassRatePct": 90.0,
            "minRagHybridR5Pct": 85.0,
            "maxRamPeakMb": 1200.0,
            "maxUiMapErrors": 0,
        },
        "checks": checks + stale_checks,
        "frozenCasesCount": frozen_res["totalFrozen"],
    }
    if all_ok:
        gate_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
