# -*- coding: utf-8 -*-
"""KT-4E verification tests: Moodle institutions DB/cache/plugin ZIP, moderation evidence RBAC & Spring Gift claims."""

from __future__ import annotations

import io
import json
import os
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _load_isolated_service(service_dir: str, modules_to_import: list[str]):
    """Load a microservice's modules cleanly without colliding `src` across services."""
    svc_root = str(REPO_ROOT / "services" / service_dir)
    saved_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
    for k in list(saved_src):
        sys.modules.pop(k, None)
    sys.path.insert(0, svc_root)
    try:
        loaded = {}
        for mod_name in modules_to_import:
            loaded[mod_name] = __import__(mod_name, fromlist=["*"])
        return loaded
    finally:
        sys.path.remove(svc_root)
        for k in list(sys.modules):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(saved_src)


class TestKT4EMoodleInstitutionsAndPlugin(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.admin_db_file = Path(self.tmpdir.name) / "admin.db"
        self.engine = create_engine(f"sqlite:///{self.admin_db_file}", connect_args={"check_same_thread": False})
        self.Session = sessionmaker(bind=self.engine)
        mods = _load_isolated_service(
            "admin-service",
            ["src.database", "src.models", "src.routers.moodle_institutions_admin"],
        )
        self.admin_models = mods["src.models"]
        self.moodle_admin = mods["src.routers.moodle_institutions_admin"]
        self.admin_models.Base.metadata.create_all(bind=self.engine)

    def tearDown(self):
        self.engine.dispose()
        self.tmpdir.cleanup()

    def test_put_get_and_prod_ssrf_block(self):
        db = self.Session()
        try:
            req = self.moodle_admin.UpdateMoodleInstitutionsRequest(
                institutions=[
                    self.moodle_admin.MoodleInstitutionItem(
                        domain="@UT.EDU.VN",
                        name="UTH Courses",
                        moodleUrl="https://course-demo.hoanhvu.id.vn/",
                        service="quizgen_bridge",
                        enabled=True,
                    )
                ]
            )
            with patch.dict(os.environ, {"ENVIRONMENT": "production"}):
                res = self.moodle_admin.update_moodle_institutions(
                    req, db=db, admin_info={"email": "admin@quizgen.ai", "role": "admin"}
                )
            self.assertEqual(res["count"], 1)
            self.assertEqual(res["institutions"][0]["domain"], "ut.edu.vn")
            self.assertEqual(res["institutions"][0]["moodleUrl"], "https://course-demo.hoanhvu.id.vn")

            got = self.moodle_admin.list_moodle_institutions(db=db)
            self.assertEqual(got["source"], "database")
            self.assertEqual(len(got["institutions"]), 1)

            audit = db.query(self.admin_models.AdminAuditLogDB).filter_by(
                action="ADMIN_UPDATE_MOODLE_INSTITUTIONS"
            ).first()
            self.assertIsNotNone(audit)

            # Reject loopback / private IP in production
            bad_req = self.moodle_admin.UpdateMoodleInstitutionsRequest(
                institutions=[
                    self.moodle_admin.MoodleInstitutionItem(
                        domain="evil.edu.vn",
                        name="Bad",
                        moodleUrl="http://127.0.0.1:8080",
                    )
                ]
            )
            with patch.dict(os.environ, {"ENVIRONMENT": "production"}):
                with self.assertRaises(HTTPException) as ctx:
                    self.moodle_admin.update_moodle_institutions(
                        bad_req, db=db, admin_info={"email": "admin@quizgen.ai", "role": "admin"}
                    )
            self.assertEqual(ctx.exception.status_code, 400)
        finally:
            db.close()

    def test_download_plugin_zip_has_required_moodle_files(self):
        resp = self.moodle_admin.download_moodle_plugin_zip()
        self.assertEqual(resp.media_type, "application/zip")
        self.assertIn("local_quizgen_bridge.zip", resp.headers.get("content-disposition", ""))
        with zipfile.ZipFile(io.BytesIO(resp.body)) as zf:
            names = set(zf.namelist())
        self.assertIn("quizgen_bridge/version.php", names)
        self.assertIn("quizgen_bridge/db/services.php", names)
        self.assertIn("quizgen_bridge/classes/external/get_user_info.php", names)

    def test_auth_service_reads_db_with_15s_cache_and_env_fallback(self):
        mods = _load_isolated_service("auth-service", ["src.routers.moodle_domain_auth"])
        mda = mods["src.routers.moodle_domain_auth"]
        mda.clear_moodle_institutions_cache()

        # Fallback to env when DB returns None
        with patch.object(mda, "_read_institutions_from_admin_db", return_value=None):
            with patch.dict(os.environ, {"UTH_MOODLE_BASE_URL": "https://env-moodle.example.edu.vn", "MOODLE_INSTITUTION_DOMAINS_JSON": ""}):
                env_list = mda.load_moodle_institutions()
                self.assertEqual(len(env_list), 1)
                self.assertEqual(env_list[0]["moodleUrl"], "https://env-moodle.example.edu.vn")

        # DB overrides env and caches for 15s
        mda.clear_moodle_institutions_cache()
        db_rows = [{"domain": "hcmut.edu.vn", "name": "BK LMS", "moodleUrl": "https://lms.hcmut.edu.vn", "service": "quizgen_bridge"}]
        reader = MagicMock(return_value=db_rows)
        with patch.object(mda, "_read_institutions_from_admin_db", reader):
            first = mda.load_moodle_institutions()
            second = mda.load_moodle_institutions()
        self.assertEqual(first[0]["domain"], "hcmut.edu.vn")
        self.assertEqual(second[0]["domain"], "hcmut.edu.vn")
        self.assertEqual(reader.call_count, 1)


class TestKT4EModerationEvidenceAndRBAC(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.doc_db_file = Path(self.tmpdir.name) / "docs.db"
        self.engine = create_engine(f"sqlite:///{self.doc_db_file}", connect_args={"check_same_thread": False})
        self.Session = sessionmaker(bind=self.engine)
        mods = _load_isolated_service(
            "document-service",
            ["src.database", "src.models", "src.moderation_evidence", "src.routers.quarantine_evidence"],
        )
        self.doc_models = mods["src.models"]
        self.mod_ev = mods["src.moderation_evidence"]
        self.q_ev = mods["src.routers.quarantine_evidence"]
        self.doc_models.Base.metadata.create_all(bind=self.engine)

    def tearDown(self):
        self.engine.dispose()
        self.tmpdir.cleanup()

    def test_build_moderation_evidence_extracts_fields(self):
        profile = {
            "total_pages": 85,
            "keyword_context_items": [
                {"page": "14/85", "term": "badterm", "snippet": "Doan co badterm trong trang 14", "tag": "18+/NSFW"}
            ],
        }
        res = {"moderation_category": "nsfw_explicit", "moderation_reason": "Phat hien tu ngu 18+", "moderation_confidence": 96}
        ev = self.mod_ev.build_moderation_evidence(profile, res)
        self.assertEqual(ev["totalPages"], 85)
        self.assertEqual(ev["items"][0]["page"], 14)
        self.assertEqual(ev["items"][0]["matchedTerm"], "badterm")
        self.assertIn("badterm", ev["items"][0]["snippet"])

    def test_evidence_and_preview_rbac_owner_admin_and_403_other(self):
        txt_path = Path(self.tmpdir.name) / "tb-1_sample.txt"
        txt_path.write_text("Noi dung trang 1 kiem tra inline preview khong can tai file.", encoding="utf-8")

        db = self.Session()
        try:
            doc = self.doc_models.DocumentDB(
                id="tb-ev-1",
                user_id="usr-owner-1",
                name="sample.txt",
                file_path=str(txt_path),
                quarantine_path=str(txt_path),
                file_size="1 KB",
                total_pages=1,
                status="quarantined",
                moderation_category="nsfw_explicit",
                moderation_reason="Phat hien tai Trang 1",
                moderation_confidence=92,
                moderation_evidence_json=json.dumps({
                    "summary": "Phat hien tai Trang 1",
                    "category": "nsfw_explicit",
                    "totalPages": 1,
                    "items": [{"type": "keyword", "page": 1, "matchedTerm": "kiem tra", "snippet": "Noi dung trang 1 kiem tra", "score": 92, "note": "Trang 1"}],
                }),
            )
            db.add(doc)
            db.commit()

            # Owner allowed
            owner_res = self.q_ev.get_document_moderation_evidence(
                "tb-ev-1", user_id="usr-owner-1", user_info={"role": "lecturer", "email": "owner@ut.edu.vn"}, db=db
            )
            self.assertEqual(owner_res["documentId"], "tb-ev-1")
            self.assertTrue(len(owner_res["inlinePreviewPages"]) >= 1)

            # Admin allowed
            admin_res = self.q_ev.get_document_moderation_evidence(
                "tb-ev-1", user_id="usr-adm", user_info={"role": "admin", "email": "admin@quizgen.ai"}, db=db
            )
            self.assertEqual(admin_res["moderationConfidence"], 92)

            # Other user blocked 403 on both evidence and preview
            with self.assertRaises(HTTPException) as ctx1:
                self.q_ev.get_document_moderation_evidence(
                    "tb-ev-1", user_id="usr-other", user_info={"role": "lecturer", "email": "other@ut.edu.vn"}, db=db
                )
            self.assertEqual(ctx1.exception.status_code, 403)

            with self.assertRaises(HTTPException) as ctx2:
                self.q_ev.preview_quarantined_document_scoped(
                    "tb-ev-1", download=False, user_id="usr-other", user_info={"role": "lecturer", "email": "other@ut.edu.vn"}, db=db
                )
            self.assertEqual(ctx2.exception.status_code, 403)
        finally:
            db.close()

    def test_docx_inline_preview_pages(self):
        docx_path = Path(self.tmpdir.name) / "sample.docx"
        with zipfile.ZipFile(docx_path, "w") as zf:
            zf.writestr(
                "word/document.xml",
                '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Giao trinh Word xem inline khong tai ve.</w:t></w:r></w:p></w:body></w:document>',
            )
        pages = self.mod_ev.extract_inline_preview_pages(docx_path, "docx", [1])
        self.assertEqual(len(pages), 1)
        self.assertIn("Giao trinh Word xem inline", pages[0]["text"])


class TestKT4ESpringGiftClaims(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.admin_db_file = Path(self.tmpdir.name) / "admin.db"
        self.engine = create_engine(f"sqlite:///{self.admin_db_file}", connect_args={"check_same_thread": False})
        self.Session = sessionmaker(bind=self.engine)
        mods = _load_isolated_service(
            "admin-service",
            ["src.database", "src.models", "src.routers.spring_gift"],
        )
        self.admin_models = mods["src.models"]
        self.spring_gift = mods["src.routers.spring_gift"]
        self.admin_models.Base.metadata.create_all(bind=self.engine)

    def tearDown(self):
        self.engine.dispose()
        self.tmpdir.cleanup()

    def _make_admin_sqlite(self):
        conn = sqlite3.connect(str(self.admin_db_file))
        conn.row_factory = sqlite3.Row
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_token_overrides (
                user_id TEXT PRIMARY KEY,
                custom_limit BIGINT,
                bonus_tokens BIGINT DEFAULT 0,
                reset_offset_tokens BIGINT DEFAULT 0,
                note TEXT,
                updated_by TEXT,
                updated_at TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS token_adjustment_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT,
                user_email TEXT,
                action TEXT,
                delta_tokens BIGINT DEFAULT 0,
                note TEXT,
                actor_email TEXT,
                created_at TEXT
            )
            """
        )
        conn.commit()
        return conn

    def test_admin_update_and_idempotent_claim_credits_bonus_tokens_once(self):
        db = self.Session()
        try:
            # Set active theme = spring
            db.add(self.admin_models.AdminConfigDB(key="system_active_theme", value="spring"))
            db.commit()

            upd = self.spring_gift.update_spring_gift_config(
                self.spring_gift.UpdateSpringGiftRequest(
                    enabled=True,
                    campaignId="tet-2027-kt4e",
                    title="Li Xi Test",
                    message="Chuc mung nam moi",
                    bonusTokens=75000,
                    voucherCode="TET75K",
                ),
                db=db,
                admin_info={"email": "admin@quizgen.ai", "role": "admin"},
            )
            self.assertEqual(upd["config"]["bonusTokens"], 75000)

            with patch.object(self.spring_gift, "_get_admin_sqlite", side_effect=self._make_admin_sqlite):
                with patch.object(self.spring_gift, "resolve_canonical_account_ids", return_value=("usr-lec-99", ["usr-lec-99"], {"email": "gv@ut.edu.vn"})):
                    status_before = self.spring_gift.get_spring_gift_status(db=db, user_info={"id": "usr-lec-99", "email": "gv@ut.edu.vn"})
                    self.assertFalse(status_before["alreadyClaimed"])

                    # First claim -> credits 75,000 bonus tokens
                    first = self.spring_gift.claim_spring_gift(db=db, user_info={"id": "usr-lec-99", "email": "gv@ut.edu.vn"})
                    self.assertTrue(first["claimed"])
                    self.assertEqual(first["bonusTokens"], 75000)
                    self.assertEqual(first["voucherCode"], "TET75K")

                    # Second claim -> idempotent, must NOT double-credit
                    second = self.spring_gift.claim_spring_gift(db=db, user_info={"id": "usr-lec-99", "email": "gv@ut.edu.vn"})
                    self.assertFalse(second["claimed"])
                    self.assertTrue(second["alreadyClaimed"])

                    status_after = self.spring_gift.get_spring_gift_status(db=db, user_info={"id": "usr-lec-99", "email": "gv@ut.edu.vn"})
                    self.assertTrue(status_after["alreadyClaimed"])

            # Post-check real SQLite DB state
            conn = sqlite3.connect(str(self.admin_db_file))
            row = conn.execute("SELECT bonus_tokens FROM user_token_overrides WHERE user_id = ?", ("usr-lec-99",)).fetchone()
            claim_cnt = conn.execute("SELECT COUNT(*) FROM spring_gift_claims WHERE user_id = ? AND campaign_id = ?", ("usr-lec-99", "tet-2027-kt4e")).fetchone()[0]
            log_cnt = conn.execute("SELECT COUNT(*) FROM token_adjustment_logs WHERE user_id = ? AND action = 'spring_gift_bonus'", ("usr-lec-99",)).fetchone()[0]
            conn.close()
            self.assertEqual(row[0], 75000)
            self.assertEqual(claim_cnt, 1)
            self.assertEqual(log_cnt, 1)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
