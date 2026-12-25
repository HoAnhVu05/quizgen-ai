# -*- coding: utf-8 -*-
"""
Đợt 5C / 6B — Real-Browser Playwright Capability Runner (Parallel Shards + 100% Real Quanta Pipeline):
Mọi tương tác tính điểm A1 bắt buộc đi qua `PlanExecutor -> ui_whitelist -> _normalize_v3_command
-> quantaCommandRegistry -> QuantaTreeRunner`.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[1]
AI_SERVICE_DIR = REPO_ROOT / "services" / "ai-service"
SCRIPTS_DIR = REPO_ROOT / "scripts"
DEFAULT_OUT = REPO_ROOT / "docs" / "quanta_evolution" / "capability_report.json"
DEFAULT_SWEEP_OUT = REPO_ROOT / "docs" / "quanta_evolution" / "dom_sweep_report.json"

for _p in (str(AI_SERVICE_DIR), str(SCRIPTS_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from quanta_capability_fixtures import build_capability_fixtures  # noqa: E402
from quanta_merge_shards import REQUIRED_VERBS, merge_capability_reports, merge_dom_sweeps  # noqa: E402
from quanta_parallel_orchestrator import (  # noqa: E402
    DEFAULT_PARALLEL_SHARDS,
    check_core_dom_after,
    run_parallel_shards,
    seed_qgroup_channel,
)
from quanta_pipeline_driver import enable_quanta_turbo_mode  # noqa: E402
from quanta_runner_core import (  # noqa: E402
    DomSweeper,
    PREFIX,
    VerificationLedger,
    launch_browser_with_fake_media,
    login_lecturer,
    run_plan_through_real_pipeline,
    wait_for_network_quiet,
)
from quanta_shard_isolation import (  # noqa: E402
    SHARD_USERS,
    cleanup_all_cap_data,
    cleanup_exam_tag_only,
    cleanup_shard_only,
    provision_shard_accounts,
)
from src.quanta_v3.plan_executor import PlanExecutor  # noqa: E402

BASE_URL = os.getenv("QUIZGEN_E2E_URL", "http://localhost:3000").rstrip("/")
MAX_PARALLEL_WORKERS = int(os.getenv("QUIZGEN_MAX_SHARDS", "3"))


def _get_arg_val(flag: str) -> str:
    prefix = f"{flag}="
    for i, a in enumerate(sys.argv[1:], 1):
        if a.startswith(prefix):
            return a[len(prefix):].strip()
        if a == flag and i < len(sys.argv) - 1:
            return sys.argv[i + 1].strip()
    return ""


def _configure_host_service_urls() -> None:
    os.environ.setdefault("EXAM_SERVICE_URL", "http://127.0.0.1:8000/api/v1")
    os.environ.setdefault("DOCUMENT_SERVICE_URL", "http://127.0.0.1:8000/api/v1/documents")
    os.environ.setdefault("AI_SERVICE_URL", "http://127.0.0.1:8000/api/v1/ai")
    os.environ.setdefault("STUDENT_SERVICE_URL", "http://127.0.0.1:8000/api/v1/student")
    os.environ.setdefault("SUPPORT_SERVICE_URL", "http://127.0.0.1:8000/api/v1/support")
    os.environ.setdefault("PAYMENT_SERVICE_URL", "http://127.0.0.1:8000/api/v1/payments")
    os.environ.setdefault("AUTH_SERVICE_URL", "http://127.0.0.1:8000/api/v1/auth")


_DOT78_SHARD_ACCTS = {
    "community_forum": ("s7", "s7"),
    "community_study_support": ("s8", "s8"),
    "shared_shell_profile_billing": ("s9", "s9"),
    "shared_preview_copilot": ("s10", "s10"),
    "auth_login_register": ("s11_locked", "s11"),
}
_SKIP_VERB_SHARDS = frozenset({"exam_p1", "exam_6b_bank", "exam_6b_steps123", "exam_6b_special", *_DOT78_SHARD_ACCTS.keys()})


def _write_report(
    out_path: Path, sweep_path: Path, *, shard_name: str, results: List[Dict[str, Any]],
    verb_status: Dict[str, str], ledger: VerificationLedger, sweeper: DomSweeper,
    cleanup_ok: bool, page_errors: List[str], http_500s: List[str],
    gemini_calls: int, duration_sec: float,
) -> int:
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    skipped = sum(1 for r in results if r["status"] == "SKIP")
    verbs_ok = True if shard_name in _SKIP_VERB_SHARDS else all(v == "PASS" for v in verb_status.values())
    sweep_rep = sweeper.to_report()
    overall_ok = failed == 0 and passed > 0 and verbs_ok and cleanup_ok and not page_errors and not http_500s

    pipeline_count = sum(1 for v in ledger.elements.values() if str(v.get("via") or "").startswith("pipeline:"))
    pipeline_be_fe = sum(1 for v in ledger.elements.values() if str(v.get("via") or "").startswith("pipeline:") and v.get("via") != "pipeline:be_guard+fe_treerunner")
    pipeline_guarded = sum(1 for v in ledger.elements.values() if v.get("via") == "pipeline:be_guard+fe_treerunner")
    observe_count = sum(1 for v in ledger.elements.values() if v.get("action") == "observe")

    report: Dict[str, Any] = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "runner": "scripts/run_quanta_capability_runner.py",
        "shard": shard_name,
        "geminiCalls": gemini_calls,
        "baseUrl": BASE_URL,
        "durationSec": round(duration_sec, 2),
        "summary": {"total": len(results), "passed": passed, "failed": failed, "skipped": skipped, "overallStatus": "PASS" if overall_ok else "FAIL"},
        "verbMatrix": verb_status,
        "verifiedElementsCount": len(ledger.elements),
        "pipelineVerifiedCount": pipeline_count,
        "pipelineBeFeCount": pipeline_be_fe,
        "pipelineGuardedCount": pipeline_guarded,
        "observeCount": observe_count,
        "verifiedElements": ledger.elements,
        "cleanupOk": cleanup_ok,
        "pageErrors": page_errors,
        "http500s": http_500s,
        "cases": results,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    sweep_path.parent.mkdir(parents=True, exist_ok=True)
    sweep_path.write_text(json.dumps({"generatedAt": report["generatedAt"], **sweep_rep}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSUMMARY[{shard_name}]: {passed}/{len(results)} PASS | verified={len(ledger.elements)} (be_fe={pipeline_be_fe}, guarded={pipeline_guarded}, observe={observe_count}) | gemini={gemini_calls} | domMissingTid={sweep_rep['missingTestIdCount']} | domMissingMap={sweep_rep['missingInUiMapCount']} | cleanupOk={cleanup_ok} | pageErrors={len(page_errors)} | http500s={len(http_500s)}", flush=True)
    return 0 if overall_ok else 1


def _run_special_shard(executor: Any, user_pass: str, ledger: VerificationLedger, sweeper: DomSweeper, no_global_cleanup: bool, out_path: Path, sweep_path: Path) -> int:
    t_start = time.perf_counter()
    results: List[Dict[str, Any]] = []
    page_errors: List[str] = []
    http_500s: List[str] = []
    gemini_calls = 0
    cleanup_ok = False
    acct_keys = ["s5", "empty", "pro"]
    for k in acct_keys:
        cleanup_shard_only(SHARD_USERS[k]["tag"], [SHARD_USERS[k]["id"]], remove_users=False)
    provision_shard_accounts("exam_6b_special")
    try:
        from quanta_exam_dot6b_special_suite import run_exam_dot6b_special_suite
        with sync_playwright() as p:
            sr, g_cnt, p_errs, h_500s = run_exam_dot6b_special_suite(executor, p, BASE_URL, user_pass, ledger, sweeper)
            results.extend(sr)
            gemini_calls += int(g_cnt or 0)
            page_errors.extend(p_errs or [])
            http_500s.extend(h_500s or [])
    finally:
        cleanup_ok = True
        for k in acct_keys:
            cleanup_ok = cleanup_shard_only(SHARD_USERS[k]["tag"], [SHARD_USERS[k]["id"]], remove_users=False) and cleanup_ok
        if not no_global_cleanup:
            cleanup_ok = cleanup_all_cap_data() and cleanup_ok
    return _write_report(
        out_path, sweep_path, shard_name="exam_6b_special", results=results,
        verb_status={v: "SKIP" for v in REQUIRED_VERBS}, ledger=ledger, sweeper=sweeper,
        cleanup_ok=cleanup_ok, page_errors=page_errors, http_500s=http_500s,
        gemini_calls=gemini_calls, duration_sec=time.perf_counter() - t_start,
    )


def _print_suite_results(sr: List[Dict[str, Any]], target: List[Dict[str, Any]]) -> None:
    target.extend(sr)
    for x in sr:
        print(f"[{x['status']}] {x['id']} -> {x.get('domCheck') or x.get('reason')}", flush=True)


def main() -> int:
    _configure_host_service_urls()
    merge_arg = _get_arg_val("--merge-shards")
    if merge_arg:
        out_path = Path(_get_arg_val("--out") or str(DEFAULT_OUT))
        sweep_path = Path(_get_arg_val("--sweep-out") or str(DEFAULT_SWEEP_OUT))
        spaths = [Path(x.strip()) for x in merge_arg.split(",") if x.strip()]
        swpaths = [Path(str(p).replace("shard_", "sweep_")) for p in spaths]
        cleanup_ok = cleanup_all_cap_data() if "--no-global-cleanup" not in sys.argv else True
        m = merge_capability_reports(spaths, out_path, cleanup_ok=cleanup_ok)
        merge_dom_sweeps(swpaths, sweep_path)
        print(f"[MERGE] {m['summary']['passed']}/{m['summary']['total']} PASS | status={m['summary']['overallStatus']} | cleanupOk={cleanup_ok}")
        return 0 if m["summary"]["overallStatus"] == "PASS" else 1

    user_email = (os.getenv("QUIZGEN_E2E_EMAIL") or "").strip()
    user_pass = os.getenv("QUIZGEN_E2E_PASS") or ""
    if not user_email or not user_pass:
        print("ERROR: Missing QUIZGEN_E2E_EMAIL or QUIZGEN_E2E_PASS.", file=sys.stderr)
        return 2

    out_path = Path(_get_arg_val("--out") or os.getenv("QUIZGEN_CAP_OUT") or str(DEFAULT_OUT))
    sweep_path = Path(_get_arg_val("--sweep-out") or os.getenv("QUIZGEN_SWEEP_OUT") or str(DEFAULT_SWEEP_OUT))
    if "--run-parallel" in sys.argv:
        sarg = _get_arg_val("--shards")
        shards = [s.strip() for s in sarg.split(",") if s.strip()] if sarg else list(DEFAULT_PARALLEL_SHARDS)
        return run_parallel_shards(Path(__file__), shards, user_email, user_pass, out_path, sweep_path, MAX_PARALLEL_WORKERS)

    shard = _get_arg_val("--shard")
    no_global_cleanup = "--no-global-cleanup" in sys.argv
    executor, ledger, sweeper = PlanExecutor(), VerificationLedger(), DomSweeper()
    if shard == "exam_6b_special":
        return _run_special_shard(executor, user_pass, ledger, sweeper, no_global_cleanup, out_path, sweep_path)

    core_only = "--core-only" in sys.argv
    if shard == "qgroup":
        run_fixtures, run_qgroup, run_exam, acct_tag = True, True, False, "pw"
    elif shard == "exam_p1":
        run_fixtures, run_qgroup, run_exam, acct_tag = False, False, True, "s2"
    elif shard in ("exam_6b_bank", "exam_6b_steps123"):
        run_fixtures, run_qgroup, run_exam, acct_tag = False, False, False, ("s3" if shard == "exam_6b_bank" else "s4")
    elif shard in _DOT78_SHARD_ACCTS:
        run_fixtures, run_qgroup, run_exam, acct_tag = False, False, False, _DOT78_SHARD_ACCTS[shard][1]
    else:
        shard, run_fixtures = "all", True
        run_qgroup = (not core_only) and ("--only=exam" not in sys.argv)
        run_exam = (not core_only) and ("--only=qgroup" not in sys.argv)
        acct_tag = "pw"

    shard_user_ids: List[str] = []
    if shard == "exam_p1":
        info = provision_shard_accounts(shard)["s2"]
        login_email, shard_user_ids, seed_tag = info["email"], [info["id"]], "pw"
        cleanup_exam_tag_only("pw", shard_user_ids)
    elif shard in _DOT78_SHARD_ACCTS:
        info = provision_shard_accounts(shard)[_DOT78_SHARD_ACCTS[shard][0]]
        login_email, shard_user_ids, seed_tag = info["email"], [info["id"]], _DOT78_SHARD_ACCTS[shard][1]
        cleanup_shard_only(seed_tag, shard_user_ids, remove_users=False)
    elif acct_tag != "pw":
        info = provision_shard_accounts(shard)[acct_tag]
        login_email, shard_user_ids, seed_tag = info["email"], [info["id"]], acct_tag
        cleanup_shard_only(acct_tag, shard_user_ids, remove_users=False)
    else:
        login_email, seed_tag = user_email, "pw"
        if not no_global_cleanup:
            cleanup_all_cap_data()

    results: List[Dict[str, Any]] = []
    verb_status: Dict[str, str] = {v: "SKIP" for v in REQUIRED_VERBS}
    page_errors: List[str] = []
    http_500s: List[str] = []
    cleanup_ok = False
    t_start = time.perf_counter()

    try:
        with sync_playwright() as p:
            browser, _ctx, page = launch_browser_with_fake_media(p, BASE_URL)
            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.on("response", lambda res: http_500s.append(f"{res.status} {res.url}") if res.status >= 500 else None)
            if shard == "auth_login_register":
                from quanta_auth_login_register_suite import run_auth_login_register_suite
                page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)
                user_ctx = {"userId": "", "userEmail": "", "userRole": "lecturer", "fullName": "", "authToken": ""}
                enable_quanta_turbo_mode(page)
                _print_suite_results(run_auth_login_register_suite(executor, page, user_ctx, ledger, sweeper, BASE_URL), results)
                browser.close()
            else:
                user_ctx = login_lecturer(page, BASE_URL, login_email, user_pass)
                enable_quanta_turbo_mode(page)

            if run_fixtures or run_qgroup:
                test_qg_name = f"{PREFIX}QG__"
                test_qg_id = seed_qgroup_channel(page, test_qg_name, user_ctx["userEmail"])
                wait_for_network_quiet(page)
                page.reload(wait_until="domcontentloaded", timeout=30000)
                page.wait_for_selector('[data-testid="nav-qgroup-btn"]', timeout=20000)
                enable_quanta_turbo_mode(page)
                for fx in build_capability_fixtures(test_qg_name, test_qg_id):
                    t0 = time.perf_counter()
                    pipe = run_plan_through_real_pipeline(executor, page, fx, user_ctx)
                    dom_ok, dom_detail = check_core_dom_after(page, fx["id"], test_qg_name) if (pipe["planOk"] and pipe["allFeOk"]) else (False, "pipeline_fail")
                    ok = bool(pipe["planOk"] and pipe["allFeOk"] and pipe["emittedCommandIds"] == fx["expectedCommands"] and dom_ok)
                    if ok:
                        ledger.record_from_pipeline(fx, pipe)
                    for v in fx["verbsCovered"]:
                        if verb_status[v] != "FAIL":
                            verb_status[v] = "PASS" if ok else "FAIL"
                    results.append({"id": fx["id"], "capabilityId": fx["capabilityId"], "category": fx["category"], "status": "PASS" if ok else "FAIL", "durationMs": round((time.perf_counter() - t0) * 1000, 1), "startScreen": fx["startScreen"], "emittedCommandIds": pipe["emittedCommandIds"], "verbsCovered": fx["verbsCovered"], "domCheck": dom_detail, "reason": "" if ok else f"planOk={pipe['planOk']} beErr={pipe['beErrorCode']} allFeOk={pipe['allFeOk']} domOk={dom_ok} ({dom_detail})"})
                    print(f"[{'PASS' if ok else 'FAIL'}] {fx['id']} -> {dom_detail}", flush=True)

            if run_qgroup:
                from quanta_dot5b_seed import seed_isolated_users, seed_peer_social_fixtures
                from quanta_qgroup_modal_suite import run_qgroup_modal_suite
                from quanta_qgroup_peer_suite import run_qgroup_peer_suite
                from quanta_qgroup_runner_suite import run_qgroup_main_suite
                from quanta_qgroup_study_suite import run_qgroup_study_suite
                seed_isolated_users()
                seed_peer_social_fixtures(user_ctx["userEmail"])
                for suite_fn in (run_qgroup_main_suite, run_qgroup_modal_suite, run_qgroup_peer_suite, run_qgroup_study_suite):
                    _print_suite_results(suite_fn(executor, page, user_ctx, ledger, sweeper), results)

            if run_exam:
                from quanta_dot5b_seed import seed_isolated_users
                from quanta_dot6_seed import seed_dot6_fixtures
                from quanta_exam_bank_suite import run_exam_bank_suite
                from quanta_exam_generate_suite import run_exam_generate_suite
                from quanta_exam_review_suite import run_exam_review_suite
                from quanta_exam_upload_suite import run_exam_upload_suite
                seed_isolated_users()
                dot6_seed = seed_dot6_fixtures(user_ctx["userId"], user_ctx["fullName"], tag=seed_tag)
                if shard == "exam_p1":
                    from quanta_dot5b_seed import pg_exec as _pg_e
                    _s2_qg = json.dumps({"id": "qg-cap-s2-share", "code": "CAPS2SH", "name": f"{PREFIX}SHARE_QG__", "description": "Kênh tạm test chia sẻ exam_p1", "type": "channel", "isDirect": False, "isStudyChannel": False, "ownerEmail": user_ctx["userEmail"], "ownerName": user_ctx["fullName"], "members": [user_ctx["userEmail"]], "pinnedBy": [], "messages": []}, ensure_ascii=False).replace("'", "''")
                    _pg_e(f"INSERT INTO social.qgroups (id, payload) VALUES ('qg-cap-s2-share', '{_s2_qg}'::jsonb) ON CONFLICT (id) DO NOTHING;")
                wait_for_network_quiet(page, ms=300)
                page.reload(wait_until="domcontentloaded", timeout=30000)
                page.wait_for_selector('[data-testid="nav-upload-btn"]', timeout=20000)
                enable_quanta_turbo_mode(page)
                for suite_fn in (run_exam_upload_suite, run_exam_generate_suite, run_exam_review_suite, run_exam_bank_suite):
                    _print_suite_results(suite_fn(executor, page, user_ctx, ledger, sweeper, dot6_seed), results)

            if shard == "exam_6b_bank":
                from quanta_exam_dot6b_bank_suite import run_exam_dot6b_bank_suite
                _print_suite_results(run_exam_dot6b_bank_suite(executor, page, user_ctx, ledger, sweeper), results)
            elif shard == "exam_6b_steps123":
                from quanta_exam_dot6b_steps123_suite import run_exam_dot6b_steps123_suite
                _print_suite_results(run_exam_dot6b_steps123_suite(executor, page, user_ctx, ledger, sweeper), results)
            elif shard == "community_forum":
                from quanta_community_forum_suite import run_community_forum_suite
                _print_suite_results(run_community_forum_suite(executor, page, user_ctx, ledger, sweeper), results)
            elif shard == "community_study_support":
                from quanta_community_study_support_suite import run_community_study_support_suite
                _print_suite_results(run_community_study_support_suite(executor, page, user_ctx, ledger, sweeper), results)
            elif shard == "shared_shell_profile_billing":
                from quanta_shared_shell_profile_billing_suite import run_shared_shell_profile_billing_suite
                _print_suite_results(run_shared_shell_profile_billing_suite(executor, page, user_ctx, ledger, sweeper), results)
            elif shard == "shared_preview_copilot":
                from quanta_shared_preview_copilot_suite import run_shared_preview_copilot_suite
                _print_suite_results(run_shared_preview_copilot_suite(executor, page, user_ctx, ledger, sweeper), results)

            if shard != "auth_login_register":
                browser.close()
    finally:
        cleanup_ok = cleanup_exam_tag_only("pw", shard_user_ids) if shard == "exam_p1" else (cleanup_shard_only(acct_tag, shard_user_ids, remove_users=False) if acct_tag != "pw" else True)
        if not no_global_cleanup:
            cleanup_ok = cleanup_all_cap_data() and cleanup_ok

    return _write_report(
        out_path, sweep_path, shard_name=shard, results=results, verb_status=verb_status,
        ledger=ledger, sweeper=sweeper, cleanup_ok=cleanup_ok, page_errors=page_errors,
        http_500s=http_500s, gemini_calls=0, duration_sec=time.perf_counter() - t_start,
    )


if __name__ == "__main__":
    raise SystemExit(main())
