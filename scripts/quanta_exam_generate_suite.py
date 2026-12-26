# -*- coding: utf-8 -*-
"""
Đợt 6 — Suite Bước 2 (`generate`: 135 phần tử `generate.*` / `aigen.*`).
Bao gồm kiểm chứng E2E:
  - Hạng mục 2.2: `exam.generate` đồng bộ `questionCount=12` và hỗn hợp `mcqCount=4, essayCount=6` (KHÔNG rơi về 20).
  - Hạng mục 2.3: Mở Lịch sử sinh đề -> tìm kiếm -> xem trước `history_preview_modal` -> `question_card` -> assign study modal.
100% qua pipeline Quanta thật, 0 gọi Gemini (`geminiCalls = 0`).
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Tuple

from quanta_dot6_seed import DOC_READY_ID, PREFIX, SAMPLE_JOB_ID
from quanta_pipeline_driver import quanta_exec_tool_step, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, nav_screen_via_ui


def _step(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    action_type: str,
    tid: str,
    suite: str = "exam_generate",
    **kw: Any,
) -> bool:
    return quanta_ui_step(
        executor, page, user_ctx, ledger,
        action_type=action_type, target_name=tid, suite=suite, target_screen="generate", **kw,
    )


def run_exam_generate_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
    seed_info: Dict[str, Any],
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    suite = "exam_generate"
    uid = user_ctx["userId"]
    hist_key = f"quizgen_generation_history_{uid}"

    def rec(cid: str, ok: bool, detail: str = "") -> None:
        results.append({
            "id": cid, "capabilityId": "cap_exam_generate", "category": "exam_4step_generate",
            "status": "PASS" if ok else "FAIL", "startScreen": "generate",
            "emittedCommandIds": ["ui.interact"], "verbsCovered": ["click", "type", "set_value", "wait_for"],
            "domCheck": detail, "reason": "" if ok else detail,
        })

    # Inject isolated history record into localStorage (backup existing list to restore cleanly)
    orig_hist = page.evaluate(
        """({ key, recs }) => {
            const prev = localStorage.getItem(key);
            let arr = [];
            try { arr = JSON.parse(prev || '[]'); if (!Array.isArray(arr)) arr = []; } catch { arr = []; }
            const filtered = arr.filter((r) => r && !String(r.id || '').startsWith('job-cap-pw-'));
            localStorage.setItem(key, JSON.stringify([...recs, ...filtered]));
            return prev;
        }""",
        {"key": hist_key, "recs": seed_info.get("history") or []},
    )

    try:
        nav_screen_via_ui(page, "generate")
        page.wait_for_timeout(700)
        _step(executor, page, user_ctx, ledger, "wait_for", "aigen-header-tab-generate-btn", selector='[data-testid="aigen-header-tab-generate-btn"]')
        _step(executor, page, user_ctx, ledger, "click", "aigen-header-tab-generate-btn", wait_ms=400)
        try:
            page.wait_for_selector('[data-testid="aigen-config-choose-library-btn"], [data-testid="aigen-config-add-more-book-btn"]', timeout=4000)
        except Exception:
            pass
        sweeper.sweep(page, "generate", "generate_main_tab", "main")

        # 1. Hạng mục 2.2 E2E FIRST so DOC_READY_ID is selected and config panel is guaranteed mounted!
        sync12 = quanta_exec_tool_step(
            executor, page, user_ctx, tool_name="exam.generate",
            args={"bookId": DOC_READY_ID, "questionCount": 12, "chapterTitle": "Chương 1: Tổng quan", "autoStart": False},
            target_screen="generate", suite=suite, wait_ms=650,
        )
        total_val_12 = page.evaluate(
            """() => {
                const m = (document.body.innerText || '').match(/Tổng:\\s*(\\d+)\\s*câu/);
                if (m) return Number(m[1]);
                const inp = document.querySelector('[data-testid="aigen-config-single-bloom-total-input"]');
                if (inp && inp.value) return Number(inp.value);
                const sliders = ['nhanbiet','thonghieu','vandung','phantich'].map(k => document.querySelector(`[data-testid="aigen-config-bloom-${k}-slider"]`));
                return sliders.map(s => s ? Number(s.value || 0) : 0).reduce((a,b) => a+b, 0);
            }"""
        )
        ok_sync12 = bool(sync12.get("ok")) and int(total_val_12 or 0) == 12
        rec("exam_gen_config_sync_12", ok_sync12, f"toolOk={sync12.get('ok')} uiTotal={total_val_12} beErr={sync12.get('beErrorCode','')}")

        # 1b. Library Modal (when 1 book selected -> add-book-banner-btn; >1 -> add-more-book-btn; 0 -> choose-library-btn!)
        if page.locator('[data-testid="aigen-config-add-book-banner-btn"]').is_visible():
            lib_trigger = "aigen-config-add-book-banner-btn"
        elif page.locator('[data-testid="aigen-config-add-more-book-btn"]').is_visible():
            lib_trigger = "aigen-config-add-more-book-btn"
        else:
            lib_trigger = "aigen-config-choose-library-btn"
        ok_lib = _step(
            executor, page, user_ctx, ledger, "click", lib_trigger,
            post_check=lambda pg: (bool(pg.locator('[data-testid="aigen-library-modal"]').is_visible()), "library_modal"),
            wait_ms=400,
        )
        if ok_lib:
            _step(executor, page, user_ctx, ledger, "wait_for", "aigen-library-modal", selector='[data-testid="aigen-library-modal"]')
            sweeper.sweep(page, "generate", "library_modal", '[data-testid="aigen-library-modal"]')
            _step(executor, page, user_ctx, ledger, "click", "aigen-library-tab-shared-btn", wait_ms=250)
            _step(executor, page, user_ctx, ledger, "click", "aigen-library-tab-my-btn", wait_ms=250)
            _step(executor, page, user_ctx, ledger, "type", "aigen-library-search-input", text=PREFIX, mode="replace", wait_ms=250)
            sel_btn = page.evaluate(
                """(docId) => {
                    const el = document.querySelector(`[data-testid="aigen-library-select-book-btn-${docId}"], [data-doc-id="${docId}"]`);
                    return el ? el.getAttribute('data-testid') : null;
                }""",
                DOC_READY_ID,
            )
            if sel_btn:
                _step(executor, page, user_ctx, ledger, "click", sel_btn, record_id="aigen-library-select-book-btn", wait_ms=300)
            else:
                _step(executor, page, user_ctx, ledger, "click", "aigen-library-close-btn", wait_ms=200)
            if page.locator('[data-testid="aigen-library-modal"]').is_visible():
                _step(executor, page, user_ctx, ledger, "click", "aigen-library-close-x-btn", allow_fail_no_record=True, wait_ms=150)
        rec("exam_gen_library_modal", ok_lib, f"libraryModal={ok_lib}")

        # 2b. Mixed mcqCount=4, essayCount=6 -> total MUST be 10 (NOT 20!)
        sync_mix = quanta_exec_tool_step(
            executor, page, user_ctx, tool_name="exam.generate",
            args={"bookId": DOC_READY_ID, "mcqCount": 4, "essayCount": 6, "autoStart": False},
            target_screen="generate", suite=suite, wait_ms=600,
        )
        total_val_mix = page.evaluate(
            """() => {
                const m = (document.body.innerText || '').match(/Tổng:\\s*(\\d+)\\s*câu/);
                if (m) return Number(m[1]);
                const inp = document.querySelector('[data-testid="aigen-config-single-bloom-total-input"]');
                if (inp && inp.value) return Number(inp.value);
                const sliders = ['nhanbiet','thonghieu','vandung','phantich'].map(k => document.querySelector(`[data-testid="aigen-config-bloom-${k}-slider"]`));
                return sliders.map(s => s ? Number(s.value || 0) : 0).reduce((a,b) => a+b, 0);
            }"""
        )
        ok_sync_mix = bool(sync_mix.get("ok")) and int(total_val_mix or 0) == 10
        rec("exam_gen_config_sync_mixed_4_6", ok_sync_mix, f"toolOk={sync_mix.get('ok')} uiTotal={total_val_mix}")

        # 3. Main config controls (Bloom sliders, presets, prompt, modes)
        _step(executor, page, user_ctx, ledger, "click", "aigen-header-preset-quiz15p-btn", wait_ms=150)
        _step(executor, page, user_ctx, ledger, "click", "aigen-header-preset-giuaky-btn", wait_ms=150)
        _step(executor, page, user_ctx, ledger, "click", "aigen-header-preset-cuoiky-btn", wait_ms=150)
        _step(executor, page, user_ctx, ledger, "click", "aigen-config-mode-bloom-btn", allow_fail_no_record=True, wait_ms=200)
        _step(executor, page, user_ctx, ledger, "set_value", "aigen-config-bloom-nhanbiet-slider", value=4, allow_fail_no_record=True)
        _step(executor, page, user_ctx, ledger, "set_value", "aigen-config-bloom-thonghieu-slider", value=4, allow_fail_no_record=True)
        _step(executor, page, user_ctx, ledger, "set_value", "aigen-config-bloom-vandung-slider", value=2, allow_fail_no_record=True)
        _step(executor, page, user_ctx, ledger, "set_value", "aigen-config-bloom-phantich-slider", value=2, allow_fail_no_record=True)
        _step(executor, page, user_ctx, ledger, "click", "aigen-config-balance-bloom-btn", allow_fail_no_record=True, wait_ms=150)
        _step(executor, page, user_ctx, ledger, "click", "aigen-config-bloom-input-mode-btn", allow_fail_no_record=True, wait_ms=150)
        _step(executor, page, user_ctx, ledger, "click", "aigen-config-bloom-input-mode-btn", allow_fail_no_record=True, wait_ms=150)
        _step(executor, page, user_ctx, ledger, "click", "aigen-config-single-bloom-mode-btn", allow_fail_no_record=True, wait_ms=150)
        _step(executor, page, user_ctx, ledger, "click", "aigen-config-mode-bloom-btn", allow_fail_no_record=True, wait_ms=150)
        _step(executor, page, user_ctx, ledger, "type", "aigen-config-chapter-search-input", text="Chương", mode="replace", allow_fail_no_record=True)
        _step(executor, page, user_ctx, ledger, "set_value", "aigen-config-chapter-search-input", value="", allow_fail_no_record=True)
        _step(executor, page, user_ctx, ledger, "click", "aigen-config-toggle-all-chapters-btn", allow_fail_no_record=True, wait_ms=120)
        _step(executor, page, user_ctx, ledger, "type", "aigen-prompt-textarea", text="Ưu tiên câu hỏi ứng dụng thực tế", mode="replace")
        _step(executor, page, user_ctx, ledger, "click", "aigen-prompt-clear-btn", wait_ms=120)

        # 4. Blueprint Modal (27 elements) - wait cleanly for open button & modal
        _step(executor, page, user_ctx, ledger, "click", "aigen-config-mode-blueprint-btn", allow_fail_no_record=True, wait_ms=350)
        try:
            page.wait_for_selector('[data-testid="aigen-config-blueprint-btn"]', state="visible", timeout=5000)
        except Exception:
            pass

        def _wait_bp_modal(pg: Any) -> Tuple[bool, str]:
            try:
                pg.wait_for_selector('[data-testid="aigen-blueprint-modal"]', state="visible", timeout=5000)
                return True, "blueprint_modal"
            except Exception:
                return False, "blueprint_modal_timeout"

        ok_bp = _step(
            executor, page, user_ctx, ledger, "click", "aigen-config-blueprint-btn",
            post_check=_wait_bp_modal,
            wait_ms=650,
            allow_fail_no_record=True,
        )
        if not ok_bp:
            # Retry once if mode switch flushed slowly
            _step(executor, page, user_ctx, ledger, "click", "aigen-config-mode-blueprint-btn", allow_fail_no_record=True, wait_ms=350)
            ok_bp = _step(
                executor, page, user_ctx, ledger, "click", "aigen-config-blueprint-btn",
                post_check=_wait_bp_modal,
                wait_ms=650,
                allow_fail_no_record=True,
            )
        if ok_bp:
            _step(executor, page, user_ctx, ledger, "wait_for", "aigen-blueprint-modal", selector='[data-testid="aigen-blueprint-modal"]')
            sweeper.sweep(page, "generate", "blueprint_modal", '[data-testid="aigen-blueprint-modal"]')
            _step(executor, page, user_ctx, ledger, "type", "aigen-blueprint-title-input", text=f"{PREFIX}Ma trận Đợt 6", mode="replace")
            _step(executor, page, user_ctx, ledger, "set_value", "aigen-blueprint-duration-input", value="60")
            _step(executor, page, user_ctx, ledger, "click", "aigen-blueprint-standard-thpt2025-btn", wait_ms=120)
            _step(executor, page, user_ctx, ledger, "click", "aigen-blueprint-standard-paper-btn", wait_ms=120)
            _step(executor, page, user_ctx, ledger, "click", "aigen-blueprint-standard-university-btn", wait_ms=120)
            _step(executor, page, user_ctx, ledger, "click", "aigen-blueprint-numbering-restart-btn", wait_ms=120)
            _step(executor, page, user_ctx, ledger, "click", "aigen-blueprint-numbering-continuous-btn", wait_ms=120)
            _step(executor, page, user_ctx, ledger, "click", "aigen-blueprint-balance-score-btn", wait_ms=120)
            _step(executor, page, user_ctx, ledger, "click", "aigen-blueprint-add-section-btn", wait_ms=180)
            _step(executor, page, user_ctx, ledger, "click", "aigen-blueprint-save-btn", wait_ms=250)
        rec("exam_gen_blueprint_modal", ok_bp, f"blueprintModal={ok_bp}")

        # 5. History Drawer + Preview Modal + Question Card + Assign Study Modal (Hạng mục 2.3)
        nav_screen_via_ui(page, "generate")
        page.wait_for_timeout(300)

        def _wait_hist_drawer(pg: Any) -> Tuple[bool, str]:
            try:
                pg.wait_for_selector('[data-testid="aigen-history-drawer"]', state="visible", timeout=5000)
                return True, "history_drawer"
            except Exception:
                return False, "history_drawer_timeout"

        ok_hist = _step(
            executor, page, user_ctx, ledger, "click", "aigen-header-tab-history-btn",
            post_check=_wait_hist_drawer,
            wait_ms=500,
        )
        if ok_hist:
            _step(executor, page, user_ctx, ledger, "wait_for", "aigen-history-drawer", selector='[data-testid="aigen-history-drawer"]')
            sweeper.sweep(page, "generate", "history_drawer", '[data-testid="aigen-history-drawer"]')
            _step(executor, page, user_ctx, ledger, "type", "aigen-history-search-input", text=PREFIX, mode="replace", wait_ms=250)
            # Preview modal -> inspect question card
            def _wait_hist_preview(pg: Any) -> Tuple[bool, str]:
                try:
                    pg.wait_for_selector('[data-testid="aigen-history-preview-modal"]', state="visible", timeout=4000)
                    return True, "preview_modal"
                except Exception:
                    return False, "preview_modal_timeout"

            ok_prev = _step(
                executor, page, user_ctx, ledger, "click",
                f"aigen-history-preview-{SAMPLE_JOB_ID}-btn", record_id="aigen-history-preview-btn",
                post_check=_wait_hist_preview,
                wait_ms=650,
            )
            if ok_prev:
                _step(executor, page, user_ctx, ledger, "wait_for", "aigen-history-preview-modal", selector='[data-testid="aigen-history-preview-modal"]')
                sweeper.sweep(page, "generate", "history_preview_modal", '[data-testid="aigen-history-preview-modal"]')
                _step(executor, page, user_ctx, ledger, "click", "aigen-history-preview-close-btn", wait_ms=200)
            # Assign Study Group Modal (open & cancel — no unwanted assignment on real group)
            ok_asg = _step(
                executor, page, user_ctx, ledger, "click",
                f"aigen-history-assign-{SAMPLE_JOB_ID}-btn", record_id="aigen-history-assign-btn",
                post_check=lambda pg: (bool(pg.locator('[data-testid="assign-study-group-modal"]').is_visible()), "assign_modal"),
                wait_ms=350,
            )
            if ok_asg:
                sweeper.sweep(page, "generate", "assign_study_modal", '[data-testid="assign-study-group-modal"]')
                _step(executor, page, user_ctx, ledger, "type", "assign-study-title-input", text=f"{PREFIX}Bài kiểm tra", mode="replace")
                _step(executor, page, user_ctx, ledger, "click", "assign-study-mode-practice-btn", wait_ms=120)
                _step(executor, page, user_ctx, ledger, "click", "assign-study-mode-mock-btn", wait_ms=120)
                _step(executor, page, user_ctx, ledger, "set_value", "assign-study-duration-input", value="30")
                _step(executor, page, user_ctx, ledger, "set_value", "assign-study-result-policy-select", value="after_submit")
                _step(executor, page, user_ctx, ledger, "set_value", "assign-study-essay-mode-select", value="manual")
                _step(executor, page, user_ctx, ledger, "click", "assign-study-cancel-btn", wait_ms=180)
            # Restore config back to generate tab
            _step(executor, page, user_ctx, ledger, "click", "aigen-history-new-generate-btn", wait_ms=200)
        rec("exam_gen_history_flow", ok_hist, f"historyDrawer={ok_hist}")
        from quanta_exam_generate_part2_suite import run_exam_generate_part2_suite
        results.extend(run_exam_generate_part2_suite(executor, page, user_ctx, ledger, sweeper))
    finally:
        page.evaluate(
            """({ key, prev }) => {
                if (prev === null || prev === undefined) localStorage.removeItem(key);
                else localStorage.setItem(key, prev);
            }""",
            {"key": hist_key, "prev": orig_hist},
        )
    return results
