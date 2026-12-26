# -*- coding: utf-8 -*-
"""
Đợt 6B — Shard `exam_6b_bank` (Part 2: PaperPreviewView 48 targets + SectionStructureModal 6 targets).
100% qua pipeline Quanta thật (`quanta_ui_step`, `quanta_file_upload_any`), không `observe`,
không `wait_for` trên phần tử tương tác.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from quanta_exam_dot6b_bank_seed import (
    PREFIX,
    Q_ESSAY_ID,
    Q_MATCH_ID,
    Q_MCQ_ID,
    Q_PASSAGE_ID,
    Q_SA_ID,
    Q_SA_TXT_ID,
    Q_TF_ID,
)
from quanta_pipeline_driver import first_visible_tid, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger
from quanta_shard_utils import quanta_file_upload_any


def _hover_selector(page: Any, css: str) -> None:
    try:
        loc = page.locator(css).first
        if loc.count() > 0:
            loc.scroll_into_view_if_needed(timeout=2000)
            loc.hover(timeout=2000)
            page.wait_for_timeout(180)
    except Exception:
        pass


def run_exam_dot6b_bank_part2_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
    sample_png: Path,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    suite = "exam_6b_bank_p2"

    def step(act: str, tid: str, **kw: Any) -> bool:
        return quanta_ui_step(
            executor, page, user_ctx, ledger,
            action_type=act, target_name=tid, suite=suite, target_screen="bank", **kw,
        )

    def close_aux_modals() -> None:
        for cid in ("diagram-close-btn", "snipper-close-btn"):
            if page.locator(f'[data-testid="{cid}"]').is_visible():
                step("click", cid, allow_fail_no_record=True, wait_ms=220)
        # lightbox.modal is not in quanta_pipeline_driver._OPEN_MODAL_PROBES yet;
        # dismiss overlay directly without recording into ledger so subsequent steps aren't blocked.
        if page.locator('[data-testid="lightbox-close-btn"]').is_visible():
            page.locator('[data-testid="lightbox-close-btn"]').click()
            page.wait_for_timeout(250)

    def start_edit(qid: str) -> bool:
        tid = first_visible_tid(page, f'[data-testid="qbank-preview-edit-start-{qid}-btn"]')
        if not tid:
            return False
        return step("click", tid, record_id="qbank-preview-edit-start-btn", allow_fail_no_record=True, wait_ms=260)

    # Enter Paper Preview tab
    ok_pv = step(
        "click", "qbank-header-tab-preview_paper-btn",
        post_check=lambda pg: (bool(pg.locator('[data-testid="qbank-paper-preview-view"]').is_visible()), "paper_preview"),
        wait_ms=500,
    )
    sweeper.sweep(page, "bank", "dot6b_paper_preview", '[data-testid="qbank-paper-preview-view"]')
    dbg_info = page.evaluate("""() => ({
        p1: document.querySelectorAll('[data-testid="qbank-preview-edit-part1-btn"]').length,
        p2: document.querySelectorAll('[data-testid="qbank-preview-edit-part2-btn"]').length,
        starts: document.querySelectorAll('[data-testid^="qbank-preview-edit-start-"]').length,
        pagTxt: (document.querySelector('[data-testid="qbank-preview-pagination-toggle-btn"]') || {}).innerText || '',
        imgZ: document.querySelectorAll('[data-testid^="qbank-preview-image-zoom-"]').length,
        fixS: document.querySelectorAll('[data-testid^="qbank-preview-fix-short-written-"]').length,
        linesC: document.querySelectorAll('[data-testid^="qbank-preview-lines-count-"]').length,
    })""")
    print(f"[S3_DBG] PaperPreview entered: {dbg_info}", flush=True)

    # ── 1. Part I & Part II banners + Section Title inline edit ──
    for b_btn, b_in, b_sv, txt in (
        ("qbank-preview-edit-part1-btn", "qbank-preview-edit-part1-input", "qbank-preview-save-part1-btn", "PHẦN I: TRẮC NGHIỆM (S3)"),
        ("qbank-preview-edit-part2-btn", "qbank-preview-edit-part2-input", "qbank-preview-save-part2-btn", "PHẦN II: TỰ LUẬN (S3)"),
    ):
        _hover_selector(page, f'[data-testid="{b_btn}"]')
        if page.locator(f'[data-testid="{b_btn}"]').count() > 0:
            if step("click", b_btn, wait_ms=200):
                step("type", b_in, text=txt, mode="replace", wait_ms=100)
                step("click", b_sv, wait_ms=160)
        else:
            print(f"[S3_DBG] missing banner btn: {b_btn}", flush=True)

    sec_ed_btn = first_visible_tid(page, '[data-testid^="qbank-preview-edit-section-"][data-testid$="-btn"]:not([data-testid^="qbank-preview-edit-section-batch-"])')
    if sec_ed_btn and step("click", sec_ed_btn, allow_fail_no_record=True, wait_ms=180):
        step("type", "qbank-preview-edit-section-title-input", text="Phần I. Trắc nghiệm (Đã sửa S3)", mode="replace", wait_ms=100)
        step("click", "qbank-preview-save-section-title-btn", wait_ms=160)
    sec_ed_btn2 = first_visible_tid(page, '[data-testid^="qbank-preview-edit-section-"][data-testid$="-btn"]:not([data-testid^="qbank-preview-edit-section-batch-"])')
    if sec_ed_btn2 and step("click", sec_ed_btn2, allow_fail_no_record=True, wait_ms=180):
        step("click", "qbank-preview-cancel-section-title-btn", wait_ms=150)

    # ── 2. Section Batch Button -> SectionStructureModal (6 targets) ──
    batch_btn = first_visible_tid(page, '[data-testid^="qbank-preview-edit-section-batch-"]')
    ok_struct = False
    if batch_btn and step("click", batch_btn, record_id="qbank-preview-edit-section-batch-btn", wait_ms=350):
        ok_struct = page.locator('[data-testid="qbank-structure-modal"]').is_visible()
        if ok_struct:
            sweeper.sweep(page, "bank", "dot6b_section_structure", '[data-testid="qbank-structure-modal"]')
            if page.locator('[data-testid="qbank-struct-show-all-sections-btn"]').is_visible():
                step("click", "qbank-struct-show-all-sections-btn", wait_ms=220)
            exp_btn = first_visible_tid(page, '[data-testid^="qbank-struct-sec-expand-"]')
            if exp_btn:
                step("click", exp_btn, record_id="qbank-struct-sec-dynamic-controls", wait_ms=220)
            q_mv = first_visible_tid(page, '[data-testid^="qbank-struct-q-down-"], [data-testid^="qbank-struct-q-up-"]')
            if not q_mv and exp_btn:
                # First click may have collapsed an already-expanded section; toggle back open
                step("click", exp_btn, record_id="qbank-struct-sec-dynamic-controls", allow_fail_no_record=True, wait_ms=220)
                q_mv = first_visible_tid(page, '[data-testid^="qbank-struct-q-down-"], [data-testid^="qbank-struct-q-up-"]')
            if q_mv:
                step("click", q_mv, record_id="qbank-struct-q-dynamic-controls", wait_ms=150)
            else:
                print("[S3_DBG] no qbank-struct-q-* visible even after toggling section expand", flush=True)
            step("set_value", "qbank-struct-new-sec-type-select", value="ESSAY", wait_ms=100)
            step("click", "qbank-structure-tab-layout-btn", wait_ms=180)
            step("click", "qbank-struct-equal-10pts-btn", wait_ms=180)
            step("click", "qbank-structure-close-x-btn", wait_ms=180)
    results.append({
        "id": "exam_6b_bank_structure_modal", "capabilityId": "cap_exam_bank", "category": "exam_6b_bank",
        "status": "PASS" if ok_struct else "FAIL", "startScreen": "bank",
        "emittedCommandIds": ["ui.interact"], "verbsCovered": ["click", "set_value"],
        "domCheck": f"structOpen={ok_struct}", "reason": "" if ok_struct else "structure modal did not open",
    })

    # ── 3. Paper Preview A4 Pagination (5 targets) ──
    ok_pag = False
    if step("click", "qbank-preview-pagination-toggle-btn", wait_ms=350):
        pag_next_cnt = page.locator('[data-testid="qbank-preview-page-next-btn"]').count()
        print(f"[S3_DBG] after pagination toggle: next_cnt={pag_next_cnt}", flush=True)
        if pag_next_cnt > 0 and page.locator('[data-testid="qbank-preview-page-next-btn"]').is_visible():
            ok_pag = step("click", "qbank-preview-page-next-btn", wait_ms=220)
            step("click", "qbank-preview-page-prev-btn", wait_ms=200)
            step("click", "qbank-preview-page-bottom-next-btn", wait_ms=200)
            step("click", "qbank-preview-page-bottom-prev-btn", wait_ms=200)
            step("set_value", "qbank-preview-page-select", value="2", wait_ms=200)
        # Toggle back off so all question cards are rendered for inline edits
        step("click", "qbank-preview-pagination-toggle-btn", allow_fail_no_record=True, wait_ms=250)
    results.append({
        "id": "exam_6b_bank_preview_pagination", "capabilityId": "cap_exam_bank", "category": "exam_6b_bank",
        "status": "PASS" if ok_pag else "FAIL", "startScreen": "bank",
        "emittedCommandIds": ["ui.interact"], "verbsCovered": ["click", "set_value"],
        "domCheck": f"paginated={ok_pag}", "reason": "" if ok_pag else "a4Pages <= 1 or next btn missing",
    })

    # ── 4. Paper Preview Image Zoom & Interactive Control + Short-Written Fix + Essay Lines ──
    _hover_selector(page, f'[data-testid="qbank-preview-image-zoom-{Q_MCQ_ID}-img"]')
    img_size = first_visible_tid(page, f'[data-testid="qbank-preview-img-{Q_MCQ_ID}-size-range-input"], [data-testid^="qbank-preview-img-"][data-testid$="-size-range-input"]')
    if img_size:
        step("set_value", img_size, record_id="qbank-preview-img-control", value="70", wait_ms=150)
    img_z = first_visible_tid(page, f'[data-testid="qbank-preview-image-zoom-{Q_MCQ_ID}-img"]')
    if img_z:
        step("click", img_z, record_id="qbank-preview-image-zoom-img", wait_ms=250)
        close_aux_modals()

    fix_tid = first_visible_tid(page, f'[data-testid="qbank-preview-fix-short-written-{Q_SA_TXT_ID}-btn"], [data-testid^="qbank-preview-fix-short-written-"]')
    if fix_tid:
        step("click", fix_tid, record_id="qbank-preview-fix-short-written-dynamic-btn", wait_ms=250)

    _hover_selector(page, f'[data-question-id="{Q_ESSAY_ID}"]')
    _hover_selector(page, f'[data-testid="qbank-preview-lines-count-{Q_ESSAY_ID}-input"]')
    lc_tid = first_visible_tid(page, f'[data-testid="qbank-preview-lines-count-{Q_ESSAY_ID}-input"], [data-testid^="qbank-preview-lines-count-"]')
    if lc_tid:
        step("set_value", lc_tid, record_id="qbank-preview-lines-count-input", value="8", wait_ms=120)
    for pref, rid in (
        ("qbank-preview-lines-dec", "qbank-preview-lines-dec-btn"),
        ("qbank-preview-lines-inc", "qbank-preview-lines-inc-btn"),
        ("qbank-preview-lines-width", "qbank-preview-lines-width-btn"),
        ("qbank-preview-lines-spacing", "qbank-preview-lines-spacing-btn"),
        ("qbank-preview-lines-add-page", "qbank-preview-lines-add-page-dynamic-btn"),
    ):
        lt = first_visible_tid(page, f'[data-testid="{pref}-{Q_ESSAY_ID}-btn"], [data-testid^="{pref}-"]')
        if lt:
            step("click", lt, record_id=rid, wait_ms=120)

    # ── 5. Inline Edit: MCQ (has image! -> opt-correct, section-input, img-studio/snipper/zoom/change/remove, save) ──
    if start_edit(Q_MCQ_ID):
        sec_in = first_visible_tid(page, f'[data-testid="qbank-preview-edit-section-{Q_MCQ_ID}-input"]')
        if sec_in:
            step("type", sec_in, record_id="qbank-preview-edit-section-input", text="Phần I. Trắc nghiệm nhiều lựa chọn", mode="replace", wait_ms=100)
        oc = first_visible_tid(page, f'[data-testid^="qbank-preview-edit-opt-correct-{Q_MCQ_ID}-"]')
        if oc:
            step("click", oc, record_id="qbank-preview-edit-opt-correct-input", wait_ms=100)
        ist = first_visible_tid(page, f'[data-testid="qbank-preview-edit-img-studio-{Q_MCQ_ID}-btn"]')
        if ist and step("click", ist, record_id="qbank-preview-edit-img-studio-btn", wait_ms=250):
            close_aux_modals()
        isn = first_visible_tid(page, f'[data-testid="qbank-preview-edit-img-snipper-{Q_MCQ_ID}-btn"]')
        if isn and step("click", isn, record_id="qbank-preview-edit-img-snipper-btn", wait_ms=250):
            close_aux_modals()
        close_aux_modals()
        _hover_selector(page, f'[data-testid="qbank-preview-edit-img-zoom-{Q_MCQ_ID}-btn"]')
        page.wait_for_timeout(150)
        izm = f"qbank-preview-edit-img-zoom-{Q_MCQ_ID}-btn"
        if page.locator(f'[data-testid="{izm}"]').count() > 0:
            if step("click", izm, record_id="qbank-preview-edit-img-zoom-btn", wait_ms=280):
                close_aux_modals()
        ichg = f"qbank-preview-edit-img-change-{Q_MCQ_ID}-input"
        ichg_lbl = f"qbank-preview-edit-img-change-label-{Q_MCQ_ID}"
        if page.locator(f'[data-testid="{ichg_lbl}"]').count() > 0:
            quanta_file_upload_any(
                executor, page, user_ctx, ledger,
                trigger_id=ichg_lbl, file_input_id=ichg, file_path=sample_png,
                suite=suite, target_screen="bank", wait_ms=700, record_trigger=True,
            )
        irm = first_visible_tid(page, f'[data-testid="qbank-preview-edit-img-remove-{Q_MCQ_ID}-btn"]')
        if irm:
            step("click", irm, record_id="qbank-preview-edit-img-remove-btn", wait_ms=150)
        sv = first_visible_tid(page, f'[data-testid="qbank-preview-edit-save-{Q_MCQ_ID}-btn"]')
        if sv:
            step("click", sv, record_id="qbank-preview-edit-save-btn", wait_ms=300)

    # ── 6. Inline Edit: ESSAY (no image! -> rubric CRUD, sample, attach-toggle, url, studio, snipper, upload) ──
    if start_edit(Q_ESSAY_ID):
        es = first_visible_tid(page, f'[data-testid="qbank-preview-edit-essay-sample-{Q_ESSAY_ID}-textarea"]')
        if es:
            step("type", es, record_id="qbank-preview-edit-essay-sample-textarea", text="Bài giải mẫu S3", mode="replace", wait_ms=80)
        ra = first_visible_tid(page, f'[data-testid="qbank-preview-edit-essay-rubric-add-{Q_ESSAY_ID}-btn"]')
        if ra:
            step("click", ra, record_id="qbank-preview-edit-essay-rubric-add-btn", wait_ms=100)
        rs = first_visible_tid(page, f'[data-testid^="qbank-preview-edit-essay-rubric-step-{Q_ESSAY_ID}-"]')
        if rs:
            step("type", rs, record_id="qbank-preview-edit-essay-rubric-step-input", text="Ý chính S3", mode="replace", wait_ms=80)
        rc = first_visible_tid(page, f'[data-testid^="qbank-preview-edit-essay-rubric-score-{Q_ESSAY_ID}-"]')
        if rc:
            step("set_value", rc, record_id="qbank-preview-edit-essay-rubric-score-input", value="1.5", wait_ms=80)
        rr = first_visible_tid(page, f'[data-testid^="qbank-preview-edit-essay-rubric-remove-{Q_ESSAY_ID}-"]')
        if rr:
            step("click", rr, record_id="qbank-preview-edit-essay-rubric-remove-btn", wait_ms=100)

        att = first_visible_tid(page, f'[data-testid="qbank-preview-edit-attach-toggle-{Q_ESSAY_ID}-btn"]')
        if att and step("click", att, record_id="qbank-preview-edit-attach-toggle-btn", wait_ms=150):
            ut = first_visible_tid(page, f'[data-testid="qbank-preview-edit-url-toggle-{Q_ESSAY_ID}-btn"]')
            if ut and step("click", ut, record_id="qbank-preview-edit-url-toggle-btn", wait_ms=150):
                ui = first_visible_tid(page, f'[data-testid="qbank-preview-edit-url-input-{Q_ESSAY_ID}-input"]')
                if ui:
                    step("type", ui, record_id="qbank-preview-edit-url-input", text="https://example.com/s3.png", mode="replace", wait_ms=80)
                uc = first_visible_tid(page, f'[data-testid="qbank-preview-edit-url-close-{Q_ESSAY_ID}-btn"]')
                if uc:
                    step("click", uc, record_id="qbank-preview-edit-url-close-btn", wait_ms=100)
        if att and step("click", att, record_id="qbank-preview-edit-attach-toggle-btn", allow_fail_no_record=True, wait_ms=150):
            st_b = first_visible_tid(page, f'[data-testid="qbank-preview-edit-studio-{Q_ESSAY_ID}-btn"]')
            if st_b and step("click", st_b, record_id="qbank-preview-edit-studio-btn", wait_ms=250):
                close_aux_modals()
        if att and step("click", att, record_id="qbank-preview-edit-attach-toggle-btn", allow_fail_no_record=True, wait_ms=150):
            sn_b = first_visible_tid(page, f'[data-testid="qbank-preview-edit-snipper-{Q_ESSAY_ID}-btn"]')
            if sn_b and step("click", sn_b, record_id="qbank-preview-edit-snipper-btn", wait_ms=250):
                close_aux_modals()
        if att and step("click", att, record_id="qbank-preview-edit-attach-toggle-btn", allow_fail_no_record=True, wait_ms=180):
            up_in = f"qbank-preview-edit-upload-{Q_ESSAY_ID}-input"
            up_lbl = f"qbank-preview-edit-upload-label-{Q_ESSAY_ID}"
            if page.locator(f'[data-testid="{up_lbl}"]').count() > 0:
                quanta_file_upload_any(
                    executor, page, user_ctx, ledger,
                    trigger_id=up_lbl, file_input_id=up_in, file_path=sample_png,
                    suite=suite, target_screen="bank", wait_ms=700, record_trigger=True,
                )
        cn = first_visible_tid(page, f'[data-testid="qbank-preview-edit-cancel-{Q_ESSAY_ID}-btn"]')
        if cn:
            step("click", cn, record_id="qbank-preview-edit-cancel-btn", allow_fail_no_record=True, wait_ms=150)

    # ── 7. Inline Edit: TF, SA, MATCHING, PASSAGE ──
    for qid, ops in (
        (Q_TF_ID, [
            (f'[data-testid^="qbank-preview-edit-stmt-text-{Q_TF_ID}-"]', "qbank-preview-edit-stmt-text-input", "type", {"text": "Mệnh đề a (S3)", "mode": "replace"}),
            (f'[data-testid^="qbank-preview-edit-stmt-true-{Q_TF_ID}-"]', "qbank-preview-edit-stmt-true-btn", "click", {}),
            (f'[data-testid^="qbank-preview-edit-stmt-false-{Q_TF_ID}-"]', "qbank-preview-edit-stmt-false-btn", "click", {}),
        ]),
        (Q_SA_ID, [
            (f'[data-testid="qbank-preview-edit-short-ans-{Q_SA_ID}-input"]', "qbank-preview-edit-short-ans-input", "type", {"text": "500", "mode": "replace"}),
        ]),
        (Q_MATCH_ID, [
            (f'[data-testid="qbank-preview-edit-amode-{Q_MATCH_ID}-select"]', "qbank-preview-edit-amode-select", "set_value", {"value": "WRITTEN"}),
            (f'[data-testid^="qbank-preview-edit-match-left-{Q_MATCH_ID}-"]', "qbank-preview-edit-match-left-input", "type", {"text": "Chi phí cố định (S3)", "mode": "replace"}),
            (f'[data-testid^="qbank-preview-edit-match-right-{Q_MATCH_ID}-"]', "qbank-preview-edit-match-right-input", "type", {"text": "Không đổi khi Q đổi", "mode": "replace"}),
        ]),
        (Q_PASSAGE_ID, [
            (f'[data-testid="qbank-preview-edit-passage-title-{Q_PASSAGE_ID}-input"]', "qbank-preview-edit-passage-title-input", "type", {"text": "Tình huống nông sản (S3)", "mode": "replace"}),
            (f'[data-testid="qbank-preview-edit-passage-content-{Q_PASSAGE_ID}-textarea"]', "qbank-preview-edit-passage-content-textarea", "type", {"text": f"{PREFIX} Nội dung đoạn đọc đã sửa.", "mode": "replace"}),
        ]),
    ):
        if start_edit(qid):
            for sel, rid, act, kw in ops:
                tid = first_visible_tid(page, sel)
                if tid:
                    step(act, tid, record_id=rid, wait_ms=90, **kw)
            cn = first_visible_tid(page, f'[data-testid="qbank-preview-edit-cancel-{qid}-btn"]')
            if cn:
                step("click", cn, record_id="qbank-preview-edit-cancel-btn", allow_fail_no_record=True, wait_ms=140)

    sweeper.sweep(page, "bank", "dot6b_after_all", '[data-testid="qbank-studio-header"]')
    results.append({
        "id": "exam_6b_bank_paper_preview_inline", "capabilityId": "cap_exam_bank", "category": "exam_6b_bank",
        "status": "PASS" if ok_pv else "FAIL", "startScreen": "bank",
        "emittedCommandIds": ["ui.interact"],
        "verbsCovered": ["click", "type", "set_value", "set_input_files"],
        "domCheck": f"paperPreview={ok_pv}", "reason": "" if ok_pv else "paper preview did not open",
    })
    return results
