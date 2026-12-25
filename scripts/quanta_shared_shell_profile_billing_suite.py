# -*- coding: utf-8 -*-
"""
Đợt 8 — Shard `shared_shell_profile_billing` (`s9`, account `usr-cap-s9-lec`):
  - app.global_ui (5): maintenance overlays, seasonal luckymoney (honest report ErrorBoundary)
  - app.header (12): desktop spotlight, particle toggle, support, pricing (free+active), mobile viewport
  - app.sidebar (16): nav buttons, workflow toggle, brand home, billing/profile triggers, social links, logout LAST
  - Gọi part2: profile.modal (24), profile.revoke_confirm_modal (3), public_profile.modal (9),
    billing.modal (9), pricing.modal (14), payment_qr.modal (7)
100% bước A1 đi qua `quanta_ui_step`. KHÔNG hardcode credential.
"""

from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List

from quanta_pipeline_driver import enable_quanta_turbo_mode, quanta_ui_step
from quanta_runner_core import is_visible_tid, login_lecturer
from quanta_shared_shell_profile_billing_part2_suite import (
    _rec,
    _set_sys_flags,
    run_billing_pricing_payment_suite,
    run_profile_and_public_suite,
    run_revoke_confirm_before_logout,
)
from quanta_shared_shell_profile_billing_seed import (
    S9_LEC_EMAIL,
    cleanup_s9_extra,
    seed_s9_forum_post,
    seed_s9_peer_user,
)


def _broadcast_theme(page: Any, theme_id: str) -> None:
    page.evaluate(
        """(tid) => {
            try { localStorage.setItem('quizgen_system_theme', tid); } catch {}
            try {
                const ch = new BroadcastChannel('quizgen_theme_channel');
                ch.postMessage({ type: 'THEME_CHANGED', themeId: tid, updatedBy: 'cap_s9', updatedAt: '2027-01-01' });
                ch.close();
            } catch {}
        }""",
        theme_id,
    )
    page.wait_for_timeout(320)


def _click_external_social_link(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: Any, tid: str,
) -> bool:
    """Click external social link qua Quanta pipeline nhưng đóng ngay popup tab để tránh treo."""
    popups: List[Any] = []

    def _on_popup(p: Any) -> None:
        popups.append(p)

    page.context.on("page", _on_popup)
    try:
        ok = quanta_ui_step(
            executor, page, user_ctx, ledger,
            action_type="click", target_name=tid, suite="sidebar_social",
            target_screen="dashboard", wait_ms=350,
        )
        for pop in popups:
            try:
                pop.close()
            except Exception:
                pass
        return ok
    finally:
        try:
            page.context.remove_listener("page", _on_popup)
        except Exception:
            pass


