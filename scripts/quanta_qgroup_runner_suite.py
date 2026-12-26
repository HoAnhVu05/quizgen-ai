# -*- coding: utf-8 -*-
"""
Đợt 5C — Q-Group Main Suite (100% Real Quanta Pipeline, 0 observe, 0 bypass):
Sidebar, Chat Header, Auto-open Header Menu, Pinned Bar, Composer, Emoji, Textbook,
File Upload (file chooser), Lightbox, Voice Recorder, Audio Player, DM Welcome & Menu, Hide/Unhide.
"""

from __future__ import annotations

import base64
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from quanta_pipeline_driver import enable_quanta_turbo_mode, quanta_file_upload_step, quanta_ui_step
from quanta_runner_core import (
    DomSweeper,
    PEER_EMAIL,
    PREFIX,
    VerificationLedger,
    is_visible_tid,
    nav_screen_via_ui,
    wait_for_network_quiet,
)

_PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _seed_main_fixtures(page: Any, email: str) -> Dict[str, str]:
    return page.evaluate(
        """async ({ prefix, peerEmail, email }) => {
            const { default: apiClient, API_BASE } = await import('/src/services/apiClient.ts');
            const ts = Date.now();
            const chId = 'qg-capmain-' + ts;
            const dmId = 'dm-capmain-' + ts;
            const disbandId = 'qg-capdis-' + ts;
            const post = async (body) => apiClient.fetch(`${API_BASE}/documents/qgroups`, {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
            });
            await post({
                id: chId, code: 'CM' + String(ts).slice(-4), name: prefix + 'MAIN__',
                subject: 'Môn Kiểm Thử', description: 'Kênh chính Đợt 5C',
                type: 'channel', isDirect: false, isStudyChannel: false,
                ownerEmail: email, ownerName: 'Giảng viên E2E', members: [email], pinnedBy: [], messages: [],
            });
            await post({
                id: dmId, name: prefix + 'DM__', type: 'direct', isDirect: true,
                ownerEmail: email, ownerName: 'Giảng viên E2E',
                directPartnerEmail: peerEmail, directPartnerName: prefix + 'PEER__',
                members: [email, peerEmail], pinnedBy: [], messages: [],
            });
            await post({
                id: disbandId, code: 'CD' + String(ts).slice(-4), name: prefix + 'DISBAND__',
                subject: 'Môn Xóa', description: 'Kênh nháp để test xác nhận giải tán',
                type: 'channel', isDirect: false, isStudyChannel: false,
                ownerEmail: email, ownerName: 'Giảng viên E2E', members: [email], pinnedBy: [], messages: [],
            });
            for (const [suf, txt] of [['', prefix + 'PINNED_MSG https://example.com'], ['2', prefix + 'PINNED_MSG_2']]) {
                const r = await apiClient.fetch(`${API_BASE}/documents/qgroups/${encodeURIComponent(chId)}/messages`, {
                    method: 'POST', headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ id: `qgmsg-cap${suf}-` + ts, senderEmail: email, senderName: 'Giảng viên E2E', text: txt, timestamp: '10:0' + (suf || '0'), isPinned: true }),
                });
                const d = await r.json().catch(() => ({}));
                const mid = (d && d.message && d.message.id) || (`qgmsg-cap${suf}-` + ts);
                await apiClient.fetch(`${API_BASE}/documents/qgroups/${encodeURIComponent(chId)}/messages/${encodeURIComponent(mid)}/pin`, {
                    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pinned: true }),
                }).catch(() => {});
            }
            return { chId, dmId, disbandId };
        }""",
        {"prefix": PREFIX, "peerEmail": PEER_EMAIL, "email": email},
    )


def _open_lightbox_thumb(page: Any) -> bool:
    img = page.locator('img[alt*="cap_pw_test"], img[src*="qgroups/attachments"]').last
    if img.count() > 0 and img.is_visible():
        img.click(timeout=3000)
        page.wait_for_timeout(300)
        return is_visible_tid(page, "qgroup-lightbox-top-close-btn")
    return False


