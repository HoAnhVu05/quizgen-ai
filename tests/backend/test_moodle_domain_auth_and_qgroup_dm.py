# -*- coding: utf-8 -*-
"""Unit tests for KT-4D: multi-institution Moodle domain auth, credential exchange & Q-Group open-dm."""

from __future__ import annotations

import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[2]


def _load_module_with_fake_pkg(pkg_name: str, pkg_src: Path, rel_parts: tuple[str, ...]):
    """Load a service module cleanly without colliding across microservices named `src`."""
    saved_modules = {k: v for k, v in sys.modules.items() if k == pkg_name or k.startswith(f"{pkg_name}.")}
    try:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(pkg_src)]
        sys.modules[pkg_name] = pkg
        for i in range(1, len(rel_parts)):
            sub_name = f"{pkg_name}." + ".".join(rel_parts[:i])
            sub_mod = types.ModuleType(sub_name)
            sub_mod.__path__ = [str(pkg_src.joinpath(*rel_parts[:i]))]
            sys.modules[sub_name] = sub_mod
        full_name = f"{pkg_name}." + ".".join(rel_parts)
        file_path = pkg_src.joinpath(*rel_parts[:-1], f"{rel_parts[-1]}.py")
        spec = importlib.util.spec_from_file_location(full_name, file_path)
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules[full_name] = mod
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        for k in list(sys.modules):
            if (k == pkg_name or k.startswith(f"{pkg_name}.")) and k not in saved_modules:
                sys.modules.pop(k, None)
        raise


