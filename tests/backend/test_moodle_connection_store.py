# -*- coding: utf-8 -*-
"""Unit tests for encrypted persistent Moodle connection storage and IDOR isolation."""

from __future__ import annotations

import asyncio
import importlib
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAM_SVC_SRC = REPO_ROOT / "services" / "exam-service" / "src"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from shared.token_cipher import decrypt_secret_value, encrypt_secret_value


def _load_exam_moodle_isolated():
    pkg_name = "exam_svc_moodle_conn_test"
    prev_keys = set(sys.modules.keys())
    prev_db_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(EXAM_SVC_SRC)]
    sys.modules[pkg_name] = pkg
    try:
        db_mod = importlib.import_module(f"{pkg_name}.database")
        models_mod = importlib.import_module(f"{pkg_name}.models")
        schemas_mod = importlib.import_module(f"{pkg_name}.models_moodle_schemas")
        moodle_router = importlib.import_module(f"{pkg_name}.routers.moodle")

        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        db_mod.Base.metadata.create_all(bind=engine)
        session_cls = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        return moodle_router, models_mod, schemas_mod, session_cls, engine, prev_keys, prev_db_url
    except Exception:
        for k in list(sys.modules.keys()):
            if k not in prev_keys:
                sys.modules.pop(k, None)
        if prev_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev_db_url
        raise


class TestTokenCipher(unittest.TestCase):
    def test_round_trip_random_nonce_and_tamper_detection(self):
        with patch.dict(os.environ, {"ENVIRONMENT": "development", "SECRET_KEY": "unit-test-secret-key-xyz"}):
            c1 = encrypt_secret_value("moodle-ws-token-123", aad="user-a")
            c2 = encrypt_secret_value("moodle-ws-token-123", aad="user-a")
            self.assertNotEqual(c1, c2)
            self.assertTrue(c1.startswith("v1:"))
            self.assertEqual(decrypt_secret_value(c1, aad="user-a"), "moodle-ws-token-123")

            # Wrong AAD (another user) must fail authentication
            with self.assertRaises(ValueError):
                decrypt_secret_value(c1, aad="user-b")

            # Tampered ciphertext must fail authentication
            tampered = c1[:-2] + ("AA" if not c1.endswith("AA") else "BB")
            with self.assertRaises(ValueError):
                decrypt_secret_value(tampered, aad="user-a")

    def test_production_without_key_raises_runtime_error(self):
        with patch.dict(
            os.environ,
            {"ENVIRONMENT": "production", "SECRET_KEY": "", "MOODLE_TOKEN_ENCRYPTION_KEY": ""},
            clear=False,
        ):
            with self.assertRaises(RuntimeError):
                encrypt_secret_value("tok", aad="user-a")


