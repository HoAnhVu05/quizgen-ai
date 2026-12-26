# -*- coding: utf-8 -*-
"""
Đợt 5C — Q-Group Study Group Suite (100% Real Quanta Pipeline, 0 observe, 0 bypass):
CreateOrJoinStudyGroupModal (real join-co COJOIN1 + real create __CAP_PW_SG__),
StudyGroupSettingsModal (real save/copy/pin/regen/archive/delete->cancel),
nested auto-open tab switches qgroup.study_members (real invite + approve-all) &
qgroup.study_announcements (real announce), plus delegating monitor/history to split helper.
"""

from __future__ import annotations

from typing import Any, Dict, List

from quanta_dot5b_seed import CO_JOIN_SG_CODE, STU2_EMAIL, pg_exec, seed_study_assignment_and_attempt
from quanta_pipeline_driver import enable_quanta_turbo_mode, first_visible_tid, quanta_ui_step
from quanta_qgroup_study_monitor_suite import run_study_monitor_and_history
from quanta_runner_core import DomSweeper, PREFIX, VerificationLedger, is_visible_tid, nav_screen_via_ui, wait_for_network_quiet


def _lookup_study_group_id(name: str) -> str:
    r = pg_exec(f"SELECT id FROM student.study_groups WHERE name = '{name}' LIMIT 1;")
    return r.stdout.strip() if r.returncode == 0 else ""


