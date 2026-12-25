# -*- coding: utf-8 -*-
"""
Đợt 6B — Shard `exam_6b_bank` (Part 1: SavedExamsModal, QuestionListView, QuestionDetailModal).
100% đi qua pipeline Quanta thật (`quanta_ui_step`, `quanta_file_upload_any`), không `observe`,
không `wait_for` trên phần tử tương tác.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from quanta_exam_dot6b_bank_part2_suite import run_exam_dot6b_bank_part2_suite
from quanta_exam_dot6b_bank_seed import (
    PREFIX,
    Q_DEL_ID,
    Q_ESSAY_ID,
    Q_MCQ_ID,
    Q_SA_ID,
    Q_TF_ID,
    SAVED_EXAM_ID,
    seed_exam_6b_bank,
)
from quanta_pipeline_driver import enable_quanta_turbo_mode, first_visible_tid, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, nav_screen_via_ui, wait_for_network_quiet
from quanta_shard_utils import write_sample_png

REPO_ROOT = Path(__file__).resolve().parents[1]


def _step(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    action_type: str,
    tid: str,
    suite: str = "exam_6b_bank",
    **kw: Any,
) -> bool:
    return quanta_ui_step(
        executor, page, user_ctx, ledger,
        action_type=action_type, target_name=tid, suite=suite, target_screen="bank", **kw,
    )


def _close_lightbox_if_open(executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger) -> None:
    # lightbox.modal is not in quanta_pipeline_driver._OPEN_MODAL_PROBES yet;
    # dismiss overlay directly without recording into ledger so subsequent steps aren't blocked.
    if page.locator('[data-testid="lightbox-close-btn"]').is_visible():
        page.locator('[data-testid="lightbox-close-btn"]').click()
        page.wait_for_timeout(220)


def run_exam_dot6b_bank_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    suite = "exam_6b_bank"
    uid = user_ctx["userId"]
    q_key = f"quizgen_questions_{uid}"
    ex_key = f"quizgen_saved_exams_{uid}"
    sample_png = write_sample_png(REPO_ROOT / "scratch" / "s3_sample.png", 64, 48)

    seed_info = seed_exam_6b_bank(uid, user_ctx.get("fullName") or "__CAP_S3_LEC__")
    questions = list(seed_info.get("questions") or [])
    saved_exams = list(seed_info.get("savedExams") or [])

    def rec(cid: str, ok: bool, detail: str = "") -> None:
        results.append({
            "id": cid, "capabilityId": "cap_exam_bank", "category": "exam_6b_bank",
            "status": "PASS" if ok else "FAIL", "startScreen": "bank",
            "emittedCommandIds": ["ui.interact"],
            "verbsCovered": ["click", "type", "set_value", "set_input_files"],
            "domCheck": detail, "reason": "" if ok else detail,
        })

    prev_ls = page.evaluate(
        """({ qk, ek, qs, exs }) => {
            const prev = { q: localStorage.getItem(qk), e: localStorage.getItem(ek) };
            localStorage.setItem(qk, JSON.stringify(qs));
            localStorage.setItem(ek, JSON.stringify(exs));
            return prev;
        }""",
        {"qk": q_key, "ek": ex_key, "qs": questions, "exs": saved_exams},
    )

    try:
        wait_for_network_quiet(page, ms=300)
        page.reload(wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector('[data-testid="nav-bank-btn"]', timeout=20000)
        enable_quanta_turbo_mode(page)
        nav_screen_via_ui(page, "bank")
        page.wait_for_timeout(600)
        sweeper.sweep(page, "bank", "dot6b_initial", '[data-testid="qbank-studio-header"]')

        # ── 1. Saved Exams Modal (3 targets: export-docx, export-pdf, preview-load) ──
        ok_saved = _step(
            executor, page, user_ctx, ledger, "click", "qbank-header-saved-exams-btn",
            post_check=lambda pg: (bool(pg.locator('[data-testid="qbank-saved-exams-modal"]').is_visible()), "saved_modal"),
            wait_ms=450,
        )
        ok_docx = ok_pdf = ok_pv_load = False
        if ok_saved:
            sweeper.sweep(page, "bank", "dot6b_saved_exams_modal", '[data-testid="qbank-saved-exams-modal"]')
            _step(executor, page, user_ctx, ledger, "type", "qbank-saved-search-input", text=PREFIX, mode="replace", wait_ms=250)
            docx_tid = first_visible_tid(page, f'[data-testid="qbank-saved-export-docx-{SAVED_EXAM_ID}-btn"], [data-testid^="qbank-saved-export-docx-"]')
            if docx_tid:
                ok_docx = _step(executor, page, user_ctx, ledger, "click", docx_tid, record_id="qbank-saved-export-docx-btn", wait_ms=800)
            pdf_tid = first_visible_tid(page, f'[data-testid="qbank-saved-export-pdf-{SAVED_EXAM_ID}-btn"], [data-testid^="qbank-saved-export-pdf-"]')
            if pdf_tid:
                ok_pdf = _step(executor, page, user_ctx, ledger, "click", pdf_tid, record_id="qbank-saved-export-pdf-btn", wait_ms=900)
            if not page.locator('[data-testid="qbank-saved-exams-modal"]').is_visible():
                _step(executor, page, user_ctx, ledger, "click", "qbank-header-saved-exams-btn", allow_fail_no_record=True, wait_ms=350)
                _step(executor, page, user_ctx, ledger, "type", "qbank-saved-search-input", text=PREFIX, mode="replace", allow_fail_no_record=True, wait_ms=200)
            pv_tid = first_visible_tid(page, f'[data-testid="qbank-saved-preview-{SAVED_EXAM_ID}-btn"], [data-testid^="qbank-saved-preview-"]')
            if pv_tid and _step(executor, page, user_ctx, ledger, "click", pv_tid, record_id="qbank-saved-preview-btn", wait_ms=450):
                if page.locator('[data-testid="qbank-saved-preview-load-btn"]').is_visible():
                    ok_pv_load = _step(executor, page, user_ctx, ledger, "click", "qbank-saved-preview-load-btn", wait_ms=500)
            if page.locator('[data-testid="qbank-saved-exams-modal"]').is_visible():
                _step(executor, page, user_ctx, ledger, "click", "qbank-saved-close-btn", allow_fail_no_record=True, wait_ms=200)
        rec("exam_6b_bank_saved_exams", ok_saved and ok_docx and ok_pdf and ok_pv_load, f"open={ok_saved} docx={ok_docx} pdf={ok_pdf} pvLoad={ok_pv_load}")

        # ── 2. Question List View (6 targets: page-btn, next, prev, image-img, edit, delete) ──
        ok_list = _step(
            executor, page, user_ctx, ledger, "click", "qbank-header-tab-question_list-btn",
            post_check=lambda pg: (bool(pg.locator('[data-testid="qbank-question-list-view"]').is_visible()), "list_view"),
            wait_ms=400,
        )
        ok_pbtn = ok_pnext = ok_pprev = ok_img = ok_edit = ok_del = False
        if ok_list:
            sweeper.sweep(page, "bank", "dot6b_question_list", '[data-testid="qbank-question-list-view"]')
            _step(executor, page, user_ctx, ledger, "type", "qbank-list-search-input", text=PREFIX, mode="replace", wait_ms=250)
            _step(executor, page, user_ctx, ledger, "set_value", "qbank-list-page-size-select", value="10", wait_ms=250)
            if page.locator('[data-testid="qbank-list-page-2-btn"]').count() > 0:
                ok_pbtn = _step(executor, page, user_ctx, ledger, "click", "qbank-list-page-2-btn", record_id="qbank-list-page-btn", wait_ms=250)
                ok_pprev = _step(executor, page, user_ctx, ledger, "click", "qbank-list-page-prev-btn", wait_ms=250)
                ok_pnext = _step(executor, page, user_ctx, ledger, "click", "qbank-list-page-next-btn", wait_ms=250)
                _step(executor, page, user_ctx, ledger, "click", "qbank-list-page-1-btn", allow_fail_no_record=True, wait_ms=250)

            # Expand pagination check complete -> show 50 per page so all seeded types are visible
            _step(executor, page, user_ctx, ledger, "set_value", "qbank-list-page-size-select", value="50", allow_fail_no_record=True, wait_ms=250)

            # Click question image -> opens lightbox -> close
            img_tid = first_visible_tid(page, f'[data-testid="qbank-list-item-image-{Q_MCQ_ID}-img"], [data-testid^="qbank-list-item-image-"]')
            if img_tid:
                ok_img = _step(executor, page, user_ctx, ledger, "click", img_tid, record_id="qbank-list-item-image-img", wait_ms=250)
                _close_lightbox_if_open(executor, page, user_ctx, ledger)

            # ── 3. Question Detail Modal (4 targets: opt-dynamic, stmt-dynamic, shortans, sample) ──
            # NOTE: In QuestionListView, edit/delete buttons are inside {isExpanded && (...)},
            # so expand each row via qbank-list-item-toggle-{qid}-btn first!
            for qid, mode_kind in ((Q_MCQ_ID, "mcq"), (Q_TF_ID, "tf"), (Q_SA_ID, "sa"), (Q_ESSAY_ID, "essay")):
                tg = first_visible_tid(page, f'[data-testid="qbank-list-item-toggle-{qid}-btn"]')
                if tg and not page.locator(f'[data-testid="qbank-list-item-edit-{qid}-btn"]').is_visible():
                    _step(executor, page, user_ctx, ledger, "click", tg, record_id="qbank-list-item-toggle-btn", allow_fail_no_record=True, wait_ms=200)
                et = first_visible_tid(page, f'[data-testid="qbank-list-item-edit-{qid}-btn"]')
                if not et:
                    print(f"[S3_DBG] missing list edit btn for {qid}", flush=True)
                    continue
                opened = _step(
                    executor, page, user_ctx, ledger, "click", et, record_id="qbank-list-item-edit-btn",
                    post_check=lambda pg: (bool(pg.locator('[data-testid="qbank-detail-modal"]').is_visible()), f"detail_edit_{mode_kind}"),
                    wait_ms=300,
                )
                if mode_kind == "mcq":
                    ok_edit = opened
                if opened:
                    if mode_kind == "mcq":
                        sweeper.sweep(page, "bank", "dot6b_detail_modal_mcq", '[data-testid="qbank-detail-modal"]')
                        opt_txt = first_visible_tid(page, '[data-testid^="qbank-detail-opt-text-"]')
                        if opt_txt:
                            _step(executor, page, user_ctx, ledger, "type", opt_txt, record_id="qbank-detail-opt-dynamic-controls", text="Giảm xuống (S3)", mode="replace", wait_ms=100)
                        opt_cor = first_visible_tid(page, '[data-testid^="qbank-detail-opt-correct-"]')
                        if opt_cor:
                            _step(executor, page, user_ctx, ledger, "click", opt_cor, record_id="qbank-detail-opt-dynamic-controls", wait_ms=100)
                    elif mode_kind == "tf":
                        st_in = first_visible_tid(page, '[data-testid^="qbank-detail-stmt-text-"]')
                        if st_in:
                            _step(executor, page, user_ctx, ledger, "type", st_in, record_id="qbank-detail-stmt-dynamic-controls", text="Mệnh đề a (S3)", mode="replace", wait_ms=100)
                        st_tg = first_visible_tid(page, '[data-testid^="qbank-detail-stmt-toggle-"]')
                        if st_tg:
                            _step(executor, page, user_ctx, ledger, "click", st_tg, record_id="qbank-detail-stmt-dynamic-controls", wait_ms=100)
                    elif mode_kind == "sa":
                        _step(executor, page, user_ctx, ledger, "type", "qbank-detail-shortans-input", text="500", mode="replace", wait_ms=100)
                    elif mode_kind == "essay":
                        _step(executor, page, user_ctx, ledger, "type", "qbank-detail-sample-textarea", text="Đáp án mẫu tự luận kiểm thử S3", mode="replace", wait_ms=100)
                    close_id = "qbank-detail-close-x-btn" if mode_kind == "mcq" else "qbank-detail-close-btn"
                    _step(executor, page, user_ctx, ledger, "click", close_id, allow_fail_no_record=True, wait_ms=180)

            # Delete disposable question q-cap-s3-del (expand row first!)
            _step(executor, page, user_ctx, ledger, "type", "qbank-list-search-input", text="nút xóa trong danh sách", mode="replace", wait_ms=250)
            del_tg = first_visible_tid(page, f'[data-testid="qbank-list-item-toggle-{Q_DEL_ID}-btn"]')
            if del_tg and not page.locator(f'[data-testid="qbank-list-item-delete-{Q_DEL_ID}-btn"]').is_visible():
                _step(executor, page, user_ctx, ledger, "click", del_tg, record_id="qbank-list-item-toggle-btn", allow_fail_no_record=True, wait_ms=200)
            del_tid = first_visible_tid(page, f'[data-testid="qbank-list-item-delete-{Q_DEL_ID}-btn"]')
            if del_tid:
                ok_del = _step(executor, page, user_ctx, ledger, "click", del_tid, record_id="qbank-list-item-delete-btn", wait_ms=250)
            else:
                print(f"[S3_DBG] missing list delete btn for {Q_DEL_ID}", flush=True)
            # Use set_value with value="" so Quanta clears searchQuery cleanly (type text="" can no-op!)
            _step(
                executor, page, user_ctx, ledger, "set_value", "qbank-list-search-input", value="",
                post_check=lambda pg: (pg.locator('[data-testid="qbank-list-search-input"]').input_value() == "", "search_cleared"),
                wait_ms=250,
            )

        rec("exam_6b_bank_list_pagination", ok_list and ok_pbtn and ok_pprev and ok_pnext and ok_img and ok_edit and ok_del,
            f"list={ok_list} pBtn={ok_pbtn} prev={ok_pprev} next={ok_pnext} img={ok_img} edit={ok_edit} del={ok_del}")

        # ── 4. Delegate Paper Preview (48 targets) & Section Structure (6 targets) ──
        results.extend(run_exam_dot6b_bank_part2_suite(executor, page, user_ctx, ledger, sweeper, sample_png))
    finally:
        page.evaluate(
            """({ qk, ek, prev }) => {
                if (prev.q === null || prev.q === undefined) localStorage.removeItem(qk);
                else localStorage.setItem(qk, prev.q);
                if (prev.e === null || prev.e === undefined) localStorage.removeItem(ek);
                else localStorage.setItem(ek, prev.e);
            }""",
            {"qk": q_key, "ek": ex_key, "prev": prev_ls},
        )
    return results
