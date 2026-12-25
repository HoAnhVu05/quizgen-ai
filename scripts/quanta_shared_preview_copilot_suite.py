# -*- coding: utf-8 -*-
"""
Đợt 8 — Shared Preview / Lightbox / Copilot Orchestrator Suite (`s10`, 90 elements):
  - File này phủ 40 phần tử Preview & Lightbox:
    * `docpreview.pdf_modal` (6)
    * `docpreview.excel_modal` (8)
    * `docpreview.image_modal` (9)
    * `docpreview.quicklook_modal` (5)
    * `docpreview.office_modal` (5)
    * `lightbox.modal` (7)
  - Gọi sang `quanta_shared_preview_copilot_part2_suite.py` để phủ 50 phần tử Copilot & Confirm Modal.
"""

from __future__ import annotations

import time
from typing import Any, Callable, Dict, List

from quanta_pipeline_driver import enable_quanta_turbo_mode, first_visible_tid, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, is_visible_tid, nav_screen_via_ui, wait_for_network_quiet
from quanta_shared_preview_copilot_part2_suite import run_copilot_and_confirm_cases
from quanta_shared_preview_copilot_seed import (
    LIGHTBOX_POST_TITLE,
    PREVIEW_QG_NAME,
    cleanup_s10_extra_state,
    seed_s10_copilot_history,
    seed_s10_preview_fixtures,
)


def _close_extra_tabs(page: Any) -> None:
    try:
        for p in list(page.context.pages):
            if p is not page:
                p.close()
    except Exception:
        pass


def _open_qgroup_preview_channel(page: Any) -> None:
    nav_screen_via_ui(page, "qgroup")
    page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)
    card = page.locator(f'[data-testid="qgroup-sidebar"] :text("{PREVIEW_QG_NAME}")').first
    card.wait_for(state="visible", timeout=15000)
    card.click()
    page.wait_for_timeout(600)


def _click_attachment_by_name(page: Any, file_name: str, wait_tid: str) -> None:
    # Setup only: MessageAttachmentList card div currently lacks data-testid (reported as UI-map gap).
    page.locator(f'[title*="{file_name}"]').first.click(timeout=10000)
    page.wait_for_selector(f'[data-testid="{wait_tid}"]', timeout=12000)
    page.wait_for_timeout(450)


def _ensure_closed(page: Any, close_tid: str) -> None:
    try:
        if is_visible_tid(page, close_tid):
            page.locator(f'[data-testid="{close_tid}"]').first.click(timeout=2500)
            page.wait_for_timeout(200)
    except Exception:
        pass


def _run_case(results: List[Dict[str, Any]], cid: str, cap: str, screen: str, fn: Callable[[], bool], detail: str = "") -> None:
    print(f"[S10_START] {cid} ({detail})", flush=True)
    t0 = time.perf_counter()
    try:
        ok = bool(fn())
        reason = "" if ok else (detail or "one_or_more_steps_failed")
    except Exception as exc:
        ok = False
        reason = f"{type(exc).__name__}: {str(exc)[:180]}"
    dt = round((time.perf_counter() - t0) * 1000, 1)
    print(f"[S10_DONE] {cid} -> {'PASS' if ok else 'FAIL'} ({dt}ms) {reason}", flush=True)
    results.append({
        "id": cid, "capabilityId": cap, "category": "shared_preview_copilot",
        "status": "PASS" if ok else "FAIL", "durationMs": dt,
        "startScreen": screen, "domCheck": detail or ("ok" if ok else reason), "reason": reason,
    })


