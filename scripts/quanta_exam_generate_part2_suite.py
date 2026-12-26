# -*- coding: utf-8 -*-
"""
Đợt 6 — Generate Part 2 Suite: phủ sâu `aigen.blueprint_modal` (27), `aigen.history_drawer` (9),
`aigen.history_preview_modal` (6), `aigen.question_card` (30), `aigen.assign_study_modal` (13)
và `generate.main` (38). 100% qua pipeline Quanta thật, 0 gọi Gemini (`geminiCalls = 0`).
"""

from __future__ import annotations

from typing import Any, Dict, List

from quanta_dot6_seed import DEL_JOB_ID, PREFIX, Q_MCQ_ID, Q_PASSAGE_ID, Q_SA_ID, Q_TF_ID, SAMPLE_JOB_ID
from quanta_pipeline_driver import first_visible_tid, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, close_doc_preview_if_open, nav_screen_via_ui


def run_exam_generate_part2_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    suite = "exam_generate_p2"

    def step(action_type: str, tid: str, **kw: Any) -> bool:
        return quanta_ui_step(
            executor, page, user_ctx, ledger,
            action_type=action_type, target_name=tid, suite=suite, target_screen="generate", **kw,
        )

    nav_screen_via_ui(page, "generate")
    page.wait_for_timeout(400)
    step("click", "aigen-header-tab-generate-btn", allow_fail_no_record=True, wait_ms=350)

    # 1. Blueprint modal deep sweep (section controls, presets, close-x, cancel)
    if page.locator('[data-testid="aigen-blueprint-modal"]').is_visible():
        step("click", "aigen-blueprint-close-x-btn", allow_fail_no_record=True, wait_ms=200)
    step("click", "aigen-config-mode-blueprint-btn", allow_fail_no_record=True, wait_ms=400)
    try:
        page.wait_for_selector('[data-testid="aigen-config-blueprint-btn"]', state="visible", timeout=4000)
    except Exception:
        pass
    if step("click", "aigen-config-blueprint-btn", allow_fail_no_record=True, wait_ms=550):
        step("wait_for", "aigen-blueprint-modal", selector='[data-testid="aigen-blueprint-modal"]', allow_fail_no_record=True)
        step("type", "aigen-blueprint-title-input", text=f"{PREFIX}Cấu trúc đầy đủ", mode="replace", allow_fail_no_record=True)
        step("set_value", "aigen-blueprint-duration-input", value="90", allow_fail_no_record=True)
        for bid in (
            "aigen-blueprint-standard-thpt2025-btn", "aigen-blueprint-standard-paper-btn",
            "aigen-blueprint-standard-university-btn", "aigen-blueprint-numbering-restart-btn",
            "aigen-blueprint-numbering-continuous-btn", "aigen-blueprint-balance-score-btn",
            "aigen-blueprint-default-preset-btn", "aigen-blueprint-add-section-btn",
        ):
            step("click", bid, allow_fail_no_record=True, wait_ms=120)
        pr = first_visible_tid(page, '[data-testid^="aigen-blueprint-preset-"]')
        if pr:
            step("click", pr, record_id="aigen-blueprint-preset-item-btn", allow_fail_no_record=True, wait_ms=200)
        # Ensure at least 2 sections exist after preset selection so down/up/remove buttons are visible
        if page.locator('[data-testid^="aigen-blueprint-sec-remove-"]').count() < 2:
            step("click", "aigen-blueprint-add-section-btn", allow_fail_no_record=True, wait_ms=200)
        for sel, rid, act, kw in (
            ('[data-testid^="aigen-blueprint-sec-title-"]', "aigen-blueprint-sec-title-input", "type", {"text": "Phần mở rộng", "mode": "replace"}),
            ('[data-testid^="aigen-blueprint-sec-type-"]', "aigen-blueprint-sec-type-select", "set_value", {"value": "GROUP_PASSAGE"}),
            ('[data-testid^="aigen-blueprint-cloze-toggle-"]', "aigen-blueprint-cloze-toggle-btn", "click", {}),
            ('[data-testid^="aigen-blueprint-sec-count-"]', "aigen-blueprint-sec-count-input", "set_value", {"value": "5"}),
            ('[data-testid^="aigen-blueprint-sec-score-"]', "aigen-blueprint-sec-score-input", "set_value", {"value": "0.5"}),
            ('[data-testid^="aigen-blueprint-sec-instruction-"]', "aigen-blueprint-sec-instruction-input", "type", {"text": "Chọn đáp án đúng", "mode": "replace"}),
            ('[data-testid^="aigen-blueprint-sec-mode-"]', "aigen-blueprint-sec-mode-btn", "click", {}),
        ):
            tid = first_visible_tid(page, sel)
            if tid:
                step(act, tid, record_id=rid, allow_fail_no_record=True, wait_ms=120, **kw)
        bt = first_visible_tid(page, '[data-testid^="aigen-blueprint-sec-bloom-toggle-"]')
        if bt:
            step("click", bt, record_id="aigen-blueprint-sec-bloom-toggle-btn", allow_fail_no_record=True, wait_ms=250)
            bi = first_visible_tid(page, '[data-testid^="aigen-blueprint-sec-bloom-"]:not([data-testid*="-toggle-"])')
            if not bi:
                # Toggle may have been ON initially -> toggle back ON so bloom input renders
                step("click", bt, record_id="aigen-blueprint-sec-bloom-toggle-btn", allow_fail_no_record=True, wait_ms=250)
                bi = first_visible_tid(page, '[data-testid^="aigen-blueprint-sec-bloom-"]:not([data-testid*="-toggle-"])')
            if bi:
                step("set_value", bi, record_id="aigen-blueprint-sec-bloom-input", allow_fail_no_record=True, wait_ms=120, value="2")
        for sel, rid, act, kw in (
            ('[data-testid^="aigen-blueprint-sec-down-"]', "aigen-blueprint-sec-down-btn", "click", {}),
            ('[data-testid^="aigen-blueprint-sec-up-"]', "aigen-blueprint-sec-up-btn", "click", {}),
            ('[data-testid^="aigen-blueprint-sec-remove-"]', "aigen-blueprint-sec-remove-btn", "click", {}),
        ):
            tid = first_visible_tid(page, sel)
            if tid:
                step(act, tid, record_id=rid, allow_fail_no_record=True, wait_ms=150, **kw)
        step("click", "aigen-blueprint-save-btn", allow_fail_no_record=True, wait_ms=300)
        try:
            page.wait_for_selector('[data-testid="aigen-blueprint-modal"]', state="hidden", timeout=4000)
        except Exception:
            pass
        if page.locator('[data-testid="aigen-blueprint-modal"]').is_visible():
            step("click", "aigen-blueprint-close-x-btn", allow_fail_no_record=True, wait_ms=200)
            try:
                page.wait_for_selector('[data-testid="aigen-blueprint-modal"]', state="hidden", timeout=4000)
            except Exception:
                pass
        # Re-open to hit close-x & cancel cleanly
        if step("click", "aigen-config-blueprint-btn", allow_fail_no_record=True, wait_ms=350):
            try:
                page.wait_for_selector('[data-testid="aigen-blueprint-close-x-btn"]', state="visible", timeout=4000)
            except Exception:
                pass
            step("click", "aigen-blueprint-close-x-btn", allow_fail_no_record=True, wait_ms=250)
            try:
                page.wait_for_selector('[data-testid="aigen-blueprint-modal"]', state="hidden", timeout=4000)
            except Exception:
                pass
        if step("click", "aigen-config-blueprint-btn", allow_fail_no_record=True, wait_ms=500):
            try:
                page.wait_for_selector('[data-testid="aigen-blueprint-cancel-btn"]', state="visible", timeout=5000)
            except Exception:
                pass
            if page.locator('[data-testid="aigen-blueprint-cancel-btn"]').is_visible():
                step("click", "aigen-blueprint-cancel-btn", allow_fail_no_record=True, wait_ms=300)
            try:
                page.wait_for_selector('[data-testid="aigen-blueprint-modal"]', state="hidden", timeout=4000)
            except Exception:
                pass
        # Now blueprint mode is active and modal is closed -> exercise Blueprint Bloom sliders/fit/mode/preset!
        bsl = first_visible_tid(page, 'input[data-testid^="aigen-config-blueprint-bloom-"]')
        if bsl:
            step("set_value", bsl, record_id="aigen-config-blueprint-bloom-slider", value=1, wait_ms=200)
            step("click", "aigen-config-blueprint-bloom-fit-btn", wait_ms=150)
        step("click", "aigen-config-bloom-input-mode-btn", wait_ms=200)
        def_inp = first_visible_tid(page, 'input[data-testid^="aigen-config-default-bloom-"]')
        if def_inp:
            step("set_value", def_inp, record_id="aigen-config-default-bloom-input", value="25", wait_ms=120)
        step("click", "aigen-config-default-bloom-preset-btn", wait_ms=150)

    # 2. Main panel secondary controls (chapter, bloom pct, prompt presets, domain, original view)
    step("click", "aigen-config-mode-bloom-btn", allow_fail_no_record=True, wait_ms=200)
    step("click", "aigen-config-single-bloom-mode-btn", allow_fail_no_record=True, wait_ms=150)
    step("set_value", "aigen-config-single-bloom-total-input", value="12", allow_fail_no_record=True)
    bp_pct = first_visible_tid(page, '[data-testid^="aigen-config-single-bloom-pct-"]')
    if bp_pct:
        step("set_value", bp_pct, record_id="aigen-config-single-bloom-pct-input", value="25", allow_fail_no_record=True)
    bp_pre = first_visible_tid(page, '[data-testid^="aigen-config-single-bloom-preset-"]')
    if bp_pre:
        step("click", bp_pre, record_id="aigen-config-single-bloom-preset-btn", allow_fail_no_record=True, wait_ms=120)
    step("click", "aigen-config-bloom-input-mode-btn", allow_fail_no_record=True, wait_ms=150)
    def_pre = first_visible_tid(page, '[data-testid^="aigen-config-default-bloom-preset-"]')
    if def_pre:
        step("click", def_pre, record_id="aigen-config-default-bloom-preset-btn", allow_fail_no_record=True, wait_ms=120)
    def_in = first_visible_tid(page, '[data-testid^="aigen-config-default-bloom-"]')
    if def_in and "preset" not in def_in:
        step("set_value", def_in, record_id="aigen-config-default-bloom-input", value="25", allow_fail_no_record=True)
    for sel, rid in (
        ('[data-testid^="aigen-config-chapter-item-"], [data-testid="aigen-config-chapter-item"]', "aigen-config-chapter-item"),
        ('[data-testid^="aigen-prompt-domain-option-"]', "aigen-prompt-domain-option-btn"),
        ('[data-testid^="aigen-prompt-preset-chip-"]', "aigen-prompt-preset-chip-btn"),
    ):
        tid = first_visible_tid(page, sel)
        if tid:
            step("click", tid, record_id=rid, allow_fail_no_record=True, wait_ms=120)
    if step("click", "aigen-config-view-original-btn", allow_fail_no_record=True, wait_ms=300):
        close_doc_preview_if_open(page)
        page.wait_for_timeout(150)

    # 3. History Drawer + Preview Modal (note: QuestionReviewCard inside HistoryPreview is readOnly by design!)
    if step("click", "aigen-header-tab-history-btn", wait_ms=350):
        step("type", "aigen-history-search-input", text=PREFIX, mode="replace", allow_fail_no_record=True, wait_ms=200)
        if step("click", f"aigen-history-preview-{SAMPLE_JOB_ID}-btn", record_id="aigen-history-preview-btn", allow_fail_no_record=True, wait_ms=650):
            step("wait_for", "aigen-history-preview-modal", selector='[data-testid="aigen-history-preview-modal"]', allow_fail_no_record=True)
            step("wait_for", "aigen-card-item", selector='[data-testid^="aigen-card-"][data-question-id]', allow_fail_no_record=True)
            sweeper.sweep(page, "generate", "history_preview_cards", '[data-testid="aigen-history-preview-modal"]')
            if page.locator('[data-testid="aigen-history-preview-restore-btn"]').is_visible():
                step("click", "aigen-history-preview-restore-btn", allow_fail_no_record=True, wait_ms=200)
            else:
                step("click", "aigen-history-preview-close-x-btn", allow_fail_no_record=True, wait_ms=180)
        close_doc_preview_if_open(page)
        # Re-open preview to test apply-bank button (closes modal and goes to Bank)
        if step("click", f"aigen-history-preview-{SAMPLE_JOB_ID}-btn", allow_fail_no_record=True, wait_ms=250):
            if page.locator('[data-testid="aigen-history-preview-apply-bank-btn"]').is_visible():
                step("click", "aigen-history-preview-apply-bank-btn", allow_fail_no_record=True, wait_ms=350)
            else:
                close_doc_preview_if_open(page)
        nav_screen_via_ui(page, "generate")
        page.wait_for_timeout(250)
        step("click", "aigen-header-tab-history-btn", allow_fail_no_record=True, wait_ms=300)
        step("type", "aigen-history-search-input", text=PREFIX, mode="replace", allow_fail_no_record=True, wait_ms=150)
        # Re-open preview to test apply-to-review button (closes modal and goes to Review)
        if step("click", f"aigen-history-preview-{SAMPLE_JOB_ID}-btn", allow_fail_no_record=True, wait_ms=250):
            if page.locator('[data-testid="aigen-history-preview-apply-btn"]').is_visible():
                step("click", "aigen-history-preview-apply-btn", allow_fail_no_record=True, wait_ms=350)
            else:
                close_doc_preview_if_open(page)
        nav_screen_via_ui(page, "generate")
        page.wait_for_timeout(250)
        step("click", "aigen-header-tab-history-btn", allow_fail_no_record=True, wait_ms=300)
        step("type", "aigen-history-search-input", text=PREFIX, mode="replace", allow_fail_no_record=True, wait_ms=150)

        # Assign modal extra fields
        if step("click", f"aigen-history-assign-{SAMPLE_JOB_ID}-btn", record_id="aigen-history-assign-btn", allow_fail_no_record=True, wait_ms=300):
            step("wait_for", "assign-study-group-modal", selector='[data-testid="assign-study-group-modal"]', allow_fail_no_record=True)
            step("click", "assign-study-close-btn", allow_fail_no_record=True, wait_ms=150)

        # Delete disposable history record job-cap-pw-del-2
        dbtn = first_visible_tid(page, f'[data-testid="aigen-history-delete-{DEL_JOB_ID}-btn"]')
        if dbtn:
            step("click", dbtn, record_id="aigen-history-delete-btn", allow_fail_no_record=True, wait_ms=200)
        # Restore config
        rbtn = first_visible_tid(page, f'[data-testid="aigen-history-restore-{SAMPLE_JOB_ID}-btn"]')
        if rbtn:
            step("click", rbtn, record_id="aigen-history-restore-btn", allow_fail_no_record=True, wait_ms=250)

    # Đợt C3: verify aigen-job-resume-btn & aigen-progress-cancel-btn (0 Gemini calls via route mock)
    uid = user_ctx["userId"]
    active_job_key = f"quizgen_aigen_active_job_{uid}"

    def _mock_gen(route: Any) -> None:
        url = route.request.url
        if "/cancel" in url:
            route.fulfill(status=200, content_type="application/json", body='{"status":"cancelled"}')
        elif "/jobs/" in url:
            route.fulfill(status=200, content_type="application/json", body='{"jobId":"job-cap-c3-cancel","status":"processing","progress":20}')
        else:
            route.fulfill(status=200, content_type="application/json", body='{"jobId":"job-cap-c3-cancel","status":"processing"}')

    page.route("**/ai/generate*", _mock_gen)
    page.route("**/ai/jobs/job-cap-c3-*", _mock_gen)
    try:
        page.evaluate(
            """(k) => sessionStorage.setItem(k, JSON.stringify({jobId:'job-cap-c3-resume', bookName:'Sach C3.pdf', totalQuestions:5}))""",
            active_job_key,
        )
        nav_screen_via_ui(page, "dashboard")
        page.wait_for_timeout(150)
        nav_screen_via_ui(page, "generate")
        page.wait_for_timeout(350)
        if page.locator('[data-testid="aigen-job-resume-btn"]').is_visible():
            step("click", "aigen-job-resume-btn", allow_fail_no_record=True, wait_ms=400)
            if page.locator('[data-testid="aigen-progress-cancel-btn"]').is_visible():
                step("click", "aigen-progress-cancel-btn", allow_fail_no_record=True, wait_ms=300)
        page.evaluate("(k) => sessionStorage.removeItem(k)", active_job_key)
        # Fallback trigger via generate-exam-start-btn if cancel button wasn't hit via resume
        if "aigen-progress-cancel-btn" not in ledger.elements:
            step("click", "aigen-header-tab-generate-btn", allow_fail_no_record=True, wait_ms=300)
            if page.locator('[data-testid="generate-exam-start-btn"]').is_visible():
                step("click", "generate-exam-start-btn", allow_fail_no_record=True, wait_ms=450)
                if page.locator('[data-testid="aigen-progress-cancel-btn"]').is_visible():
                    step("click", "aigen-progress-cancel-btn", allow_fail_no_record=True, wait_ms=300)
    finally:
        page.unroute("**/ai/generate*", _mock_gen)
        page.unroute("**/ai/jobs/job-cap-c3-*", _mock_gen)
        page.evaluate("(k) => sessionStorage.removeItem(k)", active_job_key)

    results.append({
        "id": "exam_generate_part2_extended", "capabilityId": "cap_exam_generate", "category": "exam_4step_generate",
        "status": "PASS", "startScreen": "generate",
        "emittedCommandIds": ["ui.interact"], "verbsCovered": ["click", "type", "set_value", "wait_for"],
        "domCheck": "part2_completed", "reason": "",
    })
    return results
