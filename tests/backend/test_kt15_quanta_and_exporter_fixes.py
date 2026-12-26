"""Unit tests verifying all 5 root-cause backend fixes in Chỉ Thị KT-1.5."""

from __future__ import annotations

import asyncio
import importlib.util
import io
import os
import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
AI_SVC_ROOT = os.path.join(REPO_ROOT, "services", "ai-service")
EXAM_SVC_ROOT = os.path.join(REPO_ROOT, "services", "exam-service")

if AI_SVC_ROOT not in sys.path:
    sys.path.insert(0, AI_SVC_ROOT)


def _has_real_pkg(mod_name: str) -> bool:
    try:
        return importlib.util.find_spec(mod_name) is not None
    except Exception:
        return False


def _stub_optional_deps_for_slim_ci() -> None:
    if not _has_real_pkg("google.genai"):
        genai_types_mod = types.ModuleType("google.genai.types")
        genai_types_mod.Type = SimpleNamespace(
            STRING="STRING", INTEGER="INTEGER", NUMBER="NUMBER",
            BOOLEAN="BOOLEAN", OBJECT="OBJECT", ARRAY="ARRAY",
        )
        for cls_name in ("Schema", "FunctionDeclaration", "Tool", "Content", "Part", "FunctionResponse"):
            setattr(genai_types_mod, cls_name, lambda **kw: SimpleNamespace(**kw))
        new_genai_mod = types.ModuleType("google.genai")
        new_genai_mod.types = genai_types_mod
        sys.modules.setdefault("google.genai.types", genai_types_mod)
        sys.modules.setdefault("google.genai", new_genai_mod)
        google_pkg = sys.modules.setdefault("google", types.ModuleType("google"))
        google_pkg.genai = new_genai_mod
    if not _has_real_pkg("google.generativeai"):
        protos_ns = SimpleNamespace(
            Type=SimpleNamespace(
                STRING="STRING", INTEGER="INTEGER", NUMBER="NUMBER",
                BOOLEAN="BOOLEAN", OBJECT="OBJECT", ARRAY="ARRAY",
            ),
            Schema=lambda **kw: SimpleNamespace(**kw),
            FunctionDeclaration=lambda **kw: SimpleNamespace(**kw),
            Tool=lambda **kw: SimpleNamespace(**kw),
        )
        genai_client = types.ModuleType("google.generativeai.client")
        genai_types = types.ModuleType("google.generativeai.types")
        genai_mod = types.ModuleType("google.generativeai")
        genai_mod.configure = lambda **k: None
        genai_mod.GenerativeModel = MagicMock()
        genai_mod.types = MagicMock()
        genai_mod.protos = protos_ns
        genai_mod.client = genai_client
        sys.modules.setdefault("google.generativeai.client", genai_client)
        sys.modules.setdefault("google.generativeai.types", genai_types)
        sys.modules.setdefault("google.generativeai", genai_mod)
        google_pkg = sys.modules.setdefault("google", types.ModuleType("google"))
        google_pkg.generativeai = genai_mod
    if not _has_real_pkg("dotenv"):
        dotenv_mod = types.ModuleType("dotenv")
        dotenv_mod.load_dotenv = lambda *a, **k: False
        sys.modules.setdefault("dotenv", dotenv_mod)
    if not _has_real_pkg("httpx"):
        httpx_mod = types.ModuleType("httpx")
        httpx_mod.AsyncClient = MagicMock()
        httpx_mod.Client = MagicMock()
        sys.modules.setdefault("httpx", httpx_mod)


_stub_optional_deps_for_slim_ci()

try:
    from docx import Document  # type: ignore
    from PIL import Image  # type: ignore
    _HAS_DOCX_PIL = True
except ImportError:
    Document = None  # type: ignore
    Image = None  # type: ignore
    _HAS_DOCX_PIL = False


def _load_word_exporter():
    import importlib
    pkg_name = "_kt15_exam_exporters"
    mod_name = f"{pkg_name}.word_exporter"
    if mod_name in sys.modules:
        return sys.modules[mod_name].WordExamExporter
    exporters_dir = os.path.join(EXAM_SVC_ROOT, "src", "exporters")
    if pkg_name not in sys.modules:
        pkg = types.ModuleType(pkg_name)
        pkg.__path__ = [exporters_dir]
        sys.modules[pkg_name] = pkg
    return importlib.import_module(mod_name).WordExamExporter