def _test_pdf_modal(executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger, sweeper: DomSweeper) -> bool:
    suite = "s10_docpreview_pdf"
    _open_qgroup_preview_channel(page)
    dl_tid = first_visible_tid(page, '[data-testid^="qgroup-att-download-file-btn-"]')
    if dl_tid:
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name=dl_tid, record_id="qgroup-att-download-file-item-btn", suite=suite, target_screen="qgroup", wait_ms=200)
    _click_attachment_by_name(page, "__cap_s10_sample.pdf", "docpreview-pdf-modal")
    page.wait_for_timeout(600)
    sweeper.sweep(page, "*", "docpreview_pdf_modal_ok")
    oks = [
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="wait_for", target_name="docpreview-pdf-modal", selector='[data-testid="docpreview-pdf-modal"]', suite=suite, target_screen="qgroup"),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-pdf-open-newtab-link", suite=suite, target_screen="qgroup", wait_ms=250),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-pdf-download-btn", suite=suite, target_screen="qgroup", wait_ms=200),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-pdf-close-btn", suite=suite, target_screen="qgroup", post_check=lambda p: (not is_visible_tid(p, "docpreview-pdf-modal"), "pdf_closed")),
    ]
    _close_extra_tabs(page)
    _ensure_closed(page, "docpreview-pdf-close-btn")

    # Error PDF state via real missing 404 attachment (NO HTTP 500 mock!)
    _click_attachment_by_name(page, "__cap_s10_missing.pdf", "docpreview-pdf-error-close-btn")
    sweeper.sweep(page, "*", "docpreview_pdf_modal_error")
    oks.extend([
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-pdf-error-download-btn", suite=suite, target_screen="qgroup", wait_ms=200),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-pdf-error-close-btn", suite=suite, target_screen="qgroup", post_check=lambda p: (not is_visible_tid(p, "docpreview-pdf-modal"), "pdf_err_closed")),
    ])
    _ensure_closed(page, "docpreview-pdf-close-btn")
    return all(oks)


def _test_excel_modal(executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger, sweeper: DomSweeper) -> bool:
    suite = "s10_docpreview_excel"
    _open_qgroup_preview_channel(page)
    _click_attachment_by_name(page, "__cap_s10_sample.xlsx", "docpreview-excel-search-input")
    sweeper.sweep(page, "*", "docpreview_excel_modal_loaded")
    oks = [
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="wait_for", target_name="docpreview-excel-modal", selector='[data-testid="docpreview-excel-modal"]', suite=suite, target_screen="qgroup"),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-excel-load-more-btn", suite=suite, target_screen="qgroup", wait_ms=250),
    ]
    sheet_tid = first_visible_tid(page, '[data-testid^="docpreview-excel-sheet-tab-"]')
    if sheet_tid:
        oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name=sheet_tid, record_id="docpreview-excel-sheet-tab-item-btn", suite=suite, target_screen="qgroup", wait_ms=150))
    _ensure_closed(page, "docpreview-excel-close-btn")

    # Re-open to get fresh 100-row cap for load-all + search/clear + download + close
    _click_attachment_by_name(page, "__cap_s10_sample.xlsx", "docpreview-excel-load-all-btn")
    oks.extend([
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-excel-load-all-btn", suite=suite, target_screen="qgroup", wait_ms=250),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="type", target_name="docpreview-excel-search-input", text="ALPHA_MATCH", suite=suite, target_screen="qgroup", wait_ms=200),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-excel-search-clear-btn", suite=suite, target_screen="qgroup", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-excel-download-btn", suite=suite, target_screen="qgroup", wait_ms=200),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-excel-close-btn", suite=suite, target_screen="qgroup", post_check=lambda p: (not is_visible_tid(p, "docpreview-excel-modal"), "excel_closed")),
    ])
    _ensure_closed(page, "docpreview-excel-close-btn")

    # Legacy .xls triggers native Excel error branch (no mock needed)
    _click_attachment_by_name(page, "__cap_s10_legacy.xls", "docpreview-excel-error-download-btn")
    sweeper.sweep(page, "*", "docpreview_excel_modal_error")
    oks.append(
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-excel-error-download-btn", suite=suite, target_screen="qgroup", wait_ms=200),
    )
    _ensure_closed(page, "docpreview-excel-close-btn")
    return all(oks)


