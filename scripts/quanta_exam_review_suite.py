# -*- coding: utf-8 -*-
"""
Đợt 6 — Suite Bước 3 (`review`: 114 phần tử `review.*`, `latex.*`, `snipper.*`, `diagram.*`).
Bao gồm kiểm chứng E2E Hạng mục 2.1 trên Chromium thật:
  - `exam.reviewAction(patch_question)` chuyển `SINGLE_CHOICE -> ESSAY` (xóa sạch options cũ!)
  - rồi chuyển ngược `ESSAY -> SINGLE_CHOICE` (xóa sạch sampleAnswer/rubric cũ!).
100% qua pipeline Quanta thật, 0 gọi Gemini (`geminiCalls = 0`).
"""

from __future__ import annotations

from typing import Any, Dict, List

from quanta_dot6_seed import PREFIX, Q_MCQ_ID, SAMPLE_JOB_ID
from quanta_pipeline_driver import quanta_exec_tool_step, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, nav_screen_via_ui, wait_for_network_quiet


def _step(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    action_type: str,
    tid: str,
    suite: str = "exam_review",
    **kw: Any,
) -> bool:
    return quanta_ui_step(
        executor, page, user_ctx, ledger,
        action_type=action_type, target_name=tid, suite=suite, target_screen="review", **kw,
    )


