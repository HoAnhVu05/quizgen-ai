# -*- coding: utf-8 -*-
"""[DOT7-MERGE-SWEEPS] Unit test cho `merge_dom_sweeps` trong `scripts/quanta_merge_shards.py`."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from quanta_merge_shards import merge_dom_sweeps  # noqa: E402


class TestMergeDomSweeps(unittest.TestCase):
    def test_counts_states_interactive_missing_testid_map_and_dynamic_checks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p1 = Path(td) / "sweep_a.json"
            p2 = Path(td) / "sweep_b.json"
            out = Path(td) / "merged.json"
            p1.write_text(json.dumps({
                "statesSweptCount": 2,
                "totalInteractiveSeen": 35,
                "statesSwept": [
                    {"screen": "forum", "state": "main", "interactiveCount": 20},
                    {"screen": "forum", "state": "composer", "interactiveCount": 15},
                ],
                "findings": [
                    {"kind": "MISSING_TESTID", "screen": "forum", "tag": "button", "testId": "", "selector": "button.foo"},
                    {"kind": "MISSING_IN_UI_MAP", "screen": "forum", "tag": "button", "testId": "forum-unreg-btn", "selector": '[data-testid="forum-unreg-btn"]'},
                ],
                "dynamicRecordChecks": [
                    {"screen": "forum", "check": "posts_data_post_id", "selector": "[data-post-id]", "ok": True},
                    {"screen": "forum", "check": "comments_data_post_id", "selector": "[data-comment-id]", "ok": True},
                ],
            }), encoding="utf-8")
            p2.write_text(json.dumps({
                "statesSweptCount": 1,
                "totalInteractiveSeen": 12,
                "statesSwept": [
                    {"screen": "study_groups", "state": "list", "interactiveCount": 12},
                ],
                "findings": [
                    {"kind": "MISSING_TESTID", "screen": "forum", "tag": "button", "testId": "", "selector": "button.foo"},
                    {"kind": "MISSING_TESTID", "screen": "study_groups", "tag": "div", "testId": "", "selector": "div.bar"},
                ],
                "dynamicRecordChecks": [
                    {"screen": "forum", "check": "posts_data_post_id", "selector": "[data-post-id]", "ok": True},
                    {"screen": "study_groups", "check": "groups_data_group_id", "selector": "[data-group-id]", "ok": True},
                ],
            }), encoding="utf-8")

            merged = merge_dom_sweeps([p1, p2], out)
            self.assertEqual(merged["statesSweptCount"], 3)
            self.assertEqual(merged["totalInteractiveSeen"], 47)
            self.assertEqual(merged["missingTestIdCount"], 2)
            self.assertEqual(merged["missingInUiMapCount"], 1)
            self.assertEqual(len(merged["dynamicRecordChecks"]), 3)
            self.assertTrue(out.exists())


if __name__ == "__main__":
    unittest.main()