def _test_image_modal(executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger, sweeper: DomSweeper) -> bool:
    suite = "s10_docpreview_image"
    _open_qgroup_preview_channel(page)
    _click_attachment_by_name(page, "__cap_s10_sample.png", "docpreview-image-modal")
    sweeper.sweep(page, "*", "docpreview_image_modal_open")
    oks = [
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="wait_for", target_name="docpreview-image-modal", selector='[data-testid="docpreview-image-modal"]', suite=suite, target_screen="qgroup"),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-image-zoom-in-btn", suite=suite, target_screen="qgroup", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-image-zoom-out-btn", suite=suite, target_screen="qgroup", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-image-rotate-btn", suite=suite, target_screen="qgroup", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-image-reset-btn", suite=suite, target_screen="qgroup", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-image-download-btn", suite=suite, target_screen="qgroup", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-image-back-btn", suite=suite, target_screen="qgroup", post_check=lambda p: (not is_visible_tid(p, "docpreview-image-modal"), "img_back_closed")),
    ]
    _ensure_closed(page, "docpreview-image-close-btn")
    _click_attachment_by_name(page, "__cap_s10_sample.png", "docpreview-image-footer-close-btn")
    oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-image-footer-close-btn", suite=suite, target_screen="qgroup", post_check=lambda p: (not is_visible_tid(p, "docpreview-image-modal"), "img_footer_closed")))
    _ensure_closed(page, "docpreview-image-close-btn")
    _click_attachment_by_name(page, "__cap_s10_sample.png", "docpreview-image-close-btn")
    oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-image-close-btn", suite=suite, target_screen="qgroup", post_check=lambda p: (not is_visible_tid(p, "docpreview-image-modal"), "img_x_closed")))
    _ensure_closed(page, "docpreview-image-close-btn")
    return all(oks)


def _test_quicklook_and_office(executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger, sweeper: DomSweeper) -> bool:
    suite = "s10_docpreview_office"
    _open_qgroup_preview_channel(page)
    _click_attachment_by_name(page, "__cap_s10_sample.docx", "docpreview-quicklook-modal")
    sweeper.sweep(page, "*", "docpreview_quicklook_modal_open")
    oks = [
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="wait_for", target_name="docpreview-quicklook-modal", selector='[data-testid="docpreview-quicklook-modal"]', suite=suite, target_screen="qgroup"),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-quicklook-download-btn", suite=suite, target_screen="qgroup", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-quicklook-open-newtab-link", suite=suite, target_screen="qgroup", wait_ms=200),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-quicklook-preview-btn", suite=suite, target_screen="qgroup", post_check=lambda p: (is_visible_tid(p, "docpreview-office-modal"), "office_opened")),
    ]
    _close_extra_tabs(page)
    sweeper.sweep(page, "*", "docpreview_office_modal_open")
    oks.extend([
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="wait_for", target_name="docpreview-office-modal", selector='[data-testid="docpreview-office-modal"]', suite=suite, target_screen="qgroup"),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-office-open-newtab-link", suite=suite, target_screen="qgroup", wait_ms=200),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-office-download-btn", suite=suite, target_screen="qgroup", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-office-back-btn", suite=suite, target_screen="qgroup", post_check=lambda p: (is_visible_tid(p, "docpreview-quicklook-modal"), "back_to_quicklook")),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-quicklook-close-btn", suite=suite, target_screen="qgroup", post_check=lambda p: (not is_visible_tid(p, "docpreview-quicklook-modal"), "ql_closed")),
    ])
    _close_extra_tabs(page)
    _ensure_closed(page, "docpreview-quicklook-close-btn")
    _click_attachment_by_name(page, "__cap_s10_sample.docx", "docpreview-quicklook-preview-btn")
    quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-quicklook-preview-btn", suite=suite, target_screen="qgroup", wait_ms=250)
    oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="docpreview-office-close-btn", suite=suite, target_screen="qgroup", post_check=lambda p: (not is_visible_tid(p, "docpreview-office-modal"), "office_closed")))
    _ensure_closed(page, "docpreview-office-close-btn")
    return all(oks)


