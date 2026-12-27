# -*- coding: utf-8 -*-
"""
Đợt 8 — Shared Preview / Copilot Part 2 (`s10`, 50 elements):
  - `copilot.panel` (47): FAB/nudge (3), header/memory (9), input bar (5), load-older (1),
    bridge HUD (3), maintenance close (1), markdown cards (25).
  - `copilot.confirm_modal` (3): modal, cancel, proceed (kích hoạt qua mocked `/ai/chat`, 0 Gemini!).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, List

from quanta_pipeline_driver import quanta_file_upload_step, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, is_visible_tid


def _wait_tid_state(page: Any, tid: str, state: str = "visible", timeout_ms: int = 5000) -> bool:
    try:
        page.wait_for_selector(f'[data-testid="{tid}"]', state=state, timeout=timeout_ms)
        return True
    except Exception:
        return False


def _close_extra_tabs(page: Any) -> None:
    try:
        for p in list(page.context.pages):
            if p is not page:
                p.close()
    except Exception:
        pass


def _run_case(results: List[Dict[str, Any]], cid: str, cap: str, screen: str, fn: Callable[[], bool], detail: str = "") -> None:
    print(f"[S10_START] {cid} ({detail})", flush=True)
    t0 = time.perf_counter()
    try:
        ok = bool(fn())
        reason = "" if ok else (detail or "one_or_more_steps_failed")
    except Exception as exc:
        ok = False
        reason = f"{type(exc).__name__}: {str(exc)[:180]}"
    dt = round((time.perf_counter() - t0) * 1000, 1)
    print(f"[S10_DONE] {cid} -> {'PASS' if ok else 'FAIL'} ({dt}ms) {reason}", flush=True)
    results.append({
        "id": cid, "capabilityId": cap, "category": "shared_preview_copilot",
        "status": "PASS" if ok else "FAIL", "durationMs": dt,
        "startScreen": screen, "domCheck": detail or ("ok" if ok else reason), "reason": reason,
    })


def _scroll_card_into_view(page: Any, tid: str) -> None:
    page.evaluate(
        """(tid) => {
            const el = document.querySelector(`[data-testid="${tid}"]`);
            if (el) el.scrollIntoView({ block: 'center', behavior: 'instant' });
        }""",
        tid,
    )
    page.wait_for_timeout(120)


def _start_fake_sequence(page: Any) -> None:
    page.evaluate(
        """async () => {
            const { quantaUIDispatcher } = await import('/src/services/quantaUIDispatcher.ts');
            void quantaUIDispatcher.dispatchSequence([
                { type: 'SHOW_TOAST', label: '__CAP_S10_ Bước 1', payload: { type: 'info', title: 'S10', message: 'Bước 1' } },
                { type: 'SHOW_TOAST', label: '__CAP_S10_ Bước 2', payload: { type: 'info', title: 'S10', message: 'Bước 2' } },
                { type: 'SHOW_TOAST', label: '__CAP_S10_ Bước 3', payload: { type: 'info', title: 'S10', message: 'Bước 3' } },
            ], { delayBetweenMs: 2500 });
        }"""
    )
    page.wait_for_selector('[data-testid="copilot-bridge-abort-btn"]', timeout=12000)


def _test_fab_nudge_and_header(executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger, sweeper: DomSweeper) -> bool:
    suite = "s10_copilot_header"
    if is_visible_tid(page, "copilot-header-close-btn"):
        page.locator('[data-testid="copilot-header-close-btn"]').first.click()
        page.wait_for_timeout(200)

    # Đợt C2: Xác nhận popup nổi "Quanta thấy có sự cố" đã gỡ hoàn toàn (không render khi event bắn ra)
    page.evaluate(
        """() => window.dispatchEvent(new CustomEvent('quanta:proactive-help-nudge', {
            detail: { source: 'ui_toast', title: '__CAP_S10_ NudgeRemoved', detail: 'Phải không hiển thị', timestamp: Date.now() }
        }))"""
    )
    page.wait_for_timeout(250)
    nudge_gone = (
        not is_visible_tid(page, "copilot-nudge-dismiss-btn")
        and not is_visible_tid(page, "copilot-nudge-assist-btn")
    )
    oks = [nudge_gone]
    oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-fab-open-btn", suite=suite, target_screen="forum", post_check=lambda p: (is_visible_tid(p, "copilot-header-close-btn"), "panel_opened")))
    if not is_visible_tid(page, "copilot-header-close-btn"):
        page.locator('[data-testid="copilot-fab-open-btn"]').first.click()
        page.wait_for_timeout(700)
    # Đợt C2: Vẫn xác nhận nút đóng panel copilot-header-close-btn qua pipeline thật rồi mở lại
    oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-header-close-btn", suite=suite, target_screen="forum", post_check=lambda p: (_wait_tid_state(p, "copilot-header-close-btn", "hidden", 3000), "panel_closed")))
    if is_visible_tid(page, "copilot-header-close-btn"):
        page.locator('[data-testid="copilot-header-close-btn"]').first.click()
        page.wait_for_timeout(300)
    oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-fab-open-btn", suite=suite, target_screen="forum", post_check=lambda p: (is_visible_tid(p, "copilot-header-close-btn"), "panel_reopened")))
    if not is_visible_tid(page, "copilot-header-close-btn"):
        page.locator('[data-testid="copilot-fab-open-btn"]').first.click()
        page.wait_for_timeout(700)
    sweeper.sweep(page, "*", "copilot_panel_open")
    oks.extend([
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-header-options-btn", suite=suite, target_screen="forum", post_check=lambda p: (is_visible_tid(p, "copilot-header-options-menu"), "options_menu_opened")),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-header-visual-mode-btn", suite=suite, target_screen="forum", wait_ms=120),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-header-memory-btn", suite=suite, target_screen="forum", post_check=lambda p: (is_visible_tid(p, "copilot-memory-reset-btn"), "memory_opened")),
    ])
    if not is_visible_tid(page, "copilot-memory-reset-btn"):
        if is_visible_tid(page, "copilot-header-options-btn") and not is_visible_tid(page, "copilot-header-memory-btn"):
            page.locator('[data-testid="copilot-header-options-btn"]').first.click()
            page.wait_for_timeout(150)
        if is_visible_tid(page, "copilot-header-memory-btn"):
            page.locator('[data-testid="copilot-header-memory-btn"]').first.click()
            page.wait_for_timeout(200)
    oks.extend([
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-memory-reset-btn", suite=suite, target_screen="forum", wait_ms=250),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-memory-close-btn", suite=suite, target_screen="forum", wait_ms=150),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-header-wide-btn", suite=suite, target_screen="forum", wait_ms=150),
    ])
    # History load older button at top of message list
    _scroll_card_into_view(page, "copilot-load-older-btn")
    oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-load-older-btn", suite=suite, target_screen="forum", wait_ms=500))
    return all(oks)


def _test_input_stop_and_confirm(executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger, files: Dict[str, Path]) -> bool:
    suite = "s10_copilot_input_confirm"
    # 1. File upload + textarea + send + stop (via slow aborted SSE mock — 0 Gemini!)
    stream_mode = {"mode": "slow"}

    def _stream_handler(route: Any) -> None:
        # Never call time.sleep inside Playwright sync_api route handler!
        route.fulfill(status=404, content_type="application/json", body='{"detail":"fallback_to_sync"}')

    confirm_reply = {"seq": 0}

    def _chat_handler(route: Any) -> None:
        confirm_reply["seq"] += 1
        body = json.loads(route.request.post_data or "{}")
        extra = body.get("extraContext") or {}
        ctx = body.get("context") or {}
        msg_text = str(body.get("message") or body.get("prompt") or body.get("query") or "")
        choice_id = str(body.get("disambiguationChoiceId") or extra.get("disambiguationChoiceId") or ctx.get("disambiguationChoiceId") or "")
        has_confirmed_sid = bool(body.get("confirmedSessionId") or extra.get("confirmedSessionId") or ctx.get("confirmedSessionId"))
        is_followup = (
            has_confirmed_sid
            or choice_id in ("__cancel__", "__confirm__")
            or "Hủy thao tác" in msg_text
            or msg_text.strip().startswith("Xác nhận:")
        )
        if is_followup:
            reply_txt = "__CAP_S10_ Đã hủy thao tác." if (choice_id == "__cancel__" or "Hủy thao tác" in msg_text) else "__CAP_S10_ Đã xử lý xác nhận."
            payload = {"reply": reply_txt, "actions": [], "suggestedActions": []}
        else:
            sid = f"confirm-s10-{confirm_reply['seq']}"
            payload = {
                "reply": "__CAP_S10_ Yêu cầu xác nhận thao tác nhạy cảm.",
                "actions": [{"type": "confirmation_required", "data": {"sessionId": sid, "title": "__CAP_S10_ Xác nhận xóa", "summary": "Kiểm thử hộp thoại xác nhận Quanta.", "dangerLevel": "danger", "confirmLabel": "Tiếp tục", "cancelLabel": "Hủy bỏ"}}],
                "suggestedActions": [],
            }
        route.fulfill(status=200, content_type="application/json", body=json.dumps(payload, ensure_ascii=False))

    page.route("**/api/v1/ai/chat/stream*", _stream_handler)
    page.route("**/api/v1/ai/chat", _chat_handler)
    # Non-blocking client-side fetch hold for /ai/chat/stream so stop button appears & AbortController fires cleanly (0 Gemini!)
    page.evaluate(
        """() => {
            window.__s10OrigFetch = window.fetch;
            window.__s10HoldStream = true;
            window.fetch = (input, init) => {
                const url = typeof input === 'string' ? input : (input && input.url ? input.url : '');
                if (window.__s10HoldStream && url.includes('/ai/chat/stream')) {
                    return new Promise((_, reject) => {
                        const sig = init && init.signal;
                        if (sig && sig.aborted) return reject(new DOMException('Aborted', 'AbortError'));
                        if (sig) sig.addEventListener('abort', () => reject(new DOMException('Aborted', 'AbortError')), { once: true });
                    });
                }
                return window.__s10OrigFetch(input, init);
            };
        }"""
    )
    try:
        oks = [
            quanta_file_upload_step(executor, page, user_ctx, ledger, trigger_id="copilot-input-attach-btn", file_input_id="copilot-input-file", file_path=files["txt"], suite=suite, target_screen="forum", wait_ms=350),
            quanta_ui_step(executor, page, user_ctx, ledger, action_type="type", target_name="copilot-input-textarea", text="__CAP_S10_ test stop streaming", suite=suite, target_screen="forum", wait_ms=150),
            quanta_ui_step(
                executor, page, user_ctx, ledger, action_type="click", target_name="copilot-input-send-btn",
                suite=suite, target_screen="forum", wait_ms=250,
                post_check=lambda p: (_wait_tid_state(p, "copilot-input-stop-btn", "visible", 6000), "stop_btn_visible"),
            ),
            quanta_ui_step(
                executor, page, user_ctx, ledger, action_type="click", target_name="copilot-input-stop-btn",
                suite=suite, target_screen="forum", wait_ms=350,
                post_check=lambda p: (_wait_tid_state(p, "copilot-input-stop-btn", "hidden", 5000), "stop_btn_hidden"),
            ),
        ]

        # 2. Trigger real QuantaConfirmModal via mocked /ai/chat (cancel + proceed)
        stream_mode["mode"] = "fallback"
        page.evaluate("() => { window.__s10HoldStream = false; }")
        page.locator('[data-testid="copilot-input-textarea"]').first.fill("__CAP_S10_ trigger confirm cancel")
        page.locator('[data-testid="copilot-input-send-btn"]').first.click()
        page.wait_for_selector('[data-testid="quanta-confirm-modal"]', timeout=8000)
        oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="wait_for", target_name="quanta-confirm-modal", selector='[data-testid="quanta-confirm-modal"]', suite=suite, target_screen="forum"))
        oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="quanta-confirm-cancel-btn", suite=suite, target_screen="forum", post_check=lambda p: (not is_visible_tid(p, "quanta-confirm-modal"), "confirm_cancelled")))
        if is_visible_tid(page, "quanta-confirm-cancel-btn"):
            page.locator('[data-testid="quanta-confirm-cancel-btn"]').first.click()
            page.wait_for_timeout(300)
        # Wait for follow-up cancel message turn to settle so send button is enabled again
        try:
            page.wait_for_selector('[data-testid="copilot-input-stop-btn"]', state="detached", timeout=5000)
        except Exception:
            pass
        page.wait_for_timeout(300)

        page.locator('[data-testid="copilot-input-textarea"]').first.fill("__CAP_S10_ trigger confirm proceed")
        page.locator('[data-testid="copilot-input-send-btn"]').first.click()
        page.wait_for_selector('[data-testid="quanta-confirm-proceed-btn"]', timeout=8000)
        oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="quanta-confirm-proceed-btn", suite=suite, target_screen="forum", post_check=lambda p: (not is_visible_tid(p, "quanta-confirm-modal"), "confirm_proceeded")))
        if is_visible_tid(page, "quanta-confirm-proceed-btn"):
            page.locator('[data-testid="quanta-confirm-proceed-btn"]').first.click()
            page.wait_for_timeout(300)
        try:
            page.wait_for_selector('[data-testid="copilot-input-stop-btn"]', state="detached", timeout=5000)
        except Exception:
            pass
        return all(oks)
    finally:
        page.evaluate("() => { if (window.__s10OrigFetch) { window.fetch = window.__s10OrigFetch; delete window.__s10OrigFetch; delete window.__s10HoldStream; } }")
        page.unroute("**/api/v1/ai/chat/stream*")
        page.unroute("**/api/v1/ai/chat")


def _test_markdown_cards(executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger, files: Dict[str, Path]) -> bool:
    suite = "s10_copilot_markdown"
    # Ensure Copilot panel is open and showing our seeded cards
    if not is_visible_tid(page, "copilot-header-close-btn"):
        page.locator('[data-testid="copilot-fab-open-btn"]').first.click()
        page.wait_for_timeout(500)
    oks: List[bool] = []
    # Codeblock, quicknav, vh external link, export, patch
    for tid, scr in [
        ("markdown-codeblock-copy-btn", "forum"),
        ("markdown-quicknav-btn", "forum"),
        ("markdown-vh-external-link", "dashboard"),
        ("markdown-export-download-btn", "dashboard"),
        ("markdown-export-print-btn", "dashboard"),
        ("markdown-patch-apply-btn", "dashboard"),
    ]:
        _scroll_card_into_view(page, tid)
        oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name=tid, suite=suite, target_screen=scr, wait_ms=200))
        if tid == "markdown-vh-external-link":
            _close_extra_tabs(page)

    # Blueprint: customize -> start (triggers mocked 429 generate -> sets isDone=true) -> view-review-btn
    for tid in ("markdown-blueprint-customize-btn", "markdown-blueprint-start-btn", "markdown-blueprint-view-review-btn"):
        _scroll_card_into_view(page, tid)
        oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name=tid, suite=suite, target_screen="generate", wait_ms=350))

    # Import exam (2 cards seeded so both bank & review buttons are tested!)
    for tid in ("markdown-import-toggle-expand-btn", "markdown-import-docx-btn", "markdown-import-print-btn", "markdown-import-bank-btn"):
        _scroll_card_into_view(page, tid)
        oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name=tid, suite=suite, target_screen="review", wait_ms=300))
    _scroll_card_into_view(page, "markdown-import-review-btn")
    oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="markdown-import-review-btn", suite=suite, target_screen="bank", wait_ms=400))

    # Dismiss pinned activeQuestion on review screen
    if is_visible_tid(page, "copilot-header-dismiss-question-btn"):
        oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-header-dismiss-question-btn", suite=suite, target_screen="review", wait_ms=150))

    # Support ticket card: pre-submit inputs + attach + submit -> post-submit toggle + extra note + extra attach + update
    _scroll_card_into_view(page, "markdown-ticket-title-input")
    oks.extend([
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="type", target_name="markdown-ticket-title-input", text="__CAP_S10_ Ticket Updated", suite=suite, target_screen="review", wait_ms=100),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="type", target_name="markdown-ticket-desc-input", text="__CAP_S10_ Mô tả chi tiết đã chỉnh sửa", suite=suite, target_screen="review", wait_ms=100),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="type", target_name="markdown-ticket-note-input", text="TXN-S10-001", suite=suite, target_screen="review", wait_ms=100),
        quanta_file_upload_step(executor, page, user_ctx, ledger, trigger_id="markdown-ticket-attach-btn", file_input_id="markdown-ticket-file-input", file_path=files["png"], suite=suite, target_screen="review", wait_ms=300),
        quanta_ui_step(
            executor, page, user_ctx, ledger, action_type="click", target_name="markdown-ticket-submit-btn",
            suite=suite, target_screen="review", wait_ms=900,
            post_check=lambda p: (_wait_tid_state(p, "markdown-ticket-toggle-note-btn", "visible", 8000), "ticket_submitted_toggle_visible"),
        ),
    ])
    _scroll_card_into_view(page, "markdown-ticket-toggle-note-btn")
    oks.append(quanta_ui_step(
        executor, page, user_ctx, ledger, action_type="click", target_name="markdown-ticket-toggle-note-btn",
        suite=suite, target_screen="review", wait_ms=200,
        post_check=lambda p: (_wait_tid_state(p, "markdown-ticket-extra-note-input", "visible", 4000), "ticket_extra_note_visible"),
    ))
    oks.extend([
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="type", target_name="markdown-ticket-extra-note-input", text="__CAP_S10_ Ghi chú bổ sung", suite=suite, target_screen="review", wait_ms=120),
        quanta_file_upload_step(executor, page, user_ctx, ledger, trigger_id="markdown-ticket-add-attach-btn", file_input_id="markdown-ticket-extra-file-input", file_path=files["png"], suite=suite, target_screen="review", wait_ms=300),
        quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="markdown-ticket-update-btn", suite=suite, target_screen="review", wait_ms=800),
    ])
    return all(oks)


def _test_bridge_maintenance_and_clear(executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger) -> bool:
    suite = "s10_copilot_bridge_maint"
    oks: List[bool] = []
    # 1. Bridge Abort
    _start_fake_sequence(page)
    oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-bridge-abort-btn", suite=suite, target_screen="review", wait_ms=200))
    # 2. Bridge Resume (trusted click triggers Capture Shield!)
    _start_fake_sequence(page)
    page.mouse.click(20, 20)
    page.wait_for_selector('[data-testid="copilot-bridge-resume-btn"]', timeout=6000)
    oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-bridge-resume-btn", suite=suite, target_screen="review", wait_ms=250))
    # 3. Bridge Manual
    if not is_visible_tid(page, "copilot-bridge-manual-btn"):
        _start_fake_sequence(page)
        page.mouse.click(20, 20)
        page.wait_for_selector('[data-testid="copilot-bridge-manual-btn"]', timeout=6000)
    oks.append(quanta_ui_step(
        executor, page, user_ctx, ledger, action_type="click", target_name="copilot-bridge-manual-btn",
        suite=suite, target_screen="review", wait_ms=200,
        post_check=lambda p: (_wait_tid_state(p, "copilot-bridge-manual-btn", "hidden", 3000), "bridge_manual_hidden"),
    ))

    # 4. Clear history while panel open
    if not is_visible_tid(page, "copilot-header-clear-btn"):
        page.locator('[data-testid="copilot-fab-open-btn"]').first.click()
        page.wait_for_timeout(250)
    oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="copilot-header-clear-btn", suite=suite, target_screen="review", wait_ms=300))

    # 5. Maintenance mode close btn via broadcastSystemConfig (0 DB mutation!)
    page.evaluate(
        """async () => {
            const { broadcastSystemConfig, getCachedSystemConfig } = await import('/src/utils/systemConfig.ts');
            const cur = getCachedSystemConfig();
            broadcastSystemConfig({ ...cur, feature_flags: { ...cur.feature_flags, ai_copilot_enabled: false } });
        }"""
    )
    page.wait_for_selector('[data-testid="maintenance-copilot-close-btn"]', timeout=6000)
    oks.append(quanta_ui_step(executor, page, user_ctx, ledger, action_type="click", target_name="maintenance-copilot-close-btn", suite=suite, target_screen="review", wait_ms=200))
    page.evaluate(
        """async () => {
            const { broadcastSystemConfig, getCachedSystemConfig } = await import('/src/utils/systemConfig.ts');
            const cur = getCachedSystemConfig();
            broadcastSystemConfig({ ...cur, feature_flags: { ...cur.feature_flags, ai_copilot_enabled: true } });
        }"""
    )
    page.wait_for_timeout(200)
    return all(oks)


def run_copilot_and_confirm_cases(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger, sweeper: DomSweeper, files: Dict[str, Path],
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    # Default zero-Gemini safety net for proactive nudge auto-send & any stray chat turn
    page.route("**/api/v1/ai/chat/stream*", lambda r: r.fulfill(status=404, content_type="application/json", body='{"detail":"s10_zero_gemini"}'))
    page.route("**/api/v1/ai/chat", lambda r: r.fulfill(status=200, content_type="application/json", body='{"reply":"__CAP_S10_ mock reply","actions":[],"suggestedActions":[]}'))
    try:
        _run_case(results, "s10_copilot_header_fab", "shared.copilot.header", "forum", lambda: _test_fab_nudge_and_header(executor, page, user_ctx, ledger, sweeper), "FAB/nudge/header/memory/load-older (14)")
        _run_case(results, "s10_copilot_input_confirm", "shared.copilot.confirm", "forum", lambda: _test_input_stop_and_confirm(executor, page, user_ctx, ledger, files), "Input/stop + confirm modal (8)")
        _run_case(results, "s10_copilot_markdown", "shared.copilot.markdown", "forum", lambda: _test_markdown_cards(executor, page, user_ctx, ledger, files), "Markdown cards + dismiss question (26)")
        _run_case(results, "s10_copilot_bridge_maint", "shared.copilot.bridge", "review", lambda: _test_bridge_maintenance_and_clear(executor, page, user_ctx, ledger), "Bridge HUD + clear + maintenance (5)")
    finally:
        page.evaluate("() => { if (window.__s10OrigFetch) { window.fetch = window.__s10OrigFetch; delete window.__s10OrigFetch; delete window.__s10HoldStream; } }")
        page.unroute("**/api/v1/ai/chat/stream*")
        page.unroute("**/api/v1/ai/chat")
    return results
