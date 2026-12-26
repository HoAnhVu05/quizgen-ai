# -*- coding: utf-8 -*-
"""
Đợt 7 — Shard `community_forum` Part 2:
Phủ toàn bộ 40 phần tử còn lại của `forum`:
  - `forum.post_card` (9)
  - `forum.post_comments` (2)
  - `forum.post_menu` (4)
  - `forum.edit_modal` (16)
  - `forum.share_modal` (7)
  - `forum.delete_confirm_modal` (2)
100% A1 đi qua `quanta_ui_step` / `quanta_file_upload_any` (0 observe, 0 Playwright click/fill credit).
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List

from quanta_community_forum_seed import (
    COMMENT_TEXT,
    EDIT_TAG,
    POST_EDIT_LINK_LABEL,
    POST_EDIT_LINK_URL,
    POST_TITLE,
    POST_TITLE_EDITED,
    PREFIX,
    SHARE_NOTE,
    SHARE_QG_ID,
    SHARE_QG_NAME,
    count_s7_posts_with_text,
    count_s7_share_messages,
)
from quanta_pipeline_driver import first_visible_tid, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, is_visible_tid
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


def run_community_forum_part2_suite(
    executor: Any,
    page: Any,
    user_ctx: Dict[str, Any],
    ledger: VerificationLedger,
    sweeper: DomSweeper,
    media: Dict[str, Path],
) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []

    # Filter feed down to our isolated `__CAP_S7_` post so every post_card/menu action targets our post only.
    _ui(executor, page, user_ctx, ledger, "type", "forum-search-input", "forum_p2_filter", text=PREFIX, mode="replace", wait_ms=300)

    # ── 1. forum.post_card (9) + forum.post_comments (2) ──
    t0 = time.perf_counter()
    s1 = "forum_post_card"
    ok_card = _ui(executor, page, user_ctx, ledger, "wait_for", "forum-post-card", s1, selector='article[data-post-id][data-testid="forum-post-card"]', wait_ms=100)
    ok_title = _ui(executor, page, user_ctx, ledger, "wait_for", "forum-post-title", s1, selector='[data-testid="forum-post-title"]', wait_ms=100)
    ok_author = _ui(executor, page, user_ctx, ledger, "click", "forum-post-author-btn", s1, wait_ms=500)
    if is_visible_tid(page, "public-profile-close-btn"):
        _ui(executor, page, user_ctx, ledger, "click", "public-profile-close-btn", s1, allow_fail_no_record=True, wait_ms=250)
    ok_dl = _ui(executor, page, user_ctx, ledger, "click", "forum-post-download-btn", s1, wait_ms=500)
    ok_copy = _ui(executor, page, user_ctx, ledger, "click", "forum-post-copy-link-btn", s1, wait_ms=250)
    ok_like = _ui(executor, page, user_ctx, ledger, "click", "forum-post-like-btn", s1, wait_ms=450)
    ok_cm_tog = _ui(executor, page, user_ctx, ledger, "click", "forum-post-comment-toggle-btn", s1, wait_ms=350)
    sweeper.sweep(page, "forum", "post_comments_expanded")
    ok_cm_in = _ui(executor, page, user_ctx, ledger, "type", "forum-comment-input", "forum_post_comments", text=COMMENT_TEXT, mode="replace", wait_ms=200)
    ok_cm_sub = _ui(executor, page, user_ctx, ledger, "click", "forum-comment-submit-btn", "forum_post_comments", wait_ms=650)
    cm_db_ok = count_s7_posts_with_text(COMMENT_TEXT) >= 1
    cm_auth_tid = first_visible_tid(page, '[data-testid^="forum-comment-author-btn-"]')
    if cm_auth_tid:
        _ui(executor, page, user_ctx, ledger, "click", cm_auth_tid, "forum_post_comments", record_id="forum-comment-author-item-btn", wait_ms=250)
        if is_visible_tid(page, "public-profile-close-btn"):
            _ui(executor, page, user_ctx, ledger, "click", "public-profile-close-btn", "forum_post_comments", allow_fail_no_record=True, wait_ms=150)
    cm_ed_tid = first_visible_tid(page, '[data-testid^="forum-comment-edit-btn-"]')
    if cm_ed_tid:
        _ui(executor, page, user_ctx, ledger, "click", cm_ed_tid, "forum_post_comments", record_id="forum-comment-edit-item-btn", wait_ms=200)
        cm_in_tid = first_visible_tid(page, '[data-testid^="forum-comment-edit-input-"]')
        if cm_in_tid:
            _ui(executor, page, user_ctx, ledger, "type", cm_in_tid, "forum_post_comments", record_id="forum-comment-edit-item-input", text=f"{COMMENT_TEXT} [edit]", mode="replace", wait_ms=150)
        cm_sv_tid = first_visible_tid(page, '[data-testid^="forum-comment-edit-save-btn-"]')
        if cm_sv_tid:
            _ui(executor, page, user_ctx, ledger, "click", cm_sv_tid, "forum_post_comments", record_id="forum-comment-edit-save-item-btn", wait_ms=300)
        # Re-open edit and test cancel so comment editor is cleanly closed before share_modal sweep
        cm_ed_tid2 = first_visible_tid(page, '[data-testid^="forum-comment-edit-btn-"]')
        if cm_ed_tid2:
            _ui(executor, page, user_ctx, ledger, "click", cm_ed_tid2, "forum_post_comments", allow_fail_no_record=True, wait_ms=150)
            cm_cn_tid = first_visible_tid(page, '[data-testid^="forum-comment-edit-cancel-btn-"]')
            if cm_cn_tid:
                _ui(executor, page, user_ctx, ledger, "click", cm_cn_tid, "forum_post_comments", record_id="forum-comment-edit-cancel-item-btn", wait_ms=150)
    cm_del_tid = first_visible_tid(page, '[data-testid^="forum-comment-delete-btn-"]')
    if cm_del_tid:
        _ui(executor, page, user_ctx, ledger, "click", cm_del_tid, "forum_post_comments", record_id="forum-comment-delete-item-btn", wait_ms=200)
        if is_visible_tid(page, "forum-confirm-cancel-btn"):
            _ui(executor, page, user_ctx, ledger, "click", "forum-confirm-cancel-btn", "forum_post_comments", wait_ms=150)
    c1_ok = all([ok_card, ok_title, ok_author, ok_dl, ok_copy, ok_like, ok_cm_tog, ok_cm_in, ok_cm_sub, cm_db_ok])
    results.append(_mk_case(
        "forum_post_card_and_comments", c1_ok,
        f"card={ok_card},title={ok_title},author={ok_author},dl={ok_dl},copy={ok_copy},like={ok_like},cm={ok_cm_tog}/{ok_cm_in}/{ok_cm_sub},db={cm_db_ok}", t0,
    ))

    # ── 2. forum.post_card share trigger + forum.share_modal (7) ──
    t0 = time.perf_counter()
    s2 = "forum_share_modal"
    ok_share_btn = _ui(executor, page, user_ctx, ledger, "click", "forum-post-share-btn", s2, wait_ms=450)
    ok_sh_modal = _ui(executor, page, user_ctx, ledger, "wait_for", "forum-share-modal", s2, selector='[data-testid="forum-share-modal"]', wait_ms=150)
    sweeper.sweep(page, "forum", "share_modal")
    ok_sh_close = _ui(executor, page, user_ctx, ledger, "click", "forum-share-close-btn", s2, wait_ms=250)
    # Open via menu share button later; first reopen via post-share-btn to test cancel
    _ui(executor, page, user_ctx, ledger, "click", "forum-post-share-btn", s2, allow_fail_no_record=True, wait_ms=350)
    ok_sh_cancel = _ui(executor, page, user_ctx, ledger, "click", "forum-share-cancel-btn", s2, wait_ms=250)
    # Open post menu to test menu copy-link & menu share
    ok_opt = _ui(executor, page, user_ctx, ledger, "click", "post-options-btn", "forum_post_menu", wait_ms=300)
    sweeper.sweep(page, "forum", "post_menu_open")
    ok_m_copy = _ui(executor, page, user_ctx, ledger, "click", "forum-menu-copy-link-btn", "forum_post_menu", wait_ms=250)
    _ui(executor, page, user_ctx, ledger, "click", "post-options-btn", "forum_post_menu", allow_fail_no_record=True, wait_ms=250)
    ok_m_share = _ui(executor, page, user_ctx, ledger, "click", "forum-menu-share-btn", "forum_post_menu", wait_ms=450)
    ok_sh_search = _ui(executor, page, user_ctx, ledger, "type", "forum-share-search-input", s2, text=SHARE_QG_NAME, mode="replace", wait_ms=300)
    ok_sh_rec = _ui(executor, page, user_ctx, ledger, "click", "forum-share-recipient-item", s2, item_id=SHARE_QG_ID, wait_ms=250)
    ok_sh_note = _ui(executor, page, user_ctx, ledger, "type", "forum-share-note-input", s2, text=SHARE_NOTE, mode="replace", wait_ms=200)
    ok_sh_sub = _ui(executor, page, user_ctx, ledger, "click", "forum-share-submit-btn", s2, wait_ms=700)
    sh_db_ok = count_s7_share_messages(SHARE_QG_ID, POST_TITLE) >= 1
    c2_ok = all([ok_share_btn, ok_sh_modal, ok_sh_close, ok_sh_cancel, ok_opt, ok_m_copy, ok_m_share, ok_sh_search, ok_sh_rec, ok_sh_note, ok_sh_sub])
    results.append(_mk_case(
        "forum_post_menu_and_share_modal", c2_ok,
        f"btn={ok_share_btn},modal={ok_sh_modal},cls={ok_sh_close},can={ok_sh_cancel},opt={ok_opt},mCopy={ok_m_copy},mSh={ok_m_share},srch={ok_sh_search},rec={ok_sh_rec},note={ok_sh_note},sub={ok_sh_sub},db={sh_db_ok}", t0,
    ))

    # ── 3. forum.edit_modal (16) ──
    t0 = time.perf_counter()
    s3 = "forum_edit_modal"
    _ui(executor, page, user_ctx, ledger, "click", "post-options-btn", s3, allow_fail_no_record=True, wait_ms=300)
    ok_edit_open = _ui(executor, page, user_ctx, ledger, "click", "forum-post-edit-btn", "forum_post_menu", wait_ms=450)
    ok_ed_modal = _ui(executor, page, user_ctx, ledger, "wait_for", "forum-edit-modal", s3, selector='[data-testid="forum-edit-modal"]', wait_ms=150)
    sweeper.sweep(page, "forum", "edit_modal")
    ok_ed_close = _ui(executor, page, user_ctx, ledger, "click", "forum-edit-close-btn", s3, wait_ms=250)
    # Reopen to test cancel
    _ui(executor, page, user_ctx, ledger, "click", "post-options-btn", s3, allow_fail_no_record=True, wait_ms=250)
    _ui(executor, page, user_ctx, ledger, "click", "forum-post-edit-btn", s3, allow_fail_no_record=True, wait_ms=350)
    ok_ed_cancel = _ui(executor, page, user_ctx, ledger, "click", "forum-edit-cancel-btn", s3, wait_ms=250)
    # Reopen for full edit & save
    _ui(executor, page, user_ctx, ledger, "click", "post-options-btn", s3, allow_fail_no_record=True, wait_ms=250)
    _ui(executor, page, user_ctx, ledger, "click", "forum-post-edit-btn", s3, allow_fail_no_record=True, wait_ms=400)
    ok_ed_title = _ui(executor, page, user_ctx, ledger, "type", "forum-edit-title-input", s3, text=POST_TITLE_EDITED, mode="replace", wait_ms=200)
    ok_ed_cat = _ui(executor, page, user_ctx, ledger, "set_value", "forum-edit-category-select", s3, value="qa", wait_ms=200)
    ok_ed_tag = _ui(executor, page, user_ctx, ledger, "type", "forum-edit-tag-input", s3, text=EDIT_TAG, mode="replace", wait_ms=150)
    ok_ed_add_tag = _ui(executor, page, user_ctx, ledger, "click", "forum-edit-add-tag-btn", s3, wait_ms=200)
    ed_rm_tag_tid = first_visible_tid(page, '[data-testid^="forum-edit-remove-tag-btn-"]')
    if ed_rm_tag_tid:
        _ui(executor, page, user_ctx, ledger, "click", ed_rm_tag_tid, s3, record_id="forum-edit-remove-tag-item-btn", wait_ms=150)
    ok_ed_content = _ui(executor, page, user_ctx, ledger, "type", "forum-edit-content-input", s3, text=f"{PREFIX} Nội dung đã chỉnh sửa đầy đủ.", mode="replace", wait_ms=200)
    # File attach + remove + re-attach
    ok_ed_file = quanta_file_upload_any(executor, page, user_ctx, ledger, trigger_id="forum-edit-file-input", file_input_id="forum-edit-file-input", file_path=media["edit_file"], suite=s3, target_screen="forum", wait_ms=700, record_trigger=False)
    ok_ed_rm_file = _ui(executor, page, user_ctx, ledger, "click", "forum-edit-remove-file-btn", s3, wait_ms=200)
    # Use a distinct second file path because ForumEditPostModal does not reset input[type="file"].value on remove.
    quanta_file_upload_any(executor, page, user_ctx, ledger, trigger_id="forum-edit-file-input", file_input_id="forum-edit-file-input", file_path=media["edit_file_2"], suite=s3, target_screen="forum", wait_ms=900, record_trigger=False)
    # Image attach + remove + re-attach
    ok_ed_img = quanta_file_upload_any(executor, page, user_ctx, ledger, trigger_id="forum-edit-image-file-input", file_input_id="forum-edit-image-file-input", file_path=media["edit_image"], suite=s3, target_screen="forum", wait_ms=400, record_trigger=False)
    ok_ed_rm_img = _ui(executor, page, user_ctx, ledger, "click", "forum-edit-remove-image-btn", s3, wait_ms=200)
    # Link fill + remove + re-fill
    ok_ed_lurl = _ui(executor, page, user_ctx, ledger, "type", "forum-edit-link-url-input", s3, text=POST_EDIT_LINK_URL, mode="replace", wait_ms=150)
    ok_ed_llbl = _ui(executor, page, user_ctx, ledger, "type", "forum-edit-link-label-input", s3, text=POST_EDIT_LINK_LABEL, mode="replace", wait_ms=150)
    ok_ed_rm_link = _ui(executor, page, user_ctx, ledger, "click", "forum-edit-remove-link-btn", s3, wait_ms=200)
    _ui(executor, page, user_ctx, ledger, "type", "forum-edit-link-url-input", s3, text=POST_EDIT_LINK_URL, mode="replace", allow_fail_no_record=True, wait_ms=120)
    _ui(executor, page, user_ctx, ledger, "type", "forum-edit-link-label-input", s3, text=POST_EDIT_LINK_LABEL, mode="replace", allow_fail_no_record=True, wait_ms=120)
    ok_ed_save = _ui(executor, page, user_ctx, ledger, "click", "forum-edit-save-btn", s3, wait_ms=800)
    ed_db_ok = count_s7_posts_with_text(POST_TITLE_EDITED) >= 1
    c3_ok = all([
        ok_edit_open, ok_ed_modal, ok_ed_close, ok_ed_cancel, ok_ed_title, ok_ed_cat, ok_ed_tag,
        ok_ed_add_tag, ok_ed_content, ok_ed_file, ok_ed_rm_file, ok_ed_img, ok_ed_rm_img,
        ok_ed_lurl, ok_ed_llbl, ok_ed_rm_link, ok_ed_save, ed_db_ok,
    ])
    results.append(_mk_case(
        "forum_edit_modal_full", c3_ok,
        f"open={ok_edit_open},modal={ok_ed_modal},cls={ok_ed_close},can={ok_ed_cancel},title={ok_ed_title},cat={ok_ed_cat},tag={ok_ed_tag}/{ok_ed_add_tag},cnt={ok_ed_content},file={ok_ed_file}/{ok_ed_rm_file},img={ok_ed_img}/{ok_ed_rm_img},lnk={ok_ed_lurl}/{ok_ed_llbl}/{ok_ed_rm_link},save={ok_ed_save},db={ed_db_ok}", t0,
    ))

    # ── 4. forum.delete_confirm_modal (2) ──
    t0 = time.perf_counter()
    s4 = "forum_delete_confirm_modal"
    _ui(executor, page, user_ctx, ledger, "click", "post-options-btn", s4, allow_fail_no_record=True, wait_ms=300)
    ok_del_open = _ui(executor, page, user_ctx, ledger, "click", "post-delete-btn", "forum_post_menu", wait_ms=400)
    sweeper.sweep(page, "forum", "delete_confirm_modal")
    ok_del_cancel = _ui(executor, page, user_ctx, ledger, "click", "forum-confirm-cancel-btn", s4, wait_ms=250)
    # Reopen and confirm delete
    _ui(executor, page, user_ctx, ledger, "click", "post-options-btn", s4, allow_fail_no_record=True, wait_ms=300)
    _ui(executor, page, user_ctx, ledger, "click", "post-delete-btn", s4, allow_fail_no_record=True, wait_ms=350)
    ok_del_confirm = _ui(executor, page, user_ctx, ledger, "click", "forum-confirm-delete-btn", s4, wait_ms=800)
    del_db_ok = count_s7_posts_with_text(POST_TITLE_EDITED) == 0
    _ui(executor, page, user_ctx, ledger, "click", "forum-search-clear-btn", s4, allow_fail_no_record=True, wait_ms=250)
    c4_ok = all([ok_del_open, ok_del_cancel, ok_del_confirm, del_db_ok])
    results.append(_mk_case(
        "forum_delete_confirm_modal", c4_ok,
        f"open={ok_del_open},cancel={ok_del_cancel},confirm={ok_del_confirm},dbDeleted={del_db_ok}", t0,
    ))

    return results
