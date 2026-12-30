# -*- coding: utf-8 -*-
"""Regression tests for Moodle SSO/email login, Google OAuth hardening, and Q-Group UTC+7 time/title fixes."""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import importlib.util
import os
import sys
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
AUTH_SVC_SRC = REPO_ROOT / "services" / "auth-service" / "src"
EXAM_SVC_SRC = REPO_ROOT / "services" / "exam-service" / "src"
DOC_SVC_SRC = REPO_ROOT / "services" / "document-service" / "src"
AI_SVC_SRC = REPO_ROOT / "services" / "ai-service" / "src"

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _cleanup_pkg_prefix(prefix: str) -> None:
    for k in list(sys.modules.keys()):
        if k == prefix or k.startswith(f"{prefix}."):
            sys.modules.pop(k, None)


def _load_isolated_auth_service():
    pkg_name = "auth_svc_sec_fix_test"
    _cleanup_pkg_prefix(pkg_name)
    prev_env = {
        "DATABASE_URL": os.environ.get("DATABASE_URL"),
        "SECRET_KEY": os.environ.get("SECRET_KEY"),
        "ENVIRONMENT": os.environ.get("ENVIRONMENT"),
    }
    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    os.environ["SECRET_KEY"] = "unit-test-auth-sec-fix-secret-key-2026"
    os.environ["ENVIRONMENT"] = "development"

    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(AUTH_SVC_SRC)]
    sys.modules[pkg_name] = pkg

    main_mod = importlib.import_module(f"{pkg_name}.main")
    # Force deterministic in-memory cache so unrelated test modules stubbing `redis` in sys.modules cannot taint revocation checks
    main_mod.cache.is_connected = False
    main_mod.cache.client = None
    db_mod = importlib.import_module(f"{pkg_name}.database")
    models_mod = importlib.import_module(f"{pkg_name}.models")
    google_mod = importlib.import_module(f"{pkg_name}.routers.google_oauth")
    moodle_auth_mod = importlib.import_module(f"{pkg_name}.routers.moodle_domain_auth")
    register_mod = importlib.import_module(f"{pkg_name}.routers.register")

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    db_mod.Base.metadata.create_all(bind=engine)
    session_cls = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return pkg_name, main_mod, models_mod, google_mod, moodle_auth_mod, register_mod, session_cls, engine, prev_env


class TestMoodleSsoAndEmailLogin(unittest.TestCase):
    def test_moodle_sso_sends_user_agent_and_accept_headers(self):
        pkg_name = "auth_svc_moodle_ua_test"
        _cleanup_pkg_prefix(pkg_name)
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(AUTH_SVC_SRC)]
        sys.modules[pkg_name] = pkg
        try:
            with patch.dict(os.environ, {"DATABASE_URL": "sqlite:///:memory:", "SECRET_KEY": "test-ua-secret"}):
                moodle_auth_mod = importlib.import_module(f"{pkg_name}.routers.moodle_domain_auth")
                captured = {}

                class _FakeResp:
                    status = 200

                    def __enter__(self):
                        return self

                    def __exit__(self, *args):
                        return False

                    def read(self):
                        return b'{"token": "abc123"}'

                class _FakeOpener:
                    def open(self, req, timeout=5):
                        captured["headers"] = {k.lower(): v for k, v in req.header_items()}
                        return _FakeResp()

                with patch.object(moodle_auth_mod.urllib.request, "build_opener", return_value=_FakeOpener()):
                    data = moodle_auth_mod._post_form_json(
                        "https://course-demo.hoanhvu.id.vn/login/token.php",
                        {"username": "hiuhiu", "password": "pw", "service": "quizgen_bridge"},
                        {},
                        timeout=5.0,
                    )
                self.assertEqual(data, {"token": "abc123"})
                self.assertEqual(captured["headers"].get("user-agent"), "QuizGenAI-Bridge/1.0")
                self.assertEqual(captured["headers"].get("accept"), "application/json")
        finally:
            _cleanup_pkg_prefix(pkg_name)

    def test_step4_moodle_email_as_username_fallback(self):
        pkg_name = "exam_svc_moodle_fallback_test"
        _cleanup_pkg_prefix(pkg_name)
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(EXAM_SVC_SRC)]
        sys.modules[pkg_name] = pkg
        try:
            client_mod = importlib.import_module(f"{pkg_name}.moodle_client")
            calls = []

            async def _fake_post(endpoint, headers=None, data=None):
                calls.append({"headers": headers or {}, "data": data or {}})
                resp = MagicMock()
                resp.status_code = 200
                if data["username"] == "hiuhiu@hoanhvu.id.vn":
                    resp.json.return_value = {"error": "Invalid login, please try again"}
                else:
                    resp.json.return_value = {"token": "tok123"}
                return resp

            fake_client = MagicMock()
            fake_client.__aenter__ = AsyncMock(return_value=fake_client)
            fake_client.__aexit__ = AsyncMock(return_value=False)
            fake_client.post = AsyncMock(side_effect=_fake_post)

            with patch.object(client_mod, "validate_moodle_url_runtime", AsyncMock(return_value="https://course-demo.hoanhvu.id.vn")), \
                 patch.object(client_mod, "_rewrite_local_docker_url", return_value=("https://course-demo.hoanhvu.id.vn", "")), \
                 patch("httpx.AsyncClient", return_value=fake_client):
                res = asyncio.run(
                    client_mod.MoodleClient.exchange_credentials_for_token(
                        "https://course-demo.hoanhvu.id.vn",
                        "hiuhiu@hoanhvu.id.vn",
                        "Secret@123",
                    )
                )

            self.assertEqual(res["wsToken"], "tok123")
            self.assertEqual(res["username"], "hiuhiu")
            self.assertEqual([c["data"]["username"] for c in calls], ["hiuhiu@hoanhvu.id.vn", "hiuhiu"])
            self.assertEqual(calls[0]["headers"].get("User-Agent"), "QuizGenAI-Bridge/1.0")
            self.assertEqual(calls[0]["headers"].get("Accept"), "application/json")
        finally:
            _cleanup_pkg_prefix(pkg_name)


