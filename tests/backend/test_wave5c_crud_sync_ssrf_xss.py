# -*- coding: utf-8 -*-
"""Wave 5C regression tests: media_security SSRF/traversal/XSS, Moodle IPv6-mapped block, Step 3 CRUD, workspace sync UTC/concurrency & cache LRU."""

from __future__ import annotations

import base64
import importlib
import io
import os
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient
from jose import jwt
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAM_SVC_DIR = REPO_ROOT / "services" / "exam-service"
SHARED_DIR = REPO_ROOT / "shared"
TEST_SECRET = "w5c-exam-test-secret-key-at-least-32bytes"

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


class TestWave5CCrudSyncSsrfXss(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="quizgen_w5c_exam_")
        cls.db_path = Path(cls.tmpdir) / "exam.db"
        cls.env_patch = mock.patch.dict(
            os.environ,
            {
                "DATABASE_URL": f"sqlite:///{cls.db_path.as_posix()}",
                "SECRET_KEY": TEST_SECRET,
                "JWT_SECRET": TEST_SECRET,
                "INTERNAL_GATEWAY_SECRET": "w5c-gw-secret",
                "ENVIRONMENT": "production",
                "ALLOW_MOCK_AUTH": "false",
                "REDIS_HOST": "127.0.0.1",
                "REDIS_PORT": "16397",
            },
            clear=False,
        )
        cls.env_patch.start()
        cls.addClassCleanup(cls.env_patch.stop)
        cls.pkg = "w5c_exam_svc"
        cls.addClassCleanup(_cleanup_pkg, cls.pkg)
        cls.addClassCleanup(shutil.rmtree, cls.tmpdir, True)

        cls.main_mod = _load_pkg(cls.pkg, EXAM_SVC_DIR, "main")
        cls.cache_mod = importlib.import_module(f"{cls.pkg}.cache")
        cls.db_mod = importlib.import_module(f"{cls.pkg}.database")
        cls.models_mod = importlib.import_module(f"{cls.pkg}.models")
        cls.media_sec = importlib.import_module(f"{cls.pkg}.exporters.media_security")
        cls.word_exp = importlib.import_module(f"{cls.pkg}.exporters.word_exporter").WordExamExporter
        cls.rl_common = importlib.import_module(f"{cls.pkg}.exporters.pdf_rl_common")
        cls.html_pdf = importlib.import_module(f"{cls.pkg}.exporters.html_pdf_renderer")
        cls.moodle_mod = importlib.import_module(f"{cls.pkg}.moodle_client")
        cls.cache_mod.cache.is_connected = False
        cls.cache_mod.cache.client = None
        cls.cache_mod.cache._memory_store.clear()

        cls.db_mod.Base.metadata.create_all(bind=cls.db_mod.engine)
        cls.client = TestClient(cls.main_mod.app)

    def setUp(self):
        self.cache_mod.cache._memory_store.clear()
        with self.db_mod.SessionLocal() as db:
            db.query(self.models_mod.QuestionAuditLogDB).delete()
            db.query(self.models_mod.UserWorkspaceSyncDB).delete()
            db.query(self.models_mod.QuestionDB).delete()
            db.query(self.models_mod.SystemActivityDB).delete()
            db.add_all([
                self.models_mod.QuestionDB(
                    id="q-own", source_chunk_id="c1", textbook_name="Old Book", chapter="Ch 1",
                    bloom_level="Nhận biết", question_text="Orig?",
                    options=[{"id": "A", "label": "A", "text": "1"}, {"id": "B", "label": "B", "text": "2"}],
                    correct_answer_id="A", explanation="", confidence_score=88, status="pending", created_by="lec-A",
                ),
                self.models_mod.QuestionDB(
                    id="q-other", source_chunk_id="c2", textbook_name="Other", chapter="Ch 1",
                    bloom_level="Nhận biết", question_text="Other?",
                    options=[{"id": "A", "label": "A", "text": "1"}],
                    correct_answer_id="A", explanation="", confidence_score=90, status="approved", created_by="lec-B",
                ),
                self.models_mod.UserWorkspaceSyncDB(
                    user_id="lec-B", questions_json=[{"id": "q-secret-b"}], exam_meta_json={"examTitle": "B"}, updated_at_ms=2000,
                ),
            ])
            db.commit()

    def _hdr(self, uid: str, role: str = "lecturer") -> dict:
        tok = jwt.encode({"id": uid, "role": role, "email": f"{uid}@uth.edu.vn"}, TEST_SECRET, algorithm="HS256")
        return {"Authorization": f"Bearer {tok}"}

    def test_ssrf_traversal_unbound_clean_fname_and_moodle_ipv6_mapped(self):
        with mock.patch.object(self.media_sec.urllib.request, "build_opener") as mock_open:
            for bad in (
                "http://169.254.169.254/latest/meta-data/",
                "http://127.0.0.1:8001/health",
                "http://[::ffff:169.254.169.254]/",
                "//169.254.169.254/x",
            ):
                self.assertIsNone(self.media_sec.safe_fetch_image_bytes(bad, user_agent="test"), bad)
            mock_open.assert_not_called()

        self.assertIsNone(self.media_sec.safe_resolve_local_media_file("/etc/passwd", str(REPO_ROOT)))
        self.assertIsNone(self.media_sec.safe_resolve_local_media_file("../../../.env", str(REPO_ROOT)))

        # Unbound clean_fname regression on bytes SVG & corrupt bytes
        w_svg = self.word_exp._resolve_image_stream(b"<svg></svg>")
        self.assertIsNotNone(w_svg)
        self.assertEqual((w_svg[1], w_svg[2]), (560.0, 160.0))
        r_bad = self.rl_common._resolve_image_stream(b"not-a-valid-image")
        self.assertIsNotNone(r_bad)
        self.assertEqual((r_bad[1], r_bad[2]), (560.0, 160.0))

        # Moodle IPv4-mapped IPv6 blocked even in development
        with mock.patch.dict(os.environ, {"ENVIRONMENT": "development"}, clear=False):
            with self.assertRaises(self.moodle_mod.MoodleBridgeError):
                self.moodle_mod.validate_moodle_url("http://[::ffff:169.254.169.254]/")

    def test_chromium_xss_sanitization_and_hardened_flags(self):
        self.assertIsNone(self.html_pdf._resolve_image_data_uri('data:image/png" onerror="alert(1)', lambda _: None))
        svg_uri = "data:image/svg+xml;base64," + base64.b64encode(b"<svg onload=alert(1)/>").decode("ascii")
        self.assertIsNone(self.html_pdf._resolve_image_data_uri(svg_uri, lambda _: None))

        buf = io.BytesIO()
        Image.new("RGB", (4, 4), (10, 20, 30)).save(buf, format="PNG")
        valid_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        sanitized = self.html_pdf._resolve_image_data_uri(valid_uri, lambda _: None)
        self.assertIsNotNone(sanitized)
        self.assertTrue(sanitized.startswith("data:image/png;base64,"))

        captured_cmd = []
        fake_pdf = b"%PDF-1.4\n" + (b"0" * 600) + b"\n%%EOF\n"

        def fake_run(cmd, **_kw):
            captured_cmd.extend(cmd)
            for arg in cmd:
                if str(arg).startswith("--print-to-pdf="):
                    Path(str(arg).split("=", 1)[1]).write_bytes(fake_pdf)
            return mock.Mock(returncode=0, stdout=b"", stderr=b"")

        with mock.patch.object(self.html_pdf, "find_chromium_binary", return_value="/usr/bin/chromium"), \
             mock.patch.object(self.html_pdf.subprocess, "run", side_effect=fake_run):
            out = self.html_pdf.render_html_to_pdf_bytes_chromium("<html><body>Hi</body></html>")

        self.assertIsNotNone(out)
        self.assertNotIn("--allow-file-access-from-files", captured_cmd)
        self.assertIn("--host-resolver-rules=MAP * ~NOTFOUND", captured_cmd)
        self.assertIn("--disable-background-networking", captured_cmd)

    def test_questions_update_all_fields_and_delete_rbac(self):
        r_upd = self.client.put(
            "/questions/q-own",
            json={
                "status": "approved",
                "textbookName": "New Book",
                "chapter": "Ch 5",
                "sourceChunkId": "chunk-99",
                "passageData": {"id": "p1", "title": "Passage", "content": "Text"},
                "answerLineSpacing": "wide",
                "answerLineWidthPct": 80,
                "imageAlign": "center",
            },
            headers=self._hdr("lec-A"),
        )
        self.assertEqual(r_upd.status_code, 200, r_upd.text)
        r_get = self.client.get("/questions/q-own", headers=self._hdr("lec-A"))
        self.assertEqual(r_get.status_code, 200)
        body = r_get.json()
        self.assertEqual(body["status"], "approved")
        self.assertEqual(body["textbookName"], "New Book")
        self.assertEqual(body["chapter"], "Ch 5")
        self.assertEqual(body["sourceChunkId"], "chunk-99")
        self.assertEqual(body["answerLineSpacing"], "wide")
        self.assertEqual(body["answerLineWidthPct"], 80)
        self.assertEqual(body["imageAlign"], "center")

        self.assertEqual(
            self.client.put("/questions/q-own", json={"status": "bad"}, headers=self._hdr("lec-A")).status_code,
            400,
        )
        self.assertEqual(self.client.delete("/questions/q-own", headers=self._hdr("stu-1", "student")).status_code, 403)
        self.assertEqual(self.client.delete("/questions/q-other", headers=self._hdr("lec-A")).status_code, 403)
        with self.db_mod.SessionLocal() as db:
            self.assertIsNotNone(db.query(self.models_mod.QuestionDB).filter_by(id="q-other").first())

        r_del = self.client.delete("/questions/q-own", headers=self._hdr("lec-A"))
        self.assertEqual(r_del.status_code, 200)
        with self.db_mod.SessionLocal() as db:
            self.assertIsNone(db.query(self.models_mod.QuestionDB).filter_by(id="q-own").first())

    def test_workspace_sync_idor_utc_and_optimistic_concurrency(self):
        r_idor = self.client.get("/exams/workspace/sync", params={"user_id": "lec-B"}, headers=self._hdr("lec-A"))
        self.assertEqual(r_idor.status_code, 200)
        self.assertEqual(r_idor.json()["source"], "empty")

        before_ms = int(time.time() * 1000)
        r_put = self.client.put("/exams/workspace/sync", json={"questions": [{"id": "q-new"}]}, headers=self._hdr("lec-A"))
        after_ms = int(time.time() * 1000)
        self.assertEqual(r_put.status_code, 200)
        srv_ms = r_put.json()["updatedAtMs"]
        self.assertTrue(before_ms - 5000 <= srv_ms <= after_ms + 5000, f"UTC skew detected: {srv_ms} vs {before_ms}")

        # Stale clientUpdatedAt must NOT overwrite newer server state
        r_stale = self.client.put(
            "/exams/workspace/sync",
            json={"questions": [{"id": "q-stale"}], "clientUpdatedAt": srv_ms - 10_000},
            headers=self._hdr("lec-A"),
        )
        self.assertEqual(r_stale.status_code, 200)
        self.assertEqual(r_stale.json()["status"], "stale_ignored")
        r_check = self.client.get("/exams/workspace/sync", headers=self._hdr("lec-A"))
        self.assertEqual(r_check.json()["questions"][0]["id"], "q-new")

    def test_cache_thread_safe_incr_and_lru_eviction(self):
        c = self.cache_mod.cache
        errors = []

        def _worker():
            try:
                for _ in range(50):
                    c._mem_incr("k-conc", ttl=60)
            except Exception as exc:
                errors.append(exc)

        threads = [threading.Thread(target=_worker) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(c._mem_get("k-conc"), 200)

        for i in range(self.cache_mod._MAX_MEMORY_ENTRIES + 50):
            c._mem_set(f"lru-{i}", i, ttl=60)
        self.assertLessEqual(len(c._memory_store), self.cache_mod._MAX_MEMORY_ENTRIES)
        self.assertIsNone(c._mem_get("lru-0"))


if __name__ == "__main__":
    unittest.main()
