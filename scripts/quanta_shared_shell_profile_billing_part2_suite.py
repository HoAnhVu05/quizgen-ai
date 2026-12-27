# -*- coding: utf-8 -*-
"""
Đợt 8 — Phần 2 của shard `shared_shell_profile_billing` (`s9`):
  - profile.modal (24), profile.revoke_confirm_modal (3), public_profile.modal (9)
  - billing.modal (9), pricing.modal (14), payment_qr.modal (7)
100% bước A1 đi qua `quanta_ui_step` / `quanta_file_upload_any`. Không hardcode credential.
"""

from __future__ import annotations

import json
import time
from typing import Any, Callable, Dict, List

from quanta_pipeline_driver import first_visible_tid, quanta_ui_step
from quanta_runner_core import REPO_ROOT, is_visible_tid
from quanta_shared_shell_profile_billing_seed import (
    S9_PEER_EMAIL,
    S9_PEER_NAME,
    cleanup_s9_friend_state,
    cleanup_s9_orders,
    seed_s9_completed_order,
    seed_s9_peer_qgroup_dm,
)
from quanta_shard_utils import quanta_file_upload_any, write_sample_png


def _rec(results: List[Dict[str, Any]], cid: str, ok: bool, detail: str, t0: float) -> None:
    results.append({
        "id": cid, "capabilityId": "shared_shell_profile_billing",
        "category": "shell_profile_billing", "status": "PASS" if ok else "FAIL",
        "durationMs": round((time.perf_counter() - t0) * 1000, 1),
        "startScreen": "dashboard", "emittedCommandIds": ["ui.interact"],
        "verbsCovered": ["click"], "domCheck": detail, "reason": "" if ok else detail,
    })


def _open_public_profile(page: Any, *, is_friend: bool = False, has_sent: bool = False) -> None:
    page.evaluate(
        """({ email, name, isFriend, hasSentRequest }) => {
            window.dispatchEvent(new CustomEvent('quizgen:open-profile', {
                detail: { email, name, isFriend, hasSentRequest }
            }));
        }""",
        {"email": S9_PEER_EMAIL, "name": S9_PEER_NAME, "isFriend": is_friend, "hasSentRequest": has_sent},
    )
    page.wait_for_selector('[data-testid="public-profile-close-btn"]', timeout=8000)
    page.wait_for_timeout(350)


