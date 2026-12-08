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
        self.assertTrue(all(it["status"] == "success" and it["progress"] == 100 for it in final_state["items"]))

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


if __name__ == "__main__":
    unittest.main()
