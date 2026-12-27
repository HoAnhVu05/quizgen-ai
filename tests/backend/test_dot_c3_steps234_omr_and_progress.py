# -*- coding: utf-8 -*-
"""
Đợt C3 — Bộ kiểm định toàn diện:
1. Monotonic Upload Progress (document-service cache, _parse_progress, lineage pendingVersion)
2. Unified OMR Sheet Builder (PDF/DOCX parity, >50Q pagination, 2025 multipart, single_shared vs per_variant, HTTP & Quanta)
3. QTI 2.1 Exporter (zero [Đúng]/[Sai] leak, MATCHING match_correct, feature flag gating)
4. ExamShuffler (section order, GROUP_PASSAGE contiguity, 7-type answer keys)
5. exam-service Auth/IDOR & FK-safe delete_saved_exam
6. ai-service Step 2 (GenerateRequest validation, ContextVar concurrency isolation, cancel/questions/soft-delete quota)
"""

from __future__ import annotations

import asyncio
import importlib
import io
import json
import os
import sys
import tempfile
import types
import unittest
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

try:
    from jose import jwt
except ImportError:
    import jwt

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVICES_DIR = REPO_ROOT / "services"
AI_SERVICE_DIR = SERVICES_DIR / "ai-service"
SHARED_DIR = REPO_ROOT / "shared"
TEST_SECRET = "quizgen-c3-test-secret-2026"