def run_profile_and_public_suite(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: Any, sweeper: Any,
    results: List[Dict[str, Any]],
) -> None:
    sstep = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, target_screen="", **kw)
    wstep = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, target_screen="dashboard", action_type="wait_for", **kw)
    t0 = time.perf_counter()

    # ── profile.modal (24) ────────────────────────────────────────────────────
    ok_open = sstep(action_type="click", target_name="sidebar-profile-btn", suite="profile_open",
                    post_check=lambda p: (is_visible_tid(p, "profile-modal"), "profile_open"))
    wstep(target_name="profile-modal", selector='[data-testid="profile-modal"]', suite="profile_modal_visible")
    ok_email = wstep(target_name="profile-email-input", selector='[data-testid="profile-email-input"]',
                     suite="profile_fields", check_readonly=True)
    sweeper.sweep(page, "*", "profile_modal_tab_profile")

    avatar_path = write_sample_png(REPO_ROOT / "scratch" / "cap_s9_avatar.png", 48, 48)
    ok_av = quanta_file_upload_any(
        executor, page, user_ctx, ledger,
        trigger_id="profile-avatar-upload-btn", file_input_id="profile-avatar-file-input",
        file_path=avatar_path, suite="profile_avatar_upload", target_screen="", wait_ms=900,
    )
    ok_av_reset = False
    try:
        page.wait_for_selector('[data-testid="profile-avatar-reset-btn"]', state="visible", timeout=3500)
        ok_av_reset = sstep(action_type="click", target_name="profile-avatar-reset-btn", suite="profile_avatar_reset")
    except Exception:
        print(f"[S9_DIAG_AV_RESET] profileModalOpen={is_visible_tid(page, 'profile-modal')}", flush=True)

    ok_f = all([
        sstep(action_type="type", target_name="profile-name-input", text="__CAP_S9_LEC__ EDIT", suite="profile_fields"),
        sstep(action_type="click", target_name="profile-reverse-name-btn", suite="profile_fields"),
        sstep(action_type="type", target_name="profile-name-input", text="__CAP_S9_LEC__", suite="profile_fields"),
        sstep(action_type="type", target_name="profile-staffid-input", text="GV-S9-001", suite="profile_fields"),
    ])
    p_title_tid = first_visible_tid(page, '[data-testid^="profile-title-opt-btn-"]')
    if p_title_tid:
        sstep(action_type="click", target_name=p_title_tid, record_id="profile-title-opt-item-btn", suite="profile_fields")
    ok_f = ok_f and all([
        sstep(action_type="type", target_name="profile-position-input", text="Giảng viên Kiểm thử", suite="profile_fields"),
        sstep(action_type="type", target_name="profile-phone-input", text="0900000009", suite="profile_fields"),
        ok_email,
        sstep(action_type="type", target_name="profile-bio-input", text="Hồ sơ kiểm thử cô lập S9", suite="profile_fields"),
    ])

    ok_ac = all([
        sstep(action_type="click", target_name="profile-tab-academic-btn", suite="profile_academic"),
        sstep(action_type="type", target_name="profile-univ-input", text="ĐH Kiểm Thử S9", suite="profile_academic"),
        sstep(action_type="type", target_name="profile-office-input", text="P. S9-101", suite="profile_academic"),
        sstep(action_type="type", target_name="profile-faculty-input", text="Khoa CNTT", suite="profile_academic"),
        sstep(action_type="type", target_name="profile-dept-input", text="Bộ môn KTPM", suite="profile_academic"),
        sstep(action_type="type", target_name="profile-subjects-input", text="Kiểm thử phần mềm", suite="profile_academic"),
        sstep(action_type="type", target_name="profile-research-input", text="AI Testing", suite="profile_academic"),
    ])
    sweeper.sweep(page, "*", "profile_modal_tab_academic")

    ok_sec_tab = sstep(action_type="click", target_name="profile-tab-security-btn", suite="profile_security")
    sweeper.sweep(page, "*", "profile_modal_tab_security")

    # Đợt C1: Kiểm chứng mục Đổi mật khẩu (aiCallable=false đi qua be_guard+fe_treerunner, toggle bình thường)
    ok_pw = all([
        sstep(action_type="type", target_name="profile-security-current-password-input", text="WrongOldPass1!", suite="profile_security_pw"),
        sstep(action_type="click", target_name="profile-security-current-password-toggle-btn", suite="profile_security_pw"),
        sstep(action_type="type", target_name="profile-security-new-password-input", text="StrongNewPass123!", suite="profile_security_pw"),
        sstep(action_type="click", target_name="profile-security-new-password-toggle-btn", suite="profile_security_pw"),
        sstep(action_type="type", target_name="profile-security-confirm-password-input", text="StrongNewPass123!", suite="profile_security_pw"),
        sstep(action_type="click", target_name="profile-security-confirm-password-toggle-btn", suite="profile_security_pw"),
        sstep(action_type="click", target_name="profile-security-change-password-btn", suite="profile_security_pw", wait_ms=600),
    ])

    # ── profile.revoke_confirm_modal (cancel first) ───────────────────────────
    def _wait_vis(p: Any, tid: str, label: str, ms: int = 4000):
        try:
            p.wait_for_selector(f'[data-testid="{tid}"]', state="visible", timeout=ms)
            return True, label
        except Exception:
            return False, label

    ok_rev_open = sstep(action_type="click", target_name="profile-revoke-sessions-btn", suite="profile_revoke_open",
                        post_check=lambda p: _wait_vis(p, "profile-revoke-confirm-modal", "revoke_modal_open"))
    wstep(target_name="profile-revoke-confirm-modal", selector='[data-testid="profile-revoke-confirm-modal"]', suite="profile_revoke_visible")
    sweeper.sweep(page, "*", "profile_revoke_confirm_modal")
    ok_rev_cancel = sstep(action_type="click", target_name="profile-revoke-cancel-btn", suite="profile_revoke_cancel",
                          post_check=lambda p: (not is_visible_tid(p, "profile-revoke-confirm-modal"), "revoke_closed"))

    # Save, Cancel, Close flows
    sstep(action_type="click", target_name="profile-tab-profile-btn", suite="profile_back_tab")
    ok_save = sstep(action_type="click", target_name="profile-save-btn", suite="profile_save", wait_ms=600,
                    post_check=lambda p: (not is_visible_tid(p, "profile-modal"), "profile_saved_closed"))
    if not is_visible_tid(page, "profile-modal"):
        sstep(action_type="click", target_name="sidebar-profile-btn", suite="profile_reopen_cancel")
    ok_cancel = sstep(action_type="click", target_name="profile-cancel-btn", suite="profile_cancel",
                      post_check=lambda p: (not is_visible_tid(p, "profile-modal"), "profile_cancel_closed"))
    if not is_visible_tid(page, "profile-modal"):
        sstep(action_type="click", target_name="sidebar-profile-btn", suite="profile_reopen_close")
    ok_close = sstep(action_type="click", target_name="profile-modal-close-btn", suite="profile_close",
                     post_check=lambda p: (not is_visible_tid(p, "profile-modal"), "profile_x_closed"))
    _rec(results, "s9_profile_modal", bool(ok_open and ok_av and ok_f and ok_ac and ok_sec_tab and ok_pw and ok_rev_open and ok_rev_cancel and ok_save and ok_cancel and ok_close),
         f"open={ok_open},av={ok_av},fields={ok_f},acad={ok_ac},pw={ok_pw},rev={ok_rev_open}/{ok_rev_cancel},save={ok_save},cancel={ok_cancel},close={ok_close}", t0)

    # ── public_profile.modal (9) — synthetic peer ONLY ────────────────────────
    t1 = time.perf_counter()
    cleanup_s9_friend_state()
    _open_public_profile(page, is_friend=False, has_sent=False)
    sweeper.sweep(page, "*", "public_profile_modal")
    ok_pp_tabs = all([
        sstep(action_type="click", target_name="public-profile-tab-textbooks-btn", suite="public_profile_tabs"),
        sstep(action_type="click", target_name="public-profile-tab-posts-btn", suite="public_profile_tabs"),
        sstep(action_type="click", target_name="public-profile-tab-info-btn", suite="public_profile_tabs"),
    ])
    ok_add = sstep(action_type="click", target_name="public-profile-add-friend-btn", suite="public_profile_add", wait_ms=500,
                   post_check=lambda p: (is_visible_tid(p, "public-profile-cancel-request-btn"), "cancel_req_shown"))
    def _wait_add_restored(p: Any):
        try:
            p.wait_for_selector('[data-testid="public-profile-add-friend-btn"]', state="visible", timeout=4000)
            return True, "add_btn_restored"
        except Exception:
            return False, "add_btn_not_restored"

    ok_creq = sstep(action_type="click", target_name="public-profile-cancel-request-btn", suite="public_profile_creq", wait_ms=300,
                    post_check=_wait_add_restored)
    ok_pp_close = sstep(action_type="click", target_name="public-profile-close-btn", suite="public_profile_close",
                        post_check=lambda p: (not is_visible_tid(p, "public-profile-close-btn"), "pp_closed"))

    seed_s9_peer_qgroup_dm(user_ctx["userEmail"], user_ctx["fullName"])
    _open_public_profile(page, is_friend=True, has_sent=False)
    ok_unf_open = sstep(
        action_type="click",
        target_name="public-profile-unfriend-btn",
        suite="public_profile_unfriend",
        wait_ms=250,
        post_check=lambda p: (is_visible_tid(p, "public-profile-unfriend-confirm-modal"), "unfriend_confirm_open"),
    )
    ok_unf_modal = wstep(
        target_name="public-profile-unfriend-confirm-modal",
        selector='[data-testid="public-profile-unfriend-confirm-modal"]',
        suite="public_profile_unfriend_modal",
    )
    ok_unf_cancel = sstep(
        action_type="click",
        target_name="public-profile-unfriend-confirm-cancel-btn",
        suite="public_profile_unfriend_cancel",
        wait_ms=250,
        post_check=lambda p: (not is_visible_tid(p, "public-profile-unfriend-confirm-modal"), "unfriend_cancelled"),
    )
    ok_unf_reopen = sstep(
        action_type="click",
        target_name="public-profile-unfriend-btn",
        suite="public_profile_unfriend_reopen",
        wait_ms=250,
        post_check=lambda p: (is_visible_tid(p, "public-profile-unfriend-confirm-modal"), "unfriend_confirm_reopen"),
    )
    ok_unf_ok = sstep(
        action_type="click",
        target_name="public-profile-unfriend-confirm-ok-btn",
        suite="public_profile_unfriend_ok",
        wait_ms=1500,
        post_check=lambda p: (not is_visible_tid(p, "public-profile-unfriend-confirm-modal"), "unfriend_confirmed"),
    )
    ok_unf = bool(ok_unf_open and ok_unf_modal and ok_unf_cancel and ok_unf_reopen and ok_unf_ok)
    ok_pp_fclose = sstep(action_type="click", target_name="public-profile-footer-close-btn", suite="public_profile_fclose",
                         post_check=lambda p: (not is_visible_tid(p, "public-profile-footer-close-btn"), "pp_fclosed"))
    _open_public_profile(page, is_friend=False, has_sent=False)
    ok_chat = sstep(action_type="click", target_name="public-profile-chat-btn", suite="public_profile_chat", wait_ms=500,
                    post_check=lambda p: (not is_visible_tid(p, "public-profile-close-btn"), "pp_chat_closed"))
    cleanup_s9_friend_state()
    sstep(action_type="click", target_name="nav-dashboard-btn", suite="return_dashboard_after_pp", wait_ms=400)
    _rec(results, "s9_public_profile_modal", bool(ok_pp_tabs and ok_add and ok_creq and ok_pp_close and ok_unf and ok_pp_fclose and ok_chat),
         f"tabs={ok_pp_tabs},add={ok_add},creq={ok_creq},close={ok_pp_close},unf={ok_unf},fclose={ok_pp_fclose},chat={ok_chat}", t1)