def _load_auth_domain_module():
    pkg_name = "_test_kt4d_auth_src"
    auth_src = ROOT / "services" / "auth-service" / "src"
    fake_security = types.ModuleType(f"{pkg_name}.auth_security")
    fake_security.hash_password = lambda pw: f"hashed:{pw}"
    fake_models = types.ModuleType(f"{pkg_name}.models")

    class FakeUserDB:
        def __init__(self, **kwargs):
            self.id = kwargs.get("id", "usr-1")
            self.email = kwargs.get("email", "")
            self.password_hash = kwargs.get("password_hash", "")
            self.full_name = kwargs.get("full_name", "")
            self.role = kwargs.get("role", "lecturer")
            self.department = kwargs.get("department", "")
            self.university = kwargs.get("university", "")
            self.verification_status = kwargs.get("verification_status", "pending")
            self.is_active = kwargs.get("is_active", True)
            self.status = kwargs.get("status", "active")

    fake_models.UserDB = FakeUserDB
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(auth_src)]
    routers_pkg = types.ModuleType(f"{pkg_name}.routers")
    routers_pkg.__path__ = [str(auth_src / "routers")]
    sys.modules[pkg_name] = pkg
    sys.modules[f"{pkg_name}.routers"] = routers_pkg
    sys.modules[f"{pkg_name}.auth_security"] = fake_security
    sys.modules[f"{pkg_name}.models"] = fake_models

    full_name = f"{pkg_name}.routers.moodle_domain_auth"
    spec = importlib.util.spec_from_file_location(full_name, auth_src / "routers" / "moodle_domain_auth.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_moodle_client_module():
    exam_src = ROOT / "services" / "exam-service" / "src"
    spec = importlib.util.spec_from_file_location("_test_kt4d_moodle_client", exam_src / "moodle_client.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_friends_dm_helper():
    import threading

    pkg_name = "_test_kt4d_doc_src"
    doc_src = ROOT / "services" / "document-service" / "src"
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(doc_src)]
    routers_pkg = types.ModuleType(f"{pkg_name}.routers")
    routers_pkg.__path__ = [str(doc_src / "routers")]
    fake_storage = types.ModuleType(f"{pkg_name}.storage_helpers")
    fake_storage.QGROUP_LOCK = threading.Lock()
    fake_storage.collect_group_target_emails = lambda g: list(g.get("members", []))
    fake_storage.load_friend_requests = lambda: []
    fake_storage.load_server_qgroups = lambda: []
    fake_storage.save_server_qgroups = lambda *args, **kwargs: None
    fake_storage.utc_iso_now = lambda dt=None: "2026-12-29T12:00:00Z"
    fake_storage.vn_hhmm_now = lambda dt=None: "19:00"

    sys.modules[pkg_name] = pkg
    sys.modules[f"{pkg_name}.routers"] = routers_pkg
    sys.modules[f"{pkg_name}.storage_helpers"] = fake_storage

    full_name = f"{pkg_name}.routers.friends_dm_helper"
    spec = importlib.util.spec_from_file_location(full_name, doc_src / "routers" / "friends_dm_helper.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = mod
    spec.loader.exec_module(mod)
    return mod


auth_mod = _load_auth_domain_module()
client_mod = _load_moodle_client_module()
dm_mod = _load_friends_dm_helper()


class TestMoodleDomainAuth(unittest.TestCase):
    def test_unlinked_domain_returns_none_without_http(self) -> None:
        env = {"UTH_MOODLE_BASE_URL": "https://course-demo.hoanhvu.id.vn", "MOODLE_INSTITUTION_DOMAINS_JSON": ""}
        with patch.dict(os.environ, env, clear=False), patch.object(auth_mod, "_exchange_moodle_token") as mock_ex:
            res = auth_mod.try_authenticate_moodle_domain("user@gmail.com", "secret", None, MagicMock())
        self.assertIsNone(res)
        mock_ex.assert_not_called()

    def test_uth_lecturer_auto_provisions_approved_and_session(self) -> None:
        env = {"UTH_MOODLE_BASE_URL": "https://course-demo.hoanhvu.id.vn", "MOODLE_INSTITUTION_DOMAINS_JSON": ""}
        db = MagicMock()
        info = {
            "email": "gv.uth@ut.edu.vn",
            "fullname": "Nguyen Van A",
            "department": "CNTT",
            "institution": "UTH Courses",
            "teachable_courses_count": 2,
        }
        with (
            patch.dict(os.environ, env, clear=False),
            patch.object(auth_mod, "_exchange_moodle_token", return_value=("tok-123", "gv.uth")),
            patch.object(auth_mod, "_fetch_moodle_user_info", return_value=info),
        ):
            res = auth_mod.try_authenticate_moodle_domain("gv.uth@ut.edu.vn", "pw", None, db)
        self.assertIsNotNone(res)
        user = res["user"]
        self.assertEqual(user.role, "lecturer")
        self.assertEqual(user.verification_status, "approved")
        self.assertEqual(user.email, "gv.uth@ut.edu.vn")
        self.assertEqual(res["moodle_session"]["wsToken"], "tok-123")
        self.assertEqual(res["moodle_session"]["moodleUrl"], "https://course-demo.hoanhvu.id.vn")
        db.add.assert_called_once()
        db.commit.assert_called_once()
        db.refresh.assert_called_once()

    def test_uth_student_zero_teachable_courses_raises_403(self) -> None:
        env = {"UTH_MOODLE_BASE_URL": "https://course-demo.hoanhvu.id.vn", "MOODLE_INSTITUTION_DOMAINS_JSON": ""}
        info = {"email": "sv@ut.edu.vn", "teachable_courses_count": 0}
        with (
            patch.dict(os.environ, env, clear=False),
            patch.object(auth_mod, "_exchange_moodle_token", return_value=("tok-sv", "sv")),
            patch.object(auth_mod, "_fetch_moodle_user_info", return_value=info),
        ):
            with self.assertRaises(HTTPException) as ctx:
                auth_mod.try_authenticate_moodle_domain("sv@ut.edu.vn", "pw", None, MagicMock())
        self.assertEqual(ctx.exception.status_code, 403)

    def test_admin_never_falls_back_to_moodle(self) -> None:
        env = {"UTH_MOODLE_BASE_URL": "https://course-demo.hoanhvu.id.vn", "MOODLE_INSTITUTION_DOMAINS_JSON": ""}
        admin_user = SimpleNamespace(role="admin", email="admin@ut.edu.vn")
        with patch.dict(os.environ, env, clear=False), patch.object(auth_mod, "_exchange_moodle_token") as mock_ex:
            res = auth_mod.try_authenticate_moodle_domain("admin@ut.edu.vn", "pw", admin_user, MagicMock())
        self.assertIsNone(res)
        mock_ex.assert_not_called()

    def test_local_password_verified_moodle_mismatch_returns_null_session(self) -> None:
        env = {"UTH_MOODLE_BASE_URL": "https://course-demo.hoanhvu.id.vn", "MOODLE_INSTITUTION_DOMAINS_JSON": ""}
        existing = SimpleNamespace(role="lecturer", email="gv@ut.edu.vn")
        with (
            patch.dict(os.environ, env, clear=False),
            patch.object(auth_mod, "_exchange_moodle_token", return_value=None),
        ):
            res = auth_mod.try_authenticate_moodle_domain(
                "gv@ut.edu.vn", "local-only-pw", existing, MagicMock(), local_password_verified=True
            )
        self.assertEqual(res, {"user": existing, "moodle_session": None})

    def test_public_endpoint_excludes_service_internals(self) -> None:
        raw_cfg = '[{"domain":"hutech.edu.vn","name":"HUTECH LMS","moodleUrl":"https://lms.hutech.edu.vn/","service":"secret_svc"}]'
        auth_mod.clear_moodle_institutions_cache()
        with (
            patch.object(auth_mod, "_read_institutions_from_admin_db", return_value=None),
            patch.dict(os.environ, {"MOODLE_INSTITUTION_DOMAINS_JSON": raw_cfg, "UTH_MOODLE_BASE_URL": ""}, clear=False),
        ):
            payload = auth_mod.get_moodle_institutions()
        auth_mod.clear_moodle_institutions_cache()
        self.assertEqual(
            payload,
            {"institutions": [{"domain": "hutech.edu.vn", "name": "HUTECH LMS", "moodleUrl": "https://lms.hutech.edu.vn"}]},
        )

    def test_auth_moodle_domain_has_no_httpx_dependency(self) -> None:
        import ast

        src_path = ROOT / "services" / "auth-service" / "src" / "routers" / "moodle_domain_auth.py"
        tree = ast.parse(src_path.read_text(encoding="utf-8"))
        imported = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.extend(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.append(node.module)
        self.assertFalse(any(name == "httpx" or name.startswith("httpx.") for name in imported))

    def test_post_form_json_handles_200_and_302_without_redirect(self) -> None:
        import io
        import urllib.error

        class _FakeResp(io.BytesIO):
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        fake_opener = MagicMock()
        fake_opener.open.return_value = _FakeResp(b'{"token":"tok-ok"}')
        with patch("urllib.request.build_opener", return_value=fake_opener):
            self.assertEqual(
                auth_mod._post_form_json("https://course-demo.hoanhvu.id.vn/login/token.php", {"a": "1"}, {}, 5.0),
                {"token": "tok-ok"},
            )

        redir_opener = MagicMock()
        redir_opener.open.side_effect = urllib.error.HTTPError(
            "https://course-demo.hoanhvu.id.vn/login/token.php", 302, "Found", None, None
        )
        with patch("urllib.request.build_opener", return_value=redir_opener):
            self.assertIsNone(
                auth_mod._post_form_json("https://course-demo.hoanhvu.id.vn/login/token.php", {"a": "1"}, {}, 5.0)
            )


class TestMoodleCredentialExchange(unittest.IsolatedAsyncioTestCase):
    async def test_exchange_success_returns_token(self) -> None:
        fake_resp = MagicMock(status_code=200)
        fake_resp.json.return_value = {"token": "abc-ws-token"}
        fake_client = AsyncMock()
        fake_client.__aenter__.return_value = fake_client
        fake_client.post.return_value = fake_resp
        with (
            patch.object(client_mod, "validate_moodle_url_runtime", new=AsyncMock(return_value="https://course-demo.hoanhvu.id.vn")),
            patch("httpx.AsyncClient", return_value=fake_client),
        ):
            res = await client_mod.MoodleClient.exchange_credentials_for_token(
                "https://course-demo.hoanhvu.id.vn", "giangvien", "pw"
            )
        self.assertEqual(
            res,
            {
                "moodleUrl": "https://course-demo.hoanhvu.id.vn",
                "wsToken": "abc-ws-token",
                "username": "giangvien",
            },
        )

    async def test_exchange_invalid_credentials_raises_401(self) -> None:
        fake_resp = MagicMock(status_code=200)
        fake_resp.json.return_value = {"error": "Invalid login"}
        fake_client = AsyncMock()
        fake_client.__aenter__.return_value = fake_client
        fake_client.post.return_value = fake_resp
        with (
            patch.object(client_mod, "validate_moodle_url_runtime", new=AsyncMock(return_value="https://course-demo.hoanhvu.id.vn")),
            patch("httpx.AsyncClient", return_value=fake_client),
        ):
            with self.assertRaises(client_mod.MoodleBridgeError) as ctx:
                await client_mod.MoodleClient.exchange_credentials_for_token(
                    "https://course-demo.hoanhvu.id.vn", "giangvien", "wrong"
                )
        self.assertEqual(ctx.exception.status_code, 401)

    async def test_exchange_rejects_private_ip_in_production(self) -> None:
        with patch.dict(os.environ, {"ENVIRONMENT": "production"}, clear=False):
            with self.assertRaises(client_mod.MoodleBridgeError) as ctx:
                await client_mod.MoodleClient.exchange_credentials_for_token(
                    "http://10.0.0.5:8080", "giangvien", "pw"
                )
        self.assertEqual(ctx.exception.status_code, 400)

    async def test_exchange_rejects_3xx_redirect(self) -> None:
        fake_resp = MagicMock(status_code=302)
        fake_client = AsyncMock()
        fake_client.__aenter__.return_value = fake_client
        fake_client.post.return_value = fake_resp
        with (
            patch.object(client_mod, "validate_moodle_url_runtime", new=AsyncMock(return_value="https://course-demo.hoanhvu.id.vn")),
            patch("httpx.AsyncClient", return_value=fake_client),
        ):
            with self.assertRaises(client_mod.MoodleBridgeError) as ctx:
                await client_mod.MoodleClient.exchange_credentials_for_token(
                    "https://course-demo.hoanhvu.id.vn", "giangvien", "pw"
                )
        self.assertEqual(ctx.exception.status_code, 400)


class TestQGroupOpenDm(unittest.TestCase):
    def test_recreates_deleted_dm_for_accepted_friends_and_emits_event(self) -> None:
        saved_calls = []
        groups_store = []
        reqs = [
            {
                "status": "accepted",
                "senderEmail": "a@ut.edu.vn",
                "senderName": "Giang Vien A",
                "targetEmail": "b@ut.edu.vn",
                "targetName": "Giang Vien B",
            }
        ]
        with (
            patch.object(dm_mod, "load_friend_requests", return_value=reqs),
            patch.object(dm_mod, "load_server_qgroups", return_value=groups_store),
            patch.object(dm_mod, "save_server_qgroups", side_effect=lambda *a, **kw: saved_calls.append((a, kw))),
        ):
            res = dm_mod.open_or_recreate_dm("a@ut.edu.vn", "Giang Vien A", "b@ut.edu.vn")
        self.assertEqual(res["status"], "success")
        self.assertTrue(res["group"]["isDirect"])
        self.assertEqual(set(res["group"]["members"]), {"a@ut.edu.vn", "b@ut.edu.vn"})
        self.assertEqual(len(saved_calls), 1)
        self.assertEqual(saved_calls[0][1]["event_type"], "qgroup.updated")

    def test_rejects_non_friends_with_403(self) -> None:
        with patch.object(dm_mod, "load_friend_requests", return_value=[{"status": "pending", "senderEmail": "a@ut.edu.vn", "targetEmail": "b@ut.edu.vn"}]):
            with self.assertRaises(HTTPException) as ctx:
                dm_mod.open_or_recreate_dm("a@ut.edu.vn", "A", "b@ut.edu.vn")
        self.assertEqual(ctx.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
