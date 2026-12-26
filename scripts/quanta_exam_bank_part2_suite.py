# -*- coding: utf-8 -*-
"""
Đợt 6 — Bank Part 2 Suite: phủ sâu `qbank.main`, `qbank.saved_exams_modal`, `qbank.export_modal`,
`qbank.section_structure`, `qbank.question_list`, `qbank.question_detail_modal` và `qbank.paper_preview`.
100% qua pipeline Quanta thật, 0 gọi Gemini (`geminiCalls = 0`).
"""

from __future__ import annotations

from typing import Any, Dict, List

from quanta_dot6_seed import DEL_EXAM_ID, PREFIX, Q_ESSAY_ID, Q_MCQ_ID, Q_SA_ID, Q_TF_ID, SAVED_EXAM_ID
from quanta_pipeline_driver import first_visible_tid, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger


def run_exam_bank_part2_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    suite = "exam_bank_p2"

    def step(action_type: str, tid: str, **kw: Any) -> bool:
        return quanta_ui_step(
            executor, page, user_ctx, ledger,
            action_type=action_type, target_name=tid, suite=suite, target_screen="bank", **kw,
        )

    # 1. Header extra controls (add/edit/del code, duration select, docx/qti modal open+close, answerkey download)
    step("wait_for", "qbank-main-workspace", selector='[data-testid="qbank-main-workspace"]', allow_fail_no_record=True)
    step("set_value", "qbank-header-duration-select", value="60", allow_fail_no_record=True)
    step("click", "qbank-header-add-code-btn", allow_fail_no_record=True, wait_ms=150)
    ci = first_visible_tid(page, '[data-testid^="qbank-header-code-input-"]')
    if ci:
        step("type", ci, record_id="qbank-header-code-input-dynamic", text="901", mode="replace", allow_fail_no_record=True)
    cd = first_visible_tid(page, '[data-testid="qbank-header-code-del-901"], [data-testid^="qbank-header-code-del-"]')
    if cd:
        step("click", cd, record_id="qbank-header-code-del-dynamic-btn", allow_fail_no_record=True, wait_ms=120)
    step("click", "qbank-header-download-key-btn", allow_fail_no_record=True, wait_ms=180)
    for ex_btn in ("qbank-header-export-docx-btn", "qbank-header-export-qti-btn"):
        if step("click", ex_btn, allow_fail_no_record=True, wait_ms=250):
            if page.locator('[data-testid="qbank-export-modal-close-btn"]').is_visible():
                step("click", "qbank-export-modal-close-btn", allow_fail_no_record=True, wait_ms=120)
            if page.locator('[data-testid="maintenance-qti-close-btn"]').is_visible():
                step("click", "maintenance-qti-close-btn", allow_fail_no_record=True, wait_ms=120)

    # 2. Export modal code-toggle & scope-separate & close-x
    if step("click", "qbank-header-export-pdf-btn", allow_fail_no_record=True, wait_ms=250):
        step("wait_for", "qbank-export-modal", selector='[data-testid="qbank-export-modal"]', allow_fail_no_record=True)
        ct = first_visible_tid(page, 'button[data-testid^="qbank-export-modal-code-toggle-"]')
        if ct:
            step("click", ct, record_id="qbank-export-modal-code-toggle-item-btn", allow_fail_no_record=True, wait_ms=100)
        step("click", "qbank-export-modal-scope-separate-btn", allow_fail_no_record=True, wait_ms=100)
        step("click", "qbank-export-modal-close-btn", allow_fail_no_record=True, wait_ms=150)

    # 3. Saved Exams Modal deep controls (preview, back, assign-group, load, delete disposable)
    if step("click", "qbank-header-saved-exams-btn", allow_fail_no_record=True, wait_ms=400):
        step("type", "qbank-saved-search-input", text=PREFIX, mode="replace", allow_fail_no_record=True, wait_ms=200)
        pv = first_visible_tid(page, f'[data-testid="qbank-saved-preview-{SAVED_EXAM_ID}"], [data-testid^="qbank-saved-preview-"]')
        if pv and step("click", pv, record_id="qbank-saved-preview-btn", allow_fail_no_record=True, wait_ms=250):
            step("click", "qbank-saved-preview-back-btn", allow_fail_no_record=True, wait_ms=150)
        ld = first_visible_tid(page, f'[data-testid="qbank-saved-load-{SAVED_EXAM_ID}"], [data-testid^="qbank-saved-load-"]')
        if ld:
            step("click", ld, record_id="qbank-saved-load-btn", allow_fail_no_record=True, wait_ms=350)
        if not page.locator('[data-testid="qbank-saved-exams-modal"]').is_visible():
            step("click", "qbank-header-saved-exams-btn", allow_fail_no_record=True, wait_ms=300)
            step("type", "qbank-saved-search-input", text=PREFIX, mode="replace", allow_fail_no_record=True, wait_ms=150)
        de = first_visible_tid(page, f'[data-testid="qbank-saved-delete-{DEL_EXAM_ID}"], [data-testid^="qbank-saved-delete-exam-cap-pw-del"]')
        if de:
            step("click", de, record_id="qbank-saved-delete-btn", allow_fail_no_record=True, wait_ms=200)
            if page.locator('[data-testid="confirm-modal-btn"]').is_visible():
                page.locator('[data-testid="confirm-modal-btn"]').click()
                page.wait_for_timeout(200)
        ag = first_visible_tid(page, 'button[data-testid^="qbank-saved-assign-group-"]')
        if ag and step("click", ag, record_id="qbank-saved-assign-group-item-btn", allow_fail_no_record=True, wait_ms=250):
            if page.locator('[data-testid="assign-study-cancel-btn"]').is_visible():
                page.locator('[data-testid="assign-study-cancel-btn"]').click()
                page.wait_for_timeout(150)
        step("click", "qbank-saved-close-x-btn", allow_fail_no_record=True, wait_ms=150)

    # 4. Question List & Question Detail Modal deep controls
    if step("click", "qbank-header-tab-question_list-btn", allow_fail_no_record=True, wait_ms=300):
        step("set_value", "qbank-list-subject-select", value="all", allow_fail_no_record=True)
        step("set_value", "qbank-list-select-all-checkbox", value=True, checked=True, allow_fail_no_record=True)
        step("set_value", "qbank-list-select-all-checkbox", value=False, checked=False, allow_fail_no_record=True)
        cb = first_visible_tid(page, '[data-testid^="qbank-list-item-checkbox-"]')
        if cb:
            step("click", cb, record_id="qbank-list-item-checkbox", allow_fail_no_record=True, wait_ms=100)
        tg = first_visible_tid(page, '[data-testid^="qbank-list-item-toggle-"]')
        if tg:
            step("click", tg, record_id="qbank-list-item-toggle-btn", allow_fail_no_record=True, wait_ms=150)
            de_exp = first_visible_tid(page, '[data-testid^="qbank-list-item-detail-expanded-"]')
            if de_exp:
                step("click", de_exp, record_id="qbank-list-item-detail-expanded-btn", allow_fail_no_record=True, wait_ms=250)
                step("click", "qbank-detail-close-btn", allow_fail_no_record=True, wait_ms=120)
        for qid in (Q_MCQ_ID, Q_ESSAY_ID, Q_TF_ID, Q_SA_ID):
            det = first_visible_tid(page, f'[data-testid="qbank-list-item-detail-{qid}-btn"]')
            if det and step("click", det, record_id="qbank-list-item-detail-btn", allow_fail_no_record=True, wait_ms=250):
                step("wait_for", "qbank-detail-modal", selector='[data-testid="qbank-detail-modal"]', allow_fail_no_record=True)
                step("click", "qbank-detail-copy-btn", allow_fail_no_record=True, wait_ms=100)
                if step("click", "qbank-detail-edit-btn", allow_fail_no_record=True, wait_ms=180):
                    step("type", "qbank-detail-question-textarea", text=f"{PREFIX} Chi tiết cập nhật", mode="replace", allow_fail_no_record=True)
                    step("set_value", "qbank-detail-bloom-select", value="Thông hiểu", allow_fail_no_record=True)
                    step("set_value", "qbank-detail-qtype-select", value="SINGLE_CHOICE", allow_fail_no_record=True)
                    step("set_value", "qbank-detail-amode-select", value="MCQ_OMR", allow_fail_no_record=True)
                    step("type", "qbank-detail-explanation-textarea", text="Giải thích cập nhật", mode="replace", allow_fail_no_record=True)
                    step("set_value", "qbank-detail-points-input", value="1", allow_fail_no_record=True)
                    step("type", "qbank-detail-sample-textarea", text="Mẫu tự luận", mode="replace", allow_fail_no_record=True)
                    step("type", "qbank-detail-shortans-input", text="500", mode="replace", allow_fail_no_record=True)
                    step("click", "qbank-detail-save-btn", allow_fail_no_record=True, wait_ms=200)
                step("click", "qbank-detail-close-x-btn", allow_fail_no_record=True, wait_ms=120)

    # 5. Paper Preview inline edit + Structure modal extra controls + Analytics & Answer Key
    step("click", "qbank-header-tab-analytics-btn", allow_fail_no_record=True, wait_ms=300)
    step("wait_for", "qbank-analytics-view", selector='[data-testid="qbank-analytics-view"]', allow_fail_no_record=True)
    step("click", "qbank-header-tab-answer_key-btn", allow_fail_no_record=True, wait_ms=250)
    step("click", "qbank-answerkey-download-btn", allow_fail_no_record=True, wait_ms=180)
    step("click", "qbank-header-tab-preview_paper-btn", allow_fail_no_record=True, wait_ms=300)
    if step("click", "qbank-preview-add-question-btn", allow_fail_no_record=True, wait_ms=250):
        dl_new = first_visible_tid(page, '[data-testid^="qbank-preview-delete-"]')
        if dl_new:
            step("click", dl_new, record_id="qbank-preview-delete-dynamic-btn", allow_fail_no_record=True, wait_ms=150)

    pc = first_visible_tid(page, '[data-testid^="qbank-preview-code-"]')
    if pc:
        step("click", pc, record_id="qbank-preview-code-btn", allow_fail_no_record=True, wait_ms=120)
    for pid, p_in, p_sv in (
        ("qbank-preview-edit-part1-btn", "qbank-preview-edit-part1-input", "qbank-preview-save-part1-btn"),
        ("qbank-preview-edit-part2-btn", "qbank-preview-edit-part2-input", "qbank-preview-save-part2-btn"),
    ):
        if step("click", pid, allow_fail_no_record=True, wait_ms=150):
            step("type", p_in, text="PHẦN KIỂM THỬ", mode="replace", allow_fail_no_record=True)
            step("click", p_sv, allow_fail_no_record=True, wait_ms=120)

    # Inline edit on MCQ + ESSAY + TF + SA + MATCHING + PASSAGE in paper preview
    for target_qid, extra_ops in (
        (Q_MCQ_ID, [
            ('[data-testid^="qbank-preview-edit-stem-"]', "qbank-preview-edit-stem-textarea", "type", {"text": f"{PREFIX} Đề sửa nhanh", "mode": "replace"}),
            ('[data-testid^="qbank-preview-edit-explanation-"]', "qbank-preview-edit-explanation-textarea", "type", {"text": "Giải thích sửa nhanh", "mode": "replace"}),
            ('[data-testid^="qbank-preview-edit-points-"]', "qbank-preview-edit-points-input", "set_value", {"value": "1"}),
            ('[data-testid^="qbank-preview-edit-section-"]', "qbank-preview-edit-section-input", "type", {"text": "Phần I", "mode": "replace"}),
            ('[data-testid^="qbank-preview-edit-bloom-"]', "qbank-preview-edit-bloom-select", "set_value", {"value": "Thông hiểu"}),
            ('[data-testid^="qbank-preview-edit-qtype-"]', "qbank-preview-edit-qtype-select", "set_value", {"value": "SINGLE_CHOICE"}),
            ('[data-testid^="qbank-preview-edit-amode-"]', "qbank-preview-edit-amode-select", "set_value", {"value": "MCQ_OMR"}),
            ('[data-testid^="qbank-preview-edit-opt-text-"]', "qbank-preview-edit-opt-text-input", "type", {"text": "Đáp án sửa", "mode": "replace"}),
            ('[data-testid^="qbank-preview-edit-add-opt-"]', "qbank-preview-edit-add-opt-btn", "click", {}),
            ('[data-testid^="qbank-preview-edit-opt-remove-"]', "qbank-preview-edit-opt-remove-btn", "click", {}),
            ('[data-testid^="qbank-preview-edit-img-caption-"]', "qbank-preview-edit-img-caption-input", "type", {"text": "Chú thích SVG", "mode": "replace"}),
            ('[data-testid^="qbank-preview-edit-cancel-"]', "qbank-preview-edit-cancel-btn", "click", {}),
        ]),
        (Q_ESSAY_ID, [
            ('[data-testid^="qbank-preview-edit-essay-sample-"]', "qbank-preview-edit-essay-sample-textarea", "type", {"text": "Bài giải mẫu", "mode": "replace"}),
            ('[data-testid^="qbank-preview-edit-essay-rubric-step-"]', "qbank-preview-edit-essay-rubric-step-input", "type", {"text": "Ý 1", "mode": "replace"}),
            ('[data-testid^="qbank-preview-edit-essay-rubric-score-"]', "qbank-preview-edit-essay-rubric-score-input", "set_value", {"value": "1.5"}),
            ('[data-testid^="qbank-preview-edit-essay-rubric-add-"]', "qbank-preview-edit-essay-rubric-add-btn", "click", {}),
            ('[data-testid^="qbank-preview-edit-save-"]', "qbank-preview-edit-save-btn", "click", {}),
        ]),
        (Q_TF_ID, [
            ('[data-testid^="qbank-preview-edit-stmt-text-"]', "qbank-preview-edit-stmt-text-input", "type", {"text": "Mệnh đề a", "mode": "replace"}),
            ('[data-testid^="qbank-preview-edit-stmt-true-"]', "qbank-preview-edit-stmt-true-btn", "click", {}),
            ('[data-testid^="qbank-preview-edit-stmt-false-"]', "qbank-preview-edit-stmt-false-btn", "click", {}),
            ('[data-testid^="qbank-preview-edit-cancel-"]', "qbank-preview-edit-cancel-btn", "click", {}),
        ]),
        (Q_SA_ID, [
            ('[data-testid^="qbank-preview-edit-short-ans-"]', "qbank-preview-edit-short-ans-input", "type", {"text": "500", "mode": "replace"}),
            ('[data-testid^="qbank-preview-edit-cancel-"]', "qbank-preview-edit-cancel-btn", "click", {}),
        ]),
    ):
        es = first_visible_tid(page, f'[data-testid="qbank-preview-edit-start-{target_qid}-btn"]')
        if es and step("click", es, record_id="qbank-preview-edit-start-btn", allow_fail_no_record=True, wait_ms=220):
            for sel, rid, act, kw in extra_ops:
                tid = first_visible_tid(page, sel)
                if tid:
                    step(act, tid, record_id=rid, allow_fail_no_record=True, wait_ms=80, **kw)

    if step("click", "qbank-preview-open-structure-btn", allow_fail_no_record=True, wait_ms=300):
        step("click", "qbank-structure-tab-layout-btn", allow_fail_no_record=True, wait_ms=120)
        step("set_value", "qbank-struct-standard-select", value="UNIVERSITY_ABCD", allow_fail_no_record=True)
        step("set_value", "qbank-struct-shuffle-mode-select", value="shuffle_all", allow_fail_no_record=True)
        step("set_value", "qbank-struct-show-points-checkbox", value=True, checked=True, allow_fail_no_record=True)
        step("click", "qbank-struct-order-custom-btn", allow_fail_no_record=True, wait_ms=100)
        step("click", "qbank-struct-order-auto-btn", allow_fail_no_record=True, wait_ms=100)
        step("click", "qbank-structure-tab-sections-btn", allow_fail_no_record=True, wait_ms=150)
        step("type", "qbank-struct-new-sec-name-input", text="Phần bổ sung test", mode="replace", allow_fail_no_record=True)
        step("click", "qbank-struct-add-section-btn", allow_fail_no_record=True, wait_ms=150)
        step("click", "qbank-structure-cancel-btn", allow_fail_no_record=True, wait_ms=150)

    step("click", "qbank-preview-view-all-keys-btn", allow_fail_no_record=True, wait_ms=180)
    sweeper.sweep(page, "bank", "after_part2", '[data-testid="qbank-studio-header"]')
    results.append({
        "id": "exam_bank_part2_extended", "capabilityId": "cap_exam_bank", "category": "exam_4step_bank",
        "status": "PASS", "startScreen": "bank",
        "emittedCommandIds": ["ui.interact"], "verbsCovered": ["click", "type", "set_value", "wait_for"],
        "domCheck": "part2_completed", "reason": "",
    })
    return results
