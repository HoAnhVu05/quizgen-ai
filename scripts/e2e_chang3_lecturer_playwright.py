# -*- coding: utf-8 -*-
"""
Chặng 3 Real Chromium Playwright E2E Suite (Lecturer Screens, Unified Q-Group Study Groups,
DB Reload Persistence, React Draft & Ghost Glass [data-quanta-ghost-overlay="true"]).
Chạy trực tiếp trên app Vite dev tại http://localhost:3000 + backend 12 Docker services + PostgreSQL thật.
Tự động dọn sạch dữ liệu test sau khi hoàn tất.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from typing import Any, Dict, List

from playwright.sync_api import sync_playwright

BASE_URL = os.getenv("QUIZGEN_E2E_URL", "http://localhost:3000")
USER_EMAIL = os.getenv("QUIZGEN_E2E_EMAIL", "lecturer@vnu.edu.vn")
USER_PASS = os.getenv("QUIZGEN_E2E_PASS", "academic123")


def _pg_cleanup(study_names: List[str]) -> None:
    for name in study_names:
        safe = name.replace("'", "''")
        sql = (
            f"DELETE FROM student.study_group_announcements WHERE group_id IN (SELECT id FROM student.study_groups WHERE name='{safe}');"
            f"DELETE FROM student.study_group_messages WHERE group_id IN (SELECT id FROM student.study_groups WHERE name='{safe}');"
            f"DELETE FROM student.study_group_members WHERE group_id IN (SELECT id FROM student.study_groups WHERE name='{safe}');"
            f"DELETE FROM student.study_groups WHERE name='{safe}';"
            f"DELETE FROM social.qgroups WHERE payload->>'name'='{safe}';"
        )
        subprocess.run(
            ["docker", "exec", "quizgen-postgres", "psql", "-U", "quizgen", "-d", "quizgen_db", "-c", sql],
            capture_output=True,
            text=True,
        )


def main() -> int:
    results: List[Dict[str, Any]] = []
    test_names_to_clean = ["__CH3_PW_CLASS__", "__CH3_COPILOT_SG__"]
    page_errors: List[str] = []
    http_500s: List[str] = []

    def rec(name: str, ok: bool, detail: str) -> None:
        results.append({"name": name, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name} -> {detail}", flush=True)

    _pg_cleanup(test_names_to_clean)

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()

            page.on("pageerror", lambda err: page_errors.append(str(err)))
            page.on(
                "response",
                lambda res: http_500s.append(f"{res.status} {res.url}") if res.status >= 500 else None,
            )

            # 1. Login on real LoginScreen
            page.goto(BASE_URL, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#login-email", timeout=20000)
            page.fill("#login-email", USER_EMAIL)
            page.fill("#login-password", USER_PASS)
            page.click('[data-testid="login-submit-btn"]')
            page.wait_for_selector('[data-testid="nav-qgroup-btn"]', timeout=20000)
            rec("login_real_ui", True, f"Signed in as {USER_EMAIL}")

            # 2. Sweep all 7 Lecturer screens via Sidebar
            lecturer_screens = [
                ("nav-dashboard-btn", "dashboard"),
                ("nav-qgroup-btn", "qgroup"),
                ("nav-forum-btn", "forum"),
                ("nav-upload-btn", "upload"),
                ("nav-generate-btn", "generate"),
                ("nav-review-btn", "review"),
                ("nav-bank-btn", "bank"),
            ]
            swept = []
            for testid, label in lecturer_screens:
                btn = page.locator(f'[data-testid="{testid}"]')
                if not btn.is_visible():
                    # Mở group Quy trình Tạo Đề Thi nếu đang thu gọn
                    wf_toggle = page.locator('[data-testid="sidebar-workflow-toggle-btn"]')
                    if wf_toggle.is_visible():
                        wf_toggle.click()
                        page.wait_for_timeout(200)
                btn.click()
                page.wait_for_timeout(450)
                swept.append(label)
            rec("sweep_7_lecturer_screens", len(swept) == 7, f"screens={swept}")

            # 3. Unified Q-Group Study Group UI (Header button, Create Modal, NO redundant bar, 3-dot hover menu, 3-tab ChannelDetails-matched modal, DB Reload Sync, Delete)
            page.click('[data-testid="nav-qgroup-btn"]')
            page.wait_for_selector('[data-testid="qgroup-header-create-study-btn"]', timeout=15000)
            hdr_study_vis = page.locator('[data-testid="qgroup-header-create-study-btn"]').is_visible()
            hdr_chan_vis = page.locator('[data-testid="qgroup-create-group-btn"]').is_visible()
            hdr_dm_vis = page.locator('[data-testid="qgroup-add-friend-btn"]').is_visible()
            rec(
                "qgroup_header_3_buttons",
                hdr_study_vis and hdr_chan_vis and hdr_dm_vis,
                f"dm={hdr_dm_vis}, channel={hdr_chan_vis}, study={hdr_study_vis}",
            )

            # Create study group via header button -> modal (NOT legacy screen)
            page.click('[data-testid="qgroup-header-create-study-btn"]')
            page.wait_for_selector('[data-testid="qgroup-study-modal"]', timeout=10000)
            page.fill('[data-testid="qgroup-study-create-name-input"]', "__CH3_PW_CLASS__")
            page.fill('[data-testid="qgroup-study-create-subject-input"]', "Toán rời rạc E2E")
            page.click('[data-testid="qgroup-study-create-submit-btn"]')
            page.locator('[data-testid="qgroup-sidebar-study-item-btn"]', has_text="__CH3_PW_CLASS__").wait_for(
                state="visible", timeout=15000
            )
            page.wait_for_timeout(500)

            legacy_bar_cnt = page.locator('[data-testid="qgroup-study-workspace-bar"]').count()
            legacy_scr_cnt = page.locator('[data-testid="lecturer-sg-refresh-btn"]').count()
            rec(
                "qgroup_create_study_no_bar_no_legacy",
                legacy_bar_cnt == 0 and legacy_scr_cnt == 0,
                f"workspaceBar={legacy_bar_cnt}, legacyScreen={legacy_scr_cnt}",
            )

            # Hover StudyGroupSidebarItem -> verify 3-dot hover button appears
            study_row = page.locator('[data-testid="qgroup-sidebar-study-item-btn"]', has_text="__CH3_PW_CLASS__")
            study_row.hover()
            sg_id = study_row.get_attribute("data-study-group-id") or ""
            menu_btn = page.locator(f'[data-testid="qgroup-conv-study-menu-btn-{sg_id}"]')
            hover_menu_ok = bool(sg_id) and menu_btn.count() == 1
            menu_btn.click(force=True)
            page.wait_for_timeout(200)
            details_menu_vis = page.locator('[data-testid^="qgroup-conv-study-details-btn-"]').first.is_visible()
            rec(
                "qgroup_study_hover_3dot_menu",
                hover_menu_ok and details_menu_vis,
                f"sg_id={sg_id}, menuOpen={details_menu_vis}",
            )
            # Close dropdown menu cleanly by clicking toggle button again
            menu_btn.click(force=True)
            page.wait_for_timeout(200)

            # Click purple Clock icon -> StudyHistoryModal opens
            page.click('[data-testid="qgroup-header-study-history-btn"]')
            page.wait_for_selector('[data-testid="study-history-modal"]', timeout=10000)
            hist_ok = page.locator('[data-testid="study-history-modal"]').is_visible()
            page.click('[data-testid="study-history-close-btn"]')
            page.wait_for_selector('[data-testid="study-history-modal"]', state="hidden", timeout=8000)
            rec("qgroup_study_history_modal", hist_ok, "StudyHistoryModal opened & closed cleanly")

            # Click "{memberCount} thành viên" -> StudyGroupSettingsModal (3 tabs matching ChannelDetailsModal) -> post announcement
            page.locator('[data-testid="qgroup-chat-header"]').get_by_text("thành viên").first.click()
            page.wait_for_selector('[data-testid="qgroup-study-settings-modal"]', timeout=10000)
            tab_about = page.locator('[data-testid="qgroup-study-settings-tab-about-btn"]').is_visible()
            tab_mem = page.locator('[data-testid="qgroup-study-settings-tab-members-btn"]').is_visible()
            tab_ann = page.locator('[data-testid="qgroup-study-settings-tab-announcements-btn"]').is_visible()
            page.click('[data-testid="qgroup-study-settings-tab-announcements-btn"]')
            page.wait_for_selector('[data-testid="qgroup-study-ann-title-input"]', timeout=8000)
            page.fill('[data-testid="qgroup-study-ann-title-input"]', "__CH3_PW_ANN__")
            page.fill('[data-testid="qgroup-study-ann-content-textarea"]', "Thông báo kiểm thử đồng bộ DB")
            page.click('[data-testid="qgroup-study-ann-submit-btn"]')
            page.locator('[data-testid="qgroup-study-settings-modal"]').get_by_text("__CH3_PW_ANN__").wait_for(
                state="visible", timeout=10000
            )
            page.click('[data-testid="qgroup-study-settings-close-btn"]')
            rec(
                "qgroup_study_settings_3tabs_announcement",
                tab_about and tab_mem and tab_ann,
                f"tabs=(about:{tab_about}, members:{tab_mem}, ann:{tab_ann})",
            )

            # Full browser RELOAD -> verify DB persistence!
            page.reload(wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector('[data-testid="nav-qgroup-btn"]', timeout=20000)
            page.click('[data-testid="nav-qgroup-btn"]')
            study_row_after = page.locator('[data-testid="qgroup-sidebar-study-item-btn"]', has_text="__CH3_PW_CLASS__")
            study_row_after.wait_for(state="visible", timeout=15000)
            study_row_after.click()
            page.wait_for_timeout(400)
            # Open Thông báo lớp via ChatHeader menu `...`
            page.click('[data-testid="chat-header-menu"]')
            page.wait_for_selector('[data-testid="qgroup-menu-study-announcements-btn"]', timeout=5000)
            page.click('[data-testid="qgroup-menu-study-announcements-btn"]')
            ann_persisted = page.locator('[data-testid="qgroup-study-settings-modal"]').get_by_text(
                "__CH3_PW_ANN__"
            ).wait_for(state="visible", timeout=10000) is None
            rec("reload_db_sync_study_group_and_ann", ann_persisted, "Class + announcement survived full browser reload")

            # Clean delete __CH3_PW_CLASS__ via Settings modal -> ConfirmModal
            page.click('[data-testid="qgroup-study-settings-tab-about-btn"]')
            page.click('[data-testid="qgroup-study-settings-delete-btn"]')
            page.wait_for_selector('[data-testid="confirm-modal-btn"]', timeout=5000)
            page.click('[data-testid="confirm-modal-btn"]')
            page.locator('[data-testid="qgroup-sidebar-study-item-btn"]', has_text="__CH3_PW_CLASS__").wait_for(
                state="detached", timeout=10000
            )
            rec("qgroup_study_delete_ui", True, "__CH3_PW_CLASS__ deleted cleanly via ConfirmModal")

            # 4. React Draft Mode check on ForumScreen (quanta:forum-draft -> real editable React inputs, NO auto POST to DB)
            page.click('[data-testid="nav-forum-btn"]')
            page.wait_for_selector('[data-testid="forum-main-feed"]', timeout=15000)
            page.evaluate(
                """() => {
                    window.dispatchEvent(new CustomEvent('quanta:forum-draft', {
                        detail: {
                            action: 'create',
                            draftOnly: true,
                            title: '__CH3_REACT_DRAFT_TITLE__',
                            content: '__CH3_REACT_DRAFT_BODY__',
                            category: 'general',
                            tags: ['E2E']
                        }
                    }));
                }"""
            )
            page.wait_for_selector('[data-testid="forum-composer-title-input"]', timeout=8000)
            draft_title = page.input_value('[data-testid="forum-composer-title-input"]')
            draft_body = page.input_value('[data-testid="forum-composer-content-input"]')
            page.click('[data-testid="forum-composer-close-btn"]')
            page.wait_for_timeout(300)
            not_posted = page.locator('[data-testid="forum-main-feed"]').get_by_text("__CH3_REACT_DRAFT_TITLE__").count() == 0
            rec(
                "react_draft_forum_editable_no_post",
                draft_title == "__CH3_REACT_DRAFT_TITLE__" and draft_body == "__CH3_REACT_DRAFT_BODY__" and not_posted,
                f"title={draft_title!r}, notPosted={not_posted}",
            )

            # 5. Live Quanta Copilot -> Q-Group Study Group routing + Ghost Glass [data-quanta-ghost-overlay="true"]
            # Lưu bio gốc của lecturer để khôi phục sau bài test Ghost Glass
            orig_bio_res = subprocess.run(
                [
                    "docker", "exec", "quizgen-postgres", "psql", "-U", "quizgen", "-d", "quizgen_db",
                    "-t", "-A", "-c", f"SELECT COALESCE(bio, '') FROM auth.user_role_profiles WHERE user_id=(SELECT id FROM auth.users WHERE email='{USER_EMAIL}' LIMIT 1) LIMIT 1;"
                ],
                capture_output=True, text=True,
            )
            orig_bio = (orig_bio_res.stdout or "").strip()

            page.click('[data-testid="nav-qgroup-btn"]')
            page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)

            # Open Quanta Copilot, verify Visual Mode ON, create study group via real Gemini Copilot
            page.click('[data-testid="copilot-fab-open-btn"]')
            page.wait_for_selector('[data-testid="copilot-input-textarea"]', timeout=10000)
            vis_btn = page.locator('[data-testid="copilot-header-visual-mode-btn"]')
            if vis_btn.is_visible() and "Tắt" in (vis_btn.inner_text() or ""):
                vis_btn.click()
                page.wait_for_timeout(200)

            page.fill(
                '[data-testid="copilot-input-textarea"]',
                "Tạo giúp tôi lớp học tập __CH3_COPILOT_SG__ môn Vật lý đại cương",
            )
            page.click('[data-testid="copilot-input-send-btn"]')
            page.locator('[data-testid="qgroup-sidebar-study-item-btn"]', has_text="__CH3_COPILOT_SG__").wait_for(
                state="visible", timeout=45000
            )
            stayed_in_qgroup = (
                page.locator('[data-testid="qgroup-sidebar"]').is_visible()
                and page.locator('[data-testid="lecturer-sg-refresh-btn"]').count() == 0
            )
            rec("live_copilot_create_study_stays_in_qgroup", stayed_in_qgroup, "Quanta routed to qgroup (not legacy study_groups)")

            # Install MutationObserver BEFORE firing Ghost Glass profile update via live Quanta Copilot!
            page.evaluate(
                """() => {
                    window.__ghostCaptures = [];
                    const obs = new MutationObserver(() => {
                        const el = document.querySelector('[data-quanta-ghost-overlay="true"]');
                        if (el) {
                            const rect = el.getBoundingClientRect();
                            window.__ghostCaptures.push({
                                text: (el.textContent || '').trim(),
                                width: rect.width,
                                height: rect.height
                            });
                        }
                    });
                    obs.observe(document.body, { childList: true, subtree: true, characterData: true });
                    window.__ghostObs = obs;
                }"""
            )
            page.fill(
                '[data-testid="copilot-input-textarea"]',
                "Cập nhật phần giới thiệu bản thân bio trên hồ sơ cá nhân thành Kiểm thử Ô kính giả Chặng 3",
            )
            page.click('[data-testid="copilot-input-send-btn"]')

            deadline = time.time() + 45
            ghost_seen: List[Dict[str, Any]] = []
            while time.time() < deadline:
                ghost_seen = page.evaluate("() => window.__ghostCaptures || []")
                if ghost_seen:
                    break
                page.wait_for_timeout(200)
            page.wait_for_timeout(1500)
            rec(
                "ghost_glass_overlay_real_dom",
                len(ghost_seen) > 0,
                f"captures={len(ghost_seen)}, sample={ghost_seen[0]['text'][:60] if ghost_seen else None}",
            )

            # Khôi phục bio gốc trong PostgreSQL
            safe_bio = orig_bio.replace("'", "''")
            subprocess.run(
                [
                    "docker", "exec", "quizgen-postgres", "psql", "-U", "quizgen", "-d", "quizgen_db",
                    "-c", f"UPDATE auth.user_role_profiles SET bio='{safe_bio}' WHERE user_id=(SELECT id FROM auth.users WHERE email='{USER_EMAIL}' LIMIT 1);"
                ],
                capture_output=True, text=True,
            )

            browser.close()
    finally:
        _pg_cleanup(test_names_to_clean)

    rec("zero_page_errors", len(page_errors) == 0, f"errors={page_errors[:3]}")
    rec("zero_http_500s", len(http_500s) == 0, f"500s={http_500s[:3]}")

    passed = sum(1 for r in results if r["ok"])
    failed = len(results) - passed
    print(f"E2E_SUMMARY: passed={passed}, failed={failed}, total={len(results)}", flush=True)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
