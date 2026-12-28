# -*- coding: utf-8 -*-
"""Shared Playwright E2E harness for QuizGen AI smoke tests.

Serves built ``dist/`` via an ephemeral ``vite preview`` server on ``127.0.0.1:4173``
unless ``E2E_BASE_URL`` is provided, and mocks ``**/api/v1/**`` via ``page.route``.
Never touches ports 3000 or 8000-8008.
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from playwright.sync_api import Page, Route

REPO_ROOT = Path(__file__).resolve().parents[2]
DIST_DIR = REPO_ROOT / "dist"
DEFAULT_PORT = 4173
DEFAULT_BASE_URL = f"http://127.0.0.1:{DEFAULT_PORT}"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def make_fake_jwt(email: str, role: str, user_id: str) -> str:
    """Build a valid-format 3-segment JWT string (not mock-jwt-*)."""
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}).encode("utf-8"))
    now = int(time.time())
    payload = _b64url(
        json.dumps(
            {
                "sub": email,
                "email": email,
                "role": role,
                "id": user_id,
                "user_id": user_id,
                "iat": now,
                "exp": now + 86400,
                "sid": f"e2e-sid-{role}",
            }
        ).encode("utf-8")
    )
    sig = _b64url(b"e2e-signature-placeholder-only")
    return f"{header}.{payload}.{sig}"


class E2EServer:
    """Context manager managing an ephemeral Vite preview server on port 4173."""

    def __init__(self) -> None:
        self.external_url = os.getenv("E2E_BASE_URL", "").strip().rstrip("/")
        self.base_url = self.external_url or DEFAULT_BASE_URL
        self._proc: Optional[subprocess.Popen[Any]] = None

    def start(self) -> str:
        if self.external_url:
            return self.base_url
        if not (DIST_DIR / "index.html").is_file():
            raise RuntimeError("Missing dist/index.html — run 'npm run build' before E2E tests.")
        cmd = f'cmd /c "npx vite preview --host 127.0.0.1 --port {DEFAULT_PORT} --strictPort"'
        self._proc = subprocess.Popen(
            cmd,
            cwd=str(REPO_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.time() + 25.0
        while time.time() < deadline:
            if self._proc.poll() is not None:
                raise RuntimeError(f"vite preview exited early with code {self._proc.returncode}")
            try:
                with urllib.request.urlopen(self.base_url, timeout=1.0) as resp:
                    if resp.status == 200:
                        return self.base_url
            except Exception:
                time.sleep(0.25)
        self.stop()
        raise RuntimeError(f"Timed out waiting for vite preview at {self.base_url}")

    def stop(self) -> None:
        if self._proc is None:
            return
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(self._proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        except Exception:
            self._proc.kill()
        try:
            self._proc.wait(timeout=5)
        except Exception:
            pass
        self._proc = None


def attach_error_collectors(page: Page) -> Tuple[List[str], List[str]]:
    console_errors: List[str] = []
    page_errors: List[str] = []

    def _on_console(msg: Any) -> None:
        if msg.type == "error":
            text = str(msg.text or "")
            console_errors.append(text)

    page.on("console", _on_console)
    page.on("pageerror", lambda err: page_errors.append(str(err)))
    return console_errors, page_errors


def stub_realtime_websocket(page: Page) -> None:
    """Stub /ws/events WebSocket so headless tests avoid noisy reconnect errors."""
    page.add_init_script(
        """
        (() => {
          const OrigWS = window.WebSocket;
          window.WebSocket = function(url, protocols) {
            if (typeof url === 'string' && url.includes('/ws/')) {
              const fake = {
                readyState: 3,
                OPEN: 1,
                CONNECTING: 0,
                CLOSING: 2,
                CLOSED: 3,
                send() {},
                close() {},
                addEventListener() {},
                removeEventListener() {},
                onopen: null,
                onmessage: null,
                onerror: null,
                onclose: null,
              };
              return fake;
            }
            return protocols ? new OrigWS(url, protocols) : new OrigWS(url);
          };
          window.WebSocket.OPEN = 1;
          window.WebSocket.CONNECTING = 0;
          window.WebSocket.CLOSING = 2;
          window.WebSocket.CLOSED = 3;
        })();
        """
    )


def inject_session(page: Page, user: Dict[str, Any], token: str) -> None:
    now_ms = int(time.time() * 1000)
    payload = json.dumps(user, ensure_ascii=False)
    page.add_init_script(
        f"""
        sessionStorage.setItem('quizgen_user', {json.dumps(payload)});
        sessionStorage.setItem('quizgen_token', {json.dumps(token)});
        sessionStorage.setItem('quizgen_auth_token', {json.dumps(token)});
        sessionStorage.setItem('quizgen_last_active', '{now_ms}');
        """
    )


def fulfill_json(route: Route, body: Any, status: int = 200) -> None:
    route.fulfill(
        status=status,
        content_type="application/json; charset=utf-8",
        body=json.dumps(body, ensure_ascii=False),
    )


def route_dist_origin(page: Page, origin: str) -> None:
    """Serve local dist/ assets under a simulated production HTTPS origin."""
    clean_origin = origin.rstrip("/")

    def _serve(route: Route) -> None:
        parsed = urlparse(route.request.url)
        if parsed.path.startswith("/api/v1/"):
            route.fallback()
            return
        rel = parsed.path.lstrip("/") or "index.html"
        target = (DIST_DIR / rel).resolve()
        if not str(target).startswith(str(DIST_DIR.resolve())) or not target.is_file():
            target = DIST_DIR / "index.html"
        mime, _ = mimetypes.guess_type(str(target))
        route.fulfill(
            status=200,
            content_type=mime or "application/octet-stream",
            body=target.read_bytes(),
        )

    page.route(f"{clean_origin}/**", _serve)


def install_api_mocks(
    page: Page,
    user: Optional[Dict[str, Any]] = None,
    custom_handler: Optional[Callable[[Route, str, str], bool]] = None,
) -> None:
    """Intercept all **/api/v1/** requests with deterministic JSON fixtures."""

    def _handler(route: Route) -> None:
        url = route.request.url
        parsed = urlparse(url)
        path = parsed.path
        query = parsed.query
        if custom_handler and custom_handler(route, path, query):
            return
        if path.endswith("/auth/me") and user:
            fulfill_json(route, user)
            return
        if "/admin/system-config/public" in path:
            fulfill_json(route, {"maintenance_mode": False, "feature_flags": {"forum_enabled": True, "qgroup_enabled": True}})
            return
        if "/admin/themes/active" in path or "/admin/branding/public" in path:
            fulfill_json(route, {"status": "ok", "themeId": "default"})
            return
        if "/payment/subscription/my" in path:
            fulfill_json(route, {"plan_code": "PRO_MONTH", "effective_plan_code": "PRO_MONTH", "status": "active"})
            return
        if "/ai/token-quota" in path:
            fulfill_json(route, {"effectiveUsed": 1200, "effectiveLimit": 100000, "remainingTokens": 98800, "usagePercent": 1.2, "isOverQuota": False})
            return
        if path.endswith("/documents/documents") or path.endswith("/documents"):
            fulfill_json(route, [])
            return
        if "/notifications" in path:
            fulfill_json(route, {"items": [], "unreadCount": 0})
            return
        fulfill_json(route, [])

    page.route("**/api/v1/**", _handler)


DEFAULT_ADMIN_CHARTS_PAYLOAD: Dict[str, Any] = {
    "status": "success",
    "range": "7d",
    "department": "all",
    "departmentsList": ["CNTT"],
    "dailySeries": [],
    "funnel": [],
    "heatmap": {
        "timezone": "Asia/Ho_Chi_Minh (UTC+7)",
        "days": ["T2", "T3", "T4", "T5", "T6", "T7", "CN"],
        "matrix": [[0] * 24 for _ in range(7)],
        "totalCount": 0,
        "peakDay": "T2",
        "peakHour": 9,
        "peakActivityCount": 0,
        "monthly": {
            "year": 2026, "month": 12, "daysInMonth": 31, "firstWeekday": 1,
            "days": [], "totalCount": 0, "peakDateLabel": "01/12/2026", "peakCount": 0,
        },
        "yearly": {
            "year": 2026, "availableYears": [2026], "months": [],
            "totalCount": 0, "peakDateLabel": "12/2026", "peakCount": 0,
        },
    },
    "topUsers": [], "topTextbooks": [], "departmentBreakdown": [],
    "planBreakdown": {}, "planConcentrations": [], "bloomCounts": {}, "questionTypes": {},
    "interactionSummary": {
        "totalDocuments": 0, "totalPages": 0, "totalChunks": 0, "totalVectors": 0,
        "avgRagLatencyMs": 0, "totalAiJobs": 0, "llmTokens": 0, "totalTokens": 0,
        "ragTokensUsed": 0, "totalCopilotMsgs": 0, "totalQuestions": 0, "totalExams": 0,
        "totalVariants": 0, "completedOrders": 0, "pendingOrders": 0, "totalRevenueVnd": 0,
        "totalTickets": 0, "openTickets": 0, "avgCsatStars": 0,
    },
}
