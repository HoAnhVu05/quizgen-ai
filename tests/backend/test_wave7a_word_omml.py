# -*- coding: utf-8 -*-
"""Wave 7A unit tests for OMML math parser and Word question renderer."""

import importlib
import io
import sys
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAM_SRC = REPO_ROOT / "services" / "exam-service" / "src"

MATH_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def _has_pkg(mod_name: str) -> bool:
    try:
        mod = importlib.import_module(mod_name)
        top = sys.modules.get(mod_name.split(".")[0])
        return bool(getattr(mod, "__file__", None) and getattr(top, "__file__", None))
    except Exception:
        return False


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _all_text(el) -> str:
    return "".join(n.text or "" for n in el.iter() if _local(str(n.tag)) == "t")


class TestWave7AOmmlAndWordQuestions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (_has_pkg("docx") and _has_pkg("PIL")):
            raise unittest.SkipTest("python-docx or Pillow not installed")
        if str(EXAM_SRC) not in sys.path:
            sys.path.insert(0, str(EXAM_SRC))
        cls.omml = importlib.import_module("exporters.omml_helper")
        cls.WordExamExporter = importlib.import_module("exporters.word_exporter").WordExamExporter
        cls._docx_Document = staticmethod(importlib.import_module("docx").Document)

    @classmethod
    def tearDownClass(cls):
        if str(EXAM_SRC) in sys.path:
            sys.path.remove(str(EXAM_SRC))

    def test_rightarrow_and_right_prefix_commands_do_not_truncate(self):
        el = self.omml.latex_to_omml_element(r"A \rightarrow B")
        self.assertIsNotNone(el)
        txt = _all_text(el)
        self.assertIn("A", txt)
        self.assertIn("→", txt)
        self.assertIn("B", txt)

        el2 = self.omml.latex_to_omml_element(r"A \rightleftharpoons B")
        self.assertIsNotNone(el2)
        txt2 = _all_text(el2)
        self.assertIn("A", txt2)
        self.assertIn("B", txt2)

        el3 = self.omml.latex_to_omml_element(r"x \Rightarrow y")
        self.assertIsNotNone(el3)
        txt3 = _all_text(el3)
        self.assertIn("x", txt3)
        self.assertIn("⇒", txt3)
        self.assertIn("y", txt3)

    def test_left_right_escaped_braces_and_nested_delimiters(self):
        el = self.omml.latex_to_omml_element(r"\left\{ \frac{x}{2} \right\}")
        self.assertIsNotNone(el)
        dpr_list = [n for n in el.iter() if _local(str(n.tag)) == "dPr"]
        self.assertEqual(len(dpr_list), 1)
        beg = dpr_list[0].find(f"{{{MATH_NS}}}begChr")
        end = dpr_list[0].find(f"{{{MATH_NS}}}endChr")
        self.assertEqual(beg.attrib[f"{{{MATH_NS}}}val"], "{")
        self.assertEqual(end.attrib[f"{{{MATH_NS}}}val"], "}")
        self.assertTrue(any(_local(str(n.tag)) == "f" for n in el.iter()))

        nested = self.omml.latex_to_omml_element(r"\left( a + \left[ b \right] \right)")
        self.assertIsNotNone(nested)
        dprs = [n for n in nested.iter() if _local(str(n.tag)) == "dPr"]
        self.assertEqual(len(dprs), 2)
        pairs = [
            (
                d.find(f"{{{MATH_NS}}}begChr").attrib[f"{{{MATH_NS}}}val"],
                d.find(f"{{{MATH_NS}}}endChr").attrib[f"{{{MATH_NS}}}val"],
            )
            for d in dprs
        ]
        self.assertEqual(pairs, [("(", ")"), ("[", "]")])

    def test_overline_underline_and_accents(self):
        el_over = self.omml.latex_to_omml_element(r"\overline{AB}")
        self.assertIsNotNone(el_over)
        pos_over = el_over.find(f".//{{{MATH_NS}}}barPr/{{{MATH_NS}}}pos")
        self.assertIsNotNone(pos_over)
        self.assertEqual(pos_over.attrib[f"{{{MATH_NS}}}val"], "top")
        self.assertIn("AB", _all_text(el_over))

        el_under = self.omml.latex_to_omml_element(r"\underline{x}")
        self.assertIsNotNone(el_under)
        pos_under = el_under.find(f".//{{{MATH_NS}}}barPr/{{{MATH_NS}}}pos")
        self.assertIsNotNone(pos_under)
        self.assertEqual(pos_under.attrib[f"{{{MATH_NS}}}val"], "bot")

        el_vec = self.omml.latex_to_omml_element(r"\vec{v}")
        self.assertIsNotNone(el_vec)
        chr_vec = el_vec.find(f".//{{{MATH_NS}}}accPr/{{{MATH_NS}}}chr")
        self.assertIsNotNone(chr_vec)
        self.assertEqual(chr_vec.attrib[f"{{{MATH_NS}}}val"], "\u20d7")

        el_hat = self.omml.latex_to_omml_element(r"\hat{x}")
        self.assertIsNotNone(el_hat)
        chr_hat = el_hat.find(f".//{{{MATH_NS}}}accPr/{{{MATH_NS}}}chr")
        self.assertIsNotNone(chr_hat)
        self.assertEqual(chr_hat.attrib[f"{{{MATH_NS}}}val"], "\u0302")

    def test_xml_control_chars_stripped_safely(self):
        el = self.omml.latex_to_omml_element("x\x00 + \x0b y\x08")
        self.assertIsNotNone(el)
        txt = _all_text(el)
        self.assertIn("x", txt)
        self.assertIn("y", txt)
        self.assertNotIn("\x00", txt)
        self.assertNotIn("\x0b", txt)

    def test_paren_and_bracket_math_delimiters_become_omath(self):
        doc = self._docx_Document()
        p = doc.add_paragraph()
        self.omml.add_formatted_math_runs(
            p,
            r"Inline \(x^2\) và block \[\frac{1}{2}\] cùng $a+b$ và $$c^3$$",
        )
        omaths = [n for n in p._p.iter() if _local(str(n.tag)) == "oMath"]
        self.assertEqual(len(omaths), 4)
        self.assertTrue(any(_local(str(n.tag)) == "sSup" for n in omaths[0].iter()))
        self.assertTrue(any(_local(str(n.tag)) == "f" for n in omaths[1].iter()))
        self.assertIn("a+b", _all_text(omaths[2]))
        self.assertTrue(any(_local(str(n.tag)) == "sSup" for n in omaths[3].iter()))

    def test_passage_id_deduplication_and_safe_points_parsing(self):
        qs = [
            {
                "id": "q1",
                "question": "Câu theo đoạn đọc 1",
                "questionType": "SINGLE_CHOICE",
                "points": "1,5",
                "passageData": {"passageId": "pas-99", "content": "Nội dung bài đọc duy nhất XYZ."},
                "options": [
                    {"id": "a", "label": "A", "text": "Đúng", "isCorrect": True},
                    {"id": "b", "label": "B", "text": "Sai", "isCorrect": False},
                ],
                "correctAnswerId": "a",
            },
            {
                "id": "q2",
                "question": "Câu theo đoạn đọc 2",
                "questionType": "SINGLE_CHOICE",
                "points": "invalid",
                "passageData": {"passageId": "pas-99", "content": "Nội dung bài đọc duy nhất XYZ."},
                "options": [
                    {"id": "a", "label": "A", "text": "1", "isCorrect": True},
                    {"id": "b", "label": "B", "text": "2", "isCorrect": False},
                ],
                "correctAnswerId": "a",
            },
        ]
        raw_docx = self.WordExamExporter.generate_docx(
            exam_title="Đề test",
            subject="Toán",
            exam_code="101",
            questions=qs,
            include_answer_key=False,
            include_omr_sheet=False,
            paper_meta={"showPoints": True},
        )
        with zipfile.ZipFile(io.BytesIO(raw_docx), "r") as zf:
            doc_xml = zf.read("word/document.xml").decode("utf-8")
        root = ET.fromstring(doc_xml)
        full_text = "".join(root.itertext())
        self.assertEqual(full_text.count("Nội dung bài đọc duy nhất XYZ."), 1)
        self.assertIn("(1.5 điểm)", full_text)

    def test_multiple_response_written_renders_checkboxes(self):
        qs = [
            {
                "id": "mr-opt",
                "question": "Chọn các phương án đúng:",
                "questionType": "MULTIPLE_RESPONSE",
                "answerMode": "WRITTEN",
                "options": [
                    {"id": "o1", "label": "A", "text": "Lựa chọn một", "isCorrect": True},
                    {"id": "o2", "label": "B", "text": "Lựa chọn hai", "isCorrect": False},
                    {"id": "o3", "label": "C", "text": "Lựa chọn ba", "isCorrect": True},
                ],
                "correctAnswerIds": ["o1", "o3"],
            },
            {
                "id": "mr-stmt",
                "question": "Đánh dấu các mệnh đề đúng:",
                "questionType": "MULTIPLE_RESPONSE",
                "answerMode": "WRITTEN",
                "statements": [
                    {"label": "a", "text": "Mệnh đề Alpha", "isCorrect": True},
                    {"label": "b", "text": "Mệnh đề Beta", "isCorrect": False},
                ],
            },
        ]
        raw_docx = self.WordExamExporter.generate_docx(
            exam_title="Đề MR",
            subject="Tin học",
            exam_code="202",
            questions=qs,
            include_answer_key=False,
            include_omr_sheet=False,
        )
        with zipfile.ZipFile(io.BytesIO(raw_docx), "r") as zf:
            doc_xml = zf.read("word/document.xml").decode("utf-8")
        root = ET.fromstring(doc_xml)
        full_text = "".join(root.itertext())
        self.assertIn("[  ] A. Lựa chọn một", full_text)
        self.assertIn("[  ] B. Lựa chọn hai", full_text)
        self.assertIn("[  ] C. Lựa chọn ba", full_text)
        self.assertIn("[  ] a) Mệnh đề Alpha", full_text)
        self.assertIn("[  ] b) Mệnh đề Beta", full_text)
        self.assertNotIn("Đúng   [  ] Sai", full_text)


if __name__ == "__main__":
    unittest.main()
