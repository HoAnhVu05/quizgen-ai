# -*- coding: utf-8 -*-
"""Regression tests for Prod 4-step stability hotfix (Mức 1)."""

from __future__ import annotations

import importlib
import os
import shutil
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVICES_DIR = REPO_ROOT / "services"
SHARED_DIR = REPO_ROOT / "shared"
AI_SERVICE_DIR = SERVICES_DIR / "ai-service"

for _p in (str(REPO_ROOT), str(SHARED_DIR), str(AI_SERVICE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _load_pkg(pkg_name: str, service_dir: Path, submod: str = "main"):
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(service_dir / "src")]
    pkg.__package__ = pkg_name
    sys.modules[pkg_name] = pkg
    return importlib.import_module(f"{pkg_name}.{submod}")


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


class RemoteProtocolError(Exception):
    """Fake HTTPX/httpcore transport exception matched by class name."""


class TestGeminiCooldownAndFailover(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env_patch = mock.patch.dict(os.environ, {"QUANTA_DISABLE_REDIS": "1"}, clear=False)
        cls.env_patch.start()
        cls.addClassCleanup(cls.env_patch.stop)
        cls.pkg = "muc1_ai_svc"
        cls.addClassCleanup(_cleanup_pkg, cls.pkg)
        cls.store = _load_pkg(cls.pkg, AI_SERVICE_DIR, "quanta_v3.shared_runtime_store")
        cls.gen_rt = importlib.import_module(f"{cls.pkg}.generator_runtime")

    def setUp(self):
        self.store.clear_all_model_cooldowns()

    def test_01_record_gemini_error_cooldown_classification(self):
        k1 = "fp-key-1"
        k2 = "fp-key-2"

        kind_403 = self.store.record_gemini_error_cooldown(
            "gemini-2.5-flash", k1, RuntimeError("403 PERMISSION_DENIED: API_KEY_INVALID")
        )
        self.assertEqual(kind_403, "auth_key_error")
        self.assertTrue(self.store.is_model_in_cooldown("gemini-2.5-flash", k1))
        self.assertFalse(self.store.is_model_in_cooldown("gemini-2.5-flash", k2))
        self.assertFalse(self.store.is_model_in_cooldown("gemini-2.5-flash", "*"))

        self.store.clear_all_model_cooldowns()
        kind_to = self.store.record_gemini_error_cooldown(
            "gemini-2.5-flash", k1, TimeoutError("read timed out")
        )
        self.assertEqual(kind_to, "server_error")
        self.assertTrue(self.store.is_model_in_cooldown("gemini-2.5-flash", "*"))

        self.store.clear_all_model_cooldowns()
        kind_rpe = self.store.record_gemini_error_cooldown(
            "gemini-2.5-flash", k1, RemoteProtocolError("stream broke")
        )
        self.assertEqual(kind_rpe, "server_error")
        self.assertTrue(self.store.is_model_in_cooldown("gemini-2.5-flash", "*"))

        self.store.clear_all_model_cooldowns()
        kind_429 = self.store.record_gemini_error_cooldown(
            "gemini-2.5-flash", k1, RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded")
        )
        self.assertEqual(kind_429, "rate_limit")
        self.assertTrue(self.store.is_model_in_cooldown("gemini-2.5-flash", k1))
        self.assertFalse(self.store.is_model_in_cooldown("gemini-2.5-flash", "*"))

    def test_02_generate_with_fallback_rotates_key_on_403_and_skips_model_on_timeout(self):
        class DummyGen(self.gen_rt._GeneratorRuntimeMixin):
            def __init__(self, models, keys):
                self._models = models
                self._keys = keys
                self.model_name = models[0]
                self.model = None
                self.calls = []
                self._run_prompt_tokens = 0
                self._run_completion_tokens = 0

            def _resolve_candidate_models(self):
                return list(self._models)

            def acquire_key_ring(self):
                return list(self._keys), 0

            def _add_run_tokens(self, p, c):
                self._run_prompt_tokens += int(p or 0)
                self._run_completion_tokens += int(c or 0)

            def _build_bound_model(self, cand, active_key, system_instruction=None):
                gen_self = self

                class _FakeModels:
                    def generate_content(self, model, contents, config):
                        gen_self.calls.append((model, active_key))
                        if model == "m1" and active_key == "KEY_BAD_403":
                            raise RuntimeError("403 API key not valid")
                        if model == "m_timeout":
                            raise TimeoutError("upstream read timed out")
                        return SimpleNamespace(text="OK", usage_metadata=None)

                return SimpleNamespace(models=_FakeModels())

        g1 = DummyGen(["m1"], ["KEY_BAD_403", "KEY_GOOD_2"])
        res1 = g1._generate_with_fallback(contents="hi")
        self.assertEqual(res1.text, "OK")
        self.assertEqual(g1.calls, [("m1", "KEY_BAD_403"), ("m1", "KEY_GOOD_2")])

        self.store.clear_all_model_cooldowns()
        g2 = DummyGen(["m_timeout", "m_backup"], ["KEY_A", "KEY_B"])
        res2 = g2._generate_with_fallback(contents="hi")
        self.assertEqual(res2.text, "OK")
        self.assertEqual(g2.calls, [("m_timeout", "KEY_A"), ("m_backup", "KEY_A")])


class TestPdfVectorComplexityGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg = "muc1_doc_pdf"
        cls.addClassCleanup(_cleanup_pkg, cls.pkg)
        cls.helper = _load_pkg(cls.pkg, SERVICES_DIR / "document-service", "pdf_semantic_helper")

    def test_03_dense_drawings_skip_safely_and_fast(self):
        rect = SimpleNamespace(x0=0, y0=0, x1=200, y1=100)
        dense_drawings = [{"rect": SimpleNamespace(x0=i, y0=i, x1=i + 10, y1=i + 10)} for i in range(3000)]

        class DensePage:
            def __init__(self):
                self.rect = SimpleNamespace(width=595.0, height=842.0)
                self.find_tables_called = False

            def get_drawings(self):
                return dense_drawings

            def get_pixmap(self, *args, **kwargs):
                return SimpleNamespace(save=lambda *a, **k: None)

            def find_tables(self):
                self.find_tables_called = True
                return SimpleNamespace(tables=[SimpleNamespace(bbox=rect, extract=lambda: [["a"]])])

        page = DensePage()
        with tempfile.TemporaryDirectory() as tmpdir:
            t0 = time.perf_counter()
            tables = self.helper.extract_pdf_tables_with_bboxes(page)
            diagrams = self.helper.extract_pdf_vector_diagrams(page, {}, tmpdir, "doc-dense", 0, [], [], "")
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

        self.assertEqual(tables, [])
        self.assertEqual(diagrams, [])
        self.assertFalse(page.find_tables_called)
        self.assertLess(elapsed_ms, 50.0, f"Vector guard took too long: {elapsed_ms:.2f}ms")


class TestExamServiceAuthLock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from jose import jwt
        except ImportError:
            import jwt
        from fastapi.testclient import TestClient

        cls.jwt = jwt
        cls.secret = "muc1-exam-auth-test-secret-key-32bytes"
        cls.tmpdir = tempfile.mkdtemp(prefix="quizgen_muc1_exam_")
        cls.db_path = Path(cls.tmpdir) / "exam.db"
        cls.env_patch = mock.patch.dict(
            os.environ,
            {
                "DATABASE_URL": f"sqlite:///{cls.db_path.as_posix()}",
                "SECRET_KEY": cls.secret,
                "JWT_SECRET": cls.secret,
                "INTERNAL_GATEWAY_SECRET": "muc1-internal-secret",
                "ENVIRONMENT": "production",
                "ALLOW_MOCK_AUTH": "false",
            },
            clear=False,
        )
        cls.env_patch.start()
        cls.addClassCleanup(cls.env_patch.stop)
        cls.pkg = "muc1_exam_auth"
        cls.addClassCleanup(_cleanup_pkg, cls.pkg)
        cls.addClassCleanup(shutil.rmtree, cls.tmpdir, True)

        cls.main_mod = _load_pkg(cls.pkg, SERVICES_DIR / "exam-service", "main")
        cls.db_mod = importlib.import_module(f"{cls.pkg}.database")
        cls.db_mod.Base.metadata.create_all(bind=cls.db_mod.engine)
        cls.client = TestClient(cls.main_mod.app)

    def _make_token(self, role: str, uid: str = "u-test") -> str:
        return self.jwt.encode({"id": uid, "role": role, "email": f"{uid}@test.local"}, self.secret, algorithm="HS256")

    def test_04_export_and_update_question_reject_anonymous_and_student(self):
        export_body = {"title": "Test Exam", "questions": [{"id": "q1", "question": "1+1=?", "options": []}]}
        q_body = {"question": "Updated?", "options": []}

        for path, body in (
            ("/export/word", export_body),
            ("/export/pdf", export_body),
        ):
            r_anon = self.client.post(path, json=body)
            self.assertEqual(r_anon.status_code, 401, f"Expected 401 on {path} without token, got {r_anon.status_code}")

            r_stu = self.client.post(path, json=body, headers={"Authorization": f"Bearer {self._make_token('student', 'stu-1')}"})
            self.assertEqual(r_stu.status_code, 403, f"Expected 403 on {path} for student, got {r_stu.status_code}")

        r_q_anon = self.client.put("/questions/q-test-auth", json=q_body)
        self.assertEqual(r_q_anon.status_code, 401, f"Expected 401 on PUT /questions without token, got {r_q_anon.status_code}")

        r_q_stu = self.client.put(
            "/questions/q-test-auth",
            json=q_body,
            headers={"Authorization": f"Bearer {self._make_token('student', 'stu-1')}"},
        )
        self.assertEqual(r_q_stu.status_code, 403, f"Expected 403 on PUT /questions for student, got {r_q_stu.status_code}")


if __name__ == "__main__":
    unittest.main()