class TestGoogleOAuthSecurityHardening(unittest.TestCase):
    def setUp(self):
        (
            self.pkg_name,
            self.main_mod,
            self.models_mod,
            self.google_mod,
            _moodle_auth_mod,
            self.register_mod,
            self.session_cls,
            self.engine,
            self.prev_env,
        ) = _load_isolated_auth_service()
        self.db = self.session_cls()

    def tearDown(self):
        self.db.close()
        self.engine.dispose()
        _cleanup_pkg_prefix(self.pkg_name)
        for k, v in self.prev_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _create_user(self, email: str, role: str = "student", status: str = "active"):
        u = self.models_mod.UserDB(
            id=f"usr-test-{hashlib.md5(email.encode()).hexdigest()[:8]}",
            email=email,
            full_name="Test User",
            password_hash="hashed",
            role=role,
            status=status,
            verification_status="approved" if status == "active" else "pending_role",
            is_active=True,
            auth_provider="google",
            plan_tier="FREE",
            created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        self.db.add(u)
        self.db.commit()
        self.db.refresh(u)
        return u

    def test_rejects_unverified_client_email_fallback(self):
        req = self.google_mod.GoogleAuthRequest(
            google_access_token="fake-token",
            email="admin@quizgen.ai",
            full_name="Attacker",
        )
        with patch.object(self.google_mod, "_fetch_google_json", return_value=None):
            with self.assertRaises(HTTPException) as ctx:
                self.google_mod.login_with_google(req, db=self.db)
        self.assertEqual(ctx.exception.status_code, 401)

    def test_rejects_id_token_with_mismatched_audience(self):
        req = self.google_mod.GoogleAuthRequest(id_token="valid-shaped-id-token")
        fake_tokeninfo = {
            "email": "user@ut.edu.vn",
            "email_verified": "true",
            "aud": "other-app.apps.googleusercontent.com",
            "name": "User",
        }
        with patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "quizgen-app.apps.googleusercontent.com"}), \
             patch.object(self.google_mod, "_fetch_google_json", return_value=fake_tokeninfo):
            with self.assertRaises(HTTPException) as ctx:
                self.google_mod.login_with_google(req, db=self.db)
        self.assertEqual(ctx.exception.status_code, 401)

    def test_rejects_new_google_user_when_registration_disabled(self):
        req = self.google_mod.GoogleAuthRequest(google_access_token="ok-tok")
        fake_userinfo = {"email": "newbie@gmail.com", "email_verified": True, "name": "Newbie"}
        with patch.dict(os.environ, {"GOOGLE_CLIENT_ID": ""}), \
             patch.object(self.google_mod, "_fetch_google_json", return_value=fake_userinfo), \
             patch.object(self.google_mod, "_is_registration_allowed", return_value=False):
            with self.assertRaises(HTTPException) as ctx:
                self.google_mod.login_with_google(req, db=self.db)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_complete_role_requires_authorization_header(self):
        self._create_user("victim@ut.edu.vn", role="admin", status="active")
        req = self.google_mod.GoogleCompleteRoleRequest(email="victim@ut.edu.vn", role="student")
        with self.assertRaises(HTTPException) as ctx:
            self.google_mod.complete_google_role(req, authorization=None, db=self.db)
        self.assertEqual(ctx.exception.status_code, 401)

    def test_complete_role_rejects_active_user(self):
        u = self._create_user("active@ut.edu.vn", role="admin", status="active")
        tok = self.main_mod.create_access_token(u, session_id="sid-1", db=self.db)
        req = self.google_mod.GoogleCompleteRoleRequest(email="active@ut.edu.vn", role="student")
        with self.assertRaises(HTTPException) as ctx:
            self.google_mod.complete_google_role(req, authorization=f"Bearer {tok}", db=self.db)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_complete_role_rejects_cross_account_email(self):
        u_a = self._create_user("a@ut.edu.vn", role="student", status="pending_role_selection")
        self._create_user("b@ut.edu.vn", role="admin", status="pending_role_selection")
        tok_a = self.main_mod.create_access_token(u_a, session_id="sid-a", db=self.db)
        req = self.google_mod.GoogleCompleteRoleRequest(email="b@ut.edu.vn", role="student")
        with self.assertRaises(HTTPException) as ctx:
            self.google_mod.complete_google_role(req, authorization=f"Bearer {tok_a}", db=self.db)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_complete_role_activates_pending_student_with_valid_jwt(self):
        u = self._create_user("pending@gmail.com", role="student", status="pending_role_selection")
        tok = self.main_mod.create_access_token(u, session_id="sid-p", db=self.db)
        req = self.google_mod.GoogleCompleteRoleRequest(
            email="pending@gmail.com",
            role="student",
            full_name="Sinh Viên Mới",
            student_code="2251120001",
        )
        res = self.google_mod.complete_google_role(req, authorization=f"Bearer {tok}", db=self.db)
        self.assertEqual(res["status"], "success")
        self.assertTrue(res.get("access_token"))
        self.db.refresh(u)
        self.assertEqual(u.status, "active")
        self.assertEqual(u.role, "student")
        self.assertEqual(u.staff_id, "2251120001")