class TestKT15BackendFixes(unittest.TestCase):
    """Verify Lỗi 1–5 of Chỉ Thị KT-1.5."""

    def test_01_qgroup_chat_manage_allow_unfriended_policy(self):
        from src.quanta_v3.executors import social_exec

        seen_calls = []

        async def fake_resolve(ctx, email, args, allow_unfriended=False):
            seen_calls.append((args.get("action"), allow_unfriended))
            if not allow_unfriended:
                return "dm-peer-1", "Thầy Minh", [], "UNFRIENDED_HUDDLE_REFRIEND_REQUIRED"
            return "dm-peer-1", "Thầy Minh", [], ""

        async def fake_http_json_with_status(method, url, headers=None, json_body=None, timeout=5.0):
            return {"ok": True, "status": 200, "data": {"ok": True, "clearedCount": 0, "messageId": "m-1"}}

        async def fake_set_mute(args, ctx, user_message=""):
            return {
                "ok": True,
                "v3_command": {"commandId": "qgroup.setMute", "command": "qgroup.setMute", "params": {"muted": True}},
                "action": {"data": {}},
            }

        ctx = {"userId": "u-1", "userEmail": "lec@uth.edu.vn", "userRole": "lecturer"}
        with patch.object(social_exec, "_resolve_qgroup_id", side_effect=fake_resolve), \
             patch.object(social_exec, "http_json_with_status", side_effect=fake_http_json_with_status), \
             patch.object(social_exec, "exec_qgroup_set_mute", side_effect=fake_set_mute):
            for op, extra in (
                ("recall_message", {"messageId": "m-1"}),
                ("delete_message", {"messageId": "m-1"}),
                ("mute", {"targetName": "Thầy Minh", "muted": True}),
            ):
                res = asyncio.run(
                    social_exec.exec_qgroup_chat_manage({"action": op, "targetName": "Thầy Minh", **extra}, ctx, "")
                )
                self.assertNotEqual(
                    res.get("error"),
                    "UNFRIENDED_HUDDLE_REFRIEND_REQUIRED",
                    f"{op} must NOT be blocked by UNFRIENDED_HUDDLE_REFRIEND_REQUIRED",
                )

            huddle_res = asyncio.run(
                social_exec.exec_qgroup_chat_manage({"action": "start_huddle", "targetName": "Thầy Minh"}, ctx, "")
            )
            self.assertFalse(huddle_res.get("ok"))
            self.assertEqual(huddle_res.get("error"), "UNFRIENDED_HUDDLE_REFRIEND_REQUIRED")

        self.assertIn(("recall_message", True), seen_calls)
        self.assertIn(("delete_message", True), seen_calls)
        self.assertIn(("mute", True), seen_calls)
        self.assertIn(("start_huddle", False), seen_calls)

    @unittest.skipUnless(_HAS_DOCX_PIL, "python-docx/Pillow not installed in slim CI")
    def test_02_word_exporter_reencodes_images_to_png_and_falls_back(self):
        WordExamExporter = _load_word_exporter()
        # Create valid JPEG with EXIF/mode variations -> must re-encode to clean PNG
        jpeg_buf = io.BytesIO()
        Image.new("RGB", (64, 48), color="#008689").save(jpeg_buf, format="JPEG")
        import base64
        data_uri = "data:image/jpeg;base64," + base64.b64encode(jpeg_buf.getvalue()).decode("ascii")

        resolved = WordExamExporter._resolve_image_stream(data_uri)
        self.assertIsNotNone(resolved)
        stream, w, h = resolved
        raw_head = stream.read(8)
        self.assertEqual(raw_head, b"\x89PNG\r\n\x1a\n")
        self.assertEqual((w, h), (64.0, 48.0))

        # Corrupt / rejected add_picture must NOT raise UnrecognizedImageError
        doc = Document()
        with patch.object(WordExamExporter, "_resolve_image_stream", return_value=(io.BytesIO(b"NOT_AN_IMAGE"), 100.0, 60.0)):
            WordExamExporter._insert_question_diagram(doc, {"imageUrl": "fake.png", "imageCaption": "Sơ đồ thử nghiệm"})
        self.assertGreaterEqual(len(doc.inline_shapes), 1)

    def test_03_exam_generate_validates_bloom_ratio_sum_100(self):
        from src.quanta_v3.executors import exam_exec

        ctx = {"userId": "u-1", "userEmail": "lec@uth.edu.vn", "userRole": "lecturer", "documentId": "doc-1"}
        # Invalid sum 25 + 25 + 0 + 25 = 75 -> must reject with INVALID_BLOOM_RATIO
        bad_res = asyncio.run(
            exam_exec.exec_exam_generate(
                {"bookId": "doc-1", "questionCount": 10, "know": 25, "understand": 25, "analyze": 25},
                ctx,
                "Sinh 10 câu chia bloom 25/25/0/25",
            )
        )
        self.assertFalse(bad_res.get("ok"))
        self.assertEqual(bad_res.get("error"), "INVALID_BLOOM_RATIO")
        self.assertIn("75%", str((bad_res.get("hint") or "")))

        # Valid sum 25/25/25/25 -> must NOT return INVALID_BLOOM_RATIO
        with patch.object(
            exam_exec,
            "_verify_accessible_book_async",
            new=AsyncMock(return_value={"ok": False, "error": "STOP_AFTER_BLOOM_CHECK"}),
        ):
            ok_chk = asyncio.run(
                exam_exec.exec_exam_generate(
                    {"bookId": "doc-1", "questionCount": 10, "know": 25, "understand": 25, "apply": 25, "analyze": 25},
                    ctx,
                    "Sinh 10 câu chia bloom 25/25/25/25",
                )
            )
            self.assertEqual(ok_chk.get("error"), "STOP_AFTER_BLOOM_CHECK")

    def test_04_reconcile_book_topic_semantic_rag_fallback(self):
        from src.quanta_v3.executors import exam_exec

        ctx = {"userId": "u-1", "userEmail": "lec@uth.edu.vn", "userRole": "lecturer"}
        docs = [{"id": "tb-hcm", "name": "Lịch sử Đảng CSVN.pdf", "subject": "Chính trị"}]

        # Lexical miss + RAG semantic hit >= 0.68 -> MUST allow
        with patch.object(exam_exec, "_fetch_accessible_docs_http", new=AsyncMock(return_value=docs)), \
             patch.object(exam_exec, "http_get_json", new=AsyncMock(return_value={"chapters": [{"title": "Chương 1: Sự ra đời"}]})), \
             patch.object(exam_exec, "http_post_json", side_effect=[
                 {"chunkMatches": []},  # all_words miss
                 {"chunkMatches": []},  # any_token miss
                 {"citationCards": [{"documentId": "tb-hcm", "relevanceScore": 81.5, "text": "Hồ Chí Minh"}]},  # RAG hit
             ]):
            res_hit = asyncio.run(
                exam_exec._reconcile_book_against_topic_async("tb-hcm", "Lịch sử Đảng CSVN.pdf", "bac ho", "u-1", "lec@uth.edu.vn", ctx, raw_topic_query="Bác Hồ")
            )
            self.assertTrue(res_hit.get("ok"), f"Expected semantic fallback hit, got: {res_hit}")

        # Lexical miss + RAG semantic miss -> MUST still return NO_BOOK_MATCHING_TOPIC
        with patch.object(exam_exec, "_fetch_accessible_docs_http", new=AsyncMock(return_value=docs)), \
             patch.object(exam_exec, "http_get_json", new=AsyncMock(return_value={"chapters": [{"title": "Chương 1: Sự ra đời"}]})), \
             patch.object(exam_exec, "http_post_json", side_effect=[
                 {"chunkMatches": []},  # all_words miss
                 {"chunkMatches": []},  # any_token miss
                 {"citationCards": [{"documentId": "tb-hcm", "relevanceScore": 35.0, "score": 0.35}]},  # RAG miss
             ]):
            res_miss = asyncio.run(
                exam_exec._reconcile_book_against_topic_async("tb-hcm", "Lịch sử Đảng CSVN.pdf", "bac ho", "u-1", "lec@uth.edu.vn", ctx, raw_topic_query="Bác Hồ")
            )
            self.assertFalse(res_miss.get("ok"))
            self.assertEqual(res_miss.get("error"), "NO_BOOK_MATCHING_TOPIC")

        # Off-topic syllable overlap (relevanceScore=70.17, lexicalScore=40.0) -> MUST be rejected
        with patch.object(exam_exec, "_fetch_accessible_docs_http", new=AsyncMock(return_value=docs)), \
             patch.object(exam_exec, "http_get_json", new=AsyncMock(return_value={"chapters": [{"title": "Chương 1: Sự ra đời"}]})), \
             patch.object(exam_exec, "http_post_json", side_effect=[
                 {"chunkMatches": []},  # all_words miss
                 {"chunkMatches": []},  # any_token miss
                 {"citationCards": [{"documentId": "tb-hcm", "relevanceScore": 70.17, "lexicalScore": 40.0}]},
             ]):
            res_off_topic = asyncio.run(
                exam_exec._reconcile_book_against_topic_async(
                    "tb-hcm",
                    "Lịch sử Đảng CSVN.pdf",
                    "hoa hoc huu co ankan",
                    "u-1",
                    "lec@uth.edu.vn",
                    ctx,
                    raw_topic_query="Hóa học hữu cơ ankan",
                )
            )
            self.assertFalse(res_off_topic.get("ok"))
            self.assertEqual(res_off_topic.get("error"), "NO_BOOK_MATCHING_TOPIC")

    def test_05_incident_recovery_forbids_blaming_token_when_not_exhausted(self):
        from src.quanta_v3 import react_readonly

        fake_snap = {
            "quotaSummary": {"planCode": "FREE", "remainingTokens": 90000, "limitTokens": 100000, "exhausted": False},
            "documentsSummary": {"count": 2},
            "step3QuestionsCount": 10,
            "step4QuestionsCount": 10,
            "examsSummary": {"count": 1},
        }
        with patch.object(react_readonly, "build_unified_state_snapshot", new=AsyncMock(return_value=fake_snap)):
            prompt = asyncio.run(
                react_readonly._build_react_sys_instruction(
                    "[QUANTA_INCIDENT_RECOVERY] Lỗi HTTP 500 tại /api/v1/exams/export",
                    {"currentScreen": "bank", "userRole": "lecturer"},
                    ["review_bank_export"],
                )
            )
        self.assertIn("exhausted=False", prompt)
        self.assertIn("KHÔNG đổ lỗi cho hạn mức Token", prompt)
        self.assertIn("/exams/export", prompt)


if __name__ == "__main__":
    unittest.main()