class TestMoodleConnectionPersistence(unittest.TestCase):
    def setUp(self):
        (
            self.router,
            self.models,
            self.schemas,
            self.SessionLocal,
            self.engine,
            self._prev_keys,
            self._prev_db_url,
        ) = _load_exam_moodle_isolated()
        self.db = self.SessionLocal()
        self.user_a = {"user_id": "usr-a__staff", "role": "lecturer", "email": "a@ut.edu.vn"}
        self.user_b = {"user_id": "usr-b", "role": "lecturer", "email": "b@ut.edu.vn"}

    def tearDown(self):
        self.db.close()
        self.engine.dispose()
        for k in list(sys.modules.keys()):
            if k not in self._prev_keys:
                sys.modules.pop(k, None)
        if self._prev_db_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = self._prev_db_url

    def test_credentials_and_token_persist_encrypted_and_overwrite(self):
        sample_courses = {
            "moodleUrl": "https://courses.ut.edu.vn",
            "courses": [{"id": 3, "shortname": "UTH-AI", "fullname": "Trí tuệ nhân tạo", "categories": [{"id": 2, "name": "Default"}]}],
        }
        with patch.dict(os.environ, {"ENVIRONMENT": "development", "SECRET_KEY": "exam-test-secret"}), patch.object(
            self.router.MoodleClient,
            "exchange_credentials_for_token",
            new=AsyncMock(return_value={"moodleUrl": "https://courses.ut.edu.vn", "wsToken": "plain-tok-1"}),
        ), patch.object(
            self.router.MoodleClient,
            "fetch_courses",
            new=AsyncMock(return_value=sample_courses),
        ):
            res = asyncio.run(
                self.router.moodle_connect_credentials(
                    self.schemas.MoodleCredentialsConnectRequest(
                        moodleUrl="https://courses.ut.edu.vn",
                        username="giangvien",
                        password="super-secret-password",
                        institutionName="UTH Courses",
                    ),
                    current_user=self.user_a,
                    db=self.db,
                )
            )
            self.assertNotIn("wsToken", res)
            self.assertTrue(res["connection"]["connected"])
            self.assertEqual(res["connection"]["username"], "giangvien")
            self.assertEqual(res["connection"]["institutionName"], "UTH Courses")

            # DB stores canonical user_id and encrypted token (never plaintext token or password)
            row = self.db.query(self.models.UserMoodleConnectionDB).filter_by(user_id="usr-a").first()
            self.assertIsNotNone(row)
            self.assertNotIn("plain-tok-1", row.ws_token_encrypted)
            self.assertNotIn("super-secret-password", row.ws_token_encrypted)
            self.assertTrue(row.ws_token_encrypted.startswith("v1:"))

            # GET never exposes wsToken
            conn_pub = self.router.get_moodle_connection(current_user={"user_id": "usr-a", "role": "lecturer"}, db=self.db)
            self.assertTrue(conn_pub["connected"])
            self.assertNotIn("wsToken", conn_pub)
            self.assertNotIn("ws_token_encrypted", conn_pub)

            # Manual token overwrites previous link cleanly
            res_tok = asyncio.run(
                self.router.moodle_get_courses(
                    self.schemas.MoodleCoursesRequest(
                        moodleUrl="https://courses.ut.edu.vn",
                        wsToken="manual-tok-2",
                        institutionName="UTH Manual",
                    ),
                    current_user=self.user_a,
                    db=self.db,
                )
            )
            self.assertEqual(res_tok["connection"]["authMethod"], "token")
            self.assertEqual(res_tok["connection"]["institutionName"], "UTH Manual")
            self.db.refresh(row)
            self.assertEqual(decrypt_secret_value(row.ws_token_encrypted, aad="usr-a"), "manual-tok-2")

    def test_idor_isolation_and_push_with_saved_connection_respects_category(self):
        with patch.dict(os.environ, {"ENVIRONMENT": "development", "SECRET_KEY": "exam-test-secret"}):
            self.router._upsert_user_moodle_connection(
                self.db,
                user_id="usr-a",
                moodle_url="https://courses.ut.edu.vn",
                ws_token="tok-user-a",
                institution_name="UTH Courses",
                moodle_username="gv_a",
                auth_method="credentials",
            )

            # User B cannot see, use, or delete User A's connection
            self.assertEqual(
                self.router.get_moodle_connection(current_user=self.user_b, db=self.db),
                {"connected": False},
            )
            with self.assertRaises(HTTPException) as ctx_courses:
                asyncio.run(
                    self.router.moodle_get_courses(
                        self.schemas.MoodleCoursesRequest(useSavedConnection=True),
                        current_user=self.user_b,
                        db=self.db,
                    )
                )
            self.assertEqual(ctx_courses.exception.status_code, 404)

            self.router.delete_moodle_connection(current_user=self.user_b, db=self.db)
            self.assertTrue(
                self.router.get_moodle_connection(current_user=self.user_a, db=self.db)["connected"]
            )

            # Push using saved connection + explicit categoryId > 0 omits <question type="category">
            captured = {}

            async def _fake_push(**kwargs):
                captured.update(kwargs)
                return {"importedCount": 1, "courseId": kwargs["course_id"], "categoryId": kwargs["category_id"]}

            sample_q = [
                {
                    "id": "q1",
                    "questionType": "SINGLE_CHOICE",
                    "question": "Giá trị $x+1$ bằng?",
                    "options": [{"id": "a", "text": "2"}, {"id": "b", "text": "3"}],
                    "correctAnswerId": "a",
                }
            ]
            with patch.object(self.router.MoodleClient, "push_moodle_xml", new=_fake_push):
                asyncio.run(
                    self.router.moodle_push_exam(
                        self.schemas.MoodlePushRequest(
                            useSavedConnection=True,
                            courseId=3,
                            categoryId=2,
                            title="Đề kiểm tra",
                            questions=sample_q,
                        ),
                        current_user=self.user_a,
                        db=self.db,
                    )
                )
            self.assertEqual(captured["ws_token"], "tok-user-a")
            self.assertEqual(captured["category_id"], 2)
            self.assertNotIn('type="category"', captured["xml_content"])
            self.assertIn("\\(x+1\\)", captured["xml_content"])
            self.assertNotIn("<![CDATA[&lt;p&gt;", captured["xml_content"])

            # Owner unlink removes the connection
            del_res = self.router.delete_moodle_connection(current_user=self.user_a, db=self.db)
            self.assertTrue(del_res["deleted"])
            self.assertEqual(
                self.router.get_moodle_connection(current_user=self.user_a, db=self.db),
                {"connected": False},
            )


if __name__ == "__main__":
    unittest.main()
