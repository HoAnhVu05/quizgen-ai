# -*- coding: utf-8 -*-
"""
Đợt 8 — Main Suite cho shard `auth_login_register` (`s11`, logged-out context + synthetic locked user).
Entrypoint bắt buộc (khớp `run_quanta_capability_runner.py:259`):
  run_auth_login_register_suite(executor, page, user_ctx, ledger, sweeper, base_url) -> List[Dict[str, Any]]
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List

from quanta_auth_login_register_part2_suite import run_auth_part2_suite
from quanta_auth_login_register_seed import (
    FORGOT_STUB_EMAIL,
    LOCKED_USER_EMAIL,
    cleanup_proof_png,
    cleanup_s11_auth_artifacts,
    count_s11_unlock_tickets,
    json_route,
    make_result_fn,
    verify_locked_user_in_db,
    write_proof_png,
)
from quanta_pipeline_driver import enable_quanta_turbo_mode, first_visible_tid, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, is_visible_tid

_mk = make_result_fn()


def _run_login_base_and_showcase(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger,
    sweeper: DomSweeper, results: List[Dict[str, Any]],
) -> None:
    step = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, suite="auth_login_base", **kw)
    t0 = time.perf_counter()
    page.wait_for_selector('[data-testid="login-submit-btn"]', timeout=15000)
    sweeper.sweep(page, "login", "base")

    dots_ok = True
    vid_ok = False
    for idx in (2, 3, 4, 5, 6, 1):
        ok_d = step(action_type="click", target_name=f"auth-showcase-dot-{idx}-btn", target_screen="login", wait_ms=200)
        dots_ok = dots_ok and ok_d
        if not vid_ok and is_visible_tid(page, "auth-showcase-video-toggle-btn"):
            vid_ok = step(action_type="click", target_name="auth-showcase-video-toggle-btn", target_screen="login", wait_ms=180)
    if not vid_ok:
        for idx in (1, 2, 3, 4, 5, 6):
            step(action_type="click", target_name=f"auth-showcase-dot-{idx}-btn", target_screen="login", wait_ms=180)
            if is_visible_tid(page, "auth-showcase-video-toggle-btn"):
                vid_ok = step(action_type="click", target_name="auth-showcase-video-toggle-btn", target_screen="login", wait_ms=180)
                break
    results.append(_mk("login_showcase_dots_and_video", dots_ok and vid_ok, f"dots={dots_ok} video={vid_ok}", t0, "login"))

    t1 = time.perf_counter()
    ok_eye = step(action_type="click", target_name="login-toggle-password-btn", target_screen="login", wait_ms=120)
    ok_rem = step(action_type="set_value", target_name="login-remember-checkbox", value=True, checked=True, target_screen="login", wait_ms=120)
    step(action_type="set_value", target_name="login-remember-checkbox", value=False, checked=False, target_screen="login", wait_ms=100)
    ok_sub_empty = step(action_type="click", target_name="login-submit-btn", target_screen="login", wait_ms=200)
    results.append(_mk("login_base_controls", ok_eye and ok_rem and ok_sub_empty, f"eye={ok_eye} rem={ok_rem} sub={ok_sub_empty}", t1, "login"))


def _run_locked_and_unlock_modal(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger,
    sweeper: DomSweeper, results: List[Dict[str, Any]],
) -> None:
    step = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, suite="auth_unlock_modal", **kw)
    t0 = time.perf_counter()
    db_locked = verify_locked_user_in_db()
    e2e_pass = os.getenv("QUIZGEN_E2E_PASS") or ""
    if not db_locked or not e2e_pass:
        results.append(_mk("login_locked_and_unlock_modal", False, f"db_locked={db_locked} has_pass={bool(e2e_pass)}", t0, "login"))
        return

    # Verify new data-testid inputs via real pipeline before locked-user login
    step(action_type="type", target_name="login-email-input", text=LOCKED_USER_EMAIL, target_screen="login", wait_ms=100)
    step(action_type="type", target_name="login-password-input", text=e2e_pass, target_screen="login", wait_ms=100)
    step(action_type="click", target_name="login-submit-btn", target_screen="login", wait_ms=800)

    if not is_visible_tid(page, "login-locked-support-btn"):
        results.append(_mk("login_locked_and_unlock_modal", False, "Locked banner support button did not appear after real 403 login", t0, "login"))
        return

    sweeper.sweep(page, "login", "locked_banner")
    ok_open = step(action_type="click", target_name="login-locked-support-btn", target_screen="login", wait_ms=300)
    if not (ok_open and is_visible_tid(page, "login-unlock-support-modal")):
        results.append(_mk("login_locked_and_unlock_modal", False, "Unlock support modal failed to open", t0, "login"))
        return

    sweeper.sweep(page, "login", "unlock_support_modal")
    step(action_type="type", target_name="login-unlock-email-input", text=LOCKED_USER_EMAIL, target_screen="login", wait_ms=100)
    step(action_type="type", target_name="login-unlock-reason-input", text="__CAP_S11_ Yeu cau ho tro mo khoa tai khoan kiem thu Dot 8.", target_screen="login", wait_ms=100)
    ok_cancel = step(action_type="click", target_name="login-unlock-cancel-btn", target_screen="login", wait_ms=200)

    step(action_type="click", target_name="login-locked-support-btn", target_screen="login", wait_ms=250)
    ok_close = step(action_type="click", target_name="login-unlock-close-btn", target_screen="login", wait_ms=200)

    before_cnt = count_s11_unlock_tickets()
    step(action_type="click", target_name="login-locked-support-btn", target_screen="login", wait_ms=250)
    step(action_type="type", target_name="login-unlock-email-input", text=LOCKED_USER_EMAIL, target_screen="login", wait_ms=100)
    step(action_type="type", target_name="login-unlock-reason-input", text="__CAP_S11_ Gui phieu ho tro mo khoa tai khoan that Dot 8.", target_screen="login", wait_ms=100)
    ok_submit = step(action_type="click", target_name="login-unlock-submit-btn", target_screen="login", wait_ms=1000)

    ok_done = False
    if is_visible_tid(page, "login-unlock-done-btn"):
        sweeper.sweep(page, "login", "unlock_support_done")
        ok_done = step(action_type="click", target_name="login-unlock-done-btn", target_screen="login", wait_ms=250)
    after_cnt = count_s11_unlock_tickets()
    ticket_created = (before_cnt >= 0 and after_cnt > before_cnt)
    results.append(_mk(
        "login_locked_and_unlock_modal",
        ok_cancel and ok_close and ok_submit and ok_done,
        f"cancel={ok_cancel} close={ok_close} submit={ok_submit} done={ok_done} tickets={before_cnt}->{after_cnt} created={ticket_created}",
        t0,
        "login",
    ))


def _run_forgot_password_modal(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger,
    sweeper: DomSweeper, base_url: str, results: List[Dict[str, Any]],
) -> None:
    step = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, suite="auth_forgot", **kw)
    t0 = time.perf_counter()

    page.route("**/api/v1/auth/forgot-password", lambda r: json_route(r, {"email_sent": True, "message": "Stub OTP sent", "dev_otp": "123456"}))
    page.route("**/api/v1/auth/reset-password", lambda r: json_route(r, {"ok": True}))

    ok_open = step(action_type="click", target_name="login-forgot-password-btn", target_screen="login", wait_ms=250)
    if not (ok_open and is_visible_tid(page, "login-forgot-email-input")):
        results.append(_mk("login_forgot_password_modal", False, "Forgot modal did not open", t0, "login"))
        return

    sweeper.sweep(page, "login", "forgot_password_step1")
    step(action_type="type", target_name="login-forgot-email-input", text=FORGOT_STUB_EMAIL, target_screen="login", wait_ms=100)
    ok_close = step(action_type="click", target_name="login-forgot-close-btn", target_screen="login", wait_ms=200)

    step(action_type="click", target_name="login-forgot-password-btn", target_screen="login", wait_ms=250)
    step(action_type="type", target_name="login-forgot-email-input", text=FORGOT_STUB_EMAIL, target_screen="login", wait_ms=100)
    ok_send = step(action_type="click", target_name="login-forgot-send-otp-btn", target_screen="login", wait_ms=450)
    ok_back = False
    if ok_send and is_visible_tid(page, "login-forgot-back-btn"):
        ok_back = step(action_type="click", target_name="login-forgot-back-btn", target_screen="login", wait_ms=200)

    # Restore saved forgot session with expired resend timer (real LoginScreen.tsx:312-335 behavior)
    sess = json.dumps({
        "showModal": True,
        "step": 2,
        "email": FORGOT_STUB_EMAIL,
        "devOtp": "123456",
        "expiresAt": int(time.time() * 1000) + 600_000,
        "resendTimerExpiresAt": int(time.time() * 1000) - 5_000,
    })
    page.evaluate("(s) => { sessionStorage.setItem('quizgen_forgot_password_session', s); localStorage.setItem('quizgen_forgot_password_session', s); }", sess)
    page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector('[data-testid="login-forgot-otp-input"]', timeout=15000)
    enable_quanta_turbo_mode(page)

    sweeper.sweep(page, "login", "forgot_password_step2")
    ok_resend = step(action_type="click", target_name="login-forgot-resend-otp-btn", target_screen="login", wait_ms=350)
    step(action_type="type", target_name="login-forgot-otp-input", text="123456", target_screen="login", wait_ms=100)
    step(action_type="type", target_name="login-forgot-newpass-input", text="__CapS11Pass!9", target_screen="login", wait_ms=100)
    step(action_type="click", target_name="login-forgot-toggle-pass-btn", target_screen="login", wait_ms=100)
    step(action_type="type", target_name="login-forgot-confirmpass-input", text="__CapS11Pass!9", target_screen="login", wait_ms=100)
    ok_conf = step(action_type="click", target_name="login-forgot-confirm-btn", target_screen="login", wait_ms=450)
    ok_done = False
    if ok_conf and is_visible_tid(page, "login-forgot-done-btn"):
        sweeper.sweep(page, "login", "forgot_password_step3")
        ok_done = step(action_type="click", target_name="login-forgot-done-btn", target_screen="login", wait_ms=250)
    results.append(_mk(
        "login_forgot_password_modal",
        ok_close and ok_send and ok_back and ok_resend and ok_conf and ok_done,
        f"close={ok_close} send={ok_send} back={ok_back} resend={ok_resend} conf={ok_conf} done={ok_done}",
        t0,
        "login",
    ))


def run_auth_login_register_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
    base_url: str,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    proof_path = write_proof_png()
    try:
        _run_login_base_and_showcase(executor, page, user_ctx, ledger, sweeper, results)
        _run_locked_and_unlock_modal(executor, page, user_ctx, ledger, sweeper, results)
        _run_forgot_password_modal(executor, page, user_ctx, ledger, sweeper, base_url, results)
        run_auth_part2_suite(executor, page, user_ctx, ledger, sweeper, base_url, proof_path, results)
    finally:
        try:
            page.unroute_all(behavior="ignoreErrors")
        except Exception:
            pass
        cleanup_s11_auth_artifacts()
        cleanup_proof_png()
    return results
