# -*- coding: utf-8 -*-
"""Wave 0 regression tests: OMR vertical column-major ordering & Quanta CamelCase/message book inference."""

from __future__ import annotations

import importlib
import sys
import types
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAM_SVC_SRC = REPO_ROOT / "services" / "exam-service" / "src"
AI_SVC_SRC = REPO_ROOT / "services" / "ai-service" / "src"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _cleanup_pkg(prefix: str) -> None:
    for k in list(sys.modules.keys()):
        if k == prefix or k.startswith(f"{prefix}."):
            sys.modules.pop(k, None)


class TestWave0SlackFixes(unittest.TestCase):
    def test_omr_column_major_vertical_ordering(self):
        pkg_name = "exam_svc_w0_omr_test"
        _cleanup_pkg(pkg_name)
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(EXAM_SVC_SRC)]
        sys.modules[pkg_name] = pkg
        try:
            omr = importlib.import_module(f"{pkg_name}.exporters.omr_sheet_builder")
            items20 = list(range(1, 21))
            rows20 = omr.build_column_major_rows(items20, 3)
            self.assertEqual(len(rows20), 7)
            self.assertEqual(rows20[0], [(0, 1), (1, 8), (2, 15)])
            self.assertEqual(rows20[1], [(0, 2), (1, 9), (2, 16)])
            self.assertEqual(rows20[5], [(0, 6), (1, 13), (2, 20)])
            self.assertEqual(rows20[6], [(0, 7), (1, 14)])

            items50 = list(range(1, 51))
            rows50 = omr.build_column_major_rows(items50, 4)
            self.assertEqual(len(rows50), 13)
            self.assertEqual(rows50[0], [(0, 1), (1, 14), (2, 27), (3, 40)])
            self.assertEqual(rows50[10], [(0, 11), (1, 24), (2, 37), (3, 50)])
        finally:
            _cleanup_pkg(pkg_name)

    def test_quanta_camelcase_tokenizer_and_book_inference(self):
        ai_root = str(REPO_ROOT / "services" / "ai-service")
        prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        for k in list(prev_src.keys()):
            sys.modules.pop(k, None)
        sys.path.insert(0, ai_root)
        try:
            ct = importlib.import_module("src.quanta_v3.executors.common_text")
            rec = importlib.import_module("src.quanta_v3.executors.exam_exec_reconcile")

            toks = ct._clean_alpha_tokens("BaiGiangLapTrinhJavaNewest.pdf")
            self.assertIn("java", toks)
            self.assertIn("lap", toks)
            self.assertIn("trinh", toks)
            self.assertGreaterEqual(ct.match_text_score("java", "BaiGiangLapTrinhJavaNewest.pdf"), 0.8)

            inferred = rec.infer_requested_book_topic(
                "Sinh đề từ giáo trình java cho tôi",
                "Giáo trình Kỹ thuật đồ họa - 2018",
            )
            self.assertEqual(inferred, "java")

            same = rec.infer_requested_book_topic(
                "Sinh đề từ giáo trình java cho tôi",
                "BaiGiangLapTrinhJavaNewest.pdf",
            )
            self.assertEqual(same, "")
        finally:
            if sys.path and sys.path[0] == ai_root:
                sys.path.remove(ai_root)
            _cleanup_pkg("src")
            sys.modules.update(prev_src)


if __name__ == "__main__":
    unittest.main()
