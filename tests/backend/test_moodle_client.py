import asyncio
import importlib
import json
import os
import socket
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

EXAM_SVC_SRC = Path(__file__).resolve().parents[2] / "services" / "exam-service" / "src"
sys.path.insert(0, str(EXAM_SVC_SRC))

from moodle_client import (
    MoodleBridgeError,
    MoodleClient,
    _raise_if_moodle_exception,
    validate_moodle_url,
    validate_moodle_url_runtime,
)


def _load_moodle_router_isolated():
    """Load exam-service routers.moodle in an isolated package namespace to avoid sys.modules['src'] clashes."""
    pkg_name = "exam_svc_moodle_idor_test"
    prev_keys = set(sys.modules.keys())
    prev_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(EXAM_SVC_SRC)]
    sys.modules[pkg_name] = pkg
    try:
        moodle_router = importlib.import_module(f"{pkg_name}.routers.moodle")
        return moodle_router, prev_keys, prev_db_url
    except Exception:
        for k in list(sys.modules.keys()):
            if k not in prev_keys:
                sys.modules.pop(k, None)
        if prev_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev_db_url
        raise


def _make_fake_async_client(status_code: int):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = {}

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            return resp

    return _FakeAsyncClient


class TestMoodleClient(unittest.TestCase):
    def test_validate_moodle_url_accepts_valid_urls(self):
        self.assertEqual(validate_moodle_url("https://courses.ut.edu.vn/"), "https://courses.ut.edu.vn")
        with patch.dict(os.environ, {"ENVIRONMENT": "development"}):
            self.assertEqual(validate_moodle_url("http://localhost:8088/moodle/"), "http://localhost:8088/moodle")

    def test_validate_moodle_url_blocks_ssrf_and_bad_schemes(self):
        with self.assertRaises(MoodleBridgeError):
            validate_moodle_url("ftp://courses.ut.edu.vn")
        with self.assertRaises(MoodleBridgeError):
            validate_moodle_url("http://169.254.169.254/latest/meta-data")
        with self.assertRaises(MoodleBridgeError):
            validate_moodle_url("https://user:pass@courses.ut.edu.vn")

    def test_validate_moodle_url_blocks_internal_in_production(self):
        with patch.dict(os.environ, {"ENVIRONMENT": "production"}):
            self.assertEqual(validate_moodle_url("https://courses.ut.edu.vn"), "https://courses.ut.edu.vn")
            for blocked in [
                "http://localhost:8088",
                "http://127.0.0.1:8088",
                "http://192.168.1.10:8080",
                "http://10.0.0.5",
                "http://quizgen-moodle-app:8080",
                "http://moodle.internal",
            ]:
                with self.assertRaises(MoodleBridgeError):
                    validate_moodle_url(blocked)

    def test_validate_moodle_url_runtime_blocks_dns_rebinding_in_production(self):
        for private_ip in ("127.0.0.1", "169.254.169.254", "10.0.0.5", "::ffff:127.0.0.1"):
            fake_info = [(socket.AF_INET6 if ":" in private_ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (private_ip, 0))]
            with patch.dict(os.environ, {"ENVIRONMENT": "production"}), patch(
                "moodle_client.socket.getaddrinfo", return_value=fake_info
            ):
                with self.assertRaises(MoodleBridgeError) as ctx:
                    asyncio.run(validate_moodle_url_runtime("https://evil.example.com"))
                self.assertEqual(ctx.exception.status_code, 400)

        public_info = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("103.10.20.30", 0))]
        with patch.dict(os.environ, {"ENVIRONMENT": "production"}), patch(
            "moodle_client.socket.getaddrinfo", return_value=public_info
        ):
            resolved = asyncio.run(validate_moodle_url_runtime("https://courses.ut.edu.vn/"))
            self.assertEqual(resolved, "https://courses.ut.edu.vn")

    def test_fetch_courses_and_push_reject_http_302_redirect(self):
        fake_client_cls = _make_fake_async_client(302)
        with patch.dict(os.environ, {"ENVIRONMENT": "development"}), patch(
            "httpx.AsyncClient", fake_client_cls
        ):
            with self.assertRaises(MoodleBridgeError) as ctx_courses:
                asyncio.run(MoodleClient.fetch_courses("https://courses.ut.edu.vn", "tok-123"))
            self.assertEqual(ctx_courses.exception.status_code, 400)
            self.assertIn("HTTP 3xx", ctx_courses.exception.message)

            with self.assertRaises(MoodleBridgeError) as ctx_push:
                asyncio.run(
                    MoodleClient.push_moodle_xml(
                        moodle_url="https://courses.ut.edu.vn",
                        ws_token="tok-123",
                        course_id=1,
                        xml_content="<quiz></quiz>",
                    )
                )
            self.assertEqual(ctx_push.exception.status_code, 400)
            self.assertIn("HTTP 3xx", ctx_push.exception.message)

    def test_resolve_exam_snapshot_questions_blocks_idor(self):
        moodle_router, prev_keys, prev_db_url = _load_moodle_router_isolated()
        try:
            snap_q = [{"id": "q-1", "question": "Câu hỏi thử?", "options": [{"id": "a", "text": "A"}], "correctAnswerId": "a"}]
            fake_exam = types.SimpleNamespace(user_id="lecturer-b", questions_snapshot=json.dumps(snap_q))

            def _make_db(row):
                q = MagicMock()
                q.filter.return_value = q
                q.first.return_value = row
                db = MagicMock()
                db.query.return_value = q
                return db

            lecturer_a = {"user_id": "lecturer-a", "email": "a@uth.edu.vn", "role": "lecturer"}
            lecturer_b = {"user_id": "lecturer-b", "email": "b@uth.edu.vn", "role": "lecturer"}
            admin_user = {"user_id": "admin-1", "email": "admin@uth.edu.vn", "role": "admin"}

            with self.assertRaises(HTTPException) as ctx_idor:
                moodle_router._resolve_exam_snapshot_questions(None, "exam-b", None, _make_db(fake_exam), lecturer_a)
            self.assertEqual(ctx_idor.exception.status_code, 403)

            res_owner = moodle_router._resolve_exam_snapshot_questions(None, "exam-b", None, _make_db(fake_exam), lecturer_b)
            self.assertEqual(len(res_owner), 1)
            self.assertEqual(res_owner[0]["id"], "q-1")

            res_admin = moodle_router._resolve_exam_snapshot_questions(None, "exam-b", None, _make_db(fake_exam), admin_user)
            self.assertEqual(len(res_admin), 1)

            with self.assertRaises(HTTPException) as ctx_404:
                moodle_router._resolve_exam_snapshot_questions(None, "exam-missing", None, _make_db(None), lecturer_a)
            self.assertEqual(ctx_404.exception.status_code, 404)
        finally:
            for k in list(sys.modules.keys()):
                if k not in prev_keys:
                    sys.modules.pop(k, None)
            if prev_db_url is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = prev_db_url

    def test_moodle_exception_mapping(self):
        with self.assertRaises(MoodleBridgeError) as ctx:
            _raise_if_moodle_exception({"exception": "moodle_exception", "errorcode": "invalidtoken"})
        self.assertEqual(ctx.exception.status_code, 401)
        self.assertEqual(ctx.exception.error_code, "invalidtoken")


if __name__ == "__main__":
    unittest.main()
