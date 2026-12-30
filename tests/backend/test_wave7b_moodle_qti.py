# -*- coding: utf-8 -*-
"""Wave 7B unit tests for Moodle XML, QTI 2.1 manifest & routers/moodle.py fixes."""

import base64
import importlib
import io
import json
import os
import sys
import types
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch
from xml.etree import ElementTree as ET

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAM_SRC = REPO_ROOT / "services" / "exam-service" / "src"

TINY_PNG = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
SVG_XSS = (
    "data:image/svg+xml;base64,"
    + base64.b64encode(b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>').decode("ascii")
)


def _has_pkg(mod_name: str) -> bool:
    try:
        mod = importlib.import_module(mod_name)
        top = sys.modules.get(mod_name.split(".")[0])
        return bool(getattr(mod, "__file__", None) and getattr(top, "__file__", None))
    except Exception:
        return False


def _load_moodle_router_isolated():
    pkg_name = "exam_svc_wave7b_moodle_test"
    prev_keys = set(sys.modules.keys())
    prev_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(EXAM_SRC)]
    sys.modules[pkg_name] = pkg
    try:
        return importlib.import_module(f"{pkg_name}.routers.moodle"), prev_keys, prev_db_url
    except Exception:
        for k in list(sys.modules.keys()):
            if k not in prev_keys:
                sys.modules.pop(k, None)
        if prev_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev_db_url
        raise


def _cleanup_isolated(prev_keys, prev_db_url):
    for k in list(sys.modules.keys()):
        if k not in prev_keys:
            sys.modules.pop(k, None)
    if prev_db_url is None:
        os.environ.pop("DATABASE_URL", None)
    else:
        os.environ["DATABASE_URL"] = prev_db_url


