# -*- coding: utf-8 -*-
"""KT-6B unit tests for self-service account deletion & PII anonymization (DELETE /me)."""

from __future__ import annotations

import importlib
import os
import shutil
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
AUTH_SVC_DIR = REPO_ROOT / "services" / "auth-service"
SHARED_DIR = REPO_ROOT / "shared"
for _p in (str(REPO_ROOT), str(SHARED_DIR)):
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
    for key in list(sys.modules.keys()):
        if key == pkg_name or key.startswith(f"{pkg_name}."):
            sys.modules.pop(key, None)


class _EnvGuard:
    def __init__(self, updates: dict):
        self.updates = updates
        self.prev = {}

    def __enter__(self):
        for k, v in self.updates.items():
            self.prev[k] = os.environ.get(k)
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        return self

    def __exit__(self, *_args):
        for k, v in self.prev.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


class TestSelfDeleteAccount(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kt6b_del_"))
        self.pkg = "kt6b_auth_svc"
        self.env = _EnvGuard({
            "DATABASE_URL": f"sqlite:///{(self.tmp / 'auth.db').as_posix()}",
            "SECRET_KEY": "kt6b-test-secret-2026",
            "REDIS_HOST": "127.0.0.1",
            "REDIS_PORT": "16399",
            "ENVIRONMENT": "testing",
        })
        self.env.__enter__()
        self.main = _load_pkg(self.pkg, AUTH_SVC_DIR, "main")
        self.main.cache.is_connected = False
        self.main.cache.client = None
        self.main.cache._memory_store.clear()
        self.db_mod = sys.modules[f"{self.pkg}.database"]
        self.models = sys.modules[f"{self.pkg}.models"]
        self.db_mod.Base.metadata.create_all(bind=self.db_mod.engine)
        self.client = TestClient(self.main.app)

    def tearDown(self):
        _cleanup_pkg(self.pkg)
        self.env.__exit__(None, None, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _seed_user(self, uid: str, email: str, password: str, role: str = "lecturer", auth_provider: str = "local"):
        with self.db_mod.SessionLocal() as db:
            user = self.models.UserDB(
                id=uid,
                email=email,
                password_hash=self.main.hash_password(password),
                full_name="Nguyễn Văn Kiểm Thử",
                academic_title="ThS.",
                university="UTH",
                department="CNTT",
                phone_number="0901234567",
                avatar_url="https://example.com/avatar.png",
                google_id="gid-123" if auth_provider == "google" else None,
                role=role,
                auth_provider=auth_provider,
                is_active=True,
                status="active",
                verification_status="approved",
            )
            db.add(user)
            db.commit()

    def _login(self, email: str, password: str) -> dict:
        r = self.client.post("/login", data={"username": email, "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_local_user_self_delete_anonymizes_pii_and_revokes_tokens(self):
        self._seed_user("u-del-1", "gv_del@uth.edu.vn", "Strong@12345")
        login_data = self._login("gv_del@uth.edu.vn", "Strong@12345")
        access = login_data["access_token"]
        refresh = login_data["refresh_token"]
        hdr = {"Authorization": f"Bearer {access}"}

        # Wrong email -> 400
        bad_email = self.client.request(
            "DELETE", "/auth/me", json={"confirm_email": "wrong@uth.edu.vn", "password": "Strong@12345"}, headers=hdr
        )
        self.assertEqual(bad_email.status_code, 400, bad_email.text)

        # Missing password on normal local session -> 400
        missing_pw = self.client.request(
            "DELETE", "/auth/me", json={"confirm_email": "gv_del@uth.edu.vn"}, headers=hdr
        )
        self.assertEqual(missing_pw.status_code, 400, missing_pw.text)

        # Wrong password -> 400
        bad_pw = self.client.request(
            "DELETE", "/auth/me", json={"confirm_email": "gv_del@uth.edu.vn", "password": "Wrong@999"}, headers=hdr
        )
        self.assertEqual(bad_pw.status_code, 400, bad_pw.text)

        # Valid self-delete -> 200
        ok = self.client.request(
            "DELETE",
            "/auth/me",
            json={"confirm_email": "gv_del@uth.edu.vn", "password": "Strong@12345", "reason": "Không còn nhu cầu"},
            headers=hdr,
        )
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(ok.json()["status"], "deleted")

        with self.db_mod.SessionLocal() as db:
            u = db.query(self.models.UserDB).filter_by(id="u-del-1").first()
            self.assertIsNotNone(u)
            self.assertTrue(u.email.startswith("deleted_u-del-1_") and u.email.endswith("@anonymized.local"))
            self.assertEqual(u.full_name, "Tài khoản đã xóa")
            self.assertEqual(u.password_hash, "DELETED_SELF")
            self.assertIsNone(u.avatar_url)
            self.assertEqual(u.phone_number, "")
            self.assertFalse(u.is_active)
            self.assertEqual(u.status, "deleted")
            self.assertEqual(u.deleted_by, "self")
            for prof in db.query(self.models.UserRoleProfileDB).filter_by(user_id="u-del-1").all():
                self.assertEqual(prof.full_name, "Tài khoản đã xóa")
                self.assertIsNone(prof.avatar_url)
            toks = db.query(self.models.UserTokenDB).filter_by(user_id="u-del-1").all()
            self.assertTrue(all(t.revoked for t in toks))

        # Old access token, refresh token, and login must all fail
        self.assertIn(self.client.get("/me", headers=hdr).status_code, (401, 403))
        self.assertIn(self.client.post("/refresh", json={"refresh_token": refresh}).status_code, (401, 403))
        self.assertEqual(
            self.client.post("/login", data={"username": "gv_del@uth.edu.vn", "password": "Strong@12345"}).status_code,
            401,
        )

    def test_admin_cannot_self_delete(self):
        self._seed_user("u-adm-1", "admin_test@uth.edu.vn", "Admin@123456", role="admin")
        login_data = self._login("admin_test@uth.edu.vn", "Admin@123456")
        hdr = {"Authorization": f"Bearer {login_data['access_token']}"}
        resp = self.client.request(
            "DELETE", "/me", json={"confirm_email": "admin_test@uth.edu.vn", "password": "Admin@123456"}, headers=hdr
        )
        self.assertEqual(resp.status_code, 403, resp.text)

    def test_google_sso_user_can_self_delete_without_local_password(self):
        self._seed_user("u-sso-1", "sso_user@gmail.com", "RandomInternal@1", auth_provider="google")
        with self.db_mod.SessionLocal() as db:
            u = db.query(self.models.UserDB).filter_by(id="u-sso-1").first()
            tok = self.main.create_access_token(u, session_id="sid-sso-1", db=db)
        hdr = {"Authorization": f"Bearer {tok}"}
        resp = self.client.request("DELETE", "/auth/me", json={"confirm_email": "sso_user@gmail.com"}, headers=hdr)
        self.assertEqual(resp.status_code, 200, resp.text)
        with self.db_mod.SessionLocal() as db:
            u = db.query(self.models.UserDB).filter_by(id="u-sso-1").first()
            self.assertEqual(u.status, "deleted")
            self.assertIsNone(u.google_id)

    def test_hybrid_local_user_on_google_oauth_session_can_self_delete_without_password(self):
        self._seed_user("u-hybrid-1", "hybrid_google@gmail.com", "Strong@12345", auth_provider="local")
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        with self.db_mod.SessionLocal() as db:
            u = db.query(self.models.UserDB).filter_by(id="u-hybrid-1").first()
            sid = "sid-hybrid-google"
            access_tok = self.main.create_access_token(u, session_id=sid, db=db)
            db.add(self.models.UserTokenDB(
                id="tok-hybrid-google-1",
                user_id=u.id,
                token_hash="hash-hybrid-google-1",
                token_type="refresh",
                session_id=sid,
                device_info="google_oauth2",
                expires_at=now_naive + timedelta(days=7),
                revoked=False,
            ))
            db.commit()

        hdr = {"Authorization": f"Bearer {access_tok}"}
        resp = self.client.request("DELETE", "/auth/me", json={"confirm_email": "hybrid_google@gmail.com"}, headers=hdr)
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["status"], "deleted")

        with self.db_mod.SessionLocal() as db:
            u = db.query(self.models.UserDB).filter_by(id="u-hybrid-1").first()
            self.assertIsNotNone(u)
            self.assertTrue(u.email.startswith("deleted_u-hybrid-1_") and u.email.endswith("@anonymized.local"))
            self.assertEqual(u.password_hash, "DELETED_SELF")
            self.assertEqual(u.status, "deleted")
            toks = db.query(self.models.UserTokenDB).filter_by(user_id="u-hybrid-1").all()
            self.assertTrue(len(toks) >= 1 and all(t.revoked for t in toks))

    def test_hybrid_local_user_on_rotated_google_session_can_self_delete_without_password(self):
        import hashlib
        self._seed_user("u-hybrid-rot", "hybrid_rot@gmail.com", "Strong@12345", auth_provider="local")
        with self.db_mod.SessionLocal() as db:
            u = db.query(self.models.UserDB).filter_by(id="u-hybrid-rot").first()
            sid = "sid-hybrid-rot"
            refresh_tok, exp = self.main.create_refresh_token(u, session_id=sid, db=db)
            db.add(self.models.UserTokenDB(
                id="tok-hybrid-rot-1",
                user_id=u.id,
                token_hash=hashlib.sha256(refresh_tok.encode()).hexdigest(),
                token_type="refresh",
                session_id=sid,
                device_info="google_oauth2",
                expires_at=exp,
                revoked=False,
            ))
            db.commit()

        ref_resp = self.client.post("/refresh", json={"refresh_token": refresh_tok})
        self.assertEqual(ref_resp.status_code, 200, ref_resp.text)
        new_access = ref_resp.json()["access_token"]

        with self.db_mod.SessionLocal() as db:
            active_tok = db.query(self.models.UserTokenDB).filter_by(
                user_id="u-hybrid-rot", session_id="sid-hybrid-rot", revoked=False
            ).first()
            self.assertIsNotNone(active_tok)
            self.assertEqual(active_tok.device_info, "google_oauth2")

        hdr = {"Authorization": f"Bearer {new_access}"}
        resp = self.client.request("DELETE", "/auth/me", json={"confirm_email": "hybrid_rot@gmail.com"}, headers=hdr)
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["status"], "deleted")

        with self.db_mod.SessionLocal() as db:
            u = db.query(self.models.UserDB).filter_by(id="u-hybrid-rot").first()
            self.assertEqual(u.status, "deleted")
            self.assertTrue(u.email.startswith("deleted_u-hybrid-rot_") and u.email.endswith("@anonymized.local"))

    def test_hybrid_local_user_on_legacy_web_rotated_from_google_can_self_delete(self):
        self._seed_user("u-hybrid-leg", "hybrid_leg@gmail.com", "Strong@12345", auth_provider="local")
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        with self.db_mod.SessionLocal() as db:
            u = db.query(self.models.UserDB).filter_by(id="u-hybrid-leg").first()
            sid = "sid-hybrid-leg"
            access_tok = self.main.create_access_token(u, session_id=sid, db=db)
            db.add(self.models.UserTokenDB(
                id="tok-hybrid-leg-old",
                user_id=u.id,
                token_hash="hash-hybrid-leg-old",
                token_type="refresh",
                session_id=sid,
                device_info="google_oauth2",
                expires_at=now_naive + timedelta(days=7),
                revoked=True,
            ))
            db.add(self.models.UserTokenDB(
                id="tok-hybrid-leg-new",
                user_id=u.id,
                token_hash="hash-hybrid-leg-new",
                token_type="refresh",
                session_id=sid,
                device_info="web_rotated",
                expires_at=now_naive + timedelta(days=7),
                revoked=False,
            ))
            db.commit()

        hdr = {"Authorization": f"Bearer {access_tok}"}
        resp = self.client.request("DELETE", "/auth/me", json={"confirm_email": "hybrid_leg@gmail.com"}, headers=hdr)
        self.assertEqual(resp.status_code, 200, resp.text)
        self.assertEqual(resp.json()["status"], "deleted")


if __name__ == "__main__":
    unittest.main()
