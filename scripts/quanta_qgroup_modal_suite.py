# -*- coding: utf-8 -*-
"""
Đợt 5C — Q-Group Modals & Huddle Suite (100% Real Quanta Pipeline, 0 observe, 0 bypass):
CreateOrJoinGroupModal (real create + real join CAPJOIN1), FriendModal, InvitationsPanel,
DirectAddMemberModal, ChannelDetailsModal (real save + readonly checks), ChannelSettingsModal
(auto-opened via fixed qgroup.settings_modal zone + real save), Huddle + MiniBar, InviteLinkModal
(real join CAPINV1), QGroupConfirmModal (cancel + real disband on __CAP_PW_DISBAND__).
"""

from __future__ import annotations

from typing import Any, Dict, List

from quanta_dot5b_seed import INVLINK_QG_CODE, JOINABLE_QG_CODE, PEER_OWNED_QG_CODE, TRANSFER_QG_ID
from quanta_pipeline_driver import enable_quanta_turbo_mode, quanta_ui_step
from quanta_runner_core import DomSweeper, PREFIX, VerificationLedger, is_visible_tid, nav_screen_via_ui, wait_for_network_quiet


def run_qgroup_modal_suite(executor: Any, page: Any, user_ctx: Dict[str, str], ledger: VerificationLedger, sweeper: DomSweeper) -> List[Dict[str, Any]]:
    suite = "qgroup_modals"
    nav_screen_via_ui(page, "qgroup")
    page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)
    step = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, suite=suite, **kw)

    # 1. CreateOrJoinGroupModal: auto-open from closed state -> real CREATE -> real JOIN CAPJOIN1!
    create_ok = step(action_type="type", target_name="qgroup-create-name-input", text=f"{PREFIX}CREATED_CH__", wait_ms=150)
    if create_ok:
        step(action_type="click", target_name="qgroup-create-tab-create-btn", wait_ms=100)
        step(action_type="type", target_name="qgroup-create-dept-input", text="CNTT", wait_ms=80)
        step(action_type="type", target_name="qgroup-create-desc-input", text="Mô tả kiểm thử 5C", wait_ms=80)
        step(action_type="type", target_name="qgroup-create-member-search-input", text="nonexistent_cap@test.local", wait_ms=250)
        step(action_type="click", target_name="qgroup-create-clear-member-search-btn", wait_ms=100)
        sweeper.sweep(page, "qgroup", "create_group_modal_create_tab")
        step(action_type="click", target_name="qgroup-create-submit-btn", wait_ms=750)
    # Re-open -> JOIN tab -> real join CAPJOIN1
    if step(action_type="click", target_name="qgroup-create-group-btn", wait_ms=250):
        if step(action_type="click", target_name="qgroup-create-tab-join-btn", wait_ms=180):
            step(action_type="type", target_name="qgroup-join-code-input", text=JOINABLE_QG_CODE, wait_ms=100)
            sweeper.sweep(page, "qgroup", "create_group_modal_join_tab")
            step(action_type="click", target_name="qgroup-join-submit-btn", wait_ms=750)
    if is_visible_tid(page, "qgroup-create-modal-cancel-btn"):
        step(action_type="click", target_name="qgroup-create-modal-cancel-btn", wait_ms=120)
    else:
        if step(action_type="click", target_name="qgroup-create-group-btn", wait_ms=220):
            step(action_type="click", target_name="qgroup-create-modal-cancel-btn", wait_ms=120)
    for trig, close_id in (
        ("qgroup-sidebar-create-channel-btn", "qgroup-create-modal-close-btn"),
        ("qgroup-sidebar-add-dm-btn", "qgroup-friend-modal-close-btn"),
    ):
        if step(action_type="click", target_name=trig, wait_ms=220):
            step(action_type="click", target_name=close_id, wait_ms=120)

    # 2. FriendModal (auto-opened via type into qgroup-friend-search-input!)
    friend_ok = step(action_type="type", target_name="qgroup-friend-search-input", text="nonexistent_cap@test.local", wait_ms=300)
    if friend_ok:
        step(action_type="click", target_name="qgroup-friend-clear-search-btn", wait_ms=120)
        sweeper.sweep(page, "qgroup", "friend_modal")
        step(action_type="click", target_name="qgroup-friend-modal-cancel-btn", wait_ms=140)
    step(action_type="click", target_name="qgroup-add-friend-btn", wait_ms=220)
    step(action_type="click", target_name="qgroup-friend-modal-close-btn", wait_ms=140)

    # 3. InvitationsPanel
    inv_ok = step(action_type="click", target_name="qgroup-filter-invitations-btn", wait_ms=260)
    if inv_ok:
        for tid in ("qgroup-invite-tab-sent-btn", "qgroup-invite-tab-accepted-btn", "qgroup-invite-tab-received-btn"):
            step(action_type="click", target_name=tid, wait_ms=120)
        sweeper.sweep(page, "qgroup", "invitations_panel")
        step(action_type="click", target_name="qgroup-invite-back-btn", wait_ms=140)
    step(action_type="click", target_name="qgroup-filter-all-btn", wait_ms=140)

    # 4. Select main isolated channel via pipeline
    ch_ok = step(action_type="select_item", target_name="qgroup-conversation-item", target_group_name=f"{PREFIX}MAIN__", wait_ms=380)
    details_ok = False
    settings_ok = False
    huddle_ok = False
    if ch_ok:
        # DirectAddMemberModal (auto-open via search input!)
        if step(action_type="type", target_name="qgroup-direct-add-search-input", text="nonexistent_cap@test.local", wait_ms=280):
            step(action_type="click", target_name="qgroup-direct-add-clear-search-btn", wait_ms=120)
            sweeper.sweep(page, "qgroup", "direct_add_member_modal")
            step(action_type="click", target_name="qgroup-direct-add-cancel-btn", wait_ms=120)
        if step(action_type="click", target_name="qgroup-header-add-member-btn", wait_ms=200):
            step(action_type="click", target_name="qgroup-direct-add-close-btn", wait_ms=120)

        # ChannelDetailsModal (auto-open from closed menu via typing into qgroup-details-name-input!)
        details_ok = step(action_type="type", target_name="qgroup-details-name-input", text=f"{PREFIX}MAIN__", wait_ms=120)
        if details_ok:
            step(action_type="click", target_name="qgroup-details-tab-about-btn", wait_ms=120)
            step(action_type="type", target_name="qgroup-details-dept-input", text="CNTT-5C", wait_ms=100)
            step(action_type="type", target_name="qgroup-details-desc-input", text="Kênh chính cập nhật 5C", wait_ms=100)
            step(action_type="set_value", target_name="qgroup-details-policy-select", value="open", wait_ms=100)
            step(action_type="wait_for", target_name="qgroup-details-code-input", selector='[data-testid="qgroup-details-code-input"]', check_readonly=True)
            step(action_type="wait_for", target_name="qgroup-details-owner-input", selector='[data-testid="qgroup-details-owner-input"]', check_readonly=True)
            step(action_type="click", target_name="qgroup-details-copy-code-btn", wait_ms=120)
            step(action_type="click", target_name="qgroup-details-save-btn", wait_ms=450)
            step(action_type="click", target_name="qgroup-details-tab-members-btn", wait_ms=150)
            sweeper.sweep(page, "qgroup", "channel_details_modal")
            step(action_type="click", target_name="qgroup-details-tab-about-btn", wait_ms=100)
            step(action_type="click", target_name="qgroup-details-close-btn", wait_ms=150)

        # ChannelSettingsModal (auto-open via FIXED qgroup.settings_modal -> header_menu -> qgroup-menu-channel-settings-btn!)
        settings_ok = step(action_type="type", target_name="qgroup-settings-name-input", text=f"{PREFIX}MAIN__", wait_ms=120)
        if settings_ok:
            step(action_type="type", target_name="qgroup-settings-dept-input", text="CNTT-SET", wait_ms=100)
            step(action_type="type", target_name="qgroup-settings-desc-input", text="Cài đặt kênh 5C", wait_ms=100)
            for rid in ("qgroup-settings-policy-approval-radio", "qgroup-settings-policy-invite-radio", "qgroup-settings-policy-open-radio"):
                step(action_type="click", target_name=rid, wait_ms=90)
            sweeper.sweep(page, "qgroup", "channel_settings_modal")
            step(action_type="click", target_name="qgroup-settings-save-btn", wait_ms=450)
            if is_visible_tid(page, "qgroup-settings-cancel-btn"):
                step(action_type="click", target_name="qgroup-settings-cancel-btn", wait_ms=120)
            else:
                step(action_type="click", target_name="qgroup-menu-channel-settings-btn", wait_ms=220)
                step(action_type="click", target_name="qgroup-settings-cancel-btn", wait_ms=120)
            step(action_type="click", target_name="qgroup-menu-channel-settings-btn", wait_ms=220)
            step(action_type="click", target_name="qgroup-settings-close-btn", wait_ms=140)

        # Settings -> TransferOwner trigger on 2-member transfer channel
        if step(action_type="select_item", target_name="qgroup-conversation-item", item_id=TRANSFER_QG_ID, wait_ms=350):
            if step(action_type="click", target_name="qgroup-settings-transfer-owner-btn", wait_ms=260):
                if is_visible_tid(page, "qgroup-transfer-cancel-btn"):
                    step(action_type="click", target_name="qgroup-transfer-cancel-btn", wait_ms=140)
            step(action_type="select_item", target_name="qgroup-conversation-item", item_id=None, target_group_name=f"{PREFIX}MAIN__", wait_ms=300)

        # HuddleCallModal + HuddleMiniBar (pass 1: expand & leave; pass 2: mini-bar direct leave)
        if step(action_type="click", target_name="qgroup-header-huddle-btn", wait_ms=850):
            huddle_ok = True
            step(action_type="click", target_name="qgroup-huddle-toggle-mute-btn", wait_ms=180)
            step(action_type="set_value", target_name="qgroup-huddle-mic-select", value="default", wait_ms=120)
            sweeper.sweep(page, "qgroup", "huddle_call_modal")
            if step(action_type="click", target_name="qgroup-huddle-mini-mute-btn", wait_ms=220):
                sweeper.sweep(page, "qgroup", "huddle_mini_bar")
                step(action_type="click", target_name="qgroup-huddle-mini-expand-btn", wait_ms=220)
            step(action_type="click", target_name="qgroup-huddle-leave-btn", wait_ms=380)
        if step(action_type="click", target_name="qgroup-header-huddle-btn", wait_ms=650):
            if step(action_type="click", target_name="qgroup-huddle-minimize-btn", wait_ms=240):
                step(action_type="click", target_name="qgroup-huddle-mini-leave-btn", wait_ms=380)

        # GroupInviteLinkModal: REAL join on CAPINV1, cancel + close on CAPOWN1
        cur_url = page.url.split("?")[0].rstrip("/")
        wait_for_network_quiet(page, 300)
        page.goto(f"{cur_url}/?joinGroup={INVLINK_QG_CODE}", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector('[data-testid="group-invite-link-modal"]', timeout=10000)
        enable_quanta_turbo_mode(page)
        step(action_type="wait_for", target_name="group-invite-link-modal", selector='[data-testid="group-invite-link-modal"]')
        sweeper.sweep(page, "qgroup", "group_invite_link_modal")
        step(action_type="click", target_name="group-invite-join-btn", wait_ms=650)

        wait_for_network_quiet(page, 300)
        page.goto(f"{cur_url}/?joinGroup={PEER_OWNED_QG_CODE}", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector('[data-testid="group-invite-link-modal"]', timeout=10000)
        enable_quanta_turbo_mode(page)
        step(action_type="click", target_name="group-invite-cancel-btn", wait_ms=180)

        wait_for_network_quiet(page, 300)
        page.goto(f"{cur_url}/?joinGroup={PEER_OWNED_QG_CODE}", wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector('[data-testid="group-invite-link-modal"]', timeout=10000)
        enable_quanta_turbo_mode(page)
        step(action_type="click", target_name="group-invite-close-btn", wait_ms=180)

        nav_screen_via_ui(page, "qgroup")
        page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)

    # 5. Disposable __CAP_PW_DISBAND__: details-disband, settings-disband, menu-disband (cancel + real confirm!)
    confirm_ok = False
    if step(action_type="select_item", target_name="qgroup-conversation-item", target_group_name=f"{PREFIX}DISBAND__", wait_ms=350):
        if step(action_type="click", target_name="qgroup-details-disband-btn", wait_ms=220):
            if is_visible_tid(page, "qgroup-confirm-cancel-btn"):
                step(action_type="click", target_name="qgroup-confirm-cancel-btn", wait_ms=140)
        if step(action_type="click", target_name="qgroup-settings-disband-btn", wait_ms=220):
            if is_visible_tid(page, "qgroup-confirm-cancel-btn"):
                step(action_type="click", target_name="qgroup-confirm-cancel-btn", wait_ms=140)
        if step(action_type="click", target_name="qgroup-menu-disband-group-btn", wait_ms=220):
            sweeper.sweep(page, "qgroup", "qgroup_confirm_modal")
            confirm_ok = step(action_type="click", target_name="qgroup-confirm-cancel-btn", wait_ms=160)
        if step(action_type="click", target_name="qgroup-menu-disband-group-btn", wait_ms=220):
            step(action_type="click", target_name="confirm-modal-btn", wait_ms=450)

    ok = create_ok and friend_ok and inv_ok and ch_ok and details_ok and settings_ok
    return [{
        "id": "qgroup_modals_and_huddle",
        "capabilityId": "qgroup-modals-suite",
        "category": "qgroup_suite",
        "status": "PASS" if ok else "FAIL",
        "domCheck": f"create={create_ok}, friend={friend_ok}, inv={inv_ok}, details={details_ok}, settings={settings_ok}, huddle={huddle_ok}, confirm={confirm_ok}",
        "reason": "" if ok else "one or more modal pipeline flows failed",
    }]
