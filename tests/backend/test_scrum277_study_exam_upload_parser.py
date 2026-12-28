# -*- coding: utf-8 -*-
"""
Kiểm thử cho [SCRUM-277] (tích hợp mô-đun hóa từ origin/nguyentann, không gồm Moodle):
- _extract_docx_text đọc đoạn văn, đánh dấu đáp án, bảng và chặn XXE (DOCTYPE/ENTITY).
- POST /student/assignments/parse-uploaded-exam: 404, 403, 413 (vượt 15MB qua chunked reader), 400, 200.
- POST /student/assignments kèm draft_id đánh dấu StudyUploadedExamDraftDB.status == 'assigned'.
- Kiểm tra concurrency Semaphore(5) trong generator_blueprint.py và Semaphore(6) trong generator_context.py.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

try:
    from fastapi.testclient import TestClient
    _HAS_FASTAPI = True
except Exception:
    TestClient = None
    _HAS_FASTAPI = False

REPO_ROOT = Path(__file__).resolve().parents[2]
STUDENT_SVC_DIR = REPO_ROOT / "services" / "student-service"

_TMP_DIR = tempfile.mkdtemp(prefix="quizgen_scrum277_test_")
_PREV_SRC = {k: sys.modules.pop(k) for k in list(sys.modules.keys()) if k == "src" or k.startswith("src.")}
_PREV_PATH = list(sys.path)
_PREV_ENV = {
    k: os.environ.get(k)
    for k in ("ENVIRONMENT", "DATABASE_URL", "REDIS_URL", "GEMINI_API_KEY", "INTERNAL_GATEWAY_SECRET")
}
_STU_MODULES = {}

for _p in (str(REPO_ROOT), str(STUDENT_SVC_DIR)):
    if _p in sys.path:
        sys.path.remove(_p)
    sys.path.insert(0, _p)

try:
    os.environ["ENVIRONMENT"] = "development"
    os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP_DIR, 'student_277.db').as_posix()}"
    os.environ["REDIS_URL"] = ""
    os.environ["GEMINI_API_KEY"] = "fake-test-key"
    os.environ["INTERNAL_GATEWAY_SECRET"] = ""

    import src.exam_file_parser as exam_parser
    if _HAS_FASTAPI:
        import src.main as stu_main
        from src.database import SessionLocal
        from src.models import StudyGroupDB, StudyUploadedExamDraftDB
    else:
        stu_main = None
        SessionLocal = None
        StudyGroupDB = None
        StudyUploadedExamDraftDB = None

    _STU_MODULES = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
finally:
    for _k in list(sys.modules.keys()):
        if _k == "src" or _k.startswith("src."):
            sys.modules.pop(_k, None)
    sys.modules.update(_PREV_SRC)
    sys.path[:] = _PREV_PATH
    for _k, _v in _PREV_ENV.items():
        if _v is None:
            os.environ.pop(_k, None)
        else:
            os.environ[_k] = _v


def _make_docx_bytes(doc_xml: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/contenttypes"></Types>',
        )
        zf.writestr("word/document.xml", doc_xml)
    return buf.getvalue()


class _FakeGeminiResp:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload
        self.text = json.dumps(payload, ensure_ascii=False)

    def json(self):
        return self._payload


class TestScrum277StudyExamUploadParser(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._prev_path = list(sys.path)
        cls._prev_src = {k: sys.modules.pop(k) for k in list(sys.modules.keys()) if k == "src" or k.startswith("src.")}
        sys.modules.update(_STU_MODULES)
        if str(STUDENT_SVC_DIR) not in sys.path:
            sys.path.insert(0, str(STUDENT_SVC_DIR))
        if stu_main is not None:
            if getattr(stu_main.engine.url, "database", None):
                os.makedirs(os.path.dirname(stu_main.engine.url.database), exist_ok=True)
            stu_main.Base.metadata.create_all(bind=stu_main.engine)
            db = SessionLocal()
            try:
                if not db.get(StudyGroupDB, "grp-277-ok"):
                    db.add(
                        StudyGroupDB(
                            id="grp-277-ok",
                            lecturer_id="lec-277",
                            lecturer_email="lec277@quizgen.test",
                            lecturer_name="GV Test",
                            name="Lop 277",
                            subject="KTPM",
                            join_code="C277OK",
                        )
                    )
                    db.commit()
            finally:
                db.close()

    @classmethod
    def tearDownClass(cls) -> None:
        if stu_main is not None:
            try:
                stu_main.engine.dispose()
            except Exception:
                pass
        for k in list(sys.modules.keys()):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(cls._prev_src)
        sys.path[:] = cls._prev_path
        shutil.rmtree(_TMP_DIR, ignore_errors=True)

    def test_docx_extract_marks_and_tables(self):
        doc_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            "<w:body>"
            "<w:p><w:r><w:t>Cau 1: 2 + 2 = ?</w:t></w:r></w:p>"
            '<w:p><w:r><w:rPr><w:u w:val="single"/></w:rPr><w:t>A. 4</w:t></w:r></w:p>'
            "<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Cau</w:t></w:r></w:p></w:tc>"
            "<w:tc><w:p><w:r><w:t>Dap an</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
            "</w:body></w:document>"
        )
        txt = exam_parser._extract_docx_text(_make_docx_bytes(doc_xml))
        self.assertIn("Cau 1: 2 + 2 = ?", txt)
        self.assertIn("[ĐÁNH DẤU: A. 4]", txt)
        self.assertIn("Cau | Dap an", txt)

    def test_docx_rejects_xxe_doctype_and_entity(self):
        xxe_xml = (
            '<?xml version="1.0"?>'
            '<!DOCTYPE foo [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body/></w:document>'
        )
        with self.assertRaises(ValueError) as ctx:
            exam_parser._extract_docx_text(_make_docx_bytes(xxe_xml))
        self.assertIn("không an toàn", str(ctx.exception))

    def test_generator_concurrency_bumps_applied_to_split_modules(self):
        bp_src = (REPO_ROOT / "services" / "ai-service" / "src" / "generator_blueprint.py").read_text(encoding="utf-8")
        ctx_src = (REPO_ROOT / "services" / "ai-service" / "src" / "generator_context.py").read_text(encoding="utf-8")
        facade_src = (REPO_ROOT / "services" / "ai-service" / "src" / "generator.py").read_text(encoding="utf-8")
        self.assertIn("sem_bp = asyncio.Semaphore(5)", bp_src)
        self.assertIn("sub_sem = asyncio.Semaphore(6)", ctx_src)
        self.assertLessEqual(len(facade_src.splitlines()), 60)

    @unittest.skipUnless(_HAS_FASTAPI, "FastAPI TestClient required")
    def test_parse_uploaded_exam_guards_and_assign_marks_draft(self):
        client = TestClient(stu_main.app)
        lec_hdrs = {
            "X-User-Id": "lec-277",
            "X-User-Email": "lec277@quizgen.test",
            "X-User-Role": "lecturer",
        }
        other_hdrs = {
            "X-User-Id": "lec-other",
            "X-User-Email": "other@quizgen.test",
            "X-User-Role": "lecturer",
        }
        stu_hdrs = {
            "X-User-Id": "stu-277",
            "X-User-Email": "stu277@quizgen.test",
            "X-User-Role": "student",
        }

        # 404 nhóm không tồn tại
        r404 = client.post(
            "/student/assignments/parse-uploaded-exam",
            headers=lec_hdrs,
            data={"group_id": "grp-missing"},
            files={"file": ("de.txt", b"Cau 1?", "text/plain")},
        )
        self.assertEqual(r404.status_code, 404)

        # 403 sinh viên & giảng viên khác
        r403_stu = client.post(
            "/student/assignments/parse-uploaded-exam",
            headers=stu_hdrs,
            data={"group_id": "grp-277-ok"},
            files={"file": ("de.txt", b"Cau 1?", "text/plain")},
        )
        self.assertEqual(r403_stu.status_code, 403)
        r403_lec = client.post(
            "/student/assignments/parse-uploaded-exam",
            headers=other_hdrs,
            data={"group_id": "grp-277-ok"},
            files={"file": ("de.txt", b"Cau 1?", "text/plain")},
        )
        self.assertEqual(r403_lec.status_code, 403)

        # 413 vượt quá 15MB (chunked reader chặn sớm)
        oversize = b"a" * (exam_parser.MAX_UPLOAD_EXAM_BYTES + 1024)
        r413 = client.post(
            "/student/assignments/parse-uploaded-exam",
            headers=lec_hdrs,
            data={"group_id": "grp-277-ok"},
            files={"file": ("big.txt", oversize, "text/plain")},
        )
        self.assertEqual(r413.status_code, 413)

        # 400 sai định dạng
        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake-test-key"}):
            r400 = client.post(
                "/student/assignments/parse-uploaded-exam",
                headers=lec_hdrs,
                data={"group_id": "grp-277-ok"},
                files={"file": ("bad.exe", b"mz", "application/octet-stream")},
            )
            self.assertEqual(r400.status_code, 400)

        # 200 parse hợp lệ với mock Gemini response -> lưu draft status="parsed"
        ai_json = {
            "detectedTitle": "Đề giữa kỳ KTPM",
            "questions": [
                {
                    "questionType": "SINGLE_CHOICE",
                    "question": "Unit test dùng để làm gì?",
                    "options": [
                        {"id": "opt-a", "label": "A", "text": "Kiểm thử đơn vị"},
                        {"id": "opt-b", "label": "B", "text": "Thiết kế UI"},
                    ],
                    "correctAnswerId": "opt-a",
                }
            ],
        }
        fake_resp = _FakeGeminiResp(
            200,
            {"candidates": [{"content": {"parts": [{"text": json.dumps(ai_json, ensure_ascii=False)}]}}]},
        )
        with patch.dict(os.environ, {"GEMINI_API_KEY": "fake-test-key", "GEMINI_API_KEYS": ""}), \
             patch.object(exam_parser.httpx.AsyncClient, "post", new=AsyncMock(return_value=fake_resp)):
            r200 = client.post(
                "/student/assignments/parse-uploaded-exam",
                headers=lec_hdrs,
                data={"group_id": "grp-277-ok"},
                files={"file": ("ktpm.txt", "Câu 1: Unit test dùng để làm gì?".encode("utf-8"), "text/plain")},
            )
        self.assertEqual(r200.status_code, 200, r200.text)
        body = r200.json()
        self.assertTrue(body["success"])
        self.assertEqual(body["questionCount"], 1)
        draft_id = body["draftId"]

        db = SessionLocal()
        try:
            draft = db.get(StudyUploadedExamDraftDB, draft_id)
            self.assertIsNotNone(draft)
            self.assertEqual(draft.status, "parsed")
        finally:
            db.close()

        # Giao bài kèm draft_id -> chuyển status="assigned"
        r_assign = client.post(
            "/student/assignments",
            headers=lec_hdrs,
            json={
                "group_ids": ["grp-277-ok"],
                "lecturer_email": "lec277@quizgen.test",
                "title": "Đề giữa kỳ KTPM",
                "mode": "practice",
                "questions": body["questions"],
                "duration_minutes": 30,
                "draft_id": draft_id,
            },
        )
        self.assertEqual(r_assign.status_code, 200, r_assign.text)
        db = SessionLocal()
        try:
            draft_after = db.get(StudyUploadedExamDraftDB, draft_id)
            self.assertEqual(draft_after.status, "assigned")
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
