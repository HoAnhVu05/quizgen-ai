# -*- coding: utf-8 -*-
"""KT-1 backend regression tests: plan_healer export wait target & Bandit sha1 usedforsecurity=False."""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SERVICE_DIR = REPO_ROOT / "services" / "ai-service"
if str(AI_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_DIR))

from src.quanta_v3.plan_healer import _make_wait_bank_step  # noqa: E402


class TestKT1PlanHealerAndBandit(unittest.TestCase):
    def test_make_wait_bank_step_targets(self) -> None:
        self.assertEqual(_make_wait_bank_step("print")["args"]["selector"], '[data-testid="qbank-preview-print-btn"]')
        for fmt in ("docx", "pdf", "qti", "", "unknown"):
            step = _make_wait_bank_step(fmt)
            self.assertEqual(step["args"]["selector"], '[data-testid="qbank-header-export-menu-btn"]', f"fmt={fmt}")

    def test_sha1_calls_use_usedforsecurity_false(self) -> None:
        for rel in (
            "services/ai-service/src/copilot_router.py",
            "services/ai-service/src/quanta_v3/episodic_memory_record.py",
        ):
            src = (REPO_ROOT / rel).read_text(encoding="utf-8")
            tree = ast.parse(src, filename=rel)
            sha1_nodes = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "sha1":
                    sha1_nodes.append(node)
                    kw = {k.arg: k.value for k in node.keywords}
                    self.assertIn("usedforsecurity", kw, f"{rel}:{node.lineno} missing usedforsecurity=False")
                    self.assertIsInstance(kw["usedforsecurity"], ast.Constant)
                    self.assertIs(kw["usedforsecurity"].value, False)
            self.assertGreaterEqual(len(sha1_nodes), 1, f"Expected sha1 call in {rel}")


if __name__ == "__main__":
    unittest.main()
