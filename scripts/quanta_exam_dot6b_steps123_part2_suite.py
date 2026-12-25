# -*- coding: utf-8 -*-
"""
Đợt 6B — Suite `exam_6b_steps123` (tag=`s4`, phần 2: `review` — 23 phần tử tương tác).
100% qua đường ống thật của Quanta (`quanta_ui_step`).
Không đụng `snipper-image-upload-*`, `snipper-local-file-*`, `diagram-upload-file-input`, `diagram-paste-clipboard-btn`.
"""

from __future__ import annotations

import base64
import json
from typing import Any, Dict, List

from quanta_exam_dot6b_steps123_seed import (
    DOC_READY_ID,
    PREFIX,
    Q_ESSAY_ID,
    Q_MATCH_ID,
    Q_MCQ_ID,
    Q_MULTI_WRITTEN_ID,
    SAMPLE_JOB_ID,
)
from quanta_pipeline_driver import enable_quanta_turbo_mode, first_visible_tid, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, nav_screen_via_ui, wait_for_network_quiet
from quanta_shard_utils import build_minimal_png_bytes


def _r(executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger,
       action_type: str, tid: str, **kw: Any) -> bool:
    return quanta_ui_step(
        executor, page, user_ctx, ledger,
        action_type=action_type, target_name=tid,
        suite="exam_6b_steps123", target_screen="review", **kw,
    )


def _close_lightbox_if_open(page: Any) -> None:
    page.evaluate(
        """() => {
            const closeBtn = Array.from(document.querySelectorAll('button')).find((b) => {
                const t = (b.getAttribute('title') || b.getAttribute('aria-label') || b.textContent || '').toLowerCase();
                return b.closest('.fixed.inset-0') && (t.includes('đóng') || t.includes('close') || t === '×' || t === 'x');
            });
            if (closeBtn) closeBtn.click();
            else {
                const backdrop = document.querySelector('.fixed.inset-0.z-50, .fixed.inset-0.z-\\\\[60\\\\], .fixed.inset-0.z-\\\\[100\\\\]');
                if (backdrop) backdrop.click();
            }
        }"""
    )
    page.wait_for_timeout(160)


def _dispatch_paste_png(page: Any) -> bool:
    """Nạp ảnh PNG thật qua sự kiện `paste` ClipboardEvent (0 chạm input file của shard s5!)."""
    b64 = base64.b64encode(build_minimal_png_bytes(48, 36, (0, 134, 137))).decode("ascii")
    return bool(page.evaluate(
        """(b64) => {
            try {
                const bin = atob(b64);
                const bytes = new Uint8Array(bin.length);
                for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
                const file = new File([bytes], 'cap_s4_snip.png', { type: 'image/png' });
                const dt = new DataTransfer();
                dt.items.add(file);
                const ev = new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true });
                window.dispatchEvent(ev);
                return true;
            } catch {
                return false;
            }
        }""",
        b64,
    ))


def _select_question_in_list(page: Any, qid: str) -> bool:
    return bool(page.evaluate(
        """(qid) => {
            const el = document.querySelector(`[data-question-id="${qid}"]`);
            if (el) { el.click(); return true; }
            return false;
        }""",
        qid,
    ))


