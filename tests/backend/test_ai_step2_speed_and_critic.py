# -*- coding: utf-8 -*-
"""Unit tests for Step 2 AI speed optimizations and Sparse AI Critic."""

from __future__ import annotations

import asyncio
import importlib
import json
import os
import sys
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SVC_ROOT = REPO_ROOT / "services" / "ai-service"


def _load_ai_pkg():
    prev_path = list(sys.path)
    prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
    prev_db = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = "sqlite:///:memory:"
    os.environ["QUANTA_DISABLE_REDIS"] = "1"
    for k in list(prev_src):
        sys.modules.pop(k, None)
    sys.path.insert(0, str(AI_SVC_ROOT))
    try:
        qg = importlib.import_module("src.quality_guard")
        gc = importlib.import_module("src.generator_client")
        gen_ctx = importlib.import_module("src.generator_context")
        gen_bp = importlib.import_module("src.generator_blueprint")
        return qg, gc, gen_ctx, gen_bp, (prev_path, prev_src, prev_db)
    except Exception:
        for k in list(sys.modules):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(prev_src)
        sys.path[:] = prev_path
        if prev_db is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev_db
        raise


class _FakeResp:
    def __init__(self, payload: dict):
        self.text = json.dumps(payload, ensure_ascii=False)


