import importlib
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_ROOT = REPO_ROOT / "services" / "document-service"


class TestFontHealingAndShareEmail(unittest.TestCase):
    def setUp(self):
        self._prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        for k in list(self._prev_src.keys()):
            sys.modules.pop(k, None)
        sys.path.insert(0, str(DOC_ROOT))

    def tearDown(self):
        if sys.path and sys.path[0] == str(DOC_ROOT):
            sys.path.remove(str(DOC_ROOT))
        for k in list(sys.modules.keys()):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(self._prev_src)

    def test_lexical_scorer_bypasses_english_french_cjk_and_flags_cmap_corruption(self):
        scorer = importlib.import_module("src.vietnamese_lexical_scorer").VietnameseLexicalScorer

        # 1. Pure English academic text -> bypassed (never flagged)
        en_text = (
            "Thermodynamics deals with heat, work, temperature, and energy transfer across "
            "system boundaries. Consider 1M NaCl aqueous solution at 25 degrees Celsius."
        )
        en_eval = scorer.assess_text(en_text)
        self.assertTrue(en_eval["is_foreign_or_ascii"])
        self.assertFalse(en_eval["needs_ocr"])

        # 2. Clean French / CJK text -> bypassed 100%
        fr_text = "Le résumé de la théorie thermodynamique et l'étude du café et des équations d'état."
        self.assertFalse(scorer.assess_text(fr_text)["needs_ocr"])
        cjk_text = "热力学第一定律描述了能量守恒与转换的基本规律，系统内能的变化等于传热与做功之和。"
        self.assertFalse(scorer.assess_text(cjk_text)["needs_ocr"])

        # 3. Clean Vietnamese textbook -> valid syllables, does not trigger OCR
        clean_vi = (
            "Chương IV: Nhiệt hóa học. Hệ cô lập là hệ không trao đổi cả chất và năng lượng với môi trường. "
            "Thể tích của nó phải không đổi, về mặt nhiệt động học thì mọi biến thiên đều gắn liền với công và nhiệt."
        )
        vi_eval = scorer.assess_text(clean_vi)
        self.assertFalse(vi_eval["is_foreign_or_ascii"])
        self.assertFalse(vi_eval["needs_ocr"])

        # 4. Corrupted HH2-1.pdf style CMap output -> flagged immediately for Vision OCR
        broken_cmap_vi = (
            "CHƯƠNG IV: NHIỆT HỂA HỌC. Hẹo cợ thểờ tựung taực vụựi bến ngoaúi qua những ranh giụựi cuủa nọư. "
            "Tựung taực úoự bao gồm vieọc trao uoồi naêng lựuùng dựụựi daựng nhieọt vaứ caúng. "
            "Hệ đoạn nhiệt khâng trao uoồi chất vaứ nhieọt."
        )
        bad_eval = scorer.assess_text(broken_cmap_vi)
        self.assertFalse(bad_eval["is_foreign_or_ascii"])
        self.assertTrue(bad_eval["needs_ocr"])
        self.assertGreater(bad_eval["corrupted_ratio"], 0.25)

    def test_multi_email_parser_and_open_doc_deeplink(self):
        helper = importlib.import_module("src.share_email_helper")
        parsed = helper.parse_recipient_emails(
            "a@uth.edu.vn, B@GMAIL.COM; c@test.vn\na@uth.edu.vn",
            ["d@uth.edu.vn", "b@gmail.com"],
        )
        self.assertEqual(parsed, ["d@uth.edu.vn", "b@gmail.com", "a@uth.edu.vn", "c@test.vn"])
        self.assertTrue(all(helper.is_valid_email(x) for x in parsed))

        msg = helper._build_share_email_message(
            recipient_email="teacher@uth.edu.vn",
            smtp_from_name="QuizGen AI",
            smtp_user="noreply@quizgen.ai",
            app_url="https://quizgenai.hoanhvu.id.vn",
            doc_id="doc-abc-123",
            doc_name="Giáo trình Hóa Đại Cương.pdf",
            total_pages=58,
            chapters_count=6,
            file_size_label="2.4 MB",
            sender_name="Vũ Anh",
            sender_email="vu@uth.edu.vn",
            is_shared=True,
        )
        body_html = msg.get_body(preferencelist=("html",)).get_content()
        self.assertIn("https://quizgenai.hoanhvu.id.vn/?openDoc=doc-abc-123", body_html)

    def test_reprocess_symbol_and_admin_guard(self):
        main_py = (DOC_ROOT / "src" / "main.py").read_text(encoding="utf-8")
        self.assertNotIn("process_document_background", main_py)
        self.assertIn("process_document_pipeline(", main_py)
        self.assertIn('doc.user_id or "system"', main_py)
        self.assertIn('@app.post("/{document_id}/analyze-metadata")', main_py)
        self.assertIn('@app.get("/{document_id}/progress")', main_py)
        self.assertIn('if actor_role != "admin":', main_py)
        self.assertLess(
            main_py.index('@app.post("/documents/reprocess-corrupted/cancel")'),
            main_py.index('@app.post("/documents/{document_id}/cancel")'),
        )

        for mod in ("fastapi", "sqlalchemy", "pypdf", "docx"):
            try:
                loaded = importlib.import_module(mod)
                if not getattr(loaded, "__file__", None):
                    return
            except Exception:
                return

        doc_main = importlib.import_module("src.main")
        self.assertTrue(callable(getattr(doc_main, "process_document_pipeline", None)))
        self.assertTrue(callable(getattr(doc_main, "_reprocess_single_document_sync", None)))

    def test_batch_reprocess_progress_lifecycle(self):
        import time

        batch_mod = importlib.import_module("src.batch_reprocess")

        class _FakeCache:
            def __init__(self):
                self.store = {}
                self.uploads = {}

            def set_json_state(self, key, payload, ttl=7200):
                self.store[key] = dict(payload)
                return True

            def get_json_state(self, key):
                val = self.store.get(key)
                return dict(val) if isinstance(val, dict) else None

            def get_upload_progress(self, doc_id):
                return self.uploads.get(doc_id)

        class _DummyDb:
            def close(self):
                return None

        fake_cache = _FakeCache()
        idle = batch_mod.read_batch_reprocess_status(fake_cache)
        self.assertEqual(idle["status"], "idle")
        self.assertEqual(idle["overallPercent"], 0)

        candidates = [
            {"id": "doc-1", "name": "HH2-1.pdf"},
            {"id": "doc-2", "name": "TrietHoc.pdf"},
        ]

        def _fake_reprocess(doc_id, _db):
            fake_cache.uploads[doc_id] = {"progress": 50, "stage": f"OCR {doc_id}"}
            time.sleep(0.02)
            return {"document_id": doc_id, "chunksCount": 12}

        started = batch_mod.start_batch_reprocess_job(
            candidates=candidates,
            scanned_total=84,
            cache_client=fake_cache,
            session_factory=_DummyDb,
            reprocess_fn=_fake_reprocess,
        )
        self.assertIn(started["status"], ("running", "completed"))

        for _ in range(50):
            cur = batch_mod.read_batch_reprocess_status(fake_cache)
            if not cur["running"]:
                break
            time.sleep(0.02)

        final_state = batch_mod.read_batch_reprocess_status(fake_cache)
        self.assertEqual(final_state["status"], "completed")
        self.assertFalse(final_state["running"])
        self.assertEqual(final_state["scanned"], 84)
        self.assertEqual(final_state["total"], 2)
        self.assertEqual(final_state["processed"], 2)
        self.assertEqual(final_state["repairedCount"], 2)
        self.assertEqual(final_state["failedCount"], 0)
        self.assertEqual(final_state["overallPercent"], 100)
        self.assertEqual(len(final_state.get("items") or []), 2)
        self.assertTrue(all(it["status"] == "success" and it["progress"] == 100 and it["chunksCount"] == 12 for it in final_state["items"]))

    def test_glued_vietnamese_syllable_splitter_and_engineering_heading_fix(self):
        vls_mod = importlib.import_module("src.vietnamese_lexical_scorer")
        fe_mod = importlib.import_module("src.font_engine")
        S = vls_mod.VietnameseLexicalScorer
        E = fe_mod.UniversalFontEngine

        raw_sbvl = "CHUYẾN Vẽ DẰM CHẼU UỐN\nKK' – chuyển vụcủa độvõng thứnhất sốtích nhờvào"
        cleaned = E.normalize_vietnamese_text(raw_sbvl)
        self.assertIn("CHUYỂN VỊ DẦM CHỊU UỐN", cleaned)
        self.assertIn("độ võng", cleaned)
        self.assertIn("thứ nhất", cleaned)
        self.assertIn("số tích", cleaned)
        self.assertIn("nhờ vào", cleaned)
        self.assertEqual(S.split_glued_vietnamese_words("English terminology with PyTorch and FastAPI"), "English terminology with PyTorch and FastAPI")

    def test_unicode_protection_zero_onset_vni_pua_and_zero_token_ocr_defaults(self):
        vls_mod = importlib.import_module("src.vietnamese_lexical_scorer")
        fe_mod = importlib.import_module("src.font_engine")
        ocr_mod = importlib.import_module("src.ocr_helper")
        S = vls_mod.VietnameseLexicalScorer
        E = fe_mod.UniversalFontEngine

        # 1. Clean uppercase Unicode MUST NEVER be mangled by TCVN3 converter (Ô->ễ, Ó->ể, Ì->è)
        clean_titles = (
            "BỘ THÔNG TIN VÀ TRUYỀN THÔNG\n"
            "HỌC VIỆN CÔNG NGHỆ BƯU CHÍNH VIỄN THÔNG\n"
            "HÓA ĐẠI CƯƠNG - CHÍNH TRỊ - TÍCH PHÂN - NỘI DUNG - TRÌNH ĐỘ"
        )
        normalized_clean = E.normalize_vietnamese_text(clean_titles)
        self.assertEqual(normalized_clean, clean_titles)
        self.assertNotIn("THễNG", normalized_clean)
        self.assertNotIn("CễNG", normalized_clean)
        self.assertNotIn("HểA", normalized_clean)

        # 2. Zero-onset vowel syllables & Vietnamese academic acronyms must NOT be flagged broken
        zero_onset_text = (
            "Ý tưởng ở đây ứng với ảnh hưởng yếu ớt của ít nhiều đơn vị. "
            "HĐQT, TMĐT, VNĐ, BGDĐT đều ấn định ủy quyền ổn định."
        )
        zero_ev = S.assess_text(zero_onset_text)
        self.assertEqual(zero_ev["broken_tokens"], 0)
        self.assertFalse(zero_ev["needs_ocr"])

        # 3. Legacy PUA Ƣ/ƣ, VNI-Windows (öô/ñò), and TCVN3 with mixed hyphen (-/ư) decode accurately
        pua_res = E.normalize_vietnamese_text("CHƢƠNG 1: TRƢỜNG ĐẠI HỌC có nhiều ngƣời đƣợc chọn.")
        self.assertEqual(pua_res, "CHƯƠNG 1: TRƯỜNG ĐẠI HỌC có nhiều người được chọn.")

        vni_res = E.convert_vni("Töông taùc löôïng döôùi ñoä cao nhö tính cuûa noù", is_vni_font_span=True)
        self.assertEqual(vni_res, "Tương tác lượng dưới độ cao như tính của nó")

        tcvn_res = E.normalize_vietnamese_text("Bµi gi¶ng Kinh tÕ l-îng - Ng-êi biªn so¹n")
        self.assertEqual(tcvn_res, "Bài giảng Kinh tế lượng - Người biên soạn")

        # 4. Pure English textbook with dd/periods/apostrophes (additional, Java., WILEY.COM, industry's) MUST NEVER mangle or trigger OCR
        en_technical = (
            "Operating System Concepts. In addition, Java. WILEY.COM addressed additional requirements "
            "for embedded standalone harddisk roundrobin scheduling and industry's standard APIs."
        )
        en_norm = E.normalize_vietnamese_text(en_technical)
        self.assertEqual(en_norm, en_technical)
        en_eval = S.assess_text(en_norm)
        self.assertTrue(en_eval["is_foreign_or_ascii"])
        self.assertFalse(en_eval["needs_ocr"])
        self.assertEqual(en_eval["broken_tokens"], 0)

        # 5. 0-Token OCR default guard (Gemini Vision stays OFF unless explicitly enabled)
        import os
        prev_flag = os.environ.pop("ENABLE_GEMINI_VISION_OCR", None)
        try:
            self.assertFalse(ocr_mod.is_gemini_vision_ocr_enabled(force_ai_vision=False))
            self.assertTrue(ocr_mod.is_gemini_vision_ocr_enabled(force_ai_vision=True))
        finally:
            if prev_flag is not None:
                os.environ["ENABLE_GEMINI_VISION_OCR"] = prev_flag

    def test_orphaned_batch_recovery_and_cancel_job(self):
        import threading
        import time

        batch_mod = importlib.import_module("src.batch_reprocess")

        class _FakeCache:
            def __init__(self):
                self.store = {}

            def set_json_state(self, key, payload, ttl=7200):
                self.store[key] = dict(payload)
                return True

            def get_json_state(self, key):
                val = self.store.get(key)
                return dict(val) if isinstance(val, dict) else None

            def get_upload_progress(self, doc_id):
                return None

        class _DummyDb:
            def close(self):
                return None

        fake_cache = _FakeCache()
        # 1. Seed a stale zombie state from a dead container restart
        fake_cache.set_json_state(
            batch_mod.BATCH_REPROCESS_STATE_KEY,
            {
                "status": "running",
                "running": True,
                "workerInstanceId": "dead-old-container",
                "runId": "old-run",
                "scanned": 84,
                "total": 2,
                "processed": 0,
                "repairedCount": 0,
                "failedCount": 0,
                "currentDocId": "doc-z1",
                "currentDocName": "14-1.pdf",
                "startedAt": time.time() - 1800,
                "lastHeartbeatAt": time.time() - 1800,
                "items": [
                    {"id": "doc-z1", "name": "14-1.pdf", "status": "running", "progress": 25, "stage": "parsing_file"},
                    {"id": "doc-z2", "name": "next.pdf", "status": "pending", "progress": 0, "stage": "Đang chờ"},
                ],
            },
        )

        recovered = batch_mod.read_batch_reprocess_status(fake_cache)
        self.assertFalse(recovered["running"])
        self.assertEqual(recovered["status"], "interrupted")
        self.assertEqual(recovered["items"][0]["status"], "error")
        self.assertEqual(recovered["items"][0]["error"], "interrupted_by_restart")

        # 2. Verify a new job can immediately start and be cancelled cleanly mid-flight
        started_ev = threading.Event()

        def _slow_reprocess(doc_id, _db, _mode="unified", cancel_check=None):
            started_ev.set()
            deadline = time.time() + 2.0
            while time.time() < deadline:
                if cancel_check and cancel_check():
                    raise batch_mod.BatchCancelledError("cancelled")
                time.sleep(0.01)
            return {"document_id": doc_id, "chunksCount": 5}

        running_state = batch_mod.start_batch_reprocess_job(
            candidates=[
                {"id": "doc-a", "name": "DocA.pdf"},
                {"id": "doc-b", "name": "DocB.pdf"},
                {"id": "doc-c", "name": "DocC.pdf"},
            ],
            scanned_total=10,
            cache_client=fake_cache,
            session_factory=_DummyDb,
            reprocess_fn=_slow_reprocess,
        )
        self.assertTrue(running_state["running"])
        self.assertTrue(started_ev.wait(timeout=2.0))

        cancelled = batch_mod.cancel_batch_reprocess_job(fake_cache)
        self.assertFalse(cancelled["running"])
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(cancelled["failedCount"], 0)
        self.assertTrue(all(it["status"] == "cancelled" for it in cancelled["items"]))

        if batch_mod._ACTIVE_WORKER_THREAD is not None:
            batch_mod._ACTIVE_WORKER_THREAD.join(timeout=2.0)
        final_after_join = batch_mod.read_batch_reprocess_status(fake_cache)
        self.assertFalse(final_after_join["running"])
        self.assertEqual(final_after_join["status"], "cancelled")

    def test_ocr_time_budget_and_dense_span_pdf_guard(self):
        import time
        from types import SimpleNamespace
        from unittest.mock import patch

        ocr_mod = importlib.import_module("src.ocr_helper")
        parser_mod = importlib.import_module("src.parser")

        fake_doc = [object() for _ in range(6)]
        progress_events = []

        def _slow_clean_ocr(_page, _clean_fn, _assess):
            time.sleep(0.03)
            return ["Chương 1: Giới thiệu tổng quan về giải tích hàm nhiều biến"]

        with (
            patch.object(ocr_mod, "_has_tesseract_binary", return_value=True),
            patch.object(ocr_mod, "_tesseract_ocr_page_with_preprocess", side_effect=_slow_clean_ocr),
        ):
            repaired = ocr_mod.ocr_pdf_pages(
                fake_doc,
                clean_fn=lambda s: s,
                page_indices=[0, 1, 2, 3, 4, 5],
                progress_cb=lambda pct, st: progress_events.append((pct, st)),
                max_seconds=0.08,
            )

        self.assertGreaterEqual(len(repaired), 1)
        self.assertLess(len(repaired), 6)
        self.assertTrue(len(progress_events) >= 1)

        dense_spans = [
            {"text": f"sp{i}", "bbox": (float(i), 10.0, float(i + 4), 20.0), "size": 10.0, "font": "TimesNewRoman"}
            for i in range(650)
        ]

        class _DensePage:
            rect = SimpleNamespace(width=595.0)

            def get_text(self, mode="text"):
                if mode == "dict":
                    return {"blocks": [{"type": 0, "lines": [{"spans": dense_spans}]}]}
                return "Bài giảng Giải tích hàm một biến số cho sinh viên kỹ thuật."

        with patch.object(
            parser_mod.DocumentParser,
            "_cluster_spans_into_lines",
            side_effect=AssertionError("Dense page must bypass O(N log N) clustering"),
        ):
            cleaned, needs_ocr = parser_mod.DocumentParser._extract_pdf_page_span_aware(_DensePage())

        self.assertIn("Bài giảng Giải tích hàm một biến số", cleaned)
        self.assertFalse(needs_ocr)

    def test_vni_unicode_safety_pua_detection_and_one_column_guard(self):
        from types import SimpleNamespace

        font_mod = importlib.import_module("src.font_engine")
        scorer_mod = importlib.import_module("src.vietnamese_lexical_scorer")
        parser_mod = importlib.import_module("src.parser")

        # 1. Clean Unicode Vietnamese with uppercase CHUYÊN/CHUYỂN and ò words must NOT be corrupted to ị
        clean_text = (
            "CHUYÊN ĐỀ AN TOÀN PHÒNG THÍ NGHIỆM: "
            "Dòng điện chạy qua vòng dây kín, lòng cuộn dây và đòi hỏi kiểm tra tròng kính."
        )
        self.assertFalse(font_mod.UniversalFontEngine.is_vni(clean_text))
        normalized = font_mod.UniversalFontEngine.normalize_vietnamese_text(clean_text)
        self.assertIn("PHÒNG", normalized)
        self.assertIn("Dòng", normalized)
        self.assertIn("vòng", normalized)
        self.assertIn("lòng", normalized)
        self.assertIn("đòi", normalized)
        self.assertNotIn("dịng", normalized.lower())
        self.assertNotIn("phịng", normalized.lower())

        # 2. PUA & replacement box CMap corruption must always flag needs_ocr=True (never bypassed as ASCII)
        pua_text = "Ch\ue001\ue002ng 1: Kh\ue003i ni\ue004m c\ue005 b\ue006n □□□□ trong tài liệu"
        pua_eval = scorer_mod.VietnameseLexicalScorer.assess_text(pua_text)
        self.assertFalse(pua_eval["is_foreign_or_ascii"])
        self.assertTrue(pua_eval["needs_ocr"])
        self.assertGreaterEqual(pua_eval["broken_tokens"], 4)

        # 3. Single-column PDF with word-split spans across center must NOT be split into 2 columns
        one_col_spans = []
        for idx in range(10):
            y = 80.0 + idx * 18.0
            one_col_spans.extend([
                {"text": "Bài giảng này được biên", "bbox": (80.0, y, 275.0, y + 12.0), "size": 12.0, "font": "TimesNewRoman"},
                {"text": "soạn", "bbox": (277.0, y, 308.0, y + 12.0), "size": 12.0, "font": "TimesNewRoman"},
                {"text": "nhằm mục đích học tập", "bbox": (310.0, y, 500.0, y + 12.0), "size": 12.0, "font": "TimesNewRoman"},
            ])

        class _OneColPage:
            rect = SimpleNamespace(width=595.0)

            def get_text(self, mode="text"):
                if mode == "dict":
                    return {"blocks": [{"type": 0, "lines": [{"spans": one_col_spans}]}]}
                return ""

        joined_one_col, needs_ocr_one_col = parser_mod.DocumentParser._extract_pdf_page_span_aware(_OneColPage())
        self.assertIn("biên soạn nhằm mục đích học tập", joined_one_col)
        self.assertFalse(needs_ocr_one_col)


if __name__ == "__main__":
    unittest.main()