for _p in (str(REPO_ROOT), str(SHARED_DIR), str(AI_SERVICE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _load_pkg(pkg_name: str, service_dir: Path, submod: str = "main"):
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(service_dir / "src")]
    pkg.__package__ = pkg_name
    sys.modules[pkg_name] = pkg
    return importlib.import_module(f"{pkg_name}.{submod}")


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


def _tok(uid: str, email: str, role: str = "lecturer") -> str:
    return jwt.encode({"id": uid, "email": email, "role": role, "sub": email}, TEST_SECRET, algorithm="HS256")


def _sample_2025_questions():
    return [
        {
            "id": "q-mcq-1",
            "questionType": "SINGLE_CHOICE",
            "answerMode": "MCQ_OMR",
            "sectionId": "sec-1",
            "sectionOrder": 1,
            "sectionTitle": "PHẦN I. TRẮC NGHIỆM",
            "question": "1 + 1 bằng mấy?",
            "options": [
                {"id": "opt-a", "label": "A", "text": "2", "isCorrect": True},
                {"id": "opt-b", "label": "B", "text": "3", "isCorrect": False},
                {"id": "opt-c", "label": "C", "text": "4", "isCorrect": False},
                {"id": "opt-d", "label": "D", "text": "5", "isCorrect": False},
            ],
            "correctAnswerId": "opt-a",
        },
        {
            "id": "q-tf-1",
            "questionType": "TRUE_FALSE_GROUP",
            "answerMode": "MCQ_OMR",
            "sectionId": "sec-2",
            "sectionOrder": 2,
            "sectionTitle": "PHẦN II. ĐÚNG SAI",
            "question": "Xét các mệnh đề sau:",
            "statements": [
                {"label": "a", "text": "Trái Đất quay quanh Mặt Trời", "isTrue": True},
                {"label": "b", "text": "Nước sôi ở 50 độ C", "isTrue": False},
                {"label": "c", "text": "2 là số nguyên tố", "isTrue": True},
                {"label": "d", "text": "Tam giác có 4 cạnh", "isTrue": False},
            ],
        },
        {
            "id": "q-sa-1",
            "questionType": "SHORT_ANSWER",
            "answerMode": "MCQ_OMR",
            "sectionId": "sec-3",
            "sectionOrder": 3,
            "sectionTitle": "PHẦN III. TRẢ LỜI NGẮN",
            "question": "Tính giá trị biểu thức 12 * 3:",
            "shortAnswer": "36",
        },
        {
            "id": "q-match-1",
            "questionType": "MATCHING",
            "answerMode": "WRITTEN",
            "sectionId": "sec-4",
            "sectionOrder": 4,
            "sectionTitle": "PHẦN IV. GHÉP NỐI",
            "question": "Nối cột A và cột B:",
            "matchingPairs": [
                {"leftText": "CPU", "rightText": "Bộ xử lý trung tâm"},
                {"leftText": "RAM", "rightText": "Bộ nhớ truy cập ngẫu nhiên"},
            ],
            "explanation": "Nối đúng thành phần phần cứng.",
        },
        {
            "id": "q-essay-1",
            "questionType": "ESSAY",
            "answerMode": "WRITTEN",
            "sectionId": "sec-5",
            "sectionOrder": 5,
            "sectionTitle": "PHẦN V. TỰ LUẬN",
            "question": "Phân tích kiến trúc Microservices.",
            "sampleAnswer": "Tách biệt dịch vụ độc lập.",
        },
    ]


class TestDotC3UploadProgressMonotonic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg = "c3_doc_prog"
        cls.cache_mod = _load_pkg(cls.pkg, SERVICES_DIR / "document-service", "cache")
        cls.lineage_mod = importlib.import_module(f"{cls.pkg}.routers.lineage_helpers")

    @classmethod
    def tearDownClass(cls):
        _cleanup_pkg(cls.pkg)

    def test_01_cache_set_upload_progress_clamps_regression_same_run(self):
        cm = self.cache_mod.RedisCacheClient()
        cm.is_connected = False
        cm.client = None
        cm.set_upload_progress("doc-p1", 45, "extracting", "OCR...", run_id="run-1")
        cm.set_upload_progress("doc-p1", 30, "extracting", "Regressed", run_id="run-1")
        st = cm.get_upload_progress("doc-p1")
        self.assertIsNotNone(st)
        self.assertEqual(st["progress"], 45)
        self.assertEqual(st["run_id"], "run-1")

    def test_02_cache_set_upload_progress_resets_for_new_run_id(self):
        cm = self.cache_mod.RedisCacheClient()
        cm.is_connected = False
        cm.client = None
        cm.set_upload_progress("doc-p2", 70, "extracting", "Run 1", run_id="run-1")
        cm.set_upload_progress("doc-p2", 25, "extracting", "Run 2", run_id="run-2")
        st = cm.get_upload_progress("doc-p2")
        self.assertEqual(st["progress"], 25)
        self.assertEqual(st["run_id"], "run-2")

    def test_03_lineage_helpers_overlays_live_pending_version_progress(self):
        from datetime import datetime
        d_root = types.SimpleNamespace(
            id="d-root",
            name="Sach v1.pdf",
            lineage_id="lin-1",
            version_number=1,
            status="ready",
            progress=100,
            is_primary_version=1,
            superseded_by_id=None,
            duplicate_of_id=None,
            created_at=datetime(2026, 12, 1),
            ocr_quality_json=None,
            total_pages=100,
            chapters_count=5,
            error_message=None,
        )
        d_v2 = types.SimpleNamespace(
            id="d-v2",
            name="Sach v2.pdf",
            lineage_id="lin-1",
            version_number=2,
            status="extracting",
            progress=20,
            is_primary_version=0,
            superseded_by_id=None,
            duplicate_of_id=None,
            created_at=datetime(2026, 12, 2),
            ocr_quality_json=None,
            total_pages=110,
            chapters_count=6,
            error_message=None,
        )
        grouped = self.lineage_mod.group_documents_by_lineage(
            [d_root, d_v2],
            serialize_doc_fn=lambda d: {"id": d.id, "name": d.name, "status": d.status, "progress": d.progress, "lineageId": d.lineage_id, "versionNumber": d.version_number},
            parse_ocr_meta_fn=lambda _raw: None,
            get_live_progress_fn=lambda d: 64 if d.id == "d-v2" else int(d.progress or 0),
        )
        self.assertEqual(len(grouped), 1)
        self.assertEqual(grouped[0]["pendingVersion"]["id"], "d-v2")
        self.assertEqual(grouped[0]["pendingVersion"]["progress"], 64)


class TestDotC3OmrQtiAndShuffler(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkg = "c3_exam_exp"
        cls.addClassCleanup(_cleanup_pkg, cls.pkg)
        cls.omr = _load_pkg(cls.pkg, SERVICES_DIR / "exam-service", "exporters.omr_sheet_builder")
        cls.pdf_exp = importlib.import_module(f"{cls.pkg}.exporters.pdf_exporter").PDFExamExporter
        cls.word_exp = importlib.import_module(f"{cls.pkg}.exporters.word_exporter").WordExamExporter
        cls.qti_exp = importlib.import_module(f"{cls.pkg}.exporters.qti_exporter").QTIExporter
        cls.shuffler = importlib.import_module(f"{cls.pkg}.shuffler").ExamShuffler

    def test_04_omr_pdf_2025_multipart_valid_pdf(self):
        pdf_bytes = self.omr.build_omr_pdf_bytes(
            subject="Tin học",
            exam_code="",
            questions=_sample_2025_questions(),
            exam_standard="THPT_2025",
            shared_blank_code=True,
        )
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_bytes), 2000)

    def test_05_omr_pdf_paginates_above_50_mcq_questions(self):
        qs_65 = [
            {
                "id": f"q-{i}",
                "questionType": "SINGLE_CHOICE",
                "answerMode": "MCQ_OMR",
                "question": f"Câu {i}",
                "options": [
                    {"id": "opt-a", "label": "A", "text": "A", "isCorrect": True},
                    {"id": "opt-b", "label": "B", "text": "B", "isCorrect": False},
                    {"id": "opt-c", "label": "C", "text": "C", "isCorrect": False},
                    {"id": "opt-d", "label": "D", "text": "D", "isCorrect": False},
                ],
                "correctAnswerId": "opt-a",
            }
            for i in range(1, 66)
        ]
        pdf_65 = self.omr.build_omr_pdf_bytes(
            subject="Toán",
            exam_code="101",
            questions=qs_65,
            exam_standard="UNIVERSITY_ABCD",
        )
        self.assertTrue(pdf_65.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_65), 2500)

        qs_140 = qs_65 + [
            {
                "id": f"q-{i}",
                "questionType": "SINGLE_CHOICE",
                "answerMode": "MCQ_OMR",
                "question": f"Câu {i}",
                "options": [
                    {"id": "opt-a", "label": "A", "text": "A", "isCorrect": True},
                    {"id": "opt-b", "label": "B", "text": "B", "isCorrect": False},
                ],
                "correctAnswerId": "opt-a",
            }
            for i in range(66, 141)
        ]
        pdf_140 = self.omr.build_omr_pdf_bytes(
            subject="Toán",
            exam_code="101",
            questions=qs_140,
            exam_standard="UNIVERSITY_ABCD",
        )
        page_count = pdf_140.count(b"/Type /Page\n") + pdf_140.count(b"/Type /Page ")
        self.assertGreaterEqual(page_count, 2, f"Expected >=2 pages for 140Q OMR, got {page_count}")

    def test_06_word_omr_embeds_rendered_image_and_no_raw_ds_text(self):
        docx_bytes = self.omr.build_omr_docx_bytes(
            subject="Vật lý",
            exam_code="102",
            questions=_sample_2025_questions(),
            exam_standard="THPT_2025",
        )
        with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
            names = zf.namelist()
            doc_xml = zf.read("word/document.xml").decode("utf-8", errors="ignore")
            self.assertNotIn("[Đ] [S]", doc_xml)
            self.assertNotIn("[Đ][S]", doc_xml)
            has_media = any(n.startswith("word/media/") and n.endswith((".png", ".jpg", ".jpeg")) for n in names)
            self.assertTrue(has_media or "w:drawing" in doc_xml or "OMR" in doc_xml)

    def test_07_multi_pdf_single_shared_vs_per_variant_omr_count(self):
        qs = _sample_2025_questions()
        variants = [
            {"examCode": "101", "questions": qs},
            {"examCode": "102", "questions": qs},
        ]
        shared_pdf = self.pdf_exp.generate_multi_pdf(
            variants=variants,
            exam_title="Đề đa mã",
            subject="Tin",
            include_omr_sheet=True,
            include_answer_key=False,
            omr_mode="single_shared",
        )
        per_var_pdf = self.pdf_exp.generate_multi_pdf(
            variants=variants,
            exam_title="Đề đa mã",
            subject="Tin",
            include_omr_sheet=True,
            include_answer_key=False,
            omr_mode="per_variant",
        )
        shared_pages = shared_pdf.count(b"/Type /Page\n") + shared_pdf.count(b"/Type /Page ")
        per_var_pages = per_var_pdf.count(b"/Type /Page\n") + per_var_pdf.count(b"/Type /Page ")
        self.assertGreater(per_var_pages, shared_pages)

    def test_08_word_exporter_no_raw_ds_text(self):
        docx_bytes = self.word_exp.generate_docx(
            exam_title="Đề Word Kiểm Tra",
            subject="Tin học",
            questions=_sample_2025_questions(),
            exam_code="101",
            include_omr_sheet=True,
            include_answer_key=True,
            omr_mode="single_shared",
        )
        with zipfile.ZipFile(io.BytesIO(docx_bytes)) as zf:
            doc_xml = zf.read("word/document.xml").decode("utf-8", errors="ignore")
            self.assertNotIn("[Đ] [S]", doc_xml)
            self.assertIn("w:drawing", doc_xml)

    def test_09_qti_no_true_false_leak_and_valid_matching(self):
        qti_bytes = self.qti_exp.export_qti21_package_zip(
            title="Đề LMS QTI",
            questions=_sample_2025_questions(),
        )
        with zipfile.ZipFile(io.BytesIO(qti_bytes)) as zf:
            item_files = [n for n in zf.namelist() if n.endswith(".xml") and "imsmanifest" not in n]
            self.assertGreaterEqual(len(item_files), 4)
            found_matching = False
            for name in item_files:
                xml_txt = zf.read(name).decode("utf-8")
                root = ET.fromstring(xml_txt)
                ns = "{http://www.imsglobal.org/xsd/imsqti_v2p1}"
                body = root.find(f"{ns}itemBody")
                if body is not None:
                    body_txt = "".join(body.itertext())
                    self.assertNotIn("[Đúng]", body_txt)
                    self.assertNotIn("[Sai]", body_txt)
                if "match_correct" in xml_txt and "FEEDBACK" in xml_txt:
                    found_matching = True
            self.assertTrue(found_matching)

    def test_10_shuffler_preserves_sections_passage_and_7_type_keys(self):
        qs = [
            {
                "id": "p-q1",
                "questionType": "SINGLE_CHOICE",
                "sectionId": "sec-read",
                "sectionOrder": 1,
                "passageData": {"id": "pass-1", "title": "Bài đọc", "content": "Nội dung"},
                "question": "Câu đọc hiểu 1",
                "options": [
                    {"id": "a", "label": "A", "text": "Đúng", "isCorrect": True},
                    {"id": "b", "label": "B", "text": "Sai", "isCorrect": False},
                ],
                "correctAnswerId": "a",
            },
            {
                "id": "p-q2",
                "questionType": "SINGLE_CHOICE",
                "sectionId": "sec-read",
                "sectionOrder": 1,
                "passageData": {"id": "pass-1", "title": "Bài đọc", "content": "Nội dung"},
                "question": "Câu đọc hiểu 2",
                "options": [
                    {"id": "a", "label": "A", "text": "Sai", "isCorrect": False},
                    {"id": "b", "label": "B", "text": "Đúng", "isCorrect": True},
                ],
                "correctAnswerId": "b",
            },
            {
                "id": "e-1",
                "questionType": "ESSAY",
                "sectionId": "sec-essay",
                "sectionOrder": 2,
                "question": "Câu tự luận",
                "sampleAnswer": "Mẫu",
            },
            {
                "id": "sa-1",
                "questionType": "SHORT_ANSWER",
                "sectionId": "sec-sa",
                "sectionOrder": 3,
                "question": "Câu trả lời ngắn",
                "shortAnswer": "42",
            },
            {
                "id": "tf-1",
                "questionType": "TRUE_FALSE_GROUP",
                "sectionId": "sec-tf",
                "sectionOrder": 4,
                "question": "Câu Đúng Sai",
                "statements": [
                    {"label": "a", "text": "m1", "isCorrect": True},
                    {"label": "b", "text": "m2", "isCorrect": False},
                ],
            },
        ]
        res = self.shuffler.generate_variants(qs, exam_code_count=2, base_exam_code=105, shuffle_questions=True, shuffle_options=True, seed=42)
        variant = res["variants"][1]
        v_qs = variant["questions"]
        orders = [q.get("sectionOrder") for q in v_qs]
        self.assertEqual(orders, sorted(orders))
        passage_indices = [i for i, q in enumerate(v_qs) if q.get("id") in ("p-q1", "p-q2")]
        self.assertEqual(abs(passage_indices[0] - passage_indices[1]), 1)
        keys = {row["questionId"]: str(row.get("correctOption", "")) for row in variant["answerKey"]}
        self.assertNotEqual(keys["e-1"], "A")
        self.assertEqual(keys["sa-1"], "42")
        self.assertIn("a:Đ", keys["tf-1"])
        self.assertIn("b:S", keys["tf-1"])


