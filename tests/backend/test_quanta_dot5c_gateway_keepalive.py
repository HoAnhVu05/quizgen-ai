# -*- coding: utf-8 -*-
"""
[DOT5C-GW-KEEPALIVE] Tái hiện lỗi HTTP 503 do `api-gateway` giữ keep-alive 30s
trong khi Uvicorn microservice đóng socket rảnh sau 5s -> `RemoteProtocolError` -> 503.
Khóa hợp đồng:
  1. `keepalive_expiry <= 4.0` trong `api-gateway/src/main.py`.
  2. `proxy_request` retry đúng 1 lần cho GET/HEAD khi gặp `RemoteProtocolError`/`ConnectError`.
  3. `proxy_request` KHÔNG retry cho POST (tránh nhân đôi thao tác ghi).
"""

from __future__ import annotations

import importlib.util
import re
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from fastapi import HTTPException

REPO_ROOT = Path(__file__).resolve().parents[2]
GW_DIR = REPO_ROOT / "api-gateway"
GW_MAIN_PATH = GW_DIR / "src" / "main.py"


def _load_gw_main():
    """Load api-gateway/src/main.py inside an isolated package namespace so it never collides with another service's `src`."""
    import types

    mod_name = "api_gateway_pkg_dot5c.main"
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    prev_path = list(sys.path)
    sys.path.insert(0, str(GW_DIR))
    try:
        pkg_mod = types.ModuleType("api_gateway_pkg_dot5c")
        pkg_mod.__path__ = [str(GW_DIR / "src")]
        pkg_mod.__package__ = "api_gateway_pkg_dot5c"
        sys.modules["api_gateway_pkg_dot5c"] = pkg_mod
        cfg_spec = importlib.util.spec_from_file_location("api_gateway_pkg_dot5c.config", str(GW_DIR / "src" / "config.py"))
        cfg_mod = importlib.util.module_from_spec(cfg_spec)
        assert cfg_spec and cfg_spec.loader
        sys.modules["api_gateway_pkg_dot5c.config"] = cfg_mod
        cfg_spec.loader.exec_module(cfg_mod)
        main_spec = importlib.util.spec_from_file_location(mod_name, str(GW_MAIN_PATH))
        main_mod = importlib.util.module_from_spec(main_spec)
        assert main_spec and main_spec.loader
        sys.modules[mod_name] = main_mod
        main_spec.loader.exec_module(main_mod)
        return main_mod
    finally:
        sys.path[:] = prev_path


def _make_fake_request(method: str, path: str):
    async def _body():
        return b"{}" if method != "GET" else b""

    return SimpleNamespace(
        method=method,
        headers={},
        url=SimpleNamespace(query="", scheme="http", path=path),
        body=_body,
        stream=lambda: None,
        cookies={},
        state=SimpleNamespace(),
    )


class TestGatewayKeepAliveRetry(unittest.IsolatedAsyncioTestCase):
    def test_keepalive_expiry_is_under_uvicorn_keepalive(self) -> None:
        src = GW_MAIN_PATH.read_text(encoding="utf-8")
        m = re.search(r"keepalive_expiry\s*=\s*([0-9]+(?:\.[0-9]+)?)", src)
        self.assertIsNotNone(m, "keepalive_expiry not found in api-gateway/src/main.py")
        val = float(m.group(1))
        repo_root = GW_MAIN_PATH.parents[2]
        dockerfiles = [repo_root / "api-gateway" / "Dockerfile"] + sorted((repo_root / "services").glob("*/Dockerfile"))
        uvicorn_keepalives = []
        for df in dockerfiles:
            df_txt = df.read_text(encoding="utf-8")
            km = re.search(r'--timeout-keep-alive(?:["\s,]+)([0-9]+)', df_txt)
            self.assertIsNotNone(km, f"--timeout-keep-alive missing in {df}")
            uvicorn_keepalives.append(float(km.group(1)))
        min_uvicorn_ka = min(uvicorn_keepalives)
        self.assertLess(val, min_uvicorn_ka, f"keepalive_expiry={val}s must be < min Uvicorn keep-alive {min_uvicorn_ka}s")

    async def test_get_retries_once_on_remote_protocol_error(self) -> None:
        gw = _load_gw_main()
        calls = {"n": 0}

        class _FakeClient:
            def build_request(self, method, url, headers, content, timeout):
                return httpx.Request(method, url, headers=headers, content=content)

            async def send(self, req):
                calls["n"] += 1
                if calls["n"] == 1:
                    raise httpx.RemoteProtocolError("Server disconnected without sending a response.")
                return httpx.Response(200, content=b'{"ok":true}', headers={"content-type": "application/json"})

        async def _noop_jwt(_req, _hdrs):
            return None

        with patch.object(gw, "get_shared_proxy_client", return_value=_FakeClient()), patch.object(gw, "verify_and_inject_jwt_async", _noop_jwt):
            res = await gw.proxy_request("http://auth-service:8001", "/me", _make_fake_request("GET", "/me"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(calls["n"], 2)

    async def test_post_does_not_retry_on_remote_protocol_error(self) -> None:
        gw = _load_gw_main()
        calls = {"n": 0}

        class _FakeClient:
            def build_request(self, method, url, headers, content, timeout):
                return httpx.Request(method, url, headers=headers, content=content)

            async def send(self, req):
                calls["n"] += 1
                raise httpx.RemoteProtocolError("Server disconnected without sending a response.")

        async def _noop_jwt(_req, _hdrs):
            return None

        with patch.object(gw, "get_shared_proxy_client", return_value=_FakeClient()), patch.object(gw, "verify_and_inject_jwt_async", _noop_jwt):
            with self.assertRaises(HTTPException) as ctx:
                await gw.proxy_request("http://payment-service:8007", "/orders", _make_fake_request("POST", "/orders"))
        self.assertEqual(ctx.exception.status_code, 503)
        self.assertEqual(calls["n"], 1)


if __name__ == "__main__":
    unittest.main()
