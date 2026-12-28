# -*- coding: utf-8 -*-
"""
Tests for Parallel Chunked Upload (`chunk_upload.py`), Gateway long-route matching,
Uvicorn keep-alive & Cloudflare Tunnel QUIC config.
"""

from __future__ import annotations

import hashlib
import importlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, Optional

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))


def _has_real_pkg(mod_name: str, attr_name: Optional[str] = None) -> bool:
    try:
        mod = importlib.import_module(mod_name)
        top = sys.modules.get(mod_name.split(".")[0])
        if not (getattr(mod, "__file__", None) and getattr(top, "__file__", None)):
            return False
        return hasattr(mod, attr_name) if attr_name else True
    except Exception:
        return False


_HAS_FASTAPI = _has_real_pkg("fastapi", "FastAPI") and _has_real_pkg("httpx", "Client")


class TestChunkUploadAndInfra(unittest.TestCase):
    def test_01_infra_keepalive_and_tunnel_config(self) -> None:
        dockerfiles = [ROOT_DIR / "api-gateway" / "Dockerfile"] + sorted(
            (ROOT_DIR / "services").glob("*/Dockerfile")
        )
        self.assertEqual(len(dockerfiles), 10, f"Expected 10 backend Dockerfiles, found {len(dockerfiles)}")
        for df in dockerfiles:
            content = df.read_text(encoding="utf-8")
            self.assertIn("--timeout-keep-alive", content, f"Missing --timeout-keep-alive in {df}")

        compose_txt = (ROOT_DIR / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("CLOUDFLARED_PROTOCOL", compose_txt)
        self.assertIn("${CLOUDFLARED_PROTOCOL:-http2}", compose_txt)

        env_ex = (ROOT_DIR / "deploy" / "azure" / ".env.production.example").read_text(encoding="utf-8")
        self.assertIn("CLOUDFLARED_PROTOCOL=http2", env_ex)

        chunk_mod = importlib.import_module("services.document-service.src.routers.chunk_upload")
        self.assertEqual(chunk_mod.DEFAULT_CHUNK_SIZE, 512 * 1024)
        self.assertEqual(chunk_mod.MAX_CHUNKS_ALLOWED, 512)

        gw_src = (ROOT_DIR / "api-gateway" / "src" / "main.py").read_text(encoding="utf-8")
        self.assertIn("/upload/chunk/init", gw_src)
        self.assertIn("/upload/chunk/complete", gw_src)
        self.assertIn('"/upload/chunk/" in clean_target', gw_src)
        self.assertIn("expose_headers", gw_src)
        self.assertIn('"Content-Disposition"', gw_src)
        self.assertIn("keepalive_expiry=15.0", gw_src)

    def test_02_chunk_upload_flow_and_security(self) -> None:
        if not _HAS_FASTAPI:
            self.skipTest("FastAPI + httpx required for chunk upload router test")

        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        chunk_mod = importlib.import_module("services.document-service.src.routers.chunk_upload")
        orig_chunk_size = chunk_mod.DEFAULT_CHUNK_SIZE
        chunk_mod.DEFAULT_CHUNK_SIZE = 1024  # 1 KB slices for fast deterministic test

        with tempfile.TemporaryDirectory() as tmp:
            tmp_root = Path(tmp)
            captured: Dict[str, Any] = {}
            current_user = {"id": "lec-chunk-1"}

            def fake_precheck(user_id: str, claimed_role: str, caller_email: Optional[str]) -> Dict[str, Any]:
                return {
                    "plan_tier": "PRO",
                    "real_role": "lecturer",
                    "max_upload_mb": 5,
                    "max_pdf_pages": 2000,
                }

            def fake_create_tmp(ext: str):
                tmp_root.mkdir(parents=True, exist_ok=True)
                return tempfile.NamedTemporaryFile(mode="wb", prefix="up_", suffix=f".{ext}", dir=str(tmp_root), delete=False)

            def fake_finalize(
                tmp_path: Path,
                total_bytes: int,
                file_hash: str,
                filename: str,
                ext: str,
                max_bytes: int,
                max_pdf_pages: int,
                user_id: str,
                real_role: str,
                caller_email: Optional[str],
                scan_language: str,
                parent_document_id: Optional[str],
                version_note: Optional[str],
            ) -> Dict[str, Any]:
                captured["assembled_bytes"] = tmp_path.read_bytes()
                captured["hash"] = file_hash
                captured["total_bytes"] = total_bytes
                return {
                    "duplicate_response": None,
                    "doc_id": "tb-chunk-99",
                    "storage_file": str(tmp_root / f"tb-chunk-99_{filename}"),
                    "file_size_str": "2.4 KB",
                    "clean_scan_lang": scan_language,
                    "eff_lineage": "tb-chunk-99",
                    "next_version_number": 1,
                    "initial_is_active": 1,
                    "clean_ver_note": version_note or "",
                    "new_run_id": "run-chk-1",
                }

            def fake_payload(fin: Dict[str, Any], filename: str, user_id: str) -> Dict[str, Any]:
                return {"message": "ok", "document": {"id": fin["doc_id"], "name": filename, "userId": user_id}}

            class DummyCache:
                def set_upload_progress(self, *args, **kwargs):
                    captured["progress_set"] = True

                def is_run_stale_or_cancelled(self, *args, **kwargs) -> bool:
                    return False

            def fake_pipeline(**kwargs):
                captured["pipeline_doc_id"] = kwargs.get("document_id")

            app = FastAPI()
            app.dependency_overrides[chunk_mod.get_current_user_id] = lambda: current_user["id"]
            app.dependency_overrides[chunk_mod.get_optional_user_info] = lambda: {"id": current_user["id"], "role": "lecturer"}
            chunk_mod.bind_upload_handlers(
                tmp_upload_dir=tmp_root,
                precheck_upload_sync=fake_precheck,
                create_temp_upload_file=fake_create_tmp,
                finalize_upload_from_disk_sync=fake_finalize,
                build_accepted_payload=fake_payload,
                process_document_pipeline=fake_pipeline,
                cache_client=DummyCache(),
            )
            app.include_router(chunk_mod.router)

            try:
                client = TestClient(app)

                # Reject oversized & .doc upfront
                r_big = client.post("/upload/chunk/init", json={"filename": "big.pdf", "total_size": 6 * 1024 * 1024})
                self.assertEqual(r_big.status_code, 413)
                r_doc = client.post("/upload/chunk/init", json={"filename": "old.doc", "total_size": 2048})
                self.assertEqual(r_doc.status_code, 400)

                payload_bytes = b"A" * 1024 + b"B" * 1024 + b"C" * 450
                r_init = client.post("/upload/chunk/init", json={"filename": "chem.pdf", "total_size": len(payload_bytes)})
                self.assertEqual(r_init.status_code, 200)
                init_json = r_init.json()
                uid = init_json["uploadId"]
                self.assertEqual(init_json["totalChunks"], 3)

                # Cross-user access must fail with 403
                current_user["id"] = "other-attacker"
                r_forbid = client.post(f"/upload/chunk/{uid}/0", files={"file": ("p0", io.BytesIO(b"A" * 1024))})
                self.assertEqual(r_forbid.status_code, 403)
                current_user["id"] = "lec-chunk-1"

                # Out-of-order upload + idempotent retry on chunk 1
                self.assertEqual(client.post(f"/upload/chunk/{uid}/2", files={"file": ("p2", io.BytesIO(b"C" * 450))}).status_code, 200)
                self.assertEqual(client.post(f"/upload/chunk/{uid}/0", files={"file": ("p0", io.BytesIO(b"A" * 1024))}).status_code, 200)
                self.assertEqual(client.post(f"/upload/chunk/{uid}/1", files={"file": ("p1", io.BytesIO(b"X" * 1024))}).status_code, 200)
                self.assertEqual(client.post(f"/upload/chunk/{uid}/1", files={"file": ("p1", io.BytesIO(b"B" * 1024))}).status_code, 200)

                r_comp = client.post(f"/upload/chunk/{uid}/complete")
                self.assertEqual(r_comp.status_code, 202)
                self.assertEqual(r_comp.json()["document"]["id"], "tb-chunk-99")
                self.assertEqual(captured["assembled_bytes"], payload_bytes)
                self.assertEqual(captured["hash"], hashlib.sha256(payload_bytes).hexdigest())
                self.assertEqual(captured["pipeline_doc_id"], "tb-chunk-99")
                self.assertFalse((tmp_root / "chunk_sessions" / uid).exists())

                # Test abort cleanup
                r_init2 = client.post("/upload/chunk/init", json={"filename": "abort.docx", "total_size": 2048})
                uid2 = r_init2.json()["uploadId"]
                self.assertTrue((tmp_root / "chunk_sessions" / uid2).exists())
                r_del = client.delete(f"/upload/chunk/{uid2}")
                self.assertEqual(r_del.status_code, 200)
                self.assertFalse((tmp_root / "chunk_sessions" / uid2).exists())
            finally:
                chunk_mod.DEFAULT_CHUNK_SIZE = orig_chunk_size

    def test_03_docx_image_placement_and_no_chunk_duplication(self) -> None:
        chunker_mod = importlib.import_module("services.document-service.src.chunker")
        TextChunker = chunker_mod.TextChunker

        # 1. Verify same-page chunks do NOT duplicate page images
        long_p1 = ("Kien thuc phan ung hoa hoc dong hoc co ban. " * 35).strip()
        long_p2 = ("Cac yeu to anh huong toc do phan ung nhu nong do va nhiet do. " * 35).strip()
        pages = [
            {
                "page_number": 1,
                "text": long_p1 + "\n[HÌNH VẼ: Hinh 1.1 So do va cham phan tu]",
                "images": [
                    {"id": "im-1", "caption": "Hinh 1.1 So do va cham phan tu", "page_pos_ratio": 0.85},
                    {"id": "im-2", "caption": "Bieu do nang luong hoat hoa", "page_pos_ratio": 0.1},
                ],
            },
            {
                "page_number": 2,
                "text": long_p2,
                "images": [
                    {"id": "im-3", "caption": "Bang hang so k", "page_pos_ratio": 0.5},
                ],
            },
        ]
        chunks, _ = TextChunker.chunk_by_semantic_blocks(pages, "tb-img-pos", max_chunk_chars=600, min_chunk_chars=80, overlap=60)
        self.assertGreaterEqual(len(chunks), 3)

        # Each image ID must appear at most ONCE across ALL chunks!
        seen_counts: Dict[str, int] = {}
        for ch in chunks:
            for im in ch.get("images") or []:
                seen_counts[im["id"]] = seen_counts.get(im["id"], 0) + 1
        self.assertEqual(seen_counts, {"im-1": 1, "im-2": 1, "im-3": 1})

        # 2. Verify _pack_blocks_into_pseudo_pages distributes blocks cleanly for DOCX placement
        parser_mod = importlib.import_module("services.document-service.src.parser")
        blocks = [("Doan van ban hoc thuat mau so " + str(i) + " " + ("chu " * 40)).strip() for i in range(18)]
        blk_map: Dict[int, tuple] = {}
        pseudo_pages = parser_mod.DocumentParser._pack_blocks_into_pseudo_pages(blocks, target_words=200, block_page_map_out=blk_map)
        self.assertGreaterEqual(len(pseudo_pages), 3)
        self.assertEqual(blk_map[0][0], 1)
        self.assertGreater(blk_map[17][0], 1)


if __name__ == "__main__":
    unittest.main()
