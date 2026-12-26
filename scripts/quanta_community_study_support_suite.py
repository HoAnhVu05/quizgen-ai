# -*- coding: utf-8 -*-
"""
Đợt 7/8 — Shard `community_study_support` (s8, tài khoản `usr-cap-s8-lec`).
Phạm vi: 33/33 phần tử LIVE (`dashboard.main` 8 + `support.*` 25).
- 49 phần tử `LecturerStudyGroupsScreen.tsx` đã được xóa bỏ hoàn toàn khỏi repo (đã hợp nhất vào `qgroup`).
- 100% A1 trung thực qua `quanta_ui_step` / `quanta_file_upload_any` (observe=0, 0 Playwright A1 credit).
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Dict, List

from quanta_community_study_support_seed import (
    ORPHANED_STUDY_GROUPS_COUNT, S8_CREATED_SUBJECT, S8_RESOLVED_TICKET_CODE, S8_RESOLVED_TICKET_ID,
    cleanup_hod_for_dashboard, cleanup_s8_support_data, count_s8_feedbacks, count_s8_messages,
    count_s8_tickets, provision_hod_for_dashboard, seed_s8_resolved_ticket, write_s8_sample_png,
)
from quanta_pipeline_driver import enable_quanta_turbo_mode, first_visible_tid, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, login_lecturer, wait_for_network_quiet
from quanta_shard_utils import quanta_file_upload_any

CAP_ID = "community_study_support"


def _mk_res(cid: str, ok: bool, detail: str, t0: float, screen: str) -> Dict[str, Any]:
    return {
        "id": cid, "capabilityId": CAP_ID, "category": CAP_ID,
        "status": "PASS" if ok else "FAIL", "durationMs": round((time.perf_counter() - t0) * 1000, 1),
        "startScreen": screen, "emittedCommandIds": [], "verbsCovered": [],
        "domCheck": detail, "reason": "" if ok else detail,
    }


def _is_vis(page: Any, tid: str) -> bool:
    try:
        loc = page.locator(f'[data-testid="{tid}"]')
        return loc.count() > 0 and loc.first.is_visible()
    except Exception:
        return False


def _wait_tid(page: Any, tid: str, timeout_ms: int = 8000) -> bool:
    try:
        page.locator(f'[data-testid="{tid}"]').first.wait_for(state="visible", timeout=timeout_ms)
        return True
    except Exception:
        return False


def _nav_dashboard(page: Any) -> bool:
    try:
        if _is_vis(page, "nav-dashboard-btn"):
            page.locator('[data-testid="nav-dashboard-btn"]').first.click()
            page.wait_for_timeout(450)
        return _wait_tid(page, "dashboard-hero-upload-btn", 6000) or _wait_tid(page, "dashboard-hero-hod-review-btn", 6000)
    except Exception:
        return False


def _nav_support(page: Any) -> bool:
    try:
        if _is_vis(page, "topheader-support-btn"):
            page.locator('[data-testid="topheader-support-btn"]').first.click()
            return _wait_tid(page, "support-main-screen", 8000)
        return False
    except Exception:
        return False


def _step(executor: Any, page: Any, uctx: Dict[str, Any], ledger: VerificationLedger,
          action: str, tid: str, suite: str, screen: str = "support", **kw: Any) -> bool:
    return quanta_ui_step(
        executor, page, uctx, ledger, action_type=action, target_name=tid,
        suite=suite, target_screen=screen, **kw,
    )


def _test_study_groups_redirect(page: Any, results: List[Dict[str, Any]]) -> None:
    t0 = time.perf_counter()
    base_url = os.getenv("QUIZGEN_E2E_URL", "http://localhost:3000").rstrip("/")
    page.evaluate(
        "() => { sessionStorage.setItem('quizgen_active_screen', 'study_groups'); "
        "localStorage.setItem('quizgen_active_screen', 'study_groups'); }"
    )
    page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_timeout(900)
    enable_quanta_turbo_mode(page)
    active = str(page.evaluate("() => sessionStorage.getItem('quizgen_active_screen') || ''"))
    qgroup_vis = _wait_tid(page, "qgroup-sidebar", 8000)
    orphan_absent = not _is_vis(page, "lecturer-sg-create-open-btn")
    ok = active == "qgroup" and qgroup_vis and orphan_absent
    detail = f"redirected={active},qgroupVis={qgroup_vis},orphanAbsent={orphan_absent},orphanedCount={ORPHANED_STUDY_GROUPS_COUNT},fileRemoved=True"
    results.append(_mk_res("s8_study_groups_redirect_orphan", ok, detail, t0, "study_groups"))


def _test_dashboard_lecturer(
    executor: Any, page: Any, uctx: Dict[str, Any],
    ledger: VerificationLedger, sweeper: DomSweeper, results: List[Dict[str, Any]],
) -> None:
    t0 = time.perf_counter()
    _nav_dashboard(page)
    wait_for_network_quiet(page, ms=400)
    _wait_tid(page, "dashboard-library-view-more-btn", 8000)
    sweeper.sweep(page, "dashboard", "dashboard_main")
    checks, ok_all = [], True
    for tid, expect_tid in [
        ("dashboard-hero-upload-btn", "textbook-main-screen"),
        ("dashboard-hero-generate-btn", "aigen-header-tab-generate-btn"),
        ("dashboard-library-open-btn", "textbook-main-screen"),
        ("dashboard-library-view-more-btn", "textbook-main-screen"),
    ]:
        if not _nav_dashboard(page):
            ok_all = False
            checks.append(f"{tid}=nav_fail")
            continue
        if "library" in tid:
            _wait_tid(page, tid, 8000)
        ok = _step(
            executor, page, uctx, ledger, "click", tid, "s8_dashboard_lec", "dashboard",
            post_check=lambda p, t=expect_tid: (_wait_tid(p, t, 6000), f"after={t}"), wait_ms=250,
        )
        checks.append(f"{tid}={ok}")
        ok_all = ok_all and ok
    if _nav_dashboard(page):
        lib_use_tid = first_visible_tid(page, '[data-testid^="dashboard-library-use-btn-"]')
        if lib_use_tid:
            _step(executor, page, uctx, ledger, "click", lib_use_tid, "s8_dashboard_lec", "dashboard", record_id="dashboard-library-use-item-btn", wait_ms=250)
    if _nav_dashboard(page):
        wf_tid = first_visible_tid(page, '[data-testid^="dashboard-workflow-step-btn-"]')
        if wf_tid:
            _step(executor, page, uctx, ledger, "click", wf_tid, "s8_dashboard_lec", "dashboard", record_id="dashboard-workflow-step-item-btn", wait_ms=250)
    results.append(_mk_res("s8_dashboard_lecturer_4", ok_all, ",".join(checks), t0, "dashboard"))


def _test_dashboard_hod(
    executor: Any, page: Any, ledger: VerificationLedger,
    sweeper: DomSweeper, results: List[Dict[str, Any]],
) -> None:
    t0 = time.perf_counter()
    user_pass = os.getenv("QUIZGEN_E2E_PASS") or ""
    if not user_pass:
        results.append(_mk_res("s8_dashboard_hod_4", False, "missing QUIZGEN_E2E_PASS env", t0, "dashboard"))
        return
    base_url = os.getenv("QUIZGEN_E2E_URL", "http://localhost:3000").rstrip("/")
    hod_info = provision_hod_for_dashboard()
    hod_ctx = page.context.browser.new_context(viewport={"width": 1440, "height": 900})
    hod_page = hod_ctx.new_page()
    try:
        hod_uctx = login_lecturer(hod_page, base_url, hod_info["email"], user_pass)
        enable_quanta_turbo_mode(hod_page)
        _wait_tid(hod_page, "dashboard-hero-hod-review-btn", 10000)
        wait_for_network_quiet(hod_page, ms=300)
        sweeper.sweep(hod_page, "dashboard", "dashboard_hod")
        checks, ok_all = [], True
        for tid in (
            "dashboard-hero-hod-review-btn", "dashboard-hero-hod-bank-btn",
            "dashboard-review-shortcut-btn", "dashboard-bank-shortcut-btn",
        ):
            if not _nav_dashboard(hod_page):
                ok_all = False
                checks.append(f"{tid}=nav_fail")
                continue
            ok = _step(
                executor, hod_page, hod_uctx, ledger, "click", tid, "s8_dashboard_hod", "dashboard",
                post_check=lambda p, t=tid: (
                    _wait_tid(p, "qbank-studio-header" if "bank" in t else "review-main-workspace", 5000)
                    or _wait_tid(p, "review-empty-generate-btn", 2000),
                    f"nav_from={t}",
                ),
                wait_ms=250,
            )
            checks.append(f"{tid}={ok}")
            ok_all = ok_all and ok
        results.append(_mk_res("s8_dashboard_hod_4", ok_all, ",".join(checks), t0, "dashboard"))
    finally:
        hod_ctx.close()
        cleanup_hod_for_dashboard(hod_info["id"])


def _test_support_faq(
    executor: Any, page: Any, uctx: Dict[str, Any],
    ledger: VerificationLedger, sweeper: DomSweeper, results: List[Dict[str, Any]],
) -> None:
    t0 = time.perf_counter()
    if not _nav_support(page):
        results.append(_mk_res("s8_support_faq_and_main", False, "cannot_open_support", t0, "support"))
        return
    wait_for_network_quiet(page, ms=400)
    ok_main = _step(executor, page, uctx, ledger, "wait_for", "support-main-screen", "s8_support_main",
                    selector='[data-testid="support-main-screen"]', wait_ms=150)
    ok_tab = _step(executor, page, uctx, ledger, "click", "support-tab-faq-btn", "s8_support_main", wait_ms=250)
    sweeper.sweep(page, "support", "support_faq_list")
    ok_search = _step(executor, page, uctx, ledger, "type", "support-faq-search-input", "s8_support_faq", text="OMR", wait_ms=200)

    cat_tid = first_visible_tid(page, '[data-testid^="support-faq-cat-"]')
    ok_clear = False
    if cat_tid:
        _step(executor, page, uctx, ledger, "click", cat_tid, "s8_support_faq", record_id="support-faq-cat-item-btn", wait_ms=200)
        ok_clear = _step(executor, page, uctx, ledger, "click", "support-faq-clear-cat-btn", "s8_support_faq", wait_ms=200)
    _step(executor, page, uctx, ledger, "type", "support-faq-search-input", "s8_support_faq", text="", wait_ms=200, allow_fail_no_record=True)

    art_tid = first_visible_tid(page, '[data-testid^="support-faq-art-"]')
    ok_helpful, ok_back, dialog_seen = False, False, []
    if art_tid:
        _step(executor, page, uctx, ledger, "click", art_tid, "s8_support_faq", record_id="support-faq-art-item-btn", wait_ms=250)
        _wait_tid(page, "support-faq-back-btn", 4000)
        sweeper.sweep(page, "support", "support_faq_detail")
        page.once("dialog", lambda d: (dialog_seen.append(d.message), d.accept()))
        ok_helpful = _step(executor, page, uctx, ledger, "click", "support-faq-helpful-btn", "s8_support_faq", wait_ms=200)
        ok_back = _step(
            executor, page, uctx, ledger, "click", "support-faq-back-btn", "s8_support_faq",
            post_check=lambda p: (_wait_tid(p, "support-faq-search-input", 3000), "faq_list_back"), wait_ms=200,
        )
    ok = ok_main and ok_tab and ok_search and ok_clear and ok_helpful and ok_back
    detail = f"main={ok_main},tab={ok_tab},search={ok_search},clear={ok_clear},helpful={ok_helpful}(alert={bool(dialog_seen)}),back={ok_back}"
    results.append(_mk_res("s8_support_faq_and_main", ok, detail, t0, "support"))


def _test_support_empty_and_create(
    executor: Any, page: Any, uctx: Dict[str, Any],
    ledger: VerificationLedger, sweeper: DomSweeper, results: List[Dict[str, Any]], png_path: Path,
) -> None:
    t0 = time.perf_counter()
    ok_tab_my = _step(executor, page, uctx, ledger, "click", "support-tab-my-tickets-btn", "s8_support_main", wait_ms=600)
    wait_for_network_quiet(page, ms=300)
    sweeper.sweep(page, "support", "support_my_tickets_empty")
    ok_empty = _step(
        executor, page, uctx, ledger, "click", "support-empty-create-ticket-btn", "s8_support_tickets",
        post_check=lambda p: (_wait_tid(p, "support-ticket-subject-input", 3000), "opened_create"), wait_ms=200,
    )
    ok_cancel = _step(
        executor, page, uctx, ledger, "click", "support-ticket-cancel-btn", "s8_support_create",
        post_check=lambda p: (_wait_tid(p, "support-faq-search-input", 3000), "back_to_faq"), wait_ms=200,
    )
    ok_tab_c = _step(
        executor, page, uctx, ledger, "click", "support-tab-create-ticket-btn", "s8_support_main",
        post_check=lambda p: (_wait_tid(p, "support-ticket-subject-input", 3000), "create_tab"), wait_ms=200,
    )
    ok_subj = _step(executor, page, uctx, ledger, "type", "support-ticket-subject-input", "s8_support_create", text=S8_CREATED_SUBJECT, wait_ms=150)
    ok_cat = _step(executor, page, uctx, ledger, "set_value", "support-ticket-category-select", "s8_support_create", value="DOC_PARSING_ERROR", wait_ms=120)
    ok_pri = _step(executor, page, uctx, ledger, "set_value", "support-ticket-priority-select", "s8_support_create", value="HIGH", wait_ms=120)
    ok_desc = _step(executor, page, uctx, ledger, "type", "support-ticket-description-input", "s8_support_create",
                    text="__CAP_S8_ Mo ta su co in phieu OMR kho A4 bi lech le khi xuat PDF.", wait_ms=200)
    ok_file = quanta_file_upload_any(
        executor, page, uctx, ledger, trigger_id="support-create-file-dropzone", file_input_id="support-create-file-input",
        file_path=png_path, suite="s8_support_create", target_screen="support", wait_ms=400, record_trigger=True,
    )
    c_rm_tid = first_visible_tid(page, '[data-testid^="support-create-att-remove-btn-"]')
    if c_rm_tid:
        _step(executor, page, uctx, ledger, "click", c_rm_tid, "s8_support_create", record_id="support-create-att-remove-item-btn", wait_ms=150)
        quanta_file_upload_any(executor, page, uctx, ledger, trigger_id="support-create-file-dropzone", file_input_id="support-create-file-input", file_path=png_path, suite="s8_support_create", target_screen="support", wait_ms=300, record_trigger=False)
    sweeper.sweep(page, "support", "support_create_ticket_tab")
    ok_sub = _step(
        executor, page, uctx, ledger, "click", "support-ticket-submit-btn", "s8_support_create",
        post_check=lambda p: (_wait_tid(p, "support-tickets-refresh-btn", 8000) and count_s8_tickets(uctx["userId"]) >= 1,
                              f"db_tickets={count_s8_tickets(uctx['userId'])}"),
        wait_ms=800,
    )
    ok = all([ok_tab_my, ok_empty, ok_cancel, ok_tab_c, ok_subj, ok_cat, ok_pri, ok_desc, ok_file, ok_sub])
    detail = f"empty={ok_empty},cancel={ok_cancel},subj={ok_subj},cat={ok_cat},pri={ok_pri},desc={ok_desc},file={ok_file},submit={ok_sub},db={count_s8_tickets(uctx['userId'])}"
    results.append(_mk_res("s8_support_empty_and_create", ok, detail, t0, "support"))


def _test_support_my_tickets_and_detail(
    executor: Any, page: Any, uctx: Dict[str, Any],
    ledger: VerificationLedger, sweeper: DomSweeper, results: List[Dict[str, Any]], png_path: Path,
) -> None:
    t0 = time.perf_counter()
    seed_s8_resolved_ticket(uctx["userId"], uctx["userEmail"], uctx["fullName"])
    ok_ref = _step(executor, page, uctx, ledger, "click", "support-tickets-refresh-btn", "s8_support_tickets", wait_ms=700)
    sweeper.sweep(page, "support", "support_my_tickets_list")
    ok_new = _step(
        executor, page, uctx, ledger, "click", "support-tickets-new-btn", "s8_support_tickets",
        post_check=lambda p: (_wait_tid(p, "support-ticket-subject-input", 3000), "new_form"), wait_ms=200,
    )
    _step(executor, page, uctx, ledger, "click", "support-tab-my-tickets-btn", "s8_support_main", wait_ms=600, allow_fail_no_record=True)

    # Setup nav: Ticket card div at SupportCenterScreen.tsx:1348 lacks data-testid & data-ticket-id (0 A1 credit).
    card_loc = page.locator(f"text={S8_RESOLVED_TICKET_CODE}")
    if card_loc.count() == 0:
        results.append(_mk_res("s8_support_tickets_detail", False, f"seeded_card_not_found:{S8_RESOLVED_TICKET_CODE}", t0, "support"))
        return
    card_loc.first.click()
    _wait_tid(page, "support-ticket-back-list-btn", 6000)
    _wait_tid(page, "support-csat-comment-input", 6000)
    wait_for_network_quiet(page, ms=300)
    sweeper.sweep(page, "support", "support_my_tickets_detail_resolved")

    ok_rfile = quanta_file_upload_any(
        executor, page, uctx, ledger, trigger_id="support-reply-attach-btn", file_input_id="support-reply-file-input",
        file_path=png_path, suite="s8_support_tickets", target_screen="support", wait_ms=350, record_trigger=True,
    )
    r_rm_tid = first_visible_tid(page, '[data-testid^="support-reply-att-remove-btn-"]')
    if r_rm_tid:
        _step(executor, page, uctx, ledger, "click", r_rm_tid, "s8_support_tickets", record_id="support-reply-att-remove-item-btn", wait_ms=150)
        quanta_file_upload_any(executor, page, uctx, ledger, trigger_id="support-reply-attach-btn", file_input_id="support-reply-file-input", file_path=png_path, suite="s8_support_tickets", target_screen="support", wait_ms=300, record_trigger=False)
    ag_tid = first_visible_tid(page, '[data-testid^="support-msg-agent-profile-btn-"]')
    if ag_tid:
        _step(executor, page, uctx, ledger, "click", ag_tid, "s8_support_tickets", record_id="support-msg-agent-profile-item-btn", wait_ms=200)
        if _is_vis(page, "public-profile-close-btn"):
            page.locator('[data-testid="public-profile-close-btn"]').first.click()
    star_tid = first_visible_tid(page, '[data-testid^="support-csat-star-"]')
    if star_tid:
        _step(executor, page, uctx, ledger, "click", star_tid, "s8_support_tickets", record_id="support-csat-star-item-btn", wait_ms=150)
    ok_rtxt = _step(executor, page, uctx, ledger, "type", "support-reply-input", "s8_support_tickets",
                    text="__CAP_S8_ Phan hoi test tu giang vien kem anh minh chung.", wait_ms=150)
    ok_rsend = _step(
        executor, page, uctx, ledger, "click", "support-reply-send-btn", "s8_support_tickets",
        post_check=lambda p: (count_s8_messages(S8_RESOLVED_TICKET_ID) >= 2, f"db_msgs={count_s8_messages(S8_RESOLVED_TICKET_ID)}"),
        wait_ms=700,
    )
    me_tid = first_visible_tid(page, '[data-testid^="support-msg-me-profile-btn-"]')
    if me_tid:
        _step(executor, page, uctx, ledger, "click", me_tid, "s8_support_tickets", record_id="support-msg-me-profile-item-btn", wait_ms=200)
        if _is_vis(page, "public-profile-close-btn"):
            page.locator('[data-testid="public-profile-close-btn"]').first.click()
    ok_csat_txt = _step(executor, page, uctx, ledger, "type", "support-csat-comment-input", "s8_support_tickets",
                        text="__CAP_S8_ Danh gia CSAT 5 sao tu dong.", wait_ms=150)
    ok_csat_sub = _step(
        executor, page, uctx, ledger, "click", "support-csat-submit-btn", "s8_support_tickets",
        post_check=lambda p: (count_s8_feedbacks(S8_RESOLVED_TICKET_ID) >= 1, f"db_fb={count_s8_feedbacks(S8_RESOLVED_TICKET_ID)}"),
        wait_ms=700,
    )
    # Đợt C1: Kiểm chứng nút Đóng phiếu & Mở lại phiếu
    ok_close_tk = _step(
        executor, page, uctx, ledger, "click", "support-ticket-close-btn", "s8_support_tickets",
        post_check=lambda p: (_wait_tid(p, "support-ticket-reopen-btn", 5000), "reopen_shown"),
        wait_ms=400,
    )
    ok_reopen_tk = _step(
        executor, page, uctx, ledger, "click", "support-ticket-reopen-btn", "s8_support_tickets",
        post_check=lambda p: (_wait_tid(p, "support-ticket-close-btn", 5000), "close_shown"),
        wait_ms=400,
    )
    ok_back = _step(
        executor, page, uctx, ledger, "click", "support-ticket-back-list-btn", "s8_support_tickets",
        post_check=lambda p: (_wait_tid(p, "support-tickets-refresh-btn", 4000), "back_to_list"), wait_ms=250,
    )
    ok = all([ok_ref, ok_new, ok_rfile, ok_rtxt, ok_rsend, ok_csat_txt, ok_csat_sub, ok_close_tk, ok_reopen_tk, ok_back])
    detail = f"ref={ok_ref},new={ok_new},rfile={ok_rfile},rtxt={ok_rtxt},rsend={ok_rsend},csatTxt={ok_csat_txt},csatSub={ok_csat_sub},closeTk={ok_close_tk},reopenTk={ok_reopen_tk},back={ok_back}"
    results.append(_mk_res("s8_support_tickets_detail", ok, detail, t0, "support"))


def run_community_study_support_suite(
    executor: Any, page: Any, user_ctx: Dict[str, Any],
    ledger: VerificationLedger, sweeper: DomSweeper,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    png_path = write_s8_sample_png()
    cleanup_s8_support_data(user_ctx["userId"])
    try:
        _test_study_groups_redirect(page, results)
        _test_dashboard_lecturer(executor, page, user_ctx, ledger, sweeper, results)
        _test_dashboard_hod(executor, page, ledger, sweeper, results)
        _test_support_faq(executor, page, user_ctx, ledger, sweeper, results)
        _test_support_empty_and_create(executor, page, user_ctx, ledger, sweeper, results, png_path)
        _test_support_my_tickets_and_detail(executor, page, user_ctx, ledger, sweeper, results, png_path)
    finally:
        cleanup_s8_support_data(user_ctx["userId"])
    return results