def _set_sys_flags(page: Any, *, payments_enabled: bool, forum_enabled: bool = True, qgroup_enabled: bool = True) -> None:
    page.evaluate(
        """(flags) => {
            window.dispatchEvent(new CustomEvent('quizgen:system-config-updated', {
                detail: {
                    allow_registration: true, default_ai_model: 'gemini-2.5-flash',
                    max_upload_mb: 50, peak_exam_mode: false, feature_flags: flags
                }
            }));
        }""",
        {"forum_enabled": forum_enabled, "qgroup_enabled": qgroup_enabled,
         "payments_enabled": payments_enabled, "ai_copilot_enabled": True, "qti_export_enabled": True},
    )
    page.wait_for_timeout(180)


def run_billing_pricing_payment_suite(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: Any, sweeper: Any,
    results: List[Dict[str, Any]],
) -> None:
    sstep = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, target_screen="", **kw)
    wstep = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, target_screen="dashboard", action_type="wait_for", **kw)
    t0 = time.perf_counter()
    cleanup_s9_orders()
    try:
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    except Exception:
        pass

    # ── billing.modal (9) — empty state first ─────────────────────────────────
    ok_b_open = sstep(action_type="click", target_name="sidebar-billing-btn", suite="billing_open_empty", wait_ms=600,
                      post_check=lambda p: (is_visible_tid(p, "sidebar-account-modal"), "billing_open"))
    wstep(target_name="sidebar-account-modal", selector='[data-testid="sidebar-account-modal"]', suite="billing_modal_visible")
    sweeper.sweep(page, "*", "billing_modal_empty")
    ok_b_empty_pr = False
    try:
        page.wait_for_selector('[data-testid="billing-empty-open-pricing-btn"]', state="visible", timeout=5000)
        ok_b_empty_pr = sstep(action_type="click", target_name="billing-empty-open-pricing-btn", suite="billing_empty_pricing",
                              post_check=lambda p: (is_visible_tid(p, "pricing-modal"), "pricing_from_empty"))
        if is_visible_tid(page, "pricing-close-btn"):
            sstep(action_type="click", target_name="pricing-close-btn", suite="pricing_close_after_empty")
    except Exception:
        pass
    sstep(action_type="click", target_name="sidebar-billing-btn", suite="billing_reopen_filt", wait_ms=400)
    ok_bf = all([
        sstep(action_type="click", target_name="billing-filter-completed-btn", suite="billing_filter"),
        sstep(action_type="click", target_name="billing-filter-expired-btn", suite="billing_filter"),
        sstep(action_type="click", target_name="billing-filter-all-btn", suite="billing_filter"),
    ])

    sstep(action_type="click", target_name="sidebar-billing-btn", suite="billing_reopen_prof", wait_ms=400)
    ok_b_prof = sstep(action_type="click", target_name="billing-open-profile-btn", suite="billing_open_profile",
                      post_check=lambda p: (is_visible_tid(p, "profile-modal"), "profile_from_billing"))
    if is_visible_tid(page, "profile-modal-close-btn"):
        sstep(action_type="click", target_name="profile-modal-close-btn", suite="profile_close_after_billing")

    sstep(action_type="click", target_name="sidebar-billing-btn", suite="billing_reopen_x", wait_ms=400)
    ok_b_close = sstep(action_type="click", target_name="sidebar-account-close-btn", suite="billing_close_x",
                       post_check=lambda p: (not is_visible_tid(p, "sidebar-account-modal"), "billing_closed_x"))
    sstep(action_type="click", target_name="sidebar-billing-btn", suite="billing_reopen_f", wait_ms=400)
    ok_b_fclose = sstep(action_type="click", target_name="sidebar-account-footer-close-btn", suite="billing_close_footer",
                        post_check=lambda p: (not is_visible_tid(p, "sidebar-account-modal"), "billing_closed_f"))
    sstep(action_type="click", target_name="sidebar-billing-btn", suite="billing_reopen_pr", wait_ms=400)
    ok_b_open_pr = sstep(action_type="click", target_name="billing-open-pricing-btn", suite="billing_open_pricing", wait_ms=500,
                         post_check=lambda p: (is_visible_tid(p, "pricing-modal"), "pricing_open"))
    _rec(results, "s9_billing_modal", bool(ok_b_open and ok_bf and ok_b_empty_pr and ok_b_prof and ok_b_close and ok_b_fclose and ok_b_open_pr),
         f"open={ok_b_open},filters={ok_bf},emptyPr={ok_b_empty_pr},prof={ok_b_prof},x={ok_b_close},f={ok_b_fclose},pr={ok_b_open_pr}", t0)

    # ── pricing.modal (14) + token quota modal ────────────────────────────────
    t1 = time.perf_counter()
    wstep(target_name="pricing-modal", selector='[data-testid="pricing-modal"]', suite="pricing_visible")
    wstep(target_name="pricing-personal-token-card", selector='[data-testid="pricing-personal-token-card"]', suite="pricing_token_card")
    sweeper.sweep(page, "*", "pricing_modal")
    ok_v = all([
        sstep(action_type="type", target_name="pricing-voucher-code-input", text="CAPS9INVALID", suite="pricing_voucher"),
        sstep(action_type="click", target_name="pricing-voucher-apply-btn", suite="pricing_voucher", wait_ms=500),
        sstep(action_type="click", target_name="pricing-voucher-clear-btn", suite="pricing_voucher"),
    ])

    def _wait_qr(p: Any, label: str):
        try:
            p.wait_for_selector('[data-testid="payment-qr-modal"]', state="visible", timeout=8000)
            return True, label
        except Exception:
            return False, label

    ok_ent = sstep(action_type="click", target_name="pricing-select-enterprise-btn", suite="pricing_enterprise", wait_ms=300,
                   post_check=lambda p: _wait_qr(p, "qr_open_ent"))
    if is_visible_tid(page, "payment-qr-close-btn"):
        sstep(action_type="click", target_name="payment-qr-close-btn", suite="payment_qr_close_ent")

    sstep(action_type="click", target_name="topheader-pricing-free-btn", suite="pricing_reopen_yr", wait_ms=500)
    ok_yr = sstep(action_type="click", target_name="pricing-select-pro_year-btn", suite="pricing_pro_year", wait_ms=300,
                  post_check=lambda p: _wait_qr(p, "qr_open_yr"))
    if is_visible_tid(page, "payment-qr-close-btn"):
        sstep(action_type="click", target_name="payment-qr-close-btn", suite="payment_qr_close_yr")

    sstep(action_type="click", target_name="topheader-pricing-free-btn", suite="pricing_reopen_mo", wait_ms=500)
    ok_mo = sstep(action_type="click", target_name="pricing-select-pro_month-btn", suite="pricing_pro_month", wait_ms=300,
                  post_check=lambda p: _wait_qr(p, "qr_open_mo"))

    # ── payment_qr.modal (7) ──────────────────────────────────────────────────
    t2 = time.perf_counter()
    wstep(target_name="payment-qr-modal", selector='[data-testid="payment-qr-modal"]', suite="payment_qr_visible")
    sweeper.sweep(page, "*", "payment_qr_modal")
    ok_cp = all([
        sstep(action_type="click", target_name="payment-copy-account-btn", suite="payment_copy"),
        sstep(action_type="click", target_name="payment-copy-amount-btn", suite="payment_copy"),
        sstep(action_type="click", target_name="payment-copy-content-btn", suite="payment_copy"),
    ])
    ok_chk = sstep(action_type="click", target_name="payment-check-status-btn", suite="payment_check_status", wait_ms=700)

    # Đợt C1: Kiểm chứng trạng thái EXPIRED -> dừng polling & nút Tạo mã QR mới
    status_pat = "**/payment/orders/*/status"
    ok_recreate = False
    page.route(status_pat, lambda route: route.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"status": "EXPIRED"}),
    ))
    try:
        if is_visible_tid(page, "payment-qr-modal"):
            page.wait_for_selector('[data-testid="payment-qr-recreate-btn"]', timeout=8000)
            page.unroute(status_pat)
            ok_recreate = sstep(
                action_type="click",
                target_name="payment-qr-recreate-btn",
                suite="payment_qr_recreate",
                wait_ms=900,
                post_check=lambda p: (not is_visible_tid(p, "payment-qr-recreate-btn"), "qr_recreated_active"),
            )
    except Exception:
        ok_recreate = False
    finally:
        try:
            page.unroute(status_pat)
        except Exception:
            pass

    # Simulate HTTP 200 COMPLETED status poll purely for UI celebration screen test (never HTTP 500)
    page.route(status_pat, lambda route: route.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"status": "COMPLETED"}),
    ))
    ok_succ = False
    try:
        if is_visible_tid(page, "payment-qr-modal"):
            page.wait_for_selector('[data-testid="payment-success-continue-btn"]', timeout=8000)
            sweeper.sweep(page, "*", "payment_qr_modal_success")
            ok_succ = sstep(action_type="click", target_name="payment-success-continue-btn", suite="payment_success_continue",
                            wait_ms=400, post_check=lambda p: (not is_visible_tid(p, "payment-qr-modal"), "qr_success_closed"))
    except Exception:
        ok_succ = False
    finally:
        page.unroute(status_pat)
    _rec(results, "s9_payment_qr_modal", bool(ok_mo and ok_cp and ok_chk and ok_recreate and ok_succ),
         f"openMo={ok_mo},copy={ok_cp},chk={ok_chk},recreate={ok_recreate},succ={ok_succ}", t2)

    # Maintenance mode on pricing.modal + close btn
    _set_sys_flags(page, payments_enabled=False)
    sstep(action_type="click", target_name="topheader-pricing-free-btn", suite="pricing_open_maint", wait_ms=500)
    sweeper.sweep(page, "*", "pricing_modal_maintenance")
    ok_maint_close = sstep(action_type="click", target_name="maintenance-payments-close-btn", suite="pricing_maint_close",
                           post_check=lambda p: (not is_visible_tid(p, "pricing-modal"), "pricing_maint_closed"))
    _set_sys_flags(page, payments_enabled=True)

    # Re-open pricing modal and test regular close button
    sstep(action_type="click", target_name="topheader-pricing-free-btn", suite="pricing_reopen_close", wait_ms=400)
    if is_visible_tid(page, "pricing-select-free-btn"):
        wstep(target_name="pricing-select-free-btn", selector='[data-testid="pricing-select-free-btn"]', suite="pricing_free_readonly", check_readonly=True)
    if is_visible_tid(page, "pricing-close-btn"):
        ok_p_close = sstep(action_type="click", target_name="pricing-close-btn", suite="pricing_close",
                           post_check=lambda p: (not is_visible_tid(p, "pricing-modal"), "pricing_closed"))
    else:
        ok_p_close = True

    # TokenQuotaExceededModal (4)
    def _fire_quota() -> None:
        page.evaluate(
            """() => window.dispatchEvent(new CustomEvent('quizgen:token-quota-exceeded', {
                detail: { planCode: 'FREE', planName: 'Gói Trải Nghiệm', effectiveUsed: 200000, effectiveLimit: 200000, remainingTokens: 0 }
            }))"""
        )
        page.wait_for_selector('[data-testid="token-quota-exceeded-modal"]', timeout=5000)

    _fire_quota()
    wstep(target_name="token-quota-exceeded-modal", selector='[data-testid="token-quota-exceeded-modal"]', suite="token_quota_visible")
    sweeper.sweep(page, "*", "token_quota_exceeded_modal")
    ok_tq_c = sstep(action_type="click", target_name="token-quota-close-btn", suite="token_quota_close")
    _fire_quota()
    ok_tq_d = sstep(action_type="click", target_name="token-quota-dismiss-btn", suite="token_quota_dismiss")
    _fire_quota()
    ok_tq_u = sstep(action_type="click", target_name="token-quota-upgrade-btn", suite="token_quota_upgrade",
                    post_check=lambda p: (is_visible_tid(p, "pricing-modal"), "pricing_from_quota"))
    if is_visible_tid(page, "pricing-close-btn"):
        sstep(action_type="click", target_name="pricing-close-btn", suite="pricing_close_after_quota")
    _rec(results, "s9_pricing_modal", bool(ok_v and ok_ent and ok_yr and ok_maint_close and ok_p_close and ok_tq_c and ok_tq_d and ok_tq_u),
         f"voucher={ok_v},ent={ok_ent},yr={ok_yr},maint={ok_maint_close},close={ok_p_close},tq={ok_tq_c}/{ok_tq_d}/{ok_tq_u}", t1)

    # Seed 1 completed order & sweep billing modal with orders populated
    seed_s9_completed_order(user_ctx["userId"], user_ctx["userEmail"], user_ctx["fullName"])
    sstep(action_type="click", target_name="sidebar-billing-btn", suite="billing_with_orders", wait_ms=600)
    sweeper.sweep(page, "*", "billing_modal_with_orders")
    sstep(action_type="click", target_name="billing-filter-completed-btn", suite="billing_orders_completed")
    sstep(action_type="click", target_name="billing-filter-expired-btn", suite="billing_orders_expired")
    sstep(action_type="click", target_name="sidebar-account-footer-close-btn", suite="billing_orders_close")
    cleanup_s9_orders()


def run_revoke_confirm_before_logout(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: Any,
) -> bool:
    sstep = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, target_screen="", **kw)
    if not is_visible_tid(page, "profile-modal"):
        sstep(action_type="click", target_name="sidebar-profile-btn", suite="profile_reopen_revoke_final", wait_ms=400)
    sstep(action_type="click", target_name="profile-tab-security-btn", suite="profile_sec_revoke_final")
    sstep(action_type="click", target_name="profile-revoke-sessions-btn", suite="profile_rev_open_final", wait_ms=300)
    ok = sstep(action_type="click", target_name="profile-revoke-confirm-btn", suite="profile_rev_confirm_final", wait_ms=700)
    if is_visible_tid(page, "profile-modal-close-btn"):
        sstep(action_type="click", target_name="profile-modal-close-btn", suite="profile_close_after_revoke")
    return ok
