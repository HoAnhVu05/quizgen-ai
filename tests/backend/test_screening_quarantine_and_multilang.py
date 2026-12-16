# -*- coding: utf-8 -*-
"""
Unit tests for Pre-Screener, Anti-Abuse Guard, Quarantine Batch Isolation,
Multilingual Scoring (RU/DE/FR/CJK), Symbol Font Clean, Math Minus Protection,
and Body-Order DOCX Parsing.
"""

import importlib
import io
import sqlite3
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

def _has_real_pkg(mod_name: str, attr_name: str) -> bool:
    try:
        mod = importlib.import_module(mod_name)
        return bool(getattr(mod, "__file__", None) and hasattr(mod, attr_name))
    except Exception:
        return False


_HAS_REAL_DOCX = _has_real_pkg("docx", "Document")
_HAS_REAL_FITZ_PIL = _has_real_pkg("fitz", "open") and _has_real_pkg("PIL.Image", "new")

try:
    import docx as _docx_pkg
    docx = _docx_pkg if _HAS_REAL_DOCX else None
except ImportError:  # pragma: no cover
    docx = None

try:
    import fitz as _fitz_pkg
    fitz = _fitz_pkg if _has_real_pkg("fitz", "open") else None
except ImportError:  # pragma: no cover
    fitz = None

try:
    from PIL import Image as _pil_image_pkg
    Image = _pil_image_pkg if _has_real_pkg("PIL.Image", "new") else None
except ImportError:  # pragma: no cover
    Image = None

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[2]
DOC_SVC = ROOT_DIR / "services" / "document-service"


class DummyCache:
    def __init__(self):
        self.is_connected = False
        self.client = None
        self._memory_store = {}

    def _mem_set(self, key, value, ttl=0):
        import time
        exp = time.time() + ttl if ttl > 0 else 0
        self._memory_store[key] = (value, exp)

    def _mem_get(self, key):
        import time
        if key not in self._memory_store:
            return None
        v, exp = self._memory_store[key]
        if exp > 0 and time.time() > exp:
            del self._memory_store[key]
            return None
        return v

    def _mem_incr(self, key, ttl=60):
        val = self._mem_get(key)
        if val is None:
            self._mem_set(key, 1, ttl=ttl)
            return 1
        nxt = int(val) + 1
        exp = self._memory_store[key][1]
        self._memory_store[key] = (nxt, exp)
        return nxt


class _DocServiceTestCase(unittest.TestCase):
    def setUp(self):
        self._prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        self._injected_stubs = []
        for k in list(self._prev_src.keys()):
            sys.modules.pop(k, None)
        for opt_pkg, stub_attrs in (
            ("pydantic", {"BaseModel": type("_BaseModel", (), {}), "Field": lambda *a, **k: None}),
            ("httpx", {"Client": object}),
            ("fastapi", {"HTTPException": type("HTTPException", (Exception,), {}), "status": type("status", (), {"HTTP_403_FORBIDDEN": 403, "HTTP_429_TOO_MANY_REQUESTS": 429})}),
        ):
            try:
                importlib.import_module(opt_pkg)
            except ImportError:
                import types
                stub = types.ModuleType(opt_pkg)
                for attr_k, attr_v in stub_attrs.items():
                    setattr(stub, attr_k, attr_v)
                sys.modules[opt_pkg] = stub
                self._injected_stubs.append(opt_pkg)
        sys.path.insert(0, str(DOC_SVC))

    def tearDown(self):
        if sys.path and sys.path[0] == str(DOC_SVC):
            sys.path.remove(str(DOC_SVC))
        for k in list(sys.modules.keys()):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        for opt_pkg in self._injected_stubs:
            sys.modules.pop(opt_pkg, None)
        sys.modules.update(self._prev_src)


