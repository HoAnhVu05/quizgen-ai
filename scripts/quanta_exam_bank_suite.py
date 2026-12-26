# -*- coding: utf-8 -*-
"""
Đợt 6 — Suite Bước 4 (`bank`: 185 phần tử `qbank.*`).
100% qua pipeline Quanta thật, stub `window.print` (không treo hộp thoại OS), 0 Gemini quota.
Bao gồm kiểm chứng live `exam.reviewAction(targetScreen="bank", patch_question)` ghi DB thật qua `PUT /questions/{id}`!
"""

from __future__ import annotations

from typing import Any, Dict, List

from quanta_dot6_seed import PREFIX, Q_MCQ_ID, SAVED_EXAM_ID, pg_exec
from quanta_pipeline_driver import quanta_exec_tool_step, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, nav_screen_via_ui


def _step(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    action_type: str,
    tid: str,
    suite: str = "exam_bank",
    **kw: Any,
) -> bool:
    return quanta_ui_step(
        executor, page, user_ctx, ledger,
        action_type=action_type, target_name=tid, suite=suite, target_screen="bank", **kw,
    )


def run_exam_bank_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
    seed_info: Dict[str, Any],
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    suite = "exam_bank"
    uid = user_ctx["userId"]
    qs = list(seed_info.get("questions") or [])
    q_key = f"quizgen_questions_{uid}"

    def rec(cid: str, ok: bool, detail: str = "") -> None:
        results.append({
            "id": cid, "capabilityId": "cap_exam_bank", "category": "exam_4step_bank",
            "status": "PASS" if ok else "FAIL", "startScreen": "bank",
            "emittedCommandIds": ["ui.interact"], "verbsCovered": ["click", "type", "set_value", "wait_for"],
            "domCheck": detail, "reason": "" if ok else detail,
        })

    # Ensure isolated questions are in localStorage so Bank tabs render rich multi-format content
    orig_q = page.evaluate(
        """({ key, qs }) => {
            const prev = localStorage.getItem(key);
            localStorage.setItem(key, JSON.stringify(qs));
            return prev;
        }""",
        {"key": q_key, "qs": qs},
    )

    try:
        nav_screen_via_ui(page, "bank")
        page.wait_for_timeout(600)
        ok_hdr = _step(
            executor, page, user_ctx, ledger, "wait_for", "qbank-studio-header",
            selector='[data-testid="qbank-studio-header"]',
        )
        sweeper.sweep(page, "bank", "bank_paper_preview", '[data-testid="qbank-studio-header"]')

        # 1. Saved Exams Modal -> search -> preview -> load our isolated saved exam!
        ok_saved = _step(
            executor, page, user_ctx, ledger, "click", "qbank-header-saved-exams-btn",
            post_check=lambda pg: (bool(pg.locator('[data-testid="qbank-saved-exams-modal"]').is_visible()), "saved_modal"),
            wait_ms=450,
        )
        if ok_saved:
            _step(executor, page, user_ctx, ledger, "wait_for", "qbank-saved-exams-modal", selector='[data-testid="qbank-saved-exams-modal"]')
            sweeper.sweep(page, "bank", "saved_exams_modal", '[data-testid="qbank-saved-exams-modal"]')
            ex_chk = page.evaluate("() => ({ total: document.querySelectorAll('[data-exam-id]').length })")
            sweeper.record_dynamic_check("bank", "saved_exams_data_exam_id", ex_chk["total"] > 0, ex_chk)
            _step(executor, page, user_ctx, ledger, "type", "qbank-saved-search-input", text=PREFIX, mode="replace", wait_ms=250)
            pv_tid = f"qbank-saved-preview-btn-{SAVED_EXAM_ID}"
            if page.locator(f'[data-testid="{pv_tid}"]').count() > 0:
                _step(executor, page, user_ctx, ledger, "click", pv_tid, record_id="qbank-saved-preview-btn", wait_ms=250)
                _step(executor, page, user_ctx, ledger, "click", "qbank-saved-preview-back-btn", allow_fail_no_record=True, wait_ms=150)
            ld_tid = f"qbank-saved-load-btn-{SAVED_EXAM_ID}"
            if page.locator(f'[data-testid="{ld_tid}"]').count() > 0:
                _step(executor, page, user_ctx, ledger, "click", ld_tid, record_id="qbank-saved-load-btn", wait_ms=400)
            else:
                _step(executor, page, user_ctx, ledger, "click", "qbank-saved-close-btn", wait_ms=180)
        rec("exam_bank_saved_exams_modal", ok_saved, f"savedModal={ok_saved}")

        # 2. Header exam metadata & code mixing
        _step(executor, page, user_ctx, ledger, "type", "qbank-header-exam-title-input", text=f"{PREFIX}Đề kiểm thử Đợt 6", mode="replace")
        _step(executor, page, user_ctx, ledger, "type", "qbank-header-subject-input", text="Kinh tế học", mode="replace")
        _step(executor, page, user_ctx, ledger, "type", "qbank-header-faculty-input", text="Khoa Kinh tế", mode="replace")
        _step(executor, page, user_ctx, ledger, "type", "qbank-header-university-input", text="ĐH Kiểm Thử", mode="replace")
        _step(executor, page, user_ctx, ledger, "set_value", "qbank-header-duration-input", value="45")
        _step(executor, page, user_ctx, ledger, "set_value", "qbank-header-code-count-select", value="2")
        _step(executor, page, user_ctx, ledger, "click", "qbank-header-reshuffle-btn", wait_ms=250)

        # 3. Paper Preview Tab controls
        _step(executor, page, user_ctx, ledger, "click", "qbank-header-tab-preview_paper-btn", wait_ms=250)
        _step(executor, page, user_ctx, ledger, "wait_for", "qbank-paper-preview-view", selector='[data-testid="qbank-paper-preview-view"]')
        for bid in (
            "qbank-preview-lang-toggle-btn",
            "qbank-preview-lang-toggle-btn",
            "qbank-preview-numbering-toggle-btn",
            "qbank-preview-numbering-toggle-btn",
            "qbank-preview-omr-toggle-btn",
            "qbank-preview-omr-toggle-btn",
            "qbank-preview-scope-omr-btn",
            "qbank-preview-scope-written-btn",
            "qbank-preview-scope-separate-btn",
            "qbank-preview-scope-all-btn",
            "qbank-preview-pagination-toggle-btn",
            "qbank-preview-pagination-toggle-btn",
        ):
            _step(executor, page, user_ctx, ledger, "click", bid, allow_fail_no_record=True, wait_ms=100)
        # Stubbed window.print test: print button opens ExportConfigModal -> confirm triggers window.print() after 180ms
        _step(executor, page, user_ctx, ledger, "click", "qbank-preview-print-btn", wait_ms=250)
        if page.locator('[data-testid="qbank-export-modal-confirm-btn"]').is_visible():
            _step(executor, page, user_ctx, ledger, "click", "qbank-export-modal-confirm-btn", wait_ms=550)
        print_calls = int(page.evaluate("() => window.__capPrintCalls || 0"))
        rec("exam_bank_print_stub", print_calls >= 1, f"printCalls={print_calls}")

        # 4. Section Structure Modal (24 elements)
        ok_struct = _step(
            executor, page, user_ctx, ledger, "click", "qbank-preview-open-structure-btn",
            post_check=lambda pg: (bool(pg.locator('[data-testid="qbank-structure-modal"]').is_visible()), "structure_modal"),
            wait_ms=350,
        )
        if ok_struct:
            _step(executor, page, user_ctx, ledger, "wait_for", "qbank-structure-modal", selector='[data-testid="qbank-structure-modal"]')
            sweeper.sweep(page, "bank", "section_structure_modal", '[data-testid="qbank-structure-modal"]')
            _step(executor, page, user_ctx, ledger, "click", "qbank-structure-tab-layout-btn", wait_ms=150)
            _step(executor, page, user_ctx, ledger, "type", "qbank-struct-part1-title-input", text="PHẦN I. TRẮC NGHIỆM", mode="replace")
            _step(executor, page, user_ctx, ledger, "type", "qbank-struct-part2-title-input", text="PHẦN II. TỰ LUẬN", mode="replace")
            _step(executor, page, user_ctx, ledger, "type", "qbank-struct-code-label-input", text="Mã đề", mode="replace")
            _step(executor, page, user_ctx, ledger, "type", "qbank-struct-stu-name-input", text="Họ và tên", mode="replace")
            _step(executor, page, user_ctx, ledger, "type", "qbank-struct-stu-id-input", text="MSSV", mode="replace")
            _step(executor, page, user_ctx, ledger, "type", "qbank-struct-footer-note-input", text="--- HẾT ---", mode="replace")
            _step(executor, page, user_ctx, ledger, "click", "qbank-structure-tab-sections-btn", wait_ms=250)
            if page.locator('[data-testid="qbank-struct-equal-10pts-btn"]').count() > 0:
                _step(executor, page, user_ctx, ledger, "click", "qbank-struct-equal-10pts-btn", wait_ms=150)
            _step(executor, page, user_ctx, ledger, "click", "qbank-structure-done-btn", wait_ms=200)
        rec("exam_bank_structure_modal", ok_struct, f"structureModal={ok_struct}")

        # 5. Question List Tab + Question Detail Modal (16 + 16 elements)
        ok_list = _step(
            executor, page, user_ctx, ledger, "click", "qbank-header-tab-question_list-btn",
            post_check=lambda pg: (bool(pg.locator('[data-testid="qbank-question-list-view"]').is_visible()), "list_view"),
            wait_ms=400,
        )
        if ok_list:
            _step(executor, page, user_ctx, ledger, "wait_for", "qbank-question-list-view", selector='[data-testid="qbank-question-list-view"]')
            sweeper.sweep(page, "bank", "question_list_view", '[data-testid="qbank-question-list-view"]')
            _step(executor, page, user_ctx, ledger, "type", "qbank-list-search-input", text=PREFIX, mode="replace", wait_ms=250)
            _step(executor, page, user_ctx, ledger, "set_value", "qbank-list-bloom-select", value="all")
            _step(executor, page, user_ctx, ledger, "set_value", "qbank-list-page-size-select", value="25")
            q_chk = page.evaluate("() => ({ total: document.querySelectorAll('[data-question-id]').length })")
            sweeper.record_dynamic_check("bank", "question_list_data_question_id", q_chk["total"] > 0, q_chk)
            det_tid = f"qbank-list-item-detail-{Q_MCQ_ID}-btn"
            if page.locator(f'[data-testid="{det_tid}"]').count() > 0:
                ok_det = _step(
                    executor, page, user_ctx, ledger, "click", det_tid, record_id="qbank-list-item-detail-btn",
                    post_check=lambda pg: (bool(pg.locator('[data-testid="qbank-detail-modal"]').is_visible()), "detail_modal"),
                    wait_ms=300,
                )
                if ok_det:
                    _step(executor, page, user_ctx, ledger, "wait_for", "qbank-detail-modal", selector='[data-testid="qbank-detail-modal"]')
                    sweeper.sweep(page, "bank", "question_detail_modal", '[data-testid="qbank-detail-modal"]')
                    _step(executor, page, user_ctx, ledger, "click", "qbank-detail-edit-btn", wait_ms=200)
                    _step(executor, page, user_ctx, ledger, "type", "qbank-detail-explanation-textarea", text="Giải thích chi tiết sửa ở Ngân hàng", mode="replace")
                    _step(executor, page, user_ctx, ledger, "click", "qbank-detail-save-btn", wait_ms=300)
                    _step(executor, page, user_ctx, ledger, "click", "qbank-detail-close-btn", allow_fail_no_record=True, wait_ms=180)
        rec("exam_bank_question_list", ok_list, f"listView={ok_list}")

        # 6. Live BE PUT /questions/{id} persistence via bank patch_question tool
        b_patch = quanta_exec_tool_step(
            executor, page, user_ctx, tool_name="exam.reviewAction",
            args={
                "reviewAction": "patch_question", "targetScreen": "bank", "questionId": Q_MCQ_ID,
                "patch": {"question": f"{PREFIX} Câu đã sửa trực tiếp từ Bước 4!", "questionType": "ESSAY", "options": [], "sampleAnswer": "Đáp án mẫu từ Ngân hàng"},
            },
            target_screen="bank", suite=suite, wait_ms=300,
        )
        db_row = pg_exec(f"SELECT extra_metadata::jsonb->>'questionType', jsonb_array_length(options), correct_answer_id FROM exams.questions WHERE id='{Q_MCQ_ID}';")
        db_txt = db_row.stdout.strip()
        rec("exam_bank_be_put_multiformat_persist", bool(b_patch.get("ok")) and db_txt.startswith("ESSAY|0|"), f"toolOk={b_patch.get('ok')} db={db_txt!r}")

        # 7. Answer Key & Analytics Tabs
        _step(executor, page, user_ctx, ledger, "click", "qbank-header-tab-answer_key-btn", wait_ms=300)
        _step(executor, page, user_ctx, ledger, "wait_for", "qbank-answer-key-view", selector='[data-testid="qbank-answer-key-view"]')
        sweeper.sweep(page, "bank", "answer_key_view", '[data-testid="qbank-answer-key-view"]')

        _step(executor, page, user_ctx, ledger, "click", "qbank-header-tab-analytics-btn", wait_ms=350)
        sweeper.sweep(page, "bank", "analytics_view", '[data-testid="qbank-studio-header"]')

        # 8. Export Modal (15 elements — open via guarded PDF button, toggle options & close cleanly)
        _step(executor, page, user_ctx, ledger, "click", "qbank-header-tab-preview_paper-btn", wait_ms=250)
        ok_exp = _step(
            executor, page, user_ctx, ledger, "click", "qbank-header-export-pdf-btn",
            post_check=lambda pg: (bool(pg.locator('[data-testid="qbank-export-modal"]').is_visible()), "export_modal"),
            wait_ms=300,
        )
        if ok_exp:
            sweeper.sweep(page, "bank", "export_modal", '[data-testid="qbank-export-modal"]')
            _step(executor, page, user_ctx, ledger, "click", "qbank-export-modal-scope-omr-btn", wait_ms=100)
            _step(executor, page, user_ctx, ledger, "click", "qbank-export-modal-scope-written-btn", wait_ms=100)
            _step(executor, page, user_ctx, ledger, "click", "qbank-export-modal-scope-all-btn", wait_ms=100)
            _step(executor, page, user_ctx, ledger, "click", "qbank-export-modal-merge-single-btn", allow_fail_no_record=True, wait_ms=100)
            _step(executor, page, user_ctx, ledger, "click", "qbank-export-modal-merge-zip-btn", allow_fail_no_record=True, wait_ms=100)
            _step(executor, page, user_ctx, ledger, "click", "qbank-export-modal-select-all-btn", allow_fail_no_record=True, wait_ms=100)
            _step(executor, page, user_ctx, ledger, "set_value", "qbank-export-modal-omr-checkbox", value=True, checked=True)
            _step(executor, page, user_ctx, ledger, "click", "qbank-export-modal-omr-mode-per-variant-btn", allow_fail_no_record=True, wait_ms=150)
            _step(executor, page, user_ctx, ledger, "click", "qbank-export-modal-omr-mode-shared-btn", allow_fail_no_record=True, wait_ms=150)
            _step(executor, page, user_ctx, ledger, "click", "qbank-export-modal-select-current-btn", allow_fail_no_record=True, wait_ms=100)
            _step(executor, page, user_ctx, ledger, "set_value", "qbank-export-modal-answerkey-checkbox", value=True, checked=True)
            _step(executor, page, user_ctx, ledger, "set_value", "qbank-export-modal-explanation-checkbox", value=True, checked=True)
            _step(executor, page, user_ctx, ledger, "click", "qbank-export-modal-cancel-btn", wait_ms=180)
        rec("exam_bank_export_modal", ok_exp and ok_hdr, f"exportModal={ok_exp}")
        from quanta_exam_bank_part2_suite import run_exam_bank_part2_suite
        results.extend(run_exam_bank_part2_suite(executor, page, user_ctx, ledger, sweeper))
        # 8b. Đợt C3 header buttons: Save Exam, Export OMR PDF, Assign to Group (after part2 keeps fixture order intact)
        _step(executor, page, user_ctx, ledger, "click", "qbank-header-save-exam-btn", allow_fail_no_record=True, wait_ms=500)
        _step(executor, page, user_ctx, ledger, "click", "qbank-header-export-omr-btn", allow_fail_no_record=True, wait_ms=650)
        if _step(executor, page, user_ctx, ledger, "click", "qbank-header-assign-group-btn", allow_fail_no_record=True, wait_ms=650):
            if page.locator('[data-testid="assign-study-cancel-btn"]').is_visible():
                _step(executor, page, user_ctx, ledger, "click", "assign-study-cancel-btn", allow_fail_no_record=True, wait_ms=250)
            elif page.locator('[data-testid="assign-study-close-btn"]').is_visible():
                _step(executor, page, user_ctx, ledger, "click", "assign-study-close-btn", allow_fail_no_record=True, wait_ms=250)
        # 8c. Empty Step 4 back-to-review button (intercept /questions + /exams/workspace/sync -> [] + clear storages + reload)
        p_key = f"quizgen_pending_review_questions_{uid}"
        s_key = f"quizgen_saved_exams_{uid}"
        orig_p = page.evaluate("(k) => localStorage.getItem(k)", p_key)
        orig_s = page.evaluate("(k) => localStorage.getItem(k)", s_key)
        def _empty_qs(route: Any) -> None:
            route.fulfill(status=200, content_type="application/json", body="[]")
        def _empty_sync(route: Any) -> None:
            if route.request.method.upper() == "GET":
                route.fulfill(status=200, content_type="application/json", body='{"questions":[],"examMeta":null,"updatedAtMs":0}')
            else:
                route.fulfill(status=200, content_type="application/json", body='{"ok":true}')
        page.route("**/exams/questions*", _empty_qs)
        page.route("**/questions*", _empty_qs)
        page.route("**/exams/workspace/sync*", _empty_sync)
        try:
            page.evaluate(
                """({ qk, pk, sk }) => {
                    localStorage.setItem(qk, '[]');
                    localStorage.setItem(pk, '[]');
                    localStorage.removeItem(sk);
                    sessionStorage.removeItem(pk);
                }""",
                {"qk": q_key, "pk": p_key, "sk": s_key},
            )
            page.reload(wait_until="domcontentloaded")
            page.wait_for_timeout(1200)
            nav_screen_via_ui(page, "bank")
            page.wait_for_timeout(450)
            if page.locator('[data-testid="qbank-empty-approved-state"]').is_visible():
                _step(executor, page, user_ctx, ledger, "wait_for", "qbank-empty-approved-state", allow_fail_no_record=True, wait_ms=120)
            if page.locator('[data-testid="qbank-empty-back-review-btn"]').is_visible():
                _step(executor, page, user_ctx, ledger, "click", "qbank-empty-back-review-btn", allow_fail_no_record=True, wait_ms=350)
        finally:
            page.unroute("**/exams/questions*", _empty_qs)
            page.unroute("**/questions*", _empty_qs)
            page.unroute("**/exams/workspace/sync*", _empty_sync)
            page.evaluate(
                """({ pk, pv, sk, sv }) => {
                    if (pv === null || pv === undefined) localStorage.removeItem(pk); else localStorage.setItem(pk, pv);
                    if (sv === null || sv === undefined) localStorage.removeItem(sk); else localStorage.setItem(sk, sv);
                }""",
                {"pk": p_key, "pv": orig_p, "sk": s_key, "sv": orig_s},
            )
    finally:
        page.evaluate(
            """({ key, prev }) => {
                if (prev === null || prev === undefined) localStorage.removeItem(key);
                else localStorage.setItem(key, prev);
            }""",
            {"key": q_key, "prev": orig_q},
        )
    return results
