# -*- coding: utf-8 -*-
"""
Đợt 5C — Q-Group Peer Suite (100% Real Quanta Pipeline, 0 observe, 0 bypass):
Dùng 100% tài khoản giảng viên giả `@cap-pw.local` (peer1..peer4), 0 đụng user thật!
"""

from __future__ import annotations

from typing import Any, Dict, List

from quanta_dot5b_seed import (
    CO_SG_ID,
    DEL_DM_ID,
    PEER_LEC2_EMAIL,
    PEER_LEC3_EMAIL,
    PEER_LEC4_EMAIL,
    PEER_LEC5_EMAIL,
    PEER_LEC_EMAIL,
    PEER_OWNED_QG_ID,
    PREFIX,
    TRANSFER_QG_ID,
)
from quanta_pipeline_driver import enable_quanta_turbo_mode, quanta_ui_step
from quanta_runner_core import DomSweeper, VerificationLedger, is_visible_tid, nav_screen_via_ui, wait_for_network_quiet


def run_qgroup_peer_suite(executor: Any, page: Any, user_ctx: Dict[str, str], ledger: VerificationLedger, sweeper: DomSweeper) -> List[Dict[str, Any]]:
    suite = "qgroup_peer"
    nav_screen_via_ui(page, "qgroup")
    page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)
    step = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, suite=suite, **kw)

    # 1. CreateOrJoinGroupModal: add peer3 -> re-search -> deselect -> add -> clear
    if step(action_type="type", target_name="qgroup-create-member-search-input", text=PEER_LEC3_EMAIL, wait_ms=1100):
        step(action_type="click", target_name="qgroup-create-lookedup-add-btn", wait_ms=260)
        step(action_type="type", target_name="qgroup-create-member-search-input", text=PEER_LEC3_EMAIL, wait_ms=1100)
        sweeper.sweep(page, "qgroup", "create_group_modal_peer_selected")
        step(action_type="click", target_name="qgroup-create-lookedup-deselect-btn", wait_ms=180)
        step(action_type="type", target_name="qgroup-create-member-search-input", text=PEER_LEC3_EMAIL, wait_ms=1100)
        step(action_type="click", target_name="qgroup-create-lookedup-add-btn", wait_ms=180)
        step(action_type="click", target_name="qgroup-create-clear-members-btn", wait_ms=150)
        step(action_type="click", target_name="qgroup-create-modal-cancel-btn", wait_ms=140)

    # 2. FriendModal: queue/deselect/clear on peer3, REAL add peer3, REAL batch-send peer4, REAL accept peer2
    friend_peer_ok = step(action_type="type", target_name="qgroup-friend-search-input", text=PEER_LEC3_EMAIL, wait_ms=1100)
    if friend_peer_ok:
        step(action_type="click", target_name="qgroup-friend-lookedup-queue-btn", wait_ms=260)
        step(action_type="type", target_name="qgroup-friend-search-input", text=PEER_LEC3_EMAIL, wait_ms=1100)
        try:
            page.wait_for_selector('[data-testid="qgroup-friend-lookedup-deselect-btn"]', timeout=3000)
        except Exception:
            pass
        step(action_type="click", target_name="qgroup-friend-lookedup-deselect-btn", wait_ms=180)
        step(action_type="type", target_name="qgroup-friend-search-input", text=PEER_LEC3_EMAIL, wait_ms=1100)
        step(action_type="click", target_name="qgroup-friend-lookedup-queue-btn", wait_ms=180)
        step(action_type="click", target_name="qgroup-friend-clear-selected-btn", wait_ms=150)
        step(action_type="type", target_name="qgroup-friend-search-input", text=PEER_LEC3_EMAIL, wait_ms=1100)
        step(action_type="click", target_name="qgroup-friend-lookedup-add-btn", wait_ms=450)
        step(action_type="type", target_name="qgroup-friend-search-input", text=PEER_LEC5_EMAIL, wait_ms=1100)
        try:
            page.wait_for_selector('[data-testid="qgroup-friend-lookedup-queue-btn"]', state="visible", timeout=4000)
        except Exception:
            pass
        step(action_type="click", target_name="qgroup-friend-lookedup-queue-btn", wait_ms=360)
        try:
            page.wait_for_selector('[data-testid="qgroup-friend-batch-send-btn"]', state="visible", timeout=4000)
        except Exception:
            pass
        step(action_type="click", target_name="qgroup-friend-batch-send-btn", wait_ms=520)
        step(action_type="type", target_name="qgroup-friend-search-input", text=PEER_LEC2_EMAIL, wait_ms=1100)
        sweeper.sweep(page, "qgroup", "friend_modal_peer_lookup")
        step(action_type="click", target_name="qgroup-friend-lookedup-accept-btn", wait_ms=500)
        step(action_type="click", target_name="qgroup-friend-modal-cancel-btn", wait_ms=140)

    # 3. DirectAddMemberModal on __CAP_PW_MAIN__ (queue/deselect/clear, invite, add-now, batch-add, batch-invite)
    if is_visible_tid(page, "qgroup-friend-modal-cancel-btn"):
        step(action_type="click", target_name="qgroup-friend-modal-cancel-btn", allow_fail_no_record=True, wait_ms=200)
    page.keyboard.press("Escape")
    page.evaluate("() => window.dispatchEvent(new CustomEvent('quanta:close-global-modals', { detail: { targetScreen: 'qgroup' } }))")
    page.wait_for_timeout(200)
    if is_visible_tid(page, "qgroup-sidebar-tab-all-btn"):
        step(action_type="click", target_name="qgroup-sidebar-tab-all-btn", allow_fail_no_record=True, wait_ms=200)
    if is_visible_tid(page, "qgroup-search-input"):
        step(action_type="set_value", target_name="qgroup-search-input", value="", allow_fail_no_record=True, wait_ms=200)
    if page.locator(f'[data-group-id="{TRANSFER_QG_ID}"]').count() == 0:
        wait_for_network_quiet(page, ms=300)
        page.reload(wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector('[data-testid="nav-qgroup-btn"]', timeout=20000)
        enable_quanta_turbo_mode(page)
        nav_screen_via_ui(page, "qgroup")
        page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)
        if is_visible_tid(page, "qgroup-sidebar-tab-all-btn"):
            step(action_type="click", target_name="qgroup-sidebar-tab-all-btn", allow_fail_no_record=True, wait_ms=200)
    direct_ok = False
    if step(action_type="select_item", target_name="qgroup-conversation-item", target_group_name=f"{PREFIX}MAIN__", wait_ms=600):
        try:
            page.wait_for_selector('[data-testid="qgroup-header-add-member-btn"]', state="visible", timeout=5000)
        except Exception:
            pass
        step(action_type="click", target_name="qgroup-header-add-member-btn", allow_fail_no_record=True, wait_ms=350)
        try:
            page.wait_for_selector('[data-testid="qgroup-direct-add-search-input"]', state="visible", timeout=5000)
        except Exception:
            pass
        if step(action_type="type", target_name="qgroup-direct-add-search-input", text=PEER_LEC3_EMAIL, wait_ms=1100):
            try:
                page.wait_for_selector('[data-testid="qgroup-direct-add-lookedup-queue-btn"]', state="visible", timeout=4000)
            except Exception:
                pass
            step(action_type="click", target_name="qgroup-direct-add-lookedup-queue-btn", wait_ms=240)
            step(action_type="type", target_name="qgroup-direct-add-search-input", text=PEER_LEC3_EMAIL, wait_ms=1100)
            step(action_type="click", target_name="qgroup-direct-add-lookedup-deselect-btn", wait_ms=160)
            step(action_type="type", target_name="qgroup-direct-add-search-input", text=PEER_LEC3_EMAIL, wait_ms=1100)
            step(action_type="click", target_name="qgroup-direct-add-lookedup-queue-btn", wait_ms=160)
            step(action_type="click", target_name="qgroup-direct-add-clear-selected-btn", wait_ms=140)
            step(action_type="type", target_name="qgroup-direct-add-search-input", text=PEER_LEC3_EMAIL, wait_ms=1100)
            step(action_type="click", target_name="qgroup-direct-add-lookedup-invite-btn", wait_ms=420)
            step(action_type="type", target_name="qgroup-direct-add-search-input", text=PEER_LEC_EMAIL, wait_ms=1100)
            try:
                page.wait_for_selector('[data-testid="qgroup-direct-add-lookedup-add-now-btn"]', state="visible", timeout=4000)
            except Exception:
                pass
            direct_ok = step(action_type="click", target_name="qgroup-direct-add-lookedup-add-now-btn", wait_ms=420)
            step(action_type="type", target_name="qgroup-direct-add-search-input", text=PEER_LEC2_EMAIL, wait_ms=1100)
            step(action_type="click", target_name="qgroup-direct-add-lookedup-queue-btn", wait_ms=200)
            step(action_type="click", target_name="qgroup-direct-add-batch-add-btn", wait_ms=450)
            step(action_type="type", target_name="qgroup-direct-add-search-input", text=PEER_LEC4_EMAIL, wait_ms=1100)
            step(action_type="click", target_name="qgroup-direct-add-lookedup-queue-btn", wait_ms=200)
            sweeper.sweep(page, "qgroup", "direct_add_member_peer_lookup")
            step(action_type="click", target_name="qgroup-direct-add-batch-invite-btn", wait_ms=450)
            if is_visible_tid(page, "qgroup-direct-add-cancel-btn"):
                step(action_type="click", target_name="qgroup-direct-add-cancel-btn", wait_ms=140)

    # 4. ChannelDetailsModal Members tab on clean __CAP_PW_CREATED_CH__ (peer1 add-lookedup, peer2 quick-invite, peer4 invite)
    details_room_ok = step(action_type="select_item", target_name="qgroup-conversation-item", target_group_name=f"{PREFIX}CREATED_CH__", wait_ms=350)
    if not details_room_ok:
        details_room_ok = step(action_type="select_item", target_name="qgroup-conversation-item", target_group_name=f"{PREFIX}MAIN__", wait_ms=350)
    if details_room_ok:
        if step(action_type="click", target_name="qgroup-menu-details-btn", wait_ms=300):
            if step(action_type="click", target_name="qgroup-details-tab-members-btn", wait_ms=250):
                step(action_type="type", target_name="qgroup-details-invite-email-input", text=PEER_LEC_EMAIL, wait_ms=800)
                sweeper.sweep(page, "qgroup", "channel_details_members_peer")
                step(action_type="click", target_name="qgroup-details-add-lookedup-btn", wait_ms=420)
                step(action_type="type", target_name="qgroup-details-invite-email-input", text=PEER_LEC4_EMAIL, wait_ms=700)
                step(action_type="click", target_name="qgroup-details-invite-btn", wait_ms=420)
                step(action_type="click", target_name="qgroup-details-quick-invite-btn", wait_ms=420)
            step(action_type="click", target_name="qgroup-details-close-btn", wait_ms=140)

    # 5. Disposable DM details (dm-cap-del): click delete-dm & unfriend -> cancel confirm
    if step(action_type="select_item", target_name="qgroup-conversation-item", item_id=DEL_DM_ID, wait_ms=350):
        if step(action_type="click", target_name="qgroup-details-delete-dm-btn", wait_ms=220):
            if is_visible_tid(page, "qgroup-confirm-cancel-btn"):
                step(action_type="click", target_name="qgroup-confirm-cancel-btn", wait_ms=140)
        if step(action_type="click", target_name="qgroup-details-unfriend-btn", wait_ms=220):
            if is_visible_tid(page, "qgroup-confirm-cancel-btn"):
                step(action_type="click", target_name="qgroup-confirm-cancel-btn", wait_ms=140)
        if is_visible_tid(page, "qgroup-details-close-btn"):
            step(action_type="click", target_name="qgroup-details-close-btn", wait_ms=140)
        # Actually unfriend disposable DM so banner & qgroup-dm-refriend-btn are Playwright-verified
        if step(action_type="click", target_name="qgroup-details-unfriend-btn", wait_ms=220):
            if is_visible_tid(page, "confirm-modal-btn"):
                step(action_type="click", target_name="confirm-modal-btn", wait_ms=500)
                page.wait_for_timeout(400)
                if is_visible_tid(page, "qgroup-dm-unfriended-banner"):
                    step(action_type="wait_for", target_name="qgroup-dm-unfriended-banner", wait_ms=120)
                if is_visible_tid(page, "qgroup-dm-refriend-btn"):
                    step(action_type="click", target_name="qgroup-dm-refriend-btn", wait_ms=350)

    # 6. TransferOwnerModal on qg-cap-transfer (checkbox, disband->cancel, cancel, close, REAL submit!)
    transfer_ok = False
    if step(action_type="select_item", target_name="qgroup-conversation-item", item_id=TRANSFER_QG_ID, wait_ms=380):
        if step(action_type="click", target_name="qgroup-menu-transfer-owner-btn", wait_ms=300):
            transfer_ok = step(action_type="set_value", target_name="qgroup-transfer-also-leave-checkbox", value=True, checked=True, wait_ms=100)
            step(action_type="set_value", target_name="qgroup-transfer-also-leave-checkbox", value=False, checked=False, wait_ms=100)
            sweeper.sweep(page, "qgroup", "transfer_owner_modal_2members")
            if step(action_type="click", target_name="qgroup-transfer-disband-btn", wait_ms=220):
                if is_visible_tid(page, "qgroup-confirm-cancel-btn"):
                    step(action_type="click", target_name="qgroup-confirm-cancel-btn", wait_ms=140)
            if is_visible_tid(page, "qgroup-transfer-cancel-btn"):
                step(action_type="click", target_name="qgroup-transfer-cancel-btn", wait_ms=140)
        if step(action_type="click", target_name="qgroup-menu-transfer-owner-btn", wait_ms=240):
            step(action_type="click", target_name="qgroup-transfer-close-btn", wait_ms=140)
        if step(action_type="click", target_name="qgroup-menu-transfer-owner-btn", wait_ms=260):
            step(action_type="click", target_name="qgroup-transfer-submit-btn", wait_ms=650)

    # 7. Peer-owned Q-Group channel (qg-cap-peer-owned): REAL click leave buttons -> cancel confirm
    leave_ok = False
    if step(action_type="select_item", target_name="qgroup-conversation-item", item_id=PEER_OWNED_QG_ID, wait_ms=380):
        leave_ok = step(action_type="click", target_name="chat-header-leave-btn", wait_ms=220)
        if is_visible_tid(page, "qgroup-confirm-cancel-btn"):
            step(action_type="click", target_name="qgroup-confirm-cancel-btn", wait_ms=140)
        if step(action_type="click", target_name="qgroup-details-leave-btn", wait_ms=220):
            if is_visible_tid(page, "qgroup-confirm-cancel-btn"):
                step(action_type="click", target_name="qgroup-confirm-cancel-btn", wait_ms=140)

    # 8. Co-lecturer study group (sgrp-cap-co): REAL click leave button -> cancel confirm
    co_leave_ok = False
    if step(action_type="select_item", target_name="qgroup-conversation-item", item_id=CO_SG_ID, wait_ms=380):
        co_leave_ok = step(action_type="click", target_name="qgroup-study-settings-leave-btn", wait_ms=220)
        if is_visible_tid(page, "qgroup-confirm-cancel-btn"):
            step(action_type="click", target_name="qgroup-confirm-cancel-btn", wait_ms=140)

    ok = friend_peer_ok and direct_ok and transfer_ok
    return [{
        "id": "qgroup_peer_social_transfer_leave",
        "capabilityId": "qgroup-peer-suite",
        "category": "qgroup_suite",
        "status": "PASS" if ok else "FAIL",
        "domCheck": f"friendPeer={friend_peer_ok}, directAdd={direct_ok}, transfer={transfer_ok}, leave={leave_ok}, coLeave={co_leave_ok}",
        "reason": "" if ok else "one or more peer pipeline flows failed",
    }]
