# -*- coding: utf-8 -*-
"""Wave 4 regression tests: Blueprint order, LaTeX JSON escape, normalizer guards, AI cache, exam_formatters, slice images."""

from __future__ import annotations

import importlib
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SRC = REPO_ROOT / "services" / "ai-service" / "src"
EXAM_SRC = REPO_ROOT / "services" / "exam-service" / "src"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _load_pkg(pkg_name: str, src_dir: Path):
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(src_dir)]
    sys.modules[pkg_name] = pkg
    return pkg


def _cleanup_pkg(pkg_name: str):
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)


class TestWave4GenerationAndCritic(unittest.TestCase):
    def test_blueprint_order_preserved_even_with_bloom_matrix(self):
        pkg_name = "ai_w4_tail_test"
        _load_pkg(pkg_name, AI_SRC)
        try:
            tmod = importlib.import_module(f"{pkg_name}.generator_norm_tail")
            qs = [
                {"id": "q1", "sectionOrder": 1, "bloomLevel": "Vận dụng"},
                {"id": "q2", "sectionOrder": 1, "bloomLevel": "Nhận biết"},
                {"id": "q3", "sectionOrder": 2, "bloomLevel": "Phân tích"},
                {"id": "q4", "sectionOrder": 2, "bloomLevel": "Thông hiểu"},
            ]
            out = tmod.enforce_normalized_question_totals(
                qs, expected_total=4, is_blueprint=True,
                bloom_matrix={"nhanBiet": 1, "thongHieu": 1, "vanDung": 1, "phanTich": 1},
            )
            self.assertEqual([q["id"] for q in out], ["q1", "q2", "q3", "q4"])
        finally:
            _cleanup_pkg(pkg_name)

    def test_escape_raw_json_latex_preserves_commands_and_unicode(self):
        pkg_name = "ai_w4_qg_test"
        _load_pkg(pkg_name, AI_SRC)
        try:
            qg = importlib.import_module(f"{pkg_name}.quality_guard")
            raw = '{"q": "Tính $\\rightarrow \\uparrow \\tfrac{1}{2} \\boxed{x} \\neg P$ với café \\u00e9\\nDòng 2"}'
            escaped = qg.escape_raw_json_latex(raw)
            parsed = json.loads(escaped)
            q_str = parsed["q"]
            self.assertIn("\\rightarrow", q_str)
            self.assertIn("\\uparrow", q_str)
            self.assertIn("\\tfrac{1}{2}", q_str)
            self.assertIn("\\boxed{x}", q_str)
            self.assertIn("\\neg P", q_str)
            self.assertIn("é", q_str)
            self.assertIn("\nDòng 2", q_str)
        finally:
            _cleanup_pkg(pkg_name)

    def test_norm_item_safe_bool_missing_id_omr_and_fallback_flag(self):
        ai_root = str(REPO_ROOT / "services" / "ai-service")
        prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        _cleanup_pkg("src")
        sys.path.insert(0, ai_root)
        try:
            ni = importlib.import_module("src.generator_norm_item")
            norm_mod = importlib.import_module("src.generator_normalizer")

            fake_self = MagicMock()
            fake_self._resolve_section_answer_mode.side_effect = lambda qt, am, std: am or ("OMR_2025" if qt == "SHORT_ANSWER" else "MCQ_OMR")
            opts = [{"label": "A", "text": "1"}, {"label": "B", "text": "2"}, {"label": "C", "text": "3"}, {"label": "D", "text": "4"}, {"label": "E", "text": "5"}]
            q_in = {"isFallback": "false", "needsReview": "false", "questionType": "SINGLE_CHOICE", "answerMode": "MCQ_OMR"}
            item = ni._build_normalized_question_item(
                "Nhận biết", "c1", "ev", 90, "opt-z", False, 0, None, None, [], opts, ["A", "B", "C", "D"],
                1, q_in, "Ch 1", "tb-1", "q-1", "Cau hoi?", "Sach", opts, fake_self, "vi",
            )
            self.assertFalse(item["isFallback"])
            self.assertTrue(item["needsReview"])  # opt-z fell back to opt-a

            q_sa = {"questionType": "SHORT_ANSWER", "answerMode": "OMR_2025", "shortAnswer": "123.45"}
            item_sa = ni._build_normalized_question_item(
                "Vận dụng", "c1", "ev", 90, "", False, 0, None, None, [], [], ["A", "B", "C", "D"],
                1, q_sa, "Ch 1", "tb-1", "q-2", "Gia tri?", "Sach", [], fake_self, "vi",
            )
            self.assertTrue(item_sa["needsReview"])
            self.assertFalse(item_sa["shortAnswer"].endswith(","))

            class _NormHost(norm_mod._GeneratorNormalizerMixin):
                def _is_usable_academic_image(self, im):
                    return True

                def _resolve_section_answer_mode(self, qt, am, std):
                    return am or "MCQ_OMR"

            host = _NormHost()
            out_list = host._normalize_questions(
                raw_list=[{
                    "question": "Xem hình vẽ minh họa?",
                    "hasImage": True,
                    "imageUrl": "/api/v1/documents/images/hallucinated_fake.png",
                    "options": [{"id": "opt-a", "label": "A", "text": "1"}, {"id": "opt-b", "label": "B", "text": "2"}, {"id": "opt-c", "label": "C", "text": "3"}, {"id": "opt-d", "label": "D", "text": "4"}],
                    "correctAnswerId": "opt-a",
                }],
                chunks=[{"chunk_id": "c1", "document_id": "tb-1", "page_number": 1, "text": "Noi dung"}],
                document_id="tb-1",
                chapter_name="Ch 1",
                images_meta=[{"url": "/api/v1/documents/images/real_fig1.png", "document_id": "tb-1", "page_number": 10}],
            )
            self.assertFalse(out_list[0]["hasImage"])
            self.assertIsNone(out_list[0]["imageUrl"])
        finally:
            if sys.path and sys.path[0] == ai_root:
                sys.path.remove(ai_root)
            _cleanup_pkg("src")
            sys.modules.update(prev_src)

    def test_ai_cache_no_memory_mirror_on_redis_and_lru_cap(self):
        pkg_name = "ai_w4_cache_test"
        _load_pkg(pkg_name, AI_SRC)
        try:
            cmod = importlib.import_module(f"{pkg_name}.cache")
            rc = cmod.RedisCacheClient()
            rc.is_connected = True
            rc.client = MagicMock()
            rc._memory_store.clear()
            rc.set_json("ai:gen_job:j1", {"questions": [1, 2, 3]}, ttl=60)
            rc.client.set.assert_called_once()
            self.assertNotIn("ai:gen_job:j1", rc._memory_store)

            rc.is_connected = False
            rc.client = None
            with patch.object(cmod, "_MAX_MEM_CACHE_ENTRIES", 4):
                for i in range(9):
                    rc.set_json(f"k-{i}", {"i": i}, ttl=60)
                self.assertLessEqual(len(rc._memory_store), 4)
        finally:
            _cleanup_pkg(pkg_name)

    def test_exam_formatters_persists_extra_metadata_and_blank_non_mcq_key(self):
        exam_root = str(REPO_ROOT / "services" / "exam-service")
        prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        for k in list(sys.modules.keys()):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.path.insert(0, exam_root)
        try:
            ef = importlib.import_module("src.exam_formatters")
            for k in ("passageData", "sectionId", "sectionOrder", "examStandard", "sourceEvidence", "pageNumber"):
                self.assertIn(k, ef._MULTI_FORMAT_META_KEYS)
            added = []
            fake_db = MagicMock()
            fake_db.query.return_value.filter.return_value.first.return_value = None
            fake_db.add.side_effect = lambda obj: added.append(obj)
            ef._upsert_exam_questions_to_db(
                fake_db,
                [{
                    "id": "q-essay-1", "question": "Trình bày định lý?", "questionType": "ESSAY",
                    "answerMode": "WRITTEN", "options": [], "passageData": {"text": "Doan van"},
                    "sectionId": "sec-2", "sectionOrder": 2, "examStandard": "BGD_2025",
                    "sourceEvidence": "Trang 12", "pageNumber": 12,
                }],
                "lec-1",
            )
            self.assertEqual(len(added), 1)
            self.assertEqual(added[0].correct_answer_id, "")
            self.assertEqual(added[0].extra_metadata["sectionId"], "sec-2")
            self.assertEqual(added[0].extra_metadata["pageNumber"], 12)
        finally:
            if sys.path and sys.path[0] == exam_root:
                sys.path.remove(exam_root)
            for k in list(sys.modules.keys()):
                if k == "src" or k.startswith("src."):
                    sys.modules.pop(k, None)
            sys.modules.update(prev_src)

    def test_slice_pil_images_matches_chapter_label_and_namespaces_docs(self):
        ai_root = str(REPO_ROOT / "services" / "ai-service")
        prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        _cleanup_pkg("src")
        sys.path.insert(0, ai_root)
        try:
            ctx_mod = importlib.import_module("src.generator_context")
            im_a, im_b = MagicMock(name="docA_p42"), MagicMock(name="docB_p42")
            chunks = [
                {"chunk_id": "c-a", "document_id": "docA", "page_number": 42, "images": [{"url": "/a42.png", "document_id": "docA", "page_number": 42}]},
                {"chunk_id": "c-b", "document_id": "docB", "page_number": 42, "images": [{"url": "/b42.png", "document_id": "docB", "page_number": 42}]},
            ]
            entries = [
                ({"url": "/a42.png", "document_id": "docA", "page_number": 42}, im_a),
                ({"url": "/b42.png", "document_id": "docB", "page_number": 42}, im_b),
            ]
            picked = ctx_mod._select_slice_pil_images("[CHUNK_ID: c-a] (Trang 42 - Chương 3)\nNoi dung", chunks, entries)
            self.assertEqual(picked, [im_a])
            empty = ctx_mod._select_slice_pil_images("[CHUNK_ID: c-other] (Trang 99 - Chương 9)\nNoi dung", chunks, entries)
            self.assertEqual(empty, [])
        finally:
            if sys.path and sys.path[0] == ai_root:
                sys.path.remove(ai_root)
            _cleanup_pkg("src")
            sys.modules.update(prev_src)


if __name__ == "__main__":
    unittest.main()
