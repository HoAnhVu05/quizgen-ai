# -*- coding: utf-8 -*-
"""Unit tests for Cloudflare R2 SigV4 presigner and upload router."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlparse

from fastapi import BackgroundTasks, HTTPException

DOC_SRC = Path(__file__).resolve().parents[2] / "services" / "document-service" / "src"
if str(DOC_SRC) not in sys.path:
    sys.path.insert(0, str(DOC_SRC))

import r2_presign  # noqa: E402
from routers import r2_upload  # noqa: E402

_R2_ENV = {
    "R2_ACCOUNT_ID": "acct123456",
    "R2_BUCKET_NAME": "quizgen-temp",
    "R2_ACCESS_KEY_ID": "akid-test",
    "R2_SECRET_ACCESS_KEY": "secret-test-key",
}


class _FakeStreamResponse:
    def __init__(self, status_code: int, chunks: list[bytes]):
        self.status_code = status_code
        self._chunks = chunks

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    async def aiter_bytes(self, chunk_size: int = 1024):
        for c in self._chunks:
            yield c


class _FakeAsyncClient:
    def __init__(self, resp: _FakeStreamResponse):
        self._resp = resp

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    def stream(self, _method: str, _url: str):
        return self._resp


class TestR2PresignAndUpload(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.finalized = []
        self.pipeline_calls = []

        def _create_tmp(ext: str):
            p = self.tmp_dir / f"assembled.{ext}"
            return open(p, "wb")

        def _finalize(tmp_path, total_bytes, file_hash, filename, ext, *_args):
            self.finalized.append((Path(tmp_path), total_bytes, file_hash, filename, ext))
            return {
                "doc_id": "doc-r2-1",
                "new_run_id": "run-1",
                "storage_file": str(tmp_path),
                "clean_scan_lang": "auto",
            }

        class _FakeCache:
            def set_upload_progress(self, *_args, **_kwargs):
                pass

            def is_run_stale_or_cancelled(self, *_args):
                return False

        r2_upload.bind_r2_upload_handlers(
            tmp_upload_dir=self.tmp_dir,
            precheck_upload_sync=lambda *_args: {"real_role": "lecturer", "plan_tier": "PRO_MONTH", "max_upload_mb": 1, "max_pdf_pages": 100},
            create_temp_upload_file=_create_tmp,
            finalize_upload_from_disk_sync=_finalize,
            build_accepted_payload=lambda fin, name, uid: {"id": fin["doc_id"], "name": name, "userId": uid, "status": "screening"},
            process_document_pipeline=lambda **kw: self.pipeline_calls.append(kw),
            cache_client=_FakeCache(),
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_sigv4_presigned_url_contains_required_params(self) -> None:
        fixed_now = datetime(2026, 12, 28, 8, 0, 0, tzinfo=timezone.utc)
        with patch.dict(os.environ, _R2_ENV, clear=False):
            url = r2_presign.generate_presigned_url("PUT", "uploads/r2-abc/test file.pdf", expires_in=900, now=fixed_now)
        parsed = urlparse(url)
        qs = parse_qs(parsed.query)
        self.assertEqual(parsed.hostname, "acct123456.r2.cloudflarestorage.com")
        self.assertTrue(parsed.path.startswith("/quizgen-temp/uploads/r2-abc/"))
        self.assertEqual(qs["X-Amz-Algorithm"], ["AWS4-HMAC-SHA256"])
        self.assertEqual(qs["X-Amz-SignedHeaders"], ["host"])
        self.assertEqual(qs["X-Amz-Expires"], ["900"])
        self.assertEqual(qs["X-Amz-Date"], ["20261228T080000Z"])
        self.assertIn("20261228/auto/s3/aws4_request", qs["X-Amz-Credential"][0])
        self.assertEqual(len(qs["X-Amz-Signature"][0]), 64)

    def test_init_returns_disabled_when_env_missing(self) -> None:
        clean_env = {k: "" for k in _R2_ENV}
        with patch.dict(os.environ, clean_env, clear=False):
            res = asyncio.run(
                r2_upload.init_r2_upload(
                    r2_upload.R2InitRequest(filename="book.pdf", total_size=1024),
                    user_id="usr-1",
                    user_info={"role": "lecturer"},
                )
            )
        self.assertEqual(res, {"enabled": False})

    def test_complete_blocks_other_user_with_403(self) -> None:
        with patch.dict(os.environ, _R2_ENV, clear=False):
            init_res = asyncio.run(
                r2_upload.init_r2_upload(
                    r2_upload.R2InitRequest(filename="book.pdf", total_size=1024),
                    user_id="usr-owner",
                    user_info={"role": "lecturer"},
                )
            )
            self.assertTrue(init_res["enabled"])
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(
                    r2_upload.complete_r2_upload(
                        r2_upload.R2CompleteRequest(upload_id=init_res["upload_id"]),
                        BackgroundTasks(),
                        user_id="usr-attacker",
                    )
                )
            self.assertEqual(ctx.exception.status_code, 403)

    def test_complete_rejects_oversized_stream_and_deletes_r2_object(self) -> None:
        del_mock = AsyncMock()
        with patch.dict(os.environ, _R2_ENV, clear=False), \
             patch.object(r2_upload, "delete_r2_object", del_mock), \
             patch.object(r2_upload.httpx, "AsyncClient", return_value=_FakeAsyncClient(_FakeStreamResponse(200, [b"x" * (600 * 1024), b"y" * (600 * 1024)]))):
            init_res = asyncio.run(
                r2_upload.init_r2_upload(
                    r2_upload.R2InitRequest(filename="big.pdf", total_size=512 * 1024),
                    user_id="usr-1",
                    user_info={"role": "lecturer"},
                )
            )
            with self.assertRaises(HTTPException) as ctx:
                asyncio.run(
                    r2_upload.complete_r2_upload(
                        r2_upload.R2CompleteRequest(upload_id=init_res["upload_id"]),
                        BackgroundTasks(),
                        user_id="usr-1",
                    )
                )
        self.assertEqual(ctx.exception.status_code, 413)
        del_mock.assert_awaited_once()

    def test_complete_success_streams_finalizes_and_deletes_r2_object(self) -> None:
        del_mock = AsyncMock()
        payload_bytes = b"%PDF-1.4 sample content"
        with patch.dict(os.environ, _R2_ENV, clear=False), \
             patch.object(r2_upload, "delete_r2_object", del_mock), \
             patch.object(r2_upload.httpx, "AsyncClient", return_value=_FakeAsyncClient(_FakeStreamResponse(200, [payload_bytes]))):
            init_res = asyncio.run(
                r2_upload.init_r2_upload(
                    r2_upload.R2InitRequest(filename="ok.pdf", total_size=len(payload_bytes)),
                    user_id="usr-1",
                    user_info={"role": "lecturer"},
                )
            )
            bg = BackgroundTasks()
            done = asyncio.run(
                r2_upload.complete_r2_upload(
                    r2_upload.R2CompleteRequest(upload_id=init_res["upload_id"]),
                    bg,
                    user_id="usr-1",
                )
            )
        self.assertEqual(done["id"], "doc-r2-1")
        self.assertEqual(len(self.finalized), 1)
        self.assertEqual(self.finalized[0][1], len(payload_bytes))
        self.assertEqual(len(bg.tasks), 1)
        del_mock.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
