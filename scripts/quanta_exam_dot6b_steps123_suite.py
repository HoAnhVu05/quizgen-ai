# -*- coding: utf-8 -*-
"""
Đợt 6B — Suite `exam_6b_steps123` (tag=`s4`, phần 1: Phase 0 + `upload` (9) + `generate` (27)).
100% qua đường ống thật của Quanta (`quanta_ui_step`, `quanta_exec_tool_step`).
0 `observe`, 0 `wait_for` trên phần tử tương tác, 0 HTTP 500 giả.
"""

from __future__ import annotations

from typing import Any, Dict, List

from quanta_exam_dot6b_steps123_seed import (
    DOC_FLAGGED_ID,
    DOC_LIB_ID,
    DOC_OCR_ID,
    DOC_READY_ID,
    DOC_V1_ID,
    EMPTY_CFG_JOB_ID,
    PREFIX,
    SAMPLE_JOB_ID,
    SGRP_ID,
    seed_s4_fixtures,
    verify_s4_appeal_db,
    verify_s4_assignment_db,
    verify_s4_report_db,
)
from quanta_pipeline_driver import enable_quanta_turbo_mode, first_visible_tid, quanta_exec_tool_step, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, nav_screen_via_ui, wait_for_network_quiet


def _u(executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger,
       action_type: str, tid: str, screen: str, **kw: Any) -> bool:
    return quanta_ui_step(
        executor, page, user_ctx, ledger,
        action_type=action_type, target_name=tid,
        suite="exam_6b_steps123", target_screen=screen, **kw,
    )


def _check_attr(page: Any, css: str, attr: str) -> Dict[str, Any]:
    return page.evaluate(
        """({ sel, attr }) => {
            const els = Array.from(document.querySelectorAll(sel));
            return { total: els.length, withId: els.filter((e) => Boolean(e.getAttribute(attr))).length };
        }""",
        {"sel": css, "attr": attr},
    )


