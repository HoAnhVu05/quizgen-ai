# -*- coding: utf-8 -*-
"""
Kiểm thử đơn vị cho Phase 1 & Phase 2:
- Giới hạn 300 trang CHỈ áp dụng cho trang cần OCR (file PDF chữ > 300 trang vẫn đi bình thường)
- PDF hỗn hợp (text + ảnh scan) tách chính xác `textOkPages` vs `ocrNeededPages`
- Phát hiện trang dị biệt (outlier) 100% số trang + kiểm tra ảnh nhúng trong DOCX (`word/media/*`)
- Tiền lọc `screen_fast_pre_ocr_gate` không chặn oan PDF scan ảnh thành `manga_comic`
- Fail-safe hold khi `/embed` + AI gián đoạn và `academic_hits == 0`
- Giữ đoạn ngắn 24-119 ký tự trong `score_segments_with_embeddings`
- Live cancel `ocr_scanned_pdf` & `DocumentParser.parse_pdf` qua `cancel_check`
- `resolve_tesseract_language("en") == "eng"`
- API `POST /documents/{id}/confirm-ocr`, `POST /documents/{id}/cancel`, quota & phân quyền `/retry`/`/share`
"""

import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

try:
    import fitz  # PyMuPDF
    _HAS_FITZ = bool(getattr(fitz, "__file__", None) and hasattr(fitz, "open"))
except Exception:
    fitz = None
    _HAS_FITZ = False

try:
    from PIL import Image, ImageDraw
    _HAS_PIL = bool(getattr(Image, "__file__", None) and hasattr(Image, "new"))
except Exception:
    Image = None
    ImageDraw = None
    _HAS_PIL = False

try:
    from fastapi.testclient import TestClient
    _HAS_FASTAPI = True
except Exception:
    TestClient = None
    _HAS_FASTAPI = False

try:
    import docx as _docx_check
    _HAS_DOCX = bool(getattr(_docx_check, "__file__", None) and hasattr(_docx_check, "Document"))
except Exception:
    _HAS_DOCX = False

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_SVC_DIR = REPO_ROOT / "services" / "document-service"

# Cô lập module `src.*`, `sys.path`, và env khi import document-service để không ghi đè `ai-service`/`auth-service` trong `unittest discover`
_TMP_TEST_DIR = tempfile.mkdtemp(prefix="quizgen_vis_ocr_test_")
_PREV_SRC_MODULES = {
    k: sys.modules.pop(k)
    for k in list(sys.modules.keys())
    if k == "src" or k.startswith("src.")
}
_PREV_SYS_PATH = list(sys.path)
_PREV_ENV = {
    k: os.environ.get(k)
    for k in ("ENVIRONMENT", "DATABASE_URL", "AUTH_DB_PATH", "REDIS_URL")
}
_DOC_SRC_MODULES = {}

for _p in (str(REPO_ROOT), str(DOC_SVC_DIR)):
    if _p in sys.path:
        sys.path.remove(_p)
    sys.path.insert(0, _p)

try:
    os.environ.setdefault("ENVIRONMENT", "development")
    os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP_TEST_DIR, 'test_docs.db').as_posix()}"
    os.environ["AUTH_DB_PATH"] = str(Path(_TMP_TEST_DIR, "test_auth.db"))
    os.environ["REDIS_URL"] = ""

    import src.visual_scan_gate as vsg
    import src.ocr_helper as ocr_helper
    import src.pre_screener as pre_screener
    import src.embedding_moderator as emb_mod
    import src.parser as doc_parser
    from src.vietnamese_lexical_scorer import VietnameseLexicalScorer

    if _HAS_FASTAPI:
        try:
            import src.main as doc_main
        except Exception:
            doc_main = None
    else:
        doc_main = None

    _DOC_SRC_MODULES = {
        k: v
        for k, v in sys.modules.items()
        if k == "src" or k.startswith("src.")
    }
finally:
    for _k in list(sys.modules.keys()):
        if _k == "src" or _k.startswith("src."):
            sys.modules.pop(_k, None)
    sys.modules.update(_PREV_SRC_MODULES)
    sys.path[:] = _PREV_SYS_PATH
    for _k, _v in _PREV_ENV.items():
        if _v is None:
            os.environ.pop(_k, None)
        else:
            os.environ[_k] = _v


