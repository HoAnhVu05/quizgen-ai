import asyncio
import importlib.util
import io
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SERVICE_ROOT = REPO_ROOT / "services" / "ai-service"
DOC_SERVICE_ROOT = REPO_ROOT / "services" / "document-service"


def _has_pkg(mod_name: str) -> bool:
    try:
        importlib.import_module(mod_name)
        return True
    except Exception:
        return False


def _ensure_optional_stubs() -> None:
    """Provide minimal stdlib-only stubs when optional runtime deps (CI minimal env) are absent."""
    if not _has_pkg("google.generativeai"):
        google_pkg = sys.modules.get("google") or types.ModuleType("google")
        genai_mod = types.ModuleType("google.generativeai")
        genai_mod.configure = lambda **kwargs: None  # type: ignore[attr-defined]
        genai_mod.GenerativeModel = mock.MagicMock()  # type: ignore[attr-defined]
        genai_mod.types = mock.MagicMock()  # type: ignore[attr-defined]
        genai_mod.protos = mock.MagicMock()  # type: ignore[attr-defined]
        genai_client_mod = types.ModuleType("google.generativeai.client")
        genai_types_mod = types.ModuleType("google.generativeai.types")
        genai_mod.client = genai_client_mod  # type: ignore[attr-defined]
        google_pkg.generativeai = genai_mod  # type: ignore[attr-defined]
        sys.modules.setdefault("google", google_pkg)
        sys.modules.setdefault("google.generativeai", genai_mod)
        sys.modules.setdefault("google.generativeai.client", genai_client_mod)
        sys.modules.setdefault("google.generativeai.types", genai_types_mod)

    if not _has_pkg("PIL"):
        pil_pkg = types.ModuleType("PIL")
        pil_img = types.ModuleType("PIL.Image")
        pil_img.Image = object  # type: ignore[attr-defined]
        pil_pkg.Image = pil_img  # type: ignore[attr-defined]
        sys.modules.setdefault("PIL", pil_pkg)
        sys.modules.setdefault("PIL.Image", pil_img)

    if not _has_pkg("docx"):
        docx_mod = types.ModuleType("docx")
        docx_mod.Document = object  # type: ignore[attr-defined]
        docx_shared = types.ModuleType("docx.shared")
        docx_shared.Inches = lambda *a, **k: None  # type: ignore[attr-defined]
        docx_shared.Pt = lambda *a, **k: None  # type: ignore[attr-defined]
        docx_shared.RGBColor = lambda *a, **k: None  # type: ignore[attr-defined]
        docx_enum = types.ModuleType("docx.enum")
        docx_enum_table = types.ModuleType("docx.enum.table")
        docx_enum_table.WD_TABLE_ALIGNMENT = mock.MagicMock()  # type: ignore[attr-defined]
        docx_enum_text = types.ModuleType("docx.enum.text")
        docx_enum_text.WD_ALIGN_PARAGRAPH = mock.MagicMock()  # type: ignore[attr-defined]
        docx_enum_text.WD_TAB_ALIGNMENT = mock.MagicMock()  # type: ignore[attr-defined]
        docx_enum_text.WD_TAB_LEADER = mock.MagicMock()  # type: ignore[attr-defined]
        docx_enum.table = docx_enum_table  # type: ignore[attr-defined]
        docx_enum.text = docx_enum_text  # type: ignore[attr-defined]
        docx_oxml = types.ModuleType("docx.oxml")
        docx_oxml.parse_xml = lambda *a, **k: None  # type: ignore[attr-defined]
        docx_oxml_ns = types.ModuleType("docx.oxml.ns")
        docx_oxml_ns.nsdecls = lambda *a, **k: ""  # type: ignore[attr-defined]
        docx_oxml_ns.qn = lambda tag: tag  # type: ignore[attr-defined]
        docx_oxml.ns = docx_oxml_ns  # type: ignore[attr-defined]
        docx_mod.shared = docx_shared  # type: ignore[attr-defined]
        docx_mod.enum = docx_enum  # type: ignore[attr-defined]
        docx_mod.oxml = docx_oxml  # type: ignore[attr-defined]
        sys.modules.setdefault("docx", docx_mod)
        sys.modules.setdefault("docx.shared", docx_shared)
        sys.modules.setdefault("docx.enum", docx_enum)
        sys.modules.setdefault("docx.enum.table", docx_enum_table)
        sys.modules.setdefault("docx.enum.text", docx_enum_text)
        sys.modules.setdefault("docx.oxml", docx_oxml)
        sys.modules.setdefault("docx.oxml.ns", docx_oxml_ns)

    if not _has_pkg("pydantic"):
        pydantic_mod = types.ModuleType("pydantic")

        class _BaseModel:
            def __init__(self, **kwargs):
                for k, v in kwargs.items():
                    setattr(self, k, v)

        pydantic_mod.BaseModel = _BaseModel  # type: ignore[attr-defined]
        pydantic_mod.Field = lambda *args, **kwargs: None  # type: ignore[attr-defined]
        pydantic_mod.EmailStr = str  # type: ignore[attr-defined]
        sys.modules.setdefault("pydantic", pydantic_mod)

    if not _has_pkg("fastapi"):
        fastapi_mod = types.ModuleType("fastapi")

        class _StubHTTPException(Exception):
            def __init__(self, status_code: int = 500, detail: str = ""):
                super().__init__(detail)
                self.status_code = status_code
                self.detail = detail

        class _StubUploadFile:
            def __init__(self, file=None, filename: str = "", headers=None):
                self.file = file or io.BytesIO()
                self.filename = filename
                self.headers = headers or {}
                self.content_type = (self.headers or {}).get("content-type", "")

            async def read(self, size: int = -1) -> bytes:
                return self.file.read(size)

            async def seek(self, offset: int) -> None:
                self.file.seek(offset)

        class _StubAPIRouter:
            def __init__(self, *args, **kwargs):
                pass

            def __getattr__(self, _name):
                def _decorator(*args, **kwargs):
                    return lambda fn: fn
                return _decorator

        class _StubStatus:
            HTTP_200_OK = 200
            HTTP_201_CREATED = 201
            HTTP_400_BAD_REQUEST = 400
            HTTP_401_UNAUTHORIZED = 401
            HTTP_403_FORBIDDEN = 403
            HTTP_404_NOT_FOUND = 404
            HTTP_413_REQUEST_ENTITY_TOO_LARGE = 413

        fastapi_mod.HTTPException = _StubHTTPException  # type: ignore[attr-defined]
        fastapi_mod.UploadFile = _StubUploadFile  # type: ignore[attr-defined]
        fastapi_mod.APIRouter = _StubAPIRouter  # type: ignore[attr-defined]
        fastapi_mod.File = lambda *args, **kwargs: None  # type: ignore[attr-defined]
        fastapi_mod.Form = lambda *args, **kwargs: None  # type: ignore[attr-defined]
        fastapi_mod.Depends = lambda *args, **kwargs: None  # type: ignore[attr-defined]
        fastapi_mod.Query = lambda *args, **kwargs: None  # type: ignore[attr-defined]
        fastapi_mod.Body = lambda *args, **kwargs: None  # type: ignore[attr-defined]
        fastapi_mod.Header = lambda *args, **kwargs: None  # type: ignore[attr-defined]
        fastapi_mod.Security = lambda *args, **kwargs: None  # type: ignore[attr-defined]
        fastapi_mod.Request = object  # type: ignore[attr-defined]
        fastapi_mod.status = _StubStatus  # type: ignore[attr-defined]

        fastapi_resp = types.ModuleType("fastapi.responses")
        fastapi_resp.FileResponse = object  # type: ignore[attr-defined]
        fastapi_sec = types.ModuleType("fastapi.security")
        fastapi_sec.HTTPBearer = lambda *args, **kwargs: None  # type: ignore[attr-defined]
        fastapi_sec.HTTPAuthorizationCredentials = object  # type: ignore[attr-defined]

        sys.modules.setdefault("fastapi", fastapi_mod)
        sys.modules.setdefault("fastapi.responses", fastapi_resp)
        sys.modules.setdefault("fastapi.security", fastapi_sec)

    if not _has_pkg("defusedxml"):
        import xml.etree.ElementTree as std_et

        defused_mod = types.ModuleType("defusedxml")
        defused_mod.ElementTree = std_et  # type: ignore[attr-defined]
        sys.modules.setdefault("defusedxml", defused_mod)
        sys.modules.setdefault("defusedxml.ElementTree", std_et)

    if not _has_pkg("httpx"):
        httpx_mod = types.ModuleType("httpx")
        httpx_mod.AsyncClient = mock.MagicMock()  # type: ignore[attr-defined]
        httpx_mod.Client = mock.MagicMock()  # type: ignore[attr-defined]
        httpx_mod.Timeout = lambda *a, **k: None  # type: ignore[attr-defined]
        httpx_mod.Limits = lambda *a, **k: None  # type: ignore[attr-defined]
        httpx_mod.HTTPError = Exception  # type: ignore[attr-defined]
        httpx_mod.RequestError = Exception  # type: ignore[attr-defined]
        httpx_mod.HTTPStatusError = Exception  # type: ignore[attr-defined]
        httpx_mod.get = mock.MagicMock()  # type: ignore[attr-defined]
        httpx_mod.post = mock.MagicMock()  # type: ignore[attr-defined]
        sys.modules.setdefault("httpx", httpx_mod)

    if not _has_pkg("dotenv"):
        dotenv_mod = types.ModuleType("dotenv")
        dotenv_mod.load_dotenv = lambda *a, **k: False  # type: ignore[attr-defined]
        sys.modules.setdefault("dotenv", dotenv_mod)

    if not _has_pkg("certifi"):
        certifi_mod = types.ModuleType("certifi")
        certifi_mod.where = lambda: ""  # type: ignore[attr-defined]
        sys.modules.setdefault("certifi", certifi_mod)

    if not _has_pkg("redis"):
        redis_mod = types.ModuleType("redis")
        redis_mod.Redis = mock.MagicMock(side_effect=ConnectionError("redis unavailable"))  # type: ignore[attr-defined]
        redis_mod.from_url = mock.MagicMock(side_effect=ConnectionError("redis unavailable"))  # type: ignore[attr-defined]
        sys.modules.setdefault("redis", redis_mod)

    if not _has_pkg("fitz"):
        fitz_mod = types.ModuleType("fitz")
        fitz_mod.open = mock.MagicMock()  # type: ignore[attr-defined]
        sys.modules.setdefault("fitz", fitz_mod)

    if not _has_pkg("pypdf"):
        pypdf_mod = types.ModuleType("pypdf")
        pypdf_mod.PdfReader = mock.MagicMock()  # type: ignore[attr-defined]
        pypdf_mod.PdfWriter = mock.MagicMock()  # type: ignore[attr-defined]
        sys.modules.setdefault("pypdf", pypdf_mod)

    if not _has_pkg("json_repair"):
        jr_mod = types.ModuleType("json_repair")
        jr_mod.repair_json = lambda text, *a, **k: text  # type: ignore[attr-defined]
        sys.modules.setdefault("json_repair", jr_mod)

    if not (_has_pkg("python_multipart") or _has_pkg("multipart")):
        mp_mod = types.ModuleType("python_multipart")
        mp_mod.__version__ = "0.0.9"  # type: ignore[attr-defined]
        mp_sub = types.ModuleType("python_multipart.multipart")
        mp_sub.parse_options_header = lambda val: (val, {})  # type: ignore[attr-defined]
        mp_mod.multipart = mp_sub  # type: ignore[attr-defined]
        sys.modules.setdefault("python_multipart", mp_mod)
        sys.modules.setdefault("python_multipart.multipart", mp_sub)
        sys.modules.setdefault("multipart", mp_mod)
        sys.modules.setdefault("multipart.multipart", mp_sub)