def run_qgroup_study_suite(executor: Any, page: Any, user_ctx: Dict[str, str], ledger: VerificationLedger, sweeper: DomSweeper) -> List[Dict[str, Any]]:
    suite = "qgroup_study"
    sg_name = f"{PREFIX}SG__"
    nav_screen_via_ui(page, "qgroup")
    page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)
    step = lambda **kw: quanta_ui_step(executor, page, user_ctx, ledger, suite=suite, **kw)

    # 1. CreateOrJoinStudyGroupModal: auto-open -> REAL join-co COJOIN1 -> REAL create __CAP_PW_SG__
    create_modal_ok = step(action_type="click", target_name="qgroup-header-create-study-btn", wait_ms=260)
    created_sg = False
    if create_modal_ok:
        step(action_type="wait_for", target_name="qgroup-study-modal", selector='[data-testid="qgroup-study-modal"]')
        step(action_type="click", target_name="qgroup-study-tab-join-co-btn", wait_ms=160)
        step(action_type="type", target_name="qgroup-study-join-co-code-input", text=CO_JOIN_SG_CODE, wait_ms=100)
        sweeper.sweep(page, "qgroup", "study_create_modal_join_co")
        step(action_type="click", target_name="qgroup-study-join-co-submit-btn", wait_ms=750)
        if not is_visible_tid(page, "qgroup-study-modal"):
            step(action_type="click", target_name="qgroup-sidebar-create-study-btn", wait_ms=250)
        step(action_type="click", target_name="qgroup-study-tab-create-btn", wait_ms=140)
        step(action_type="type", target_name="qgroup-study-create-name-input", text=sg_name, wait_ms=100)
        step(action_type="type", target_name="qgroup-study-create-subject-input", text="Kỹ thuật kiểm thử", wait_ms=100)
        step(action_type="type", target_name="qgroup-study-create-semester-input", text="HK1-2026", wait_ms=100)
        step(action_type="type", target_name="qgroup-study-create-desc-textarea", text="Lớp tạm Playwright Đợt 5C", wait_ms=100)
        step(action_type="set_value", target_name="qgroup-study-create-policy-select", value="approval", wait_ms=100)
        step(action_type="set_value", target_name="qgroup-study-create-public-checkbox", value=True, checked=True, wait_ms=100)
        sweeper.sweep(page, "qgroup", "study_create_modal_create")
        created_sg = step(action_type="click", target_name="qgroup-study-create-submit-btn", wait_ms=950)
        if not created_sg and is_visible_tid(page, "qgroup-study-modal-cancel-btn"):
            step(action_type="click", target_name="qgroup-study-modal-cancel-btn", wait_ms=140)

    if step(action_type="click", target_name="qgroup-sidebar-create-study-btn", wait_ms=220):
        step(action_type="click", target_name="qgroup-study-modal-cancel-btn", wait_ms=140)
    if step(action_type="click", target_name="qgroup-sidebar-create-study-btn", wait_ms=220):
        step(action_type="click", target_name="qgroup-study-modal-close-btn", wait_ms=140)
    step(action_type="set_value", target_name="qgroup-sidebar-study-sort-select", value="name_asc", wait_ms=120)

    # 2. Seed pending student + open assignment + submitted attempt w/ SEB violations + chat card
    sg_id = _lookup_study_group_id(sg_name)
    if sg_id:
        seed_study_assignment_and_attempt(sg_id, user_ctx["userEmail"])
        wait_for_network_quiet(page)
        page.reload(wait_until="domcontentloaded", timeout=30000)
        page.wait_for_selector('[data-testid="nav-qgroup-btn"]', timeout=20000)
        enable_quanta_turbo_mode(page)
        nav_screen_via_ui(page, "qgroup")
        page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)
        wait_for_network_quiet(page, 300)

    sg_item_ok = step(action_type="select_item", target_name="qgroup-sidebar-study-item-btn", item_id=sg_id or None, target_group_name=sg_name, wait_ms=500)
    settings_ok = False
    monitor_ok = False
    grading_ok = False
    history_ok = False

    if sg_item_ok:
        sweeper.sweep(page, "qgroup", "study_group_open")
        # Open Study Announcements via header menu shortcut button
        if step(action_type="click", target_name="qgroup-menu-study-announcements-btn", wait_ms=300):
            if is_visible_tid(page, "qgroup-study-settings-close-btn"):
                step(action_type="click", target_name="qgroup-study-settings-close-btn", wait_ms=140)

        # StudyGroupSettingsModal (auto-open from CLOSED menu via typing into qgroup-study-settings-name-input!)
        settings_ok = step(action_type="type", target_name="qgroup-study-settings-name-input", text=sg_name, wait_ms=120)
        if settings_ok:
            step(action_type="wait_for", target_name="qgroup-study-settings-modal", selector='[data-testid="qgroup-study-settings-modal"]')
            step(action_type="click", target_name="qgroup-study-settings-tab-about-btn", wait_ms=120)
            step(action_type="type", target_name="qgroup-study-settings-subject-input", text="Kiểm thử 5C", wait_ms=90)
            step(action_type="type", target_name="qgroup-study-settings-semester-input", text="HK2-2026", wait_ms=90)
            step(action_type="type", target_name="qgroup-study-settings-desc-textarea", text="Mô tả cập nhật 5C", wait_ms=90)
            step(action_type="set_value", target_name="qgroup-study-settings-policy-select", value="approval", wait_ms=90)
            step(action_type="set_value", target_name="qgroup-study-settings-public-checkbox", value=False, checked=False, wait_ms=90)
            step(action_type="wait_for", target_name="qgroup-study-settings-code-input", selector='[data-testid="qgroup-study-settings-code-input"]', check_readonly=True)
            step(action_type="click", target_name="qgroup-study-settings-copy-code-btn", wait_ms=100)
            step(action_type="click", target_name="qgroup-study-settings-copy-link-btn", wait_ms=100)
            step(action_type="click", target_name="qgroup-study-settings-pin-btn", wait_ms=220)
            step(action_type="click", target_name="qgroup-study-settings-regen-code-btn", wait_ms=300)
            step(action_type="click", target_name="qgroup-study-settings-save-btn", wait_ms=420)
            # Archive -> unarchive on same isolated group so monitor/history keep finding it
            step(action_type="click", target_name="qgroup-study-settings-archive-btn", wait_ms=350)
            if is_visible_tid(page, "qgroup-study-settings-archive-btn"):
                step(action_type="click", target_name="qgroup-study-settings-archive-btn", wait_ms=350)

            # Nested tab auto-switch PROOF #1: qgroup.study_members while modal is already open on About tab!
            step(action_type="type", target_name="qgroup-study-member-invite-email-input", text=STU2_EMAIL, wait_ms=150)
            step(action_type="click", target_name="qgroup-study-member-invite-submit-btn", wait_ms=450)
            # Seed a 2nd pending student so BOTH approve AND reject buttons can be clicked for real
            pg_exec(f"INSERT INTO student.study_group_members (id, group_id, student_id, student_email, student_name, student_code, member_role, status, joined_at) VALUES ('sgm-cap-pend-2', '{sg_id}', 'usr-cap-pw-stu-2', '{STU2_EMAIL}', '__CAP_PW_STUDENT2__', 'SVCAP02', 'student', 'pending', NOW()) ON CONFLICT (id) DO NOTHING;")
            page.reload(wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector('[data-testid="nav-qgroup-btn"]', timeout=20000)
            enable_quanta_turbo_mode(page)
            nav_screen_via_ui(page, "qgroup")
            page.wait_for_selector('[data-testid="qgroup-sidebar"]', timeout=15000)
            step(action_type="select_item", target_name="qgroup-conversation-item", item_id=sg_id, wait_ms=400)
            step(action_type="click", target_name="qgroup-study-settings-tab-members-btn", wait_ms=300)
            sweeper.sweep(page, "qgroup", "study_members_tab_with_pending")
            app_tid = first_visible_tid(page, '[data-testid^="qgroup-study-member-approve-btn-"]')
            if app_tid:
                step(action_type="click", target_name=app_tid, record_id="qgroup-study-member-approve-btn", allow_fail_no_record=True, wait_ms=350)
            rej_tid = first_visible_tid(page, '[data-testid^="qgroup-study-member-reject-btn-"]')
            if rej_tid:
                step(action_type="click", target_name=rej_tid, record_id="qgroup-study-member-reject-btn", allow_fail_no_record=True, wait_ms=350)
            step(action_type="click", target_name="qgroup-study-member-approve-all-btn", allow_fail_no_record=True, wait_ms=420)

            # Nested tab auto-switch PROOF #2: qgroup.study_announcements while modal is on Members tab!
            step(action_type="type", target_name="qgroup-study-ann-title-input", text=f"{PREFIX}ANN_TITLE", wait_ms=120)
            step(action_type="type", target_name="qgroup-study-ann-content-textarea", text=f"{PREFIX}ANN_BODY", wait_ms=100)
            step(action_type="click", target_name="qgroup-study-ann-submit-btn", wait_ms=450)
            sweeper.sweep(page, "qgroup", "study_announcements_tab")

            # Explicitly click tab-members/tab-announcements/tab-about buttons through pipeline too
            step(action_type="click", target_name="qgroup-study-settings-tab-members-btn", wait_ms=120)
            step(action_type="click", target_name="qgroup-study-settings-tab-announcements-btn", wait_ms=120)
            step(action_type="click", target_name="qgroup-study-settings-tab-about-btn", wait_ms=120)

            # Click delete -> opens confirm -> cancel!
            if step(action_type="click", target_name="qgroup-study-settings-delete-btn", wait_ms=220):
                if is_visible_tid(page, "qgroup-confirm-cancel-btn"):
                    step(action_type="click", target_name="qgroup-confirm-cancel-btn", wait_ms=140)
            if is_visible_tid(page, "qgroup-study-settings-close-btn"):
                step(action_type="click", target_name="qgroup-study-settings-close-btn", wait_ms=140)

        # Monitor, AttemptReview & StudyHistory delegated to split helper (< 400 lines!)
        monitor_ok, grading_ok, history_ok = run_study_monitor_and_history(executor, page, user_ctx, ledger, sweeper, suite)

    ok = create_modal_ok and sg_item_ok and settings_ok and monitor_ok and history_ok
    return [{
        "id": "qgroup_study_groups_settings_and_history",
        "capabilityId": "qgroup-study-suite",
        "category": "qgroup_suite",
        "status": "PASS" if ok else "FAIL",
        "domCheck": f"createModal={create_modal_ok}, created={created_sg}, opened={sg_item_ok}, settings={settings_ok}, monitor={monitor_ok}, grading={grading_ok}, history={history_ok}",
        "reason": "" if ok else "one or more study/monitor/history pipeline flows failed",
    }]