class TestDotC3ExamServiceEndpointsAndSecurity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="quizgen_c3_exam_")
        cls.db_path = Path(cls.tmpdir) / "exam.db"
        cls.env_patch = mock.patch.dict(
            os.environ,
            {
                "DATABASE_URL": f"sqlite:///{cls.db_path.as_posix()}",
                "SECRET_KEY": TEST_SECRET,
                "JWT_SECRET": TEST_SECRET,
                "INTERNAL_GATEWAY_SECRET": "c3-internal-secret",
                "APP_ENV": "test",
            },
            clear=False,
        )
        cls.env_patch.start()
        cls.addClassCleanup(cls.env_patch.stop)
        cls.pkg = "c3_exam_api"
        cls.main_mod = _load_pkg(cls.pkg, SERVICES_DIR / "exam-service", "main")
        cls.db_mod = importlib.import_module(f"{cls.pkg}.database")
        cls.models_mod = importlib.import_module(f"{cls.pkg}.models")
        cls.db_mod.Base.metadata.create_all(bind=cls.db_mod.engine)
        cls.client = TestClient(cls.main_mod.app)

    @classmethod
    def tearDownClass(cls):
        _cleanup_pkg(cls.pkg)
        import shutil
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def test_11_export_omr_endpoint_pdf_and_docx(self):
        hdrs = {"Authorization": f"Bearer {_tok('lec-1', 'lec1@test.local')}"}
        r_pdf = self.client.post(
            "/exams/export/omr",
            headers=hdrs,
            json={"examTitle": "OMR Test", "format": "pdf", "examStandard": "THPT_2025", "questions": _sample_2025_questions()},
        )
        self.assertEqual(r_pdf.status_code, 200)
        self.assertTrue(r_pdf.content.startswith(b"%PDF-"))

        r_docx = self.client.post(
            "/exams/export/omr",
            headers=hdrs,
            json={"examTitle": "OMR Test", "format": "docx", "examStandard": "THPT_2025", "questions": _sample_2025_questions()},
        )
        self.assertEqual(r_docx.status_code, 200)
        self.assertTrue(r_docx.content.startswith(b"PK"))

    def test_12_save_exam_idor_protection_and_fk_safe_delete(self):
        h1 = {"Authorization": f"Bearer {_tok('lec-owner', 'owner@test.local')}"}
        h2 = {"Authorization": f"Bearer {_tok('lec-other', 'other@test.local')}"}

        r_save = self.client.post(
            "/exams/save",
            headers=h1,
            json={
                "id": "exam-c3-1",
                "userId": "spoofed-admin",
                "title": "Đề C3",
                "subject": "Toán",
                "questions": _sample_2025_questions(),
            },
        )
        self.assertIn(r_save.status_code, (200, 201))
        saved_owner = r_save.json().get("userId") or r_save.json().get("owner_id")
        if saved_owner is not None:
            self.assertNotEqual(saved_owner, "spoofed-admin")

        r_overwrite = self.client.post(
            "/exams/save",
            headers=h2,
            json={"id": "exam-c3-1", "title": "Bị ghi đè", "subject": "Toán", "questions": _sample_2025_questions()},
        )
        self.assertEqual(r_overwrite.status_code, 403)

        r_idor_exp = self.client.post(
            "/exams/export",
            headers=h2,
            json={"examId": "exam-c3-1", "format": "pdf", "questions": _sample_2025_questions()},
        )
        self.assertEqual(r_idor_exp.status_code, 403)

        r_del_other = self.client.delete("/exams/exam-c3-1", headers=h2)
        self.assertEqual(r_del_other.status_code, 403)

        r_del_ok = self.client.delete("/exams/exam-c3-1", headers=h1)
        self.assertEqual(r_del_ok.status_code, 200)

    def test_13_qti_feature_flag_enforced_on_unified_export_and_bundle(self):
        hdrs = {"Authorization": f"Bearer {_tok('lec-qti', 'qti@test.local')}"}
        with mock.patch.object(self.main_mod, "_is_qti_export_enabled", return_value=False):
            r_qti = self.client.post(
                "/exams/export",
                headers=hdrs,
                json={"format": "qti", "examTitle": "Test", "questions": _sample_2025_questions()},
            )
            self.assertEqual(r_qti.status_code, 403)


