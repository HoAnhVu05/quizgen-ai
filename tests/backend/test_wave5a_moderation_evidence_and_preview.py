# -*- coding: utf-8 -*-
"""Wave 5A regression tests: moderation evidence v2, visual origin page regex, quarantine path resolution & stream media types."""

from __future__ import annotations

import base64
import importlib
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_SVC_DIR = REPO_ROOT / "services" / "document-service"
DOC_SRC = DOC_SVC_DIR / "src"
SHARED_DIR = REPO_ROOT / "shared"

for _p in (str(REPO_ROOT), str(SHARED_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _load_doc_pkg(pkg_name: str):
    _cleanup_pkg(pkg_name)
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(DOC_SRC)]
    pkg.__package__ = pkg_name
    sys.modules[pkg_name] = pkg
    return pkg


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


class TestWave5AModerationEvidenceAndPreview(unittest.TestCase):
    def test_nsfw_guard_origin_page_regex_and_gemini_safety_block_evidence(self):
        pkg = "doc_w5a_nsfw"
        _load_doc_pkg(pkg)
        try:
            nsfw = importlib.import_module(f"{pkg}.nsfw_guard")
            import io as _io
            from PIL import Image as _Image
            _buf = _io.BytesIO()
            _Image.new("RGB", (16, 16), (120, 100, 90)).save(_buf, format="JPEG", quality=80)
            fake_jpeg = _buf.getvalue()
            items = [
                {"id": "i1", "origin": "figures/pdf_p_0005_fig1.png", "jpeg_bytes": fake_jpeg},
                {"id": "i2", "origin": "page_12_img0.jpg", "jpeg_bytes": fake_jpeg},
                {"id": "i3", "origin": "tmp1.png", "jpeg_bytes": fake_jpeg},
                {"id": "i4", "origin": "zip123.jpg", "jpeg_bytes": fake_jpeg},
            ]
            scores = {"i1": 0.91, "i2": 0.88, "i3": 0.77, "i4": 0.76}
            thumbs = nsfw._build_violating_thumbs(items, scores, [1, 2, 3, 4])
            self.assertEqual(thumbs[0]["page"], 5)
            self.assertEqual(thumbs[1]["page"], 12)
            self.assertIsNone(thumbs[2]["page"])
            self.assertIsNone(thumbs[3]["page"])

            # Gemini SAFETY block must still return violatingCells and violatingImageThumbs
            with patch.object(nsfw, "_safe_get_moderation_policy", return_value={"nsfw_guard_enabled": True, "ai_moderation_enabled": True}), \
                 patch.object(nsfw, "_score_images_via_rag_onnx", return_value=("nudenet_onnx", {"i1": 0.82, "i2": 0.79, "i3": 0.2, "i4": 0.1}, {})), \
                 patch.object(nsfw, "_load_gemini_keys", return_value=["fake-key"]), \
                 patch.object(nsfw, "build_contact_sheet_grids", return_value=[b"grid-jpeg"]), \
                 patch.object(nsfw, "iter_gemini_generate_responses", return_value=[{"promptFeedback": {"blockReason": "SAFETY"}, "candidates": []}]):
                res = nsfw._screen_prepared_items(items, filename="suspect.pdf", skip_ai=False)

            self.assertFalse(res["passed"])
            self.assertEqual(res["violatingCells"], [1, 2])
            self.assertEqual(len(res["violatingImageThumbs"]), 2)
            self.assertEqual(res["violatingImageThumbs"][0]["page"], 5)
            self.assertEqual(res["violatingImageThumbs"][1]["page"], 12)
        finally:
            _cleanup_pkg(pkg)

    def test_worker_queue_swap_persists_v2_evidence_and_avoids_double_prefix(self):
        pkg = "doc_w5a_swap"
        _load_doc_pkg(pkg)
        tmpdir = tempfile.mkdtemp(prefix="quizgen_w5a_swap_")
        try:
            swap = importlib.import_module(f"{pkg}.routers.worker_queue_swap")
            storage_dir = Path(tmpdir) / "uploads"
            quarantine_dir = storage_dir / "quarantine"
            storage_dir.mkdir(parents=True)
            quarantine_dir.mkdir(parents=True)

            # Case 1: Text reject preserves canonical v2 evidence + strikeNotice + totalPages
            src_file = storage_dir / "tb-99_badbook.pdf"
            src_file.write_bytes(b"%PDF-1.4\n%%EOF\n")
            fake_db = MagicMock()
            fake_db.execute.return_value.scalar_one_or_none.return_value = None
            fake_job = MagicMock(id="wj-1", worker_id="w1", lease_token="lt", run_id="r1", attempts=1, bundle_path=None)
            fake_doc = MagicMock(id="tb-99", name="badbook.pdf", user_id="u1", total_pages=10, file_path=str(src_file), file_hash="abc")
            fake_wq = MagicMock()
            fake_wq.screen_document_stratified.return_value = {
                "passed": False,
                "moderation_category": "nsfw_explicit",
                "moderation_reason": "Nội dung vi phạm tại trang 4.",
                "moderation_confidence": 94,
                "severity": "high",
                "moderation_evidence": {
                    "evidenceVersion": 2,
                    "summary": "Nội dung vi phạm tại trang 4.",
                    "strikeNotice": "",
                    "category": "nsfw_explicit",
                    "totalPages": 0,
                    "items": [{"type": "keyword", "page": 4, "tileIndex": None, "matchedTerm": "bad", "snippet": "bad text", "score": 94, "note": "Trang 4"}],
                },
            }

            with patch.object(swap, "STORAGE_DIR", storage_dir), \
                 patch.object(swap, "QUARANTINE_DIR", quarantine_dir), \
                 patch.object(swap, "_wq_mod", return_value=fake_wq), \
                 patch.object(swap, "_check_fresh_job_and_doc_validity", return_value=None), \
                 patch.object(swap, "apply_worker_patch_to_slots", return_value=[{"page_number": i, "text": "Noi dung dai tren 20 ky tu.", "images": []} for i in (1, 2, 3, 4)]), \
                 patch.object(swap, "record_violation_and_enforce", return_value={"warningMessage": "Cảnh báo +1 điểm vi phạm (tổng 24h: 1)."}), \
                 patch.object(swap, "_promote_healthy_sibling"), \
                 patch.object(swap, "_delete_extracted_images"), \
                 patch.object(swap, "cleanup_worker_artifacts"), \
                 patch.object(swap.cache, "clear_document_cache"):
                out = swap._atomic_zero_downtime_swap_and_moderate(
                    db=fake_db, job=fake_job, doc=fake_doc, slot_results={}, cropped_figures_map={}
                )

            self.assertEqual(out["action"], "revoked")
            saved_ev = json.loads(fake_doc.moderation_evidence_json)
            self.assertEqual(saved_ev["evidenceVersion"], 2)
            self.assertEqual(saved_ev["totalPages"], 4)
            self.assertIn("Cảnh báo", saved_ev["strikeNotice"])
            self.assertEqual(saved_ev["items"][0]["page"], 4)
            # Quarantine move must NOT double-prefix tb-99_tb-99_
            q_files = [p.name for p in quarantine_dir.iterdir()]
            self.assertEqual(q_files, ["tb-99_badbook.pdf"])

            # Case 2: NSFW image reject without pre-built moderation_evidence builds v2 via build_moderation_evidence
            src_file2 = storage_dir / "tb-100_nsfw.pdf"
            src_file2.write_bytes(b"%PDF-1.4\n%%EOF\n")
            fake_doc2 = MagicMock(id="tb-100", name="nsfw.pdf", user_id="u1", total_pages=5, file_path=str(src_file2), file_hash="def")
            fake_wq2 = MagicMock()
            fake_wq2.screen_document_stratified.return_value = {"passed": True}
            fake_wq2.screen_raw_image_blobs.return_value = {
                "passed": False,
                "moderation_category": "nsfw_explicit",
                "moderation_reason": "Ảnh phản cảm ở ô #2.",
                "moderation_confidence": 92,
                "violatingCells": [2],
                "violatingImageThumbs": [{"tileIndex": 2, "page": 3, "score": 92, "thumbnailBase64": "AAAA"}],
                "engine": "nudenet_onnx+gemini_contact_sheet",
            }

            with patch.object(swap, "STORAGE_DIR", storage_dir), \
                 patch.object(swap, "QUARANTINE_DIR", quarantine_dir), \
                 patch.object(swap, "_wq_mod", return_value=fake_wq2), \
                 patch.object(swap, "_check_fresh_job_and_doc_validity", return_value=None), \
                 patch.object(swap, "apply_worker_patch_to_slots", return_value=[{"page_number": 1, "text": "Noi dung dai tren 20 ky tu.", "images": []}]), \
                 patch.object(swap, "record_violation_and_enforce", return_value={}), \
                 patch.object(swap, "_promote_healthy_sibling"), \
                 patch.object(swap, "_delete_extracted_images"), \
                 patch.object(swap, "cleanup_worker_artifacts"), \
                 patch.object(swap.cache, "clear_document_cache"):
                out2 = swap._atomic_zero_downtime_swap_and_moderate(
                    db=fake_db, job=fake_job, doc=fake_doc2, slot_results={}, cropped_figures_map={"fig.png": b"img"}
                )

            self.assertEqual(out2["action"], "revoked")
            saved_ev2 = json.loads(fake_doc2.moderation_evidence_json)
            self.assertEqual(saved_ev2["evidenceVersion"], 2)
            self.assertEqual(saved_ev2["items"][0]["type"], "visual_image")
            self.assertEqual(saved_ev2["items"][0]["tileIndex"], 2)
            self.assertEqual(saved_ev2["items"][0]["page"], 3)
            self.assertEqual(saved_ev2["items"][0]["thumbnailBase64"], "AAAA")
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
            _cleanup_pkg(pkg)

    def test_moderation_evidence_migrates_legacy_worker_json_and_backfills_page(self):
        pkg = "doc_w5a_ev"
        _load_doc_pkg(pkg)
        tmpdir = tempfile.mkdtemp(prefix="quizgen_w5a_ev_")
        try:
            ev_mod = importlib.import_module(f"{pkg}.moderation_evidence")
            vis_mod = importlib.import_module(f"{pkg}.moderation_evidence_visual")

            # Regex check
            self.assertEqual(vis_mod._parse_origin_page({"origin": "figures/pdf_p_0005_fig1.png"}), 5)
            self.assertEqual(vis_mod._parse_origin_page({"origin": "page_12_img0.jpg"}), 12)
            self.assertEqual(vis_mod._parse_origin_page({"origin": "page-7.jpg"}), 7)
            self.assertIsNone(vis_mod._parse_origin_page({"origin": "tmp1.png"}))

            # Legacy worker JSON migration + page backfill on already-thumbnailed PDF item
            fake_pdf = Path(tmpdir) / "doc1_book.pdf"
            fake_pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
            doc = types.SimpleNamespace(
                id="doc1",
                name="book.pdf",
                total_pages=10,
                moderation_category="nsfw_explicit",
                moderation_confidence=91,
                moderation_reason="Phát hiện ảnh nhạy cảm.",
                error_message="",
                file_hash=None,
                moderation_evidence_json=json.dumps({
                    "violatingCells": [1],
                    "violatingImageThumbs": [{"tileIndex": 1, "page": None, "score": 91, "thumbnailBase64": base64.b64encode(b"thumb").decode("ascii")}],
                    "engine": "worker_post_ocr_gate",
                    "category": "nsfw_explicit",
                    "reason": "Ảnh vi phạm ô #1.",
                }),
            )
            fake_img = {"id": "img1", "origin": "figures/pdf_p_0005_fig1.png", "jpeg_bytes": b""}
            with patch.object(vis_mod, "_extract_sorted_images", return_value=([fake_img], [fake_img], True, {"img1": 0.91})):
                res = ev_mod.resolve_fallback_evidence(doc, phys_path=fake_pdf, db=None)

            self.assertEqual(res["evidenceVersion"], 2)
            self.assertEqual(len(res["items"]), 1)
            self.assertEqual(res["items"][0]["type"], "visual_image")
            self.assertEqual(res["items"][0]["tileIndex"], 1)
            self.assertEqual(res["items"][0]["page"], 5)
            self.assertIn("Trang 5", res["items"][0]["note"])
            self.assertEqual(res["items"][0]["thumbnailBase64"], base64.b64encode(b"thumb").decode("ascii"))
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
            _cleanup_pkg(pkg)

    def test_quarantine_evidence_cross_os_glob_and_idor(self):
        pkg = "doc_w5a_qev"
        tmpdir = tempfile.mkdtemp(prefix="quizgen_w5a_qev_")
        db_path = Path(tmpdir) / "doc.db"
        q_dir = Path(tmpdir) / "quarantine"
        s_dir = Path(tmpdir) / "uploads"
        q_dir.mkdir(parents=True)
        s_dir.mkdir(parents=True)

        env_patch = patch.dict(
            os.environ,
            {
                "DATABASE_URL": f"sqlite:///{db_path.as_posix()}",
                "SECRET_KEY": "w5a-test-secret-key-at-least-32bytes",
                "INTERNAL_GATEWAY_SECRET": "w5a-gw-secret",
                "ENVIRONMENT": "production",
                "ALLOW_MOCK_AUTH": "false",
                "QUANTA_DISABLE_REDIS": "1",
            },
            clear=False,
        )
        env_patch.start()
        _load_doc_pkg(pkg)
        try:
            db_mod = importlib.import_module(f"{pkg}.database")
            models_mod = importlib.import_module(f"{pkg}.models")
            auth_mod = importlib.import_module(f"{pkg}.auth")
            qev_mod = importlib.import_module(f"{pkg}.routers.quarantine_evidence")

            orig_schema = models_mod.DocumentDB.__table__.schema
            models_mod.DocumentDB.__table__.schema = None
            try:
                db_mod.Base.metadata.create_all(bind=db_mod.engine, tables=[models_mod.DocumentDB.__table__])
                actual_file = q_dir / "qdoc-1_original_windows.pdf"
                actual_file.write_bytes(b"%PDF-1.4\n%%EOF\n")
                glob_file = q_dir / "qdoc-2_renamed_disk.pdf"
                glob_file.write_bytes(b"%PDF-1.4\n%%EOF\n")

                with db_mod.SessionLocal() as db:
                    db.add(models_mod.DocumentDB(
                        id="qdoc-1",
                        user_id="lec-owner",
                        name="renamed.pdf",
                        file_path=r"C:\old\win\path\qdoc-1_original_windows.pdf",
                        quarantine_path=r"D:\legacy\quarantine\qdoc-1_original_windows.pdf",
                        file_size="1 KB",
                        status="quarantined",
                        moderation_category="nsfw_explicit",
                        moderation_reason="Phát hiện vi phạm ở Trang 3.",
                        moderation_evidence_json=json.dumps({
                            "evidenceVersion": 2,
                            "summary": "Vi phạm Trang 3",
                            "strikeNotice": "",
                            "category": "nsfw_explicit",
                            "totalPages": 5,
                            "items": [{"type": "keyword", "page": 3, "tileIndex": None, "matchedTerm": "x", "snippet": "y", "score": 90, "note": "Trang 3"}],
                        }),
                    ))
                    db.add(models_mod.DocumentDB(
                        id="qdoc-2",
                        user_id="lec-owner",
                        name="different_display_name.pdf",
                        file_path="/missing/nowhere.pdf",
                        quarantine_path="/missing/q_nowhere.pdf",
                        file_size="1 KB",
                        status="quarantined",
                    ))
                    db.commit()

                current_user = {"uid": "lec-owner", "info": {"id": "lec-owner", "user_id": "lec-owner", "role": "lecturer", "email": "owner@ut.edu.vn"}}
                app = FastAPI()
                app.include_router(qev_mod.router)
                app.dependency_overrides[auth_mod.get_current_user_id] = lambda: current_user["uid"]
                app.dependency_overrides[auth_mod.get_optional_user_info] = lambda: current_user["info"]
                client = TestClient(app)

                with patch.object(qev_mod, "QUARANTINE_DIR", q_dir), patch.object(qev_mod, "STORAGE_DIR", s_dir):
                    # Owner gets 200 with hasPhysicalFile=True & page 3 item
                    r1 = client.get("/qdoc-1/moderation-evidence")
                    self.assertEqual(r1.status_code, 200)
                    body = r1.json()
                    self.assertTrue(body["hasPhysicalFile"])
                    self.assertEqual(body["evidence"]["items"][0]["page"], 3)

                    # Fallback glob matches qdoc-2_renamed_disk.pdf
                    with db_mod.SessionLocal() as db:
                        d2 = db.query(models_mod.DocumentDB).filter_by(id="qdoc-2").one()
                        resolved = qev_mod._resolve_doc_physical_file(d2)
                        self.assertEqual(resolved, glob_file)

                    # IDOR: unrelated lecturer must receive 403
                    current_user["uid"] = "lec-other"
                    current_user["info"] = {"id": "lec-other", "user_id": "lec-other", "role": "lecturer", "email": "other@ut.edu.vn"}
                    r_idor = client.get("/qdoc-1/moderation-evidence")
                    self.assertEqual(r_idor.status_code, 403)
            finally:
                models_mod.DocumentDB.__table__.schema = orig_schema
        finally:
            _cleanup_pkg(pkg)
            env_patch.stop()
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_doc_read_detail_uses_physical_extension_for_media_type(self):
        pkg = "doc_w5a_dl"
        tmpdir = tempfile.mkdtemp(prefix="quizgen_w5a_dl_")
        db_path = Path(tmpdir) / "doc.db"
        env_patch = patch.dict(
            os.environ,
            {
                "DATABASE_URL": f"sqlite:///{db_path.as_posix()}",
                "SECRET_KEY": "w5a-test-secret-key-at-least-32bytes",
                "INTERNAL_GATEWAY_SECRET": "w5a-gw-secret",
                "ENVIRONMENT": "production",
                "ALLOW_MOCK_AUTH": "false",
                "QUANTA_DISABLE_REDIS": "1",
            },
            clear=False,
        )
        env_patch.start()
        _load_doc_pkg(pkg)
        try:
            db_mod = importlib.import_module(f"{pkg}.database")
            models_mod = importlib.import_module(f"{pkg}.models")
            auth_mod = importlib.import_module(f"{pkg}.auth")
            detail_mod = importlib.import_module(f"{pkg}.routers.doc_read_detail")

            orig_schema = models_mod.DocumentDB.__table__.schema
            models_mod.DocumentDB.__table__.schema = None
            try:
                db_mod.Base.metadata.create_all(bind=db_mod.engine, tables=[models_mod.DocumentDB.__table__])
                pdf_path = Path(tmpdir) / "doc-1_toan.pdf"
                pdf_path.write_bytes(b"%PDF-1.4\n%%EOF\n")
                txt_path = Path(tmpdir) / "doc-2_notes.txt"
                txt_path.write_text("Ghi chú bài giảng", encoding="utf-8")

                with db_mod.SessionLocal() as db:
                    db.add(models_mod.DocumentDB(
                        id="doc-1", user_id="lec-owner", name="Giáo trình Toán",
                        file_path=str(pdf_path), file_size="1 KB", status="ready",
                    ))
                    db.add(models_mod.DocumentDB(
                        id="doc-2", user_id="lec-owner", name="Ghi chú.txt",
                        file_path=str(txt_path), file_size="1 KB", status="ready",
                    ))
                    db.commit()

                app = FastAPI()
                app.include_router(detail_mod.router)
                app.dependency_overrides[auth_mod.get_optional_user_info] = lambda: {"id": "lec-owner", "user_id": "lec-owner", "role": "lecturer"}
                client = TestClient(app)

                r_pdf = client.get("/doc-1/stream")
                self.assertEqual(r_pdf.status_code, 200)
                self.assertTrue(r_pdf.headers.get("content-type", "").startswith("application/pdf"))

                r_txt = client.get("/doc-2/stream")
                self.assertEqual(r_txt.status_code, 200)
                self.assertIn("text/plain", r_txt.headers.get("content-type", ""))
            finally:
                models_mod.DocumentDB.__table__.schema = orig_schema
        finally:
            _cleanup_pkg(pkg)
            env_patch.stop()
            shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