class TestQGroupTimezoneAndSenderTitleHelpers(unittest.TestCase):
    def test_ai_service_vn_hhmm_and_clean_sender_name(self):
        mod_path = AI_SVC_SRC / "quanta_v3" / "executors" / "social_time_helpers.py"
        spec = importlib.util.spec_from_file_location("social_time_helpers_test", mod_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        utc_dt = datetime(2026, 12, 29, 12, 22, tzinfo=timezone.utc)
        self.assertEqual(mod.vn_hhmm_now(utc_dt), "19:22")
        self.assertEqual(mod.utc_iso_now(utc_dt), "2026-12-29T12:22:00Z")
        self.assertEqual(
            mod.resolve_clean_sender_name(
                {"name": "anti tân mập"},
                {"userName": "TS. anti tân mập"},
                "tan@ut.edu.vn",
                "TS.",
            ),
            "anti tân mập",
        )
        self.assertEqual(
            mod.resolve_clean_sender_name(
                {},
                {"userName": "TS. anti tân mập"},
                "tan@ut.edu.vn",
                "TS.",
            ),
            "anti tân mập",
        )

    def test_document_service_vn_hhmm_helper(self):
        pkg_name = "doc_svc_tz_helper_test"
        _cleanup_pkg_prefix(pkg_name)
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(DOC_SVC_SRC)]
        sys.modules[pkg_name] = pkg
        try:
            mod = importlib.import_module(f"{pkg_name}.storage_helpers_groups")
            utc_dt = datetime(2026, 12, 29, 11, 23, tzinfo=timezone.utc)
            self.assertEqual(mod.vn_hhmm_now(utc_dt), "18:23")
            self.assertEqual(mod.vn_hhmm_ddmm_now(utc_dt), "18:23 29/12")
            self.assertEqual(mod.utc_iso_now(utc_dt), "2026-12-29T11:23:00Z")
        finally:
            _cleanup_pkg_prefix(pkg_name)


if __name__ == "__main__":
    unittest.main()