class TestAiStep2SpeedAndCritic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qg, cls.gc, cls.gen_ctx, cls.gen_bp, cls._restore = _load_ai_pkg()

    @classmethod
    def tearDownClass(cls):
        prev_path, prev_src, prev_db = cls._restore
        for k in list(sys.modules):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(prev_src)
        sys.path[:] = prev_path
        if prev_db is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = prev_db

    def test_sparse_critic_empty_reviews_marks_all_passed_and_enabled(self):
        qs = [
            {
                "id": "q1",
                "questionType": "SINGLE_CHOICE",
                "question": "Thủ đô của Việt Nam là thành phố nào?",
                "options": [
                    {"id": "a", "label": "A", "text": "Hà Nội"},
                    {"id": "b", "label": "B", "text": "Đà Nẵng"},
                ],
                "correctAnswerId": "a",
                "explanation": "Hà Nội là thủ đô của Việt Nam.",
            },
            {
                "id": "q2",
                "questionType": "SINGLE_CHOICE",
                "question": "Số nguyên tố chẵn duy nhất là số nào?",
                "options": [
                    {"id": "a", "label": "A", "text": "2"},
                    {"id": "b", "label": "B", "text": "4"},
                ],
                "correctAnswerId": "a",
                "explanation": "2 chỉ chia hết cho 1 và chính nó.",
            },
        ]
        res_qs, audit = asyncio.run(
            self.qg.run_ai_critic_pass(
                qs,
                generate_fn=lambda **_kw: _FakeResp({"reviews": []}),
                parse_json_fn=json.loads,
            )
        )
        self.assertTrue(audit["criticEnabled"])
        self.assertEqual(audit["criticPassedCount"], 2)
        self.assertEqual(audit["criticFlaggedCount"], 0)
        self.assertFalse(res_qs[0]["needsReview"])

    def test_to_genai_part_encodes_pil_image_as_jpeg_without_mutating_caller(self):
        img = Image.new("RGBA", (1600, 1200), (12, 120, 140, 255))
        part = self.gc._to_genai_part(img)
        self.assertEqual(part.inline_data.mime_type, "image/jpeg")
        self.assertEqual(img.size, (1600, 1200))
        self.assertGreater(len(part.inline_data.data), 100)

    def test_small_exam_up_to_10_questions_uses_single_batch(self):
        class _DummyGen(self.gen_ctx._GeneratorContextMixin):
            def __init__(self):
                self.model = object()
                self.calls = 0

            def _is_usable_academic_image(self, _im):
                return False

            def _prepare_image_part(self, _src):
                return None

            def _parse_json_safely(self, text):
                return json.loads(text)

            def _normalize_questions(self, raw_qs, *_a, **_kw):
                return raw_qs

            def _set_run_critic_audit(self, audit):
                self.audit = audit

            def _generate_with_fallback(self, **_kw):
                self.calls += 1
                return _FakeResp({
                    "questions": [
                        {
                            "id": f"q{i}",
                            "questionType": "SINGLE_CHOICE",
                            "question": f"Câu hỏi kiểm thử số {i} trong chương?",
                            "options": [
                                {"id": "a", "label": "A", "text": f"Đáp án A{i}"},
                                {"id": "b", "label": "B", "text": f"Đáp án B{i}"},
                            ],
                            "correctAnswerId": "a",
                            "explanation": f"Giải thích chi tiết cho câu {i}.",
                        }
                        for i in range(1, 9)
                    ]
                })

        gen = _DummyGen()
        chunks = [{"chunk_id": "c1", "page_number": 1, "text": "Nội dung học thuật hợp lệ dài hơn 40 ký tự để sinh đề."}]
        async def _fake_critic(qs, **_kw):
            return qs, {"criticEnabled": True}

        with patch.object(self.gen_ctx, "run_ai_critic_pass", new=_fake_critic):
            out = asyncio.run(
                gen.generate_questions_from_context(
                    chunks=chunks,
                    bloom_matrix={"nhanBiet": 3, "thongHieu": 3, "vanDung": 2, "phanTich": 0},
                )
            )
        self.assertEqual(gen.calls, 1)
        self.assertEqual(len(out), 8)

    def test_blueprint_sections_run_concurrently_and_preserve_order(self):
        lock = threading.Lock()
        active = 0
        max_active = 0

        class _DummyBpGen(self.gen_bp._GeneratorBlueprintMixin):
            def __init__(self):
                self.model = object()

            def _extract_bloom_ratios(self, _m):
                return {"nhanBiet": 0.5, "thongHieu": 0.5, "vanDung": 0.0, "phanTich": 0.0}

            def _allocate_bloom_counts(self, count, _r):
                return {"nhanBiet": count, "thongHieu": 0, "vanDung": 0, "phanTich": 0}

            def _is_usable_academic_image(self, _im):
                return False

            def _prepare_image_part(self, _src):
                return None

            def _resolve_section_answer_mode(self, _qt, mode, _std):
                return mode or "SINGLE"

            def _parse_json_safely(self, text):
                return json.loads(text)

            def _normalize_questions(self, raw_list, **_kw):
                return raw_list

            def _set_run_critic_audit(self, audit):
                self.audit = audit

            def _generate_blueprint_fallback_section(self, **_kw):
                return []

            def _generate_with_fallback(self, contents=None, **_kw):
                nonlocal active, max_active
                with lock:
                    active += 1
                    max_active = max(max_active, active)
                time.sleep(0.08)
                with lock:
                    active -= 1
                prompt_text = str(contents)
                marker = "Phần 1" if "Phần 1" in prompt_text else ("Phần 2" if "Phần 2" in prompt_text else "Phần 3")
                return _FakeResp({"questions": [{"id": marker, "question": f"Câu {marker}"}]})

        gen = _DummyBpGen()
        chunks = [{"chunk_id": "c1", "page_number": 1, "text": "Nội dung học thuật hợp lệ dài hơn 40 ký tự để sinh đề."}]
        blueprint = {
            "sections": [
                {"id": "sec-1", "title": "Phần 1", "questionType": "SINGLE_CHOICE", "totalQuestions": 1},
                {"id": "sec-2", "title": "Phần 2", "questionType": "SINGLE_CHOICE", "totalQuestions": 1},
                {"id": "sec-3", "title": "Phần 3", "questionType": "SINGLE_CHOICE", "totalQuestions": 1},
            ]
        }
        async def _fake_critic(qs, **_kw):
            return qs, {"criticEnabled": True}

        with patch.object(self.gen_bp, "run_ai_critic_pass", new=_fake_critic):
            out = asyncio.run(gen.generate_questions_with_blueprint(chunks=chunks, blueprint=blueprint))

        self.assertGreaterEqual(max_active, 2)
        self.assertEqual([q["sectionId"] for q in out], ["sec-1", "sec-2", "sec-3"])


if __name__ == "__main__":
    unittest.main()