def _make_jpeg_bytes(bg_color=(250, 250, 250), stripe_color=None, width=220, height=300) -> bytes:
    img = Image.new("RGB", (width, height), bg_color)
    draw = ImageDraw.Draw(img)
    if stripe_color:
        for y in range(20, height - 20, 12):
            draw.rectangle([20, y, width - 20, y + 4], fill=stripe_color)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


def _build_pdf_bytes(page_specs) -> bytes:
    doc = fitz.open()
    white_scan_jpg = _make_jpeg_bytes((248, 248, 248), stripe_color=(30, 30, 30))
    dark_color_jpg = _make_jpeg_bytes((20, 15, 25), stripe_color=(230, 35, 110))
    for kind, content in page_specs:
        page = doc.new_page(width=595, height=842)
        if kind == "text":
            page.insert_text((50, 72), content, fontsize=11)
        elif kind == "scan":
            page.insert_image(fitz.Rect(20, 20, 575, 822), stream=white_scan_jpg)
        elif kind == "outlier_dark":
            page.insert_image(fitz.Rect(20, 20, 575, 822), stream=dark_color_jpg)
    raw = doc.tobytes()
    doc.close()
    return raw


def _build_docx_bytes(text_body: str, image_blobs) -> bytes:
    buf = io.BytesIO()
    escaped_text = (
        text_body.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p><w:r><w:t>{escaped_text}</w:t></w:r></w:p></w:body>"
        "</w:document>"
    )
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/contenttypes"></Types>',
        )
        zf.writestr("word/document.xml", doc_xml)
        for i, blob in enumerate(image_blobs, start=1):
            zf.writestr(f"word/media/image{i}.jpg", blob)
    return buf.getvalue()


