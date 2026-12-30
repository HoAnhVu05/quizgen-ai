# -*- coding: utf-8 -*-
"""Wave 5B regression tests: exam-service fail-closed auth, JWT blacklist, RBAC, IDOR, Bloom SQL & ExportQtiRequest."""

from __future__ import annotations

import hashlib
import importlib
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient
from jose import jwt

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAM_SVC_DIR = REPO_ROOT / "services" / "exam-service"
SHARED_DIR = REPO_ROOT / "shared"
TEST_SECRET = "w5b-exam-auth-test-secret-key-32bytes"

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


class TestWave5BExamAuthRbacIdor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="quizgen_w5b_exam_")
        cls.db_path = Path(cls.tmpdir) / "exam.db"
        cls.env_patch = mock.patch.dict(
            os.environ,
            {
                "DATABASE_URL": f"sqlite:///{cls.db_path.as_posix()}",
                "SECRET_KEY": TEST_SECRET,
                "JWT_SECRET": TEST_SECRET,
                "INTERNAL_GATEWAY_SECRET": "w5b-gw-secret",
                "ENVIRONMENT": "production",
                "ALLOW_MOCK_AUTH": "false",
                "REDIS_HOST": "127.0.0.1",
                "REDIS_PORT": "16398",
            },
            clear=False,
        )
        cls.env_patch.start()
        cls.addClassCleanup(cls.env_patch.stop)
        cls.pkg = "w5b_exam_svc"
        cls.addClassCleanup(_cleanup_pkg, cls.pkg)
        cls.addClassCleanup(shutil.rmtree, cls.tmpdir, True)

        cls.main_mod = _load_pkg(cls.pkg, EXAM_SVC_DIR, "main")
        cls.auth_mod = importlib.import_module(f"{cls.pkg}.auth")
        cls.cache_mod = importlib.import_module(f"{cls.pkg}.cache")
        cls.db_mod = importlib.import_module(f"{cls.pkg}.database")
        cls.models_mod = importlib.import_module(f"{cls.pkg}.models")
        cls.bloom_mod = importlib.import_module(f"{cls.pkg}.exam_bloom")
        cls.cache_mod.cache.is_connected = False
        cls.cache_mod.cache.client = None
        cls.cache_mod.cache._memory_store.clear()

        cls.db_mod.Base.metadata.create_all(bind=cls.db_mod.engine)
        cls.client = TestClient(cls.main_mod.app)

    def setUp(self):
        self.cache_mod.cache._memory_store.clear()
        with self.db_mod.SessionLocal() as db:
            db.query(self.models_mod.QuestionAuditLogDB).delete()
            db.query(self.models_mod.ExamVariantDB).delete()
            db.query(self.models_mod.ExamAuditLogDB).delete()
            db.query(self.models_mod.ExamDB).delete()
            db.query(self.models_mod.QuestionDB).delete()
            db.query(self.models_mod.SystemActivityDB).delete()
            db.add_all([
                self.models_mod.QuestionDB(
                    id="q-a1", source_chunk_id="c1", textbook_name="Book A", chapter="Ch 1",
                    bloom_level="Nhận biết", question_text="A1?",
                    options=[{"id": "A", "label": "A", "text": "1"}, {"id": "B", "label": "B", "text": "2"}],
                    correct_answer_id="A", explanation="ok", confidence_score=90, status="pending", created_by="lec-A",
                ),
                self.models_mod.QuestionDB(
                    id="q-b1", source_chunk_id="c2", textbook_name="Book B", chapter="Ch 1",
                    bloom_level="Remember", question_text="B1?",
                    options=[{"id": "A", "label": "A", "text": "1"}, {"id": "B", "label": "B", "text": "2"}],
                    correct_answer_id="A", explanation="ok", confidence_score=95, status="approved", created_by="lec-B",
                ),
                self.models_mod.ExamDB(
                    id="ex-b1", user_id="lec-B", title="Exam B", subject="Math",
                    exam_codes=["101"], selected_question_ids=["q-b1"], questions_snapshot=[], format="docx",
                ),
                self.models_mod.ExamDB(
                    id="ex-u1", user_id="usr-lec-001", title="Exam U1", subject="CS",
                    exam_codes=["101"], selected_question_ids=[], questions_snapshot=[], format="docx",
                ),
            ])
            db.commit()

    def _tok(self, uid: str, role: str = "lecturer", email: str = "") -> str:
        return jwt.encode({"id": uid, "role": role, "email": email or f"{uid}@uth.edu.vn"}, TEST_SECRET, algorithm="HS256")

    def _hdr(self, uid: str, role: str = "lecturer") -> dict:
        return {"Authorization": f"Bearer {self._tok(uid, role)}"}

    def test_auth_fail_closed_gateway_mock_default_and_revoked_jwt(self):
        with mock.patch.dict(os.environ, {"INTERNAL_GATEWAY_SECRET": ""}, clear=False):
            self.assertFalse(self.auth_mod._is_trusted_gateway("anything"))
            r = self.client.get("/questions", headers={"X-User-Id": "admin", "X-User-Role": "admin"})
            self.assertEqual(r.status_code, 401)

        with mock.patch.dict(os.environ, {"ENVIRONMENT": "development", "ALLOW_MOCK_AUTH": ""}, clear=False):
            r_dev = self.client.get("/questions")
            self.assertEqual(r_dev.status_code, 401)

        tok = self._tok("lec-A")
        self.cache_mod.cache.revoke_token(hashlib.sha256(tok.encode("utf-8")).hexdigest())
        r_rev = self.client.get("/questions", headers={"Authorization": f"Bearer {tok}"})
        self.assertEqual(r_rev.status_code, 401)

    def test_exports_shuffle_auth_bounds_idor_and_qti_config(self):
        q_payload = {"questions": [{"id": "q1", "question": "1+1=?", "options": [{"id": "A", "label": "A", "text": "2"}], "correctAnswerId": "A"}]}
        for path in ("/generate-variants", "/shuffle"):
            self.assertEqual(self.client.post(path, json=q_payload).status_code, 401)
            self.assertEqual(self.client.post(path, json=q_payload, headers=self._hdr("stu-1", "student")).status_code, 403)
            self.assertEqual(
                self.client.post(path, json={**q_payload, "examCodeCount": 51}, headers=self._hdr("lec-A")).status_code,
                400,
            )
            # lec-A trying to shuffle lec-B's question ID must NOT resolve it
            r_idor = self.client.post(path, json={"selectedQuestionIds": ["q-b1"]}, headers=self._hdr("lec-A"))
            self.assertEqual(r_idor.status_code, 400)

        with mock.patch.object(self.main_mod, "_is_qti_export_enabled", return_value=True):
            r_zip = self.client.post("/export/qti", json={**q_payload, "format": "zip", "config": {"examStandard": "UNIVERSITY_ABCD"}}, headers=self._hdr("lec-A"))
            self.assertEqual(r_zip.status_code, 200)
            self.assertIn("zip", r_zip.headers.get("content-type", ""))
            r_xml = self.client.post("/export/qti", json={**q_payload, "format": "xml"}, headers=self._hdr("lec-A"))
            self.assertEqual(r_xml.status_code, 200)
            self.assertIn("xml", r_xml.headers.get("content-type", ""))

    def test_review_endpoints_auth_idor_validation_and_audit_identity(self):
        self.assertEqual(self.client.post("/questions/batch-approve", json={"questionIds": ["q-a1"]}).status_code, 401)
        self.assertEqual(self.client.post("/questions/batch-approve", json={"questionIds": ["q-a1"]}, headers=self._hdr("stu-1", "student")).status_code, 403)
        self.assertEqual(self.client.post("/questions/batch-approve", json={"questionIds": ["q-b1"]}, headers=self._hdr("lec-A")).status_code, 403)
        self.assertEqual(self.client.patch("/questions/q-b1/status", json={"status": "approved"}, headers=self._hdr("lec-A")).status_code, 403)
        self.assertEqual(self.client.patch("/questions/q-a1/status", json={"status": "hacked"}, headers=self._hdr("lec-A")).status_code, 400)
        self.assertEqual(self.client.post("/questions/q-b1/review", json={"action": "reject"}, headers=self._hdr("lec-A")).status_code, 403)
        self.assertEqual(self.client.post("/questions/q-a1/review", json={"action": "nope"}, headers=self._hdr("lec-A")).status_code, 400)

        # Verify lec-B's question was untouched in DB
        with self.db_mod.SessionLocal() as db:
            self.assertEqual(db.query(self.models_mod.QuestionDB).filter_by(id="q-b1").one().status, "approved")

        # Valid owner review ignores spoofed lecturerId
        r_ok = self.client.post(
            "/questions/q-a1/review",
            json={"action": "approve", "lecturerId": "spoofed-admin"},
            headers=self._hdr("lec-A"),
        )
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(r_ok.json()["auditLog"]["lecturerId"], "lec-A")

    def test_analytics_rbac_scoping_and_bloom_empty_english(self):
        for ep in ("/exams/analytics", "/questions/q-b1/audit-logs", "/audit-logs/questions", "/analytics/bloom", "/analytics/dashboard", "/activities"):
            self.assertEqual(self.client.get(ep).status_code, 401, ep)
            self.assertEqual(self.client.get(ep, headers=self._hdr("stu-1", "student")).status_code, 403, ep)

        self.assertEqual(self.client.get("/questions/q-b1/audit-logs", headers=self._hdr("lec-A")).status_code, 403)
        r_an = self.client.get("/exams/analytics", headers=self._hdr("lec-A"))
        self.assertEqual(r_an.status_code, 200)
        self.assertEqual(r_an.json()["totalQuestions"], 1)
        self.assertEqual(r_an.json()["totalExamsPackaged"], 0)

        # Bloom SQL aggregation: English label + empty bank status
        with self.db_mod.SessionLocal() as db:
            stats_b = self.bloom_mod.calculate_bloom_taxonomy_stats(db, owner_aliases=["lec-B"])
            self.assertEqual(stats_b["distribution"]["nhanBiet"]["count"], 1)
            stats_empty = self.bloom_mod.calculate_bloom_taxonomy_stats(db, owner_aliases=["no-such-user"])
            self.assertEqual(stats_empty["summary"]["balanceStatus"], "empty")

    def test_questions_and_exams_idor_and_save_null_options(self):
        # usr-lec-001 must NOT bypass scoping via ?user_id=lec-B
        r_q = self.client.get("/questions", params={"user_id": "lec-B"}, headers=self._hdr("usr-lec-001"))
        self.assertEqual(r_q.status_code, 200)
        self.assertEqual(r_q.json(), [])

        r_e = self.client.get("/exams", params={"user_id": "lec-B"}, headers=self._hdr("usr-lec-001"))
        self.assertEqual(r_e.status_code, 200)
        self.assertEqual([x["id"] for x in r_e.json()], ["ex-u1"])

        self.assertEqual(self.client.get("/questions/q-b1", headers=self._hdr("lec-A")).status_code, 403)
        self.assertEqual(self.client.put("/questions/q-b1", json={"question": "hacked"}, headers=self._hdr("lec-A")).status_code, 403)
        self.assertEqual(self.client.post("/questions", json={"question": "s", "options": []}, headers=self._hdr("stu-1", "student")).status_code, 403)

        r_create = self.client.post("/questions", json={"question": "A2?", "options": [], "created_by": "lec-B"}, headers=self._hdr("lec-A"))
        self.assertEqual(r_create.status_code, 201)
        self.assertEqual(r_create.json()["createdBy"], "lec-A")

        # save_exam_record with options: null and colliding question ID q-b1 must succeed 201 & NOT overwrite lec-B's question
        r_save = self.client.post(
            "/exams/save",
            json={
                "title": "New Exam A",
                "subject": "Math",
                "questions": [{"id": "q-b1", "question": "OVERWRITE ATTEMPT", "options": None}],
                "variants": [{"examCode": "101", "questions": [{"id": "q-b1", "options": None}], "answerKey": []}],
            },
            headers=self._hdr("lec-A"),
        )
        self.assertEqual(r_save.status_code, 201, r_save.text)
        with self.db_mod.SessionLocal() as db:
            self.assertEqual(db.query(self.models_mod.QuestionDB).filter_by(id="q-b1").one().question_text, "B1?")


if __name__ == "__main__":
    unittest.main()