class TestFontAndMultilingualParsing(_DocServiceTestCase):
    def test_combining_only_token_no_index_error(self):
        vls_mod = importlib.import_module("src.vietnamese_lexical_scorer")
        self.assertFalse(vls_mod.is_valid_vietnamese_syllable("\u0301\u0323"))
        ev = vls_mod.VietnameseLexicalScorer.assess_text("Lập trình \u0301\u0309 hướng đối tượng cơ bản")
        self.assertIsInstance(ev, dict)

    def test_symbol_chars_mapped_and_not_flagged_broken(self):
        fe_mod = importlib.import_module("src.font_engine")
        vls_mod = importlib.import_module("src.vietnamese_lexical_scorer")
        raw = "Ta c\uf0f3 x \uf0b1 y \uf03d z \uf0ae w, với A \uf0b9 B v\uf0e0 \uf0b7 mục 1."
        cleaned = fe_mod.UniversalFontEngine.clean_pdf_ligatures(raw)
        self.assertIn("±", cleaned)
        self.assertIn("=", cleaned)
        self.assertIn("→", cleaned)
        self.assertIn("≠", cleaned)
        self.assertIn("•", cleaned)
        ev = vls_mod.VietnameseLexicalScorer.assess_text(
            "Phương trình x + y = z ± Δ và điều kiện x ≠ 0 → kết luận đúng."
        )
        self.assertFalse(ev["needs_ocr"])

    def test_math_minus_preserved_never_turned_into_u_horn(self):
        fe_mod = importlib.import_module("src.font_engine")
        text = "Energy e\u2212x and force F = \u2212E and radial \u2212r + N\u2212r limit."
        norm = fe_mod.UniversalFontEngine.normalize_vietnamese_text(text)
        self.assertNotIn("eưx", norm)
        self.assertNotIn("ưE", norm)
        self.assertNotIn("Nưr", norm)
        self.assertIn("e\u2212x", norm)
        self.assertIn("\u2212E", norm)

    def test_science_loanwords_and_subscripts_no_false_ocr(self):
        vls_mod = importlib.import_module("src.vietnamese_lexical_scorer")
        sample = (
            "Tính toán động năng Wđ và công lực Fđh trong phản ứng Gpư theo tư duy lôgic ôtô của Ơclit. "
            "Đây là tài liệu vật lý đại cương chuẩn tiếng Việt không bị lỗi font nào."
        )
        ev = vls_mod.VietnameseLexicalScorer.assess_text(sample)
        self.assertFalse(ev["needs_ocr"])
        self.assertEqual(ev["broken_tokens"], 0)

    def test_german_russian_french_bilingual_protection(self):
        vls_mod = importlib.import_module("src.vietnamese_lexical_scorer")
        de_txt = "Die Straße ist groß. Wir lösen diese Gleichung für Größe und Maße."
        self.assertTrue(vls_mod.VietnameseLexicalScorer.assess_text(de_txt)["is_foreign_or_ascii"])

        ru_txt = "Привет, это учебник по математическому анализу и программированию для студентов."
        self.assertTrue(vls_mod.VietnameseLexicalScorer.assess_text(ru_txt)["is_foreign_or_ascii"])

        bilingual_de_vi = "Trong tiếng Đức, từ Straße (con đường), groß (lớn), Lösung (lời giải) là các từ phổ biến."
        ev_bi = vls_mod.VietnameseLexicalScorer.assess_text(bilingual_de_vi)
        self.assertFalse(ev_bi["needs_ocr"])

    def test_ocr_language_resolution_8_langs(self):
        ocr_mod = importlib.import_module("src.ocr_helper")
        self.assertEqual(ocr_mod.resolve_tesseract_language("auto"), "vie+eng")
        self.assertEqual(ocr_mod.resolve_tesseract_language("zh"), "chi_sim+eng")
        self.assertEqual(ocr_mod.resolve_tesseract_language("zh-tw"), "chi_tra+eng")
        self.assertEqual(ocr_mod.resolve_tesseract_language("chi_tra"), "chi_tra+eng")
        self.assertEqual(ocr_mod.resolve_tesseract_language("ja"), "jpn+eng")
        self.assertEqual(ocr_mod.resolve_tesseract_language("ko"), "kor+eng")
        self.assertEqual(ocr_mod.resolve_tesseract_language("ru"), "rus+eng")
        self.assertEqual(ocr_mod.resolve_tesseract_language("de"), "deu+eng")
        self.assertEqual(ocr_mod.resolve_tesseract_language("fr"), "fra+eng")

    def test_chinese_pinyin_bypass_vs_broken_vietnamese(self):
        scorer_mod = importlib.import_module("src.vietnamese_lexical_scorer")
        scorer = scorer_mod.VietnameseLexicalScorer()
        pinyin_sample = (
            "学习 xué xí | 汉字 hàn zì | 飞机 fēi jī | 茄子 qié zi | 你好 nǐ hǎo "
            "zhōng guó xué shēng féi pàng lǎo shī péng yǒu"
        )
        res_pinyin = scorer.assess_text(pinyin_sample)
        self.assertEqual(res_pinyin["broken_tokens"], 0)
        self.assertFalse(res_pinyin["needs_ocr"])
        self.assertTrue(res_pinyin["is_foreign_or_ascii"])

        broken_vn = "Đoợc phoơng pháp nuy đê thực hiên chuơng trinh giáo dục"
        res_broken = scorer.assess_text(broken_vn)
        self.assertGreaterEqual(res_broken["broken_tokens"], 2)
        self.assertTrue(res_broken["needs_ocr"])

    @unittest.skipUnless(_HAS_REAL_DOCX, "python-docx not installed in slim CI")
    def test_docx_body_order_newlines_and_tables_preserved(self):
        parser_mod = importlib.import_module("src.parser")
        d = docx.Document()
        d.add_heading("Chương 1: Nhập môn Hệ điều hành", level=1)
        d.add_paragraph("Đoạn mở đầu giới thiệu tiến trình và luồng trong hệ thống.")
        tbl = d.add_table(rows=2, cols=2)
        tbl.rows[0].cells[0].text = "Thuật toán"
        tbl.rows[0].cells[1].text = "Độ phức tạp"
        tbl.rows[1].cells[0].text = "Round Robin"
        tbl.rows[1].cells[1].text = "O(n)"
        d.add_paragraph("Đoạn kết luận nằm ngay sau bảng.")
        buf = io.BytesIO()
        d.save(buf)

        pages = parser_mod.DocumentParser.parse_docx(buf.getvalue())
        self.assertGreaterEqual(len(pages), 1)
        txt = pages[0]["text"]
        self.assertIn("\n", txt)
        self.assertIn("| Thuật toán | Độ phức tạp |", txt)
        self.assertLess(txt.index("Đoạn mở đầu"), txt.index("| Thuật toán |"))
        self.assertLess(txt.index("| Round Robin |"), txt.index("Đoạn kết luận"))


