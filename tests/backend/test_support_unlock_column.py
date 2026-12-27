# -*- coding: utf-8 -*-
"""Đợt 8 — Regression test: support-service unlock lookup uses `full_name` (not nonexistent `name`)."""

from __future__ import annotations

import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SUPPORT_MAIN = REPO_ROOT / "services" / "support-service" / "src" / "routers" / "unlock.py"


class TestSupportUnlockColumn(unittest.TestCase):
    def test_lookup_locked_user_uses_full_name_column(self) -> None:
        src = SUPPORT_MAIN.read_text(encoding="utf-8")
        self.assertIn("SELECT id, email, full_name, role, plan_tier, status, is_active, lock_reason, locked_until FROM users", src)
        self.assertNotIn("SELECT id, email, name, role, plan_tier", src)
        self.assertIn('row["full_name"]', src)


if __name__ == "__main__":
    unittest.main()