class TestWave7BMoodleXmlAndQti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if str(EXAM_SRC) not in sys.path:
            sys.path.insert(0, str(EXAM_SRC))
        cls.MoodleXMLExporter = importlib.import_module("exporters.moodle_xml_exporter").MoodleXMLExporter
        cls.QTIExporter = importlib.import_module("exporters.qti_exporter").QTIExporter

    def test_xml_control_chars_stripped_and_svg_data_uri_blocked(self):
        qs = [
            {
                "id": "q-ctrl",
                "questionType": "SINGLE_CHOICE",
                "question": "Kiểm tra\x00 XML\x0b control\x08?",
                "imageUrl": SVG_XSS,
                "points": "1,5",
                "options": [
                    {"id": "a", "label": "A", "text": "Đáp án\x00 đúng", "isCorrect": True},
                    {"id": "b", "label": "B", "text": "Đáp án sai", "isCorrect": False},
                ],
                "correctAnswerId": "a",
            }
        ]
        xml_str = self.MoodleXMLExporter.export_moodle_xml(title="Test\x00 SVG", questions=qs)
        root = ET.fromstring(xml_str.encode("utf-8"))
        mc = root.find("./question[@type='multichoice']")
        self.assertIsNotNone(mc)
        self.assertIsNone(mc.find("./questiontext/file"))
        self.assertNotIn("@@PLUGINFILE@@", mc.findtext("./questiontext/text") or "")
        self.assertAlmostEqual(float(mc.findtext("defaultgrade")), 1.5, places=4)

    def test_multiple_response_penalty_and_is_correct_fallback(self):
        qs = [
            {
                "id": "mr-1",
                "questionType": "MULTIPLE_RESPONSE",
                "question": "Chọn 2 đáp án đúng trong 5 lựa chọn:",
                "options": [
                    {"id": "o1", "label": "A", "text": "Đúng 1", "isCorrect": True},
                    {"id": "o2", "label": "B", "text": "Đúng 2", "isCorrect": True},
                    {"id": "o3", "label": "C", "text": "Sai 1", "isCorrect": False},
                    {"id": "o4", "label": "D", "text": "Sai 2", "isCorrect": False},
                    {"id": "o5", "label": "E", "text": "Sai 3", "isCorrect": False},
                ],
            }
        ]
        xml_str = self.MoodleXMLExporter.export_moodle_xml(title="MR Penalty", questions=qs)
        root = ET.fromstring(xml_str.encode("utf-8"))
        fracs = [a.attrib["fraction"] for a in root.findall("./question[@type='multichoice']/answer")]
        self.assertEqual(fracs, ["50", "50", "-33.33333", "-33.33333", "-33.33333"])
        self.assertAlmostEqual(sum(float(f) for f in fracs), 0.0, places=3)

    def test_single_choice_empty_correct_id_does_not_match_blank(self):
        qs = [
            {
                "id": "sc-empty",
                "questionType": "SINGLE_CHOICE",
                "question": "Câu dùng isCorrect:",
                "correctAnswerId": "",
                "options": [
                    {"id": "", "label": "A", "text": "Sai dù id rỗng", "isCorrect": False},
                    {"id": "opt-2", "label": "B", "text": "Đúng theo cờ", "isCorrect": True},
                ],
            }
        ]
        xml_str = self.MoodleXMLExporter.export_moodle_xml(title="SC Empty", questions=qs)
        root = ET.fromstring(xml_str.encode("utf-8"))
        fracs = [a.attrib["fraction"] for a in root.findall("./question[@type='multichoice']/answer")]
        self.assertEqual(fracs, ["0", "100"])

    def test_group_passage_mr_and_empty_true_false_guard(self):
        qs = [
            {
                "id": "gp-mr",
                "questionType": "GROUP_PASSAGE",
                "passageData": {"title": "Đoạn văn", "content": "Nội dung mẫu."},
                "question": "Chọn 2 ý đúng:",
                "options": [
                    {"id": "1", "label": "A", "text": "A"},
                    {"id": "2", "label": "B", "text": "B"},
                    {"id": "3", "label": "C", "text": "C"},
                ],
                "correctAnswerIds": ["1", "2"],
            },
            {
                "id": "tf-empty",
                "questionType": "TRUE_FALSE_GROUP",
                "question": "Câu T/F thiếu statements",
                "statements": [],
            },
        ]
        xml_str = self.MoodleXMLExporter.export_moodle_xml(title="GP & TF", questions=qs)
        root = ET.fromstring(xml_str.encode("utf-8"))
        types_out = [q.attrib.get("type") for q in root.findall("question")]
        self.assertNotIn("cloze", types_out)
        mc = root.find("./question[@type='multichoice']")
        self.assertIsNotNone(mc)
        self.assertEqual(mc.findtext("single"), "false")
        self.assertIn("essay", types_out)

    def test_short_answer_zero_list_and_empty_wildcard(self):
        qs = [
            {"id": "sa-0", "questionType": "SHORT_ANSWER", "question": "Giá trị cos(pi/2)?", "shortAnswer": 0},
            {"id": "sa-list", "questionType": "SHORT_ANSWER", "question": "Cổng web?", "shortAnswer": ["443", "HTTPS"]},
            {"id": "sa-empty", "questionType": "SHORT_ANSWER", "question": "Chưa có đáp án", "shortAnswer": ""},
        ]
        xml_str = self.MoodleXMLExporter.export_moodle_xml(title="SA Edge", questions=qs)
        root = ET.fromstring(xml_str.encode("utf-8"))
        sa_nodes = root.findall("./question[@type='shortanswer']")
        self.assertEqual(len(sa_nodes), 3)
        self.assertEqual([a.findtext("text") for a in sa_nodes[0].findall("answer")], ["0"])
        self.assertEqual([a.findtext("text") for a in sa_nodes[1].findall("answer")], ["443", "HTTPS"])
        self.assertEqual([a.findtext("text") for a in sa_nodes[2].findall("answer")], ["*"])

    def test_multi_variant_merged_moodle_xml_keeps_all_variants(self):
        variants = [
            {"examCode": "101", "questions": [{"id": "q1", "questionType": "SHORT_ANSWER", "question": "Đề 101?", "shortAnswer": "1"}]},
            {"examCode": "102", "questions": [{"id": "q2", "questionType": "SHORT_ANSWER", "question": "Đề 102?", "shortAnswer": "2"}]},
            {"examCode": "103", "questions": [{"id": "q3", "questionType": "SHORT_ANSWER", "question": "Đề 103?", "shortAnswer": "3"}]},
        ]
        xml_str = self.MoodleXMLExporter.export_multi_variant_moodle_xml(
            variants, exam_title="Thi Cuối Kỳ", subject_name="Toán",
        )
        root = ET.fromstring(xml_str.encode("utf-8"))
        cats = [q.findtext("./category/text") for q in root.findall("./question[@type='category']")]
        self.assertEqual(cats, ["$course$/top/Toán - MaDe 101", "$course$/top/Toán - MaDe 102", "$course$/top/Toán - MaDe 103"])
        self.assertEqual(len(root.findall("./question[@type='shortanswer']")), 3)

    def test_qti_delegates_moodle_xml_and_binds_per_item_media_in_manifest(self):
        if not (_has_pkg("docx") and _has_pkg("PIL")):
            self.skipTest("python-docx or Pillow not installed")
        qs = [
            {
                "id": "tf-1",
                "questionType": "TRUE_FALSE_GROUP",
                "question": "Xét các nhận định:",
                "imageUrl": TINY_PNG,
                "statements": [
                    {"label": "a", "text": "Đúng", "isCorrect": True},
                    {"label": "b", "text": "Sai", "isCorrect": False},
                ],
            },
            {
                "id": "mr-3",
                "questionType": "MULTIPLE_RESPONSE",
                "question": "Chọn 3 ý:",
                "options": [
                    {"id": "1", "label": "A", "text": "1"},
                    {"id": "2", "label": "B", "text": "2"},
                    {"id": "3", "label": "C", "text": "3"},
                ],
                "correctAnswerIds": ["1", "2", "3"],
            },
            {
                "id": "sc-noid",
                "questionType": "SINGLE_CHOICE",
                "question": "Không có id:",
                "options": [
                    {"label": "A", "text": "Sai", "isCorrect": False},
                    {"label": "B", "text": "Đúng", "isCorrect": True},
                ],
            },
        ]
        moodle_xml = self.QTIExporter.export_canvas_moodle_xml(title="Delegated", questions=qs)
        self.assertIn("<![CDATA[", moodle_xml)
        m_root = ET.fromstring(moodle_xml.encode("utf-8"))
        self.assertIsNotNone(m_root.find("./question[@type='cloze']"))
        self.assertIn("@@PLUGINFILE@@/", m_root.findtext("./question[@type='cloze']/questiontext/text") or "")
        mc_nodes = m_root.findall("./question[@type='multichoice']")
        self.assertEqual(len(mc_nodes), 2)
        mr_fracs = [a.attrib["fraction"] for a in mc_nodes[0].findall("answer")]
        sc_fracs = [a.attrib["fraction"] for a in mc_nodes[1].findall("answer")]
        self.assertEqual(mr_fracs, ["33.33333", "33.33333", "33.33333"])
        self.assertEqual(sc_fracs, ["0", "100"])

        zbytes = self.QTIExporter.export_qti21_package_zip(title="QTI Media", questions=qs)
        with zipfile.ZipFile(io.BytesIO(zbytes), "r") as zf:
            manifest = ET.fromstring(zf.read("imsmanifest.xml").decode("utf-8"))
            ns = {"cp": "http://www.imsglobal.org/xsd/imscp_v1p1"}
            item_resources = [
                r for r in manifest.findall(".//cp:resource", ns)
                if r.attrib.get("type") == "imsqti_item_xmlv2p1"
            ]
            media_bound_items = [
                [f.attrib["href"] for f in r.findall("cp:file", ns)]
                for r in item_resources
                if any(f.attrib["href"].startswith("items/media/img_") for f in r.findall("cp:file", ns))
            ]
            self.assertEqual(len(media_bound_items), 1)
            self.assertEqual(len(media_bound_items[0]), 2)

    def test_moodle_router_multivariant_rfc5987_and_idor_forwarding(self):
        moodle_router, prev_keys, prev_db_url = _load_moodle_router_isolated()
        try:
            resp = moodle_router.build_moodle_xml_response(
                exam_title="Kiểm tra giữa kỳ",
                subject_name="Giải tích",
                selected_variants=[
                    {"examCode": "101", "questions": [{"id": "q1", "questionType": "SHORT_ANSWER", "question": "A?", "shortAnswer": "1"}]},
                    {"examCode": "102", "questions": [{"id": "q2", "questionType": "SHORT_ANSWER", "question": "B?", "shortAnswer": "2"}]},
                ],
                merge_mode="single",
                code_label="2_MãĐề",
                timestamp="20261230_120000",
                exam_standard=None,
                exam_language="vi",
                include_explanation=True,
                true_false_mode="cloze",
            )
            self.assertIn("filename*=", resp.headers.get("content-disposition", ""))
            root = ET.fromstring(resp.body)
            cats = [q.findtext("./category/text") for q in root.findall("./question[@type='category']")]
            self.assertIn("$course$/top/Giải tích - MaDe 101", cats)
            self.assertIn("$course$/top/Giải tích - MaDe 102", cats)

            fake_exam = types.SimpleNamespace(
                user_id="LECTURER-B",
                questions_snapshot=json.dumps([{"id": "q1", "question": "Q?", "shortAnswer": "1", "questionType": "SHORT_ANSWER"}]),
            )
            q_mock = MagicMock()
            q_mock.filter.return_value = q_mock
            q_mock.first.return_value = fake_exam
            db = MagicMock()
            db.query.return_value = q_mock
            lecturer_b = {"user_id": "lecturer-b", "email": "b@uth.edu.vn", "role": "lecturer"}
            with patch.object(moodle_router, "_resolve_questions", return_value=[{"id": "q1"}]) as mock_res:
                out = moodle_router._resolve_exam_snapshot_questions(None, "exam-b", ["q1"], db, lecturer_b)
            self.assertEqual(out, [{"id": "q1"}])
            self.assertEqual(mock_res.call_args.kwargs.get("current_user"), lecturer_b)
        finally:
            _cleanup_isolated(prev_keys, prev_db_url)


if __name__ == "__main__":
    unittest.main()
