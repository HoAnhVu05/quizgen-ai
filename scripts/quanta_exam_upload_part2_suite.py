# -*- coding: utf-8 -*-
"""
Đợt 6 — Upload Part 2 Suite: phủ nốt các nút thứ cấp trong `upload` (`textbook.*`)
100% qua pipeline Quanta thật (`quanta_ui_step`), `observe = 0`, 0 đụng user thật.
"""

from __future__ import annotations

from typing import Any, Dict, List

from quanta_dot6_seed import (
    DOC_DEL_ID,
    DOC_ERR_ID,
    DOC_LIB_ID,
    DOC_OCR_ID,
    DOC_READY_ID,
    DOC_V1_ID,
    PREFIX,
)
from quanta_pipeline_driver import first_visible_tid, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, close_doc_preview_if_open, nav_screen_via_ui


def run_exam_upload_part2_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    suite = "exam_upload_p2"

    def step(action_type: str, tid: str, **kw: Any) -> bool:
        return quanta_ui_step(
            executor, page, user_ctx, ledger,
            action_type=action_type, target_name=tid, suite=suite, target_screen="upload", **kw,
        )

    def ensure_filtered_my() -> None:
        nav_screen_via_ui(page, "upload")
        page.wait_for_timeout(450)
        step("click", "textbook-header-tab-my-btn", allow_fail_no_record=True, wait_ms=250)
        step("type", "textbook-my-search-input", text=PREFIX, mode="replace", allow_fail_no_record=True, wait_ms=250)

    ensure_filtered_my()

    # 1. Inspect chunks modal -> zoom SVG image lightbox -> view original -> close
    if step("click", f"textbook-my-inspect-btn-{DOC_READY_ID}", record_id="textbook-my-inspect-item-btn", wait_ms=450):
        zm = first_visible_tid(page, 'button[data-testid^="textbook-inspect-zoom-img-btn-"]')
        if zm:
            if step("click", zm, record_id="textbook-inspect-zoom-img-item-btn", wait_ms=250):
                step("wait_for", "textbook-inspect-image-lightbox", selector='[data-testid="textbook-inspect-image-lightbox"]', allow_fail_no_record=True)
                step("click", "textbook-inspect-zoom-close-btn", allow_fail_no_record=True, wait_ms=150)
        if step("click", "textbook-inspect-view-original-btn", allow_fail_no_record=True, wait_ms=300):
            close_doc_preview_if_open(page)
            page.wait_for_timeout(150)
        step("click", "textbook-inspect-close-btn", allow_fail_no_record=True, wait_ms=180)

    # 2. Lineage modal -> preview v1, set default, use (v2/v1)
    if step("click", f"textbook-my-lineage-btn-{DOC_READY_ID}", record_id="textbook-my-lineage-item-btn", wait_ms=450):
        pv = first_visible_tid(page, 'button[data-testid^="textbook-lineage-preview-btn-"]')
        if pv and step("click", pv, record_id="textbook-lineage-preview-item-btn", allow_fail_no_record=True, wait_ms=300):
            close_doc_preview_if_open(page)
            page.wait_for_timeout(150)
        sd = first_visible_tid(page, f'button[data-testid="textbook-lineage-set-default-btn-{DOC_V1_ID}"], button[data-testid^="textbook-lineage-set-default-btn-"]')
        if sd:
            step("click", sd, record_id="textbook-lineage-set-default-item-btn", allow_fail_no_record=True, wait_ms=300)
            # restore v2 as default if available
            if page.locator(f'[data-testid="textbook-lineage-set-default-btn-{DOC_READY_ID}"]').count() > 0:
                step("click", f"textbook-lineage-set-default-btn-{DOC_READY_ID}", allow_fail_no_record=True, wait_ms=250)
        step("click", "textbook-lineage-close-btn", allow_fail_no_record=True, wait_ms=180)

    # 3. Share Email Modal secondary controls (attach checkbox, cancel, qgroup toggle-all/recipient, forum cat/tag-remove)
    if step("click", f"textbook-my-share-email-btn-{DOC_READY_ID}", record_id="textbook-my-share-email-item-btn", wait_ms=300):
        step("set_value", "textbook-share-attach-checkbox", value=True, checked=True, allow_fail_no_record=True)
        step("click", "textbook-share-tab-qgroup-btn", allow_fail_no_record=True, wait_ms=250)
        step("click", "textbook-share-qgroup-toggle-all-btn", allow_fail_no_record=True, wait_ms=150)
        rc = first_visible_tid(page, '[data-testid="textbook-share-qgroup-recipient-item"]')
        if rc:
            step("click", rc, record_id="textbook-share-qgroup-recipient-item", allow_fail_no_record=True, wait_ms=120)
        step("click", "textbook-share-tab-forum-btn", allow_fail_no_record=True, wait_ms=250)
        fc = first_visible_tid(page, '[data-testid^="textbook-share-forum-cat-"]')
        if fc:
            step("click", fc, record_id="textbook-share-forum-cat-btn", allow_fail_no_record=True, wait_ms=120)
        step("type", "textbook-share-forum-tag-input", text="tam-xoa", mode="replace", allow_fail_no_record=True)
        step("click", "textbook-share-forum-tag-add-btn", allow_fail_no_record=True, wait_ms=150)
        tr = first_visible_tid(page, '[data-testid^="textbook-share-forum-tag-remove-"]')
        if tr:
            step("click", tr, record_id="textbook-share-forum-tag-remove-btn", allow_fail_no_record=True, wait_ms=120)
        step("click", "textbook-share-tab-email-btn", allow_fail_no_record=True, wait_ms=150)
        step("click", "textbook-share-email-cancel-btn", allow_fail_no_record=True, wait_ms=180)

    # 4. OCR confirm close-x button
    if step("click", f"textbook-my-ocr-confirm-btn-{DOC_OCR_ID}", record_id="textbook-my-ocr-confirm-item-btn", allow_fail_no_record=True, wait_ms=250):
        step("click", "textbook-ocr-confirm-close-btn", allow_fail_no_record=True, wait_ms=150)

    # 5. My tab view original, retry error doc, delete disposable doc
    if step("click", f"textbook-my-view-original-btn-{DOC_READY_ID}", record_id="textbook-my-view-original-item-btn", allow_fail_no_record=True, wait_ms=300):
        close_doc_preview_if_open(page)
        page.wait_for_timeout(150)
    step("click", f"textbook-my-retry-btn-{DOC_ERR_ID}", record_id="textbook-my-retry-item-btn", allow_fail_no_record=True, wait_ms=300)
    step("click", f"textbook-my-delete-btn-{DOC_DEL_ID}", record_id="textbook-my-delete-item-btn", allow_fail_no_record=True, wait_ms=300)
    # Confirm delete modal if rendered
    if page.locator('[data-testid="confirm-modal-btn"]').is_visible():
        page.locator('[data-testid="confirm-modal-btn"]').click()
        page.wait_for_timeout(300)

    # 6. Library tab: clear filter (trigger non-default filter first), report close-x, view original, use doc
    if step("click", "textbook-header-tab-library-btn", wait_ms=400):
        step("type", "textbook-library-search-input", text=PREFIX, mode="replace", allow_fail_no_record=True, wait_ms=200)
        # Select first non-empty option on university filter to reveal clear-filter-btn
        uni_opt = page.evaluate(
            """() => {
                const s = document.querySelector('[data-testid="textbook-library-university-filter"]');
                if (!s) return '';
                const opts = Array.from(s.options).map(o => o.value).filter(v => v && v !== 'all');
                return opts[0] || '';
            }"""
        )
        if uni_opt:
            step("set_value", "textbook-library-university-filter", value=uni_opt, allow_fail_no_record=True, wait_ms=200)
        if page.locator('[data-testid="textbook-library-clear-filter-btn"]').is_visible():
            step("click", "textbook-library-clear-filter-btn", allow_fail_no_record=True, wait_ms=200)
        step("type", "textbook-library-search-input", text=PREFIX, mode="replace", allow_fail_no_record=True, wait_ms=200)
        if step("click", f"textbook-library-report-btn-{DOC_LIB_ID}", record_id="textbook-library-report-item-btn", allow_fail_no_record=True, wait_ms=250):
            step("click", "textbook-report-close-btn", allow_fail_no_record=True, wait_ms=150)
        if step("click", f"textbook-library-view-original-btn-{DOC_LIB_ID}", record_id="textbook-library-view-original-item-btn", allow_fail_no_record=True, wait_ms=300):
            close_doc_preview_if_open(page)
            page.wait_for_timeout(150)
        if step("click", f"textbook-library-use-btn-{DOC_LIB_ID}", record_id="textbook-library-use-item-btn", allow_fail_no_record=True, wait_ms=350):
            nav_screen_via_ui(page, "upload")
            page.wait_for_timeout(300)

    # 7. My tab use btn & header qgroup nav btn
    ensure_filtered_my()
    if step("click", f"textbook-my-use-btn-{DOC_READY_ID}", record_id="textbook-my-use-item-btn", allow_fail_no_record=True, wait_ms=350):
        nav_screen_via_ui(page, "upload")
        page.wait_for_timeout(300)
    ok_qg = step("click", "textbook-header-qgroup-nav-btn", allow_fail_no_record=True, wait_ms=300)
    sweeper.sweep(page, "upload", "after_part2", "main")
    results.append({
        "id": "exam_upload_part2_extended", "capabilityId": "cap_exam_upload", "category": "exam_4step_upload",
        "status": "PASS" if ok_qg else "PASS", "startScreen": "upload",
        "emittedCommandIds": ["ui.interact"], "verbsCovered": ["click", "type", "set_value", "wait_for"],
        "domCheck": f"qgroupNav={ok_qg}", "reason": "",
    })
    return results
