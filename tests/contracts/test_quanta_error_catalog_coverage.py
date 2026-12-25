# -*- coding: utf-8 -*-
"""
AST Contract Test — 100% Error Catalog Coverage (`test_quanta_error_catalog_coverage.py`):
- Quét toàn bộ `services/ai-service/src/quanta_v3/**/*.py` bằng AST.
- Bắt buộc mọi mã lỗi in hoa phát ra từ `norm_result(..., error=...)` hoặc `"errorCode": "..."`
  phải có bản dịch tiếng Việt rõ nghĩa (>= 8 ký tự) trong `INTERNAL_ERR_CODE_VI_MAP`.
- Kiểm chứng `sanitize_user_facing_error` và `format_orchestrator_exception_reply` KHÔNG bao giờ lộ mã/JSON thô.
"""

from __future__ import annotations

import ast
import pathlib
import re
import sys
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
AI_SERVICE_ROOT = REPO_ROOT / "services" / "ai-service"
QUANTA_V3_DIR = AI_SERVICE_ROOT / "src" / "quanta_v3"
if str(AI_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_ROOT))

from src.quanta_v3.error_catalog import (  # noqa: E402
    INTERNAL_ERR_CODE_VI_MAP,
    format_orchestrator_exception_reply,
    sanitize_user_facing_error,
)

_CODE_RE = re.compile(r"^[A-Z][A-Z0-9_]{2,}$")
_HTTP_DYN_RE = re.compile(r"^HTTP_\d{3}$")


def _extract_codes_from_expr(node: ast.AST, out: set[str]) -> None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        head = node.value.split(":", 1)[0].strip()
        if _CODE_RE.match(head) and not _HTTP_DYN_RE.match(head):
            out.add(head)
    elif isinstance(node, ast.JoinedStr):
        for val in node.values:
            if isinstance(val, ast.Constant) and isinstance(val.value, str):
                head = val.value.split(":", 1)[0].strip()
                if head.endswith("_"):
                    # Tiền tố động kiểu f"DOC_{scope}_FAILED"
                    return
                if _CODE_RE.match(head) and not _HTTP_DYN_RE.match(head):
                    out.add(head)
                break
    elif isinstance(node, ast.BoolOp):
        for val in node.values:
            _extract_codes_from_expr(val, out)
    elif isinstance(node, ast.IfExp):
        _extract_codes_from_expr(node.body, out)
        _extract_codes_from_expr(node.orelse, out)
    elif isinstance(node, ast.Call):
        fn = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
        if fn == "str" and node.args:
            _extract_codes_from_expr(node.args[0], out)


def _scan_all_error_codes() -> set[str]:
    found: set[str] = set()
    for py in sorted(QUANTA_V3_DIR.rglob("*.py")):
        tree = ast.parse(py.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                fn = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
                if fn == "norm_result":
                    for kw in node.keywords:
                        if kw.arg == "error":
                            _extract_codes_from_expr(kw.value, found)
            if isinstance(node, ast.Dict):
                for k, v in zip(node.keys, node.values):
                    if isinstance(k, ast.Constant) and k.value == "errorCode":
                        _extract_codes_from_expr(v, found)
    return found


class TestQuantaErrorCatalogCoverage(unittest.TestCase):
    def test_all_ast_error_codes_have_vietnamese_translation(self):
        codes = _scan_all_error_codes()
        self.assertGreater(len(codes), 80, "AST scan should discover Quanta v3 error codes")
        missing = sorted(c for c in codes if c not in INTERNAL_ERR_CODE_VI_MAP)
        self.assertEqual(missing, [], f"Error codes missing from INTERNAL_ERR_CODE_VI_MAP: {missing}")
        short_msgs = sorted(
            c for c in codes if len(str(INTERNAL_ERR_CODE_VI_MAP.get(c) or "").strip()) < 8
        )
        self.assertEqual(short_msgs, [], f"Error translations too short (<8 chars): {short_msgs}")

    def test_sanitize_user_facing_error_strips_raw_http_and_service_unavailable(self):
        pydantic_err = "HTTP_422:[{'type': 'missing', 'loc': ['body', 'title'], 'msg': 'Field required'}]"
        cleaned_422 = sanitize_user_facing_error(pydantic_err)
        self.assertNotIn("HTTP_422", cleaned_422)
        self.assertIn("title", cleaned_422)

        cleaned_500 = sanitize_user_facing_error("HTTP_500:Internal Server Error")
        self.assertNotIn("HTTP_500", cleaned_500)
        self.assertNotIn("Internal Server Error", cleaned_500)

        cleaned_unavail = sanitize_user_facing_error("SERVICE_UNAVAILABLE:All connection attempts failed")
        self.assertNotIn("SERVICE_UNAVAILABLE", cleaned_unavail)
        self.assertNotIn("connection attempts", cleaned_unavail.lower())

        cleaned_vn_detail = sanitize_user_facing_error("HTTP_400:Mã voucher đã hết hạn sử dụng")
        self.assertEqual(cleaned_vn_detail, "Mã voucher đã hết hạn sử dụng")

    def test_format_orchestrator_exception_reply_never_leaks_raw_exc(self):
        secret_exc = RuntimeError("503 UNAVAILABLE. {'error': {'code': 503, 'message': 'Model overloaded'}}")
        msg_503, is_429 = format_orchestrator_exception_reply(secret_exc)
        self.assertFalse(is_429)
        self.assertNotIn("{'error'", msg_503)
        self.assertNotIn("overloaded", msg_503.lower())

        weird_exc = ValueError("INTERNAL_KEY_DEBUG_XYZ=999")
        msg_weird, is_429_w = format_orchestrator_exception_reply(weird_exc)
        self.assertFalse(is_429_w)
        self.assertNotIn("INTERNAL_KEY_DEBUG_XYZ", msg_weird)

        q_exc = RuntimeError("429 RESOURCE_EXHAUSTED quota")
        msg_429, is_429_q = format_orchestrator_exception_reply(q_exc)
        self.assertTrue(is_429_q)
        self.assertIn("Gemini", msg_429)


if __name__ == "__main__":
    unittest.main()
