# -*- coding: utf-8 -*-
"""
[DOT7-MULTISTEP-UI] RED -> GREEN test cho chuỗi nhiều bước UI liên tiếp trên CÙNG 1 màn hình:
  - Bước 1 bấm nút mở modal/tab/chế độ sửa -> Bước 2 gõ vào ô con -> Bước 3 bấm nút con.
  - Không bị chặn nhầm `UI_ELEMENT_NOT_VISIBLE` theo `visibleTestIds` cũ lúc modal chưa mở,
    nhưng vẫn giữ nguyên chốt chặn `aiCallable`, `UI_ELEMENT_OFF_SCREEN`, `UI_ELEMENT_NOT_FOUND`.
"""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SVC_DIR = REPO_ROOT / "services" / "ai-service"
if str(AI_SVC_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SVC_DIR))

from src.quanta_v3.plan_executor import PlanExecutor  # noqa: E402
from src.quanta_v3.plan_step_helpers import _infer_dom_mutation_updates  # noqa: E402


class _FakeSessionStore:
    def save_session(self, _payload):
        return None

    def mark_status(self, _sid, _status):
        return None


class TestMultiStepSameScreenUiChain(unittest.TestCase):
    def setUp(self) -> None:
        self.executor = PlanExecutor(session_store=_FakeSessionStore())  # type: ignore[arg-type]

    def test_three_step_same_screen_modal_chain_passes(self) -> None:
        snapshot = {
            "userId": "lec-001",
            "userEmail": "lecturer@vnu.edu.vn",
            "userRole": "lecturer",
            "currentScreen": "generate",
            # Đứng ở màn hình generate (chế độ Bloom đơn, CHƯA bật Blueprint -> chưa có `aigen-config-blueprint-btn` trong snapshot!)
            "visibleTestIds": ["aigen-header-tab-generate-btn", "aigen-config-mode-blueprint-btn"],
            "openModalId": "",
        }
        steps = [
            {
                "id": "s1",
                "tool": "ui.openView",
                "args": {"actionType": "click", "targetScreen": "generate", "targetName": "aigen-config-mode-blueprint-btn"},
            },
            {
                "id": "s2",
                "tool": "ui.openView",
                "args": {"actionType": "click", "targetScreen": "generate", "targetName": "aigen-config-blueprint-btn"},
            },
            {
                "id": "s3",
                "tool": "ui.openView",
                "args": {"actionType": "type", "targetScreen": "generate", "targetName": "aigen-blueprint-title-input", "text": "De thi thu"},
            },
        ]
        res = asyncio.run(self.executor.execute_plan(
            steps=steps, snapshot=snapshot, context=snapshot,
            user_message="Mở danh sách câu hỏi, bấm sửa câu đầu rồi nhập đáp án 42",
            enforce_preconditions=False, allow_disambiguation=False,
        ))
        self.assertTrue(res.ok, f"Expected 3-step same-screen modal chain to PASS, got err={res.errorCode}: {res.errorMessage}")
        self.assertEqual(len(res.v3Commands), 3)

    def test_security_guards_preserved_in_multistep_chain(self) -> None:
        snapshot = {
            "userId": "lec-001",
            "userEmail": "lecturer@vnu.edu.vn",
            "userRole": "lecturer",
            "currentScreen": "bank",
            "visibleTestIds": ["qbank-studio-header", "qbank-header-saved-exams-btn"],
            "openModalId": "",
        }
        # 1. aiCallable=false still blocked
        r_guard = asyncio.run(self.executor.execute_plan(
            steps=[
                {"id": "s1", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "bank", "targetName": "qbank-header-saved-exams-btn"}},
                {"id": "s2", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "bank", "targetName": "qbank-saved-export-pdf-btn"}},
            ],
            snapshot=snapshot, context=snapshot, user_message="test guard",
            enforce_preconditions=False, allow_disambiguation=False,
        ))
        self.assertFalse(r_guard.ok)
        self.assertEqual(r_guard.errorCode, "UI_ELEMENT_NOT_AI_CALLABLE")

        # 2. Off-screen element still blocked
        r_off = asyncio.run(self.executor.execute_plan(
            steps=[
                {"id": "s1", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "bank", "targetName": "qbank-header-saved-exams-btn"}},
                {"id": "s2", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "bank", "targetName": "forum-search-input"}},
            ],
            snapshot=snapshot, context=snapshot, user_message="test offscreen",
            enforce_preconditions=False, allow_disambiguation=False,
        ))
        self.assertFalse(r_off.ok)
        self.assertEqual(r_off.errorCode, "UI_ELEMENT_OFF_SCREEN")

        # 3. Unknown ID still blocked
        r_unk = asyncio.run(self.executor.execute_plan(
            steps=[
                {"id": "s1", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "bank", "targetName": "qbank-header-saved-exams-btn"}},
                {"id": "s2", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "bank", "targetName": "totally-nonexistent-btn-xyz"}},
            ],
            snapshot=snapshot, context=snapshot, user_message="test unknown",
            enforce_preconditions=False, allow_disambiguation=False,
        ))
        self.assertFalse(r_unk.ok)
        self.assertIn(r_unk.errorCode, ("UI_ELEMENT_NOT_FOUND", "UNKNOWN_UI_ELEMENT", "UI_TARGET_NOT_REGISTERED"))

    def test_modal_close_and_navigate_clear_open_modal_id(self) -> None:
        base_ctx = {
            "openModalId": "qbank.saved_exams_modal",
            "uiSnapshot": {
                "openModalId": "qbank.saved_exams_modal",
                "global": {"visibleTestIds": ["qbank-saved-exams-modal", "qbank-saved-close-btn"]},
            },
        }
        # 1. Modal already open -> click close button -> openModalId must reset to ""
        steps_close = [
            {"id": "s1", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "bank", "targetName": "qbank-saved-close-btn"}},
            {"id": "s2", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "bank", "targetName": "qbank-header-download-key-btn"}},
        ]
        upd_close = _infer_dom_mutation_updates(steps_close, 1, {"s1": {"ok": True}}, base_ctx)
        self.assertEqual(upd_close.get("openModalId"), "", f"Expected openModalId cleared after close click, got: {upd_close}")
        self.assertEqual(upd_close.get("uiSnapshot", {}).get("openModalId"), "")

        # 2. Modal opened in s1 -> cancelled in s2 -> openModalId must reset to ""
        steps_open_cancel = [
            {"id": "s1", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "generate", "targetName": "aigen-config-blueprint-btn"}},
            {"id": "s2", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "generate", "targetName": "aigen-blueprint-cancel-btn"}},
            {"id": "s3", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "generate", "targetName": "aigen-header-tab-generate-btn"}},
        ]
        upd_cancel = _infer_dom_mutation_updates(
            steps_open_cancel, 2, {"s1": {"ok": True}, "s2": {"ok": True}}, {"openModalId": "", "uiSnapshot": {"openModalId": ""}},
        )
        self.assertEqual(upd_cancel.get("openModalId"), "", f"Expected openModalId cleared after cancel click, got: {upd_cancel}")
        self.assertEqual(upd_cancel.get("uiSnapshot", {}).get("openModalId"), "")

        # 3. Modal open -> navigate to another screen -> openModalId must reset to ""
        steps_nav = [
            {"id": "s1", "tool": "ui.openView", "args": {"actionType": "navigate", "targetScreen": "forum"}},
            {"id": "s2", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "forum", "targetName": "forum-search-input"}},
        ]
        upd_nav = _infer_dom_mutation_updates(steps_nav, 1, {"s1": {"ok": True}}, base_ctx)
        self.assertEqual(upd_nav.get("openModalId"), "", f"Expected openModalId cleared after navigate, got: {upd_nav}")
        self.assertEqual(upd_nav.get("uiSnapshot", {}).get("openModalId"), "")

        # 4. Full 3-step PlanExecutor chain: open modal -> close modal -> click parent screen button
        snap = {
            "userId": "lec-001",
            "userEmail": "lecturer@vnu.edu.vn",
            "userRole": "lecturer",
            "currentScreen": "bank",
            "visibleTestIds": ["qbank-studio-header", "qbank-header-saved-exams-btn", "qbank-header-reshuffle-btn"],
            "openModalId": "",
        }
        res_chain = asyncio.run(self.executor.execute_plan(
            steps=[
                {"id": "s1", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "bank", "targetName": "qbank-header-saved-exams-btn"}},
                {"id": "s2", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "bank", "targetName": "qbank-saved-close-btn"}},
                {"id": "s3", "tool": "ui.openView", "args": {"actionType": "click", "targetScreen": "bank", "targetName": "qbank-header-reshuffle-btn"}},
            ],
            snapshot=snap, context=snap,
            user_message="Mở kho đề đã lưu, đóng lại rồi tải đáp án",
            enforce_preconditions=False, allow_disambiguation=False,
        ))
        self.assertTrue(res_chain.ok, f"Expected open->close->parent click chain to PASS, got err={res_chain.errorCode}: {res_chain.errorMessage}")
        self.assertEqual(len(res_chain.v3Commands), 3)


if __name__ == "__main__":
    unittest.main()
