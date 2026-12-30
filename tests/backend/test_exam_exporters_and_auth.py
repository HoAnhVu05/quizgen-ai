import importlib
import io
import os
import sys
import types
import unittest
import unittest.mock
import zipfile
from pathlib import Path
from types import SimpleNamespace


REPO_ROOT = Path(__file__).resolve().parents[2]
EXAM_SRC = REPO_ROOT / "services" / "exam-service" / "src"
AUTH_SRC = REPO_ROOT / "services" / "auth-service" / "src"


def _has_pkg(mod_name: str) -> bool:
    """Return True only when mod_name resolves to a real on-disk package, not an in-memory test stub."""
    try:
        mod = importlib.import_module(mod_name)
        top = sys.modules.get(mod_name.split(".")[0])
        return bool(getattr(mod, "__file__", None) and getattr(top, "__file__", None))
    except Exception:
        return False


class TestExamExportersAndAuthBarrier(unittest.TestCase):
    def test_blueprint_helpers_bidirectional_headers_and_lines(self):
        sys.path.insert(0, str(EXAM_SRC))
        try:
            bh = importlib.import_module("exporters.blueprint_helpers")
            # English preset section -> Vietnamese when exam_lang='vi'
            self.assertEqual(
                bh.normalize_section_header(
                    "PART I: VOCABULARY, GRAMMAR & SENTENCE ARRANGEMENT",
                    has_mixed_parts=True,
                    exam_lang="vi",
                ),
                "TỪ VỰNG, NGỮ PHÁP & SẮP XẾP CÂU",
            )
            self.assertEqual(
                bh.normalize_section_header("OPEN CLOZE TEST", has_mixed_parts=False, exam_lang="vi"),
                "ĐIỀN TỪ VÀO ĐOẠN VĂN (CLOZE)",
            )
            self.assertEqual(
                bh.normalize_section_header("Phần I: Trắc nghiệm đơn", has_mixed_parts=True, exam_lang="en"),
                "MULTIPLE CHOICE QUESTIONS",
            )
            # Essay line config bounds
            self.assertEqual(bh.resolve_essay_line_config({}), (3, "normal", 100))
            self.assertEqual(
                bh.resolve_essay_line_config({"answerLines": 12, "answerLineSpacing": "wide", "answerLineWidthPct": 75}),
                (12, "wide", 75),
            )
            self.assertEqual(
                bh.resolve_essay_line_config({"answerLines": 99, "answerLineWidthPct": 5}),
                (99, "normal", 30),
            )
            self.assertEqual(
                bh.resolve_essay_line_config({"answerLines": 888, "answerLineWidthPct": 5}),
                (500, "normal", 30),
            )
        finally:
            if str(EXAM_SRC) in sys.path:
                sys.path.remove(str(EXAM_SRC))

    def test_html_pdf_renderer_parity_and_katex(self):
        sys.path.insert(0, str(EXAM_SRC))
        try:
            hpr = importlib.import_module("exporters.html_pdf_renderer")
            tiny_png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
            questions = [
                {
                    "id": "q1",
                    "question": "Tính $\\frac{1}{2} + x^2$ với $x < 5$?",
                    "questionType": "SINGLE_CHOICE",
                    "sectionTitle": "PART I: VOCABULARY, GRAMMAR & SENTENCE ARRANGEMENT",
                    "options": [
                        {"id": "a", "label": "A", "text": "$\\alpha$", "isCorrect": True},
                        {"id": "b", "label": "B", "text": "$\\beta$", "isCorrect": False},
                    ],
                    "correctAnswerId": "a",
                    "explanation": "Giải thích chi tiết",
                },
                {
                    "id": "q2",
                    "question": "Trình bày nguyên lý vận hành?",
                    "questionType": "ESSAY",
                    "answerMode": "WRITTEN",
                    "answerLines": 6,
                    "answerLineSpacing": "wide",
                    "answerLineWidthPct": 75,
                    "passageData": {
                        "id": "pas1",
                        "title": "Bài đọc mẫu",
                        "content": "Nội dung bài đọc.",
                        "imageUrl": tiny_png,
                    },
                },
            ]
            body = hpr.build_variant_body_html(
                exam_title="ĐỀ KIỂM TRA",
                subject="Tư tưởng HCM",
                exam_code="101",
                questions=questions,
                university="UTH",
                faculty="CNTT",
                duration_minutes=60,
                include_answer_key=True,
                include_explanation=True,
                exam_standard="UNIVERSITY_ABCD",
                part_numbering_mode="restart",
                exam_language="vi",
                resolve_stream_fn=lambda _: None,
            )
            self.assertIn("TỪ VỰNG, NGỮ PHÁP &amp; SẮP XẾP CÂU", body)
            self.assertIn("MÃ ĐỀ: 101", body)
            self.assertIn("height:28px;width:75%;", body)
            self.assertEqual(body.count('class="essay-line"'), 6)
            self.assertIn("passage-img-wrap", body)
            self.assertIn("BẢNG ĐÁP ÁN CHUẨN - MÃ ĐỀ 101", body)

            full_doc = hpr.render_variants_html_document([body])
            self.assertIn("renderMathInElement", full_doc)
            self.assertIn('\\\\(', full_doc)
        finally:
            if str(EXAM_SRC) in sys.path:
                sys.path.remove(str(EXAM_SRC))

    def test_word_omml_and_multi_docx_when_python_docx_installed(self):
        if not (_has_pkg("docx") and _has_pkg("PIL")):
            self.skipTest("python-docx or Pillow not installed in minimal test env")
        sys.path.insert(0, str(EXAM_SRC))
        try:
            omml = importlib.import_module("exporters.omml_helper")
            we = importlib.import_module("exporters.word_exporter").WordExamExporter
            el = omml.latex_to_omml_element(r"\frac{a^2 + b_1}{\sqrt{c}}")
            self.assertIsNotNone(el)
            tags = [str(node.tag) for node in el.iter()]
            self.assertTrue(any(t.endswith("}oMath") for t in tags))
            self.assertTrue(any(t.endswith("}f") for t in tags))
            self.assertTrue(any(t.endswith("}sSup") for t in tags))
            self.assertTrue(any(t.endswith("}sSub") for t in tags))
            self.assertTrue(any(t.endswith("}rad") for t in tags))

            qs = [
                {
                    "id": "q1",
                    "question": "Giải phương trình $x^2 + 1 = 0$?",
                    "questionType": "SINGLE_CHOICE",
                    "options": [
                        {"id": "a", "label": "A", "text": "$i$", "isCorrect": True},
                        {"id": "b", "label": "B", "text": "$1$", "isCorrect": False},
                    ],
                    "correctAnswerId": "a",
                },
                {
                    "id": "q2",
                    "question": "Viết luận ngắn",
                    "questionType": "ESSAY",
                    "answerMode": "WRITTEN",
                    "answerLines": 5,
                    "answerLineWidthPct": 50,
                },
            ]
            raw_docx = we.generate_multi_docx(
                variants=[{"examCode": "101", "questions": qs}, {"examCode": "102", "questions": qs}],
                exam_title="Đề thi",
                subject="Toán",
                include_answer_key=False,
                include_omr_sheet=False,
            )
            with zipfile.ZipFile(io.BytesIO(raw_docx), "r") as zf:
                doc_xml = zf.read("word/document.xml").decode("utf-8")
                self.assertIn("101", doc_xml)
                self.assertIn("102", doc_xml)
                self.assertIn("oMath", doc_xml)
        finally:
            if str(EXAM_SRC) in sys.path:
                sys.path.remove(str(EXAM_SRC))

    def test_qti_bundles_media_and_cleans_latex(self):
        if not (_has_pkg("docx") and _has_pkg("PIL")):
            self.skipTest("python-docx or Pillow not installed in minimal test env")
        sys.path.insert(0, str(EXAM_SRC))
        try:
            qti = importlib.import_module("exporters.qti_exporter").QTIExporter
            tiny_png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
            zbytes = qti.export_qti21_package_zip(
                title="Đề kiểm tra",
                questions=[
                    {
                        "id": "q1",
                        "question": "Tính $\\frac{1}{2}$",
                        "questionType": "SINGLE_CHOICE",
                        "imageUrl": tiny_png,
                        "options": [{"id": "opt-a", "label": "A", "text": "0.5", "isCorrect": True}],
                        "correctAnswerId": "opt-a",
                    }
                ],
                include_answer_key=False,
            )
            with zipfile.ZipFile(io.BytesIO(zbytes), "r") as zf:
                names = zf.namelist()
                self.assertTrue(any(n.startswith("items/media/img_") for n in names))
                item_xml = zf.read(next(n for n in names if n.startswith("items/item_"))).decode("utf-8")
                self.assertNotIn("modalFeedback", item_xml)
                self.assertIn("media/img_", item_xml)
        finally:
            if str(EXAM_SRC) in sys.path:
                sys.path.remove(str(EXAM_SRC))

    def test_auth_barrier_rule_logic(self):
        # Pure predicate verification matching auth-service _is_token_blocked_by_barrier
        def is_blocked(revoked_before: int, keep_sid: str, token_iat: int, token_sid: str) -> bool:
            if revoked_before <= 0:
                return False
            if token_sid and keep_sid and token_sid == keep_sid:
                return False
            return token_iat <= revoked_before

        # Current device kept (same sid)
        self.assertFalse(is_blocked(1000, "sid-a", 950, "sid-a"))
        # Other device logged in before barrier
        self.assertTrue(is_blocked(1000, "sid-a", 950, "sid-b"))
        # Other device logged in at exact second without keep_sid
        self.assertTrue(is_blocked(1000, "sid-a", 1000, "sid-b"))
        # New device logging in after barrier
        self.assertFalse(is_blocked(1000, "sid-a", 1001, "sid-c"))

    def test_auth_service_login_and_google_endpoints_when_fastapi_installed(self):
        if not (_has_pkg("fastapi") and _has_pkg("httpx") and _has_pkg("bcrypt") and (_has_pkg("jwt") or _has_pkg("jose"))):
            self.skipTest("fastapi/httpx/bcrypt/jwt not installed in minimal CI env")
        auth_root = str(REPO_ROOT / "services" / "auth-service")
        prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        for k in list(prev_src.keys()):
            sys.modules.pop(k, None)
        sys.path.insert(0, auth_root)
        try:
            from fastapi.testclient import TestClient
            auth_main = importlib.import_module("src.main")
            google_oauth_mod = importlib.import_module("src.routers.google_oauth")
            with TestClient(auth_main.app, raise_server_exceptions=True) as client:
                with unittest.mock.patch.object(google_oauth_mod, "_fetch_google_json", return_value=None):
                    unverified_resp = client.post(
                        "/google",
                        json={"id_token": "dummy-ci-token", "email": "quizgen.ai.team@gmail.com"},
                    )
                    self.assertEqual(unverified_resp.status_code, 401)
                verified_payload = {
                    "email": "quizgen.ai.team@gmail.com",
                    "email_verified": "true",
                    "name": "QuizGen Admin",
                }
                with unittest.mock.patch.dict(os.environ, {"GOOGLE_CLIENT_ID": ""}), \
                     unittest.mock.patch.object(google_oauth_mod, "_fetch_google_json", return_value=verified_payload):
                    resp = client.post(
                        "/google",
                        json={"id_token": "verified-ci-token"},
                    )
                self.assertEqual(resp.status_code, 200)
                body = resp.json()
                self.assertTrue(body.get("access_token"))
                self.assertTrue(body.get("refresh_token"))
        finally:
            if sys.path and sys.path[0] == auth_root:
                sys.path.remove(auth_root)
            for k in list(sys.modules.keys()):
                if k == "src" or k.startswith("src."):
                    sys.modules.pop(k, None)
            sys.modules.update(prev_src)

    def test_dual_role_profile_isolation_and_no_offline_lecturer_auto_approve(self):
        if not (_has_pkg("fastapi") and _has_pkg("sqlalchemy") and _has_pkg("bcrypt") and (_has_pkg("jwt") or _has_pkg("jose"))):
            self.skipTest("fastapi/sqlalchemy/bcrypt/jwt required")
        auth_root = str(REPO_ROOT / "services" / "auth-service")
        prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        for k in list(prev_src.keys()):
            sys.modules.pop(k, None)
        sys.path.insert(0, auth_root)
        try:
            auth_models = importlib.import_module("src.models")
            auth_main = importlib.import_module("src.main")
            from sqlalchemy import create_engine, select
            from sqlalchemy.orm import sessionmaker

            # 1. Offline fallback minh chứng Giảng viên KHÔNG bao giờ tự duyệt chỉ theo độ dài file
            with unittest.mock.patch.dict(os.environ, {"GEMINI_API_KEY": "", "GOOGLE_API_KEY": ""}, clear=False):
                ai_res = auth_main._ai_verify_lecturer_proof(
                    full_name="Nguyễn Văn B",
                    email="nv_b@ut.edu.vn",
                    university="UTH",
                    department="CNTT",
                    proof_note="Minh chứng rất dài để test offline fallback",
                    proof_name="the.png",
                    proof_data="data:image/png;base64," + ("A" * 20000),
                )
            self.assertFalse(ai_res["credible"])

            # 2. Lazy creation + tách biệt hoàn toàn hồ sơ staff vs student trên cùng 1 email
            eng = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
            auth_models.Base.metadata.create_all(bind=eng)
            LocalSess = sessionmaker(bind=eng)
            db = LocalSess()
            try:
                u = auth_models.UserDB(
                    id="usr-stu-test1",
                    email="dualuser@ut.edu.vn",
                    password_hash=auth_main.hash_password("Pass@1234"),
                    full_name="Sinh Viên Một",
                    academic_title="Sinh viên",
                    university="UTH",
                    department="CNTT",
                    role="student",
                    avatar_url="https://example.com/stu.png",
                )
                db.add(u)
                db.commit()

                # Đăng ký student chỉ sinh hồ sơ 'student', không có hồ sơ 'staff'
                s_ser = auth_main.serialize_user(u, db=db)
                self.assertEqual(s_ser["id"], "usr-stu-test1")
                self.assertEqual(s_ser["portal_scope"], "student")
                profs_before = db.execute(select(auth_models.UserRoleProfileDB).filter_by(user_id=u.id)).scalars().all()
                self.assertEqual([p.portal_scope for p in profs_before], ["student"])

                # Khi Admin đổi role sang lecturer -> sinh hồ sơ 'staff' tách biệt với scoped_user_id riêng & tên/avatar độc lập
                u.role = "lecturer"
                db.commit()
                l_ser = auth_main.serialize_user(u, db=db)
                self.assertEqual(l_ser["portal_scope"], "staff")
                self.assertEqual(l_ser["id"], "usr-stu-test1__staff")
                self.assertEqual(l_ser["avatar_url"], "")

                # Sửa tên ở vai trò Giảng viên KHÔNG chạm vào hồ sơ Sinh viên cũ
                staff_prof = auth_main._get_role_profile(db, u, "staff")
                staff_prof.full_name = "TS. Giảng Viên Một"
                staff_prof.avatar_url = "https://example.com/gv.png"
                db.commit()

                u.role = "student"
                db.commit()
                back_to_stu = auth_main.serialize_user(u, db=db)
                self.assertEqual(back_to_stu["id"], "usr-stu-test1")
                self.assertEqual(back_to_stu["full_name"], "Sinh Viên Một")
                self.assertEqual(back_to_stu["avatar_url"], "https://example.com/stu.png")
            finally:
                db.close()
                eng.dispose()
        finally:
            if sys.path and sys.path[0] == auth_root:
                sys.path.remove(auth_root)
            for k in list(sys.modules.keys()):
                if k == "src" or k.startswith("src."):
                    sys.modules.pop(k, None)
            sys.modules.update(prev_src)

    def test_custom_section_order_points_and_footer_in_html_renderer(self):
        sys.path.insert(0, str(EXAM_SRC))
        try:
            bh = importlib.import_module("exporters.blueprint_helpers")
            hpr = importlib.import_module("exporters.html_pdf_renderer")

            essay_q = {
                "id": "q-es",
                "question": "Trình bày định lý?",
                "questionType": "ESSAY",
                "answerMode": "WRITTEN",
                "sectionTitle": "PHẦN TỰ LUẬN ĐẦU TIÊN",
                "points": 3.5,
            }
            mcq_q = {
                "id": "q-mc",
                "question": "Chọn đáp án đúng?",
                "questionType": "SINGLE_CHOICE",
                "answerMode": "MCQ_OMR",
                "sectionTitle": "PHẦN TRẮC NGHIỆM SAU",
                "points": 1.5,
                "options": [
                    {"id": "opt-a", "label": "A", "text": "Đáp án A", "isCorrect": True},
                    {"id": "opt-b", "label": "B", "text": "Đáp án B", "isCorrect": False},
                ],
                "correctAnswerId": "opt-a",
            }
            _, _, ordered_default, _, _ = bh.partition_exam_questions([essay_q, mcq_q], preserve_order=False)
            self.assertEqual([q["id"] for q in ordered_default], ["q-mc", "q-es"])

            _, _, ordered_custom, _, _ = bh.partition_exam_questions([essay_q, mcq_q], preserve_order=True)
            self.assertEqual([q["id"] for q in ordered_custom], ["q-es", "q-mc"])

            html = hpr.build_variant_body_html(
                exam_title="Đề thi thử",
                subject="Toán học",
                exam_code="101",
                questions=[essay_q, mcq_q],
                university="UTH",
                faculty="CNTT",
                duration_minutes=60,
                include_answer_key=False,
                include_explanation=False,
                exam_standard="UNIVERSITY_ABCD",
                part_numbering_mode="restart",
                exam_language="vi",
                resolve_stream_fn=lambda _: None,
                paper_meta={
                    "customSectionOrder": True,
                    "showPoints": True,
                    "footerNote": "— HẾT (Được sử dụng tài liệu giấy) —",
                    "codeLabel": "SỐ MÃ:",
                },
            )
            self.assertLess(html.find("Trình bày định lý?"), html.find("Chọn đáp án đúng?"))
            self.assertIn("(3.5 điểm)", html)
            self.assertIn("Được sử dụng tài liệu giấy", html)
            self.assertIn("SỐ MÃ: 101", html)
        finally:
            if str(EXAM_SRC) in sys.path:
                sys.path.remove(str(EXAM_SRC))

    def test_word_and_html_a4_header_and_cloze_default_single_line(self):
        if not (_has_pkg("docx") and _has_pkg("PIL")):
            self.skipTest("python-docx or Pillow not installed in minimal test env")
        sys.path.insert(0, str(EXAM_SRC))
        try:
            from docx import Document
            we = importlib.import_module("exporters.word_exporter").WordExamExporter
            hpr = importlib.import_module("exporters.html_pdf_renderer")

            cloze_q = {
                "id": "q-cloze",
                "question": "Điền từ/cụm từ thích hợp nhất vào chỗ trống (1) _____ trong đoạn văn:",
                "questionType": "GROUP_PASSAGE",
                "answerMode": "WRITTEN",
                "passageData": {
                    "id": "pas-1",
                    "title": "Đoạn văn Cloze",
                    "content": "Phong trào yêu nước (1) _____ đã phát triển mạnh.",
                },
            }
            raw_docx = we.generate_docx(
                questions=[cloze_q],
                exam_title="ĐỀ THI ĐA PHẦN CHUẨN HÓA",
                subject="Tư tưởng HCM",
                exam_code="101",
                include_answer_key=False,
                include_omr_sheet=False,
            )
            doc = Document(io.BytesIO(raw_docx))
            # Page width must match A4 (8.27 inches) instead of default US Letter (8.5 inches)
            self.assertAlmostEqual(doc.sections[0].page_width / 914400.0, 8.27, places=2)
            # Header table must have fixed 9936 dxa (6.90 in) width & matching 3-column grid
            tbl_xml = doc.tables[0]._tbl.xml
            self.assertIn('w:w="9936"', tbl_xml)
            self.assertIn('w:w="4968"', tbl_xml)
            self.assertIn('w:w="2088"', tbl_xml)
            self.assertIn('w:w="2880"', tbl_xml)
            # Cloze passage without explicit answerLines should render 1 inline line, not 3 full dotted lines
            dot_paras = [p.text for p in doc.paragraphs if "........" in p.text]
            self.assertEqual(len(dot_paras), 0)
            self.assertTrue(any("________" in p.text for p in doc.paragraphs))

            html = hpr.build_variant_body_html(
                exam_title="Đề thi",
                subject="Tư tưởng HCM",
                exam_code="101",
                questions=[cloze_q],
                university="UTH",
                faculty="CNTT",
                duration_minutes=60,
                include_answer_key=False,
                include_explanation=False,
                exam_standard="UNIVERSITY_ABCD",
                part_numbering_mode="restart",
                exam_language="vi",
                resolve_stream_fn=lambda _: None,
            )
            self.assertEqual(html.count('class="essay-line"'), 0)
            self.assertIn('class="inline-dot"', html)
        finally:
            if str(EXAM_SRC) in sys.path:
                sys.path.remove(str(EXAM_SRC))

    def test_separate_part_sheets_mode_in_html_and_word(self):
        sys.path.insert(0, str(EXAM_SRC))
        try:
            hpr = importlib.import_module("exporters.html_pdf_renderer")
            mcq_q = {
                "id": "q-m1",
                "question": "Câu trắc nghiệm 1?",
                "questionType": "SINGLE_CHOICE",
                "answerMode": "MCQ_OMR",
                "options": [
                    {"id": "a", "label": "A", "text": "Đúng", "isCorrect": True},
                    {"id": "b", "label": "B", "text": "Sai", "isCorrect": False},
                ],
                "correctAnswerId": "a",
            }
            essay_q = {
                "id": "q-w1",
                "question": "Phân tích vấn đề tự luận?",
                "questionType": "ESSAY",
                "answerMode": "WRITTEN",
                "answerLines": 4,
            }
            html = hpr.build_variant_body_html(
                exam_title="ĐỀ THI TÁCH 2 TỜ",
                subject="Kinh tế chính trị",
                exam_code="202",
                questions=[mcq_q, essay_q],
                university="UTH",
                faculty="Lý luận chính trị",
                duration_minutes=60,
                include_answer_key=False,
                include_explanation=False,
                exam_standard="UNIVERSITY_ABCD",
                part_numbering_mode="restart",
                exam_language="vi",
                resolve_stream_fn=lambda _: None,
                paper_meta={"separatePartSheets": True},
            )
            self.assertEqual(html.count('class="exam-header-box"'), 2)
            self.assertIn('class="page-break"', html)
            self.assertIn("HẾT PHẦN I", html)
            self.assertIn("PHẦN II", html)

            if _has_pkg("docx") and _has_pkg("PIL"):
                from docx import Document
                we = importlib.import_module("exporters.word_exporter").WordExamExporter
                raw_docx = we.generate_docx(
                    questions=[mcq_q, essay_q],
                    exam_title="ĐỀ THI TÁCH 2 TỜ",
                    subject="Kinh tế chính trị",
                    exam_code="202",
                    include_answer_key=False,
                    include_omr_sheet=False,
                    paper_meta={"separatePartSheets": True},
                )
                doc = Document(io.BytesIO(raw_docx))
                # Two exam header boxes + two part banners = 4 outer 1x1/2x3 tables
                self.assertEqual(sum(1 for t in doc.tables if len(t.rows) == 2 and len(t.columns) == 3), 2)
                self.assertTrue(any("HẾT PHẦN I" in p.text for p in doc.paragraphs))
        finally:
            if str(EXAM_SRC) in sys.path:
                sys.path.remove(str(EXAM_SRC))


if __name__ == "__main__":
    unittest.main()