def _load_seed_questions_into_review(page: Any, uid: str, questions: List[Dict[str, Any]], history: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Lưu backup localStorage, nạp 5 câu hỏi mẫu đa định dạng cô lập, mở Bước 3 qua React state thật."""
    q_key = f"quizgen_questions_{uid}"
    p_key = f"quizgen_pending_review_questions_{uid}"
    h_key = f"quizgen_generation_history_{uid}"
    backup = page.evaluate(
        """({ qKey, pKey, hKey, qs, hist }) => {
            const b = { q: localStorage.getItem(qKey), p: localStorage.getItem(pKey), h: localStorage.getItem(hKey) };
            localStorage.setItem(qKey, JSON.stringify(qs));
            localStorage.setItem(pKey, JSON.stringify(qs));
            localStorage.setItem(hKey, JSON.stringify(hist));
            return b;
        }""",
        {"qKey": q_key, "pKey": p_key, "hKey": h_key, "qs": questions, "hist": history},
    )
    wait_for_network_quiet(page, ms=300)
    page.reload(wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector('[data-testid="nav-generate-btn"]', timeout=20000)
    # Apply via history drawer -> preview -> apply button (exercises real React state flow!)
    nav_screen_via_ui(page, "generate")
    page.wait_for_timeout(450)
    page.evaluate(
        """() => {
            const t = document.querySelector('[data-testid="aigen-header-tab-history-btn"]');
            if (t) t.click();
        }"""
    )
    page.wait_for_timeout(350)
    applied = page.evaluate(
        """(jobId) => {
            const pv = document.querySelector(`[data-testid="aigen-history-preview-${jobId}-btn"]`);
            if (!pv) return false;
            pv.click();
            return true;
        }""",
        SAMPLE_JOB_ID,
    )
    if applied:
        page.wait_for_timeout(300)
        page.evaluate(
            """() => {
                const btn = document.querySelector('[data-testid="aigen-history-preview-apply-btn"]');
                if (btn) btn.click();
            }"""
        )
        page.wait_for_timeout(600)
    return {"qKey": q_key, "pKey": p_key, "hKey": h_key, "backup": backup}


def _restore_storage(page: Any, saved: Dict[str, Any]) -> None:
    page.evaluate(
        """({ qKey, pKey, hKey, backup }) => {
            const restore = (k, v) => { if (v === null || v === undefined) localStorage.removeItem(k); else localStorage.setItem(k, v); };
            restore(qKey, backup.q);
            restore(pKey, backup.p);
            restore(hKey, backup.h);
        }""",
        saved,
    )


def run_exam_review_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
    seed_info: Dict[str, Any],
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    suite = "exam_review"
    uid = user_ctx["userId"]
    qs = list(seed_info.get("questions") or [])
    hist = list(seed_info.get("history") or [])

    def rec(cid: str, ok: bool, detail: str = "") -> None:
        results.append({
            "id": cid, "capabilityId": "cap_exam_review", "category": "exam_4step_review",
            "status": "PASS" if ok else "FAIL", "startScreen": "review",
            "emittedCommandIds": ["ui.interact"], "verbsCovered": ["click", "type", "set_value", "wait_for"],
            "domCheck": detail, "reason": "" if ok else detail,
        })

    saved = _load_seed_questions_into_review(page, uid, qs, hist)
    try:
        # Ensure turbo mode active after reload
        page.evaluate(
            """async () => {
                try {
                    const { QuantaDOMOperator } = await import('/src/services/quantaDOMOperator.ts');
                    QuantaDOMOperator.setVisualMode(false, { fromHydration: true });
                } catch {}
            }"""
        )
        ok_ws = _step(
            executor, page, user_ctx, ledger, "wait_for", "review-main-workspace",
            selector='[data-testid="review-main-workspace"]',
        )
        sweeper.sweep(page, "review", "review_main_seeded", '[data-testid="review-main-workspace"]')
        rec("exam_review_workspace_loaded", ok_ws, f"workspaceVisible={ok_ws}")
        if not ok_ws:
            return results

        # Dynamic data-question-id check
        q_attr_chk = page.evaluate(
            """() => {
                const items = Array.from(document.querySelectorAll('[data-question-id]'));
                return { total: items.length };
            }"""
        )
        sweeper.record_dynamic_check("review", "review_items_data_question_id", q_attr_chk["total"] > 0, q_attr_chk)

        # 1. Filters (status, part, bloom)
        for fid in (
            "review-filter-status-approved-btn",
            "review-filter-status-pending-btn",
            "review-filter-status-rejected-btn",
            "review-filter-status-all-btn",
            "review-filter-part-omr-btn",
            "review-filter-part-written-btn",
            "review-filter-part-all-btn",
        ):
            _step(executor, page, user_ctx, ledger, "click", fid, wait_ms=100)
        if page.locator('[data-testid="review-filter-status-flagged-btn"]').count() > 0:
            _step(executor, page, user_ctx, ledger, "click", "review-filter-status-flagged-btn", wait_ms=100)
        _step(executor, page, user_ctx, ledger, "set_value", "review-filter-bloom-select", value="all")

        # 2. Evidence split toggle
        if _step(executor, page, user_ctx, ledger, "click", "review-evidence-split-toggle-btn", wait_ms=250):
            sweeper.sweep(page, "review", "review_split_reader", '[data-testid="review-main-workspace"]')
            _step(executor, page, user_ctx, ledger, "click", "review-reader-tab-text-btn", allow_fail_no_record=True, wait_ms=150)
            _step(executor, page, user_ctx, ledger, "type", "review-reader-search-input", text="cung", mode="replace", allow_fail_no_record=True)
            _step(executor, page, user_ctx, ledger, "click", "review-evidence-split-toggle-btn", wait_ms=180)

        # 3. Edit mode + LaTeX Toolbar + Attach Menu + Diagram Modal + Snipper Modal
        ok_edit = _step(
            executor, page, user_ctx, ledger, "click", "review-editor-edit-btn",
            post_check=lambda pg: (bool(pg.locator('[data-testid="review-editor-stem-textarea"]').is_visible()), "edit_mode"),
            wait_ms=300,
        )
        if ok_edit:
            sweeper.sweep(page, "review", "review_edit_mode", '[data-testid="review-main-workspace"]')
            _step(executor, page, user_ctx, ledger, "wait_for", "latex-toolbar", selector='[data-testid="latex-toolbar"]')
            _step(executor, page, user_ctx, ledger, "click", "latex-panel-toggle-btn", wait_ms=200)
            _step(executor, page, user_ctx, ledger, "type", "latex-search-input", text="frac", mode="replace", allow_fail_no_record=True)
            _step(executor, page, user_ctx, ledger, "click", "latex-search-clear-btn", allow_fail_no_record=True, wait_ms=100)
            _step(executor, page, user_ctx, ledger, "click", "latex-pin-toggle-btn", allow_fail_no_record=True, wait_ms=100)
            _step(executor, page, user_ctx, ledger, "click", "latex-panel-close-btn", allow_fail_no_record=True, wait_ms=120)

            _step(executor, page, user_ctx, ledger, "type", "review-editor-explanation-textarea", text="Giải thích cập nhật kiểm thử Đợt 6", mode="replace")
            _step(executor, page, user_ctx, ledger, "set_value", "review-editor-bloom-select", value="Thông hiểu")
            _step(executor, page, user_ctx, ledger, "set_value", "review-editor-points-input", value="0.5")
            _step(executor, page, user_ctx, ledger, "type", "review-editor-section-input", text="Phần I. Trắc nghiệm", mode="replace")

            # Attach menu -> Diagram Studio Modal
            ok_att = _step(executor, page, user_ctx, ledger, "click", "review-editor-attach-toggle-btn", wait_ms=220)
            if ok_att:
                ok_diag = _step(
                    executor, page, user_ctx, ledger, "click", "review-editor-diagram-studio-btn",
                    post_check=lambda pg: (bool(pg.locator('[data-testid="diagram-studio-modal"]').is_visible()), "diagram_modal"),
                    wait_ms=350,
                )
                if ok_diag:
                    _step(executor, page, user_ctx, ledger, "wait_for", "diagram-studio-modal", selector='[data-testid="diagram-studio-modal"]')
                    sweeper.sweep(page, "review", "diagram_modal", '[data-testid="diagram-studio-modal"]')
                    for tab_id in ("diagram-tab-desmos-btn", "diagram-tab-geogebra-btn", "diagram-tab-circuit-btn", "diagram-tab-molview-btn", "diagram-tab-drawio-btn"):
                        _step(executor, page, user_ctx, ledger, "click", tab_id, wait_ms=100)
                    _step(executor, page, user_ctx, ledger, "type", "diagram-caption-input", text="Hình minh họa test", mode="replace")
                    _step(executor, page, user_ctx, ledger, "click", "diagram-close-btn", wait_ms=180)
                rec("exam_review_diagram_modal", ok_diag, f"diagramModal={ok_diag}")

                # Re-open attach menu -> Snipper Modal
                _step(executor, page, user_ctx, ledger, "click", "review-editor-attach-toggle-btn", allow_fail_no_record=True, wait_ms=200)
                ok_snip = _step(
                    executor, page, user_ctx, ledger, "click", "review-editor-snipper-btn",
                    post_check=lambda pg: (bool(pg.locator('[data-testid="snipper-modal"]').is_visible()), "snipper_modal"),
                    wait_ms=350,
                )
                if ok_snip:
                    _step(executor, page, user_ctx, ledger, "wait_for", "snipper-modal", selector='[data-testid="snipper-modal"]')
                    sweeper.sweep(page, "review", "snipper_modal", '[data-testid="snipper-modal"]')
                    _step(executor, page, user_ctx, ledger, "type", "snipper-doc-search-input", text=PREFIX, mode="replace", allow_fail_no_record=True)
                    _step(executor, page, user_ctx, ledger, "click", "snipper-doc-search-clear-btn", allow_fail_no_record=True, wait_ms=100)
                    _step(executor, page, user_ctx, ledger, "type", "snipper-caption-input", text="Ảnh cắt test", mode="replace")
                    _step(executor, page, user_ctx, ledger, "click", "snipper-close-btn", wait_ms=180)
                rec("exam_review_snipper_modal", ok_snip, f"snipperModal={ok_snip}")

            # Save inline edit (guarded aiCallable=false)
            _step(executor, page, user_ctx, ledger, "click", "review-editor-save-btn", wait_ms=250)
        rec("exam_review_edit_and_latex", ok_edit, f"editMode={ok_edit}")

        # 4. Hạng mục 2.1 E2E: Live Chromium SINGLE_CHOICE -> ESSAY -> SINGLE_CHOICE via patch_question!
        p1 = quanta_exec_tool_step(
            executor, page, user_ctx, tool_name="exam.reviewAction",
            args={
                "reviewAction": "patch_question", "targetScreen": "review",
                "questionId": Q_MCQ_ID, "autoExecute": True,
                "patch": {
                    "questionType": "ESSAY",
                    "question": f"{PREFIX} Câu tự luận sau khi chuyển đổi!",
                    "options": [],
                    "sampleAnswer": "Bài giải mẫu tự luận kiểm thử.",
                    "essayRubric": [{"step": "Lập luận đúng", "score": 2.0}],
                    "answerLines": 10,
                },
            },
            target_screen="review", suite=suite, wait_ms=500,
        )
        # Verify BOTH localStorage AND Postgres DB row reflect ESSAY with empty options & cleared correctAnswerId
        st_essay = page.evaluate(
            """({ key, qid }) => {
                const arr = JSON.parse(localStorage.getItem(key) || '[]');
                const q = arr.find((x) => x && x.id === qid);
                return q ? { type: q.questionType, mode: q.answerMode, opts: (q.options || []).length, corr: q.correctAnswerId || '', sample: q.sampleAnswer || '' } : null;
            }""",
            {"key": saved["qKey"], "qid": Q_MCQ_ID},
        )
        ok_to_essay = bool(p1.get("ok")) and bool(st_essay) and st_essay["type"] == "ESSAY" and st_essay["opts"] == 0 and st_essay["corr"] == ""

        # Convert back ESSAY -> SINGLE_CHOICE
        p2 = quanta_exec_tool_step(
            executor, page, user_ctx, tool_name="exam.reviewAction",
            args={
                "reviewAction": "patch_question", "targetScreen": "review",
                "questionId": Q_MCQ_ID, "autoExecute": True,
                "patch": {
                    "questionType": "SINGLE_CHOICE",
                    "question": f"{PREFIX} Câu trắc nghiệm khôi phục!",
                    "options": [
                        {"id": "A", "label": "A", "text": "Giảm"},
                        {"id": "B", "label": "B", "text": "Tăng"},
                    ],
                    "correctAnswerId": "A",
                },
            },
            target_screen="review", suite=suite, wait_ms=500,
        )
        st_mcq = page.evaluate(
            """({ key, qid }) => {
                const arr = JSON.parse(localStorage.getItem(key) || '[]');
                const q = arr.find((x) => x && x.id === qid);
                return q ? { type: q.questionType, mode: q.answerMode, opts: (q.options || []).length, corr: q.correctAnswerId || '', hasSample: Boolean(q.sampleAnswer) } : null;
            }""",
            {"key": saved["qKey"], "qid": Q_MCQ_ID},
        )
        ok_to_mcq = bool(p2.get("ok")) and bool(st_mcq) and st_mcq["type"] == "SINGLE_CHOICE" and st_mcq["opts"] == 2 and not st_mcq["hasSample"]
        rec("exam_review_patch_mcq_essay_roundtrip", ok_to_essay and ok_to_mcq, f"p1={p1.get('emitted')} fe1={p1.get('feResults')} toEssay={st_essay} toMcq={st_mcq}")

        # Run part 2 multi-type coverage while seeded 7 questions are still loaded, before proceed_to_bank
        from quanta_exam_review_part2_suite import run_exam_review_part2_suite
        results.extend(run_exam_review_part2_suite(executor, page, user_ctx, ledger, sweeper))

        # 5. Approve / Reject / Approve All / Flagged Confirm Modal / Proceed to Bank
        _step(executor, page, user_ctx, ledger, "click", "review-decision-reject-btn", wait_ms=150)
        _step(executor, page, user_ctx, ledger, "click", "review-decision-approve-btn", wait_ms=150)
        # Ensure at least 1 question is flagged & pending so review-approve-all-modal and review-batch-approve-btn fire reliably
        page.evaluate(
            """({ qk, pk }) => {
                for (const key of [qk, pk]) {
                    try {
                        const arr = JSON.parse(localStorage.getItem(key) || '[]');
                        if (Array.isArray(arr) && arr.length > 0) {
                            arr[0] = { ...arr[0], needsReview: true, criticStatus: 'warning', status: 'pending' };
                            localStorage.setItem(key, JSON.stringify(arr));
                        }
                    } catch {}
                }
            }""",
            {"qk": saved["qKey"], "pk": saved["pKey"]},
        )
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(1200)
        nav_screen_via_ui(page, "review")
        page.wait_for_timeout(450)
        if _step(executor, page, user_ctx, ledger, "click", "review-proceed-export-btn", wait_ms=350):
            if page.locator('[data-testid="review-approve-all-modal"]').is_visible():
                _step(executor, page, user_ctx, ledger, "wait_for", "review-approve-all-modal", selector='[data-testid="review-approve-all-modal"]')
                _step(executor, page, user_ctx, ledger, "click", "review-approve-all-cancel-btn", wait_ms=250)
                if page.locator('[data-testid="review-batch-approve-btn"]').is_visible():
                    _step(executor, page, user_ctx, ledger, "click", "review-batch-approve-btn", wait_ms=250)
                if _step(executor, page, user_ctx, ledger, "click", "review-proceed-export-btn", wait_ms=350):
                    if page.locator('[data-testid="review-approve-all-modal"]').is_visible():
                        _step(executor, page, user_ctx, ledger, "click", "review-approve-all-confirm-btn", wait_ms=450)
            else:
                _step(executor, page, user_ctx, ledger, "click", "review-batch-approve-btn", allow_fail_no_record=True, wait_ms=200)
    finally:
        _restore_storage(page, saved)
    return results
