# -*- coding: utf-8 -*-
"""Wave 6B regression tests: html_pdf_renderer math/points/MR, ReportLab XML escape & KeepTogether, PYPDF_AVAILABLE & OMR parity."""

from __future__ import annotations

import importlib
import io
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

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


class TestWave6BPdfReportlabOmr(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg = "w6b_exam_svc"
        _load_pkg(cls.pkg)
        cls.addClassCleanup(_cleanup_pkg, cls.pkg)
        cls.hpr = importlib.import_module(f"{cls.pkg}.exporters.html_pdf_renderer")
        cls.rl_common = importlib.import_module(f"{cls.pkg}.exporters.pdf_rl_common")
        cls.pdf_exp_mod = importlib.import_module(f"{cls.pkg}.exporters.pdf_exporter")
        cls.pdf_exp = cls.pdf_exp_mod.PDFExamExporter
        cls.rl_exp = cls.pdf_exp_mod.ReportLabExamExporter
        cls.omr = importlib.import_module(f"{cls.pkg}.exporters.omr_sheet_builder")

    def test_html_renderer_preserves_math_newlines_safe_points_passage_and_mr(self):
        formatted = self.hpr._format_prose_html("Dòng 1\nDòng 2\n$$\\begin{pmatrix} 1 & 2 \\\\\n3 & 4 \\end{pmatrix}$$")
        self.assertIn("Dòng 1<br/>Dòng 2<br/>", formatted)
        math_part = formatted.split("$$")[1]
        self.assertNotIn("<br/>", math_part)
        self.assertIn("\n", math_part)

        qs = [
            {
                "id": "q-mr",
                "questionType": "MULTIPLE_RESPONSE",
                "answerMode": "WRITTEN",
                "points": "1,5",
                "question": "Chọn các ý đúng:",
                "passageData": {"content": "Đoạn văn không có id hay title"},
                "options": [
                    {"id": "a", "label": "A", "text": "Ý thứ nhất", "isCorrect": True},
                    {"id": "b", "label": "B", "text": "Ý thứ hai", "isCorrect": False},
                ],
                "correctAnswerIds": ["a"],
            },
            {
                "id": "q-bad-pts",
                "questionType": "ESSAY",
                "answerMode": "WRITTEN",
                "points": "invalid",
                "question": "Viết luận ngắn",
                "passageData": {"content": "Đoạn văn khác cũng không có id"},
            },
        ]
        html_body = self.hpr.build_variant_body_html(
            exam_title="Đề kiểm tra",
            subject="Toán & Lý",
            exam_code="101",
            questions=qs,
            university="UTH",
            faculty="Khoa Kinh tế & Quản trị",
            duration_minutes=60,
            include_answer_key=True,
            include_explanation=False,
            exam_standard="UNIVERSITY_ABCD",
            part_numbering_mode="restart",
            exam_language="vi",
            resolve_stream_fn=lambda _: None,
            paper_meta={"showPoints": True},
        )
        self.assertIn("(1.5 điểm)", html_body)
        self.assertIn("Đoạn văn không có id hay title", html_body)
        self.assertIn("Đoạn văn khác cũng không có id", html_body)
        self.assertIn("Ý thứ nhất", html_body)
        self.assertIn("[ &nbsp; ]", html_body)

    def test_reportlab_xml_escaping_and_long_essay_no_layout_error(self):
        if not self.rl_common.REPORTLAB_AVAILABLE:
            self.skipTest("reportlab not installed")
        from PIL import Image
        import base64
        buf = io.BytesIO()
        Image.new("RGB", (40, 20), (10, 50, 90)).save(buf, format="PNG")
        tiny_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        qs = [
            {
                "id": "q-tf-2025",
                "questionType": "TRUE_FALSE_GROUP",
                "answerMode": "OMR_2025",
                "question": "Kiểm tra R & C < 10?",
                "imageUrl": tiny_uri,
                "imageCaption": "Sơ đồ R & C < 5",
                "statements": [
                    {"label": "a", "text": "Mệnh đề A & B", "isCorrect": True},
                    {"label": "b", "text": "Mệnh đề C < D", "isCorrect": False},
                ],
            },
            {
                "id": "q-essay-long",
                "questionType": "ESSAY",
                "answerMode": "WRITTEN",
                "question": "Trình bày chi tiết?",
                "answerLines": 45,
                "answerLineSpacing": "wide",
                "passageData": {"content": "Bài đọc R & D không có id"},
            },
        ]
        pdf_bytes = self.rl_exp.generate_pdf(
            exam_title="Đề A & B < C",
            subject="Kinh tế & Quản trị",
            exam_code="101&A",
            questions=qs,
            university="TRƯỜNG ĐH GIAO THÔNG & VẬN TẢI",
            faculty="Khoa Kinh tế & Quản trị",
            duration_minutes=60,
            include_answer_key=True,
            include_explanation=True,
            include_omr_sheet=True,
            exam_standard="THPT_2025",
        )
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_bytes), 2000)

    def test_pypdf_available_independent_of_reportlab_for_multi_merge(self):
        self.assertTrue(self.rl_common.PYPDF_AVAILABLE)
        # Build 2 real minimal 1-page PDFs with pypdf
        writer_a = self.rl_common.pypdf.PdfWriter()
        writer_a.add_blank_page(width=200, height=200)
        b_a = io.BytesIO()
        writer_a.write(b_a)
        pdf_a = b_a.getvalue()

        with mock.patch.object(self.pdf_exp_mod, "REPORTLAB_AVAILABLE", False), \
             mock.patch.object(self.pdf_exp, "generate_pdf", return_value=pdf_a):
            merged = self.pdf_exp.generate_multi_pdf(
                variants=[
                    {"examCode": "101", "questions": [{"id": "q1", "question": "1?"}]},
                    {"examCode": "102", "questions": [{"id": "q1", "question": "1?"}]},
                ],
                exam_title="Multi",
                subject="Math",
                include_omr_sheet=False,
            )
        reader = self.rl_common.pypdf.PdfReader(io.BytesIO(merged))
        self.assertEqual(len(reader.pages), 2)

    def test_omr_mcq_omr_classification_and_blank_code_not_000(self):
        qs = [
            {
                "id": "tf-as-mcq",
                "questionType": "TRUE_FALSE_GROUP",
                "answerMode": "MCQ_OMR",
                "question": "Chọn phương án đúng:",
                "statements": [{"label": "a", "text": "s1"}, {"label": "b", "text": "s2"}],
                "options": [
                    {"id": "a", "label": "A", "text": "a-Đ, b-S", "isCorrect": True},
                    {"id": "b", "label": "B", "text": "a-S, b-Đ", "isCorrect": False},
                ],
                "correctAnswerId": "a",
            }
        ]
        mcq_items, tf_items, sa_items, match_items, written_items = self.omr._classify_omr_items(
            qs, "UNIVERSITY_ABCD", "restart", "Toán"
        )
        self.assertEqual(len(mcq_items), 1)
        self.assertEqual(len(tf_items), 0)
        self.assertEqual((len(sa_items), len(match_items), len(written_items)), (0, 0, 0))

        # Dynamic canvas with empty exam_code must NOT draw "000" or shade any circle
        if self.rl_common.REPORTLAB_AVAILABLE:
            drawn_centered = []
            filled_circles = []
            fake_c = mock.MagicMock()
            fake_c.stringWidth.return_value = 10.0
            fake_c.drawCentredString.side_effect = lambda _x, _y, txt: drawn_centered.append(str(txt))
            fake_c.circle.side_effect = lambda _x, _y, _r, fill=0, stroke=1: filled_circles.append(fill)
            self.rl_exp.draw_dynamic_omr_canvas(fake_c, "Helvetica", qs, exam_code="")
            self.assertEqual(sum(filled_circles), 0, "Empty exam_code must NOT shade 000 bubbles")

            pdf_shared = self.omr.build_omr_pdf_bytes(subject="Toán", exam_code="", questions=qs, shared_blank_code=True)
            self.assertTrue(pdf_shared.startswith(b"%PDF-"))


if __name__ == "__main__":
    unittest.main()
