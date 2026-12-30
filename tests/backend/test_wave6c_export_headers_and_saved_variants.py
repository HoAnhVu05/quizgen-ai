# -*- coding: utf-8 -*-
"""Wave 6C regression tests: UnifiedExportRequest config precedence, RFC 5987 headers, saved ExamVariantDB reconstruction & unified_export bounds/IDOR."""

from __future__ import annotations

import csv
import importlib
import io
import os
import shutil
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient
from jose import jwt

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAM_SVC_DIR = REPO_ROOT / "services" / "exam-service"
SHARED_DIR = REPO_ROOT / "shared"
TEST_SECRET = "w6c-exam-test-secret-key-at-least-32bytes"

for _p in (str(REPO_ROOT), str(SHARED_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _load_pkg(pkg_name: str, service_dir: Path, entry: str = "main"):
    _cleanup_pkg(pkg_name)
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(service_dir / "src")]
    pkg.__package__ = pkg_name
    sys.modules[pkg_name] = pkg
    return importlib.import_module(f"{pkg_name}.{entry}")


def _cleanup_pkg(pkg_name: str) -> None:
    db_mod = sys.modules.get(f"{pkg_name}.database")
    if db_mod is not None and hasattr(db_mod, "engine"):
        try:
            db_mod.engine.dispose()
        except Exception:
            pass
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)


class TestWave6CExportHeadersAndSavedVariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="quizgen_w6c_exam_")
        cls.db_path = Path(cls.tmpdir) / "exam.db"
        cls.env_patch = mock.patch.dict(
            os.environ,
            {
                "DATABASE_URL": f"sqlite:///{cls.db_path.as_posix()}",
                "SECRET_KEY": TEST_SECRET,
                "JWT_SECRET": TEST_SECRET,
                "INTERNAL_GATEWAY_SECRET": "w6c-gw-secret",
                "ENVIRONMENT": "production",
                "ALLOW_MOCK_AUTH": "false",
                "REDIS_HOST": "127.0.0.1",
                "REDIS_PORT": "16396",
            },
            clear=False,
        )
        cls.env_patch.start()
        cls.addClassCleanup(cls.env_patch.stop)
        cls.pkg = "w6c_exam_svc"
        cls.addClassCleanup(_cleanup_pkg, cls.pkg)
        cls.addClassCleanup(shutil.rmtree, cls.tmpdir, True)

        cls.main_mod = _load_pkg(cls.pkg, EXAM_SVC_DIR, "main")
        cls.db_mod = importlib.import_module(f"{cls.pkg}.database")
        cls.models_mod = importlib.import_module(f"{cls.pkg}.models")
        cls.fmt_mod = importlib.import_module(f"{cls.pkg}.exam_formatters")
        cls.db_mod.Base.metadata.create_all(bind=cls.db_mod.engine)
        cls.client = TestClient(cls.main_mod.app)

    def setUp(self):
        with self.db_mod.SessionLocal() as db:
            db.query(self.models_mod.ExamVariantDB).delete()
            db.query(self.models_mod.ExamDB).delete()
            db.query(self.models_mod.QuestionDB).delete()
            db.query(self.models_mod.SystemActivityDB).delete()

            q1 = {
                "id": "q1",
                "questionType": "SINGLE_CHOICE",
                "answerMode": "MCQ_OMR",
                "question": "Câu một: 1+1=?",
                "options": [
                    {"id": "A", "label": "A", "text": "2", "isCorrect": True},
                    {"id": "B", "label": "B", "text": "3", "isCorrect": False},
                ],
                "correctAnswerId": "A",
            }
            q2 = {
                "id": "q2",
                "questionType": "SINGLE_CHOICE",
                "answerMode": "MCQ_OMR",
                "question": "Câu hai: 2+2=?",
                "options": [
                    {"id": "A", "label": "A", "text": "4", "isCorrect": True},
                    {"id": "B", "label": "B", "text": "5", "isCorrect": False},
                ],
                "correctAnswerId": "A",
            }
            db.add(self.models_mod.QuestionDB(
                id="q-other-b", source_chunk_id="c1", textbook_name="B", chapter="Ch 1",
                bloom_level="Nhận biết", question_text="Secret B?",
                options=[{"id": "A", "label": "A", "text": "1"}], correct_answer_id="A",
                explanation="", confidence_score=90, status="approved", created_by="lec-B",
            ))
            db.add(self.models_mod.ExamDB(
                id="ex-saved-1", user_id="lec-A", title="Đề kiểm tra", subject="Toán",
                exam_codes=["101", "102"], selected_question_ids=["q1", "q2"],
                questions_snapshot=[q1, q2], format="zip",
            ))
            db.add_all([
                self.models_mod.ExamVariantDB(
                    id="v-101", exam_id="ex-saved-1", exam_code="101",
                    question_sequence=["q1", "q2"],
                    options_permutation=[{"q1": ["A", "B"]}, {"q2": ["A", "B"]}],
                    answer_keys=[{"questionNumber": 1, "correctOption": "A"}, {"questionNumber": 2, "correctOption": "A"}],
                ),
                self.models_mod.ExamVariantDB(
                    id="v-102", exam_id="ex-saved-1", exam_code="102",
                    question_sequence=["q2", "q1"],
                    options_permutation=[{"q2": ["B", "A"]}, {"q1": ["B", "A"]}],
                    answer_keys=[{"questionNumber": 1, "correctOption": "B"}, {"questionNumber": 2, "correctOption": "B"}],
                ),
            ])
            db.commit()

    def _hdr(self, uid: str, role: str = "lecturer") -> dict:
        tok = jwt.encode({"id": uid, "role": role, "email": f"{uid}@uth.edu.vn"}, TEST_SECRET, algorithm="HS256")
        return {"Authorization": f"Bearer {tok}"}

    def test_unified_export_request_preserves_top_level_and_config_precedence(self):
        req = self.models_mod.UnifiedExportRequest(
            omrMode="per_variant",
            examStandard="THPT_2025",
            config={
                "examCodeCount": 6,
                "baseExamCode": 201,
                "includeOmrSheet": False,
                "includeAnswerKey": False,
                "includeExplanation": True,
                "mergeMode": "zip",
                "shuffleQuestions": False,
                "shuffleOptions": False,
            },
        )
        self.assertEqual(req.get_omr_mode(), "per_variant")
        self.assertEqual(req.get_exam_standard(), "THPT_2025")
        self.assertEqual(req.get_exam_code_count(), 6)
        self.assertEqual(req.get_base_code(), 201)
        self.assertFalse(req.get_include_omr_sheet())
        self.assertFalse(req.get_include_answer_key())
        self.assertTrue(req.get_include_explanation())
        self.assertEqual(req.get_merge_mode(), "zip")
        self.assertFalse(req.get_shuffle_questions())
        self.assertFalse(req.get_shuffle_options())

    def test_rfc5987_headers_handle_vietnamese_and_strip_crlf(self):
        h = self.fmt_mod.build_attachment_headers('Đề thi\r\nX-Injected: 1"bad.pdf')
        cd = h["Content-Disposition"]
        self.assertNotIn("\r", cd)
        self.assertNotIn("\n", cd)
        self.assertIn("filename*=UTF-8''", cd)

        r = self.client.post(
            "/export/pdf",
            json={
                "title": "Test",
                "examCode": "Đề số 1",
                "questions": [{"id": "q1", "question": "1+1=?", "options": [{"id": "A", "label": "A", "text": "2"}], "correctAnswerId": "A"}],
            },
            headers=self._hdr("lec-A"),
        )
        self.assertEqual(r.status_code, 200)
        self.assertIn("filename*=UTF-8''", r.headers.get("content-disposition", ""))

    def test_download_saved_exam_reconstructs_exact_variants_and_blocks_idor(self):
        self.assertEqual(self.client.get("/exams/ex-saved-1/download?format=zip", headers=self._hdr("lec-B")).status_code, 403)

        with mock.patch.object(self.main_mod, "_is_qti_export_enabled", return_value=False):
            r_zip = self.client.get("/exams/ex-saved-1/download?format=zip", headers=self._hdr("lec-A"))
        self.assertEqual(r_zip.status_code, 200, r_zip.text)
        with zipfile.ZipFile(io.BytesIO(r_zip.content)) as zf:
            names = zf.namelist()
            self.assertIn("De_Thi_PDF/De_Thi_MaDe_101.pdf", names)
            self.assertIn("De_Thi_PDF/De_Thi_MaDe_102.pdf", names)
            csv_txt = zf.read("Dap_An_Va_Ma_Tran/Ma_Tran_Dap_An_Tong_Hop.csv").decode("utf-8-sig")
            rows = list(csv.reader(io.StringIO(csv_txt)))
            self.assertEqual(rows[1][1:], ["A", "B"])
            self.assertEqual(rows[2][1:], ["A", "B"])

        r_pdf = self.client.get("/exams/ex-saved-1/download?format=pdf", headers=self._hdr("lec-A"))
        self.assertEqual(r_pdf.status_code, 200)
        self.assertTrue(r_pdf.content.startswith(b"%PDF-"))

        r_docx = self.client.get("/exams/ex-saved-1/download?format=docx", headers=self._hdr("lec-A"))
        self.assertEqual(r_docx.status_code, 200)
        self.assertTrue(r_docx.content.startswith(b"PK\x03\x04"))

    def test_unified_export_bounds_and_cross_tenant_idor(self):
        r_cap = self.client.post(
            "/export/unified",
            json={
                "format": "pdf",
                "examCodeCount": 51,
                "questions": [{"id": "q1", "question": "1?", "options": [{"id": "A", "label": "A", "text": "1"}], "correctAnswerId": "A"}],
            },
            headers=self._hdr("lec-A"),
        )
        self.assertEqual(r_cap.status_code, 400)

        r_idor = self.client.post(
            "/export/unified",
            json={"format": "pdf", "selectedQuestionIds": ["q-other-b"]},
            headers=self._hdr("lec-A"),
        )
        self.assertEqual(r_idor.status_code, 400)


if __name__ == "__main__":
    unittest.main()