class TestVisualScanAndOcrConfirm(unittest.TestCase):
    _cls_prev_src = None
    _cls_prev_path = None

    @classmethod
    def setUpClass(cls) -> None:
        cls._cls_prev_path = list(sys.path)
        cls._cls_prev_src = {
            k: sys.modules.pop(k)
            for k in list(sys.modules.keys())
            if k == "src" or k.startswith("src.")
        }
        sys.modules.update(_DOC_SRC_MODULES)
        if str(DOC_SVC_DIR) not in sys.path:
            sys.path.insert(0, str(DOC_SVC_DIR))
        if doc_main is not None:
            if getattr(doc_main.engine.url, "database", None):
                os.makedirs(os.path.dirname(doc_main.engine.url.database), exist_ok=True)
            doc_main.Base.metadata.create_all(bind=doc_main.engine)

    @classmethod
    def tearDownClass(cls) -> None:
        if doc_main is not None:
            try:
                doc_main.engine.dispose()
            except Exception:
                pass
        for k in list(sys.modules.keys()):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        if cls._cls_prev_src:
            sys.modules.update(cls._cls_prev_src)
        if cls._cls_prev_path is not None:
            sys.path[:] = cls._cls_prev_path

    @unittest.skipUnless(_HAS_FITZ and _HAS_PIL, "PyMuPDF (fitz) and Pillow required for PDF scan limit test")
    def test_scan_limit_only_applies_to_ocr_pages_not_clean_text(self):
        # PDF thuần chữ 350 trang (> 300 trang) PHẢI không bị chặn bởi ngưỡng scan 300 trang
        clean_specs = [
            ("text", f"Chuong {i}: Giai tich ham so va phuong trinh vi phan co ban danh cho sinh vien dai hoc.")
            for i in range(1, 351)
        ]
        clean_pdf = _build_pdf_bytes(clean_specs)
        res_clean = vsg.inspect_pdf_ocr_and_visual_profile(clean_pdf, max_ocr_limit=300, confirm_threshold=10)
        self.assertEqual(res_clean["totalPages"], 350)
        self.assertEqual(res_clean["ocrNeededPages"], 0)
        self.assertEqual(res_clean["textOkPages"], 350)
        self.assertFalse(res_clean["exceedsOcrPageLimit"])
        self.assertFalse(res_clean["requiresOcrConfirmation"])
        self.assertEqual(res_clean["kind"], "clean_text")

        # PDF scan 12 trang với limit=10 -> bị đánh dấu vượt ngưỡng ngay
        scan_specs = [("scan", "") for _ in range(12)]
        scan_pdf = _build_pdf_bytes(scan_specs)
        res_over = vsg.inspect_pdf_ocr_and_visual_profile(scan_pdf, max_ocr_limit=10, confirm_threshold=5)
        self.assertTrue(res_over["exceedsOcrPageLimit"])
        self.assertEqual(res_over["ocrNeededPages"], 12)
        self.assertFalse(res_over["requiresOcrConfirmation"])

    @unittest.skipUnless(_HAS_FITZ and _HAS_PIL, "PyMuPDF (fitz) and Pillow required for hybrid PDF visual profile test")
    def test_hybrid_pdf_and_outlier_anomaly_ranking(self):
        # 12 trang chữ sạch + 11 trang ảnh scan (trong đó trang index 17 là ảnh tối/màu dị biệt)
        specs = [
            ("text", f"Giao trinh Kinh te vi mo bai {i} trinh bay cung cau thi truong va do co gian.")
            for i in range(12)
        ]
        for j in range(11):
            if j == 5:
                specs.append(("outlier_dark", ""))
            else:
                specs.append(("scan", ""))
        hybrid_pdf = _build_pdf_bytes(specs)
        res = vsg.inspect_pdf_ocr_and_visual_profile(hybrid_pdf, max_ocr_limit=300, confirm_threshold=10)
        self.assertEqual(res["totalPages"], 23)
        self.assertEqual(res["textOkPages"], 12)
        self.assertEqual(res["imageScanPages"], 11)
        self.assertEqual(res["ocrNeededPages"], 11)
        self.assertEqual(res["kind"], "hybrid_pdf")
        self.assertTrue(res["requiresOcrConfirmation"])
        self.assertFalse(res["exceedsOcrPageLimit"])
        self.assertIn(17, res["anomalyPageIndices"])
        self.assertGreaterEqual(len(res["thumbnailsJpeg"]), 2)

    @unittest.skipUnless(_HAS_PIL, "Pillow required for DOCX embedded media JPEG test")
    def test_docx_embedded_media_trap_detected(self):
        large_img = _make_jpeg_bytes((25, 20, 40), stripe_color=(240, 50, 120), width=400, height=560)
        docx_bytes = _build_docx_bytes("Xem tai lieu dinh kem", [large_img, large_img, large_img, large_img])
        prof = vsg.extract_docx_media_profile(docx_bytes, text_chars=21)
        self.assertTrue(prof["hasAnyImages"])
        self.assertEqual(prof["largeImageCount"], 4)
        self.assertTrue(prof["suspectedVisualHeavy"])
        self.assertGreaterEqual(len(prof["thumbnailsJpeg"]), 2)

    def test_estimate_ocr_duration_and_tesseract_lang(self):
        est = vsg.estimate_ocr_duration(120, queue_ahead=1)
        self.assertEqual(est["queueAhead"], 1)
        self.assertGreaterEqual(est["estimatedMaxMinutes"], est["estimatedMinMinutes"])
        self.assertIn("phút", est["estimatedLabelVi"])
        self.assertEqual(ocr_helper.resolve_tesseract_language("en"), "eng")

    @unittest.skipUnless(_HAS_FITZ and _HAS_PIL, "PyMuPDF (fitz) and Pillow required for OCR cancel test")
    def test_ocr_scanned_pdf_honors_live_cancel(self):
        scan_pdf = _build_pdf_bytes([("scan", ""), ("scan", ""), ("scan", "")])
        fitz_doc = fitz.open(stream=scan_pdf, filetype="pdf")
        calls = {"n": 0}

        def _fake_ocr_page(*_args, **_kwargs):
            calls["n"] += 1
            return ["Day la trang giao trinh so mot"]

        try:
            with patch.object(ocr_helper, "_has_tesseract_binary", return_value=True):
                with patch.object(ocr_helper, "_tesseract_ocr_page_with_preprocess", side_effect=_fake_ocr_page):
                    ocr_helper.ocr_scanned_pdf(
                        fitz_doc,
                        lambda s: s.strip(),
                        max_ocr_pages=0,
                        cancel_check=lambda: calls["n"] >= 1,
                    )
            self.assertEqual(calls["n"], 1)
        finally:
            fitz_doc.close()

        # Đồng thời xác minh parse_pdf ném DocumentProcessingCancelled khi cancel_check bật True
        with patch.object(doc_parser, "ocr_scanned_pdf", side_effect=lambda *_a, **_kw: [[]]):
            with self.assertRaises(doc_parser.DocumentProcessingCancelled):
                doc_parser.DocumentParser.parse_pdf(scan_pdf, cancel_check=lambda: True)

    @unittest.skipUnless(_HAS_FITZ and _HAS_PIL, "PyMuPDF (fitz) and Pillow required for pre-OCR gate test")
    def test_fast_pre_ocr_gate_defers_pure_scan_without_manga_false_block(self):
        scan_pdf = _build_pdf_bytes([("scan", ""), ("scan", ""), ("scan", "")])
        res = pre_screener.screen_fast_pre_ocr_gate(
            file_bytes=scan_pdf,
            ext="pdf",
            filename="giao_trinh_giai_tich_scan.pdf",
        )
        self.assertTrue(res["passed"])

    def test_embedding_moderator_keeps_short_24_char_toxic_segment(self):
        segments = [
            "Đây là một đoạn văn bản học thuật rất dài về cấu trúc dữ liệu và giải thuật cơ bản dành cho sinh viên công nghệ thông tin năm hai tại trường đại học.",
            "Đây là đoạn văn bản học thuật thứ hai rất dài trình bày về cây nhị phân tìm kiếm, đồ thị có hướng và thuật toán tìm đường đi ngắn nhất Dijkstra.",
            "phim sex 18+ clip nóng mới nhất hôm nay",  # ~40 ký tự (< 120 nhưng >= 24)
        ]
        captured = {}

        def _fake_embed_fn(texts, _mode="passage"):
            captured["count"] = len(texts)
            captured["texts"] = list(texts)
            return [[0.01] * 8 for _ in texts]

        emb_mod.score_segments_with_embeddings(segments, embed_fn=_fake_embed_fn)

        # Anchor batch (nếu có) + 1 lần batch chấm điểm 3 đoạn văn bản
        self.assertTrue(any("clip nóng" in t for t in captured.get("texts", [])))
        self.assertGreaterEqual(captured.get("count", 0), 3)

    def test_fail_safe_hold_when_embed_and_ai_unavailable(self):
        non_academic_text = (
            "Chiều nay trời mưa to quá tôi đi mua bánh mì ăn với bạn bè ở góc phố nhỏ gần công viên trung tâm rồi về nhà nghỉ ngơi. " * 4
        )
        with patch.object(pre_screener, "_load_gemini_keys", return_value=[]):
            res = pre_screener.screen_document_stratified(
                file_bytes=b"",
                ext="txt",
                filename="random_note.txt",
                skip_ai=False,
                embed_fn=lambda _texts, _mode="passage": None,
                parsed_pages_override=[non_academic_text],
            )
        self.assertFalse(res["passed"])
        self.assertTrue(res.get("skip_strike"))
        self.assertEqual(res.get("moderation_status"), "quarantined")

    @unittest.skipUnless(_HAS_FASTAPI and _HAS_FITZ and _HAS_PIL and doc_main is not None, "FastAPI, fitz, and Pillow required for OCR confirm/cancel API test")
    def test_confirm_ocr_and_cancel_and_permission_guards(self):
        client = TestClient(doc_main.app)
        sample_pdf = Path(_TMP_TEST_DIR, "scan_confirm_test.pdf")
        sample_pdf.write_bytes(_build_pdf_bytes([("scan", ""), ("scan", "")]))

        db = doc_main.SessionLocal()
        try:
            doc_wait_id = "doc-ocr-wait-001"
            doc_other_id = "doc-other-owner-001"
            for did in (doc_wait_id, doc_other_id):
                existing = db.query(doc_main.DocumentDB).filter_by(id=did).first()
                if existing:
                    db.delete(existing)
            db.commit()

            wait_doc = doc_main.DocumentDB(
                id=doc_wait_id,
                user_id="usr-owner-1",
                name="Giai_Tich_Scan.pdf",
                file_path=str(sample_pdf),
                file_size="1.0 MB",
                total_pages=20,
                chapters_count=0,
                status="awaiting_ocr_confirm",
                progress=18,
                ocr_meta_json=json.dumps({"ocrNeededPages": 20, "estimatedLabelVi": "khoảng 1-2 phút"}),
            )
            other_doc = doc_main.DocumentDB(
                id=doc_other_id,
                user_id="usr-owner-2",
                name="Tai_Lieu_Nguoi_Khac.pdf",
                file_path=str(sample_pdf),
                file_size="1.0 MB",
                total_pages=10,
                chapters_count=1,
                status="ready",
                progress=100,
            )
            db.add(wait_doc)
            db.add(other_doc)
            db.commit()
        finally:
            db.close()

        doc_main.app.dependency_overrides[doc_main.get_current_user_id] = lambda: "usr-intruder"
        doc_main.app.dependency_overrides[doc_main.get_optional_user_info] = lambda: {
            "id": "usr-intruder",
            "user_id": "usr-intruder",
            "role": "lecturer",
            "email": "intruder@uth.edu.vn",
        }
        try:
            r_forbid_ocr = client.post(f"/documents/{doc_wait_id}/confirm-ocr", json={"action": "proceed"})
            self.assertEqual(r_forbid_ocr.status_code, 403)

            r_forbid_retry = client.post(f"/documents/{doc_other_id}/retry")
            self.assertEqual(r_forbid_retry.status_code, 403)

            r_forbid_share = client.post(f"/documents/{doc_other_id}/share", json={"isShared": True, "sharingScope": "public"})
            self.assertEqual(r_forbid_share.status_code, 403)

            # Chủ sở hữu xác nhận tiếp tục OCR
            doc_main.app.dependency_overrides[doc_main.get_current_user_id] = lambda: "usr-owner-1"
            doc_main.app.dependency_overrides[doc_main.get_optional_user_info] = lambda: {
                "id": "usr-owner-1",
                "user_id": "usr-owner-1",
                "role": "lecturer",
                "email": "owner1@uth.edu.vn",
            }
            import inspect
            orig_pipeline = doc_main.process_document_pipeline
            with patch.object(doc_main, "get_user_plan_tier", return_value="PRO_MONTH"):
                with patch.object(doc_main, "process_document_pipeline") as mock_pipe:
                    r_ok = client.post(f"/documents/{doc_wait_id}/confirm-ocr", json={"action": "proceed"})
                    self.assertTrue(mock_pipe.called)
                    bound = inspect.signature(orig_pipeline).bind(*mock_pipe.call_args.args, **mock_pipe.call_args.kwargs)
                    self.assertEqual(bound.arguments["document_id"], doc_wait_id)
                    self.assertTrue(bound.arguments["use_ocr_lane"])
                    self.assertTrue(bound.arguments["skip_visual_confirm"])
            self.assertEqual(r_ok.status_code, 200)
            self.assertEqual(r_ok.json().get("status"), "processing")

            # Bấm lần thứ 2 -> 409 Conflict (chống double-click)
            r_dup = client.post(f"/documents/{doc_wait_id}/confirm-ocr", json={"action": "proceed"})
            self.assertEqual(r_dup.status_code, 409)

            # Bấm hủy tác vụ đang chạy
            r_cancel = client.post(f"/documents/{doc_wait_id}/cancel")
            self.assertEqual(r_cancel.status_code, 200)
            self.assertEqual(r_cancel.json().get("status"), "cancelled")

            # Bấm Quét lại (retry-scan) trên tài liệu đã hủy -> khởi động lại pipeline về trạng thái screening
            with patch.object(doc_main, "get_user_plan_tier", return_value="PRO_MONTH"), \
                 patch.object(doc_main, "check_upload_allowed", return_value={"allowed": True}), \
                 patch.object(doc_main, "get_tier_policy", return_value={"max_docs": 100, "max_mb": 50}), \
                 patch.object(doc_main, "process_document_pipeline") as mock_retry_pipe:
                r_retry_scan = client.post(f"/documents/{doc_wait_id}/retry-scan")
                self.assertEqual(r_retry_scan.status_code, 200)
                self.assertEqual(r_retry_scan.json().get("status"), "processing")
                self.assertTrue(mock_retry_pipe.called)

            # Nếu hủy lại rồi xóa file gốc trên đĩa -> retry-scan phải từ chối (400) vì file gốc không còn trên máy chủ
            r_cancel2 = client.post(f"/documents/{doc_wait_id}/cancel")
            self.assertEqual(r_cancel2.status_code, 200)
            sample_pdf.unlink(missing_ok=True)
            with patch.object(doc_main, "get_user_plan_tier", return_value="PRO_MONTH"), \
                 patch.object(doc_main, "check_upload_allowed", return_value={"allowed": True}), \
                 patch.object(doc_main, "get_tier_policy", return_value={"max_docs": 100, "max_mb": 50}):
                r_retry_missing = client.post(f"/documents/{doc_wait_id}/retry-scan")
                self.assertEqual(r_retry_missing.status_code, 400)
        finally:
            doc_main.app.dependency_overrides.clear()

    @unittest.skipUnless(_HAS_DOCX, "python-docx required for DOCX semantic textbox/MathType test")
    def test_docx_textbox_style_nested_footnote_smartart_and_mathtype_warning(self):
        import docx as _docx
        from docx.oxml import parse_xml

        buf = io.BytesIO()
        d = _docx.Document()
        # Đặt font VNI-Times trên Normal Style thay vì trực tiếp trên từng run
        st_el = d.styles["Normal"]._element
        rpr = parse_xml('<w:rPr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:rFonts w:ascii="VNI-Times" w:hAnsi="VNI-Times"/></w:rPr>')
        st_el.append(rpr)
        d.add_paragraph("Ñieàu kieän caân baèng")

        # Chèn TextBox (<w:txbxContent>) chứa VNI + công thức OMML
        p_tb = d.add_paragraph()
        tb_xml = parse_xml(
            '<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math">'
            '<w:drawing><w:txbxContent><w:p>'
            '<w:r><w:t>Coâng thöùc: </w:t></w:r>'
            '<m:oMath><m:f><m:num><m:r><m:t>a</m:t></m:r></m:num><m:den><m:r><m:t>b</m:t></m:r></m:den></m:f></m:oMath>'
            '</w:p></w:txbxContent></w:drawing></w:r>'
        )
        p_tb._element.append(tb_xml)

        # Bảng chính chứa bảng con lồng bên trong ô
        tbl = d.add_table(rows=2, cols=2)
        tbl.cell(0, 0).text = "Muc"
        tbl.cell(0, 1).text = "Mo ta"
        tbl.cell(1, 0).text = "Chinh"
        nested_tbl_xml = parse_xml(
            '<w:tbl xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:tr><w:tc><w:p><w:r><w:t>OCon1</w:t></w:r></w:p></w:tc>'
            '<w:tc><w:p><w:r><w:t>OCon2</w:t></w:r></w:p></w:tc></w:tr>'
            '</w:tbl>'
        )
        tbl.cell(1, 1)._tc.append(nested_tbl_xml)

        # Chèn 1 OLE MathType reference (ProgID="Equation.DSMT4") vào document
        p_eq = d.add_paragraph()
        p_eq._element.append(
            parse_xml(
                '<w:r xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                'xmlns:o="urn:schemas-microsoft-com:office:office">'
                '<w:object><o:OLEObject Type="Embed" ProgID="Equation.DSMT4"/></w:object></w:r>'
            )
        )
        d.save(buf)

        # Bổ sung word/footnotes.xml, word/diagrams/data1.xml và word/media/image1.wmf vào gói ZIP DOCX
        zbuf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(buf.getvalue()), "r") as zin, zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                zout.writestr(item, zin.read(item.filename))
            zout.writestr(
                "word/footnotes.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<w:footnotes xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                '<w:footnote w:id="1"><w:p><w:r><w:t>Chu thich cuoi trang quan trong</w:t></w:r></w:p></w:footnote>'
                '</w:footnotes>',
            )
            zout.writestr(
                "word/diagrams/data1.xml",
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<dgm:dataModel xmlns:dgm="http://schemas.openxmlformats.org/drawingml/2006/diagram" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                '<dgm:ptLst>'
                '<dgm:pt modelId="1" type="node"><dgm:t><a:p><a:r><a:t>Buoc 1 Khoi tao</a:t></a:r></a:p></dgm:t></dgm:pt>'
                '<dgm:pt modelId="2" type="node"><dgm:t><a:p><a:r><a:t>Buoc 2 Kiem tra</a:t></a:r></a:p></dgm:t></dgm:pt>'
                '</dgm:ptLst></dgm:dataModel>',
            )
            zout.writestr("word/media/equation1.wmf", b"\xd7\xcd\xc6\x9a" + b"\x00" * 600)

        warnings_out = []
        meta_out = {}
        pages = doc_parser.DocumentParser.parse_docx(
            zbuf.getvalue(),
            warnings_out=warnings_out,
            meta_out=meta_out,
        )
        full_txt = "\n".join(p["text"] for p in pages)
        self.assertIn("Điều kiện cân bằng", full_txt)
        self.assertIn("Công thức", full_txt)
        self.assertIn(r"\frac{a}{b}", full_txt)
        self.assertIn("OCon1", full_txt)
        self.assertIn("OCon2", full_txt)
        self.assertIn("Chu thich cuoi trang quan trong", full_txt)
        self.assertIn("Buoc 1 Khoi tao", full_txt)
        self.assertEqual(meta_out.get("unsupportedMathTypeCount"), 1)
        self.assertTrue(any("MathType" in w for w in warnings_out))

    @unittest.skipUnless(_HAS_DOCX and _HAS_PIL, "python-docx and Pillow required for DOCX hybrid OCR test")
    def test_docx_hybrid_low_text_many_images_runs_ocr(self):
        import docx as _docx
        from docx.shared import Inches

        buf = io.BytesIO()
        d = _docx.Document()
        d.add_paragraph("Tài liệu ôn tập chương 1")
        for idx in range(3):
            page_jpg = _make_jpeg_bytes((240 + idx, 242, 245), stripe_color=(20 + idx * 10, 20, 20), width=400, height=550)
            d.add_picture(io.BytesIO(page_jpg), width=Inches(4))
        d.save(buf)

        with patch.object(ocr_helper, "ocr_image_blobs", return_value=["Nội dung OCR từ ảnh 1", "Nội dung OCR từ ảnh 2"]) as mocked_ocr:
            meta_out = {}
            pages = doc_parser.DocumentParser.parse_docx(buf.getvalue(), meta_out=meta_out)
            mocked_ocr.assert_called_once()
        joined = "\n".join(p["text"] for p in pages)
        self.assertIn("Tài liệu ôn tập chương 1", joined)
        self.assertIn("Nội dung OCR từ ảnh 1", joined)
        self.assertEqual(meta_out.get("docxOcrPages"), 2)

    @unittest.skipUnless(_HAS_FITZ, "PyMuPDF (fitz) required for PDF vector outlines test")
    def test_pdf_vector_outlines_not_blocked_as_empty_and_triggers_ocr_gate(self):
        doc = fitz.open()
        page = doc.new_page(width=595, height=842)
        shape = page.new_shape()
        for i in range(40):
            y = 60 + i * 15
            shape.draw_rect(fitz.Rect(60, y, 240, y + 6))
        shape.finish(color=(0, 0, 0))
        shape.commit()
        vec_pdf = doc.tobytes()
        doc.close()

        gate_res = pre_screener.screen_fast_pre_ocr_gate(
            file_bytes=vec_pdf,
            ext="pdf",
            filename="giao_trinh_vector_outlines.pdf",
        )
        self.assertTrue(gate_res["passed"])

        vis_prof = vsg.inspect_pdf_ocr_and_visual_profile(vec_pdf, max_ocr_limit=300, confirm_threshold=1)
        self.assertGreaterEqual(vis_prof["ocrNeededPages"], 1)
        self.assertTrue(vis_prof["requiresOcrConfirmation"])

    @unittest.skipUnless(_HAS_FITZ, "PyMuPDF (fitz) required for PDF 3-column layout test")
    def test_pdf_three_column_layout_reading_order(self):
        doc = fitz.open()
        page = doc.new_page(width=600, height=842)
        for row_i in range(7):
            y = 100 + row_i * 22
            page.insert_text((30, y), f"Cot1 hang {row_i}", fontsize=10)
            page.insert_text((230, y), f"Cot2 hang {row_i}", fontsize=10)
            page.insert_text((430, y), f"Cot3 hang {row_i}", fontsize=10)
        three_col_pdf = doc.tobytes()
        doc.close()

        pages = doc_parser.DocumentParser.parse_pdf(three_col_pdf)
        txt = pages[0]["text"]
        self.assertLess(txt.index("Cot1 hang 6"), txt.index("Cot2 hang 0"))
        self.assertLess(txt.index("Cot2 hang 6"), txt.index("Cot3 hang 0"))

    def test_fake_ascii_cmap_gibberish_vs_real_english_textbook(self):
        fake_ascii = " ".join(
            ["ngqn", "tqc", "trng", "khg", "chc", "phqng", "thc", "bng", "dng", "nhg"] * 5
        )
        ev_bad = VietnameseLexicalScorer.assess_text(fake_ascii)
        self.assertTrue(ev_bad["needs_ocr"])
        self.assertFalse(ev_bad["is_foreign_or_ascii"])

        real_english = (
            "Chapter 1 introduces linear algebra and vector spaces for undergraduate engineering students. "
            "In this section we examine matrices, eigenvalues, orthogonal projections, and numerical stability "
            "with examples and exercises that demonstrate how these theorems apply to real problems."
        )
        ev_en = VietnameseLexicalScorer.assess_text(real_english)
        self.assertTrue(ev_en["is_foreign_or_ascii"])
        self.assertFalse(ev_en["needs_ocr"])

        english_math_with_mu_times = (
            "In information theory and statistical inference, we consider the binary matrix product ×j and ×××× "
            "where the prior mean µ and variance σµ and component µk satisfy the condition for every sample "
            "in the ensemble of vectors from the channel coding theorem and decoding algorithm. " * 4
        )
        ev_stem = VietnameseLexicalScorer.assess_text(english_math_with_mu_times)
        self.assertTrue(ev_stem["is_foreign_or_ascii"])
        self.assertFalse(ev_stem["needs_ocr"])

    def test_gemini_503_retry_and_lite_fallback(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        seen_urls = []

        class _FakeResp:
            def __init__(self, code, data=None):
                self.status_code = code
                self._data = data or {}

            def json(self):
                return self._data

        class _FakeClient:
            def __init__(self, timeout=20.0):
                self.timeout = timeout

            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

            def post(self, url, json=None):
                seen_urls.append(url)
                if "gemini-2.5-flash-lite" in url and "key=k0" in url:
                    return _FakeResp(200, {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})
                if "key=k1" in url:
                    return _FakeResp(404)
                return _FakeResp(503)

        fake_httpx = SimpleNamespace(Client=_FakeClient)
        with patch.object(vsg.time, "sleep", return_value=None):
            res = list(vsg.iter_gemini_generate_responses(["k0", "k1"], {"contents": []}, fake_httpx))

        self.assertEqual(len(res), 1)
        self.assertTrue(any("gemini-2.5-flash-lite" in u and "key=k0" in u for u in seen_urls))
        # Dead 404 key k1 must not be retried during transient fallback pass
        self.assertEqual(sum("key=k1" in u for u in seen_urls), 1)
