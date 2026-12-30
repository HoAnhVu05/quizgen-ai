# -*- coding: utf-8 -*-
"""Wave 1 regression tests: moderation fail-closed, internal secret, scoped user_id, RFC5987, RAG/AI IDOR."""

from __future__ import annotations

import importlib
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import HTTPException

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_SRC = REPO_ROOT / "services" / "document-service" / "src"
RAG_SRC = REPO_ROOT / "services" / "rag-service" / "src"
AI_SRC = REPO_ROOT / "services" / "ai-service" / "src"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _cleanup(prefix: str) -> None:
    for k in list(sys.modules.keys()):
        if k == prefix or k.startswith(f"{prefix}."):
            sys.modules.pop(k, None)


class TestWave1SecurityAndModeration(unittest.TestCase):
    def test_embedding_moderator_sends_internal_gateway_secret(self):
        pkg_name = "doc_w1_emb_test"
        _cleanup(pkg_name)
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(DOC_SRC)]
        sys.modules[pkg_name] = pkg
        try:
            mod = importlib.import_module(f"{pkg_name}.embedding_moderator")
            captured = {}

            def _fake_post(url, headers=None, json=None):
                captured["url"] = url
                captured["headers"] = headers or {}
                r = MagicMock()
                r.status_code = 200
                r.json.return_value = {"embeddings": [[1.0, 0.0]]}
                return r

            fake_client = MagicMock()
            fake_client.__enter__.return_value = fake_client
            fake_client.__exit__.return_value = False
            fake_client.post.side_effect = _fake_post

            fake_httpx = MagicMock()
            fake_httpx.Client.return_value = fake_client
            with patch.dict(os.environ, {"INTERNAL_GATEWAY_SECRET": "gw-secret-w1"}), \
                 patch.object(mod, "httpx", fake_httpx):
                out = mod._default_remote_embed(["xin chao"], mode="passage")
            self.assertEqual(len(out), 1)
            self.assertEqual(captured["headers"].get("X-Internal-Gateway-Secret"), "gw-secret-w1")
        finally:
            _cleanup(pkg_name)

    def test_nsfw_guard_fails_closed_when_gemini_errors(self):
        pkg_name = "doc_w1_nsfw_test"
        _cleanup(pkg_name)
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(DOC_SRC)]
        sys.modules[pkg_name] = pkg
        try:
            mod = importlib.import_module(f"{pkg_name}.nsfw_guard")
            fake_items = [{"id": "img_1", "jpeg_bytes": b"x", "ext": "png", "page": 1, "size": 100, "anime_scene_score": 0.0}]
            with patch.object(mod, "_score_images_via_rag_onnx", return_value=("nudenet_onnx", {"img_1": 0.95}, {"img_1": "EXPOSED"})), \
                 patch.object(mod, "build_contact_sheet_grids", return_value=[b"grid"]), \
                 patch.object(mod, "_load_gemini_keys", return_value=["k1"]), \
                 patch.object(mod, "httpx", MagicMock()), \
                 patch.object(mod, "iter_gemini_generate_responses", return_value=[]):
                res = mod._screen_prepared_items(fake_items, "test.pdf", skip_ai=False)
            self.assertFalse(res["passed"])
            self.assertNotIn("gemini_verified", str(res.get("engine") or ""))
        finally:
            _cleanup(pkg_name)

    def test_abuse_guard_canonical_uid_and_unlock_clears_barrier(self):
        pkg_name = "doc_w1_abuse_test"
        _cleanup(pkg_name)
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(DOC_SRC)]
        sys.modules[pkg_name] = pkg
        try:
            store = importlib.import_module(f"{pkg_name}.abuse_guard_store")
            self.assertEqual(store._canonical_uid("usr-123__staff"), "usr-123")
            self.assertEqual(store._canonical_uid("usr-456__stu"), "usr-456")
            self.assertEqual(store._candidate_uids("usr-123__staff"), ["usr-123", "usr-123__staff"])
            deleted = []
            fake_cache = MagicMock()
            fake_cache.is_connected = True
            fake_cache.client.delete.side_effect = lambda k: deleted.append(k)
            fake_conn = MagicMock()
            fake_conn.execute.return_value.fetchone.return_value = {
                "status": "locked",
                "lock_reason": "Hệ thống tự động tạm khóa do vi phạm",
                "email": "gv@ut.edu.vn",
            }
            fake_db = MagicMock()
            fake_db.query.return_value.filter.return_value.all.return_value = []
            with patch.object(store, "_open_compat_conn", return_value=fake_conn), \
                 patch.object(store, "_write_admin_audit_log"):
                unlocked = store.clear_strikes_and_maybe_unlock(fake_db, fake_cache, "usr-123__staff", "tb-1")
            self.assertTrue(unlocked)
            self.assertIn("auth:session_barrier:usr-123", deleted)
            self.assertIn("auth:session_barrier:usr-123__staff", deleted)
        finally:
            _cleanup(pkg_name)

    def test_quarantine_content_disposition_is_latin1_safe_for_vietnamese(self):
        pkg_name = "doc_w1_qcd_test"
        _cleanup(pkg_name)
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [str(DOC_SRC)]
        sys.modules[pkg_name] = pkg
        try:
            qmod = importlib.import_module(f"{pkg_name}.routers.quarantine")
            hdr = qmod._build_content_disposition("inline", "Giáo trình Toán cao cấp Đại học.pdf")
            hdr.encode("latin-1")  # Must not raise UnicodeEncodeError
            self.assertIn("filename*=UTF-8''", hdr)
        finally:
            _cleanup(pkg_name)

    def test_rag_query_context_enforces_acl_and_blocks_unscoped_prod(self):
        rag_root = str(REPO_ROOT / "services" / "rag-service")
        prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        _cleanup("src")
        sys.path.insert(0, rag_root)
        try:
            vmod = importlib.import_module("src.routers.vectors")
            smod = importlib.import_module("src.schemas")
            req_unscoped = smod.QueryContextRequest(query="hello")
            fake_req = MagicMock()
            fake_req.headers = {}
            fake_main = MagicMock()
            fake_main.MAX_TOP_K = 20
            with patch.dict(os.environ, {"ENVIRONMENT": "production"}), patch.object(vmod, "_main", return_value=fake_main):
                with self.assertRaises(HTTPException) as ctx:
                    vmod.query_context(req_unscoped, request=fake_req, user_info={"user_id": "u1", "role": "lecturer"}, db=MagicMock())
                self.assertEqual(ctx.exception.status_code, 403)

            req_doc = smod.QueryContextRequest(query="hello", document_id="tb-secret")
            with patch.object(vmod, "_main", return_value=fake_main), \
                 patch.object(vmod, "_verify_document_chunk_access", side_effect=HTTPException(status_code=403, detail="Denied")):
                with self.assertRaises(HTTPException) as ctx2:
                    vmod.query_context(req_doc, request=fake_req, user_info={"user_id": "u2", "role": "lecturer"}, db=MagicMock())
                self.assertEqual(ctx2.exception.status_code, 403)
        finally:
            if sys.path and sys.path[0] == rag_root:
                sys.path.remove(rag_root)
            _cleanup("src")
            sys.modules.update(prev_src)

    def test_ai_generate_requires_auth_in_production(self):
        ai_root = str(REPO_ROOT / "services" / "ai-service")
        prev_path = list(sys.path)
        prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        _cleanup("src")
        sys.path[:] = [ai_root] + [p for p in prev_path if "services" not in p.replace("\\", "/") or p == ai_root]
        try:
            gmod = importlib.import_module("src.routers.generate")
            with patch.dict(os.environ, {"ENVIRONMENT": "production"}):
                with self.assertRaises(HTTPException) as ctx:
                    gmod._require_effective_user_in_prod("")
                self.assertEqual(ctx.exception.status_code, 401)
                with self.assertRaises(HTTPException) as ctx2:
                    gmod.get_my_token_quota(user_id=None, x_user_id=None, x_user_email=None, x_user_role=None, x_internal_gateway_secret=None, query_user_id="victim", query_email=None)
                self.assertEqual(ctx2.exception.status_code, 401)
        finally:
            sys.path[:] = prev_path
            _cleanup("src")
            sys.modules.update(prev_src)


if __name__ == "__main__":
    unittest.main()