_ensure_optional_stubs()

from fastapi import HTTPException, UploadFile  # noqa: E402

for p in (str(REPO_ROOT), str(AI_SERVICE_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

os.environ.setdefault("ENVIRONMENT", "development")

from src.copilot_agent import verify_and_sanitize_reply  # noqa: E402


def _load_doc_qgroups_module():
    prev_src_modules = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
    for k in list(prev_src_modules.keys()):
        sys.modules.pop(k, None)
    sys.path.insert(0, str(DOC_SERVICE_ROOT))
    try:
        import importlib
        return importlib.import_module("src.routers.qgroups")
    finally:
        if sys.path and sys.path[0] == str(DOC_SERVICE_ROOT):
            sys.path.pop(0)
        for k in list(sys.modules.keys()):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(prev_src_modules)


class TestQuantaVerifierAndQGroupUpload(unittest.TestCase):
    def test_verify_strips_internal_system_tags_and_dev_identifiers(self):
        raw = (
            "Dạ em đã mở Hộp thoại Hồ sơ cá nhân (`profile.modal`) và dùng `search_textbook_rag` "
            "cùng `patch_question` để kiểm tra `correctAnswerId` ạ.\n"
            "[Hệ thống đã phát 1 hành động: call_huddle(abc)]\n"
            "[Lưu ý hệ thống: Lượt trên có 0 lệnh Bàn tay ảo / action được thực thi]"
        )
        cleaned = verify_and_sanitize_reply(
            raw,
            [{"type": "virtual_hands", "data": {"actionType": "open_profile"}}],
            "mở hồ sơ đổi mật khẩu",
        )
        self.assertNotIn("profile.modal", cleaned)
        self.assertNotIn("search_textbook_rag", cleaned)
        self.assertNotIn("patch_question", cleaned)
        self.assertNotIn("correctAnswerId", cleaned)
        self.assertNotIn("[Hệ thống đã phát", cleaned)
        self.assertNotIn("[Lưu ý hệ thống", cleaned)

    def test_verify_prevents_record_voice_from_claiming_already_sent(self):
        # Dot C6 Mục 10: post-narrator Vietnamese rewrite regexes removed; verify technical/badge sanitizer stays active.
        cleaned = verify_and_sanitize_reply(
            "Dạ em đã mở ghi âm.\n> **✓ Đã xác nhận hoàn tất trên giao diện thực tế** (1/1 bước).",
            [{"type": "virtual_hands", "data": {"actionType": "record_voice"}}],
            "Gửi tin nhắn voice vào Nhóm 2",
        )
        self.assertNotIn("Đã xác nhận hoàn tất", cleaned)
        self.assertIn("mở ghi âm", cleaned)

    def test_upload_qgroup_attachment_returns_413_over_25mb(self):
        qgroups_mod = _load_doc_qgroups_module()
        oversized = b"x" * (qgroups_mod.MAX_CHAT_ATTACHMENT_BYTES + 1024)
        fake_file = UploadFile(
            file=io.BytesIO(oversized),
            filename="huge_video.mp4",
            headers={"content-type": "video/mp4"},
        )

        async def _run():
            return await qgroups_mod.upload_qgroup_attachment(
                fake_file,
                user_info={"id": "u-gv", "email": "gv@uth.edu.vn", "role": "lecturer", "is_admin": False},
            )

        with self.assertRaises(HTTPException) as ctx:
            asyncio.run(_run())
        self.assertEqual(ctx.exception.status_code, 413)

    def test_maybe_compress_video_skips_cleanly_when_ffmpeg_absent_or_small(self):
        qgroups_mod = _load_doc_qgroups_module()
        dummy_path = Path("dummy_small.mp4")

        async def _run_small():
            return await qgroups_mod._maybe_compress_video(
                dummy_path, "a_dummy.mp4", "clip.mp4", "video/mp4", 1024 * 1024
            )

        out_path, out_name, orig_name, ctype, sz = asyncio.run(_run_small())
        self.assertEqual(out_name, "a_dummy.mp4")
        self.assertEqual(sz, 1024 * 1024)

        with mock.patch.object(qgroups_mod.shutil, "which", return_value=None):
            async def _run_no_ffmpeg():
                return await qgroups_mod._maybe_compress_video(
                    dummy_path, "b_dummy.mp4", "clip.mp4", "video/mp4", 10 * 1024 * 1024
                )

            _, out_name2, _, _, sz2 = asyncio.run(_run_no_ffmpeg())
            self.assertEqual(out_name2, "b_dummy.mp4")
            self.assertEqual(sz2, 10 * 1024 * 1024)

    def test_document_font_engine_mixed_tcvn3_and_cache_rate_limit(self):
        import importlib.util
        doc_src = Path(__file__).resolve().parents[2] / "services" / "document-service" / "src"

        fe_spec = importlib.util.spec_from_file_location("doc_font_engine", doc_src / "font_engine.py")
        fe_mod = importlib.util.module_from_spec(fe_spec)
        fe_spec.loader.exec_module(fe_mod)
        E = fe_mod.UniversalFontEngine

        self.assertEqual(
            E.normalize_vietnamese_text("2 H×nh 2.1: Hµm biÕn phøc lµ ¸nh x¹ tõ mÆt ph¼ng"),
            "2 Hình 2.1: Hàm biến phức là ánh xạ từ mặt phẳng",
        )
        self.assertEqual(
            E.normalize_vietnamese_text("2.37a sĩ cã s¬ ®å tÝn hiÖu t\xad¬ng ®\xad¬ng cho trong h×nh 2.37."),
            "2.37a sĩ có sơ đồ tín hiệu tương đương cho trong hình 2.37.",
        )
        self.assertEqual(
            E.normalize_vietnamese_text("Bước sóng 5 μm và 2 × 3 = 6"),
            "Bước sóng 5 μm và 2 × 3 = 6",
        )

        cache_spec = importlib.util.spec_from_file_location("doc_cache", doc_src / "cache.py")
        cache_mod = importlib.util.module_from_spec(cache_spec)
        cache_spec.loader.exec_module(cache_mod)
        c = cache_mod.RedisCacheClient()
        allowed, rem = c.check_ai_rate_limit(user_id="share_email:test-u1", limit=2, window_seconds=60)
        self.assertTrue(allowed)
        self.assertEqual(rem, 1)

    def test_quanta_sanitize_for_proto_converts_datetime_decimal_uuid(self):
        import ast
        from datetime import datetime, timezone
        from decimal import Decimal
        from uuid import UUID

        agent_path = Path(__file__).resolve().parents[2] / "services" / "ai-service" / "src" / "quanta_v3" / "llm_runtime.py"
        src = agent_path.read_text("utf-8")
        tree = ast.parse(src)
        fn_node = next(
            n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_sanitize_for_proto"
        )
        from typing import Any as _Any
        ns = {"Any": _Any}
        exec(compile(ast.Module(body=[fn_node], type_ignores=[]), str(agent_path), "exec"), ns)
        sanitize = ns["_sanitize_for_proto"]

        dt = datetime(2026, 12, 7, 10, 47, 12, 312388, tzinfo=timezone.utc)
        uid = UUID("12345678-1234-5678-1234-567812345678")
        payload = {
            "result": {
                "exam": {
                    "createdAt": dt,
                    "points": Decimal("10.0"),
                    "totalScore": Decimal("9.75"),
                    "ownerId": uid,
                    "codes": ["101", "102"],
                }
            }
        }
        out = sanitize(payload)
        self.assertEqual(out["result"]["exam"]["createdAt"], dt.isoformat())
        self.assertEqual(out["result"]["exam"]["points"], 10)
        self.assertEqual(out["result"]["exam"]["totalScore"], 9.75)
        self.assertEqual(out["result"]["exam"]["ownerId"], str(uid))
        self.assertEqual(out["result"]["exam"]["codes"], ["101", "102"])

    def test_verifier_catches_ticket_card_hallucination_and_testid_leak(self):
        cleaned = verify_and_sanitize_reply(
            "Dạ em đã soạn sẵn Thẻ Phiếu Hỗ Trợ ở bên dưới rồi ạ, hoặc Thầy bấm (qbank-header-code-count-select).\n> **✓ Đã xác nhận hoàn tất trên giao diện thực tế** (1/1 bước).",
            [],
            "tạo ticket hỗ trợ đi",
        )
        self.assertNotIn("qbank-header-code-count-select", cleaned)
        self.assertNotIn("Đã xác nhận hoàn tất", cleaned)
