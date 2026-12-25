# -*- coding: utf-8 -*-
"""
Đợt 8 — Part 2 cho shard `auth_login_register` (`s11`):
- Google OAuth error/redirect (dead Google Setup Modal 7 IDs đã được xóa khỏi LoginScreen.tsx)
- Google Onboarding Modal (12 phần tử, student + lecturer + file upload + skip + submit)
- Admin 2FA Shield Modal (9 phần tử, stub HTTP 200/400 — không đụng tài khoản admin thật)
- RegisterScreen 4 bước (27 phần tử, stub OTP/register HTTP 200 — không gửi email SMTP thật)
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List

from quanta_auth_login_register_seed import (
    ADMIN_PERSONAL_EMAIL,
    ADMIN_STUB_EMAIL,
    GOOGLE_STUB_EMAIL,
    REG_USER_EMAIL,
    build_gsi_stub_js,
    json_route,
    make_result_fn,
)
from quanta_pipeline_driver import enable_quanta_turbo_mode, first_visible_tid, quanta_file_upload_step, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, is_visible_tid

_mk = make_result_fn()


def _wait_enabled_tid(page: Any, tid: str, max_sec: int = 66) -> bool:
    deadline = time.monotonic() + max_sec
    while time.monotonic() < deadline:
        disabled = page.evaluate(
            """(tid) => {
                const el = document.querySelector(`[data-testid="${tid}"]`);
                if (!el) return true;
                return Boolean(el.disabled);
            }""",
            tid,
        )
        if not disabled:
            return True
        page.wait_for_timeout(1000)
    return False


def _run_google_oauth_and_onboarding(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger,
    sweeper: DomSweeper, base_url: str, proof_path: Path, results: List[Dict[str, Any]],
) -> None:
    step = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, suite="auth_google", **kw)
    gsi_mode = {"val": "popup_blocked"}
    redirect_hit = {"url": ""}

    def _gsi_handler(route: Any) -> None:
        route.fulfill(
            status=200,
            content_type="application/javascript",
            headers={"Cache-Control": "no-store"},
            body=build_gsi_stub_js(gsi_mode["val"]),
        )

    def _redirect_handler(route: Any) -> None:
        redirect_hit["url"] = route.request.url
        route.fulfill(status=200, content_type="text/html", body="<html><body>Stub Google OAuth</body></html>")

    def _auth_google_handler(route: Any) -> None:
        json_route(route, {
            "needs_role_selection": True,
            "access_token": "cap-s11-stub-google-jwt",
            "refresh_token": "cap-s11-stub-google-ref",
            "user": {
                "id": "usr-cap-s11-gg",
                "email": GOOGLE_STUB_EMAIL,
                "full_name": "Nguyen Van Stub",
                "role": "student",
                "status": "pending_role_selection",
                "university": "UTH",
                "department": "Khoa CNTT",
                "academic_title": "",
            },
        })

    def _complete_role_handler(route: Any) -> None:
        json_route(route, {
            "pending_approval": True,
            "status": "pending_approval",
            "message": "__CAP_S11_ Stub pending approval",
        })

    page.route("**/accounts.google.com/gsi/client*", _gsi_handler)
    page.route("**/accounts.google.com/o/oauth2/v2/auth*", _redirect_handler)
    page.route("**/api/v1/auth/google", _auth_google_handler)
    page.route("**/api/v1/auth/google/complete-role", _complete_role_handler)
    page.route("**/api/v1/auth/profile", lambda r: json_route(r, {"ok": True}))

    # 1. Popup blocked -> login-google-redirect-btn -> verify redirect URL
    t0 = time.perf_counter()
    page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector('[data-testid="login-google-oauth-btn"]', timeout=15000)
    enable_quanta_turbo_mode(page)
    ok_oauth = step(action_type="click", target_name="login-google-oauth-btn", target_screen="login", wait_ms=500)
    ok_redir = False
    if is_visible_tid(page, "login-google-redirect-btn"):
        ok_redir = step(
            action_type="click", target_name="login-google-redirect-btn", target_screen="login", wait_ms=700,
            post_check=lambda _p: ("accounts.google.com/o/oauth2/v2/auth" in redirect_hit["url"], f"url={redirect_hit['url'][:70]}"),
        )
    results.append(_mk("login_google_popup_and_redirect", ok_oauth and ok_redir, f"oauth={ok_oauth} redir={ok_redir}", t0, "login"))

    # 3. Reload clean login -> mock GSI success -> Google Onboarding Modal (12 elements)
    t0 = time.perf_counter()
    gsi_mode["val"] = "success"
    page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector('[data-testid="login-google-oauth-btn"]', timeout=15000)
    enable_quanta_turbo_mode(page)
    ok_open = step(action_type="click", target_name="login-google-oauth-btn", target_screen="login", wait_ms=600)
    try:
        page.wait_for_selector('[data-testid="login-onboarding-role-student-btn"]', timeout=6000)
    except Exception:
        pass
    ok_onb = False
    if ok_open and is_visible_tid(page, "login-onboarding-role-student-btn"):
        sweeper.sweep(page, "login", "google_onboarding_student")
        step(action_type="click", target_name="login-onboarding-role-student-btn", target_screen="login", wait_ms=150)
        step(action_type="type", target_name="login-onboarding-student-code-input", text="2251120999", target_screen="login", wait_ms=120)
        step(action_type="click", target_name="login-onboarding-role-lecturer-btn", target_screen="login", wait_ms=200)
        sweeper.sweep(page, "login", "google_onboarding_lecturer")
        onb_t_tid = first_visible_tid(page, '[data-testid^="login-onboarding-title-btn-"]')
        if onb_t_tid:
            step(action_type="click", target_name=onb_t_tid, record_id="login-onboarding-title-item-btn", target_screen="login", wait_ms=120)
        step(action_type="type", target_name="login-onboarding-university-input", text="Dai hoc Kiem Thu S11", target_screen="login", wait_ms=120)
        quanta_file_upload_step(
            executor, page, user_ctx, ledger,
            trigger_id="login-onboarding-proof-upload-btn",
            file_input_id="login-onboarding-proof-file-input",
            file_path=proof_path, suite="auth_google", target_screen="login", wait_ms=350,
        )
        step(action_type="type", target_name="login-onboarding-proof-note-textarea", text="Ma can bo __CAP_S11_ONB", target_screen="login", wait_ms=120)
        step(action_type="click", target_name="login-onboarding-reverse-name-btn", target_screen="login", wait_ms=120)
        step(action_type="type", target_name="login-onboarding-fullname-input", text="Giang Vien Stub S11", target_screen="login", wait_ms=120)
        step(action_type="type", target_name="login-onboarding-department-input", text="Khoa CNTT", target_screen="login", wait_ms=120)
        ok_skip = step(action_type="click", target_name="login-onboarding-skip-btn", target_screen="login", wait_ms=500)
        # Re-open to test submit button directly
        ok_re = step(action_type="click", target_name="login-google-oauth-btn", target_screen="login", wait_ms=500)
        try:
            page.wait_for_selector('[data-testid="login-onboarding-role-lecturer-btn"]', timeout=6000)
        except Exception:
            pass
        ok_sub = False
        if ok_re and is_visible_tid(page, "login-onboarding-role-lecturer-btn"):
            step(action_type="click", target_name="login-onboarding-role-lecturer-btn", target_screen="login", wait_ms=180)
            step(action_type="type", target_name="login-onboarding-proof-note-textarea", text="Ma can bo __CAP_S11_SUB", target_screen="login", wait_ms=120)
            ok_sub = step(action_type="click", target_name="login-onboarding-submit-btn", target_screen="login", wait_ms=500)
        ok_onb = ok_skip and ok_sub
        results.append(_mk("login_google_onboarding_modal", ok_onb, f"open={ok_open} skip={ok_skip} sub={ok_sub}", t0, "login"))
    else:
        err_snip = str(page.evaluate("() => (document.body.innerText || '').slice(0, 300)") or "")
        results.append(_mk("login_google_onboarding_modal", False, f"open={ok_open} modal_not_visible body={err_snip!r}", t0, "login"))


def _run_admin_2fa_modal(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger,
    sweeper: DomSweeper, base_url: str, results: List[Dict[str, Any]],
) -> None:
    step = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, suite="auth_2fa", **kw)
    t0 = time.perf_counter()

    def _login_route(route: Any) -> None:
        post_data = route.request.post_data or ""
        if ADMIN_STUB_EMAIL in post_data or "%40cap-pw.vnu.edu.vn" in post_data and "admin_stub" in post_data:
            json_route(route, {
                "access_token": "cap-s11-admin-stub-jwt",
                "refresh_token": "cap-s11-admin-stub-ref",
                "user": {"id": "usr-cap-s11-admin", "email": ADMIN_STUB_EMAIL, "full_name": "Admin Stub S11", "role": "admin"},
            })
        else:
            route.continue_()

    page.route("**/api/v1/auth/login", _login_route)
    page.route("**/api/v1/auth/admin/2fa/send-otp", lambda r: json_route(r, {"email_sent": True, "message": "Stub 2FA OTP sent"}))
    page.route("**/api/v1/auth/admin/2fa/verify-otp", lambda r: json_route(r, {"detail": "Stub invalid OTP"}, status=400))

    page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector("#login-email", timeout=15000)
    enable_quanta_turbo_mode(page)
    # Setup fields lack data-testid (reported via DomSweeper & report)
    page.fill("#login-email", ADMIN_STUB_EMAIL)
    page.fill("#login-password", "StubPass123!")
    ok_trig = step(action_type="click", target_name="login-submit-btn", target_screen="login", wait_ms=600)
    if not (ok_trig and is_visible_tid(page, "login-2fa-personal-email-input")):
        results.append(_mk("login_admin_2fa_modal", False, "2FA modal did not open", t0, "login"))
        return

    sweeper.sweep(page, "login", "admin_2fa_email")
    step(action_type="type", target_name="login-2fa-personal-email-input", text=ADMIN_PERSONAL_EMAIL, target_screen="login", wait_ms=100)
    step(action_type="click", target_name="login-2fa-email-cancel-btn", target_screen="login", wait_ms=200)
    step(action_type="click", target_name="login-submit-btn", target_screen="login", wait_ms=500)
    step(action_type="click", target_name="login-2fa-close-btn", target_screen="login", wait_ms=200)
    step(action_type="click", target_name="login-submit-btn", target_screen="login", wait_ms=500)
    step(action_type="type", target_name="login-2fa-personal-email-input", text=ADMIN_PERSONAL_EMAIL, target_screen="login", wait_ms=100)
    ok_send = step(action_type="click", target_name="login-2fa-send-otp-btn", target_screen="login", wait_ms=500)

    ok_otp_flow = False
    if ok_send and is_visible_tid(page, "login-2fa-pin-input"):
        sweeper.sweep(page, "login", "admin_2fa_otp")
        step(action_type="type", target_name="login-2fa-pin-input", text="123456", target_screen="login", wait_ms=100)
        ok_sub = step(action_type="click", target_name="login-2fa-submit-btn", target_screen="login", wait_ms=400)
        ok_chg = step(action_type="click", target_name="login-2fa-change-email-btn", target_screen="login", wait_ms=200)
        step(action_type="click", target_name="login-2fa-send-otp-btn", target_screen="login", wait_ms=400)
        ok_resend = False
        if _wait_enabled_tid(page, "login-2fa-resend-otp-btn", max_sec=65):
            ok_resend = step(action_type="click", target_name="login-2fa-resend-otp-btn", target_screen="login", wait_ms=400)
        ok_cancel = step(action_type="click", target_name="login-2fa-cancel-btn", target_screen="login", wait_ms=200)
        ok_otp_flow = ok_sub and ok_chg and ok_resend and ok_cancel
    results.append(_mk("login_admin_2fa_modal", ok_otp_flow, f"send={ok_send} otp_flow={ok_otp_flow}", t0, "login"))


def _run_register_suite(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger,
    sweeper: DomSweeper, base_url: str, proof_path: Path, results: List[Dict[str, Any]],
) -> None:
    step = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, suite="auth_register", **kw)
    t0 = time.perf_counter()

    page.route("**/api/v1/auth/register/send-otp", lambda r: json_route(r, {"message": "Stub reg OTP sent"}))
    page.route("**/api/v1/auth/register/verify-otp", lambda r: json_route(r, {"ok": True}))
    page.route("**/api/v1/auth/register", lambda r: json_route(r, {
        "pending_approval": True,
        "status": "pending_approval",
        "ai_review": {"reason": "__CAP_S11_ Stub pending review"},
    }))

    page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector('[data-testid="login-go-register-btn"]', timeout=15000)
    enable_quanta_turbo_mode(page)
    ok_nav = step(action_type="click", target_name="login-go-register-btn", target_screen="login", wait_ms=450)
    if not (ok_nav and is_visible_tid(page, "register-submit-btn")):
        results.append(_mk("register_full_flow", False, "Did not navigate to RegisterScreen", t0, "register"))
        return

    sweeper.sweep(page, "register", "step1")
    # Test footer link on Step 1 (where auth.register openCheckSelector register-submit-btn is still mounted)
    ok_gl1 = step(action_type="click", target_name="register-go-login-btn", target_screen="register", wait_ms=350)
    ok_back_reg = step(action_type="click", target_name="login-go-register-btn", target_screen="login", wait_ms=350)
    step(action_type="type", target_name="register-fullname-input", text="Nguyen Van Kiem Thu", target_screen="register", wait_ms=100)
    step(action_type="type", target_name="register-email-input", text=REG_USER_EMAIL, target_screen="register", wait_ms=100)
    step(action_type="type", target_name="register-password-input", text="__CapS11Pass!9", target_screen="register", wait_ms=100)
    step(action_type="click", target_name="register-toggle-password-btn", target_screen="register", wait_ms=100)
    step(action_type="type", target_name="register-confirm-password-input", text="__CapS11Pass!9", target_screen="register", wait_ms=100)
    step(action_type="click", target_name="register-toggle-confirm-password-btn", target_screen="register", wait_ms=100)
    step(action_type="set_value", target_name="register-terms-checkbox", value=True, checked=True, target_screen="register", wait_ms=150)
    ok_s1 = step(action_type="click", target_name="register-submit-btn", target_screen="register", wait_ms=500)
    results.append(_mk("register_step1_form", ok_s1 and ok_gl1 and ok_back_reg, f"go_login={ok_gl1} re_reg={ok_back_reg} submit={ok_s1}", t0, "register"))

    t1 = time.perf_counter()
    ok_s2 = False
    s2_detail = "zone_check_blocked_by_register_submit_btn_openCheckSelector"
    if ok_s1 and is_visible_tid(page, "register-otp-input"):
        sweeper.sweep(page, "register", "step2_otp")
        ok_b = step(action_type="click", target_name="register-back-step-btn", target_screen="register", wait_ms=250)
        if ok_b:
            step(action_type="click", target_name="register-submit-btn", target_screen="register", wait_ms=450)
            ok_res = False
            if _wait_enabled_tid(page, "register-resend-otp-btn", max_sec=65):
                ok_res = step(action_type="click", target_name="register-resend-otp-btn", target_screen="register", wait_ms=350)
            step(action_type="type", target_name="register-otp-input", text="123456", target_screen="register", wait_ms=150)
            ok_ver = step(action_type="click", target_name="register-verify-submit-btn", target_screen="register", wait_ms=500)
            ok_s2 = ok_res and ok_ver
            s2_detail = f"resend={ok_res} verify={ok_ver}"
    results.append(_mk("register_step2_otp", ok_s2, s2_detail, t1, "register"))

    t2 = time.perf_counter()
    ok_s3 = False
    if ok_s2 and is_visible_tid(page, "register-role-student-btn"):
        sweeper.sweep(page, "register", "step3_student")
        step(action_type="click", target_name="register-role-student-btn", target_screen="register", wait_ms=150)
        step(action_type="type", target_name="register-student-code-input", text="2251120888", target_screen="register", wait_ms=100)
        step(action_type="click", target_name="register-role-lecturer-btn", target_screen="register", wait_ms=220)
        sweeper.sweep(page, "register", "step3_lecturer")
        step(action_type="set_value", target_name="register-academic-title-select", value="TS.", target_screen="register", wait_ms=120)
        step(action_type="type", target_name="register-university-input", text="Giao thông", target_screen="register", wait_ms=150)
        step(action_type="click", target_name="register-univ-dropdown-btn", target_screen="register", wait_ms=180)
        step(action_type="click", target_name="register-univ-dropdown-btn", target_screen="register", wait_ms=120)
        step(action_type="set_value", target_name="register-faculty-select", value="Khoa Công nghệ Thông tin", target_screen="register", wait_ms=120)
        step(action_type="click", target_name="register-custom-faculty-toggle-btn", target_screen="register", wait_ms=150)
        step(action_type="type", target_name="register-custom-faculty-input", text="Khoa Kiem Thu S11", target_screen="register", wait_ms=120)
        quanta_file_upload_step(
            executor, page, user_ctx, ledger,
            trigger_id="register-proof-upload-btn",
            file_input_id="register-proof-file-input",
            file_path=proof_path, suite="auth_register", target_screen="register", wait_ms=350,
        )
        step(action_type="type", target_name="register-proof-note-textarea", text="Ma can bo __CAP_S11_REG", target_screen="register", wait_ms=120)
        ok_s3 = step(action_type="click", target_name="register-final-submit-btn", target_screen="register", wait_ms=600)
    results.append(_mk("register_step3_role_and_submit", ok_s3, f"ok={ok_s3}" if ok_s2 else "blocked_by_step2_zone_bug", t2, "register"))

    t3 = time.perf_counter()
    ok_s4 = False
    if ok_s3 and is_visible_tid(page, "register-pending-login-btn"):
        sweeper.sweep(page, "register", "step4_pending")
        ok_p = step(action_type="click", target_name="register-pending-login-btn", target_screen="register", wait_ms=400)
        ok_s4 = ok_p
    results.append(_mk("register_step4_and_go_login", ok_s4, f"ok={ok_s4}" if ok_s3 else "blocked_by_step2_zone_bug", t3, "register"))


def run_auth_part2_suite(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger,
    sweeper: DomSweeper, base_url: str, proof_path: Path, results: List[Dict[str, Any]],
) -> None:
    _run_google_oauth_and_onboarding(executor, page, user_ctx, ledger, sweeper, base_url, proof_path, results)
    _run_admin_2fa_modal(executor, page, user_ctx, ledger, sweeper, base_url, results)
    _run_register_suite(executor, page, user_ctx, ledger, sweeper, base_url, proof_path, results)
