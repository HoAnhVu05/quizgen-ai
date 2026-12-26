# -*- coding: utf-8 -*-
"""
Đợt 7 — Shard `community_forum` (`s7`, account `usr-cap-s7-lec`):
Entrypoint: `run_community_forum_suite(executor, page, user_ctx, ledger, sweeper)`
Phủ 100% 67 phần tử `forum`:
  - Part 1 (file này): `forum.main` (9) + `forum.composer_modal` (18)
  - Part 2 (`quanta_community_forum_part2_suite.py`): 40 phần tử còn lại.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List

from quanta_community_forum_part2_suite import run_community_forum_part2_suite
from quanta_community_forum_seed import (
    POST_IMAGE_URL,
    POST_LINK_LABEL,
    POST_LINK_URL,
    POST_TAG,
    POST_TITLE,
    PREFIX,
    count_s7_posts_with_text,
    prepare_forum_media_files,
    seed_s7_share_qgroup,
)
from quanta_pipeline_driver import enable_quanta_turbo_mode, first_visible_tid, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, nav_screen_via_ui, wait_for_network_quiet
from quanta_shard_utils import quanta_file_upload_any


def _mk_case(cid: str, ok: bool, detail: str, t0: float) -> Dict[str, Any]:
    return {
        "id": cid,
        "capabilityId": "community_forum",
        "category": "forum",
        "status": "PASS" if ok else "FAIL",
        "durationMs": round((time.perf_counter() - t0) * 1000, 1),
        "startScreen": "forum",
        "emittedCommandIds": ["ui.interact"],
        "verbsCovered": ["click", "type", "set_value", "set_input_files", "wait_for"],
        "domCheck": detail,
        "reason": "" if ok else detail,
    }


def _ui(
    executor: Any, page: Any, user_ctx: Dict[str, Any], ledger: VerificationLedger,
    action_type: str, target_name: str, suite: str, **kw: Any,
) -> bool:
    return quanta_ui_step(
        executor, page, user_ctx, ledger,
        action_type=action_type, target_name=target_name, suite=suite, target_screen="forum", **kw,
    )


def run_community_forum_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    media = prepare_forum_media_files()
    seed_s7_share_qgroup(user_ctx["userEmail"], user_ctx.get("fullName") or "__CAP_S7_LEC__")

    wait_for_network_quiet(page, ms=300)
    page.reload(wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector('[data-testid="nav-forum-btn"]', timeout=20000)
    enable_quanta_turbo_mode(page)
    nav_screen_via_ui(page, "forum")
    page.wait_for_selector('[data-testid="forum-main-feed"]', timeout=20000)
    page.wait_for_timeout(700)

    # ── 1. forum.main (9) + DOM sweep + dynamic identity check ──
    t0 = time.perf_counter()
    s1 = "forum_main"
    sweeper.sweep(page, "forum", "feed_initial")
    dyn_ok = sweeper.check_dynamic_identities(page, "forum_posts", "article[data-post-id]", ["data-post-id"])
    ok_feed = _ui(executor, page, user_ctx, ledger, "wait_for", "forum-main-feed", s1, selector='[data-testid="forum-main-feed"]', wait_ms=100)
    ok_srch = _ui(executor, page, user_ctx, ledger, "type", "forum-search-input", s1, text="Bloom", mode="replace", wait_ms=250)
    ok_clr = _ui(executor, page, user_ctx, ledger, "click", "forum-search-clear-btn", s1, wait_ms=200)
    ok_ce = _ui(executor, page, user_ctx, ledger, "click", "forum-category-exam-btn", s1, wait_ms=200)
    ok_cq = _ui(executor, page, user_ctx, ledger, "click", "forum-category-qa-btn", s1, wait_ms=200)
    ok_ct = _ui(executor, page, user_ctx, ledger, "click", "forum-category-textbook-btn", s1, wait_ms=200)
    ok_ca = _ui(executor, page, user_ctx, ledger, "click", "forum-category-all-btn", s1, wait_ms=200)
    ok_ff1 = _ui(executor, page, user_ctx, ledger, "click", "forum-filter-file-btn", s1, wait_ms=200)
    # Toggle file filter off so newly created/all posts stay visible
    _ui(executor, page, user_ctx, ledger, "click", "forum-filter-file-btn", s1, allow_fail_no_record=True, wait_ms=150)
    c1_ok = all([ok_feed, ok_srch, ok_clr, ok_ce, ok_cq, ok_ct, ok_ca, ok_ff1, dyn_ok])
    results.append(_mk_case(
        "forum_main_controls_and_dyn_ids", c1_ok,
        f"feed={ok_feed},srch={ok_srch},clr={ok_clr},cats={ok_ce}/{ok_cq}/{ok_ct}/{ok_ca},file={ok_ff1},dyn={dyn_ok}", t0,
    ))

    # ── 2. forum.composer_modal (18) — test cancel, close, tags, file/img/link toggles & removes, then submit real post ──
    t0 = time.perf_counter()
    s2 = "forum_composer_modal"
    ok_open = _ui(executor, page, user_ctx, ledger, "click", "create-post-btn", s1, wait_ms=400)
    sweeper.sweep(page, "forum", "composer_modal")
    ok_close = _ui(executor, page, user_ctx, ledger, "click", "forum-composer-close-btn", s2, wait_ms=250)
    _ui(executor, page, user_ctx, ledger, "click", "create-post-btn", s2, allow_fail_no_record=True, wait_ms=300)
    ok_cancel = _ui(executor, page, user_ctx, ledger, "click", "forum-composer-cancel-btn", s2, wait_ms=250)
    # Reopen and exercise all fields + attachments + submit
    _ui(executor, page, user_ctx, ledger, "click", "create-post-btn", s2, allow_fail_no_record=True, wait_ms=350)
    ok_title = _ui(executor, page, user_ctx, ledger, "type", "forum-composer-title-input", s2, text=POST_TITLE, mode="replace", wait_ms=150)
    ok_cat = _ui(executor, page, user_ctx, ledger, "set_value", "forum-composer-category-select", s2, value="textbook", wait_ms=150)
    ok_tag = _ui(executor, page, user_ctx, ledger, "type", "forum-composer-tag-input", s2, text=POST_TAG, mode="replace", wait_ms=150)
    ok_add_tag = _ui(executor, page, user_ctx, ledger, "click", "forum-composer-add-tag-btn", s2, wait_ms=200)
    rm_tag_tid = first_visible_tid(page, '[data-testid^="forum-composer-remove-tag-btn-"]')
    if rm_tag_tid:
        _ui(executor, page, user_ctx, ledger, "click", rm_tag_tid, s2, record_id="forum-composer-remove-tag-item-btn", wait_ms=150)
        _ui(executor, page, user_ctx, ledger, "type", "forum-composer-tag-input", s2, text=POST_TAG, mode="replace", allow_fail_no_record=True, wait_ms=120)
        _ui(executor, page, user_ctx, ledger, "click", "forum-composer-add-tag-btn", s2, allow_fail_no_record=True, wait_ms=150)
    ok_cnt = _ui(executor, page, user_ctx, ledger, "type", "forum-composer-content-input", s2, text=f"{PREFIX} Nội dung bài viết kiểm thử Quanta đầy đủ.", mode="replace", wait_ms=150)
    # File attach -> remove -> re-attach so created post has attachment for download button test
    ok_file = quanta_file_upload_any(executor, page, user_ctx, ledger, trigger_id="forum-composer-file-input", file_input_id="forum-composer-file-input", file_path=media["composer_file"], suite=s2, target_screen="forum", wait_ms=700, record_trigger=False)
    ok_rm_file = _ui(executor, page, user_ctx, ledger, "click", "forum-composer-remove-file-btn", s2, wait_ms=200)
    # Use a distinct second file path because ForumComposerModal does not reset input[type="file"].value on remove.
    quanta_file_upload_any(executor, page, user_ctx, ledger, trigger_id="forum-composer-file-input", file_input_id="forum-composer-file-input", file_path=media["composer_file_2"], suite=s2, target_screen="forum", wait_ms=900, record_trigger=False)
    # Image file upload -> URL input -> remove -> toggle button off/on
    ok_img_file = quanta_file_upload_any(executor, page, user_ctx, ledger, trigger_id="forum-composer-image-file-input", file_input_id="forum-composer-image-file-input", file_path=media["composer_image"], suite=s2, target_screen="forum", wait_ms=400, record_trigger=False)
    ok_img_url = _ui(executor, page, user_ctx, ledger, "type", "forum-composer-image-url-input", s2, text=POST_IMAGE_URL, mode="replace", wait_ms=150)
    ok_rm_img = _ui(executor, page, user_ctx, ledger, "click", "forum-composer-remove-image-btn", s2, wait_ms=200)
    ok_tog_img = _ui(executor, page, user_ctx, ledger, "click", "forum-composer-toggle-image-btn", s2, wait_ms=200)
    # Link toggle -> url/label -> remove -> re-add link for edit modal remove test
    ok_tog_lnk = _ui(executor, page, user_ctx, ledger, "click", "forum-composer-toggle-link-btn", s2, wait_ms=200)
    ok_lurl = _ui(executor, page, user_ctx, ledger, "type", "forum-composer-link-url-input", s2, text=POST_LINK_URL, mode="replace", wait_ms=150)
    ok_llbl = _ui(executor, page, user_ctx, ledger, "type", "forum-composer-link-label-input", s2, text=POST_LINK_LABEL, mode="replace", wait_ms=150)
    ok_rm_lnk = _ui(executor, page, user_ctx, ledger, "click", "forum-composer-remove-link-btn", s2, wait_ms=200)
    _ui(executor, page, user_ctx, ledger, "click", "forum-composer-toggle-link-btn", s2, allow_fail_no_record=True, wait_ms=150)
    _ui(executor, page, user_ctx, ledger, "type", "forum-composer-link-url-input", s2, text=POST_LINK_URL, mode="replace", allow_fail_no_record=True, wait_ms=120)
    _ui(executor, page, user_ctx, ledger, "type", "forum-composer-link-label-input", s2, text=POST_LINK_LABEL, mode="replace", allow_fail_no_record=True, wait_ms=120)
    ok_submit = _ui(executor, page, user_ctx, ledger, "click", "forum-post-submit", s2, wait_ms=900)
    db_created = count_s7_posts_with_text(POST_TITLE) >= 1
    c2_ok = all([
        ok_open, ok_close, ok_cancel, ok_title, ok_cat, ok_tag, ok_add_tag, ok_cnt,
        ok_file, ok_rm_file, ok_img_file, ok_img_url, ok_rm_img, ok_tog_img,
        ok_tog_lnk, ok_lurl, ok_llbl, ok_rm_lnk, ok_submit, db_created,
    ])
    results.append(_mk_case(
        "forum_composer_modal_create_post", c2_ok,
        f"open={ok_open},cls={ok_close},can={ok_cancel},title={ok_title},cat={ok_cat},tag={ok_tag}/{ok_add_tag},cnt={ok_cnt},file={ok_file}/{ok_rm_file},img={ok_img_file}/{ok_img_url}/{ok_rm_img}/{ok_tog_img},lnk={ok_tog_lnk}/{ok_lurl}/{ok_llbl}/{ok_rm_lnk},sub={ok_submit},db={db_created}", t0,
    ))

    # ── 3. Part 2: post_card, post_comments, post_menu, edit_modal, share_modal, delete_confirm_modal ──
    results.extend(run_community_forum_part2_suite(executor, page, user_ctx, ledger, sweeper, media))
    return results
