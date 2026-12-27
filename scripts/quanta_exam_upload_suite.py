# -*- coding: utf-8 -*-
"""
Đợt 6 — Suite Bước 1 (`upload`: 95 phần tử `textbook.*`).
100% qua pipeline Quanta thật (`quanta_ui_step`, `quanta_file_upload_step`), 0 Gemini quota.
Chạy hoàn toàn trên dữ liệu seed cô lập (`doc-cap-pw-*`, `@cap-pw.local`), 0 đụng user thật.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

from quanta_dot6_seed import (
    DOC_ERR_ID,
    DOC_EXTRACT_ID,
    DOC_FLAGGED_ID,
    DOC_LIB_ID,
    DOC_OCR_ID,
    DOC_READY_ID,
    PREFIX,
    write_sample_pdf,
)
from quanta_pipeline_driver import quanta_file_upload_step, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, nav_screen_via_ui


def _step(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    action_type: str,
    tid: str,
    suite: str = "exam_upload",
    **kw: Any,
) -> bool:
    return quanta_ui_step(
        executor, page, user_ctx, ledger,
        action_type=action_type, target_name=tid, suite=suite, target_screen="upload", **kw,
    )


def _check_doc_id_attr(page: Any, root_sel: str) -> Dict[str, Any]:
    return page.evaluate(
        """(sel) => {
            const items = Array.from(document.querySelectorAll(sel));
            const withId = items.filter((el) => Boolean(el.getAttribute('data-doc-id')));
            return { total: items.length, withId: withId.length };
        }""",
        root_sel,
    )


def run_exam_upload_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
    seed_info: Dict[str, Any],
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    suite = "exam_upload"
    peer_email = str(seed_info.get("peerEmail") or "__cap_pw_peer@cap-pw.local")

    def rec(cid: str, ok: bool, detail: str = "") -> None:
        results.append({
            "id": cid, "capabilityId": "cap_exam_upload", "category": "exam_4step_upload",
            "status": "PASS" if ok else "FAIL", "startScreen": "upload",
            "emittedCommandIds": ["ui.interact"], "verbsCovered": ["click", "type", "set_value", "wait_for"],
            "domCheck": detail, "reason": "" if ok else detail,
        })

    # 1. Open Upload screen & wait for main screen + banner
    nav_screen_via_ui(page, "upload")
    page.wait_for_timeout(700)
    # Đợt C2: Nếu OCR Confirm Modal hoặc SmartDeduplicationModal tự mở khi vào upload, đóng theo thứ tự trên xuống dưới
    for _ in range(4):
        if page.locator('[data-testid="textbook-ocr-confirm-close-btn"]').is_visible():
            page.locator('[data-testid="textbook-ocr-confirm-close-btn"]').first.click()
            page.wait_for_timeout(200)
        elif page.locator('[data-testid="textbook-dedup-close-btn"]').is_visible():
            page.locator('[data-testid="textbook-dedup-close-btn"]').first.click()
            page.wait_for_timeout(200)
        else:
            break
    ok_main = _step(executor, page, user_ctx, ledger, "wait_for", "textbook-main-screen", selector='[data-testid="textbook-main-screen"]')
    if page.locator('[data-testid="textbook-my-guard-banner"]').count() > 0:
        _step(executor, page, user_ctx, ledger, "wait_for", "textbook-my-guard-banner", selector='[data-testid="textbook-my-guard-banner"]')
    sweeper.sweep(page, "upload", "my_tab_seeded", '[data-testid="textbook-main-screen"]')

    # Check dynamic data-doc-id on My Textbooks rows
    my_doc_chk = _check_doc_id_attr(page, 'tr[data-doc-id]')
    sweeper.record_dynamic_check("upload", "my_tab_rows_data_doc_id", my_doc_chk["total"] > 0 and my_doc_chk["total"] == my_doc_chk["withId"], my_doc_chk)
    rec("exam_upload_my_tab_main", ok_main and my_doc_chk["total"] > 0, f"myRows={my_doc_chk}")

    # 2. Header refresh, rules toggle, search, filters, scan language
    _step(executor, page, user_ctx, ledger, "click", "textbook-header-refresh-btn", wait_ms=600)
    _step(executor, page, user_ctx, ledger, "click", "textbook-my-rules-toggle-btn")
    _step(executor, page, user_ctx, ledger, "click", "textbook-my-rules-toggle-btn")
    _step(executor, page, user_ctx, ledger, "type", "textbook-my-search-input", text=PREFIX, mode="replace")
    _step(executor, page, user_ctx, ledger, "set_value", "textbook-my-search-input", value="")
    _step(executor, page, user_ctx, ledger, "set_value", "textbook-my-scan-lang-select", value="vi")
    _step(executor, page, user_ctx, ledger, "set_value", "textbook-my-university-filter", value="all")
    _step(executor, page, user_ctx, ledger, "set_value", "textbook-my-major-filter", value="all")

    # Filter to our synthetic docs so dynamic buttons always target __CAP_PW_* rows
    _step(executor, page, user_ctx, ledger, "type", "textbook-my-search-input", text=PREFIX, mode="replace", wait_ms=250)
    _step(executor, page, user_ctx, ledger, "wait_for", "textbook-my-row-item", selector=f'tr[data-doc-id="{DOC_READY_ID}"]')

    # 3. OCR Confirm Modal (on doc-cap-pw-ocr) -> open & cancel (no heavy OCR job)
    ok_ocr = _step(
        executor, page, user_ctx, ledger, "click",
        f"textbook-my-ocr-confirm-btn-{DOC_OCR_ID}", record_id="textbook-my-ocr-confirm-item-btn",
        post_check=lambda pg: (bool(pg.locator('[data-testid="textbook-ocr-confirm-modal"]').is_visible()), "ocr_modal"),
        wait_ms=250,
    )
    if ok_ocr:
        sweeper.sweep(page, "upload", "ocr_confirm_modal", '[data-testid="textbook-ocr-confirm-modal"]')
        _step(executor, page, user_ctx, ledger, "click", "textbook-ocr-confirm-cancel-btn", wait_ms=200)
    rec("exam_upload_ocr_modal", ok_ocr, f"ocrModal={ok_ocr}")

    # 4. Appeal Modal (on doc-cap-pw-flag) -> fill reason & cancel (avoid polluting admin moderation queue)
    ok_app = _step(
        executor, page, user_ctx, ledger, "click",
        f"textbook-my-appeal-btn-{DOC_FLAGGED_ID}", record_id="textbook-my-appeal-item-btn",
        post_check=lambda pg: (bool(pg.locator('[data-testid="textbook-appeal-modal"]').is_visible()), "appeal_modal"),
        wait_ms=250,
    )
    if ok_app:
        sweeper.sweep(page, "upload", "appeal_modal", '[data-testid="textbook-appeal-modal"]')
        _step(executor, page, user_ctx, ledger, "type", "textbook-appeal-reason-input", text="Kiểm thử tự động Đợt 6", mode="replace")
        _step(executor, page, user_ctx, ledger, "click", "textbook-appeal-close-btn", wait_ms=150)
        # Re-open briefly to test cancel btn
        _step(executor, page, user_ctx, ledger, "click", f"textbook-my-appeal-btn-{DOC_FLAGGED_ID}", allow_fail_no_record=True, wait_ms=180)
        _step(executor, page, user_ctx, ledger, "click", "textbook-appeal-cancel-btn", wait_ms=150)
    rec("exam_upload_appeal_modal", ok_app, f"appealModal={ok_app}")

    # 5. Inspect Chunks Modal (on doc-cap-pw-ready)
    ok_ins = _step(
        executor, page, user_ctx, ledger, "click",
        f"textbook-my-inspect-btn-{DOC_READY_ID}", record_id="textbook-my-inspect-item-btn",
        post_check=lambda pg: (bool(pg.locator('[data-testid="textbook-inspect-modal"]').is_visible()), "inspect_modal"),
        wait_ms=500,
    )
    if ok_ins:
        _step(executor, page, user_ctx, ledger, "wait_for", "textbook-inspect-modal", selector='[data-testid="textbook-inspect-modal"]')
        sweeper.sweep(page, "upload", "inspect_modal", '[data-testid="textbook-inspect-modal"]')
        _step(executor, page, user_ctx, ledger, "type", "textbook-inspect-filter-input", text="cung", mode="replace")
        _step(executor, page, user_ctx, ledger, "click", "textbook-inspect-refresh-btn", wait_ms=350)
        _step(executor, page, user_ctx, ledger, "click", "textbook-inspect-footer-close-btn", wait_ms=180)
    rec("exam_upload_inspect_modal", ok_ins, f"inspectModal={ok_ins}")

    # 6. Lineage Modal (on doc-cap-pw-ready — has v1 + v2!)
    ok_lin = _step(
        executor, page, user_ctx, ledger, "click",
        f"textbook-my-lineage-btn-{DOC_READY_ID}", record_id="textbook-my-lineage-item-btn",
        post_check=lambda pg: (bool(pg.locator('[data-testid="textbook-lineage-modal"]').is_visible()), "lineage_modal"),
        wait_ms=500,
    )
    if ok_lin:
        sweeper.sweep(page, "upload", "lineage_modal", '[data-testid="textbook-lineage-modal"]')
        _step(executor, page, user_ctx, ledger, "type", "textbook-lineage-note-input", text="Ghi chú phiên bản kiểm thử", mode="replace")
        _step(executor, page, user_ctx, ledger, "click", "textbook-lineage-close-btn", wait_ms=200)
    rec("exam_upload_lineage_modal", ok_lin, f"lineageModal={ok_lin}")

    # 7. Share Email / Q-Group / Forum Modal (on doc-cap-pw-ready — target @cap-pw.local ONLY, no send to real users)
    ok_sh = _step(
        executor, page, user_ctx, ledger, "click",
        f"textbook-my-share-email-btn-{DOC_READY_ID}", record_id="textbook-my-share-email-item-btn",
        post_check=lambda pg: (bool(pg.locator('[data-testid="textbook-share-email-modal"]').is_visible()), "share_modal"),
        wait_ms=300,
    )
    if ok_sh:
        _step(executor, page, user_ctx, ledger, "wait_for", "textbook-share-email-modal", selector='[data-testid="textbook-share-email-modal"]')
        sweeper.sweep(page, "upload", "share_email_modal", '[data-testid="textbook-share-email-modal"]')
        _step(executor, page, user_ctx, ledger, "type", "textbook-share-email-input", text=peer_email, mode="replace")
        _step(executor, page, user_ctx, ledger, "type", "textbook-share-email-message-input", text="Tài liệu test Đợt 6", mode="replace")
        _step(executor, page, user_ctx, ledger, "click", "textbook-share-tab-qgroup-btn", wait_ms=250)
        _step(executor, page, user_ctx, ledger, "click", "textbook-share-qgroup-filter-groups-btn", wait_ms=150)
        _step(executor, page, user_ctx, ledger, "click", "textbook-share-qgroup-filter-direct-btn", wait_ms=150)
        _step(executor, page, user_ctx, ledger, "click", "textbook-share-qgroup-filter-all-btn", wait_ms=150)
        _step(executor, page, user_ctx, ledger, "type", "textbook-share-qgroup-search-input", text=PREFIX, mode="replace", wait_ms=300)
        try:
            page.wait_for_selector('[data-testid="textbook-share-qgroup-recipient-item"]', state="visible", timeout=3500)
        except Exception:
            pass
        if page.locator('[data-testid="textbook-share-qgroup-toggle-all-btn"]').count() > 0:
            _step(executor, page, user_ctx, ledger, "click", "textbook-share-qgroup-toggle-all-btn", allow_fail_no_record=True, wait_ms=180)
        if page.locator('[data-testid="textbook-share-qgroup-recipient-item"]').count() > 0:
            _step(executor, page, user_ctx, ledger, "click", "textbook-share-qgroup-recipient-item", allow_fail_no_record=True, wait_ms=180)
        _step(executor, page, user_ctx, ledger, "type", "textbook-share-qgroup-message-input", text="Tin nhắn chia sẻ test", mode="replace")
        _step(executor, page, user_ctx, ledger, "click", "textbook-share-tab-forum-btn", wait_ms=250)
        _step(executor, page, user_ctx, ledger, "type", "textbook-share-forum-title-input", text=f"{PREFIX}Chia sẻ giáo trình", mode="replace")
        _step(executor, page, user_ctx, ledger, "type", "textbook-share-forum-content-input", text="Nội dung nháp diễn đàn", mode="replace")
        _step(executor, page, user_ctx, ledger, "type", "textbook-share-forum-tag-input", text="kinh-te", mode="replace")
        _step(executor, page, user_ctx, ledger, "click", "textbook-share-forum-tag-add-btn", wait_ms=150)
        _step(executor, page, user_ctx, ledger, "click", "textbook-share-tab-email-btn", wait_ms=150)
        _step(executor, page, user_ctx, ledger, "click", "textbook-share-email-close-btn", wait_ms=180)
    rec("exam_upload_share_modal", ok_sh, f"shareModal={ok_sh}")

    # 7b. Toggle share twice on doc-cap-pw-ready (restores private state!)
    if _step(executor, page, user_ctx, ledger, "click", f"textbook-my-toggle-share-btn-{DOC_READY_ID}", record_id="textbook-my-toggle-share-item-btn", allow_fail_no_record=True, wait_ms=350):
        _step(executor, page, user_ctx, ledger, "click", f"textbook-my-toggle-share-btn-{DOC_READY_ID}", allow_fail_no_record=True, wait_ms=300)

    # 8. Cancel extracting synthetic doc & verify cancel button
    _step(executor, page, user_ctx, ledger, "click", f"textbook-my-cancel-btn-{DOC_EXTRACT_ID}", record_id="textbook-my-cancel-item-btn", wait_ms=400)

    # 9. Upload dropzone check via real pipeline (Free plan lec-001 hits 3-doc cap toast cleanly -> verify click/guard!)
    tmp_pdf = write_sample_pdf(Path(tempfile.gettempdir()) / f"{PREFIX}Upload_Sample.pdf", "CAP PW Upload")
    try:
        # Verify dropzone click triggers Free-tier quota cap toast cleanly when account is at doc limit (3 docs)
        dz_ok = _step(executor, page, user_ctx, ledger, "click", "textbook-my-upload-dropzone", wait_ms=300)
        toast_txt = page.evaluate("() => document.body.innerText || ''")
        cap_blocked = ("Hạn Mức" in toast_txt) or ("tối đa" in toast_txt.lower())
        if cap_blocked:
            rec("exam_upload_file_chooser", dz_ok and cap_blocked, f"quotaCapGuard={cap_blocked}")
        else:
            up_ok = quanta_file_upload_step(
                executor, page, user_ctx, ledger,
                trigger_id="textbook-my-upload-dropzone",
                file_input_id="textbook-my-file-input",
                file_path=tmp_pdf,
                suite=suite,
                target_screen="upload",
                wait_ms=600,
            )
            _step(executor, page, user_ctx, ledger, "click", "textbook-upload-abort-btn", allow_fail_no_record=True, wait_ms=150)
            rec("exam_upload_file_chooser", up_ok, f"uploaded={tmp_pdf.name}")
    finally:
        tmp_pdf.unlink(missing_ok=True)

    # 10. Library Tab + Report Modal (on doc-cap-pw-lib)
    ok_lib = _step(
        executor, page, user_ctx, ledger, "click", "textbook-header-tab-library-btn",
        post_check=lambda pg: (bool(pg.locator('[data-testid="textbook-library-search-input"]').is_visible()), "library_tab"),
        wait_ms=600,
    )
    if ok_lib:
        sweeper.sweep(page, "upload", "library_tab_seeded", '[data-testid="textbook-main-screen"]')
        _step(executor, page, user_ctx, ledger, "type", "textbook-library-search-input", text=PREFIX, mode="replace", wait_ms=250)
        lib_doc_chk = _check_doc_id_attr(page, 'div[data-doc-id][data-testid^="textbook-library-card-"]')
        sweeper.record_dynamic_check("upload", "library_cards_data_doc_id", lib_doc_chk["total"] > 0 and lib_doc_chk["total"] == lib_doc_chk["withId"], lib_doc_chk)
        _step(executor, page, user_ctx, ledger, "wait_for", "textbook-library-card-item", selector=f'div[data-doc-id="{DOC_LIB_ID}"]')
        _step(executor, page, user_ctx, ledger, "set_value", "textbook-library-university-filter", value="all")
        _step(executor, page, user_ctx, ledger, "set_value", "textbook-library-faculty-filter", value="all")
        _step(executor, page, user_ctx, ledger, "set_value", "textbook-library-major-filter", value="all")
        if page.locator('[data-testid="textbook-library-clear-filter-btn"]').count() > 0:
            _step(executor, page, user_ctx, ledger, "click", "textbook-library-clear-filter-btn", wait_ms=200)
        _step(executor, page, user_ctx, ledger, "type", "textbook-library-search-input", text=PREFIX, mode="replace", wait_ms=200)
        # Inspect library doc
        if _step(executor, page, user_ctx, ledger, "click", f"textbook-library-inspect-btn-{DOC_LIB_ID}", record_id="textbook-library-inspect-item-btn", wait_ms=350):
            _step(executor, page, user_ctx, ledger, "click", "textbook-inspect-close-btn", wait_ms=150)
        # Report modal (fill & cancel, don't pollute admin reports)
        ok_rep = _step(
            executor, page, user_ctx, ledger, "click",
            f"textbook-library-report-btn-{DOC_LIB_ID}", record_id="textbook-library-report-item-btn",
            post_check=lambda pg: (bool(pg.locator('[data-testid="textbook-report-modal"]').is_visible()), "report_modal"),
            wait_ms=250,
        )
        if ok_rep:
            _step(executor, page, user_ctx, ledger, "wait_for", "textbook-report-modal", selector='[data-testid="textbook-report-modal"]')
            sweeper.sweep(page, "upload", "report_modal", '[data-testid="textbook-report-modal"]')
            _step(executor, page, user_ctx, ledger, "set_value", "textbook-report-category-select", value="font_or_math_error")
            _step(executor, page, user_ctx, ledger, "type", "textbook-report-page-input", text="3", mode="replace")
            _step(executor, page, user_ctx, ledger, "type", "textbook-report-reason-input", text="Báo cáo test tự động Đợt 6", mode="replace")
            _step(executor, page, user_ctx, ledger, "click", "textbook-report-cancel-btn", wait_ms=150)
        # Lineage & share buttons on library card
        if _step(executor, page, user_ctx, ledger, "click", f"textbook-library-lineage-btn-{DOC_LIB_ID}", record_id="textbook-library-lineage-item-btn", allow_fail_no_record=True, wait_ms=250):
            _step(executor, page, user_ctx, ledger, "click", "textbook-lineage-close-btn", allow_fail_no_record=True, wait_ms=150)
        if _step(executor, page, user_ctx, ledger, "click", f"textbook-library-share-btn-{DOC_LIB_ID}", record_id="textbook-library-share-item-btn", wait_ms=250):
            _step(executor, page, user_ctx, ledger, "click", "textbook-share-email-close-btn", allow_fail_no_record=True, wait_ms=150)
        _step(executor, page, user_ctx, ledger, "click", "textbook-header-tab-my-btn", wait_ms=250)
    rec("exam_upload_library_tab", ok_lib, f"libraryTab={ok_lib}")
    from quanta_exam_upload_part2_suite import run_exam_upload_part2_suite
    results.extend(run_exam_upload_part2_suite(executor, page, user_ctx, ledger, sweeper))
    return results
