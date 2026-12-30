# -*- coding: utf-8 -*-
"""
Unit & Integration Tests for:
- `run_id` stale-thread fencing (Cancel -> Retry race fix)
- PDF `page.annots()` browser pen ink detection
- 100% unique embedded image NSFW ONNX + 3x3 Contact Sheet Gemini Vision
- Cross-format SimHash/Shingle helpers
- Media slot anchors (`raw_pages_slots.json`), `bundle.zip`, Multi-Worker Atomic Claim / Lease Fencing / Heartbeat Abort
- Zero-Downtime Atomic Swap (`silent_reindex=True` + `/prune-except`) & Post-OCR Revocation
- Library Textbook User Report (`!`) & Admin Quarantine Revoke
"""

from __future__ import annotations

import importlib
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from typing import Optional
from unittest.mock import patch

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


_HAS_FASTAPI = _has_real_pkg("fastapi", "BackgroundTasks")
_HAS_HTTPX = _has_real_pkg("httpx", "Client")
_HAS_FITZ = _has_real_pkg("fitz", "open")
_HAS_PIL = _has_real_pkg("PIL.Image", "new")


class TestWorkerNsfwAnnotsAndReports(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.TemporaryDirectory()
        tmp_path = Path(cls._tmpdir.name)
        cls._orig_env = {
            "DATABASE_URL": os.environ.get("DATABASE_URL"),
            "RAG_PERSIST_DIR": os.environ.get("CHROMA_PERSIST_DIR"),
        }
        os.environ["DATABASE_URL"] = f"sqlite:///{(tmp_path / 'test_worker_docs.db').as_posix()}"

        cls.doc_cache_mod = importlib.import_module("services.document-service.src.cache")
        cls.doc_models = importlib.import_module("services.document-service.src.models")
        cls.doc_db = importlib.import_module("services.document-service.src.database")
        cls.bundle_builder = importlib.import_module("services.document-service.src.bundle_builder")
        cls.nsfw_guard = importlib.import_module("services.document-service.src.nsfw_guard")
        cls.visual_scan_gate = importlib.import_module("services.document-service.src.visual_scan_gate")
        cls.text_fp = importlib.import_module("services.document-service.src.text_fingerprint")

        cls.worker_queue = None
        cls.reports_router = None
        cls.doc_main = None
        if _HAS_FASTAPI and _HAS_HTTPX:
            cls.worker_queue = importlib.import_module("services.document-service.src.routers.worker_queue")
            cls.reports_router = importlib.import_module("services.document-service.src.routers.reports")
            cls.doc_main = importlib.import_module("services.document-service.src.main")

        # Cô lập in-memory cache nếu test trước đó gắn MagicMock vào redis
        c_inst = cls.doc_cache_mod.cache
        if c_inst.client is not None and type(c_inst.client).__name__ == "MagicMock":
            c_inst.client = None
            c_inst.is_connected = False

        cls.doc_models.Base.metadata.create_all(bind=cls.doc_db.engine)

    @classmethod
    def tearDownClass(cls) -> None:
        for k, v in cls._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        try:
            cls._tmpdir.cleanup()
        except Exception:
            pass

    def test_01_run_id_fencing_blocks_stale_progress_overwrite(self) -> None:
        cache = self.doc_cache_mod.cache
        doc_id = "tb-race-001"
        cache.set_active_run_id(doc_id, "run_old_111")
        ok_old = cache.set_upload_progress(doc_id, progress=85, status="embedding", stage="rag", run_id="run_old_111")
        self.assertTrue(ok_old)

        # User clicks Retry -> new run_id issued
        cache.set_active_run_id(doc_id, "run_new_222")
        self.assertTrue(cache.is_run_stale_or_cancelled(doc_id, "run_old_111"))
        self.assertFalse(cache.is_run_stale_or_cancelled(doc_id, "run_new_222"))

        cache.set_upload_progress(doc_id, progress=15, status="screening", stage="retry", run_id="run_new_222")
        # Late write from stale thread MUST be ignored
        stale_write = cache.set_upload_progress(doc_id, progress=92, status="embedding", stage="stale_rag", run_id="run_old_111")
        self.assertFalse(stale_write)
        cur = cache.get_upload_progress(doc_id)
        self.assertEqual(cur["status"], "screening")
        self.assertEqual(cur["progress"], 15)

    def test_02_pdf_browser_ink_annotation_detected_and_rendered(self) -> None:
        if not (_HAS_FITZ and _HAS_PIL):
            self.skipTest("PyMuPDF (fitz) and Pillow required for PDF ink annotation test")
        import fitz

        doc = fitz.open()
        page = doc.new_page(width=595, height=842)
        page.insert_text((72, 72), "Giáo trình Giải tích 1 - Chương 1: Giới hạn hàm số liên tục và đạo hàm cơ bản.")
        page.add_ink_annot([[(100, 200), (240, 280), (160, 350)]])
        pdf_bytes = doc.tobytes()
        doc.close()

        prof = self.visual_scan_gate.inspect_pdf_ocr_and_visual_profile(pdf_bytes)
        self.assertEqual(prof["annotPageIndices"], [0])
        self.assertGreaterEqual(len(prof["thumbnailsJpeg"]), 1)

    def test_03_nsfw_100pct_no_40_cap_and_3x3_contact_sheet_grid(self) -> None:
        if not _HAS_PIL:
            self.skipTest("Pillow required for NSFW 3x3 contact sheet test")
        from PIL import Image, ImageDraw

        # Build DOCX with 55 unique images (> 40)
        z_buf = io.BytesIO()
        with zipfile.ZipFile(z_buf, "w") as zf:
            for i in range(55):
                im = Image.new("RGB", (140, 140), (i * 4 % 250, (i * 9) % 250, (i * 15) % 250))
                dr = ImageDraw.Draw(im)
                dr.text((12, 12), f"img-{i}", fill=(255, 255, 255))
                b_io = io.BytesIO()
                im.save(b_io, format="PNG")
                zf.writestr(f"word/media/image{i + 1}.png", b_io.getvalue())
            zf.writestr("[Content_Types].xml", "<Types></Types>")

        items = self.nsfw_guard.extract_all_unique_images(z_buf.getvalue(), ext="docx")
        self.assertEqual(len(items), 55)

        grids = self.nsfw_guard.build_contact_sheet_grids([it["rgb"] for it in items[:25]], grid_cols=3, grid_rows=3, cell_size=240, max_grids=3)
        self.assertEqual(len(grids), 3)
        for g in grids:
            with Image.open(io.BytesIO(g)) as gim:
                self.assertEqual(gim.format, "JPEG")
                self.assertGreaterEqual(gim.width, 700)

        # Mock ONNX flagging img_52 (> 40th image!) and Gemini confirming violation on contact sheet
        mock_scores = {f"img_{i}": (0.88 if i == 52 else 0.02) for i in range(1, 56)}
        with (
            patch.object(
                self.nsfw_guard,
                "_score_images_via_rag_onnx",
                return_value=("nudenet_onnx", mock_scores, {"img_52": ["FEMALE_BREAST_EXPOSED:0.88"]}),
            ),
            patch.object(self.nsfw_guard, "_load_gemini_keys", return_value=["dummy-key"]),
            patch.object(
                self.nsfw_guard,
                "iter_gemini_generate_responses",
                return_value=iter([
                    {
                        "candidates": [{
                            "content": {
                                "parts": [{
                                    "text": json.dumps({
                                        "passed": False,
                                        "violating_cells": [1],
                                        "category": "nsfw_explicit",
                                        "confidence": 96,
                                        "reason_vi": "Phát hiện ảnh nhạy cảm 18+ dán lén ở cuối tài liệu.",
                                    })
                                }]
                            }
                        }]
                    }
                ]),
            ),
        ):
            res = self.nsfw_guard.screen_embedded_images_safety(z_buf.getvalue(), ext="docx", filename="hidden_last.docx")
            self.assertFalse(res["passed"])
            self.assertEqual(res["totalScanned"], 55)
            self.assertEqual(res["moderation_category"], "nsfw_explicit")

        # Test 2: 2D Pastel Anime image scoring 0.05 in NudeNet MUST still route to Contact Sheet
        # and block immediately if Gemini returns candidates[0].finishReason == "SAFETY"
        anime_buf = io.BytesIO()
        with zipfile.ZipFile(anime_buf, "w") as azf:
            anime_img = Image.new("RGB", (260, 260), (255, 224, 212))
            dr_a = ImageDraw.Draw(anime_img)
            dr_a.rectangle([30, 30, 230, 230], fill=(252, 214, 198))
            ab_io = io.BytesIO()
            anime_img.save(ab_io, format="PNG")
            azf.writestr("word/media/anime_1.png", ab_io.getvalue())
            # Also add a pure white diagram (should NOT be flagged when anime_skin == 0)
            diag_img = Image.new("RGB", (260, 260), (255, 255, 255))
            dr_d = ImageDraw.Draw(diag_img)
            dr_d.rectangle([60, 60, 180, 180], outline=(0, 0, 0), width=2)
            db_io = io.BytesIO()
            diag_img.save(db_io, format="PNG")
            azf.writestr("word/media/diagram_2.png", db_io.getvalue())

        with (
            patch.object(
                self.nsfw_guard,
                "_score_images_via_rag_onnx",
                return_value=("nudenet_onnx", {"img_1": 0.04, "img_2": 0.0}, {}),
            ),
            patch.object(self.nsfw_guard, "_load_gemini_keys", return_value=["dummy-key"]),
            patch.object(
                self.nsfw_guard,
                "iter_gemini_generate_responses",
                return_value=iter([
                    {"candidates": [{"finishReason": "SAFETY", "safetyRatings": [{"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "probability": "HIGH", "blocked": True}]}]}
                ]),
            ),
        ):
            res_anime = self.nsfw_guard.screen_embedded_images_safety(anime_buf.getvalue(), ext="docx", filename="anime_test.docx")
            self.assertFalse(res_anime["passed"])
            self.assertEqual(res_anime["suspiciousCount"], 1)
            self.assertEqual(res_anime["moderation_category"], "nsfw_explicit")
            self.assertIn("gemini_safety_block", res_anime["engine"])

    def test_04_bundle_multi_worker_claim_fencing_and_atomic_swap(self) -> None:
        if not (_HAS_FASTAPI and _HAS_HTTPX and _HAS_PIL and self.worker_queue is not None):
            self.skipTest("FastAPI, httpx, and Pillow required for Worker atomic swap test")
        from PIL import Image
        import fastapi  # ensure FastAPI UploadFile/HTTPException available or skip cleanly

        db = self.doc_db.SessionLocal()
        try:
            doc = self.doc_models.DocumentDB(
                id="tb-wrk-001",
                user_id="lec-1",
                name="GiaiTich_Worker.docx",
                file_path="GiaiTich_Worker.docx",
                file_size="120 KB",
                total_pages=1,
                chapters_count=1,
                status="ready",
                progress=100,
                active_run_id="run_w_1",
                worker_status="none",
                is_shared=1,
                sharing_scope="public",
            )
            db.add(doc)
            db.add(
                self.doc_models.DocumentChunkDB(
                    id="tb-wrk-001_c0001",
                    document_id="tb-wrk-001",
                    page_number=1,
                    chapter="Chương 1",
                    char_count=60,
                    text_snippet="Nội dung tạm trước khi Worker nâng cấp.",
                )
            )
            tok_res = self.worker_queue.create_worker_token(
                payload=self.worker_queue.CreateWorkerTokenRequest(name="Test GPU"),
                user_id="admin",
                user_info={"id": "admin", "role": "admin", "email": "admin@quizgen.ai"},
                db=db,
            )
            raw_tok = tok_res["token"]

            # Build fake DOCX with 1 WMF math + 1 PNG figure inside document.xml
            im = Image.new("RGB", (180, 120), (240, 248, 255))
            im_bio = io.BytesIO()
            im.save(im_bio, format="PNG")
            docx_bio = io.BytesIO()
            with zipfile.ZipFile(docx_bio, "w") as zf:
                zf.writestr("word/media/math1.wmf", b"\xd7\xcd\xc6\x9a" + b"\x00" * 500)
                zf.writestr("word/media/fig1.png", im_bio.getvalue())
                zf.writestr(
                    "word/_rels/document.xml.rels",
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    '<Relationship Id="rId1" Target="media/math1.wmf"/>'
                    '<Relationship Id="rId2" Target="media/fig1.png"/>'
                    "</Relationships>",
                )
                zf.writestr(
                    "word/document.xml",
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
                    'xmlns:v="urn:schemas-microsoft-com:vml">'
                    "<w:body>"
                    "<w:p><w:r><w:t>Định lý Pytago phát biểu như sau:</w:t></w:r>"
                    '<w:pict><v:imagedata r:id="rId1"/></w:pict></w:p>'
                    "<w:p><w:r><w:t>Hình 1.1: Mạch cầu cân bằng điện trở.</w:t></w:r>"
                    '<w:drawing><a:blip r:embed="rId2"/></w:drawing></w:p>'
                    "</w:body></w:document>",
                )

            parsed_pages = [
                {
                    "page_number": 1,
                    "text": "Định lý Pytago phát biểu như sau:\n\nHình 1.1: Mạch cầu cân bằng điện trở.\nNội dung phân tích mạch chi tiết để đảm bảo đủ ngưỡng chunk cho hệ thống trích xuất RAG.",
                    "images": [],
                }
            ]
            b_res = self.bundle_builder.build_and_save_worker_bundle(
                document_id="tb-wrk-001",
                run_id="run_w_1",
                ext="docx",
                file_bytes=docx_bio.getvalue(),
                parsed_pages=parsed_pages,
                scan_language="vi",
            )
            self.assertTrue(b_res["hasBundle"])
            self.assertEqual(b_res["totalSlots"], 2)

            job = self.worker_queue.enqueue_worker_upgrade_job(
                db=db,
                document_id="tb-wrk-001",
                run_id="run_w_1",
                bundle_path=b_res["bundlePath"],
                scan_language="vi",
                total_slots=b_res["totalSlots"],
            )

            # Worker A claims job; Worker B gets empty!
            claim_a = self.worker_queue.worker_claim_next_job(
                payload=self.worker_queue.WorkerClaimRequest(worker_id="wrk-A", hostname="PC-A", device_type="cuda", gpu_name="GTX 1050 Ti", vram_mb=4096, cpu_cores=12),
                x_worker_token=raw_tok,
                db=db,
            )
            self.assertEqual(claim_a["status"], "claimed")
            claim_b = self.worker_queue.worker_claim_next_job(
                payload=self.worker_queue.WorkerClaimRequest(worker_id="wrk-B", hostname="PC-B", device_type="cpu", cpu_cores=8),
                x_worker_token=raw_tok,
                db=db,
            )
            self.assertEqual(claim_b["status"], "empty")

            lease_tok = claim_a["job"]["leaseToken"]

            # Test Heartbeat reports active non-abort
            hb = self.worker_queue.worker_heartbeat(
                payload=self.worker_queue.WorkerHeartbeatRequest(
                    worker_id="wrk-A", device_type="cuda", current_job_id=job.id, lease_token=lease_tok, progress=55, stage="ocr"
                ),
                x_worker_token=raw_tok,
                db=db,
            )
            self.assertFalse(hb["abortCurrentJob"])

            # Prepare result_bundle.zip with slot patches
            res_z = io.BytesIO()
            with zipfile.ZipFile(res_z, "w") as rz:
                rz.writestr(
                    "results.json",
                    json.dumps({
                        "slots": {
                            "docx_s001": {"resultType": "latex", "text": "$a^2 + b^2 = c^2$"},
                            "docx_s002": {
                                "resultType": "figure",
                                "text": "",
                                "figures": [{
                                    "file": "figures/fig1_clean.png",
                                    "caption": "Hình 1.1: Mạch cầu cân bằng điện trở",
                                    "labels": "R1, R2, R3, R4, U",
                                    "width": 180,
                                    "height": 120,
                                }],
                            },
                        }
                    }, ensure_ascii=False),
                )
                rz.writestr("figures/fig1_clean.png", im_bio.getvalue())

            rag_calls = []

            class _FakeResp:
                status_code = 200
                text = "ok"

            class _FakeHttpx:
                def __init__(self, *a, **kw):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False

                def post(self, url, headers=None, json=None):
                    rag_calls.append((url, json))
                    return _FakeResp()

            with (
                patch.object(self.worker_queue, "screen_document_stratified", return_value={"passed": True}),
                patch.object(self.worker_queue.httpx, "Client", _FakeHttpx),
            ):
                swap_out = self.worker_queue._atomic_zero_downtime_swap_and_moderate(
                    db=db,
                    job=db.query(self.doc_models.WorkerUpgradeJobDB).filter_by(id=job.id).first(),
                    doc=db.query(self.doc_models.DocumentDB).filter_by(id="tb-wrk-001").first(),
                    slot_results=json.loads(zipfile.ZipFile(io.BytesIO(res_z.getvalue())).read("results.json"))["slots"],
                    cropped_figures_map={"figures/fig1_clean.png": im_bio.getvalue()},
                )
            self.assertEqual(swap_out["action"], "upgraded")
            # Ensure silent_reindex=True and prune-except called AFTER /index-chunks!
            self.assertTrue(any("/index-chunks" in u and body.get("silent_reindex") is True and body.get("replace_existing") is False for u, body in rag_calls))
            self.assertTrue(any("/prune-except" in u and len(body.get("keep_ids") or []) >= 1 for u, body in rag_calls))

            # Verify DB chunk has LaTeX injected cleanly at exact slot position AND cropped image attached!
            new_chunks = db.query(self.doc_models.DocumentChunkDB).filter_by(document_id="tb-wrk-001").all()
            self.assertGreaterEqual(len(new_chunks), 1)
            combined_txt = "\n".join(c.text_snippet for c in new_chunks)
            self.assertIn("$a^2 + b^2 = c^2$", combined_txt)
            self.assertNotIn("[[MEDIA_SLOT:", combined_txt)
            self.assertTrue(any(c.images_json for c in new_chunks))

            # Verify Admin download-kit zip packages full auto-bootstrap scripts + token
            from types import SimpleNamespace
            fake_req = SimpleNamespace(headers={"host": "quizgen.test", "x-forwarded-proto": "https"}, url=SimpleNamespace(scheme="https"))
            kit_resp = self.worker_queue.download_worker_kit_zip(
                request=fake_req,
                token_name="Kit Check",
                server_url=None,
                user_id="admin",
                user_info={"id": "admin", "role": "admin", "email": "admin@quizgen.ai"},
                db=db,
            )
            with zipfile.ZipFile(io.BytesIO(kit_resp.body)) as kzip:
                k_names = set(kzip.namelist())
                self.assertIn("quizgen_worker.py", k_names)
                self.assertIn("start_worker.bat", k_names)
                self.assertIn("start_worker.sh", k_names)
                self.assertIn("worker_config.json", k_names)
                bat_text = kzip.read("start_worker.bat").decode("utf-8")
                self.assertIn("rapid_latex_ocr", bat_text)
                self.assertIn("paddleocr", bat_text)
                self.assertIn("paddle", bat_text)
                self.assertIn(".venv", bat_text)
                self.assertIn("PIP_NO_CACHE_DIR=1", bat_text)
                self.assertIn("PIP_PREFER_BINARY=1", bat_text)
                self.assertIn("PY_BIN", bat_text)
                self.assertIn("PADDLE_PDX_CACHE_HOME", bat_text)
                self.assertNotIn("|| (", bat_text)
                self.assertNotIn("(khong chiem o C)", bat_text)
                sh_text = kzip.read("start_worker.sh").decode("utf-8")
                self.assertIn(".venv/bin/python", sh_text)
                self.assertIn("PIP_NO_CACHE_DIR=1", sh_text)
                readme_text = kzip.read("README_WORKER.txt").decode("utf-8")
                self.assertIn(".venv", readme_text)
                self.assertIn("worker_config.json", readme_text)
                req_text = kzip.read("requirements_worker.txt").decode("utf-8")
                self.assertIn("rapid-latex-ocr>=0.0.9", req_text)
                self.assertIn("numpy>=2.0.0,<2.4.0; python_version >= \"3.13\"", req_text)
        finally:
            db.close()

    def test_05_library_report_and_admin_quarantine_revoke(self) -> None:
        if not (_HAS_FASTAPI and self.reports_router is not None):
            self.skipTest("FastAPI required for library reports router test")
        db = self.doc_db.SessionLocal()
        try:
            doc = self.doc_models.DocumentDB(
                id="tb-rep-001",
                user_id="lec-2",
                name="TaiLieuCoLoi.pdf",
                file_path="TaiLieuCoLoi.pdf",
                file_size="50 KB",
                total_pages=10,
                chapters_count=2,
                status="ready",
                progress=100,
                is_shared=1,
                sharing_scope="public",
            )
            db.add(doc)
            db.commit()

            rep = self.reports_router.report_library_document(
                document_id="tb-rep-001",
                payload=self.reports_router.CreateDocumentReportRequest(
                    category="font_or_math_error",
                    reason="Trang 4 bị vỡ toàn bộ công thức tích phân.",
                    pageHint="Trang 4",
                ),
                user_id="lec-99",
                user_info={"id": "lec-99", "email": "rep@uth.edu.vn", "name": "GV Report"},
                db=db,
            )
            rep_id = rep["report"]["id"]
            listed = self.reports_router.list_document_reports(
                status_filter="open",
                user_id="admin",
                user_info={"id": "admin", "role": "admin", "email": "admin@quizgen.ai"},
                db=db,
            )
            self.assertGreaterEqual(listed["openCount"], 1)

            with patch.object(self.reports_router, "_wipe_rag_and_cache") as mock_wipe:
                res = self.reports_router.resolve_document_report(
                    report_id=rep_id,
                    payload=self.reports_router.ResolveDocumentReportRequest(
                        action="quarantine_revoke",
                        adminNote="Thu hồi để kiểm tra",
                    ),
                    user_id="admin",
                    user_info={"id": "admin", "role": "admin", "email": "admin@quizgen.ai"},
                    db=db,
                )
            self.assertEqual(res["report"]["status"], "resolved_quarantined")
            mock_wipe.assert_called_once_with("tb-rep-001")
            db.refresh(doc)
            self.assertEqual(doc.is_shared, 0)
            self.assertEqual(doc.status, "quarantined")
        finally:
            db.close()

    def test_06_cross_format_word_to_pdf_duplicate_blocked(self) -> None:
        if not (_HAS_FASTAPI and _HAS_FITZ and self.doc_main is not None):
            self.skipTest("FastAPI and PyMuPDF (fitz) required for cross-format duplicate pipeline test")
        import fitz

        shared_text = (
            "Chương 1: Tổng quan về hệ thống điều khiển tuyến tính và đáp ứng tần số. "
            "Hệ thống ổn định BIBO khi và chỉ khi mọi điểm cực của hàm truyền đạt nằm bên trái trục ảo mặt phẳng phức s. "
            "Phương pháp quỹ đạo nghiệm số và biểu đồ Bode cho phép đánh giá độ dự trữ biên và độ dự trữ pha chính xác trong kỹ thuật điện tử."
        )
        fp = self.text_fp.build_text_fingerprint(shared_text)
        self.assertTrue(fp.get("simhash"))

        db = self.doc_db.SessionLocal()
        try:
            existing_word = self.doc_models.DocumentDB(
                id="tb-dup-word",
                user_id="lec-dup",
                name="GiaoTrinh_Goc.docx",
                file_path="GiaoTrinh_Goc.docx",
                file_size="80 KB",
                file_hash="hash_docx_111",
                total_pages=5,
                chapters_count=1,
                status="ready",
                progress=100,
                text_simhash=fp["simhash"],
                text_shingles=fp["shingles"],
                lineage_id="tb-dup-word",
            )
            pdf_doc = self.doc_models.DocumentDB(
                id="tb-dup-pdf",
                user_id="lec-dup",
                name="GiaoTrinh_XuatPDF.pdf",
                file_path=str(Path(self._tmpdir.name) / "tb-dup-pdf.pdf"),
                file_size="90 KB",
                file_hash="hash_pdf_222",
                status="screening",
                progress=15,
                active_run_id="run_dup_pdf",
                lineage_id="tb-dup-pdf",
            )
            db.add(existing_word)
            db.add(pdf_doc)
            db.commit()

            pdf_obj = fitz.open()
            pg = pdf_obj.new_page()
            pg.insert_text((50, 72), shared_text)
            pdf_file = Path(self._tmpdir.name) / "tb-dup-pdf.pdf"
            pdf_file.write_bytes(pdf_obj.tobytes())
            pdf_obj.close()

            with (
                patch.object(self.doc_main, "check_structural_gate", return_value={"passed": True}),
                patch.object(self.doc_main, "screen_fast_pre_ocr_gate", return_value={"passed": True, "profile": {"total_chars": len(shared_text)}}),
                patch.object(self.doc_main, "screen_embedded_images_safety", return_value={"passed": True}),
                patch.object(self.doc_main.DocumentParser, "parse_pdf", return_value=[{"page_number": 1, "text": shared_text, "images": []}]),
            ):
                self.doc_main.process_document_pipeline(
                    document_id="tb-dup-pdf",
                    file_path=str(pdf_file),
                    filename="GiaoTrinh_XuatPDF.pdf",
                    ext="pdf",
                    user_id="lec-dup",
                    skip_ai_metadata=True,
                    skip_screening=False,
                    run_id="run_dup_pdf",
                )

            db.expire_all()
            updated = db.query(self.doc_models.DocumentDB).filter_by(id="tb-dup-pdf").first()
            self.assertEqual(updated.status, "awaiting_lineage_confirm")
            self.assertTrue(pdf_file.exists())
            self.assertTrue(updated.similar_meta_json)
            sim_meta = json.loads(updated.similar_meta_json)
            self.assertEqual(sim_meta.get("matchedDocId"), "tb-dup-word")
            self.assertEqual(sim_meta.get("matchedDocName"), "GiaoTrinh_Goc.docx")
            self.assertGreaterEqual(float(sim_meta.get("similarityPct") or 0), 75.0)
        finally:
            db.close()

    def test_07_worker_layout_figure_crop_and_title_heading(self) -> None:
        try:
            import paddle  # noqa: F401
            import paddleocr  # noqa: F401
            import rapid_latex_ocr  # noqa: F401
        except ImportError:
            self.skipTest("paddle/paddleocr/rapid_latex_ocr required for GPU Worker live layout+OCR test")
        from PIL import Image, ImageDraw
        import importlib.util

        w_path = ROOT_DIR / "services" / "document-service" / "src" / "worker_kit" / "quizgen_worker.py"
        spec = importlib.util.spec_from_file_location("quizgen_worker_mod", str(w_path))
        qw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(qw)

        # Build synthetic scanned page containing a diagram box + text
        img = Image.new("RGB", (800, 1000), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.text((60, 40), "CHUONG 2: MACH DIEN CO BAN", fill=(0, 0, 0))
        d.rectangle([120, 150, 620, 460], outline=(0, 0, 0), width=4)
        d.ellipse([240, 220, 500, 390], outline=(0, 0, 180), width=3)
        d.text((180, 480), "Hinh 2.1: So do mach cau Wheatstone", fill=(0, 0, 0))
        d.text((60, 540), "Phan tich nguyen ly hoat dong cua mach cau trong do luong dien tu.", fill=(0, 0, 0))
        img_buf = io.BytesIO()
        img.save(img_buf, format="PNG")

        z_buf = io.BytesIO()
        with zipfile.ZipFile(z_buf, "w") as zf:
            zf.writestr("slots/pdf_p_0001.png", img_buf.getvalue())
            zf.writestr("manifest.json", json.dumps({
                "documentId": "tb-layout-smoke",
                "runId": "run-layout",
                "scanLanguage": "vi",
                "totalSlots": 1,
                "slots": [{
                    "slotId": "pdf_p_0001",
                    "kind": "pdf_page",
                    "mode": "full_page_replace",
                    "ext": "png",
                    "file": "slots/pdf_p_0001.png",
                    "pageNumber": 1,
                }],
            }))

        hw = qw.detect_hardware_profile(prefer_gpu=True)
        mgr = qw.OcrEngineManager(use_gpu=(hw["device_type"] == "cuda"), enable_latex=True)
        import threading
        out_zip = qw.process_bundle_zip(z_buf.getvalue(), mgr, threading.Event(), lambda p, s: None)
        with zipfile.ZipFile(io.BytesIO(out_zip)) as rz:
            res = json.loads(rz.read("results.json").decode("utf-8"))
            figs = res["slots"]["pdf_p_0001"].get("figures") or []
            self.assertGreaterEqual(len(figs), 1)
            self.assertIn(figs[0]["file"], rz.namelist())
            self.assertGreaterEqual(len(rz.read(figs[0]["file"])), 150)

    def test_08_worker_cropped_figure_nsfw_revoke(self) -> None:
        if not (_HAS_FASTAPI and _HAS_PIL):
            self.skipTest("FastAPI + Pillow required for worker image post-screening test")
        from PIL import Image, ImageDraw
        from datetime import datetime, timedelta, timezone

        # 1. Verify white-margin anime slide heuristic does not dilute out small anime panel
        slide = Image.new("RGB", (640, 480), (255, 255, 255))
        d = ImageDraw.Draw(slide)
        d.rectangle([20, 20, 210, 450], fill=(242, 232, 228))
        d.rectangle([45, 70, 185, 360], fill=(235, 196, 178))
        d.rectangle([45, 70, 185, 140], fill=(25, 25, 35))
        _, anime_sc = self.nsfw_guard._compute_visual_skin_and_scene_scores(slide)
        self.assertGreaterEqual(anime_sc, 0.38)

        fig_buf = io.BytesIO()
        slide.save(fig_buf, format="PNG")

        # 2. Verify worker submit quarantines doc immediately if returned cropped figure fails NSFW check
        db = self.doc_db.SessionLocal()
        try:
            doc = self.doc_models.DocumentDB(
                id="tb-wrk-nsfw",
                user_id="lec-wrk-nsfw",
                name="Chem_Hidden_Page63.pdf",
                file_path="Chem_Hidden_Page63.pdf",
                file_size="2.3 MB",
                total_pages=63,
                chapters_count=5,
                status="ready",
                progress=100,
                is_shared=1,
                sharing_scope="public",
                active_run_id="run-wrk-nsfw",
            )
            db.add(doc)
            db.commit()

            docx_bio = io.BytesIO()
            with zipfile.ZipFile(docx_bio, "w") as zf:
                zf.writestr("word/media/fig1.png", fig_buf.getvalue())
                zf.writestr(
                    "word/_rels/document.xml.rels",
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    '<Relationship Id="rId1" Target="media/fig1.png"/>'
                    "</Relationships>",
                )
                zf.writestr(
                    "word/document.xml",
                    '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                    'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                    '<w:body><w:p><w:r><w:t>Chuong 7 Dong hoa hoc</w:t></w:r>'
                    '<w:drawing><a:blip r:embed="rId1"/></w:drawing></w:p></w:body></w:document>',
                )

            b_res = self.bundle_builder.build_and_save_worker_bundle(
                document_id="tb-wrk-nsfw",
                run_id="run-wrk-nsfw",
                ext="docx",
                file_bytes=docx_bio.getvalue(),
                parsed_pages=[
                    {"page_number": 1, "text": "Chuong 7 Dong hoa hoc\nNoi dung giang day hoa hoc dai cuong.", "images": []},
                ],
                scan_language="vi",
            )
            self.assertTrue(b_res["hasBundle"])
            with zipfile.ZipFile(b_res["bundlePath"], "r") as bz:
                manifest = json.loads(bz.read("manifest.json").decode("utf-8"))
                slot_id = manifest["slots"][0]["slotId"]
            job = self.worker_queue.enqueue_worker_upgrade_job(
                db=db,
                document_id="tb-wrk-nsfw",
                run_id="run-wrk-nsfw",
                bundle_path=b_res["bundlePath"],
                scan_language="vi",
                total_slots=b_res["totalSlots"],
            )
            job.status = "claimed"
            job.worker_id = "wrk-gpu-2"
            job.lease_token = "lease-nsfw-test"
            job.lease_expires_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(seconds=60)
            db.commit()

            class _FakeResp:
                status_code = 200
                content = b"{}"

                def json(self):
                    return {"status": "ok"}

            class _FakeHttpx:
                def __init__(self, *a, **kw):
                    pass

                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False

                def delete(self, url, headers=None):
                    return _FakeResp()

            fake_nsfw_fail = {
                "passed": False,
                "skip_strike": False,
                "moderation_status": "quarantined",
                "moderation_category": "nsfw_explicit",
                "moderation_reason": "Phát hiện ảnh 18+/anime nhạy cảm sau khi Worker cắt khung.",
                "moderation_confidence": 95,
                "severity": "high",
            }
            with (
                patch.object(self.worker_queue, "screen_document_stratified", return_value={"passed": True}),
                patch.object(self.worker_queue, "screen_raw_image_blobs", return_value=fake_nsfw_fail),
                patch.object(self.worker_queue.httpx, "Client", _FakeHttpx),
            ):
                out = self.worker_queue._atomic_zero_downtime_swap_and_moderate(
                    db=db,
                    job=db.query(self.doc_models.WorkerUpgradeJobDB).filter_by(id=job.id).first(),
                    doc=db.query(self.doc_models.DocumentDB).filter_by(id="tb-wrk-nsfw").first(),
                    slot_results={slot_id: {"text": "Hinh minh hoa", "latex": "", "figures": [{"file": "figures/p63.png", "caption": ""}]}},
                    cropped_figures_map={"figures/p63.png": fig_buf.getvalue()},
                )
            self.assertEqual(out["action"], "revoked")
            db.expire_all()
            rev_doc = db.query(self.doc_models.DocumentDB).filter_by(id="tb-wrk-nsfw").first()
            self.assertEqual(rev_doc.status, "quarantined")
            self.assertEqual(rev_doc.is_shared, 0)
        finally:
            db.close()

    def test_09_worker_admin_observability_cancel_retry_and_doc_status(self) -> None:
        if not (_HAS_FASTAPI and self.worker_queue is not None):
            self.skipTest("FastAPI required for worker observability test")

        import importlib.util
        import tempfile
        from datetime import datetime, timedelta, timezone

        with tempfile.TemporaryDirectory() as td_raw:
            td = Path(td_raw)
            # 1) Verify stable worker_id across restarts in the same directory (requires PIL + httpx from worker kit)
            if _has_real_pkg("PIL", "Image") and _HAS_HTTPX:
                w_path = ROOT_DIR / "services" / "document-service" / "src" / "worker_kit" / "quizgen_worker.py"
                spec = importlib.util.spec_from_file_location("quizgen_worker_mod_t09", str(w_path))
                qw = importlib.util.module_from_spec(spec)
                assert spec and spec.loader
                spec.loader.exec_module(qw)

                tmp_kit_dir = td / "kit_stable_test"
                tmp_kit_dir.mkdir(parents=True, exist_ok=True)
                with patch.object(qw, "__file__", str(tmp_kit_dir / "quizgen_worker.py")):
                    p1 = qw.detect_hardware_profile(prefer_gpu=False, worker_token="qgw_test_tok")
                    p2 = qw.detect_hardware_profile(prefer_gpu=False, worker_token="qgw_test_tok")
                    self.assertEqual(p1["worker_id"], p2["worker_id"])
                    self.assertTrue((tmp_kit_dir / ".worker_instance_id").exists())

            db = self.doc_db.SessionLocal()
            try:
                bpath = td / "bundle_t09.zip"
                bpath.write_bytes(b"PK\x05\x06" + b"\x00" * 18)

                doc = self.doc_models.DocumentDB(
                    id="tb-obs-09",
                    user_id="lec-001",
                    name="Giao trinh Kiem thu Worker.pdf",
                    file_path=str(td / "obs09.pdf"),
                    file_size="1.2 MB",
                    total_pages=18,
                    chapters_count=4,
                    status="ready",
                    progress=100,
                    worker_status="queued",
                )
                db.add(doc)
                db.flush()

                tok = self.doc_models.WorkerTokenDB(
                    id="wtok-obs-09",
                    name="Node Obs",
                    token_hash=self.worker_queue._hash_token("qgw_obs_secret"),
                    token_prefix="qgw_obs_secr...",
                    is_active=1,
                )
                db.add(tok)
                now = datetime.now(timezone.utc)
                node_online = self.doc_models.WorkerNodeDB(
                    id="node-online-09",
                    token_id="wtok-obs-09",
                    hostname="WORKSTATION-A",
                    device_type="cuda",
                    status="online",
                    last_heartbeat_at=now,
                )
                node_offline = self.doc_models.WorkerNodeDB(
                    id="node-offline-09",
                    token_id="wtok-obs-09",
                    hostname="WORKSTATION-OLD",
                    device_type="cpu",
                    status="offline",
                    last_heartbeat_at=now - timedelta(hours=2),
                )
                db.add_all([node_online, node_offline])
                db.commit()

                job = self.worker_queue.enqueue_worker_upgrade_job(
                    db=db,
                    document_id="tb-obs-09",
                    run_id="run-obs-09",
                    bundle_path=str(bpath),
                    scan_language="vi",
                    total_slots=12,
                )
                self.doc_main.db = db

                # Check admin status enrichment
                status_res = self.worker_queue.get_worker_cluster_status(
                    user_id="admin",
                    user_info={"id": "admin", "role": "admin"},
                    db=db,
                )
                self.assertGreaterEqual(status_res["onlineWorkers"], 1)
                self.assertGreaterEqual(status_res["offlineWorkers"], 1)
                tok_entry = next(t for t in status_res["tokens"] if t["id"] == "wtok-obs-09")
                self.assertEqual(tok_entry["activeNodesCount"], 1)
                job_entry = next(j for j in status_res["recentJobs"] if j["id"] == job.id)
                self.assertEqual(job_entry["documentName"], "Giao trinh Kiem thu Worker.pdf")
                self.assertEqual(job_entry["documentTotalPages"], 18)
                self.assertIn("Đang chờ", job_entry["stageLabel"])

                # Check clear offline nodes removes only offline node
                clr_res = self.worker_queue.clear_offline_worker_nodes(
                    user_id="admin",
                    user_info={"id": "admin", "role": "admin"},
                    db=db,
                )
                self.assertGreaterEqual(clr_res["removedCount"], 1)
                self.assertIsNotNone(db.query(self.doc_models.WorkerNodeDB).filter_by(id="node-online-09").first())
                self.assertIsNone(db.query(self.doc_models.WorkerNodeDB).filter_by(id="node-offline-09").first())

                # Check /documents, /progress, and /chunks return workerStatus fields
                docs_list = self.doc_main.list_documents(
                    user_id="lec-001",
                    scope="my",
                    email=None,
                    current_user_info={"id": "lec-001", "role": "lecturer"},
                    db=db,
                )
                obs_item = next(d for d in docs_list if d["id"] == "tb-obs-09")
                self.assertEqual(obs_item["workerStatus"], "queued")
                self.assertEqual(obs_item["workerStage"], "queued")

                prog_item = self.doc_main.get_document_progress(
                    document_id="tb-obs-09",
                    user_info={"id": "lec-001", "role": "lecturer"},
                    db=db,
                )
                self.assertEqual(prog_item["workerStatus"], "queued")

                chunks_item = self.doc_main.get_document_chunks(
                    document_id="tb-obs-09",
                    page_start=None,
                    page_end=None,
                    chapter=None,
                    keyword=None,
                    limit=50,
                    offset=0,
                    user_info={"id": "admin", "role": "admin"},
                    db=db,
                )
                self.assertEqual(chunks_item["documentName"], "Giao trinh Kiem thu Worker.pdf")
                self.assertEqual(chunks_item["totalPages"], 18)
                self.assertEqual(chunks_item["workerStatus"], "queued")

                # Check cancel & retry job APIs
                cancel_res = self.worker_queue.admin_cancel_worker_job(
                    job_id=job.id,
                    user_id="admin",
                    user_info={"id": "admin", "role": "admin"},
                    db=db,
                )
                self.assertEqual(cancel_res["status"], "success")
                db.expire_all()
                self.assertEqual(db.query(self.doc_models.DocumentDB).filter_by(id="tb-obs-09").first().worker_status, "cancelled")

                retry_res = self.worker_queue.admin_retry_worker_job(
                    job_id=job.id,
                    user_id="admin",
                    user_info={"id": "admin", "role": "admin"},
                    db=db,
                )
                self.assertEqual(retry_res["status"], "success")
                db.expire_all()
                self.assertEqual(db.query(self.doc_models.DocumentDB).filter_by(id="tb-obs-09").first().worker_status, "queued")
                self.assertEqual(db.query(self.doc_models.WorkerUpgradeJobDB).filter_by(id=job.id).first().status, "pending")
            finally:
                db.close()

    def test_10_worker_gpu_kernel_and_ocr_sanity_gate(self) -> None:
        if not (_has_real_pkg("PIL", "Image") and _HAS_HTTPX):
            self.skipTest("PIL + httpx required to load quizgen_worker module")
        import importlib.util
        import types

        w_path = ROOT_DIR / "services" / "document-service" / "src" / "worker_kit" / "quizgen_worker.py"
        spec = importlib.util.spec_from_file_location("quizgen_worker_mod_t10", str(w_path))
        qw = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(qw)

        # 1. Zero-tensor Paddle CUDA runtime (e.g. Pascal SM 6.1) must fall back safely to CPU
        class _FakeTensor:
            def __init__(self, v: float) -> None:
                self._v = v

            def __add__(self, other: "_FakeTensor") -> "_FakeTensor":
                return _FakeTensor(self._v + other._v)

            def sum(self) -> "_FakeTensor":
                return self

            def item(self) -> float:
                return self._v

        fake_paddle = types.SimpleNamespace(
            device=types.SimpleNamespace(
                is_compiled_with_cuda=lambda: True,
                cuda=types.SimpleNamespace(get_device_capability=lambda: (6, 1)),
            ),
            set_device=lambda d: None,
            ones=lambda shape: _FakeTensor(0.0),
        )
        with (
            patch.dict(sys.modules, {"paddle": fake_paddle}),
            patch.object(qw, "_PADDLE_CUDA_RUNTIME_CHECKED", None),
            patch.object(qw, "_detect_nvidia_gpu", return_value=("NVIDIA GeForce GTX 1050 Ti", "581.57", 4096)),
        ):
            ok, reason = qw._get_paddle_cuda_runtime_status()
            self.assertFalse(ok)
            self.assertIn("6.1", reason)
            hw = qw.detect_hardware_profile(prefer_gpu=True, worker_token="qgw_tok")
            self.assertEqual(hw["device_type"], "cpu")
            self.assertIn("CPU fallback", str(hw["gpu_name"]))

        # 2. OCR sanity gate must reject gibberish and trigger CPU fallback in OcrEngineManager
        class _FakeEngine:
            def __init__(self, device: str = "cpu", **kwargs: object) -> None:
                self.device = device

            def predict(self, arr: object) -> list:
                if self.device.startswith("gpu"):
                    return [{"rec_texts": ["縣迹桑äん"], "rec_scores": [0.9]}]
                return [{"rec_texts": ["QuizGen 2026"], "rec_scores": [0.98]}]

        fake_paddleocr_mod = types.SimpleNamespace(PaddleOCR=_FakeEngine, LayoutDetection=object)
        with (
            patch.dict(sys.modules, {"paddleocr": fake_paddleocr_mod}),
            patch.object(qw, "_get_paddle_cuda_runtime_status", return_value=(True, "")),
            patch.object(qw, "_prepare_bgr_for_inference", return_value=(b"fake-arr", 1.0, 1.0)),
        ):
            mgr = qw.OcrEngineManager(use_gpu=True, enable_latex=False)
            eng = mgr.get_paddle_ocr("vi")
            self.assertIsNotNone(eng)
            self.assertEqual(eng.device, "cpu")
            self.assertTrue(mgr._force_paddle_cpu)
            self.assertFalse(mgr._can_use_paddle_gpu())

    def test_11_latex_contract_and_figure_label_cleanup(self) -> None:
        if not (_has_real_pkg("PIL", "Image") and _HAS_HTTPX):
            self.skipTest("PIL + httpx required to load quizgen_worker module")
        import importlib.util

        w_path = ROOT_DIR / "services" / "document-service" / "src" / "worker_kit" / "quizgen_worker.py"
        spec = importlib.util.spec_from_file_location("quizgen_worker_mod_t11", str(w_path))
        qw = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(qw)

        # Runaway repetition, unbalanced braces, and mojibake must be rejected
        self.assertIsNone(qw._validate_latex_formula("\\mathbb{E}=\\operatorname{PT}(n=1 n=1 n=1 n=1 n=1)"))
        self.assertIsNone(qw._validate_latex_formula("\\frac{a}{b"))
        self.assertIsNone(qw._validate_latex_formula("x \\"))
        self.assertIsNone(qw._validate_latex_formula("十 a+b"))
        self.assertEqual(qw._validate_latex_formula("$$\\Delta G = \\Delta H - T\\Delta S$$"), "$\\Delta G = \\Delta H - T\\Delta S$")
        self.assertEqual(qw._validate_latex_formula("E = mc^2"), "$E = mc^2$")
        # Repeated RapidLaTeXOCR \boldmath hallucination must be rejected; mild syntax slips repaired cleanly
        self.assertIsNone(
            qw._validate_latex_formula(
                r"\mathrm{V=-\nabla\\frac{dC_{A}}{d t}=+\frac{1}{\mathrm{\boldmath{\bf{\nabla}}}}=+\frac{1}{\mathrm{\boldmath{\boldmath{C_{D}}}}}}"
            )
        )
        self.assertEqual(qw._validate_latex_formula(r"\\frac{\partialC_{A}}{dt}"), r"$\frac{\partial C_{A}}{dt}$")

        # Chunker must not collide Hình minh họa #5 with #50
        TextChunker = importlib.import_module("services.document-service.src.chunker").TextChunker
        chs = [
            {"page_number": 1, "text": "[HÌNH VẼ: Hình minh họa #50]", "images": []},
            {"page_number": 1, "text": "[HÌNH VẼ: Hình minh họa #5]", "images": []},
        ]
        TextChunker.assign_images_to_chunks(chs, {1: [{"caption": "Hình minh họa #5"}]})
        self.assertEqual(len(chs[0]["images"]), 0)
        self.assertEqual(len(chs[1]["images"]), 1)

        # DOCX _extract_docx_ordered_media_slots must ignore <mc:Fallback> duplicate images
        import io, zipfile
        from PIL import Image
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as dz:
            im = Image.new("RGB", (180, 120), color=(240, 248, 255))
            ib = io.BytesIO()
            im.save(ib, format="PNG")
            dz.writestr("word/media/image1.png", ib.getvalue())
            dz.writestr(
                "word/_rels/document.xml.rels",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/image1.png"/>'
                '</Relationships>',
            )
            dz.writestr(
                "word/document.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
                'xmlns:v="urn:schemas-microsoft-com:vml">'
                '<w:body><w:p><w:r><mc:AlternateContent>'
                '<mc:Choice Requires="wps"><w:drawing><a:blip r:embed="rId1"/></w:drawing></mc:Choice>'
                '<mc:Fallback><w:pict><v:shape><v:imagedata r:id="rId1"/></v:shape></w:pict></mc:Fallback>'
                '</mc:AlternateContent></w:r></w:p></w:body></w:document>',
            )
        dedup_slots = self.bundle_builder._extract_docx_ordered_media_slots(buf.getvalue())
        self.assertEqual(len(dedup_slots), 1)

        # Figure label cleanup must drop lone CJK/symbol noise and deduplicate tokens
        cleaned = qw._clean_figure_labels("十, ▶, NO, O3, NO, O3, ▭, Activation energy")
        self.assertEqual(cleaned, "NO, O3, Activation energy")

        # OCR quality guard rejects replacement/box corruption when clean digital hint exists
        hint = "Chương 7: Động hóa học và các yếu tố ảnh hưởng đến tốc độ phản ứng hóa học cơ bản."
        self.assertFalse(qw._passes_ocr_quality_contract("Ch-ng 7: ▭t=o ▭t ãkã " + hint, hint))
        self.assertTrue(qw._passes_ocr_quality_contract("Chương 7: Động hóa học và cân bằng hóa học tốc độ phản ứng.", hint))

    def test_12_clean_digital_pdf_preserved_and_full_page_nsfw_audited(self) -> None:
        if not (_HAS_FASTAPI and _HAS_PIL and _HAS_FITZ):
            self.skipTest("FastAPI + PIL + PyMuPDF required for digital PDF & full-page audit test")
        from PIL import Image, ImageDraw
        import importlib.util
        import fitz

        # 1) Clean digital PDF with math symbols (ΔG = ΔH - TΔS) must stay figure_and_formula_augment, NOT full_page_replace
        pdf_doc = fitz.open()
        pg = pdf_doc.new_page()
        pg.insert_text(
            (50, 80),
            "Chuong 7: Dong hoa hoc. Dieu kien de phan ung dien ra tu nhien: dG = dH - T*dS < 0.\n"
            "Toc do phan ung phu thuoc nong do, nhiet do, ap suat va chat xuc tac trong binh.",
        )
        pdf_bytes = pdf_doc.tobytes()
        pdf_doc.close()

        pages_in = [{"page_number": 1, "text": "Chuong 7: Dong hoa hoc. Dieu kien de phan ung dien ra tu nhien: dG = dH - T*dS < 0. Toc do phan ung phu thuoc nong do, nhiet do, ap suat.", "images": []}]
        pdf_sem_helper = importlib.import_module("services.document-service.src.pdf_semantic_helper")
        with patch.object(pdf_sem_helper, "assess_page_selective_vision_need", return_value=True):
            raw_slots, slots = self.bundle_builder._extract_pdf_hard_page_slots(pdf_bytes, pages_in)
        if slots:
            self.assertEqual(slots[0]["mode"], "figure_and_formula_augment")
            self.assertNotEqual(raw_slots[0]["text"].strip(), "[[MEDIA_SLOT:pdf_p_0001]]")

        # 2) apply_worker_patch_to_slots strips legacy duplicate diagram keyword dumps & arrow noise
        cleaned_lbl = self.bundle_builder._clean_figure_labels("十, Stability, NO, O3, NO, O3, ←ree")
        self.assertEqual(cleaned_lbl, "Stability, NO, O3, ree")

        # 3) Worker process_bundle_zip emits audit/{sid}_page.jpg even if LayoutDetection finds 0 figures
        if _HAS_HTTPX:
            w_path = ROOT_DIR / "services" / "document-service" / "src" / "worker_kit" / "quizgen_worker.py"
            spec = importlib.util.spec_from_file_location("quizgen_worker_mod_t12", str(w_path))
            qw = importlib.util.module_from_spec(spec)
            assert spec and spec.loader
            spec.loader.exec_module(qw)

            im = Image.new("RGB", (600, 800), (245, 210, 195))
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            zbuf = io.BytesIO()
            with zipfile.ZipFile(zbuf, "w") as zf:
                zf.writestr("slots/pdf_p_0001.png", buf.getvalue())
                zf.writestr("manifest.json", json.dumps({
                    "documentId": "doc-audit-12",
                    "runId": "run-12",
                    "scanLanguage": "vi",
                    "totalSlots": 1,
                    "slots": [{
                        "slotId": "pdf_p_0001",
                        "kind": "pdf_page",
                        "mode": "figure_and_formula_augment",
                        "ext": "png",
                        "file": "slots/pdf_p_0001.png",
                        "pageNumber": 1,
                    }],
                }))

            class _StubMgr:
                def get_paddle_ocr(self, lang="vi"): return None
                def get_vietocr(self): return None
                def get_latex_ocr(self): return None
                def get_layout_detector(self): return None

            import threading
            out_zip = qw.process_bundle_zip(zbuf.getvalue(), _StubMgr(), threading.Event(), lambda p, s: None)
            with zipfile.ZipFile(io.BytesIO(out_zip)) as rz:
                self.assertIn("audit/pdf_p_0001_page.jpg", rz.namelist())
                self.assertGreater(len(rz.read("audit/pdf_p_0001_page.jpg")), 200)


if __name__ == "__main__":
    unittest.main()
