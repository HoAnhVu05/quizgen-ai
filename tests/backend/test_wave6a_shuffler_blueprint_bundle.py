# -*- coding: utf-8 -*-
"""Wave 6A regression tests: blueprint_helpers LaTeX/answer key, shuffler MATCHING/MCQ_OMR parity & bundle_exporter matrix sync."""

from __future__ import annotations

import csv
import importlib
import io
import sys
import types
import unittest
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAM_SVC_DIR = REPO_ROOT / "services" / "exam-service"


def _load_pkg(pkg_name: str):
    _cleanup_pkg(pkg_name)
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(EXAM_SVC_DIR / "src")]
    pkg.__package__ = pkg_name
    sys.modules[pkg_name] = pkg
    return pkg


def _cleanup_pkg(pkg_name: str):
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)


class TestWave6AShufflerBlueprintBundle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg = "w6a_exam_svc"
        _load_pkg(cls.pkg)
        cls.addClassCleanup(_cleanup_pkg, cls.pkg)
        cls.bh = importlib.import_module(f"{cls.pkg}.exporters.blueprint_helpers")
        cls.shuffler = importlib.import_module(f"{cls.pkg}.shuffler").ExamShuffler
        cls.bundle = importlib.import_module(f"{cls.pkg}.exporters.bundle_exporter").ExamBundleExporter

    def test_blueprint_latex_repair_preserves_to_and_normal_newlines(self):
        # \to must NOT turn into 'o'
        res_to = self.bh.repair_latex_control_chars(r"Tính $\lim_{x \to \infty} f(x)$")
        self.assertIn(r"\to", res_to)
        # Normal prose lines starting with i, not, u must NOT be corrupted into LaTeX commands
        prose = "Line 1\ni = 5\nnot bad\nu = 1"
        res_prose = self.bh.repair_latex_control_chars(prose)
        self.assertNotIn(r"\ni", res_prose)
        self.assertNotIn(r"\not", res_prose)
        self.assertNotIn(r"\nu", res_prose)
        # Real swallowed \neq still repairs cleanly
        self.assertEqual(self.bh.repair_latex_control_chars("a \neq b"), r"a \neq b")

    def test_blueprint_answer_key_no_none_match_no_fake_a_and_snake_case(self):
        q_no_key = {
            "id": "q-nk",
            "questionType": "SINGLE_CHOICE",
            "options": [{"label": "A", "text": "1"}, {"label": "B", "text": "2"}],
        }
        lbl, _ = self.bh.resolve_answer_key_and_explanation(q_no_key)
        self.assertEqual(lbl, "—")

        q_snake = {
            "id": "q-tf",
            "questionType": "TRUE_FALSE_GROUP",
            "answerMode": "WRITTEN",
            "statements": [
                {"label": "a", "text": "S1", "is_correct": True},
                {"label": "b", "text": "S2", "is_correct": False},
            ],
        }
        lbl_tf, _ = self.bh.resolve_answer_key_and_explanation(q_snake)
        self.assertEqual(lbl_tf, "a:Đ - b:S")

    def test_shuffler_matching_non_mutation_mcq_omr_and_snake_case(self):
        orig_pairs = [
            {"leftText": "CPU", "rightText": "Bộ xử lý"},
            {"leftText": "RAM", "rightText": "Bộ nhớ truy cập ngẫu nhiên"},
            {"leftText": "SSD", "rightText": "Ổ cứng thể rắn"},
            {"leftText": "GPU", "rightText": "Bộ xử lý đồ họa"},
        ]
        qs = [
            {
                "id": "m-1",
                "questionType": "MATCHING",
                "answerMode": "WRITTEN",
                "sectionOrder": 1,
                "question": "Ghép đôi",
                "matchingPairs": orig_pairs,
            },
            {
                "id": "tf-mcq",
                "questionType": "TRUE_FALSE_GROUP",
                "answerMode": "MCQ_OMR",
                "sectionOrder": 2,
                "question": "Chọn đáp án đúng về Đ/S",
                "options": [
                    {"id": "o1", "label": "A", "text": "a-Đ, b-S", "is_correct": True},
                    {"id": "o2", "label": "B", "text": "a-S, b-Đ", "is_correct": False},
                    {"id": "o3", "label": "C", "text": "a-Đ, b-Đ", "is_correct": False},
                    {"id": "o4", "label": "D", "text": "a-S, b-S", "is_correct": False},
                ],
                "correctAnswerId": "o1",
            },
            {
                "id": "tf-w",
                "questionType": "TRUE_FALSE_GROUP",
                "answerMode": "WRITTEN",
                "sectionOrder": 3,
                "question": "Xét tính đúng sai",
                "statements": [
                    {"label": "a", "text": "m1", "is_correct": True},
                    {"label": "b", "text": "m2", "is_correct": False},
                ],
            },
        ]
        res = self.shuffler.generate_variants(qs, exam_code_count=4, base_exam_code=101, shuffle_questions=False, shuffle_options=True, seed=7)
        # Verify at least one shuffled variant reordered matching right column & did NOT mutate matchingPairs
        found_shuffled_match = False
        for v in res["variants"][1:]:
            vm = v["questions"][0]
            self.assertEqual(vm["matchingPairs"], orig_pairs)
            self.assertIn("shuffledMatchingRight", vm)
            _, _, disp_ans = self.bh.extract_matching_display(vm)
            self.assertEqual(disp_ans, v["answerKey"][0]["correctOption"])
            if [r["origIndex"] for r in vm["shuffledMatchingRight"]] != [0, 1, 2, 3]:
                found_shuffled_match = True

            vtf_mcq = v["questions"][1]
            self.assertEqual(v["answerKey"][1]["correctOption"], self.bh.resolve_answer_key_and_explanation(vtf_mcq)[0])
            self.assertIn(v["answerKey"][1]["correctOption"], ("A", "B", "C", "D"))

            self.assertEqual(v["answerKey"][2]["correctOption"], "a:Đ, b:S")
        self.assertTrue(found_shuffled_match, "Expected at least one variant to shuffle MATCHING right column")

    def test_bundle_exporter_matrix_matches_partitioned_order(self):
        qs = [
            {
                "id": "e-first",
                "questionType": "ESSAY",
                "answerMode": "WRITTEN",
                "sectionOrder": 1,
                "question": "Trình bày nguyên lý?",
                "sampleAnswer": "Mẫu",
            },
            {
                "id": "mcq-second",
                "questionType": "SINGLE_CHOICE",
                "answerMode": "MCQ_OMR",
                "sectionOrder": 2,
                "question": "1 + 1 = ?",
                "options": [
                    {"id": "a", "label": "A", "text": "2", "isCorrect": True},
                    {"id": "b", "label": "B", "text": "3", "isCorrect": False},
                ],
                "correctAnswerId": "a",
            },
        ]
        zip_bytes = self.bundle.generate_exam_bundle_zip(
            exam_title="Đề hỗn hợp",
            subject="Toán",
            questions=qs,
            exam_code_count=2,
            include_qti=False,
        )
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            names = zf.namelist()
            self.assertIn("Phieu_Tra_Loi_OMR/Phieu_Tra_Loi_OMR_Chuan.pdf", names)
            readme = zf.read("README_HUONG_DAN_KHAO_THI.txt").decode("utf-8")
            self.assertIn("Phieu_Tra_Loi_OMR_Chuan.pdf", readme)
            csv_text = zf.read("Dap_An_Va_Ma_Tran/Ma_Tran_Dap_An_Tong_Hop.csv").decode("utf-8-sig")
            rows = list(csv.reader(io.StringIO(csv_text)))
            # Row 1 (Câu 1) must be the partitioned MCQ (A/B), Row 2 (Câu 2) must be Tự luận
            self.assertIn(rows[1][1], ("A", "B"))
            self.assertEqual(rows[2][1], "Tự luận")


if __name__ == "__main__":
    unittest.main()
