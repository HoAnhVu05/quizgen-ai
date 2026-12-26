# -*- coding: utf-8 -*-
"""
Đợt 6B — Main Suite cho shard `exam_6b_special`:
Mỗi tài khoản (`empty`, `s5`, `hod`, `pro`) chạy trong một Browser Context riêng biệt
để 0 đụng độ session/localStorage.
Entrypoint bắt buộc:
  run_exam_dot6b_special_suite(executor, playwright, base_url, user_pass, ledger, sweeper)
  -> Tuple[List[Dict[str, Any]], int, List[str], List[str]]
"""

from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Tuple

from quanta_exam_dot6b_special_part2_suite import run_pro_account_tests
from quanta_exam_dot6b_special_seed import (
    clear_own_workspace_sync,
    seed_pro_fixtures,
    seed_s5_free_capped_and_hod_pending,
    write_special_media_files,
)
from quanta_pipeline_driver import enable_quanta_turbo_mode, quanta_ui_step
from quanta_runner_core import (
    DomSweeper,
    VerificationLedger,
    login_lecturer,
    nav_screen_via_ui,
    wait_for_network_quiet,
)
from quanta_shard_isolation import SHARD_USERS


def _mk_res(cid: str, ok: bool, detail: str, t0: float, screen: str = "special") -> Dict[str, Any]:
    return {
        "id": cid, "capabilityId": "exam_6b_special", "category": "special_accounts",
        "status": "PASS" if ok else "FAIL", "durationMs": round((time.perf_counter() - t0) * 1000, 1),
        "startScreen": screen, "emittedCommandIds": [], "verbsCovered": [],
        "domCheck": detail, "reason": "" if ok else detail,
    }


def _open_ctx(playwright: Any, base_url: str, email: str, user_pass: str, page_errors: List[str], http_500s: List[str]) -> Tuple[Any, Any, Any, Dict[str, str]]:
    browser = playwright.chromium.launch(
        headless=True,
        args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--disable-gpu"],
    )
    context = browser.new_context(
        viewport={"width": 1440, "height": 900},
        permissions=["microphone", "clipboard-read", "clipboard-write"],
        accept_downloads=True,
    )
    page = context.new_page()
    page.add_init_script(
        "window.__capPrintStubbed = true; window.__capPrintCalls = 0; window.print = () => { window.__capPrintCalls = (window.__capPrintCalls || 0) + 1; };"
    )
    page.on("pageerror", lambda err: page_errors.append(f"[{email}] {err}"))
    page.on("response", lambda res: http_500s.append(f"[{email}] {res.status} {res.url}") if res.status >= 500 else None)
    uctx = login_lecturer(page, base_url, email, user_pass)
    enable_quanta_turbo_mode(page)
    return browser, context, page, uctx


def _run_empty_account(
    executor: Any, playwright: Any, base_url: str, user_pass: str,
    ledger: VerificationLedger, sweeper: DomSweeper,
    results: List[Dict[str, Any]], page_errors: List[str], http_500s: List[str],
) -> None:
    email = SHARD_USERS["empty"]["email"]
    browser, _ctx, page, uctx = _open_ctx(playwright, base_url, email, user_pass, page_errors, http_500s)
    try:
        # 1. History empty start btn
        t0 = time.perf_counter()
        nav_screen_via_ui(page, "generate")
        page.wait_for_timeout(600)
        quanta_ui_step(executor, page, uctx, ledger, action_type="click", target_name="aigen-header-tab-history-btn", suite="special_empty", target_screen="generate", wait_ms=500)
        ok_hist = quanta_ui_step(executor, page, uctx, ledger, action_type="click", target_name="aigen-history-empty-start-btn", suite="special_empty", target_screen="generate", wait_ms=400)
        results.append(_mk_res("empty_history_start_btn", ok_hist, f"ok={ok_hist}", t0, "empty"))

        # 2. Review empty generate btn
        t0 = time.perf_counter()
        page.click('[data-testid="nav-review-btn"]')
        page.wait_for_timeout(600)
        ok_gen = quanta_ui_step(executor, page, uctx, ledger, action_type="click", target_name="review-empty-generate-btn", suite="special_empty", target_screen="review", wait_ms=450)
        results.append(_mk_res("empty_review_generate_btn", ok_gen, f"ok={ok_gen}", t0, "empty"))

        # 3. QBank analytics empty view (BEFORE loading sample so account truly has 0 questions!)
        t0 = time.perf_counter()
        nav_screen_via_ui(page, "bank")
        page.wait_for_timeout(600)
        quanta_ui_step(executor, page, uctx, ledger, action_type="click", target_name="qbank-header-tab-analytics-btn", suite="special_empty", target_screen="bank", wait_ms=600)
        ok_an = quanta_ui_step(
            executor, page, uctx, ledger,
            action_type="wait_for", target_name="qbank-analytics-empty-view",
            selector='[data-testid="qbank-analytics-empty-view"]',
            suite="special_empty", target_screen="bank", wait_ms=200,
        )
        results.append(_mk_res("empty_qbank_analytics_view", ok_an, f"ok={ok_an}", t0, "empty"))

        # 4. Review empty load sample btn (LAST on empty account so earlier empty checks stay truly empty!)
        t0 = time.perf_counter()
        page.click('[data-testid="nav-review-btn"]')
        page.wait_for_timeout(600)
        ok_sample = quanta_ui_step(executor, page, uctx, ledger, action_type="click", target_name="review-empty-load-sample-btn", suite="special_empty", target_screen="review", wait_ms=600)
        results.append(_mk_res("empty_review_load_sample_btn", ok_sample, f"ok={ok_sample}", t0, "empty"))
        clear_own_workspace_sync([SHARD_USERS["empty"]["id"]])
        sweeper.sweep(page, "bank", "exam_6b_special_empty")
    finally:
        browser.close()