def _run_header_desktop_and_mobile(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: Any, sweeper: Any,
    results: List[Dict[str, Any]],
) -> None:
    sstep = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, target_screen="dashboard", **kw)
    t0 = time.perf_counter()
    page.set_viewport_size({"width": 1440, "height": 900})
    page.wait_for_timeout(250)
    sweeper.sweep(page, "*", "shell_desktop_header_sidebar")

    # Desktop spotlight search flow
    ok_sp_open = sstep(action_type="click", target_name="topheader-search-desktop-btn", suite="header_spotlight",
                       post_check=lambda p: (is_visible_tid(p, "topheader-spotlight-search-input"), "spotlight_open"))
    sweeper.sweep(page, "*", "header_spotlight_modal")
    ok_sp_type = sstep(action_type="type", target_name="topheader-spotlight-search-input", text="sinh đề", suite="header_spotlight")
    ok_sp_clr = sstep(action_type="click", target_name="topheader-spotlight-clear-btn", suite="header_spotlight")
    ok_sp_cls = sstep(action_type="click", target_name="topheader-spotlight-close-btn", suite="header_spotlight",
                      post_check=lambda p: (not is_visible_tid(p, "topheader-spotlight-search-input"), "spotlight_closed"))

    # Particle toggle (visible when theme != default; current DB theme is 'winter')
    ok_part = True
    if not is_visible_tid(page, "topheader-particle-toggle-btn"):
        _broadcast_theme(page, "winter")
    if is_visible_tid(page, "topheader-particle-toggle-btn"):
        ok_part = sstep(action_type="click", target_name="topheader-particle-toggle-btn", suite="header_particle")
        sstep(action_type="click", target_name="topheader-particle-toggle-btn", suite="header_particle_restore")

    # Support & FREE pricing button
    ok_sup = sstep(action_type="click", target_name="topheader-support-btn", suite="header_support", wait_ms=400)
    sstep(action_type="click", target_name="nav-dashboard-btn", suite="header_return_dash", wait_ms=300)
    ok_pr_free = sstep(action_type="click", target_name="topheader-pricing-free-btn", suite="header_pricing_free",
                       post_check=lambda p: (is_visible_tid(p, "pricing-modal"), "pricing_open_from_free"))
    if is_visible_tid(page, "pricing-close-btn"):
        sstep(action_type="click", target_name="pricing-close-btn", suite="header_pricing_free_close")

    # ACTIVE pricing badge (temporary HTTP 200 mock on subscription/my -> reload -> click -> unroute)
    sub_pat = "**/payment/subscription/my*"
    mock_sub = {
        "user_id": user_ctx["userId"], "plan_id": "plan_pro_monthly",
        "plan_code": "PRO_MONTH", "plan_name": "Gói PRO Giảng Viên (Tháng)",
        "status": "active", "is_free": False, "expires_at": "2027-01-31T00:00:00Z",
        "quotas": {"max_documents": 999999, "documents_used": 0, "max_questions_month": 999999, "questions_used_month": 0},
    }
    page.route(sub_pat, lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(mock_sub)))
    ok_pr_act = False
    try:
        page.reload(wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector('[data-testid="topheader-pricing-active-btn"]', timeout=15000)
        enable_quanta_turbo_mode(page)
        ok_pr_act = sstep(action_type="click", target_name="topheader-pricing-active-btn", suite="header_pricing_active",
                          post_check=lambda p: (is_visible_tid(p, "pricing-modal"), "pricing_open_from_active"))
        if is_visible_tid(page, "pricing-close-btn"):
            sstep(action_type="click", target_name="pricing-close-btn", suite="header_pricing_active_close")
    finally:
        page.unroute(sub_pat)
        page.reload(wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector('[data-testid="nav-dashboard-btn"]', timeout=15000)
        enable_quanta_turbo_mode(page)

    # Mobile viewport (390x844) -> search, refresh, menu drawer, close -> restore 1440x900
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(300)
    sweeper.sweep(page, "*", "shell_mobile_header")
    ok_mob_s = sstep(action_type="click", target_name="topheader-search-mobile-btn", suite="header_mobile_search",
                     post_check=lambda p: (is_visible_tid(p, "topheader-spotlight-close-btn"), "mob_spotlight_open"))
    if is_visible_tid(page, "topheader-spotlight-close-btn"):
        sstep(action_type="click", target_name="topheader-spotlight-close-btn", suite="header_mobile_search_close")

    ok_mob_m = sstep(action_type="click", target_name="topheader-mobile-menu-btn", suite="header_mobile_menu", wait_ms=350,
                     post_check=lambda p: (is_visible_tid(p, "sidebar-mobile-close-btn"), "mob_sidebar_open"))
    sweeper.sweep(page, "*", "shell_mobile_sidebar_open")
    ok_mob_c = sstep(action_type="click", target_name="sidebar-mobile-close-btn", suite="sidebar_mobile_close", wait_ms=250)

    # Mobile refresh triggers full reload
    ok_mob_r = False
    try:
        with page.expect_navigation(wait_until="domcontentloaded", timeout=15000):
            ok_mob_r = sstep(action_type="click", target_name="topheader-mobile-refresh-btn", suite="header_mobile_refresh", wait_ms=0)
        page.wait_for_selector('[data-testid="topheader-mobile-menu-btn"]', timeout=15000)
        enable_quanta_turbo_mode(page)
    except Exception:
        ok_mob_r = False
    page.set_viewport_size({"width": 1440, "height": 900})
    page.wait_for_timeout(300)
    _rec(results, "s9_app_header", bool(ok_sp_open and ok_sp_type and ok_sp_clr and ok_sp_cls and ok_part and ok_sup and ok_pr_free and ok_pr_act and ok_mob_s and ok_mob_m and ok_mob_c and ok_mob_r),
         f"spot={ok_sp_open}/{ok_sp_type}/{ok_sp_clr}/{ok_sp_cls},part={ok_part},sup={ok_sup},free={ok_pr_free},act={ok_pr_act},mob={ok_mob_s}/{ok_mob_m}/{ok_mob_c}/{ok_mob_r}", t0)


def _run_sidebar_and_global_ui(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: Any, sweeper: Any,
    results: List[Dict[str, Any]],
) -> None:
    sstep = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, target_screen="", **kw)
    t0 = time.perf_counter()

    # Block external social domains cleanly (abort, never HTTP 500)
    ext_pats = ("*://*.tiktok.com/**", "*://*.facebook.com/**", "*://*.youtube.com/**")
    for pat in ext_pats:
        page.context.route(pat, lambda r: r.abort("failed"))
    try:
        # Collapse & expand workflow accordion
        ok_wf = sstep(action_type="click", target_name="sidebar-workflow-toggle-btn", suite="sidebar_wf_collapse")
        sstep(action_type="click", target_name="sidebar-workflow-toggle-btn", suite="sidebar_wf_expand")

        ok_nav = all([
            sstep(action_type="click", target_name="nav-upload-btn", suite="sidebar_nav", wait_ms=350),
            sstep(action_type="click", target_name="nav-generate-btn", suite="sidebar_nav", wait_ms=350),
            sstep(action_type="click", target_name="nav-review-btn", suite="sidebar_nav", wait_ms=350),
            sstep(action_type="click", target_name="nav-bank-btn", suite="sidebar_nav", wait_ms=350),
            sstep(action_type="click", target_name="nav-forum-btn", suite="sidebar_nav", wait_ms=350),
            sstep(action_type="click", target_name="nav-qgroup-btn", suite="sidebar_nav", wait_ms=350),
            sstep(action_type="click", target_name="nav-dashboard-btn", suite="sidebar_nav", wait_ms=350),
            sstep(action_type="click", target_name="sidebar-brand-home-btn", suite="sidebar_home", wait_ms=300),
        ])
        ok_soc = all([
            _click_external_social_link(executor, page, user_ctx, ledger, "sidebar-social-tiktok-link"),
            _click_external_social_link(executor, page, user_ctx, ledger, "sidebar-social-facebook-link"),
            _click_external_social_link(executor, page, user_ctx, ledger, "sidebar-social-youtube-link"),
        ])
    finally:
        for pat in ext_pats:
            try:
                page.context.unroute(pat)
            except Exception:
                pass
    _rec(results, "s9_app_sidebar_nav", bool(ok_wf and ok_nav and ok_soc),
         f"wf={ok_wf},nav={ok_nav},social={ok_soc}", t0)

    # ── app.global_ui (5) — maintenance overlays + lucky money (ErrorBoundary unreachable honestly)
    t1 = time.perf_counter()
    _set_sys_flags(page, payments_enabled=True, forum_enabled=False, qgroup_enabled=False)
    sstep(action_type="click", target_name="nav-forum-btn", suite="maint_forum_nav", wait_ms=350)
    sweeper.sweep(page, "*", "maintenance_forum_overlay")
    ok_mf = sstep(action_type="click", target_name="maintenance-forum-back-btn", suite="maint_forum_back", wait_ms=300)

    sstep(action_type="click", target_name="nav-qgroup-btn", suite="maint_qgroup_nav", wait_ms=350)
    sweeper.sweep(page, "*", "maintenance_qgroup_overlay")
    ok_mq = sstep(action_type="click", target_name="maintenance-qgroup-back-btn", suite="maint_qgroup_back", wait_ms=300)
    _set_sys_flags(page, payments_enabled=True, forum_enabled=True, qgroup_enabled=True)

    # Seasonal Lucky Money modal (pure client BroadcastChannel theme switch, restored to 'winter')
    orig_theme = str(page.evaluate("() => localStorage.getItem('quizgen_system_theme') || 'winter'") or "winter")
    ok_lm_close = False
    ok_lm_claim = False
    try:
        _broadcast_theme(page, "default")
        page.evaluate("() => { try { localStorage.removeItem('quizgen_lucky_money_seen_2027'); } catch {} }")
        _broadcast_theme(page, "spring")
        page.wait_for_selector('[data-testid="theme-luckymoney-close-btn"]', timeout=5000)
        sweeper.sweep(page, "*", "theme_luckymoney_modal")
        ok_lm_close = sstep(action_type="click", target_name="theme-luckymoney-close-btn", suite="luckymoney_close", wait_ms=250)

        _broadcast_theme(page, "default")
        page.evaluate("() => { try { localStorage.removeItem('quizgen_lucky_money_seen_2027'); } catch {} }")
        _broadcast_theme(page, "spring")
        page.wait_for_selector('[data-testid="theme-luckymoney-claim-btn"]', timeout=5000)
        ok_lm_claim = sstep(action_type="click", target_name="theme-luckymoney-claim-btn", suite="luckymoney_claim", wait_ms=250)
    finally:
        _broadcast_theme(page, orig_theme)
    _rec(results, "s9_app_global_ui", bool(ok_mf and ok_mq and ok_lm_close and ok_lm_claim),
         f"maintForum={ok_mf},maintQG={ok_mq},lmClose={ok_lm_close},lmClaim={ok_lm_claim} (error-boundary-reload-btn intentionally unreachable)", t1)


def run_shared_shell_profile_billing_suite(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: Any, sweeper: Any,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    base_url = page.url.split("/?")[0].split("#")[0].rstrip("/")
    if not base_url.startswith("http"):
        base_url = "http://localhost:3000"
    try:
        seed_s9_peer_user()
        seed_s9_forum_post()

        _run_header_desktop_and_mobile(executor, page, user_ctx, ledger, sweeper, results)
        _run_sidebar_and_global_ui(executor, page, user_ctx, ledger, sweeper, results)
        run_billing_pricing_payment_suite(executor, page, user_ctx, ledger, sweeper, results)
        run_profile_and_public_suite(executor, page, user_ctx, ledger, sweeper, results)

        # LAST: revoke sessions confirm -> sidebar logout -> re-login (env pass only) -> topheader logout
        t_last = time.perf_counter()
        ok_rev_conf = run_revoke_confirm_before_logout(executor, page, user_ctx, ledger)
        ok_sb_out = quanta_ui_step(
            executor, page, user_ctx, ledger,
            action_type="click", target_name="sidebar-logout-btn", suite="sidebar_logout",
            target_screen="dashboard", wait_ms=600,
            post_check=lambda p: (is_visible_tid(p, "login-submit-btn"), "logged_out_sidebar"),
        )
        ok_th_out = False
        env_pass = os.environ.get("QUIZGEN_E2E_PASS", "")
        if env_pass:
            fresh_ctx = login_lecturer(page, base_url, S9_LEC_EMAIL, env_pass)
            enable_quanta_turbo_mode(page)
            ok_th_out = quanta_ui_step(
                executor, page, fresh_ctx, ledger,
                action_type="click", target_name="topheader-logout-btn", suite="topheader_logout",
                target_screen="dashboard", wait_ms=600,
                post_check=lambda p: (is_visible_tid(p, "login-submit-btn"), "logged_out_topheader"),
            )
        _rec(results, "s9_revoke_and_logout", bool(ok_rev_conf and ok_sb_out and ok_th_out),
             f"revokeConfirm={ok_rev_conf},sidebarLogout={ok_sb_out},topheaderLogout={ok_th_out}", t_last)
    finally:
        try:
            page.set_viewport_size({"width": 1440, "height": 900})
        except Exception:
            pass
        cleanup_s9_extra()
    return results
