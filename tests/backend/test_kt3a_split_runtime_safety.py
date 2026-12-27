# -*- coding: utf-8 -*-
"""KT-3A split runtime safety guards: _main().<attr> AST check & proxy_sse_request stream test."""

from __future__ import annotations

import ast
import importlib
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from starlette.requests import Request

REPO_ROOT = Path(__file__).resolve().parents[2]


def _collect_main_symbols(main_py: Path) -> set[str]:
    tree = ast.parse(main_py.read_text(encoding="utf-8"), filename=str(main_py))
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                for sub in ast.walk(target):
                    if isinstance(sub, ast.Name):
                        names.add(sub.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, (ast.Try, ast.If)):
            for sub in ast.walk(node):
                if isinstance(sub, (ast.Import, ast.ImportFrom)):
                    for alias in sub.names:
                        names.add(alias.asname or alias.name.split(".")[0])
                elif isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store):
                    names.add(sub.id)
                elif isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    names.add(sub.name)
    return names


class _FakeStreamResponse:
    def __init__(self, chunk: bytes) -> None:
        self.status_code = 200
        self.headers = {"content-type": "text/event-stream"}
        self._chunk = chunk

    async def aiter_bytes(self):
        yield self._chunk

    async def aclose(self) -> None:
        return None


class _FakeAsyncClient:
    def __init__(self, captured: dict, chunk: bytes) -> None:
        self._captured = captured
        self._chunk = chunk

    def build_request(self, method: str, url, headers: dict, content: bytes):
        self._captured.update({"method": method, "url": str(url), "headers": dict(headers), "content": content})
        return self._captured

    async def send(self, req, stream: bool = False):
        self._captured["stream"] = stream
        return _FakeStreamResponse(self._chunk)

    async def aclose(self) -> None:
        self._captured["closed"] = True


class TestKt3aSplitRuntimeSafety(unittest.IsolatedAsyncioTestCase):
    def test_all_main_attr_references_exist_on_service_main(self) -> None:
        roots = [REPO_ROOT / "api-gateway" / "src"] + sorted((REPO_ROOT / "services").glob("*/src"))
        missing: list[tuple[str, int, str]] = []
        checked = 0
        for sroot in roots:
            main_py = sroot / "main.py"
            if not main_py.is_file():
                continue
            main_symbols = _collect_main_symbols(main_py)
            for pyf in sorted(sroot.rglob("*.py")):
                if "__pycache__" in pyf.parts or "worker_kit" in pyf.parts or pyf == main_py:
                    continue
                tree = ast.parse(pyf.read_text(encoding="utf-8"), filename=str(pyf))
                for node in ast.walk(tree):
                    if (
                        isinstance(node, ast.Attribute)
                        and isinstance(node.value, ast.Call)
                        and isinstance(node.value.func, ast.Name)
                        and node.value.func.id == "_main"
                    ):
                        checked += 1
                        if node.attr not in main_symbols:
                            missing.append((pyf.relative_to(REPO_ROOT).as_posix(), node.lineno, node.attr))
        self.assertGreater(checked, 0)
        self.assertEqual(missing, [], f"Missing _main().<attr>: {missing}")

    async def test_proxy_sse_request_streams_without_attribute_error(self) -> None:
        gw_root = str(REPO_ROOT / "api-gateway")
        orig_path = list(sys.path)
        orig_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        try:
            for k in list(orig_src):
                sys.modules.pop(k, None)
            sys.path.insert(0, gw_root)
            gw_main = importlib.import_module("src.main")
            proxy_routes = importlib.import_module("src.routers.proxy_routes")
            expected_chunk = b'data: {"ok": true}\n\n'
            captured: dict = {}

            async def _noop_jwt(_req, _headers):
                return None

            async def _receive():
                return {"type": "http.request", "body": b'{"message":"ping"}', "more_body": False}

            req = Request({"type": "http", "http_version": "1.1", "method": "POST", "scheme": "http",
                           "path": "/api/v1/ai/chat/stream", "raw_path": b"/api/v1/ai/chat/stream", "query_string": b"",
                           "headers": [(b"connection", b"keep-alive"), (b"host", b"localhost:8000"), (b"content-type", b"application/json")],
                           "server": ("localhost", 8000)}, receive=_receive)
            with patch.object(gw_main, "verify_and_inject_jwt_async", new=_noop_jwt), patch.object(
                proxy_routes.httpx, "AsyncClient", side_effect=lambda **_kw: _FakeAsyncClient(captured, expected_chunk)
            ):
                resp = await proxy_routes.proxy_sse_request("http://ai-service:8004", "/chat/stream", req, is_sse=True)
                chunks = [chunk async for chunk in resp.body_iterator]
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.media_type, "text/event-stream")
            self.assertEqual(resp.headers.get("cache-control"), "no-cache")
            self.assertEqual(b"".join(chunks), expected_chunk)
            self.assertTrue(captured.get("stream"))
            fwd = {k.lower() for k in captured["headers"]}
            self.assertNotIn("connection", fwd)
            self.assertNotIn("host", fwd)
        finally:
            for k in [m for m in list(sys.modules) if m == "src" or m.startswith("src.")]:
                sys.modules.pop(k, None)
            sys.modules.update(orig_src)
            sys.path[:] = orig_path