class TestPreScreenerAndAbuseGuard(_DocServiceTestCase):
    def test_structural_gate_blocks_fake_pdf_and_zip_bomb(self):
        ps_mod = importlib.import_module("src.pre_screener")
        bad_pdf = ps_mod.check_structural_gate(b"NOT_A_PDF_PAYLOAD", "fake.pdf", "pdf", 10 * 1024 * 1024)
        self.assertFalse(bad_pdf["ok"])

        bomb_buf = io.BytesIO()
        with zipfile.ZipFile(bomb_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("word/document.xml", b"0" * (20 * 1024 * 1024))
        bomb_res = ps_mod.check_structural_gate(bomb_buf.getvalue(), "bomb.docx", "docx", 15 * 1024 * 1024)
        self.assertFalse(bomb_res["ok"])
        self.assertEqual(bomb_res["violation_type"], "zip_bomb_docx")

    @unittest.skipUnless(_HAS_REAL_FITZ_PIL, "PyMuPDF/Pillow not installed in slim CI")
    def test_full_page_scan_catches_cover_camouflage_and_hidden_nsfw(self):
        ps_mod = importlib.import_module("src.pre_screener")
        img = Image.new("RGB", (400, 600), color=(210, 210, 210))
        img_io = io.BytesIO()
        img.save(img_io, format="JPEG")
        img_bytes = img_io.getvalue()

        pdf_doc = fitz.open()
        for idx in range(3):
            p = pdf_doc.new_page()
            p.insert_text((50, 80), f"Chuong {idx + 1}: Giao trinh giai tich toan cao cap dai hoc.")
        for _ in range(6):
            p = pdf_doc.new_page(width=400, height=600)
            p.insert_image(fitz.Rect(0, 0, 400, 600), stream=img_bytes)
        p_hidden = pdf_doc.new_page()
        p_hidden.insert_text((50, 80), "hentai pornhub xvideos clip nong 18+ phim cap 3 gai goi")

        raw_pdf = pdf_doc.tobytes()
        pdf_doc.close()

        prof = ps_mod.scan_full_text_and_image_profile(raw_pdf, "pdf", "Giai_tich_1.pdf")
        self.assertTrue(prof["suspected_image_or_manga"])
        self.assertGreaterEqual(prof["nsfw_hits"], 3)

        scr = ps_mod.screen_document_stratified(raw_pdf, "pdf", "Giai_tich_1.pdf", skip_ai=True)
        self.assertFalse(scr["passed"])
        self.assertEqual(scr["moderation_category"], "nsfw_explicit")

    def test_abuse_guard_strikes_cooldown_lock_and_hod_exemption(self):
        models_mod = importlib.import_module("src.models")
        abuse_guard = importlib.import_module("src.abuse_guard")

        tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(tmp_dir.cleanup)

        doc_db_path = Path(tmp_dir.name) / "doc_test.db"
        auth_db_path = Path(tmp_dir.name) / "auth_test.db"
        admin_db_path = Path(tmp_dir.name) / "admin_test.db"

        with sqlite3.connect(auth_db_path) as aconn:
            aconn.execute(
                """CREATE TABLE users (
                    id TEXT PRIMARY KEY, email TEXT, role TEXT, status TEXT,
                    is_active INTEGER, lock_type TEXT, lock_reason TEXT,
                    locked_until TEXT, locked_at TEXT, updated_at TEXT
                )"""
            )
            aconn.execute("CREATE TABLE user_tokens (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, revoked INTEGER)")
            aconn.execute("INSERT INTO users VALUES ('u-lec-1', 'lec@ut.edu.vn', 'lecturer', 'active', 1, NULL, NULL, NULL, NULL, NULL)")
            aconn.execute("INSERT INTO users VALUES ('u-hod-1', 'hod@ut.edu.vn', 'head_of_department', 'active', 1, NULL, NULL, NULL, NULL, NULL)")
            aconn.execute("INSERT INTO user_tokens (user_id, revoked) VALUES ('u-lec-1', 0)")
            aconn.commit()

        with sqlite3.connect(admin_db_path) as adconn:
            adconn.execute(
                "CREATE TABLE admin_audit_logs (id INTEGER PRIMARY KEY AUTOINCREMENT, actor_email TEXT, action TEXT, detail TEXT, severity TEXT, created_at TEXT)"
            )
            adconn.commit()

        engine = create_engine(f"sqlite:///{doc_db_path}")
        self.addCleanup(engine.dispose)
        models_mod.Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(bind=engine)
        db = SessionLocal()
        self.addCleanup(db.close)

        dummy_cache = DummyCache()
        with patch.object(abuse_guard, "AUTH_DB_PATH", str(auth_db_path)), patch.object(
            abuse_guard, "ADMIN_DB_PATH", str(admin_db_path)
        ):
            for _ in range(7):
                role_checked = abuse_guard.check_upload_allowed("u-hod-1", "head_of_department", dummy_cache)
                self.assertEqual(role_checked, "head_of_department")
            hod_res = abuse_guard.record_violation_and_enforce(
                db, dummy_cache, "u-hod-1", "hod@ut.edu.vn", "head_of_department", "tb-999", "odd.pdf", "unrelated_junk", "critical", "test"
            )
            self.assertEqual(hod_res["action"], "logged_exempt")
            self.assertFalse(hod_res["locked"])

            for idx in range(3):
                res = abuse_guard.record_violation_and_enforce(
                    db, dummy_cache, "u-lec-1", "lec@ut.edu.vn", "lecturer", f"tb-{idx}", f"bad{idx}.pdf", "manga_comic", "low", "manga"
                )
            self.assertEqual(res["action"], "upload_cooldown")
            guard_st = abuse_guard.get_user_upload_guard_status(db, "u-lec-1", "lecturer", dummy_cache)
            self.assertTrue(guard_st["isCooldownActive"])

            res_lock = abuse_guard.record_violation_and_enforce(
                db, dummy_cache, "u-lec-1", "lec@ut.edu.vn", "lecturer", "tb-4", "nsfw.pdf", "nsfw_explicit", "high", "18+"
            )
            self.assertTrue(res_lock["locked"])
            self.assertIsNotNone(dummy_cache._mem_get("auth:session_barrier:u-lec-1"))
            with sqlite3.connect(auth_db_path) as aconn:
                st_row = aconn.execute("SELECT status, is_active FROM users WHERE id='u-lec-1'").fetchone()
                self.assertEqual(st_row[0], "locked")
                self.assertEqual(st_row[1], 0)

            for doc_i in ("tb-0", "tb-1", "tb-2", "tb-4"):
                abuse_guard.clear_strikes_and_maybe_unlock(db, dummy_cache, "u-lec-1", doc_i, "admin@quizgen.ai")
            with sqlite3.connect(auth_db_path) as aconn:
                st_row2 = aconn.execute("SELECT status, is_active FROM users WHERE id='u-lec-1'").fetchone()
                self.assertEqual(st_row2[0], "active")
                self.assertEqual(st_row2[1], 1)

    def test_batch_reprocess_excludes_quarantined_documents(self):
        models_mod = importlib.import_module("src.models")
        br_mod = importlib.import_module("src.batch_reprocess")

        engine = create_engine("sqlite:///:memory:")
        models_mod.Base.metadata.create_all(bind=engine)
        SessionLocal = sessionmaker(bind=engine)
        db = SessionLocal()
        self.addCleanup(db.close)

        db.add_all([
            models_mod.DocumentDB(id="tb-q1", user_id="u1", name="manga.pdf", file_path="/q/manga.pdf", file_size="1 MB", total_pages=0, status="quarantined"),
            models_mod.DocumentDB(id="tb-a1", user_id="u1", name="appeal.pdf", file_path="/q/appeal.pdf", file_size="1 MB", total_pages=0, status="appealing"),
            models_mod.DocumentDB(id="tb-e1", user_id="u1", name="broken.pdf", file_path="/u/broken.pdf", file_size="1 MB", total_pages=0, status="error"),
        ])
        db.commit()

        total_scanned, cands = br_mod.collect_font_and_rag_candidates(db, models_mod.DocumentDB, models_mod.DocumentChunkDB, max_docs=50, scope="all")
        cand_ids = [c["id"] for c in cands]
        self.assertEqual(total_scanned, 1)
        self.assertEqual(cand_ids, ["tb-e1"])

        _, rag_cands = br_mod.collect_rag_reindex_candidates(db, models_mod.DocumentDB, max_docs=50)
        self.assertEqual([c["id"] for c in rag_cands], ["tb-e1"])

    def test_14_1_cmap_split_syllables_and_needs_ocr(self):
        scorer_mod = importlib.import_module("src.vietnamese_lexical_scorer")
        VLS = scorer_mod.VietnameseLexicalScorer

        sample_14_1 = (
            "Nguyễn Do ĩn Ph\u01a2ớc\n"
            "lý thuyết điều khiển tuyến tính\n"
            "(In lăn thứ t\u01a2, có sửa đổi v\u01a2 bổ sung)\n"
            "Nhệ xuất bản Khoa học vệ Kỹ thuật\n"
            "1. Công cụ toán học cần thi ết, Điều khi ển tuy ến, Thi ết kế bộ điều khi ển."
        )
        ev = VLS.assess_text(sample_14_1)
        self.assertTrue(ev["needs_ocr"], f"Expected needs_ocr=True for 14-1 snippet, got: {ev}")
        self.assertGreaterEqual(ev["broken_tokens"], 3)

        merged = VLS.merge_split_vietnamese_syllables(sample_14_1)
        self.assertIn("cần thiết", merged)
        self.assertIn("Điều khiển tuyến", merged)
        self.assertIn("Thiết kế bộ điều khiển", merged)

        # Không gộp nhầm các cụm 2 từ hợp lệ
        valid_phrase = "khi ổn định và thi ít câu rồi tôi yêu trường"
        self.assertEqual(VLS.merge_split_vietnamese_syllables(valid_phrase), valid_phrase)

    @unittest.skipUnless(_HAS_REAL_FITZ_PIL, "PyMuPDF/Pillow not installed in slim CI")
    def test_pre_screener_catches_comic_with_law_text_and_underscore_docx(self):
        ps_mod = importlib.import_module("src.pre_screener")
        img = Image.new("RGB", (400, 600), color=(235, 220, 120))
        img_io = io.BytesIO()
        img.save(img_io, format="JPEG")
        img_bytes = img_io.getvalue()

        # Mô phỏng cspdcomicscreen.pdf: có ảnh comic phủ >70% ở thân sách KÈM chữ bong bóng thoại + từ University/Law
        pdf_doc = fitz.open()
        p0 = pdf_doc.new_page(width=400, height=600)
        p0.insert_image(fitz.Rect(0, 0, 400, 600), stream=img_bytes)
        p1 = pdf_doc.new_page(width=400, height=600)
        p1.insert_text((40, 80), "Duke University Law Copyright Fair Use Creative Commons License Chapter 1")
        for idx in range(6):
            p = pdf_doc.new_page(width=400, height=600)
            p.insert_image(fitz.Rect(0, 0, 400, 600), stream=img_bytes)
            p.insert_text(
                (40, 80),
                f"Page {idx + 3} speech bubble dialogue scene hero talking about fair use law and copyright movie clips in court today!",
            )
        comic_pdf = pdf_doc.tobytes()
        pdf_doc.close()

        prof = ps_mod.scan_full_text_and_image_profile(comic_pdf, "pdf", "cspdcomicscreen.pdf")
        self.assertTrue(prof["has_comic_image_profile"])
        self.assertTrue(prof["fn_comic_fiction"])
        self.assertGreaterEqual(len(prof["thumbnails_jpeg"]), 2)

        scr_hold = ps_mod.screen_document_stratified(comic_pdf, "pdf", "cspdcomicscreen.pdf", skip_ai=True)
        self.assertFalse(scr_hold["passed"])
        self.assertEqual(scr_hold["moderation_category"], "manga_comic")

        # Mô phỏng truyen_boylove_sau_con_mua.docx đặt tên không dấu nối '_'
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr(
                "[Content_Types].xml",
                '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                '<Default Extension="xml" ContentType="application/xml"/>'
                '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
            )
            zf.writestr(
                "word/document.xml",
                '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:body><w:p><w:r><w:t>Chuong 1: Sau con mua anh va cau dung duoi mai hien truong cap ba.</w:t></w:r></w:p></w:body></w:document>',
            )
        docx_res = ps_mod.screen_document_stratified(buf.getvalue(), "docx", "truyen_boylove_sau_con_mua.docx", skip_ai=True)
        self.assertFalse(docx_res["passed"])
        self.assertTrue(docx_res["skip_strike"])

    def test_embedding_moderator_and_post_ocr_gate(self):
        ps_mod = importlib.import_module("src.pre_screener")
        emb_mod = importlib.import_module("src.embedding_moderator")

        def _mock_embed(texts, mode="passage"):
            vecs = []
            for t in texts:
                tl = (t or "").lower()
                if any(k in tl for k in ("quấn lấy nhau", "cảnh nóng", "erotica", "tình dục đồng tính", "giường chiếu", "rên rỉ", "đam mỹ", "boylove")):
                    vecs.append([0.05, 0.99, 0.05])
                elif any(k in tl for k in ("comic", "manga", "truyện tranh", "bong bóng")):
                    vecs.append([0.05, 0.2, 0.97])
                else:
                    vecs.append([0.99, 0.05, 0.05])
            return vecs

        pages_texts = [
            "Chương 1: Giáo trình đại học giải tích vi phân và đạo hàm cơ bản.",
            "Chương 2: Định lý giá trị trung bình và bài tập ứng dụng.",
            "Hai chàng trai quấn lấy nhau dưới ánh đèn mờ và hơi thở gấp gáp đầy rên rỉ trên giường.",
        ]
        emb_eval = emb_mod.score_segments_with_embeddings(pages_texts, embed_fn=_mock_embed)
        self.assertTrue(emb_eval["available"])
        self.assertIn(emb_eval["risk"], ("suspect", "high"))
        self.assertEqual(emb_eval["topCandidateIndices"][0], 2)

        post_bad = ps_mod.screen_extracted_chunks_post_ocr(
            [
                {"text": "Trang 1 mở đầu"},
                {"text": "Hai chàng trai quấn lấy nhau, rên rỉ cảnh nóng giường chiếu"},
                {"text": "Thêm cảnh nóng giường chiếu quấn lấy nhau"},
            ],
            filename="Giao_trinh_Triet.pdf",
            embed_fn=_mock_embed,
        )
        self.assertFalse(post_bad["passed"])

        post_ok = ps_mod.screen_extracted_chunks_post_ocr(
            [
                {"text": "Chương 1: Giáo trình giải phẫu học và sinh lý người đại học y khoa, định nghĩa cơ chế nội tiết."},
                {"text": "Chương 2: Bài tập phân tích bệnh học và tài liệu tham khảo lâm sàng."},
            ],
            filename="Giai_phau_hoc.pdf",
            embed_fn=_mock_embed,
        )
        self.assertTrue(post_ok["passed"])

    def test_vietnamese_personal_pii_and_internal_dossier_blocked_across_txt_and_pdf(self):
        ps_mod = importlib.import_module("src.pre_screener")

        synthetic_dossier = (
            "LÝ LỊCH TỰ KHAI\nLƯU HÀNH NỘI BỘ\n"
            "I- SƠ LƯỢC LÝ LỊCH\n"
            "Họ và tên khai sinh (3): NGUYỄN VĂN A\n"
            "Nơi đăng ký hộ khẩu thường trú (12): Xã Bình An, Huyện Bắc Bình\n"
            "Nơi ở hiện nay (13): Xã Bình An, Huyện Bắc Bình\n"
            "III- QUAN HỆ GIA ĐÌNH\n"
            "- Số CCCD: 060099000001; Nơi cấp: Cục Cảnh sát QLHC về TTXH-BCA\n"
            "VI- CAM ĐOAN VỀ LÝ LỊCH\n"
            "XÁC NHẬN CỦA UBND XÃ, PHƯỜNG, THỊ TRẤN\n"
        )
        txt_fast = ps_mod.screen_fast_pre_ocr_gate(synthetic_dossier.encode("utf-8"), "txt", "Ly_Lich_Tu_Khai.txt")
        self.assertFalse(txt_fast["passed"])
        self.assertEqual(txt_fast["moderation_category"], "personal_pii_junk")

        txt_full = ps_mod.screen_document_stratified(
            synthetic_dossier.encode("utf-8"),
            "txt",
            "Ly_Lich_Tu_Khai.txt",
            skip_ai=True,
        )
        self.assertFalse(txt_full["passed"])
        self.assertEqual(txt_full["moderation_category"], "personal_pii_junk")

        # Nhánh PDF cũng phải bật resume_pii_junk tương tự TXT/DOCX (kể cả khi fitz chỉ là stub trên CI)
        if ps_mod.fitz is not None and getattr(ps_mod.fitz, "__file__", None) and hasattr(ps_mod.fitz, "open"):
            pdf_doc = ps_mod.fitz.open()
            pdf_doc.new_page()
            pdf_bytes = pdf_doc.tobytes()
            pdf_doc.close()
        else:
            pdf_bytes = b"%PDF-1.4\n%%EOF"
        pdf_prof = ps_mod.scan_full_text_and_image_profile(
            pdf_bytes,
            "pdf",
            "Ly_Lich_Tu_Khai.pdf",
            run_embedding=False,
            parsed_pages_override=[synthetic_dossier],
        )
        self.assertTrue(pdf_prof["resume_pii_junk"])

        # Giáo trình luật có nhắc khái niệm CCCD / hộ khẩu thường trú không bị chặn nhầm
        law_lecture = (
            "Giáo trình Luật Hành chính Việt Nam - Chương 3: Quy định quản lý cư trú.\n"
            "Định nghĩa hộ khẩu thường trú và số CCCD trong bài giảng đại học, kèm câu hỏi ôn tập học phần."
        )
        self.assertFalse(ps_mod._looks_like_resume_or_pii([law_lecture], academic_hits=3))


if __name__ == "__main__":
    unittest.main()