def _run_s5_free_account(
    executor: Any, playwright: Any, base_url: str, user_pass: str,
    ledger: VerificationLedger, sweeper: DomSweeper,
    results: List[Dict[str, Any]], page_errors: List[str], http_500s: List[str],
) -> None:
    email = SHARD_USERS["s5"]["email"]
    browser, _ctx, page, uctx = _open_ctx(playwright, base_url, email, user_pass, page_errors, http_500s)
    try:
        t0 = time.perf_counter()
        guard_pat = "**/documents/upload-guard-status*"
        def _mock_guard(route: Any) -> None:
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({
                    "strikePoints24h": 2,
                    "unresolvedViolations24h": 1,
                    "warningLevel": "warning",
                    "isCooldownActive": False,
                    "cooldownRemainingSeconds": 0,
                    "exemptFromRateLimit": False,
                }),
            )
        page.route(guard_pat, _mock_guard)
        nav_screen_via_ui(page, "upload")
        page.wait_for_timeout(1200)
        ok_banner = quanta_ui_step(
            executor, page, uctx, ledger,
            action_type="wait_for", target_name="textbook-my-guard-banner",
            selector='[data-testid="textbook-my-guard-banner"]',
            suite="special_s5_free", target_screen="upload", wait_ms=200,
        )
        page.unroute(guard_pat, _mock_guard)
        results.append(_mk_res("s5_free_guard_banner", ok_banner, f"banner_ok={ok_banner}", t0, "s5"))
        sweeper.sweep(page, "upload", "exam_6b_special_s5")
    finally:
        browser.close()


def run_exam_dot6b_special_suite(
    executor: Any,
    playwright: Any,
    base_url: str,
    user_pass: str,
    ledger: VerificationLedger,
    sweeper: DomSweeper,
) -> Tuple[List[Dict[str, Any]], int, List[str], List[str]]:
    results: List[Dict[str, Any]] = []
    page_errors: List[str] = []
    http_500s: List[str] = []
    gemini_box = {"count": 0}

    def _add_gemini() -> None:
        gemini_box["count"] += 1

    # Clear stale workspace sync for this shard's synthetic accounts only
    clear_own_workspace_sync([SHARD_USERS[k]["id"] for k in ("empty", "pro", "s5")])

    # Seed isolated fixtures for s5 (3 docs hitting Free cap + HOD pending) and pro
    seed_s5_free_capped_and_hod_pending(SHARD_USERS["s5"]["id"], SHARD_USERS["s5"]["name"])
    pro_seed = seed_pro_fixtures(SHARD_USERS["pro"]["id"], SHARD_USERS["pro"]["name"])
    media = write_special_media_files()

    # 1. EMPTY account
    _run_empty_account(executor, playwright, base_url, user_pass, ledger, sweeper, results, page_errors, http_500s)

    # 2. s5 Free capped account (guard banner)
    _run_s5_free_account(executor, playwright, base_url, user_pass, ledger, sweeper, results, page_errors, http_500s)

    # 3. PRO account (upload/dedup/abort/ocr/lineage + minimal real Gemini + FileChooser/Clipboard + local error/flag fallbacks)
    pro_email = SHARD_USERS["pro"]["email"]
    browser, context, page, uctx = _open_ctx(playwright, base_url, pro_email, user_pass, page_errors, http_500s)
    try:
        run_pro_account_tests(
            executor, context, page, uctx, ledger, sweeper,
            pro_seed["questions"], media, results, _add_gemini,
        )
    finally:
        browser.close()

    return results, int(gemini_box["count"]), page_errors, http_500s