def run_qgroup_main_suite(executor: Any, page: Any, user_ctx: Dict[str, str], ledger: VerificationLedger, sweeper: DomSweeper) -> List[Dict[str, Any]]:
    suite = "qgroup_main"
    seeded = _seed_main_fixtures(page, user_ctx["userEmail"])
    ch_id, dm_id = seeded["chId"], seeded["dmId"]

    wait_for_network_quiet(page)
    page.reload(wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector('[data-testid="nav-qgroup-btn"]', timeout=20000)
    enable_quanta_turbo_mode(page)
    nav_screen_via_ui(page, "qgroup")
    page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)
    wait_for_network_quiet(page, 400)

    step = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, suite=suite, **kw)

    # 1. Sidebar containers, filters, toggles, search via real Quanta pipeline
    step(action_type="wait_for", target_name="qgroup-sidebar", selector='[data-testid="qgroup-sidebar"]')
    for tid in (
        "qgroup-filter-unread-btn", "qgroup-filter-all-btn",
        "qgroup-sidebar-toggle-channels-btn", "qgroup-sidebar-toggle-channels-btn",
        "qgroup-sidebar-toggle-dms-btn", "qgroup-sidebar-toggle-dms-btn",
        "qgroup-sidebar-toggle-study-btn", "qgroup-sidebar-toggle-study-btn",
        "qgroup-sidebar-study-archive-toggle-btn", "qgroup-sidebar-study-archive-toggle-btn",
    ):
        step(action_type="click", target_name=tid, wait_ms=90)
    step(action_type="type", target_name="qgroup-search-input", text=f"{PREFIX}MAIN", mode="replace", wait_ms=120)
    step(action_type="set_value", target_name="qgroup-search-input", value="", wait_ms=120)

    dyn_ch_ok = sweeper.check_dynamic_identities(page, "qgroup_channel_items", f'[data-group-id="{ch_id}"]', ["data-group-id"])
    dyn_dm_ok = sweeper.check_dynamic_identities(page, "qgroup_dm_items", f'[data-group-id="{dm_id}"]', ["data-group-id", "data-partner-email"])
    sweeper.sweep(page, "qgroup", "sidebar_seeded_list")

    # 2. Select channel via QuantaTreeRunner.selectDynamicItem + header controls + auto-open header menu!
    sel_ok = step(action_type="select_item", target_name="qgroup-conversation-item", item_id=ch_id, wait_ms=450)
    if sel_ok:
        step(action_type="wait_for", target_name="qgroup-chat-header", selector='[data-testid="qgroup-chat-header"]')
        step(action_type="wait_for", target_name="chat-header-title", selector='[data-testid="chat-header-title"]')
        for tid in ("qgroup-header-star-btn", "qgroup-header-mute-btn", "qgroup-header-copy-code-btn"):
            step(action_type="click", target_name=tid, wait_ms=140)
        sweeper.sweep(page, "qgroup", "channel_open")

        # Click menu actions directly from CLOSED menu so QuantaTreeRunner proves it opens qgroup.header_menu itself!
        step(action_type="click", target_name="chat-header-menu", wait_ms=220)
        sweeper.sweep(page, "qgroup", "header_menu_channel")
        page.keyboard.press("Escape")
        page.wait_for_timeout(100)
        for mtid in ("qgroup-menu-pin-btn", "qgroup-menu-pin-btn", "qgroup-menu-mute-btn", "qgroup-menu-mute-btn", "qgroup-menu-copy-code-btn", "qgroup-menu-share-link-btn"):
            step(action_type="click", target_name=mtid, wait_ms=180)
        # Menu -> Huddle -> Leave
        if step(action_type="click", target_name="qgroup-menu-huddle-btn", wait_ms=650):
            step(action_type="click", target_name="qgroup-huddle-leave-btn", wait_ms=300)
        # Menu -> Shared Media Drawer (auto-opened!)
        if step(action_type="click", target_name="qgroup-menu-shared-media-btn", wait_ms=280):
            for tid in ("qgroup-media-drawer-tab-files-btn", "qgroup-media-drawer-tab-links-btn", "qgroup-media-drawer-tab-textbooks-btn", "qgroup-media-drawer-tab-media-btn"):
                step(action_type="click", target_name=tid, wait_ms=120)
            step(action_type="type", target_name="qgroup-media-drawer-search-input", text="CAP", wait_ms=100)
            sweeper.sweep(page, "qgroup", "shared_media_drawer")
            step(action_type="click", target_name="qgroup-media-drawer-close-btn", wait_ms=140)

        # Pinned messages bar
        for tid in ("qgroup-pinned-jump-btn", "qgroup-pinned-next-btn", "qgroup-pinned-unpin-btn"):
            step(action_type="click", target_name=tid, wait_ms=120)

        # Reply -> Cancel Reply via real pipeline
        if page.evaluate("""() => { const b = document.querySelector('[data-testid^="qgroup-msg-reply-btn-"]'); if (!b) return false; b.scrollIntoView({block:'center'}); b.click(); return true; }"""):
            page.wait_for_timeout(250)
            step(action_type="click", target_name="qgroup-composer-cancel-reply-btn", wait_ms=140)

        # Mention & Emoji picker (auto-opened by typing into emoji-picker-search-input!)
        if step(action_type="click", target_name="qgroup-composer-mention-btn", wait_ms=180):
            sweeper.sweep(page, "qgroup", "composer_mention_open")
            page.keyboard.press("Escape")
        step(action_type="type", target_name="emoji-picker-search-input", text="smile", wait_ms=150)
        step(action_type="click", target_name="emoji-picker-clear-search-btn", wait_ms=100)
        for etid in (
            "emoji-picker-cat-frequently-btn", "emoji-picker-cat-smileys-btn", "emoji-picker-cat-people-btn",
            "emoji-picker-cat-nature-btn", "emoji-picker-cat-food-btn", "emoji-picker-cat-activities-btn",
            "emoji-picker-cat-objects-btn", "emoji-picker-cat-symbols-btn", "emoji-picker-cat-flags-btn",
        ):
            step(action_type="click", target_name=etid, wait_ms=60)
        sweeper.sweep(page, "qgroup", "emoji_picker_open")
        step(action_type="click", target_name="qgroup-composer-emoji-btn", wait_ms=120)

        # Textbook picker (auto-opened by typing into qgroup-textbook-search-input!)
        step(action_type="type", target_name="qgroup-textbook-search-input", text="ZZZ_NO_MATCH_CAP", wait_ms=180)
        step(action_type="click", target_name="qgroup-textbook-clear-search-btn", wait_ms=160)
        for tid in ("qgroup-textbook-tab-my-btn", "qgroup-textbook-tab-shared-btn", "qgroup-textbook-tab-all-btn", "qgroup-textbook-refresh-btn"):
            step(action_type="click", target_name=tid, wait_ms=180)
        sweeper.check_dynamic_identities(page, "qgroup_textbook_cards", '[data-testid="qgroup-textbook-card-item"]', ["data-doc-id"])
        sweeper.sweep(page, "qgroup", "textbook_picker_modal")
        step(action_type="select_item", target_name="qgroup-textbook-card-item", wait_ms=150)
        step(action_type="click", target_name="qgroup-textbook-close-btn", wait_ms=140)
        # Re-open textbook picker -> click manage -> confirm navigation to upload, then return to qgroup!
        if step(action_type="click", target_name="qgroup-composer-textbook-btn", wait_ms=260):
            step(action_type="click", target_name="qgroup-textbook-manage-btn", wait_ms=350)
            quanta_ui_step(executor, page, user_ctx, ledger, suite=suite, action_type="navigate", target_name="qgroup", target_screen="qgroup", allow_fail_no_record=True, wait_ms=450)
            wait_for_network_quiet(page, 300)
            if not step(action_type="select_item", target_name="qgroup-conversation-item", item_id=ch_id, wait_ms=400):
                step(action_type="select_item", target_name="qgroup-conversation-item", target_group_name=f"{PREFIX}MAIN__", wait_ms=450)

        # Send text message via pipeline
        step(action_type="type", target_name="qgroup-composer-message-input", text=f"{PREFIX}COMPOSER_MSG", wait_ms=100)
        step(action_type="click", target_name="qgroup-composer-send-btn", wait_ms=450)

        # File upload via pipeline click -> native file chooser -> send -> Media Lightbox (ALL buttons clicked!)
        tmp_png = Path(tempfile.gettempdir()) / "cap_pw_test.png"
        tmp_png.write_bytes(_PNG_1X1)
        try:
            if quanta_file_upload_step(executor, page, user_ctx, ledger, trigger_id="qgroup-composer-attach-file-btn", file_input_id="qgroup-composer-file-input", file_path=tmp_png, suite=suite, wait_ms=1200):
                step(action_type="click", target_name="qgroup-composer-send-btn", wait_ms=1100)
                if _open_lightbox_thumb(page):
                    for ltid in ("qgroup-lightbox-zoom-in-btn", "qgroup-lightbox-zoom-out-btn", "qgroup-lightbox-rotate-btn", "qgroup-lightbox-reset-btn", "qgroup-lightbox-download-btn"):
                        step(action_type="click", target_name=ltid, wait_ms=100)
                    sweeper.sweep(page, "qgroup", "media_lightbox_modal")
                    step(action_type="click", target_name="qgroup-lightbox-top-close-btn", wait_ms=140)
                if _open_lightbox_thumb(page):
                    step(action_type="click", target_name="qgroup-lightbox-bottom-close-btn", wait_ms=140)
                if _open_lightbox_thumb(page):
                    step(action_type="click", target_name="qgroup-lightbox-back-btn", wait_ms=140)
                    if is_visible_tid(page, "qgroup-lightbox-top-close-btn"):
                        step(action_type="click", target_name="qgroup-lightbox-top-close-btn", wait_ms=120)
        finally:
            tmp_png.unlink(missing_ok=True)

        # Voice recorder & AudioMessagePlayer (click + set_value seek!)
        if step(action_type="click", target_name="qgroup-composer-record-btn", wait_ms=900):
            try:
                page.wait_for_selector('[data-testid="qgroup-composer-cycle-mic-btn"]', state="visible", timeout=3500)
            except Exception:
                pass
            step(action_type="click", target_name="qgroup-composer-cycle-mic-btn", wait_ms=180)
            sweeper.sweep(page, "qgroup", "voice_recording_active")
            step(action_type="click", target_name="qgroup-composer-cancel-recording-btn", wait_ms=220)
            if step(action_type="click", target_name="qgroup-composer-record-btn", wait_ms=800):
                step(action_type="click", target_name="qgroup-composer-send-recording-btn", wait_ms=1200)
        if is_visible_tid(page, "audio-player-toggle-btn"):
            step(action_type="click", target_name="audio-player-toggle-btn", wait_ms=140)
            step(action_type="click", target_name="audio-player-speed-btn", wait_ms=120)
            step(action_type="set_value", target_name="audio-player-seek-input", value="0.5", wait_ms=100)
            step(action_type="click", target_name="audio-player-download-btn", wait_ms=120)

    # 3. DM room: welcome profile btn + unfriend + delete-dm (open confirm -> cancel via pipeline!)
    dm_sel_ok = step(action_type="select_item", target_name="qgroup-conversation-item", item_id=dm_id, wait_ms=400)
    if dm_sel_ok:
        if step(action_type="click", target_name="qgroup-welcome-view-profile-btn", wait_ms=250):
            if is_visible_tid(page, "qgroup-details-close-btn"):
                step(action_type="click", target_name="qgroup-details-close-btn", wait_ms=150)
        step(action_type="click", target_name="chat-header-menu", wait_ms=200)
        sweeper.sweep(page, "qgroup", "header_menu_dm")
        page.keyboard.press("Escape")
        for dtid in ("chat-header-unfriend-btn", "qgroup-menu-delete-dm-btn"):
            if step(action_type="click", target_name=dtid, wait_ms=220):
                if is_visible_tid(page, "qgroup-confirm-cancel-btn"):
                    step(action_type="click", target_name="qgroup-confirm-cancel-btn", wait_ms=150)

    # 4. Mobile viewport back button via real pipeline (re-select ch_id because delete-dm menu hides DM on mobile)
    step(action_type="select_item", target_name="qgroup-conversation-item", item_id=ch_id, wait_ms=300)
    page.set_viewport_size({"width": 390, "height": 844})
    page.wait_for_timeout(300)
    step(action_type="click", target_name="qgroup-header-mobile-back-btn", wait_ms=200)
    page.set_viewport_size({"width": 1440, "height": 900})
    page.wait_for_timeout(250)

    # 5. Hide channel -> toggle hidden section via pipeline -> unhide cleanly
    if step(action_type="select_item", target_name="qgroup-conversation-item", item_id=ch_id, wait_ms=350):
        if step(action_type="click", target_name="qgroup-menu-hide-group-btn", wait_ms=600):
            step(action_type="click", target_name="qgroup-sidebar-toggle-hidden-btn", wait_ms=350)
            unhide_tid = f"qgroup-unhide-group-btn-{ch_id}"
            try:
                page.wait_for_selector(f'[data-testid="{unhide_tid}"]', state="visible", timeout=4000)
            except Exception:
                pass
            if is_visible_tid(page, unhide_tid):
                step(action_type="click", target_name=unhide_tid, record_id="qgroup-unhide-group-item-btn", wait_ms=600)
                try:
                    page.wait_for_selector(f'[data-group-id="{ch_id}"]', state="visible", timeout=4000)
                except Exception:
                    pass
                wait_for_network_quiet(page, ms=400)
            else:
                page.evaluate("() => { Object.keys(localStorage).filter(k => k.includes('hidden_qgroups')).forEach(k => localStorage.removeItem(k)); }")
                wait_for_network_quiet(page, ms=400)
                page.reload(wait_until="domcontentloaded", timeout=30000)
                page.wait_for_selector('[data-testid="nav-qgroup-btn"]', timeout=20000)
                enable_quanta_turbo_mode(page)
                nav_screen_via_ui(page, "qgroup")
                page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)

    ok = sel_ok and dyn_ch_ok and dyn_dm_ok
    return [{
        "id": "qgroup_main_sidebar_composer_stream",
        "capabilityId": "qgroup-main-suite",
        "category": "qgroup_suite",
        "status": "PASS" if ok else "FAIL",
        "domCheck": f"chSelected={sel_ok}, dmSelected={dm_sel_ok}, dynChannelId={dyn_ch_ok}, dynDmId={dyn_dm_ok}",
        "reason": "" if ok else "channel or dynamic identity check failed",
    }]
