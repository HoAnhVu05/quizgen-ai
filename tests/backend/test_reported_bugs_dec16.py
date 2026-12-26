import importlib
import importlib.util
import io
import os
import sqlite3
import sys
import tempfile
import unittest
import zipfile

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from shared.db_compat import resolve_canonical_account_ids, strip_scoped_user_suffix  # noqa: E402


def _has_pkg(mod_name: str) -> bool:
    try:
        mod = importlib.import_module(mod_name)
        top = sys.modules.get(mod_name.split(".")[0])
        return bool(getattr(mod, "__file__", None) and getattr(top, "__file__", None))
    except Exception:
        return False


def _load_module_from_file(mod_name: str, rel_path: str):
    abs_path = os.path.join(REPO_ROOT, rel_path)
    pkg_dir = os.path.dirname(abs_path)
    svc_root = os.path.dirname(pkg_dir)
    if svc_root not in sys.path:
        sys.path.insert(0, svc_root)
    spec = importlib.util.spec_from_file_location(mod_name, abs_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestReportedBugsDec16(unittest.TestCase):
    def test_resolve_canonical_account_ids_maps_scoped_staff_profile_to_base_user(self):
        self.assertEqual(strip_scoped_user_suffix("usr-001__staff"), "usr-001")
        self.assertEqual(strip_scoped_user_suffix("usr-001__stu"), "usr-001")

        with tempfile.TemporaryDirectory() as tmpdir:
            auth_db = os.path.join(tmpdir, "auth.db")
            conn = sqlite3.connect(auth_db)
            conn.execute(
                "CREATE TABLE users (id TEXT PRIMARY KEY, email TEXT, role TEXT, plan_tier TEXT, plan_expires_at TEXT)"
            )
            conn.execute(
                "CREATE TABLE user_role_profiles (id TEXT PRIMARY KEY, user_id TEXT, portal_scope TEXT, scoped_user_id TEXT)"
            )
            conn.execute(
                "INSERT INTO users VALUES ('usr-han', 'hanbich1506@gmail.com', 'lecturer', 'ENTERPRISE', NULL)"
            )
            conn.execute(
                "INSERT INTO user_role_profiles VALUES ('prof-1', 'usr-han', 'staff', 'usr-han__staff')"
            )
            conn.commit()
            conn.close()

            canon_uid, all_uids, u_row = resolve_canonical_account_ids(
                "usr-han__staff",
                auth_db_path=auth_db,
                database_url="",
            )
            self.assertEqual(canon_uid, "usr-han")
            self.assertIn("usr-han", all_uids)
            self.assertIn("usr-han__staff", all_uids)
            self.assertIn("usr-han__stu", all_uids)
            self.assertIsNotNone(u_row)
            self.assertEqual(u_row["plan_tier"], "ENTERPRISE")

    def test_exam_omr_pdf_and_word_full_width_tab_leaders(self):
        if not (_has_pkg("docx") and _has_pkg("PIL") and _has_pkg("reportlab") and _has_pkg("pypdf")):
            self.skipTest("docx/PIL/reportlab/pypdf not installed in minimal test env")
        exam_src_dir = os.path.join(REPO_ROOT, "services", "exam-service", "src")
        sys.path.insert(0, exam_src_dir)
        try:
            import importlib
            PDFExamExporter = importlib.import_module("exporters.pdf_exporter").PDFExamExporter
            WordExamExporter = importlib.import_module("exporters.word_exporter").WordExamExporter

            sample_qs = [
                {
                    "id": "q1",
                    "questionType": "SINGLE_CHOICE",
                    "answerMode": "MCQ_OMR",
                    "question": "Câu hỏi trắc nghiệm OMR?",
                    "options": [
                        {"id": "a", "label": "A", "text": "Đáp án A"},
                        {"id": "b", "label": "B", "text": "Đáp án B"},
                    ],
                    "correctAnswerId": "a",
                },
                {
                    "id": "q2",
                    "questionType": "SHORT_ANSWER",
                    "answerMode": "WRITTEN",
                    "question": "Câu hỏi tự luận 3 dòng 100%?",
                    "answerLines": 3,
                    "answerLineWidthPct": 100,
                },
                {
                    "id": "q3",
                    "questionType": "SHORT_ANSWER",
                    "answerMode": "WRITTEN",
                    "question": "Câu trả lời ngắn 1 dòng 100%?",
                    "answerLines": 1,
                    "answerLineWidthPct": 100,
                },
            ]

            omr_pdf = PDFExamExporter.generate_omr_50_pdf(
                questions=sample_qs,
                exam_standard="UNIVERSITY_ABCD",
            )
            self.assertTrue(omr_pdf.startswith(b"%PDF"))
            self.assertGreater(len(omr_pdf), 1000)

            docx_bytes = WordExamExporter.generate_docx(
                "Đề kiểm tra",
                "Lý luận chính trị",
                "101",
                sample_qs,
                include_omr_sheet=True,
                exam_standard="UNIVERSITY_ABCD",
            )
            with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
                names = zf.namelist()
                doc_xml = zf.read("word/document.xml").decode("utf-8")
            self.assertIn('w:leader="dot"', doc_xml)
            self.assertIn('w:leader="underscore"', doc_xml)
            # Unified OMR (Đợt C3): Word embeds ReportLab-rendered OMR image instead of raw text table
            self.assertIn("<w:drawing>", doc_xml)
            self.assertTrue(any(n.startswith("word/media/") and n.endswith(".png") for n in names))
            self.assertNotIn("[Đ] [S]", doc_xml)
        finally:
            if exam_src_dir in sys.path:
                sys.path.remove(exam_src_dir)


if __name__ == "__main__":
    unittest.main()