def _ensure_review_loaded_with_audit(page: Any, uid: str, seed_info: Dict[str, Any]) -> Dict[str, Any]:
    q_key = f"quizgen_questions_{uid}"
    p_key = f"quizgen_pending_review_questions_{uid}"
    h_key = f"quizgen_generation_history_{uid}"
    qs = list(seed_info.get("questions") or [])
    hist = list(seed_info.get("history") or [])
    audit = seed_info.get("auditPayload") or {}
    backup = page.evaluate(
        """({ qKey, pKey, hKey, qs, hist, auditJson }) => {
            const b = {
                q: localStorage.getItem(qKey),
                p: localStorage.getItem(pKey),
                h: localStorage.getItem(hKey),
                a: sessionStorage.getItem('quizgen_last_gen_audit'),
            };
            localStorage.setItem(qKey, JSON.stringify(qs));
            localStorage.setItem(pKey, JSON.stringify(qs));
            localStorage.setItem(hKey, JSON.stringify(hist));
            sessionStorage.setItem('quizgen_last_gen_audit', auditJson);
            return b;
        }""",
        {"qKey": q_key, "pKey": p_key, "hKey": h_key, "qs": qs, "hist": hist, "auditJson": json.dumps(audit, ensure_ascii=False)},
    )
    wait_for_network_quiet(page, ms=250)
    page.reload(wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector('[data-testid="nav-generate-btn"]', timeout=20000)
    enable_quanta_turbo_mode(page)
    nav_screen_via_ui(page, "generate")
    page.wait_for_timeout(450)
    page.evaluate("() => { const t = document.querySelector('[data-testid=\"aigen-header-tab-history-btn\"]'); if (t) t.click(); }")
    page.wait_for_timeout(350)
    page.evaluate(
        "(jobId) => { const b = document.querySelector(`[data-testid=\"aigen-history-apply-${jobId}-btn\"]`); if (b) b.click(); }",
        SAMPLE_JOB_ID,
    )
    page.wait_for_timeout(700)
    if not page.locator('[data-testid="review-main-workspace"]').is_visible():
        nav_screen_via_ui(page, "review")
        page.wait_for_timeout(500)
    return {"qKey": q_key, "pKey": p_key, "hKey": h_key, "backup": backup}


def _restore_storage(page: Any, saved: Dict[str, Any]) -> None:
    page.evaluate(
        """({ qKey, pKey, hKey, backup }) => {
            const setOrDel = (st, k, v) => { if (v === null || v === undefined) st.removeItem(k); else st.setItem(k, v); };
            setOrDel(localStorage, qKey, backup.q);
            setOrDel(localStorage, pKey, backup.p);
            setOrDel(localStorage, hKey, backup.h);
            setOrDel(sessionStorage, 'quizgen_last_gen_audit', backup.a);
        }""",
        saved,
    )


def run_exam_dot6b_steps123_part2_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
    seed_info: Dict[str, Any],
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    uid = user_ctx["userId"]

    def rec(cid: str, ok: bool, detail: str = "") -> None:
        results.append({
            "id": cid, "capabilityId": "cap_exam_6b_review", "category": "exam_6b_review",
            "status": "PASS" if ok else "FAIL", "startScreen": "review",
            "emittedCommandIds": ["ui.interact"], "verbsCovered": ["click", "type", "set_value"],
            "domCheck": detail, "reason": "" if ok else detail,
        })

    saved = _ensure_review_loaded_with_audit(page, uid, seed_info)
    try:
        ws_ok = page.locator('[data-testid="review-main-workspace"]').is_visible()
        rec("exam_6b_review_workspace_audit_seeded", ws_ok, f"workspace={ws_ok}")
        if not ws_ok:
            return results
        sweeper.sweep(page, "review", "s4_review_main", '[data-testid="review-main-workspace"]')
        q_chk = page.evaluate("() => ({ total: document.querySelectorAll('[data-question-id]').length })")
        sweeper.record_dynamic_check("review", "s4_review_data_question_id", q_chk["total"] > 0, q_chk)

        # 1. Flagged filter + Audit banner dismiss
        ok_flag = _r(executor, page, user_ctx, ledger, "click", "review-filter-status-flagged-btn", wait_ms=150)
        _r(executor, page, user_ctx, ledger, "click", "review-filter-status-all-btn", allow_fail_no_record=True, wait_ms=150)
        ok_aud = _r(executor, page, user_ctx, ledger, "click", "review-audit-dismiss-btn", wait_ms=150)
        rec("exam_6b_review_flagged_and_audit", ok_flag and ok_aud, f"flagged={ok_flag} auditDismiss={ok_aud}")

        # 2. Split view -> jump-q select + reader fullscreen toggle
        ok_jump, ok_fs = False, False
        if _r(executor, page, user_ctx, ledger, "click", "review-evidence-split-toggle-btn", allow_fail_no_record=True, wait_ms=300):
            ok_jump = _r(executor, page, user_ctx, ledger, "set_value", "review-split-jump-q-select", value=Q_MCQ_ID, wait_ms=180)
            ok_fs = _r(executor, page, user_ctx, ledger, "click", "review-reader-fullscreen-btn", wait_ms=220)
            if page.locator('[data-testid="review-reader-fullscreen-btn"]').is_visible():
                _r(executor, page, user_ctx, ledger, "click", "review-reader-fullscreen-btn", allow_fail_no_record=True, wait_ms=180)
            _r(executor, page, user_ctx, ledger, "click", "review-evidence-split-toggle-btn", allow_fail_no_record=True, wait_ms=200)
        rec("exam_6b_review_split_controls", ok_jump and ok_fs, f"jump={ok_jump} fullscreen={ok_fs}")

        # 3. MCQ view-mode InteractiveExamImage hover pill + zoom image
        _select_question_in_list(page, Q_MCQ_ID)
        page.wait_for_timeout(250)
        if page.locator('[data-testid="review-editor-image-zoom-img"]').count() > 0:
            try:
                page.locator('[data-testid="review-editor-image-zoom-img"]').hover(timeout=3000)
            except Exception:
                pass
            page.wait_for_timeout(180)
        ok_pos = _r(executor, page, user_ctx, ledger, "set_value", "review-editor-img-pos-range-input", value=25, wait_ms=150)
        ok_size = _r(executor, page, user_ctx, ledger, "set_value", "review-editor-img-size-range-input", value=80, wait_ms=180)
        ok_rst = _r(executor, page, user_ctx, ledger, "click", "review-editor-img-size-reset-btn", wait_ms=180)
        ok_zbtn = _r(executor, page, user_ctx, ledger, "click", "review-editor-img-zoom-btn", wait_ms=220)
        if ok_zbtn:
            _close_lightbox_if_open(page)
        ok_zimg = _r(executor, page, user_ctx, ledger, "click", "review-editor-image-zoom-img", wait_ms=220)
        if ok_zimg:
            _close_lightbox_if_open(page)
        rec("exam_6b_review_image_interactive", ok_pos and ok_size and ok_rst and ok_zbtn and ok_zimg,
            f"pos={ok_pos} size={ok_size} reset={ok_rst} zbtn={ok_zbtn} zimg={ok_zimg}")

        # 4. MCQ edit mode: LaTeX tabs/symbols + image caption + preview zoom + Diagram apply + Snipper + remove image
        ok_edit = _r(executor, page, user_ctx, ledger, "click", "review-editor-edit-btn", allow_fail_no_record=True, wait_ms=300)
        if ok_edit:
            if not first_visible_tid(page, '[data-testid^="latex-category-"]'):
                _r(executor, page, user_ctx, ledger, "click", "latex-panel-toggle-btn", allow_fail_no_record=True, wait_ms=220)
            ltab = first_visible_tid(page, '[data-testid^="latex-category-"]')
            if ltab:
                _r(executor, page, user_ctx, ledger, "click", ltab, record_id="latex-category-tab-btn", wait_ms=150)
            lqs = first_visible_tid(page, '[data-testid^="latex-quick-"]')
            if lqs:
                _r(executor, page, user_ctx, ledger, "click", lqs, record_id="latex-quick-symbol-btn", wait_ms=150)
            _r(executor, page, user_ctx, ledger, "type", "review-editor-image-caption-input",
               text=f"{PREFIX} Chú thích hình minh họa s4", mode="replace", wait_ms=120)
            if page.locator('[data-testid="review-editor-preview-zoom-btn"]').count() > 0:
                try:
                    btn_loc = page.locator('[data-testid="review-editor-preview-zoom-btn"]')
                    btn_loc.scroll_into_view_if_needed(timeout=2000)
                    btn_loc.hover(force=True, timeout=3000)
                except Exception:
                    pass
                page.wait_for_timeout(350)
                pz_op = page.evaluate("() => { const el = document.querySelector('[data-testid=\"review-editor-preview-zoom-btn\"]'); return el ? getComputedStyle(el).opacity : 'missing'; }")
                ok_pz = _r(executor, page, user_ctx, ledger, "click", "review-editor-preview-zoom-btn", wait_ms=220)
                if ok_pz:
                    _close_lightbox_if_open(page)
                rec("exam_6b_review_preview_zoom", ok_pz, f"previewZoom={ok_pz} hoverOpacity={pz_op}")
            # Diagram studio edit -> apply
            if _r(executor, page, user_ctx, ledger, "click", "review-editor-edit-diagram-btn", wait_ms=400):
                _r(executor, page, user_ctx, ledger, "click", "diagram-tab-drawio-btn", allow_fail_no_record=True, wait_ms=250)
                _r(executor, page, user_ctx, ledger, "click", "diagram-apply-btn", wait_ms=300)
                if page.locator('[data-testid="diagram-studio-modal"]').is_visible():
                    _r(executor, page, user_ctx, ledger, "click", "diagram-close-btn", allow_fail_no_record=True, wait_ms=200)
            # Remove image FIRST so `!editImageUrl` mounts `review-editor-attach-toggle-btn` for Snipper!
            _r(executor, page, user_ctx, ledger, "click", "review-editor-remove-image-btn", wait_ms=220)
            # Snipper: doc-select + paste PNG blob + reopen-doc + paste PNG blob + apply
            if _r(executor, page, user_ctx, ledger, "click", "review-editor-attach-toggle-btn", allow_fail_no_record=True, wait_ms=250):
                if _r(executor, page, user_ctx, ledger, "click", "review-editor-snipper-btn", allow_fail_no_record=True, wait_ms=450):
                    if page.locator('[data-testid="snipper-doc-select"]').count() > 0:
                        _r(executor, page, user_ctx, ledger, "set_value", "snipper-doc-select", value=DOC_READY_ID, wait_ms=250)
                    _dispatch_paste_png(page)
                    page.wait_for_timeout(350)
                    _r(executor, page, user_ctx, ledger, "click", "snipper-reopen-doc-btn", wait_ms=220)
                    _dispatch_paste_png(page)
                    page.wait_for_timeout(350)
                    _r(executor, page, user_ctx, ledger, "click", "snipper-apply-btn", wait_ms=400)
                    if page.locator('[data-testid="snipper-modal"]').is_visible():
                        _r(executor, page, user_ctx, ledger, "click", "snipper-close-btn", allow_fail_no_record=True, wait_ms=180)
            if page.locator('[data-testid="review-editor-save-btn"]').is_visible():
                _r(executor, page, user_ctx, ledger, "click", "review-editor-save-btn", allow_fail_no_record=True, wait_ms=200)

        # 5. Essay dynamic lines control
        ok_lines = False
        if _select_question_in_list(page, Q_ESSAY_ID):
            page.wait_for_timeout(250)
            line_tid = first_visible_tid(page, '[data-testid^="review-lines-inc-"], [data-testid^="review-lines-count-"], [data-testid^="review-lines-"]')
            if line_tid:
                act = "set_value" if line_tid.endswith("-input") else "click"
                kw = {"value": "10"} if act == "set_value" else {}
                ok_lines = _r(executor, page, user_ctx, ledger, act, line_tid,
                              record_id="review-lines-dynamic-controls", wait_ms=150, **kw)
        rec("exam_6b_review_essay_lines", ok_lines, f"lines={ok_lines}")

        # 6. Matching left & right inputs
        ok_ml, ok_mr = False, False
        ml_tid, mr_tid = "", ""
        sel_m = _r(executor, page, user_ctx, ledger, "click", f"review-list-item-{Q_MATCH_ID}-btn", allow_fail_no_record=True, wait_ms=350)
        if not sel_m:
            sel_m = _select_question_in_list(page, Q_MATCH_ID)
            page.wait_for_timeout(350)
        edit_res = []
        if sel_m:
            # Check if stem textarea already in DOM; if not, click edit btn via Quanta pipeline
            if not page.locator('[data-testid="review-editor-stem-textarea"]').is_visible():
                page.evaluate("() => { const b = document.querySelector('[data-testid=\"review-editor-edit-btn\"]'); if (b) b.scrollIntoView({ block: 'center' }); }")
                page.wait_for_timeout(150)
                edit_res.append(_r(executor, page, user_ctx, ledger, "click", "review-editor-edit-btn", allow_fail_no_record=True, wait_ms=400))
            ml_tid = first_visible_tid(page, '[data-testid^="review-multitype-match-left-"]')
            mr_tid = first_visible_tid(page, '[data-testid^="review-multitype-match-right-"]')
            if ml_tid:
                ok_ml = _r(executor, page, user_ctx, ledger, "type", ml_tid,
                           record_id="review-multitype-match-left-input", text="Chi phí cố định (s4)", mode="replace", wait_ms=120)
            if mr_tid:
                ok_mr = _r(executor, page, user_ctx, ledger, "type", mr_tid,
                           record_id="review-multitype-match-right-input", text="Không đổi theo Q (s4)", mode="replace", wait_ms=120)
            if page.locator('[data-testid="review-editor-save-btn"]').is_visible():
                _r(executor, page, user_ctx, ledger, "click", "review-editor-save-btn", allow_fail_no_record=True, wait_ms=180)
        m_dbg = page.evaluate("() => ({ stemVis: Boolean(document.querySelector('[data-testid=\"review-editor-stem-textarea\"]')), editCnt: document.querySelectorAll('[data-testid=\"review-editor-edit-btn\"]').length, saveCnt: document.querySelectorAll('[data-testid=\"review-editor-save-btn\"]').length, allMatch: Array.from(document.querySelectorAll('[data-testid*=\"match\"]')).map(e => e.getAttribute('data-testid')) })")
        rec("exam_6b_review_matching_inputs", ok_ml and ok_mr, f"sel={sel_m} edit={edit_res} left={ok_ml}({ml_tid}) right={ok_mr}({mr_tid}) dbg={m_dbg}")

        # 7. MULTIPLE_RESPONSE + WRITTEN sample textarea
        ok_mw = False
        if _select_question_in_list(page, Q_MULTI_WRITTEN_ID):
            page.wait_for_timeout(250)
            if not page.locator('[data-testid="review-editor-stem-textarea"]').is_visible():
                _r(executor, page, user_ctx, ledger, "click", "review-editor-edit-btn", allow_fail_no_record=True, wait_ms=250)
            ok_mw = _r(executor, page, user_ctx, ledger, "type", "review-multitype-multi-sample-textarea",
                       text=f"{PREFIX} Đáp án mẫu nhiều ý đúng dạng tự luận.", mode="replace", wait_ms=150)
            if page.locator('[data-testid="review-editor-save-btn"]').is_visible():
                _r(executor, page, user_ctx, ledger, "click", "review-editor-save-btn", allow_fail_no_record=True, wait_ms=180)
        rec("exam_6b_review_multi_written_sample", ok_mw, f"multiSample={ok_mw}")
    finally:
        _restore_storage(page, saved)
    return results