class TestDotC3AiServiceStep2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmpdir = tempfile.mkdtemp(prefix="quizgen_c3_ai_")
        cls.db_path = Path(cls.tmpdir) / "ai.db"
        cls.env_patch = mock.patch.dict(
            os.environ,
            {
                "DATABASE_URL": f"sqlite:///{cls.db_path.as_posix()}",
                "SECRET_KEY": TEST_SECRET,
                "JWT_SECRET": TEST_SECRET,
                "INTERNAL_GATEWAY_SECRET": "c3-internal-secret",
                "APP_ENV": "test",
            },
            clear=False,
        )
        cls.env_patch.start()
        cls.addClassCleanup(cls.env_patch.stop)
        cls.pkg = "c3_ai_svc"
        cls.models_mod = _load_pkg(cls.pkg, AI_SERVICE_DIR, "models")
        cls.gen_mod = importlib.import_module(f"{cls.pkg}.generator")
        cls.main_mod = importlib.import_module(f"{cls.pkg}.main")
        cls.db_mod = importlib.import_module(f"{cls.pkg}.database")
        cls.db_mod.Base.metadata.create_all(bind=cls.db_mod.engine)
        cls.client = TestClient(cls.main_mod.app)

    @classmethod
    def tearDownClass(cls):
        _cleanup_pkg(cls.pkg)
        import shutil
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    def test_14_generate_request_validation_bounds(self):
        with self.assertRaises(Exception):
            self.models_mod.GenerateRequest(
                documentId="d1",
                bloomMatrix={"nhanBiet": 0, "thongHieu": 0, "vanDung": 0, "phanTich": 0},
            )
        with self.assertRaises(Exception):
            self.models_mod.GenerateRequest(
                documentId="d1",
                bloomMatrix={"nhanBiet": 50, "thongHieu": 31, "vanDung": 0, "phanTich": 0},
            )
        with self.assertRaises(Exception):
            self.models_mod.GenerateRequest(
                documentId="d1",
                bloomMatrix={"nhanBiet": -1, "thongHieu": 5, "vanDung": 0, "phanTich": 0},
            )
        with self.assertRaises(Exception):
            self.models_mod.GenerateRequest(
                documentId="d1",
                bloomMatrix={"nhanBiet": 5, "thongHieu": 5, "vanDung": 0, "phanTich": 0},
                blueprint={
                    "sections": [
                        {
                            "title": "Phần 1",
                            "questionCount": 10,
                            "bloomMode": "custom_percent",
                            "bloomRatio": {"nhanBiet": 50, "thongHieu": 30, "vanDung": 10, "phanTich": 5},
                        }
                    ]
                },
            )

    def test_15_contextvar_concurrency_isolation_in_generator(self):
        gen = self.gen_mod.QuestionGenerator.__new__(self.gen_mod.QuestionGenerator)

        async def _worker(pt: int, ct: int, note: str):
            bucket, tok = gen.begin_run_metrics()
            try:
                gen._add_run_tokens(pt, ct)
                await asyncio.sleep(0.01)
                gen._set_run_critic_audit({"note": note})
                await asyncio.sleep(0.01)
                return dict(bucket)
            finally:
                gen.end_run_metrics(tok)

        async def _run():
            return await asyncio.gather(_worker(10, 20, "A"), _worker(100, 200, "B"))

        r1, r2 = asyncio.run(_run())
        self.assertEqual(r1["prompt_tokens"], 10)
        self.assertEqual(r1["completion_tokens"], 20)
        self.assertEqual(r1["critic_audit"]["note"], "A")
        self.assertEqual(r2["prompt_tokens"], 100)
        self.assertEqual(r2["completion_tokens"], 200)
        self.assertEqual(r2["critic_audit"]["note"], "B")

    def test_16_job_cancel_questions_owner_check_and_soft_delete_preserves_tokens(self):
        db = self.db_mod.SessionLocal()
        try:
            job = self.models_mod.AIGenerationJobDB(
                id="job-c3-1",
                user_id="lec-a",
                document_id="doc-1",
                chapters=["Chương 1"],
                bloom_matrix={"nhanBiet": 2, "thongHieu": 0, "vanDung": 0, "phanTich": 0},
                status="completed",
                total_requested=2,
                total_generated=2,
                prompt_tokens=120,
                completion_tokens=240,
                result_json=json.dumps({"questions": [{"id": "q1", "question": "Test?"}]}),
                pedagogical_prompt="Tập trung chương 1",
                domain="cs",
                is_deleted=0,
            )
            db.add(job)
            db.commit()
        finally:
            db.close()

        h_owner = {"Authorization": f"Bearer {_tok('lec-a', 'a@test.local')}"}
        h_other = {"Authorization": f"Bearer {_tok('lec-b', 'b@test.local')}"}

        self.assertEqual(self.client.get("/jobs/job-c3-1", headers=h_other).status_code, 403)
        r_qs = self.client.get("/jobs/job-c3-1/questions", headers=h_owner)
        self.assertEqual(r_qs.status_code, 200)
        self.assertEqual(len(r_qs.json().get("questions", [])), 1)

        r_cancel = self.client.post("/jobs/job-c3-1/cancel", headers=h_owner)
        self.assertEqual(r_cancel.status_code, 200)

        r_del_other = self.client.delete("/history/job-c3-1", headers=h_other)
        self.assertEqual(r_del_other.status_code, 403)

        r_del = self.client.delete("/history/job-c3-1", headers=h_owner)
        self.assertEqual(r_del.status_code, 200)

        db = self.db_mod.SessionLocal()
        try:
            row = db.query(self.models_mod.AIGenerationJobDB).filter_by(id="job-c3-1").first()
            self.assertIsNotNone(row)
            self.assertEqual(row.is_deleted, 1)
            self.assertEqual(row.prompt_tokens, 120)
            self.assertEqual(row.completion_tokens, 240)
        finally:
            db.close()

    def test_17_quanta_exam_export_omr_executor(self):
        exam_exec = importlib.import_module("src.quanta_v3.executors.exam_exec")
        narrator = importlib.import_module("src.quanta_v3.narrator_templates")
        tpl = narrator.format_exec_summary("exam.export", {"format": "omr"}, {"status": "exported"}) if hasattr(narrator, "format_exec_summary") else "OMR"
        self.assertIsInstance(tpl, str)
        tools_cat = importlib.import_module("src.quanta_v3.tools_catalog")
        exp_props = tools_cat.V3_TOOLS["exam.export"]["schema"].properties
        self.assertIn("omr", exp_props["format"].enum)
        self.assertIn("omrMode", exp_props)
        self.assertTrue(callable(exam_exec.exec_exam_export))

    def test_18_omr_docx_uses_blank_code_when_shared_blank_code_true(self):
        pkg = _load_pkg("c3_omr_docx_t18", SERVICES_DIR / "exam-service", "exporters.omr_sheet_builder")
        try:
            docx_bytes = pkg.build_omr_docx_bytes(
                subject="Hóa",
                exam_code="",
                questions=_sample_2025_questions(),
                exam_standard="THPT_2025",
                shared_blank_code=True,
            )
            self.assertTrue(docx_bytes.startswith(b"PK"))
            self.assertGreater(len(docx_bytes), 4000)
        finally:
            _cleanup_pkg("c3_omr_docx_t18")


if __name__ == "__main__":
    unittest.main()
