# -*- coding: utf-8 -*-
"""[DOT6] RED -> GREEN backend tests for multi-format question patch persistence & schema."""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SVC_DIR = REPO_ROOT / "services" / "ai-service"
EXAM_SVC_DIR = REPO_ROOT / "services" / "exam-service"


def _load_ai_modules():
    # Ensure ai-service's src is importable
    ai_str = str(AI_SVC_DIR)
    if ai_str not in sys.path:
        sys.path.insert(0, ai_str)
    import importlib
    tc = importlib.import_module("src.quanta_v3.tools_catalog")
    ex = importlib.import_module("src.quanta_v3.executors.exam_exec")
    return tc, ex


class TestDot6ExamPatchSchemaAndExec(unittest.TestCase):
    def test_tools_catalog_patch_includes_options_and_correct_answer_ids(self) -> None:
        tc, _ = _load_ai_modules()
        props = tc.V3_TOOLS["exam.reviewAction"]["schema"].properties["patch"].properties
        self.assertIn("options", props, "exam.reviewAction patch schema missing 'options'")
        self.assertIn("correctAnswerIds", props, "exam.reviewAction patch schema missing 'correctAnswerIds'")

    def test_exec_bank_patch_clears_old_type_fields_and_sets_written_mode(self) -> None:
        _, exam_exec = _load_ai_modules()
        captured = {}

        async def fake_http(method, url, headers=None, json_body=None, timeout=5.0):
            captured["method"] = method
            captured["url"] = url
            captured["body"] = json_body
            return {"ok": True, "status": 200, "data": {"id": "q-100"}}

        with patch.object(exam_exec, "http_json_with_status", side_effect=fake_http):
            res = asyncio.run(
                exam_exec.exec_exam_review_action(
                    {
                        "reviewAction": "patch_question",
                        "targetScreen": "bank",
                        "questionId": "q-100",
                        "patch": {
                            "questionType": "ESSAY",
                            "question": "Phân tích cung cầu?",
                            "options": [],
                            "sampleAnswer": "Lời giải mẫu",
                            "essayRubric": [{"step": "Ý 1", "score": 2.0}],
                            "answerLines": 8,
                        },
                    },
                    {"user": {"id": "lec-001", "role": "lecturer"}},
                    "đổi câu sang tự luận",
                )
            )
        self.assertTrue(res.get("ok"), res)
        body = captured.get("body") or {}
        self.assertEqual(captured.get("method"), "PUT")
        self.assertEqual(body.get("questionType"), "ESSAY")
        self.assertEqual(body.get("answerMode"), "WRITTEN")
        self.assertEqual(body.get("options"), [])
        self.assertEqual(body.get("correctAnswerId"), "")
        self.assertEqual(body.get("question"), "Phân tích cung cầu?")
        self.assertEqual(body.get("sampleAnswer"), "Lời giải mẫu")
        self.assertEqual(body.get("essayRubric"), [{"step": "Ý 1", "score": 2.0}])
        self.assertEqual(body.get("answerLines"), 8)
        self.assertEqual(body.get("statements"), [])
        self.assertEqual(body.get("matchingPairs"), [])
        self.assertEqual(body.get("shortAnswer"), "")

    def test_exam_service_sqlite_round_trip_multiformat_update(self) -> None:
        script = r"""
import json, sys
sys.path.insert(0, %r)
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request
from src import models as emodels
from src import main as emain

assert hasattr(emodels.QuestionDB, "extra_metadata"), "MISSING_EXTRA_METADATA"

engine = create_engine("sqlite:///:memory:")
orig_s1 = emodels.QuestionDB.__table__.schema
orig_s2 = emodels.QuestionAuditLogDB.__table__.schema
emodels.QuestionDB.__table__.schema = None
emodels.QuestionAuditLogDB.__table__.schema = None
try:
    emodels.QuestionDB.__table__.create(engine)
    emodels.QuestionAuditLogDB.__table__.create(engine)
    db = sessionmaker(bind=engine)()
    db.add(emodels.QuestionDB(
        id="q-dot6-1",
        source_chunk_id="chunk-1",
        textbook_name="Giáo trình test",
        chapter="Chương 1",
        bloom_level="Thông hiểu",
        question_text="Câu trắc nghiệm gốc?",
        options=[{"id": "A", "label": "A", "text": "Opt A"}, {"id": "B", "label": "B", "text": "Opt B"}],
        correct_answer_id="A",
        explanation="Giải thích gốc",
        confidence_score=95,
        status="pending",
        created_by="lec-001",
    ))
    db.commit()
    req = Request({"type": "http", "headers": [], "client": ("127.0.0.1", 1234)})
    payload = emodels.QuestionUpdateSchema(
        questionType="ESSAY",
        answerMode="WRITTEN",
        question="Câu tự luận mới?",
        options=[],
        correctAnswerId="",
        sampleAnswer="Bài giải mẫu đầy đủ",
        essayRubric=[{"step": "Lập luận", "score": 1.5}],
        answerLines=12,
        points=2.0,
        sectionTitle="Phần II. Tự luận",
        lecturerId="lec-001",
    )
    lec_user = {"id": "lec-001", "user_id": "lec-001", "role": "lecturer", "email": "lec-001@vnu.edu.vn"}
    emain.update_question("q-dot6-1", payload, req, current_user=lec_user, x_user_id="lec-001", db=db)
    f1 = emain.get_question("q-dot6-1", req, current_user=lec_user, db=db)
    payload2 = emodels.QuestionUpdateSchema(
        questionType="SINGLE_CHOICE",
        answerMode="MCQ_OMR",
        question="Câu trắc nghiệm lại?",
        options=[{"id": "A", "label": "A", "text": "Mới A"}, {"id": "B", "label": "B", "text": "Mới B"}],
        correctAnswerId="B",
        sampleAnswer="",
        essayRubric=[],
        answerLines=0,
        lecturerId="lec-001",
    )
    emain.update_question("q-dot6-1", payload2, req, current_user=lec_user, x_user_id="lec-001", db=db)
    f2 = emain.get_question("q-dot6-1", req, current_user=lec_user, db=db)
    print(json.dumps({"f1": f1, "f2": f2}, ensure_ascii=False))
finally:
    emodels.QuestionDB.__table__.schema = orig_s1
    emodels.QuestionAuditLogDB.__table__.schema = orig_s2
""" % (str(EXAM_SVC_DIR),)

        proc = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, f"exam-service round-trip failed:\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
        data = json.loads(proc.stdout.strip().splitlines()[-1])
        f1, f2 = data["f1"], data["f2"]
        self.assertEqual(f1["question"], "Câu tự luận mới?")
        self.assertEqual(f1["questionType"], "ESSAY")
        self.assertEqual(f1["answerMode"], "WRITTEN")
        self.assertEqual(f1["options"], [])
        self.assertEqual(f1["correctAnswerId"], "")
        self.assertEqual(f1["sampleAnswer"], "Bài giải mẫu đầy đủ")
        self.assertEqual(f1["essayRubric"], [{"step": "Lập luận", "score": 1.5}])
        self.assertEqual(f1["answerLines"], 12)
        self.assertEqual(f1["points"], 2.0)
        self.assertEqual(f1["sectionTitle"], "Phần II. Tự luận")

        self.assertEqual(f2["questionType"], "SINGLE_CHOICE")
        self.assertEqual(f2["answerMode"], "MCQ_OMR")
        self.assertEqual(len(f2["options"]), 2)
        self.assertEqual(f2["correctAnswerId"], "B")
        self.assertNotIn("sampleAnswer", f2)
        self.assertNotIn("essayRubric", f2)

    def test_dynamic_prefix_resolution_accepts_registered_and_enforces_ai_callable(self) -> None:
        ai_str = str(AI_SVC_DIR)
        if ai_str not in sys.path:
            sys.path.insert(0, ai_str)
        import importlib
        rag = importlib.import_module("src.copilot_system_rag")
        uw = importlib.import_module("src.quanta_v3.ui_whitelist")

        self.assertTrue(
            hasattr(rag, "resolve_registered_ui_element"),
            "copilot_system_rag missing resolve_registered_ui_element",
        )
        amap = json.loads((REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json").read_text(encoding="utf-8"))
        els = amap.get("elements") or {}
        mid, mdef = rag.resolve_registered_ui_element("textbook-my-inspect-btn-doc-cap-pw-ready", els)
        self.assertEqual(mid, "textbook-my-inspect-item-btn")
        self.assertIsNotNone(mdef)

        # Concrete suffixed ID of an aiCallable=false element MUST still be blocked!
        err = uw.validate_virtual_hands_call(
            action_type="click",
            target_name="textbook-my-cancel-btn-doc-cap-pw-ext",
            payload={},
            user_message="hủy quét",
            ctx={"currentScreen": "upload", "visibleTestIds": ["textbook-my-cancel-btn-doc-cap-pw-ext"]},
            target_screen="upload",
        )
        self.assertIsNotNone(err)
        self.assertEqual(err.get("error"), "UI_ELEMENT_NOT_AI_CALLABLE")

        # Concrete suffixed ID of an aiCallable=true element MUST be allowed!
        ok_err = uw.validate_virtual_hands_call(
            action_type="click",
            target_name="textbook-my-inspect-btn-doc-cap-pw-ready",
            payload={},
            user_message="xem trích đoạn",
            ctx={"currentScreen": "upload", "visibleTestIds": ["textbook-my-inspect-btn-doc-cap-pw-ready"]},
            target_screen="upload",
        )
        self.assertIsNone(ok_err)

        # Unknown ID MUST still be rejected!
        bad_err = uw.validate_virtual_hands_call(
            action_type="click",
            target_name="nonexistent-fake-btn-123",
            payload={},
            user_message="bấm nút ảo",
            ctx={"currentScreen": "upload", "visibleTestIds": []},
            target_screen="upload",
        )
        self.assertIsNotNone(bad_err)
        self.assertEqual(bad_err.get("error"), "UI_ELEMENT_NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
