# -*- coding: utf-8 -*-
"""
[DOT4-BUGS] RED -> GREEN tests cho 2 lỗi gốc phát hiện bởi Playwright Capability Runner Đợt 4:
  - Bug #1: Sau `navigate(new_screen)`, `plan_step_helpers.py` gán `visibleTestIds = []`,
    nhưng `ui_whitelist.py` dùng `safe_ctx.get("visibleTestIds") or snap_glob_ctx.get("visibleTestIds")`,
    làm rơi về danh sách ID CŨ của màn trước -> gây `UI_ELEMENT_NOT_VISIBLE` giả cho mọi chuỗi liên màn hình.
"""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SERVICE_DIR = REPO_ROOT / "services" / "ai-service"
if str(AI_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_DIR))

from src.quanta_v3.plan_executor import PlanExecutor  # noqa: E402
from src.quanta_v3.ui_whitelist import validate_virtual_hands_call  # noqa: E402


class TestDot4CrossScreenVisibleIdsReset(unittest.TestCase):
    def test_explicit_empty_visible_testids_does_not_fallback_to_stale_snapshot(self) -> None:
        ctx = {
            "userRole": "lecturer",
            "currentScreen": "qgroup",
            "visibleTestIds": [],  # explicitly cleared after navigate
            "uiSnapshot": {
                "global": {
                    "currentScreen": "upload",
                    "visibleTestIds": ["textbook-main-screen", "nav-qgroup-btn"],
                    "featureFlags": {"qgroup_enabled": True},
                }
            },
        }
        err = validate_virtual_hands_call(
            action_type="click",
            target_name="qgroup-header-star-btn",
            payload={},
            user_message="",
            ctx=ctx,
            target_screen="qgroup",
        )
        self.assertIsNone(err, f"Unexpected error when visibleTestIds explicitly cleared: {err}")

    def test_cross_screen_navigate_then_click_with_stale_snapshot_succeeds(self) -> None:
        executor = PlanExecutor()
        snapshot = {
            "userId": "usr-lec-dot4",
            "userEmail": "lecturer@vnu.edu.vn",
            "userRole": "lecturer",
            "currentScreen": "bank",
            "visibleTestIds": ["qbank-studio-header", "nav-forum-btn"],
            "featureFlags": {"forum_enabled": True, "qgroup_enabled": True},
        }
        ctx = {**snapshot, "uiSnapshot": {"global": snapshot}}
        steps = [
            {"id": "s1", "tool": "ui.openView", "args": {"actionType": "navigate", "targetScreen": "forum"}},
            {"id": "s2", "tool": "ui.openView", "args": {"actionType": "type", "targetScreen": "forum", "targetName": "forum-search-input", "text": "hello"}},
        ]
        res = asyncio.run(
            executor.execute_plan(
                steps=steps,
                snapshot=snapshot,
                context=ctx,
                user_message="mở diễn đàn và tìm hello",
                enforce_preconditions=True,
                allow_disambiguation=False,
            )
        )
        self.assertTrue(res.ok, f"Cross-screen plan failed: {res.errorCode}: {res.errorMessage}")
        self.assertEqual([c["commandId"] for c in res.v3Commands], ["ui.openView", "ui.interact"])


if __name__ == "__main__":
    unittest.main()
