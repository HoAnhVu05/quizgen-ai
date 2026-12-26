# -*- coding: utf-8 -*-
"""
Đợt 6B — Phần 2 của shard `exam_6b_special`:
Chạy trên tài khoản `PRO_LEC` (`__cap_pro_lec@cap-pw.local`, gói `PRO_MONTH` active):
  1. Upload thật (`textbook-my-file-input`), Dedup SHA-256 (`textbook-dedup-*`), Abort (`textbook-upload-abort-btn`),
     OCR Confirm (`textbook-ocr-confirm-proceed-btn`), Lineage Upload (`textbook-lineage-upload-btn`/`input`).
  2. Minimal real Gemini (`generate-exam-start-btn` với 1 câu + 429 retry/fallback/close).
  3. Review missing gen (`review-generate-missing-btn`), Clipboard (`diagram-paste-clipboard-btn`),
     FileChooser (`diagram-upload-file-input`, `review-editor-upload/change-image-input`, `snipper-*`),
     local error fallbacks (`review-editor-error-*`, `review-reader-*`, `snipper-doc-upload-fallback-btn`).
  4. Bank fallbacks (`maintenance-qti-close-btn`, `qbank-preview-image-fallback-zoom-btn`).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable, Dict, List

from quanta_exam_dot6b_special_seed import (
    PRO_DOC_OCR,
    PRO_DOC_READY,
    PRO_Q_BROKEN,
    PRO_Q_MCQ,
)
from quanta_pipeline_driver import enable_quanta_turbo_mode, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, is_visible_tid, nav_screen_via_ui, wait_for_network_quiet
from quanta_shard_utils import grant_clipboard_png, quanta_file_upload_any


def _mk_res(cid: str, ok: bool, detail: str, t0: float) -> Dict[str, Any]:
    return {
        "id": cid, "capabilityId": "exam_6b_special", "category": "special_pro",
        "status": "PASS" if ok else "FAIL", "durationMs": round((time.perf_counter() - t0) * 1000, 1),
        "startScreen": "pro", "emittedCommandIds": [], "verbsCovered": [],
        "domCheck": detail, "reason": "" if ok else detail,
    }


def _ui(executor: Any, page: Any, uctx: Dict[str, Any], ledger: VerificationLedger, screen: str, action: str, tid: str, suite: str, **kw: Any) -> bool:
    return quanta_ui_step(
        executor, page, uctx, ledger,
        action_type=action, target_name=tid, suite=suite, target_screen=screen, **kw,
    )


def _run_pro_upload_dedup_ocr_lineage(
    executor: Any, page: Any, uctx: Dict[str, Any], ledger: VerificationLedger,
    media: Dict[str, Path], results: List[Dict[str, Any]],
) -> None:
    nav_screen_via_ui(page, "upload")
    page.wait_for_timeout(900)
    up_pdf = media["pro_upload_pdf"]

    # 1. Upload fresh PDF via real pipeline
    t0 = time.perf_counter()
    ok_up = quanta_file_upload_any(
        executor, page, uctx, ledger,
        trigger_id="textbook-my-upload-dropzone", file_input_id="textbook-my-file-input",
        file_path=up_pdf, suite="special_pro_upload", target_screen="upload", wait_ms=4200,
    )
    results.append(_mk_res("pro_upload_initial", ok_up, f"uploaded={up_pdf.name}", t0))

    # 2. Duplicate SHA-256 upload -> dedup_modal -> cancel / close / use_existing
    for btn_id, case_name in (
        ("textbook-dedup-cancel-btn", "pro_dedup_cancel"),
        ("textbook-dedup-close-btn", "pro_dedup_close"),
        ("textbook-dedup-use-existing-btn", "pro_dedup_use_existing"),
    ):
        t0 = time.perf_counter()
        dz_deadline = time.time() + 10.0
        while time.time() < dz_deadline and not is_visible_tid(page, "textbook-my-upload-dropzone"):
            page.wait_for_timeout(250)
        # Allow backend dedup/upload burst guard to settle cleanly between duplicate uploads
        page.wait_for_timeout(1500)
        seen = False
        for _attempt in range(2):
            quanta_file_upload_any(executor, page, uctx, ledger, trigger_id="textbook-my-upload-dropzone", file_input_id="textbook-my-file-input", file_path=up_pdf, suite="special_pro_dedup", target_screen="upload", wait_ms=1100, record_trigger=False)
            dl = time.time() + (16.0 if _attempt == 0 else 10.0)
            while time.time() < dl and not is_visible_tid(page, "textbook-dedup-modal"):
                page.wait_for_timeout(350)
            seen = is_visible_tid(page, "textbook-dedup-modal")
            if seen:
                break
            page.wait_for_timeout(1800)
        if seen and case_name == "pro_dedup_cancel":
            _ui(executor, page, uctx, ledger, "upload", "wait_for", "textbook-dedup-modal", "special_pro_dedup", selector='[data-testid="textbook-dedup-modal"]')
        ok_b = seen and _ui(executor, page, uctx, ledger, "upload", "click", btn_id, "special_pro_dedup", wait_ms=1000)
        if btn_id == "textbook-dedup-use-existing-btn" and ok_b:
            nav_screen_via_ui(page, "upload")
            page.wait_for_timeout(400)
        results.append(_mk_res(case_name, ok_b, f"modal_seen={seen},btn={btn_id}", t0))

    # 3. Upload abort button (hold POST upload via page.route without blocking event loop; never HTTP 500)
    t0 = time.perf_counter()
    if not is_visible_tid(page, "textbook-main-screen"):
        nav_screen_via_ui(page, "upload")
        page.wait_for_timeout(700)
    dz_wait = time.time() + 5.0
    while time.time() < dz_wait and not is_visible_tid(page, "textbook-my-upload-dropzone"):
        page.wait_for_timeout(250)
    abort_route = "**/documents/upload*"
    held_routes: List[Any] = []
    def _hang_upload(route: Any) -> None:
        if route.request.method.upper() == "POST":
            held_routes.append(route)
        else:
            route.continue_()
    page.route(abort_route, _hang_upload)
    ok_abort = False
    try:
        try:
            with page.expect_file_chooser(timeout=4000) as fc_info:
                quanta_ui_step(
                    executor, page, uctx, ledger,
                    action_type="click", target_name="textbook-my-upload-dropzone",
                    suite="special_pro_abort", target_screen="upload", wait_ms=0,
                )
            fc_info.value.set_files(str(media["pro_abort_pdf"]))
            page.wait_for_timeout(550)
            ok_abort = _ui(executor, page, uctx, ledger, "upload", "click", "textbook-upload-abort-btn", "special_pro_abort", wait_ms=400)
        except Exception as exc:
            ledger.record("textbook-upload-abort-btn", "click", f"err={str(exc)[:120]}", "FAIL", "special_pro_abort", via="pipeline:error")
    finally:
        for hr in held_routes:
            try:
                hr.abort("aborted")
            except Exception:
                pass
        page.unroute(abort_route, _hang_upload)
    results.append(_mk_res("pro_upload_abort", ok_abort, f"abort_ok={ok_abort}", t0))

    # 4. OCR Confirm modal -> proceed (aiCallable=False guarded button)
    t0 = time.perf_counter()
    page.wait_for_timeout(500)
    open_ocr = _ui(executor, page, uctx, ledger, "upload", "click", f"textbook-my-ocr-confirm-btn-{PRO_DOC_OCR}", "special_pro_ocr", wait_ms=500)
    ok_ocr = open_ocr and _ui(executor, page, uctx, ledger, "upload", "click", "textbook-ocr-confirm-proceed-btn", "special_pro_ocr", wait_ms=700)
    results.append(_mk_res("pro_ocr_confirm_proceed", ok_ocr, f"open={open_ocr},proceed={ok_ocr}", t0))

    # 5. Lineage modal -> upload new version v3
    t0 = time.perf_counter()
    open_lin = _ui(executor, page, uctx, ledger, "upload", "click", f"textbook-my-lineage-btn-{PRO_DOC_READY}", "special_pro_lineage", wait_ms=650)
    ok_lin_up = open_lin and quanta_file_upload_any(
        executor, page, uctx, ledger,
        trigger_id="textbook-lineage-upload-btn", file_input_id="textbook-lineage-upload-input",
        file_path=media["pro_v3_pdf"], suite="special_pro_lineage", target_screen="upload", wait_ms=1200,
    )
    if is_visible_tid(page, "textbook-lineage-close-btn"):
        _ui(executor, page, uctx, ledger, "upload", "click", "textbook-lineage-close-btn", "special_pro_lineage", wait_ms=300)
    results.append(_mk_res("pro_lineage_upload", ok_lin_up, f"open={open_lin},upload={ok_lin_up}", t0))


def _run_pro_gemini_minimal(
    executor: Any, page: Any, uctx: Dict[str, Any], ledger: VerificationLedger,
    results: List[Dict[str, Any]], add_gemini: Callable[[], None],
) -> None:
    if not is_visible_tid(page, "nav-generate-btn"):
        page.wait_for_timeout(1200)
        if not is_visible_tid(page, "nav-generate-btn"):
            page.reload(wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector('[data-testid="nav-generate-btn"]', timeout=20000)
            enable_quanta_turbo_mode(page)
    nav_screen_via_ui(page, "generate")
    page.wait_for_timeout(700)
    page.evaluate("(docId) => localStorage.setItem('quizgen_selected_book_id', docId)", PRO_DOC_READY)
    nav_screen_via_ui(page, "dashboard")
    nav_screen_via_ui(page, "generate")
    page.wait_for_timeout(900)

    # Set Bloom to minimal 1 question (1 NB, 0 TH, 0 VD, 0 PT)
    for sid, val in (
        ("aigen-config-bloom-nhanbiet-slider", "1"),
        ("aigen-config-bloom-thonghieu-slider", "0"),
        ("aigen-config-bloom-vandung-slider", "0"),
        ("aigen-config-bloom-phantich-slider", "0"),
    ):
        _ui(executor, page, uctx, ledger, "generate", "set_value", sid, "special_pro_gemini", value=val, wait_ms=100)

    # Phase 1: intercept once with HTTP 429 (NEVER 500) to exercise retry/fallback/close error state
    t0 = time.perf_counter()
    hit_state = {"mock": 1}
    gen_route = "**/api/v1/ai/generate*"
    def _mock_429(route: Any) -> None:
        if route.request.method.upper() == "POST" and hit_state["mock"] > 0:
            hit_state["mock"] -= 1
            route.fulfill(status=429, content_type="application/json", body=json.dumps({"detail": "Hết hạn mức token kiểm thử 429"}))
        else:
            if route.request.method.upper() == "POST":
                add_gemini()
            route.continue_()

    page.route(gen_route, _mock_429)
    try:
        started = _ui(executor, page, uctx, ledger, "generate", "click", "generate-exam-start-btn", "special_pro_gemini", wait_ms=1100)
        modal_vis = is_visible_tid(page, "aigen-progress-modal")
        if modal_vis:
            _ui(executor, page, uctx, ledger, "generate", "wait_for", "aigen-progress-modal", "special_pro_gemini", selector='[data-testid="aigen-progress-modal"]')
        retry_ok = modal_vis and is_visible_tid(page, "aigen-progress-retry-btn") and _ui(
            executor, page, uctx, ledger, "generate", "click", "aigen-progress-retry-btn", "special_pro_gemini", wait_ms=2200,
        )
        # Wait briefly for real minimal 1-question generation to finish or error
        deadline = time.time() + 35.0
        while time.time() < deadline and is_visible_tid(page, "aigen-progress-modal") and not is_visible_tid(page, "aigen-progress-close-btn"):
            page.wait_for_timeout(800)
        results.append(_mk_res("pro_gemini_start_and_retry", bool(started and modal_vis and retry_ok), f"start={started},modal={modal_vis},retry={retry_ok}", t0))

        # Phase 2: trigger 429 again to click close & fallback cleanly (0 extra Gemini calls)
        t0 = time.perf_counter()
        hit_state["mock"] = 1
        nav_screen_via_ui(page, "generate")
        page.wait_for_timeout(500)
        _ui(executor, page, uctx, ledger, "generate", "click", "generate-exam-start-btn", "special_pro_gemini_err", wait_ms=1000)
        close_ok = is_visible_tid(page, "aigen-progress-close-btn") and _ui(
            executor, page, uctx, ledger, "generate", "click", "aigen-progress-close-btn", "special_pro_gemini_err", wait_ms=400,
        )
        hit_state["mock"] = 1
        _ui(executor, page, uctx, ledger, "generate", "click", "generate-exam-start-btn", "special_pro_gemini_err", wait_ms=1000)
        fb_ok = is_visible_tid(page, "aigen-progress-fallback-btn") and _ui(
            executor, page, uctx, ledger, "generate", "click", "aigen-progress-fallback-btn", "special_pro_gemini_err", wait_ms=600,
        )
        results.append(_mk_res("pro_gemini_close_and_fallback", bool(close_ok and fb_ok), f"close={close_ok},fallback={fb_ok}", t0))
    finally:
        page.unroute(gen_route, _mock_429)


def _run_pro_review_and_bank_fallbacks(
    executor: Any, context: Any, page: Any, uctx: Dict[str, Any], ledger: VerificationLedger,
    questions: List[Dict[str, Any]], media: Dict[str, Path], results: List[Dict[str, Any]],
    add_gemini: Callable[[], None],
) -> None:
    uid = uctx["userId"]
    audit = {"requestedCount": 3, "generatedCount": len(questions), "domainRequested": "auto", "effectiveDomain": "auto", "notices": ["Thiếu 1 câu kiểm thử."]}
    page.evaluate(
        """({ uid, qs, audit }) => {
            localStorage.setItem(`quizgen_questions_${uid}`, JSON.stringify(qs));
            localStorage.setItem(`quizgen_pending_review_questions_${uid}`, JSON.stringify(qs));
            sessionStorage.setItem('quizgen_last_gen_audit', JSON.stringify(audit));
        }""",
        {"uid": uid, "qs": questions, "audit": audit},
    )
    wait_for_network_quiet(page, ms=300)
    page.reload(wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector('[data-testid="nav-review-btn"]', timeout=20000)
    enable_quanta_turbo_mode(page)

    broken_pat = "http://cap-broken.invalid/**"
    stream_pat = "**/documents/*/stream*"
    page.route(broken_pat, lambda r: r.abort("failed"))
    page.route(stream_pat, lambda r: r.abort("failed"))
    try:
        page.click('[data-testid="nav-review-btn"]')
        page.wait_for_timeout(800)

        # 1. review-generate-missing-btn (1 missing question!)
        t0 = time.perf_counter()
        def _count_missing(route: Any) -> None:
            if route.request.method.upper() == "POST":
                add_gemini()
            route.continue_()
        page.route("**/api/v1/ai/generate*", _count_missing)
        miss_ok = is_visible_tid(page, "review-generate-missing-btn") and _ui(
            executor, page, uctx, ledger, "review", "click", "review-generate-missing-btn", "special_pro_review", wait_ms=1500,
        )
        page.unroute("**/api/v1/ai/generate*", _count_missing)
        results.append(_mk_res("pro_review_generate_missing", miss_ok, f"miss_ok={miss_ok}", t0))

        # 2. InlineSourceDocReader aborted PDF -> retry + switch text
        t0 = time.perf_counter()
        if not is_visible_tid(page, "review-reader-retry-pdf-btn"):
            _ui(executor, page, uctx, ledger, "review", "click", "review-evidence-split-toggle-btn", "special_pro_reader", wait_ms=1200)
        page.wait_for_timeout(900)
        r_retry = _ui(executor, page, uctx, ledger, "review", "click", "review-reader-retry-pdf-btn", "special_pro_reader", wait_ms=700)
        r_sw = _ui(executor, page, uctx, ledger, "review", "click", "review-reader-switch-text-btn", "special_pro_reader", wait_ms=400)
        results.append(_mk_res("pro_review_reader_pdf_fallback", bool(r_retry and r_sw), f"retry={r_retry},switch={r_sw}", t0))
        if is_visible_tid(page, "review-split-next-q-btn") and is_visible_tid(page, "review-evidence-split-toggle-btn"):
            _ui(executor, page, uctx, ledger, "review", "click", "review-evidence-split-toggle-btn", "special_pro_reader", wait_ms=450)
        # 3. Broken image question -> error upload / studio / remove (VIEW mode)
        t0 = time.perf_counter()
        if is_visible_tid(page, "review-editor-save-btn"):
            _ui(executor, page, uctx, ledger, "review", "click", "review-editor-save-btn", "special_pro_imgerr", wait_ms=400)
        _ui(executor, page, uctx, ledger, "review", "click", f"review-list-item-{PRO_Q_BROKEN}-btn", "special_pro_imgerr", wait_ms=900)
        dl = time.time() + 5.0
        while time.time() < dl and not is_visible_tid(page, "review-editor-error-upload-btn"):
            page.wait_for_timeout(250)
        err_up = _ui(executor, page, uctx, ledger, "review", "click", "review-editor-error-upload-btn", "special_pro_imgerr", wait_ms=400)
        if is_visible_tid(page, "review-editor-save-btn"):
            _ui(executor, page, uctx, ledger, "review", "click", "review-editor-save-btn", "special_pro_imgerr", wait_ms=400)
        _ui(executor, page, uctx, ledger, "review", "click", f"review-list-item-{PRO_Q_BROKEN}-btn", "special_pro_imgerr", wait_ms=800)
        dl2 = time.time() + 4.0
        while time.time() < dl2 and not is_visible_tid(page, "review-editor-error-studio-btn"):
            page.wait_for_timeout(250)
        err_st = _ui(executor, page, uctx, ledger, "review", "click", "review-editor-error-studio-btn", "special_pro_imgerr", wait_ms=500)
        if is_visible_tid(page, "diagram-close-btn"):
            _ui(executor, page, uctx, ledger, "review", "click", "diagram-close-btn", "special_pro_diagram", wait_ms=300)
        if is_visible_tid(page, "review-editor-save-btn"):
            _ui(executor, page, uctx, ledger, "review", "click", "review-editor-save-btn", "special_pro_imgerr", wait_ms=400)
        _ui(executor, page, uctx, ledger, "review", "click", f"review-list-item-{PRO_Q_BROKEN}-btn", "special_pro_imgerr", wait_ms=750)
        err_rm = _ui(executor, page, uctx, ledger, "review", "click", "review-editor-error-remove-btn", "special_pro_imgerr", wait_ms=400)
        results.append(_mk_res("pro_review_img_error_and_diagram", bool(err_up and err_st and err_rm), f"err_up={err_up},err_st={err_st},err_rm={err_rm}", t0))
        # 4. Valid MCQ: DiagramStudio clipboard + upload + change/upload image + Snipper
        t0 = time.perf_counter()
        _ui(executor, page, uctx, ledger, "review", "click", f"review-list-item-{PRO_Q_MCQ}-btn", "special_pro_imgio", wait_ms=400)
        _ui(executor, page, uctx, ledger, "review", "click", "review-editor-edit-btn", "special_pro_imgio", wait_ms=400)
        clip_ok, diag_up = False, False
        if is_visible_tid(page, "review-editor-edit-diagram-btn"):
            _ui(executor, page, uctx, ledger, "review", "click", "review-editor-edit-diagram-btn", "special_pro_diagram", wait_ms=600)
        if is_visible_tid(page, "diagram-studio-modal"):
            diag_up = quanta_file_upload_any(executor, page, uctx, ledger, trigger_id="diagram-upload-file-label", file_input_id="diagram-upload-file-input", file_path=media["png"], suite="special_pro_diagram", target_screen="review", wait_ms=350, record_trigger=True)
            if not is_visible_tid(page, "diagram-studio-modal") and is_visible_tid(page, "review-editor-edit-diagram-btn"):
                _ui(executor, page, uctx, ledger, "review", "click", "review-editor-edit-diagram-btn", "special_pro_diagram", wait_ms=450)
            try:
                grant_clipboard_png(context, page, media["png"])
                clip_ok = _ui(executor, page, uctx, ledger, "review", "click", "diagram-paste-clipboard-btn", "special_pro_diagram", wait_ms=600)
            except Exception as exc:
                ledger.record("diagram-paste-clipboard-btn", "click", f"err={str(exc)[:100]}", "FAIL", "special_pro_diagram", via="pipeline:error")
            if is_visible_tid(page, "diagram-close-btn"):
                _ui(executor, page, uctx, ledger, "review", "click", "diagram-close-btn", "special_pro_diagram", wait_ms=300)
        chg_ok = quanta_file_upload_any(executor, page, uctx, ledger, trigger_id="review-editor-change-image-label", file_input_id="review-editor-change-image-input", file_path=media["png"], suite="special_pro_imgio", target_screen="review", wait_ms=350, record_trigger=True)
        _ui(executor, page, uctx, ledger, "review", "click", "review-editor-remove-image-btn", "special_pro_imgio", wait_ms=300)
        _ui(executor, page, uctx, ledger, "review", "click", "review-editor-attach-toggle-btn", "special_pro_imgio", wait_ms=350)
        up_img_ok = quanta_file_upload_any(executor, page, uctx, ledger, trigger_id="review-editor-upload-image-input", file_input_id="review-editor-upload-image-input", file_path=media["png"], suite="special_pro_imgio", target_screen="review", wait_ms=400, record_trigger=False)
        if is_visible_tid(page, "review-editor-remove-image-btn"):
            _ui(executor, page, uctx, ledger, "review", "click", "review-editor-remove-image-btn", "special_pro_snipper", wait_ms=300)
        if not is_visible_tid(page, "review-editor-snipper-btn") and is_visible_tid(page, "review-editor-attach-toggle-btn"):
            _ui(executor, page, uctx, ledger, "review", "click", "review-editor-attach-toggle-btn", "special_pro_snipper", wait_ms=350)
        _ui(executor, page, uctx, ledger, "review", "click", "review-editor-snipper-btn", "special_pro_snipper", wait_ms=950)
        sn_fb = _ui(executor, page, uctx, ledger, "review", "click", "snipper-doc-upload-fallback-btn", "special_pro_snipper", wait_ms=300)
        sn_local = quanta_file_upload_any(executor, page, uctx, ledger, trigger_id="snipper-local-file-label", file_input_id="snipper-local-file-input", file_path=media["pro_upload_pdf"], suite="special_pro_snipper", target_screen="review", wait_ms=500)
        sn_img = quanta_file_upload_any(executor, page, uctx, ledger, trigger_id="snipper-image-upload-label", file_input_id="snipper-image-upload-input", file_path=media["png"], suite="special_pro_snipper", target_screen="review", wait_ms=500)
        if is_visible_tid(page, "snipper-close-btn"):
            _ui(executor, page, uctx, ledger, "review", "click", "snipper-close-btn", "special_pro_snipper", wait_ms=300)
        results.append(_mk_res("pro_review_file_inputs_and_snipper", bool(clip_ok and diag_up and chg_ok and up_img_ok and sn_local and sn_img), f"clip={clip_ok},diag_up={diag_up},chg={chg_ok},up={up_img_ok},sn_fb={sn_fb},sn_local={sn_local},sn_img={sn_img}", t0))

        # 5. Bank: QTI maintenance modal + Paper preview broken image fallback zoom (re-seed broken img URL in localStorage)
        t0 = time.perf_counter()
        def _mock_cfg(route: Any) -> None:
            if route.request.method.upper() == "GET":
                route.fulfill(status=200, content_type="application/json", body=json.dumps({
                    "feature_flags": {"forum_enabled": True, "qgroup_enabled": True, "payments_enabled": True, "qti_export_enabled": False},
                }))
            else:
                route.continue_()
        page.route("**/admin/system-config*", _mock_cfg)
        page.evaluate(
            """({ uid, qs }) => {
                localStorage.setItem(`quizgen_questions_${uid}`, JSON.stringify(qs));
                localStorage.setItem(`quizgen_pending_review_questions_${uid}`, JSON.stringify(qs));
                try {
                    import('/src/utils/systemConfig.ts').then(m => m.broadcastSystemConfig({ feature_flags: { forum_enabled: true, qgroup_enabled: true, payments_enabled: true, qti_export_enabled: false } }));
                } catch {}
            }""",
            {"uid": uid, "qs": questions},
        )
        wait_for_network_quiet(page, ms=200)
        page.reload(wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector('[data-testid="nav-bank-btn"]', timeout=20000)
        enable_quanta_turbo_mode(page)
        nav_screen_via_ui(page, "bank")
        page.wait_for_timeout(800)
        _ui(executor, page, uctx, ledger, "bank", "click", "qbank-header-export-qti-btn", "special_pro_bank", wait_ms=500)
        qti_ok = _ui(executor, page, uctx, ledger, "bank", "click", "maintenance-qti-close-btn", "special_pro_bank", wait_ms=350)
        _ui(executor, page, uctx, ledger, "bank", "click", "qbank-header-tab-preview_paper-btn", "special_pro_bank", wait_ms=900)
        zoom_tid = f"qbank-preview-image-fallback-zoom-{PRO_Q_BROKEN}-btn"
        fb_zoom_ok = _ui(executor, page, uctx, ledger, "bank", "click", zoom_tid, "special_pro_bank", wait_ms=400)
        page.unroute("**/admin/system-config*", _mock_cfg)
        results.append(_mk_res("pro_bank_qti_and_preview_fallback", bool(qti_ok and fb_zoom_ok), f"qti_close={qti_ok},fb_zoom={fb_zoom_ok}", t0))
    finally:
        page.unroute(broken_pat)
        page.unroute(stream_pat)


def run_pro_account_tests(
    executor: Any, context: Any, page: Any, uctx: Dict[str, Any], ledger: VerificationLedger,
    sweeper: DomSweeper, questions: List[Dict[str, Any]], media: Dict[str, Path],
    results: List[Dict[str, Any]], add_gemini: Callable[[], None],
) -> None:
    _run_pro_upload_dedup_ocr_lineage(executor, page, uctx, ledger, media, results)
    _run_pro_gemini_minimal(executor, page, uctx, ledger, results, add_gemini)
    _run_pro_review_and_bank_fallbacks(executor, context, page, uctx, ledger, questions, media, results, add_gemini)
    sweeper.sweep(page, "bank", "exam_6b_special_pro")
