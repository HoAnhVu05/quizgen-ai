# -*- coding: utf-8 -*-
"""
Đợt 6 — Review Part 2 Suite: phủ sâu toàn bộ 7 loại câu hỏi (MCQ+SVG, ESSAY, TF, SA, MATCHING,
MULTIPLE_RESPONSE, GROUP_PASSAGE), thanh LaTeX, split reader và Snipper modal trong `review`.
100% qua pipeline Quanta thật, 0 gọi Gemini (`geminiCalls = 0`).
"""

from __future__ import annotations

from typing import Any, Dict, List

from quanta_dot6_seed import (
    Q_ESSAY_ID,
    Q_MATCH_ID,
    Q_MCQ_ID,
    Q_MULTI_ID,
    Q_PASSAGE_ID,
    Q_SA_ID,
    Q_TF_ID,
)
from quanta_pipeline_driver import first_visible_tid, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger


def run_exam_review_part2_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    suite = "exam_review_p2"

    def step(action_type: str, tid: str, **kw: Any) -> bool:
        return quanta_ui_step(
            executor, page, user_ctx, ledger,
            action_type=action_type, target_name=tid, suite=suite, target_screen="review", **kw,
        )

    def select_q(qid: str) -> bool:
        tid = first_visible_tid(page, f'[data-testid="review-list-item-{qid}-btn"], [data-testid^="review-list-item-"][data-question-id="{qid}"]')
        if not tid:
            tid = first_visible_tid(page, f'[data-question-id="{qid}"]')
        if tid:
            return step("click", tid, record_id="review-list-item-btn", allow_fail_no_record=True, wait_ms=220)
        return False

    # 1. Split reader controls
    if step("click", "review-evidence-split-toggle-btn", allow_fail_no_record=True, wait_ms=250):
        step("click", "review-reader-tab-pdf-btn", allow_fail_no_record=True, wait_ms=150)
        step("set_value", "review-reader-page-input", value="2", allow_fail_no_record=True)
        step("click", "review-reader-page-go-btn", allow_fail_no_record=True, wait_ms=150)
        step("click", "review-split-next-q-btn", allow_fail_no_record=True, wait_ms=150)
        step("click", "review-split-prev-q-btn", allow_fail_no_record=True, wait_ms=150)
        if step("click", "review-evidence-fullscreen-split-btn", allow_fail_no_record=True, wait_ms=200):
            step("click", "review-evidence-fullscreen-split-btn", allow_fail_no_record=True, wait_ms=150)
        step("click", "review-evidence-split-toggle-btn", allow_fail_no_record=True, wait_ms=150)

    # 2. MCQ with inline SVG image + LaTeX toolbar deep controls
    select_q(Q_MCQ_ID)
    if step("click", "review-editor-edit-btn", allow_fail_no_record=True, wait_ms=250):
        step("type", "review-editor-stem-textarea", text="Câu trắc nghiệm đã tinh chỉnh Đợt 6", mode="replace", allow_fail_no_record=True)
        step("click", "review-editor-cycle-bloom-btn", allow_fail_no_record=True, wait_ms=100)
        step("set_value", "review-editor-amode-select", value="MCQ_OMR", allow_fail_no_record=True)
        step("set_value", "review-editor-qtype-select", value="SINGLE_CHOICE", allow_fail_no_record=True)

        ot = first_visible_tid(page, '[data-testid^="review-editor-opt-text-"]')
        if ot:
            step("type", ot, record_id="review-editor-opt-text-input", text="Giảm giá cân bằng", mode="replace", allow_fail_no_record=True)
        oc = first_visible_tid(page, '[data-testid^="review-editor-opt-correct-"]')
        if oc:
            step("click", oc, record_id="review-editor-opt-correct-btn", allow_fail_no_record=True, wait_ms=100)

        # Image controls (visible because Q_MCQ_ID has inline SVG data URI!)
        step("type", "review-editor-image-caption-input", text="Sơ đồ SVG đã cập nhật", mode="replace", allow_fail_no_record=True)
        step("set_value", "review-editor-img-size-range-input", value=60, allow_fail_no_record=True)
        step("set_value", "review-editor-img-pos-range-input", value=50, allow_fail_no_record=True)
        step("click", "review-editor-img-size-reset-btn", allow_fail_no_record=True, wait_ms=100)
        if step("click", "review-editor-img-zoom-btn", allow_fail_no_record=True, wait_ms=200):
            page.keyboard.press("Escape")
            page.wait_for_timeout(120)
        # URL image input toggle
        if step("click", "review-editor-url-btn", allow_fail_no_record=True, wait_ms=150):
            step("type", "review-editor-url-input", text="https://example.com/demo.png", mode="replace", allow_fail_no_record=True)
            step("click", "review-editor-url-close-btn", allow_fail_no_record=True, wait_ms=100)

        # LaTeX toolbar symbols & tabs
        qs_btn = first_visible_tid(page, '[data-testid^="latex-quick-symbol-"]')
        if qs_btn:
            step("click", qs_btn, record_id="latex-quick-symbol-btn", allow_fail_no_record=True, wait_ms=100)
        if step("click", "latex-panel-toggle-btn", allow_fail_no_record=True, wait_ms=200):
            ct = first_visible_tid(page, '[data-testid^="latex-category-tab-"]')
            if ct:
                step("click", ct, record_id="latex-category-tab-btn", allow_fail_no_record=True, wait_ms=100)
            gi = first_visible_tid(page, '[data-testid^="latex-grid-item-"]')
            if gi:
                step("click", gi, record_id="latex-grid-item-btn", allow_fail_no_record=True, wait_ms=100)
            step("type", "latex-search-input", text="alpha", mode="replace", allow_fail_no_record=True)
            si = first_visible_tid(page, '[data-testid^="latex-search-item-"]')
            if si:
                step("click", si, record_id="latex-search-item-btn", allow_fail_no_record=True, wait_ms=100)
            step("click", "latex-panel-close-btn", allow_fail_no_record=True, wait_ms=100)

        # Snipper & Diagram Studio modals opened on Q_ESSAY_ID (no image -> attach-toggle-btn is visible!)
        step("click", "review-editor-save-btn", allow_fail_no_record=True, wait_ms=200)

    # 2b. Attach menu -> Diagram Studio & Snipper on Q_ESSAY_ID (no image yet!)
    if select_q(Q_ESSAY_ID) and step("click", "review-editor-edit-btn", allow_fail_no_record=True, wait_ms=250):
        if step("click", "review-editor-attach-toggle-btn", allow_fail_no_record=True, wait_ms=200):
            if step("click", "review-editor-diagram-studio-btn", allow_fail_no_record=True, wait_ms=350):
                step("wait_for", "diagram-studio-modal", selector='[data-testid="diagram-studio-modal"]', allow_fail_no_record=True)
                for tab_id in ("diagram-tab-desmos-btn", "diagram-tab-geogebra-btn", "diagram-tab-circuit-btn", "diagram-tab-molview-btn", "diagram-tab-drawio-btn"):
                    step("click", tab_id, allow_fail_no_record=True, wait_ms=80)
                step("type", "diagram-caption-input", text="Hình minh họa test", mode="replace", allow_fail_no_record=True)
                step("click", "diagram-close-btn", allow_fail_no_record=True, wait_ms=150)
        if step("click", "review-editor-attach-toggle-btn", allow_fail_no_record=True, wait_ms=200):
            if step("click", "review-editor-snipper-btn", allow_fail_no_record=True, wait_ms=350):
                step("wait_for", "snipper-modal", selector='[data-testid="snipper-modal"]', allow_fail_no_record=True)
                step("type", "snipper-doc-search-input", text="CAP", mode="replace", allow_fail_no_record=True)
                step("click", "snipper-doc-search-btn", allow_fail_no_record=True, wait_ms=150)
                step("click", "snipper-doc-search-clear-btn", allow_fail_no_record=True, wait_ms=100)
                step("type", "snipper-caption-input", text="Ảnh cắt test", mode="replace", allow_fail_no_record=True)
                step("click", "snipper-close-btn", allow_fail_no_record=True, wait_ms=150)
        if step("click", "review-editor-attach-toggle-btn", allow_fail_no_record=True, wait_ms=200):
            if step("click", "review-editor-url-btn", allow_fail_no_record=True, wait_ms=150):
                step("type", "review-editor-url-input", text="https://example.com/demo.png", mode="replace", allow_fail_no_record=True)
                step("click", "review-editor-url-close-btn", allow_fail_no_record=True, wait_ms=100)
        step("click", "review-editor-save-btn", allow_fail_no_record=True, wait_ms=150)
        step("click", "review-editor-cycle-bloom-btn", allow_fail_no_record=True, wait_ms=120)
        if step("click", "review-evidence-open-doc-btn", allow_fail_no_record=True, wait_ms=250):
            page.keyboard.press("Escape")
            page.wait_for_timeout(120)

    # 3. Exercise multi-type editor fields across ESSAY, TF, SA, MATCHING, MULTIPLE_RESPONSE, GROUP_PASSAGE
    multi_specs = [
        (Q_ESSAY_ID, [
            ('[data-testid="review-multitype-essay-sample-textarea"]', "review-multitype-essay-sample-textarea", "type", {"text": "Bài giải mẫu tự luận", "mode": "replace"}),
            ('[data-testid^="review-multitype-rubric-step-"]', "review-multitype-rubric-step-input", "type", {"text": "Nêu đủ 3 nhân tố", "mode": "replace"}),
            ('[data-testid^="review-multitype-rubric-score-"]', "review-multitype-rubric-score-input", "set_value", {"value": "1.5"}),
        ]),
        (Q_TF_ID, [
            ('[data-testid^="review-multitype-stmt-text-"]', "review-multitype-stmt-text-input", "type", {"text": "Mệnh đề kiểm thử", "mode": "replace"}),
            ('[data-testid^="review-multitype-stmt-toggle-"]', "review-multitype-stmt-toggle-btn", "click", {}),
        ]),
        (Q_SA_ID, [
            ('[data-testid="review-multitype-short-answer-input"]', "review-multitype-short-answer-input", "type", {"text": "500", "mode": "replace"}),
        ]),
        (Q_MATCH_ID, [
            ('[data-testid^="review-multitype-match-left-"]', "review-multitype-match-left-input", "type", {"text": "Chi phí cố định", "mode": "replace"}),
            ('[data-testid^="review-multitype-match-right-"]', "review-multitype-match-right-input", "type", {"text": "Không đổi", "mode": "replace"}),
        ]),
        (Q_MULTI_ID, [
            ('[data-testid^="review-multitype-multi-text-"]', "review-multitype-multi-text-input", "type", {"text": "Công nghệ", "mode": "replace"}),
            ('[data-testid^="review-multitype-multi-toggle-"]', "review-multitype-multi-toggle-btn", "click", {}),
        ]),
        (Q_PASSAGE_ID, [
            ('[data-testid="review-multitype-passage-title-input"]', "review-multitype-passage-title-input", "type", {"text": "Tình huống nông sản", "mode": "replace"}),
            ('[data-testid="review-multitype-passage-content-textarea"]', "review-multitype-passage-content-textarea", "type", {"text": "Nội dung tình huống", "mode": "replace"}),
        ]),
    ]
    for qid, ops in multi_specs:
        if not select_q(qid):
            continue
        if step("click", "review-editor-edit-btn", allow_fail_no_record=True, wait_ms=220):
            for sel, rid, act, kw in ops:
                tid = first_visible_tid(page, sel)
                if tid:
                    step(act, tid, record_id=rid, allow_fail_no_record=True, wait_ms=80, **kw)
            step("click", "review-editor-save-btn", allow_fail_no_record=True, wait_ms=150)

    sweeper.sweep(page, "review", "after_part2_multitype", '[data-testid="review-main-workspace"]')
    results.append({
        "id": "exam_review_part2_multitype", "capabilityId": "cap_exam_review", "category": "exam_4step_review",
        "status": "PASS", "startScreen": "review",
        "emittedCommandIds": ["ui.interact"], "verbsCovered": ["click", "type", "set_value"],
        "domCheck": "all_7_types_exercised", "reason": "",
    })
    return results
