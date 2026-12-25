# -*- coding: utf-8 -*-
"""Đợt 8 — Regression test: global `.modal` zones without openTriggerId allow clicks when already open, block when closed."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SVC = REPO_ROOT / "services" / "ai-service"
UI_MAP_PATH = REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json"
if str(AI_SVC) not in sys.path:
    sys.path.insert(0, str(AI_SVC))

from src.copilot_system_rag import validate_low_level_ui_target  # noqa: E402


class TestCopilotOpenModalClickable(unittest.TestCase):
    def test_public_profile_modal_blocked_when_closed_allowed_when_open(self) -> None:
        amap = json.loads(UI_MAP_PATH.read_text(encoding="utf-8"))
        closed_err = validate_low_level_ui_target(
            "click",
            "public-profile-close-btn",
            {},
            amap,
            lambda _q: [],
            current_screen="forum",
            visible_test_ids=[],
            open_modal_id="",
        )
        self.assertIsNotNone(closed_err)
        self.assertEqual(closed_err["error"], "MODAL_NOT_DIRECTLY_CLICKABLE")

        open_by_modal_id = validate_low_level_ui_target(
            "click",
            "public-profile-tab-posts-btn",
            {},
            amap,
            lambda _q: [],
            current_screen="forum",
            visible_test_ids=["public-profile-close-btn"],
            open_modal_id="public_profile.modal",
        )
        self.assertIsNone(open_by_modal_id)

        open_by_visible = validate_low_level_ui_target(
            "click",
            "lightbox-zoom-in-btn",
            {},
            amap,
            lambda _q: [],
            current_screen="qgroup",
            visible_test_ids=["lightbox-zoom-in-btn"],
            open_modal_id="lightbox.modal",
        )
        self.assertIsNone(open_by_visible)


if __name__ == "__main__":
    unittest.main()