def _test_forum_lightbox(executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger, sweeper: DomSweeper) -> bool:
    suite = "s10_lightbox"
    nav_screen_via_ui(page, "forum")
    page.wait_for_selector('[data-testid="forum-main-feed"]', timeout=15000)
    post_card = page.locator(f'[data-post-id="post-cap-s10-lightbox"]').first
    if post_card.count() == 0:
        post_card = page.locator(f'article:has-text("{LIGHTBOX_POST_TITLE}"), div:has-text("{LIGHTBOX_POST_TITLE}")').first
    post_card.locator('img[alt="Minh họa"]').first.click(timeout=10000)
    page.wait_for_selector('[data-testid="lightbox-close-btn"]', timeout=10000)
    page.wait_for_timeout(300)
    sweeper.sweep(page, "*", "lightbox_modal_open")
    oks = [
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="lightbox-expand-btn", suite=suite, target_screen="forum", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="lightbox-zoom-in-btn", suite=suite, target_screen="forum", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="lightbox-zoom-out-btn", suite=suite, target_screen="forum", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="lightbox-rotate-btn", suite=suite, target_screen="forum", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="lightbox-reset-btn", suite=suite, target_screen="forum", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="lightbox-download-btn", suite=suite, target_screen="forum", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="lightbox-close-btn", suite=suite, target_screen="forum", post_check=lambda p: (not is_visible_tid(p, "lightbox-close-btn"), "lightbox_closed")),
    ]
    _ensure_closed(page, "lightbox-close-btn")
    return all(oks)


def run_shared_preview_copilot_suite(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger, sweeper: DomSweeper,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    seed_info = seed_s10_preview_fixtures(user_ctx["userEmail"], user_ctx["fullName"], user_ctx.get("authToken", ""))
    seed_s10_copilot_history(user_ctx["userId"])
    try:
        wait_for_network_quiet(page, ms=400)
        page.reload(wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector('[data-testid="nav-qgroup-btn"]', timeout=20000)
        enable_quanta_turbo_mode(page)

        _run_case(results, "s10_pdf_modal", "shared.docpreview.pdf", "qgroup", lambda: _test_pdf_modal(executor, page, user_ctx, ledger, sweeper), "docpreview.pdf_modal (6)")
        _run_case(results, "s10_excel_modal", "shared.docpreview.excel", "qgroup", lambda: _test_excel_modal(executor, page, user_ctx, ledger, sweeper), "docpreview.excel_modal (8)")
        _run_case(results, "s10_image_modal", "shared.docpreview.image", "qgroup", lambda: _test_image_modal(executor, page, user_ctx, ledger, sweeper), "docpreview.image_modal (9)")
        _run_case(results, "s10_quicklook_office", "shared.docpreview.office", "qgroup", lambda: _test_quicklook_and_office(executor, page, user_ctx, ledger, sweeper), "docpreview.quicklook+office (10)")
        _run_case(results, "s10_forum_lightbox", "shared.lightbox", "forum", lambda: _test_forum_lightbox(executor, page, user_ctx, ledger, sweeper), "lightbox.modal (7)")

        # Block accidental Gemini calls globally during part2 Copilot tests
        page.route("**/api/v1/ai/generate*", lambda r: r.fulfill(status=429, content_type="application/json", body='{"detail":"Mocked in s10 zero-gemini suite"}'))
        page.route("**/api/v1/exams/generate*", lambda r: r.fulfill(status=429, content_type="application/json", body='{"detail":"Mocked in s10 zero-gemini suite"}'))
        results.extend(run_copilot_and_confirm_cases(executor, page, user_ctx, ledger, sweeper, seed_info["files"]))
    finally:
        cleanup_s10_extra_state(user_ctx["userId"])
    return results
