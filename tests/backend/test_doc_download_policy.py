# -*- coding: utf-8 -*-
"""KT-3C [SCRUM-297]: Shared library document download policy (inline/stream vs attachment)."""

from __future__ import annotations

import importlib
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVICES_DIR = REPO_ROOT / "services"
DOC_SVC_DIR = SERVICES_DIR / "document-service"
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
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)


class TestDocDownloadPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="quizgen_kt3c_dl_")
        cls.db_path = Path(cls.tmpdir) / "doc.db"
        cls.sample_pdf = Path(cls.tmpdir) / "doc-shared-1_sample.pdf"
        cls.sample_pdf.write_bytes(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n")

        cls.env_patch = mock.patch.dict(
            os.environ,
            {
                "DATABASE_URL": f"sqlite:///{cls.db_path.as_posix()}",
                "SECRET_KEY": "kt3c-test-secret-key-at-least-32bytes",
                "INTERNAL_GATEWAY_SECRET": "kt3c-gw-secret",
                "ENVIRONMENT": "production",
                "ALLOW_MOCK_AUTH": "false",
                "QUANTA_DISABLE_REDIS": "1",
            },
            clear=False,
        )
        cls.env_patch.start()
        cls.addClassCleanup(cls.env_patch.stop)
        cls.pkg = "kt3c_doc_dl"
        cls.addClassCleanup(_cleanup_pkg, cls.pkg)
        cls.addClassCleanup(shutil.rmtree, cls.tmpdir, True)

        cls.db_mod = _load_pkg(cls.pkg, DOC_SVC_DIR, "database")
        cls.models_mod = importlib.import_module(f"{cls.pkg}.models")
        cls.auth_mod = importlib.import_module(f"{cls.pkg}.auth")
        cls.detail_mod = importlib.import_module(f"{cls.pkg}.routers.doc_read_detail")

        cls.orig_schema = cls.models_mod.DocumentDB.__table__.schema
        cls.models_mod.DocumentDB.__table__.schema = None
        cls.addClassCleanup(setattr, cls.models_mod.DocumentDB.__table__, "schema", cls.orig_schema)
        cls.db_mod.Base.metadata.create_all(bind=cls.db_mod.engine, tables=[cls.models_mod.DocumentDB.__table__])

        with cls.db_mod.SessionLocal() as db:
            db.add(
                cls.models_mod.DocumentDB(
                    id="doc-shared-1",
                    user_id="lec-owner",
                    name="GiaoTrinhChung.pdf",
                    file_path=str(cls.sample_pdf),
                    file_size="1 KB",
                    status="ready",
                    is_shared=1,
                    sharing_scope="public",
                )
            )
            db.commit()

        cls.current_user = {"value": None}
        cls.app = FastAPI()
        cls.app.include_router(cls.detail_mod.router)
        cls.app.dependency_overrides[cls.auth_mod.get_optional_user_info] = lambda: cls.current_user["value"]
        cls.client = TestClient(cls.app)

    def _as_user(self, user_dict):
        self.current_user["value"] = user_dict

    def test_owner_can_download_attachment(self):
        self._as_user({"id": "lec-owner", "user_id": "lec-owner", "role": "lecturer", "email": "owner@vnu.edu.vn"})
        res = self.client.get("/doc-shared-1/download")
        self.assertEqual(res.status_code, 200)
        self.assertIn("attachment", res.headers.get("content-disposition", ""))

    def test_staff_roles_can_download_attachment(self):
        for role in ("admin", "super_admin", "head_of_department"):
            with self.subTest(role=role):
                self._as_user({"id": f"u-{role}", "user_id": f"u-{role}", "role": role, "email": f"{role}@vnu.edu.vn"})
                res = self.client.get("/doc-shared-1/download")
                self.assertEqual(res.status_code, 200)
                self.assertIn("attachment", res.headers.get("content-disposition", ""))

    def test_other_lecturer_can_view_inline_and_stream_but_not_download(self):
        self._as_user({"id": "lec-other", "user_id": "lec-other", "role": "lecturer", "email": "other@vnu.edu.vn"})

        r_inline = self.client.get("/doc-shared-1/download?inline=true")
        self.assertEqual(r_inline.status_code, 200)
        self.assertIn("inline", r_inline.headers.get("content-disposition", ""))

        r_stream = self.client.get("/doc-shared-1/stream")
        self.assertEqual(r_stream.status_code, 200)
        self.assertIn("inline", r_stream.headers.get("content-disposition", ""))

        r_dl = self.client.get("/doc-shared-1/download")
        self.assertEqual(r_dl.status_code, 403)
        self.assertIn("chỉ hỗ trợ xem trực tuyến", r_dl.json().get("detail", ""))

    def test_anonymous_public_viewer_can_view_inline_but_not_download(self):
        self._as_user(None)

        r_dl = self.client.get("/doc-shared-1/download")
        self.assertEqual(r_dl.status_code, 403)

        r_inline = self.client.get("/doc-shared-1/download?inline=true")
        self.assertEqual(r_inline.status_code, 200)
        self.assertIn("inline", r_inline.headers.get("content-disposition", ""))


if __name__ == "__main__":
    unittest.main()