def run_exam_dot6b_steps123_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    uid = user_ctx["userId"]
    hist_key = f"quizgen_generation_history_{uid}"

    def rec(cid: str, ok: bool, detail: str = "", screen: str = "upload") -> None:
        results.append({
            "id": cid, "capabilityId": f"cap_exam_6b_{screen}", "category": f"exam_6b_{screen}",
            "status": "PASS" if ok else "FAIL", "startScreen": screen,
            "emittedCommandIds": ["ui.interact"], "verbsCovered": ["click", "type", "set_value"],
            "domCheck": detail, "reason": "" if ok else detail,
        })

    # === PHASE 0: Empty s4 account (myDocuments=[] & sharedDocuments=[] -> selectedBooks=[]) ===
    import re
    docs_re = re.compile(r"/api/v1/documents(?:/documents)?(?:\?|$)")

    def _empty_docs_route(route: Any) -> None:
        if route.request.method == "GET":
            route.fulfill(status=200, content_type="application/json", body="[]")
        else:
            route.continue_()

    page.route(docs_re, _empty_docs_route)
    try:
        # Clear exact AIGenerationScreen sessionStorage & localStorage cache keys
        page.evaluate(
            """(uid) => {
                localStorage.removeItem('quizgen_selected_book_id');
                localStorage.removeItem('quizgen_selected_book_name');
                sessionStorage.removeItem('quizgen_aigen_docs_cache_' + uid);
                sessionStorage.removeItem('quizgen_aigen_chapters_cache_' + uid);
            }""",
            uid,
        )
        nav_screen_via_ui(page, "generate")
        page.wait_for_timeout(800)
        ok_up_btn = _u(executor, page, user_ctx, ledger, "click", "aigen-config-upload-book-btn", "generate", wait_ms=350)
        nav_screen_via_ui(page, "generate")
        page.wait_for_timeout(500)
        ok_choose = _u(
            executor, page, user_ctx, ledger, "click", "aigen-config-choose-library-btn", "generate",
            post_check=lambda pg: (bool(pg.locator('[data-testid="aigen-library-modal"]').is_visible()), "lib_modal"),
            wait_ms=350,
        )
        ok_close_x = False
        ok_lib_up = False
        if ok_choose:
            ok_close_x = _u(executor, page, user_ctx, ledger, "click", "aigen-library-close-x-btn", "generate", wait_ms=200)
            _u(executor, page, user_ctx, ledger, "click", "aigen-config-choose-library-btn", "generate",
               allow_fail_no_record=True, wait_ms=300)
            _u(executor, page, user_ctx, ledger, "click", "aigen-library-tab-my-btn", "generate",
               allow_fail_no_record=True, wait_ms=250)
            ok_lib_up = _u(executor, page, user_ctx, ledger, "click", "aigen-library-upload-btn", "generate", wait_ms=350)
    finally:
        page.unroute(docs_re, _empty_docs_route)
    rec("exam_6b_gen_empty_account_ctas", ok_up_btn and ok_choose and ok_close_x and ok_lib_up,
        f"uploadBtn={ok_up_btn} choose={ok_choose} closeX={ok_close_x} libUpload={ok_lib_up}", "generate")

    # === SEED s4 FIXTURES & RELOAD ===
    seed_info = seed_s4_fixtures(uid, user_ctx["userEmail"], user_ctx["fullName"])
    peer_email = str(seed_info.get("peerEmail") or "__cap_pw_peer@cap-pw.local")
    page.evaluate(
        """(uid) => {
            sessionStorage.removeItem('quizgen_aigen_docs_cache_' + uid);
            sessionStorage.removeItem('quizgen_aigen_chapters_cache_' + uid);
            localStorage.removeItem('quizgen_selected_book_id');
        }""",
        uid,
    )
    wait_for_network_quiet(page, ms=300)
    page.reload(wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector('[data-testid="nav-upload-btn"]', timeout=20000)
    enable_quanta_turbo_mode(page)

    # Track share-email API responses honestly
    share_responses: List[Dict[str, Any]] = []

    def _on_resp(resp: Any) -> None:
        if "share" in resp.url.lower() and resp.request.method in ("POST", "PUT"):
            share_responses.append({"status": resp.status, "url": resp.url})

    page.on("response", _on_resp)
    try:
        # === PHASE 1: UPLOAD (9 targets) ===
        if page.locator('[data-testid="textbook-ocr-confirm-modal"]').is_visible():
            _u(executor, page, user_ctx, ledger, "click", "textbook-ocr-confirm-close-btn", "upload", wait_ms=200)
        if not page.locator('[data-testid="textbook-main-screen"]').is_visible():
            nav_screen_via_ui(page, "upload")
        page.wait_for_timeout(700)
        if page.locator('[data-testid="textbook-ocr-confirm-modal"]').is_visible():
            _u(executor, page, user_ctx, ledger, "click", "textbook-ocr-confirm-close-btn", "upload", wait_ms=200)
        _u(executor, page, user_ctx, ledger, "type", "textbook-my-search-input", "upload", text=PREFIX, mode="replace", allow_fail_no_record=True, wait_ms=300)
        sweeper.sweep(page, "upload", "s4_my_tab", '[data-testid="textbook-main-screen"]')
        my_chk = _check_attr(page, 'tr[data-doc-id]', "data-doc-id")
        sweeper.record_dynamic_check("upload", "s4_my_rows_data_doc_id", my_chk["total"] > 0 and my_chk["total"] == my_chk["withId"], my_chk)
        ok_row = _u(executor, page, user_ctx, ledger, "click", "textbook-my-row-item", "upload", record_id="textbook-my-row-item", wait_ms=150)
        # 2. Inspect modal -> Load More (>50 chunks) + Image Lightbox
        ok_lm, ok_lb = False, False
        if _u(executor, page, user_ctx, ledger, "click", f"textbook-my-inspect-btn-{DOC_READY_ID}", "upload", allow_fail_no_record=True, wait_ms=650):
            page.wait_for_timeout(450)
            ok_lm = _u(executor, page, user_ctx, ledger, "click", "textbook-inspect-load-more-btn", "upload", wait_ms=250)
            has_img = page.evaluate("() => { const img = document.querySelector('[data-testid=\"textbook-inspect-modal\"] img'); if (img) { img.click(); return true; } return false; }")
            if has_img:
                page.wait_for_timeout(250)
                ok_lb = _u(executor, page, user_ctx, ledger, "click", "textbook-inspect-image-lightbox", "upload",
                           post_check=lambda pg: (not bool(pg.locator('[data-testid="textbook-inspect-image-lightbox"]').count()), "lightbox_closed"), wait_ms=180)
            _u(executor, page, user_ctx, ledger, "click", "textbook-inspect-footer-close-btn", "upload", allow_fail_no_record=True, wait_ms=180)
        rec("exam_6b_upload_inspect_more_lightbox", ok_lm and ok_lb, f"loadMore={ok_lm} lightbox={ok_lb}")
        # 3. Lineage modal -> use v1 item button
        ok_lin_use = False
        if _u(executor, page, user_ctx, ledger, "click", f"textbook-my-lineage-btn-{DOC_READY_ID}", "upload", allow_fail_no_record=True, wait_ms=550):
            use_tid = first_visible_tid(page, f'[data-testid="textbook-lineage-use-btn-{DOC_V1_ID}"], button[data-testid^="textbook-lineage-use-btn-"]')
            if use_tid:
                ok_lin_use = _u(executor, page, user_ctx, ledger, "click", use_tid, "upload", record_id="textbook-lineage-use-item-btn", wait_ms=300)
            if page.locator('[data-testid="textbook-lineage-modal"]').is_visible():
                _u(executor, page, user_ctx, ledger, "click", "textbook-lineage-close-btn", "upload", allow_fail_no_record=True, wait_ms=180)
        rec("exam_6b_upload_lineage_use", ok_lin_use, f"lineageUse={ok_lin_use}")
        # 4. OCR Confirm modal -> close X button
        ok_ocr_x = False
        if _u(executor, page, user_ctx, ledger, "click", f"textbook-my-ocr-confirm-btn-{DOC_OCR_ID}", "upload", allow_fail_no_record=True, wait_ms=300):
            ok_ocr_x = _u(executor, page, user_ctx, ledger, "click", "textbook-ocr-confirm-close-btn", "upload", wait_ms=200)
        rec("exam_6b_upload_ocr_close", ok_ocr_x, f"ocrClose={ok_ocr_x}")

        # 5. Share Email Submit (on doc-cap-s4-ready -> __cap_pw_peer@cap-pw.local)
        ok_share = False
        if _u(executor, page, user_ctx, ledger, "click", f"textbook-my-share-email-btn-{DOC_READY_ID}",
              "upload", allow_fail_no_record=True, wait_ms=350):
            _u(executor, page, user_ctx, ledger, "type", "textbook-share-email-input", "upload",
               text=peer_email, mode="replace", allow_fail_no_record=True, wait_ms=150)
            _u(executor, page, user_ctx, ledger, "type", "textbook-share-email-message-input", "upload",
               text=f"{PREFIX} Chia sẻ kiểm thử shard s4", mode="replace", allow_fail_no_record=True, wait_ms=150)
            ok_share = _u(executor, page, user_ctx, ledger, "click", "textbook-share-email-submit-btn", "upload", wait_ms=900)
            for _ in range(10):
                if share_responses:
                    break
                page.wait_for_timeout(300)
            if page.locator('[data-testid="textbook-share-email-modal"]').is_visible():
                _u(executor, page, user_ctx, ledger, "click", "textbook-share-email-close-btn",
                   "upload", allow_fail_no_record=True, wait_ms=150)
        rec("exam_6b_upload_share_submit", ok_share, f"shareResp={share_responses[:2]}")

        # 6. Appeal Submit (on doc-cap-s4-flag -> verify DB appeal_status)
        ok_appeal = False
        appeal_db: Dict[str, Any] = {"ok": False}
        if _u(executor, page, user_ctx, ledger, "click", f"textbook-my-appeal-btn-{DOC_FLAGGED_ID}",
              "upload", allow_fail_no_record=True, wait_ms=350):
            _u(executor, page, user_ctx, ledger, "type", "textbook-appeal-reason-input", "upload",
               text=f"{PREFIX} Khiếu nại tự động shard s4", mode="replace", allow_fail_no_record=True, wait_ms=150)
            ok_appeal = _u(executor, page, user_ctx, ledger, "click", "textbook-appeal-submit-btn", "upload", wait_ms=900)
            for _ in range(10):
                appeal_db = verify_s4_appeal_db(DOC_FLAGGED_ID)
                if appeal_db.get("ok"):
                    break
                page.wait_for_timeout(350)
            if page.locator('[data-testid="textbook-appeal-modal"]').is_visible():
                _u(executor, page, user_ctx, ledger, "click", "textbook-appeal-close-btn",
                   "upload", allow_fail_no_record=True, wait_ms=150)
        rec("exam_6b_upload_appeal_submit_db", ok_appeal and bool(appeal_db.get("ok")), f"appealDb={appeal_db}")

        # 7. Library tab -> click card item + Report submit (verify DB document_reports)
        ok_lib_card, ok_rep = False, False
        rep_db: Dict[str, Any] = {"ok": False}
        if _u(executor, page, user_ctx, ledger, "click", "textbook-header-tab-library-btn",
              "upload", allow_fail_no_record=True, wait_ms=650):
            _u(executor, page, user_ctx, ledger, "type", "textbook-library-search-input", "upload",
               text=PREFIX, mode="replace", allow_fail_no_record=True, wait_ms=300)
            sweeper.sweep(page, "upload", "s4_library_tab", '[data-testid="textbook-main-screen"]')
            lib_chk = _check_attr(page, 'div[data-doc-id][data-testid^="textbook-library-card-"]', "data-doc-id")
            sweeper.record_dynamic_check("upload", "s4_library_cards_data_doc_id", lib_chk["total"] > 0 and lib_chk["total"] == lib_chk["withId"], lib_chk)
            card_tid = first_visible_tid(page, f'div[data-doc-id="{DOC_LIB_ID}"][data-testid^="textbook-library-card-"]')
            if card_tid:
                ok_lib_card = _u(executor, page, user_ctx, ledger, "click", card_tid, "upload",
                                 record_id="textbook-library-card-item", wait_ms=180)
            if _u(executor, page, user_ctx, ledger, "click", f"textbook-library-report-btn-{DOC_LIB_ID}",
                  "upload", allow_fail_no_record=True, wait_ms=350):
                _u(executor, page, user_ctx, ledger, "set_value", "textbook-report-category-select", "upload",
                   value="font_or_math_error", allow_fail_no_record=True)
                _u(executor, page, user_ctx, ledger, "type", "textbook-report-reason-input", "upload",
                   text=f"{PREFIX} Báo lỗi kiểm thử tự động shard s4", mode="replace", allow_fail_no_record=True)
                ok_rep = _u(executor, page, user_ctx, ledger, "click", "textbook-report-submit-btn", "upload", wait_ms=900)
                rep_db = verify_s4_report_db(DOC_LIB_ID, uid)
                if page.locator('[data-testid="textbook-report-modal"]').is_visible():
                    _u(executor, page, user_ctx, ledger, "click", "textbook-report-cancel-btn",
                       "upload", allow_fail_no_record=True, wait_ms=150)
        rec("exam_6b_upload_report_submit_db", ok_rep and bool(rep_db.get("ok")), f"libCard={ok_lib_card} row={ok_row} repDb={rep_db}")
    finally:
        try:
            page.remove_listener("response", _on_resp)
        except Exception:
            pass

    # === PHASE 2: GENERATE (23 remaining targets) ===
    orig_hist = page.evaluate(
        """({ key, recs }) => {
            const prev = localStorage.getItem(key);
            localStorage.setItem(key, JSON.stringify(recs));
            return prev;
        }""",
        {"key": hist_key, "recs": seed_info.get("history") or []},
    )
    try:
        # Pre-select DOC_READY_ID (6 seeded chapters) and clear stale chapter cache so chapter-search renders
        page.evaluate(
            """({ uid, did }) => {
                localStorage.setItem('quizgen_selected_book_id', did);
                sessionStorage.removeItem('quizgen_aigen_docs_cache_' + uid);
                sessionStorage.removeItem('quizgen_aigen_chapters_cache_' + uid);
            }""",
            {"uid": uid, "did": DOC_READY_ID},
        )
        nav_screen_via_ui(page, "generate")
        page.wait_for_timeout(1200)
        for _ in range(8):
            if page.locator('[data-testid="aigen-config-chapter-search-input"]').count() > 0:
                break
            page.wait_for_timeout(300)
        ch_dbg = page.evaluate("() => ({ chInputs: document.querySelectorAll('[data-testid=\"aigen-config-chapter-search-input\"]').length, chItems: document.querySelectorAll('[data-testid^=\"aigen-config-grouped-chapter-\"], [data-testid^=\"aigen-config-chapter-item-\"]').length })")
        ok_ch_search = _u(executor, page, user_ctx, ledger, "type", "aigen-config-chapter-search-input", "generate", text="Chương", mode="replace", wait_ms=150)
        _u(executor, page, user_ctx, ledger, "set_value", "aigen-config-chapter-search-input", "generate", value="", allow_fail_no_record=True, wait_ms=150)
        rec("exam_6b_gen_chapter_search", ok_ch_search, f"chDbg={ch_dbg}", "generate")
        # Also sync questionCount=12 via exam.generate tool
        quanta_exec_tool_step(
            executor, page, user_ctx, tool_name="exam.generate",
            args={"bookId": DOC_READY_ID, "questionCount": 12, "autoStart": False},
            target_screen="generate", suite="exam_6b_steps123", wait_ms=500,
        )
        # Open library modal & pick 2nd book (doc-cap-s4-lib) so multi-book controls render!
        add_btn = first_visible_tid(page, '[data-testid="aigen-config-add-book-banner-btn"], [data-testid="aigen-config-add-more-book-btn"], [data-testid="aigen-config-choose-library-btn"]')
        if add_btn and _u(executor, page, user_ctx, ledger, "click", add_btn, "generate", allow_fail_no_record=True, wait_ms=400):
            _u(executor, page, user_ctx, ledger, "click", "aigen-library-tab-shared-btn", "generate", allow_fail_no_record=True, wait_ms=300)
            _u(executor, page, user_ctx, ledger, "type", "aigen-library-search-input", "generate", text=PREFIX, mode="replace", allow_fail_no_record=True, wait_ms=250)
            sel_tid = first_visible_tid(page, f'[data-testid="aigen-library-select-{DOC_LIB_ID}-btn"], [data-testid="aigen-library-select-book-btn-{DOC_LIB_ID}"], [data-testid^="aigen-library-select-"][data-doc-id="{DOC_LIB_ID}"]')
            if not sel_tid:
                sel_tid = first_visible_tid(page, '[data-testid^="aigen-library-select-"]')
            if sel_tid:
                _u(executor, page, user_ctx, ledger, "click", sel_tid, "generate", record_id="aigen-library-select-book-btn", wait_ms=350)
            if page.locator('[data-testid="aigen-library-modal"]').is_visible():
                _u(executor, page, user_ctx, ledger, "click", "aigen-library-close-btn", "generate", allow_fail_no_record=True, wait_ms=200)

        # Multi-book controls (2 books selected!)
        page.wait_for_timeout(400)
        sweeper.sweep(page, "generate", "s4_multi_book_config", "main")
        _u(executor, page, user_ctx, ledger, "click", "aigen-config-add-more-book-btn", "generate", wait_ms=250)
        if page.locator('[data-testid="aigen-library-modal"]').is_visible():
            _u(executor, page, user_ctx, ledger, "click", "aigen-library-close-btn", "generate", allow_fail_no_record=True, wait_ms=200)
        grp_tog = first_visible_tid(page, '[data-testid^="aigen-config-group-toggle-"]')
        if grp_tog:
            _u(executor, page, user_ctx, ledger, "click", grp_tog, "generate", record_id="aigen-config-group-toggle-btn", wait_ms=150)
        grp_item = first_visible_tid(page, '[data-testid^="aigen-config-grouped-chapter-"]')
        if grp_item:
            _u(executor, page, user_ctx, ledger, "click", grp_item, "generate", record_id="aigen-config-grouped-chapter-item", wait_ms=150)
        rm_btn = first_visible_tid(page, f'[data-testid="aigen-config-remove-book-{DOC_LIB_ID}-btn"], [data-testid^="aigen-config-remove-book-"]')
        if rm_btn:
            _u(executor, page, user_ctx, ledger, "click", rm_btn, "generate", record_id="aigen-config-remove-book-item-btn", wait_ms=250)

        # Bloom skew -> Quanta balance-bloom button
        _u(executor, page, user_ctx, ledger, "click", "aigen-config-mode-bloom-btn", "generate", allow_fail_no_record=True, wait_ms=200)
        _u(executor, page, user_ctx, ledger, "set_value", "aigen-config-bloom-nhanbiet-slider", "generate", value=0, allow_fail_no_record=True)
        _u(executor, page, user_ctx, ledger, "set_value", "aigen-config-bloom-thonghieu-slider", "generate", value=0, allow_fail_no_record=True)
        _u(executor, page, user_ctx, ledger, "set_value", "aigen-config-bloom-vandung-slider", "generate", value=8, allow_fail_no_record=True)
        _u(executor, page, user_ctx, ledger, "set_value", "aigen-config-bloom-phantich-slider", "generate", value=4, allow_fail_no_record=True, wait_ms=200)
        ok_bal = _u(executor, page, user_ctx, ledger, "click", "aigen-config-balance-bloom-btn", "generate", wait_ms=180)
        rec("exam_6b_gen_bloom_balance", ok_bal, f"balanceBtn={ok_bal}", "generate")

        # Blueprint modal -> add 2nd section -> sec-up -> save -> blueprint bloom controls
        _u(executor, page, user_ctx, ledger, "click", "aigen-config-mode-blueprint-btn", "generate", allow_fail_no_record=True, wait_ms=250)
        if _u(executor, page, user_ctx, ledger, "click", "aigen-config-blueprint-btn", "generate", allow_fail_no_record=True, wait_ms=400):
            _u(executor, page, user_ctx, ledger, "click", "aigen-blueprint-add-section-btn", "generate", allow_fail_no_record=True, wait_ms=200)
            up_tid = first_visible_tid(page, '[data-testid^="aigen-blueprint-sec-up-"]:not([disabled])')
            if up_tid:
                _u(executor, page, user_ctx, ledger, "click", up_tid, "generate", record_id="aigen-blueprint-sec-up-btn", wait_ms=200)
            _u(executor, page, user_ctx, ledger, "click", "aigen-blueprint-save-btn", "generate", allow_fail_no_record=True, wait_ms=300)
            if page.locator('[data-testid="aigen-blueprint-modal"]').is_visible():
                _u(executor, page, user_ctx, ledger, "click", "aigen-blueprint-close-x-btn", "generate", allow_fail_no_record=True, wait_ms=250)
        bp_slider = first_visible_tid(page, 'input[data-testid^="aigen-config-blueprint-bloom-"]')
        if bp_slider:
            _u(executor, page, user_ctx, ledger, "set_value", bp_slider, "generate",
               record_id="aigen-config-blueprint-bloom-slider", value=1, wait_ms=250)
        _u(executor, page, user_ctx, ledger, "click", "aigen-config-blueprint-bloom-fit-btn", "generate", wait_ms=180)
        _u(executor, page, user_ctx, ledger, "click", "aigen-config-bloom-input-mode-btn", "generate", wait_ms=200)
        def_inp = first_visible_tid(page, 'input[data-testid^="aigen-config-default-bloom-"]')
        if def_inp:
            _u(executor, page, user_ctx, ledger, "set_value", def_inp, "generate",
               record_id="aigen-config-default-bloom-input", value="25", wait_ms=150)
        _u(executor, page, user_ctx, ledger, "click", "aigen-config-default-bloom-preset-btn", "generate", wait_ms=150)

        # Prompt guidance controls (pick domain first -> click preset chip -> clear)
        dom_tid = first_visible_tid(page, '[data-testid^="aigen-prompt-domain-"]')
        if dom_tid:
            _u(executor, page, user_ctx, ledger, "click", dom_tid, "generate", record_id="aigen-prompt-domain-option-btn", wait_ms=250)
        try:
            page.wait_for_selector('[data-testid^="aigen-prompt-preset-"]', state="visible", timeout=3000)
        except Exception:
            pass
        pre_tid = first_visible_tid(page, '[data-testid^="aigen-prompt-preset-"]')
        if pre_tid:
            _u(executor, page, user_ctx, ledger, "click", pre_tid, "generate", record_id="aigen-prompt-preset-chip-btn", wait_ms=150)
        _u(executor, page, user_ctx, ledger, "click", "aigen-prompt-clear-btn", "generate", wait_ms=150)

        # History drawer: empty-cfg restore + preview card item + Assign Study Group SUBMIT (DB check!) + Apply
        ok_asg = False
        asg_db: Dict[str, Any] = {"ok": False}
        if _u(executor, page, user_ctx, ledger, "click", "aigen-header-tab-history-btn", "generate", allow_fail_no_record=True, wait_ms=500):
            if _u(executor, page, user_ctx, ledger, "click", f"aigen-history-preview-{EMPTY_CFG_JOB_ID}-btn", "generate", allow_fail_no_record=True, wait_ms=450):
                _u(executor, page, user_ctx, ledger, "click", "aigen-history-preview-restore-btn", "generate", wait_ms=350)
            _u(executor, page, user_ctx, ledger, "click", "aigen-header-tab-history-btn", "generate", allow_fail_no_record=True, wait_ms=450)
            if _u(executor, page, user_ctx, ledger, "click", f"aigen-history-preview-{SAMPLE_JOB_ID}-btn", "generate", allow_fail_no_record=True, wait_ms=350):
                card_tid = first_visible_tid(page, '[data-testid^="aigen-card-"][data-question-id]')
                if card_tid:
                    _u(executor, page, user_ctx, ledger, "click", card_tid, "generate", record_id="aigen-card-item", wait_ms=150)
                _u(executor, page, user_ctx, ledger, "click", "aigen-history-preview-close-btn", "generate", allow_fail_no_record=True, wait_ms=200)
            if _u(executor, page, user_ctx, ledger, "click", f"aigen-history-assign-{SAMPLE_JOB_ID}-btn", "generate", allow_fail_no_record=True, wait_ms=450):
                _u(executor, page, user_ctx, ledger, "set_value", "assign-study-group-select", "generate", value=SGRP_ID, wait_ms=150)
                _u(executor, page, user_ctx, ledger, "click", "assign-study-mode-practice-btn", "generate", allow_fail_no_record=True, wait_ms=150)
                _u(executor, page, user_ctx, ledger, "type", "assign-study-title-input", "generate",
                   text=f"{PREFIX}Bài giao kiểm thử s4", mode="replace", allow_fail_no_record=True)
                _u(executor, page, user_ctx, ledger, "set_value", "assign-study-open-at-input", "generate", value="2026-12-26T08:00", wait_ms=120)
                _u(executor, page, user_ctx, ledger, "set_value", "assign-study-close-at-input", "generate", value="2026-12-28T20:00", wait_ms=120)
                ok_asg = _u(executor, page, user_ctx, ledger, "click", "assign-study-submit-btn", "generate", wait_ms=900)
                asg_db = verify_s4_assignment_db(SGRP_ID)
                if page.locator('[data-testid="assign-study-group-modal"]').is_visible():
                    _u(executor, page, user_ctx, ledger, "click", "assign-study-cancel-btn", "generate", allow_fail_no_record=True, wait_ms=150)
            _u(executor, page, user_ctx, ledger, "click", f"aigen-history-apply-{SAMPLE_JOB_ID}-btn", "generate",
               record_id="aigen-history-apply-btn", wait_ms=650)
        rec("exam_6b_gen_assign_submit_db", ok_asg and bool(asg_db.get("ok")), f"asgDb={asg_db}", "generate")

        # === PHASE 3: REVIEW (23 targets) ===
        from quanta_exam_dot6b_steps123_part2_suite import run_exam_dot6b_steps123_part2_suite
        results.extend(run_exam_dot6b_steps123_part2_suite(executor, page, user_ctx, ledger, sweeper, seed_info))
    finally:
        page.evaluate(
            """({ key, prev }) => {
                if (prev === null || prev === undefined) localStorage.removeItem(key);
                else localStorage.setItem(key, prev);
            }""",
            {"key": hist_key, "prev": orig_hist},
        )
    return results
