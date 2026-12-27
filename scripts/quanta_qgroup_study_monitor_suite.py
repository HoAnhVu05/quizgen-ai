# -*- coding: utf-8 -*-
"""
Đợt 5C — Split helper cho Study Group Monitor, AttemptReviewGradingPanel & StudyHistoryModal.
100% Real Quanta Pipeline (0 observe, 0 bypass), giữ mọi file script < 400 dòng.
"""

from __future__ import annotations

from typing import Any, Dict, Tuple

from quanta_pipeline_driver import quanta_ui_step
from quanta_runner_core import DomSweeper, PREFIX, VerificationLedger, is_visible_tid


def run_study_monitor_and_history(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, str],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
    suite: str,
) -> Tuple[bool, bool, bool]:
    step = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, suite=suite, **kw)
    monitor_ok = False
    grading_ok = False
    history_ok = False

    # 1. AssignmentLiveMonitorModal (click chat card monitor btn explicitly via pipeline, then inspect/grade!)
    step(action_type="click", target_name="qgroup-chat-monitor-assignment-btn", wait_ms=450)
    monitor_ok = step(action_type="click", target_name="study-inspect-refresh-btn", wait_ms=420)
    if monitor_ok:
        step(action_type="wait_for", target_name="lecturer-live-monitor-modal", selector='[data-testid="lecturer-live-monitor-modal"]')
        step(action_type="click", target_name="study-inspect-export-pdf-btn", wait_ms=140)
        step(action_type="click", target_name="study-inspect-export-word-btn", wait_ms=140)
        step(action_type="click", target_name="study-inspect-tab-overview-btn", wait_ms=200)
        sweeper.sweep(page, "qgroup", "study_inspect_overview")
        step(action_type="click", target_name="study-inspect-tab-seb-btn", wait_ms=200)
        sweeper.sweep(page, "qgroup", "study_inspect_seb_warnings")
        if step(action_type="click", target_name="study-inspect-seb-view-attempt-btn", wait_ms=450):
            step(action_type="click", target_name="attempt-review-back-btn", wait_ms=180)
        step(action_type="click", target_name="study-inspect-tab-submissions-btn", wait_ms=200)
        if step(action_type="click", target_name="study-inspect-view-attempt-btn", wait_ms=520):
            step(action_type="set_value", target_name="attempt-review-filter-select", value="all", wait_ms=100)
            step(action_type="set_value", target_name="attempt-review-section-select", value="all", wait_ms=100)
            step(action_type="set_value", target_name="attempt-review-question-select", value="all", wait_ms=100)
            step(action_type="set_value", target_name="attempt-review-filter-select", value="essay", wait_ms=220)
            step(action_type="type", target_name="attempt-review-manual-score-input", text="4", wait_ms=100)
            step(action_type="type", target_name="attempt-review-manual-comment-input", text="Đạt yêu cầu kiểm thử", wait_ms=100)
            grading_ok = step(action_type="click", target_name="attempt-review-save-manual-grade-btn", wait_ms=420)
            sweeper.sweep(page, "qgroup", "attempt_review_grading_panel")
            step(action_type="click", target_name="attempt-review-back-btn", wait_ms=180)
        step(action_type="click", target_name="lecturer-monitor-close-btn", wait_ms=180)

    # 2. Chat card analytics button -> opens StudyHistoryModal analytics view -> close
    if step(action_type="click", target_name="qgroup-chat-analytics-assignment-btn", wait_ms=420):
        if is_visible_tid(page, "study-history-close-btn"):
            step(action_type="click", target_name="study-history-close-btn", wait_ms=150)

    # 3. StudyHistoryModal (auto-open via qgroup.study_history_modal -> qgroup-header-study-history-btn!)
    history_ok = step(action_type="click", target_name="study-history-filter-mock_exam-btn", wait_ms=220)
    if history_ok:
        step(action_type="wait_for", target_name="study-history-modal", selector='[data-testid="study-history-modal"]')
        step(action_type="click", target_name="study-history-filter-practice-btn", wait_ms=120)
        step(action_type="click", target_name="study-history-filter-all-btn", wait_ms=120)
        step(action_type="click", target_name="study-history-toggle-close-btn", wait_ms=320)
        step(action_type="click", target_name="study-history-toggle-close-btn", wait_ms=320)
        # Click monitor button -> closes monitor afterwards
        if step(action_type="click", target_name="study-history-monitor-btn", wait_ms=450):
            if is_visible_tid(page, "lecturer-monitor-close-btn"):
                step(action_type="click", target_name="lecturer-monitor-close-btn", wait_ms=180)
        # Ensure StudyHistoryModal is open again before quick assign
        if not is_visible_tid(page, "study-history-modal"):
            step(action_type="click", target_name="qgroup-header-study-history-btn", wait_ms=380)

        # Inline analytics FIRST (while __CAP_PW_ASSIGN__ w/ att-cap-pw-1 is row 0!) -> export PDF/Word -> view attempt -> filters -> manual grade -> back
        if step(action_type="click", target_name="study-history-class-scores-btn", wait_ms=520):
            step(action_type="click", target_name="study-history-export-pdf-btn", wait_ms=140)
            step(action_type="click", target_name="study-history-export-word-btn", wait_ms=140)
            sweeper.sweep(page, "qgroup", "study_history_analytics")
            if step(action_type="click", target_name="study-history-view-student-attempt-btn", wait_ms=560):
                for rft in (
                    "study-history-review-filter-all-btn", "study-history-review-filter-wrong-btn",
                    "study-history-review-filter-correct-btn", "study-history-review-filter-pending-btn",
                    "study-history-review-filter-essay-btn",
                ):
                    step(action_type="click", target_name=rft, wait_ms=90)
                step(action_type="set_value", target_name="study-history-review-question-select", value="all", wait_ms=180)
                step(action_type="type", target_name="study-history-manual-score-input", text="4", wait_ms=100)
                step(action_type="type", target_name="study-history-manual-comment-input", text="Tốt", wait_ms=100)
                step(action_type="click", target_name="study-history-save-manual-grade-btn", wait_ms=420)
                sweeper.sweep(page, "qgroup", "study_history_attempt_review")
            step(action_type="click", target_name="study-history-back-btn", wait_ms=180)

        # Quick Assign panel AFTER analytics (auto-open via qgroup.study_history_quick_assign -> study-history-add-exam-btn!)
        if step(action_type="type", target_name="study-history-quick-title-input", text=f"{PREFIX}QUICK_ASG", wait_ms=150):
            step(action_type="click", target_name="study-history-quick-tab-ai-btn", wait_ms=180)
            for sel_id in (
                "study-history-quick-doc-select", "study-history-quick-count-select",
                "study-history-quick-mode-select", "study-history-quick-policy-select",
                "study-history-quick-essay-mode-select",
            ):
                first_val = page.evaluate(
                    """(tid) => { const el = document.querySelector(`[data-testid="${tid}"]`); if (!el) return null; const opts = Array.from(el.options).map(o => o.value).filter(Boolean); return opts[0] || ''; }""",
                    sel_id,
                )
                step(action_type="set_value", target_name=sel_id, value=str(first_val or ""), wait_ms=80)
            step(action_type="type", target_name="study-history-quick-duration-input", text="15", wait_ms=80)
            step(action_type="type", target_name="study-history-quick-max-attempts-input", text="1", wait_ms=80)
            step(action_type="type", target_name="study-history-quick-prompt-textarea", text="Trắc nghiệm cơ bản", wait_ms=80)
            step(action_type="set_value", target_name="study-history-quick-open-input", value="2026-12-26T08:00", wait_ms=80)
            step(action_type="set_value", target_name="study-history-quick-close-input", value="2026-12-26T10:00", wait_ms=80)
            step(action_type="set_value", target_name="study-history-quick-shuffle-q-checkbox", value=True, checked=True, wait_ms=80)
            step(action_type="set_value", target_name="study-history-quick-shuffle-opt-checkbox", value=True, checked=True, wait_ms=80)
            # Switch to Bank tab -> pick real exam -> REAL submit (0 Gemini!)
            if step(action_type="click", target_name="study-history-quick-tab-bank-btn", wait_ms=260):
                exam_val = page.evaluate(
                    """() => { const el = document.querySelector('[data-testid="study-history-quick-exam-select"]'); if (!el) return ''; const opts = Array.from(el.options).map(o => o.value).filter(Boolean); return opts[0] || ''; }"""
                )
                step(action_type="set_value", target_name="study-history-quick-exam-select", value=str(exam_val or ""), wait_ms=100)
                if exam_val:
                    step(action_type="click", target_name="study-history-quick-submit-btn", wait_ms=700)
            if is_visible_tid(page, "study-history-quick-cancel-btn"):
                step(action_type="click", target_name="study-history-quick-cancel-btn", wait_ms=140)
            else:
                step(action_type="click", target_name="study-history-add-exam-btn", wait_ms=220)
                step(action_type="click", target_name="study-history-quick-cancel-btn", wait_ms=140)
        step(action_type="click", target_name="study-history-close-btn", wait_ms=140)

    return monitor_ok, grading_ok, history_ok
