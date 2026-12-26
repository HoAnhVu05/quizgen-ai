# -*- coding: utf-8 -*-
"""
Đợt 5C — Core helpers cho Playwright Capability Runner:
  - A1 VerificationLedger: bắt buộc ghi `via="pipeline:*"` và `domReadOnly` cho cổng strict.
  - Đã LOẠI BỎ hoàn toàn try_observe / try_click / try_fill / try_select / try_checkbox đi vòng.
  - Re-export DomSweeper và cleanup cô lập (`__CAP_PW_%`, `@cap-pw.local`).
  - Fake media stream args để test voice & Huddle thật trên headless Chromium.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from quanta_dom_sweeper import DomSweeper, UI_MAP_PATH  # noqa: F401
from quanta_dot5b_seed import (  # noqa: F401
    PEER_LEC_EMAIL,
    PREFIX,
    cleanup_all_isolated_data,
    pg_exec,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PEER_EMAIL = PEER_LEC_EMAIL
TESTID_SEL_RE = re.compile(r'data-testid="([^"]+)"')


def run_coro_sync(coro: Any) -> Any:
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def pg_cleanup_and_verify() -> bool:
    """Dọn sạch toàn bộ bản ghi test `__CAP_PW_%` và user giả `@cap-pw.local`, kiểm COUNT(*) == 0."""
    from quanta_dot6_seed import cleanup_dot6_isolated_data

    ok5 = cleanup_all_isolated_data()
    ok6 = cleanup_dot6_isolated_data()
    return bool(ok5 and ok6)


def wait_for_network_quiet(page: Any, ms: int = 950) -> None:
    """Chờ ngắn trước khi reload để tránh cắt ngang request `/api/v1/ai/token-quota` đang bay qua Vite proxy."""
    try:
        page.wait_for_load_state("networkidle", timeout=3500)
    except Exception:
        pass
    if ms > 0:
        page.wait_for_timeout(ms)


def launch_browser_with_fake_media(playwright: Any, _base_url: str) -> Tuple[Any, Any, Any]:
    browser = playwright.chromium.launch(
        headless=True,
        args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--disable-gpu"],
    )
    context = browser.new_context(viewport={"width": 1440, "height": 900}, permissions=["microphone", "clipboard-read", "clipboard-write"], accept_downloads=True)
    page = context.new_page()
    page.add_init_script(
        "window.__capPrintStubbed = true; window.__capPrintCalls = 0; window.print = () => { window.__capPrintCalls = (window.__capPrintCalls || 0) + 1; };"
    )
    return browser, context, page


def login_lecturer(page: Any, base_url: str, email: str, password: str) -> Dict[str, str]:
    page.goto(base_url, wait_until="domcontentloaded", timeout=30000)
    page.wait_for_selector("#login-email", timeout=25000)
    page.fill("#login-email", email)
    page.fill("#login-password", password)
    page.click('[data-testid="login-submit-btn"]')
    page.wait_for_selector('[data-testid="nav-qgroup-btn"]', timeout=25000)
    info = page.evaluate(
        """() => {
            try {
                const rawUser = sessionStorage.getItem('quizgen_user') || localStorage.getItem('quizgen_user') || localStorage.getItem('quizgen_current_user') || '{}';
                const u = JSON.parse(rawUser);
                const tok = sessionStorage.getItem('quizgen_token') || sessionStorage.getItem('quizgen_auth_token') || localStorage.getItem('quizgen_auth_token') || localStorage.getItem('quizgen_token') || '';
                return {
                    userId: String(u.id || ''),
                    userEmail: String(u.email || ''),
                    userRole: String(u.role || 'lecturer'),
                    fullName: String(u.fullName || 'Giảng viên E2E'),
                    authToken: String(tok || ''),
                };
            } catch { return { userId: '', userEmail: '', userRole: 'lecturer', fullName: 'Giảng viên E2E', authToken: '' }; }
        }"""
    )
    return {
        "userId": info.get("userId") or "usr-cap-e2e",
        "userEmail": info.get("userEmail") or email,
        "userRole": (info.get("userRole") or "lecturer").lower(),
        "fullName": info.get("fullName") or "Giảng viên E2E",
        "authToken": info.get("authToken") or "",
    }


def close_doc_preview_if_open(page: Any) -> None:
    """Đóng sạch hộp thoại xem trước tài liệu / modal preview nếu đang mở để không chặn click điều hướng."""
    try:
        for tid in (
            "docpreview-pdf-close-btn", "docpreview-image-close-btn", "docpreview-office-close-btn",
            "docpreview-quicklook-close-btn", "docpreview-excel-close-btn",
            "aigen-history-preview-close-x-btn", "aigen-history-preview-close-btn",
            "qgroup-confirm-cancel-btn", "qgroup-details-close-btn", "qgroup-settings-close-btn",
        ):
            loc = page.locator(f'[data-testid="{tid}"]')
            if loc.count() > 0 and loc.first.is_visible():
                loc.first.click(timeout=2000)
                page.wait_for_timeout(150)
        page.evaluate("() => window.dispatchEvent(new CustomEvent('quanta:close-global-modals', { detail: { targetScreen: '' } }))")
    except Exception:
        pass


def nav_screen_via_ui(page: Any, screen: str) -> None:
    close_doc_preview_if_open(page)
    btn = {
        "dashboard": "nav-dashboard-btn", "upload": "nav-upload-btn",
        "generate": "nav-generate-btn", "bank": "nav-bank-btn",
        "forum": "nav-forum-btn", "qgroup": "nav-qgroup-btn",
        "support": "topheader-support-btn",
    }.get(screen)
    if btn:
        page.click(f'[data-testid="{btn}"]')
        page.wait_for_timeout(450)


def read_visible_testids(page: Any) -> List[str]:
    return page.evaluate(
        """() => {
            const out = new Set();
            document.querySelectorAll('[data-testid]').forEach((el) => {
                const r = el.getBoundingClientRect();
                if (r.width > 0 && r.height > 0) out.add(el.getAttribute('data-testid'));
            });
            return Array.from(out);
        }"""
    )


def is_visible_tid(page: Any, tid: str) -> bool:
    return bool(page.evaluate(
        """(tid) => {
            const el = document.querySelector(`[data-testid="${tid}"]`);
            if (!el) return false;
            const st = window.getComputedStyle(el);
            if (st.display === 'none' || st.visibility === 'hidden') return false;
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0;
        }""",
        tid,
    ))


class VerificationLedger:
    """A1 (Đợt 5C): ghi nhận nguồn `via` (bắt buộc `pipeline:*`) và cờ `domReadOnly`."""

    def __init__(self) -> None:
        self.elements: Dict[str, Dict[str, Any]] = {}

    def record(
        self,
        test_id: str,
        action: str,
        observed: str,
        status: str = "PASS",
        suite: str = "",
        *,
        via: str = "",
        dom_readonly: bool = False,
    ) -> None:
        if not test_id:
            return
        prev = self.elements.get(test_id)
        if prev and prev.get("status") == "PASS" and status != "PASS":
            return
        # Ưu tiên giữ action tương tác thật nếu trước đó đã pass bằng click/type/set_value/select_item/set_input_files
        if prev and prev.get("status") == "PASS" and action == "wait_for" and prev.get("action") != "wait_for":
            return
        self.elements[test_id] = {
            "status": status,
            "action": action,
            "observed": str(observed)[:240],
            "suite": suite,
            "via": via,
            "domReadOnly": bool(dom_readonly),
        }

    def record_from_pipeline(self, fixture: Dict[str, Any], pipe: Dict[str, Any]) -> None:
        if not (pipe.get("planOk") and pipe.get("allFeOk")):
            return
        for fr in pipe.get("feResults") or []:
            res = fr.get("res") or {}
            if not res.get("ok"):
                continue
            cid = str(fr.get("commandId") or "ui.interact")
            act = str(fr.get("actionType") or cid)
            via_str = f"pipeline:{cid}"
            if fr.get("targetName"):
                self.record(str(fr["targetName"]), act, f"pipeline:{res.get('status', 'ok')}", "PASS", fixture["id"], via=via_str)
            for m in TESTID_SEL_RE.findall(str((res.get("data") or {}).get("selector") or "")):
                self.record(m, act, f"wait_for:{res.get('status', 'ready')}", "PASS", fixture["id"], via=via_str)
        for st in fixture.get("steps") or []:
            act = str((st.get("args") or {}).get("actionType") or "wait_for")
            for m in TESTID_SEL_RE.findall(str((st.get("args") or {}).get("selector") or "")):
                self.record(m, act, "pipeline:ready", "PASS", fixture["id"], via="pipeline:ui.interact")


def run_plan_through_real_pipeline(executor: Any, page: Any, fixture: Dict[str, Any], user_ctx: Dict[str, Any]) -> Dict[str, Any]:
    start_screen = fixture["startScreen"]
    nav_screen_via_ui(page, start_screen)
    visible_ids = read_visible_testids(page)
    snapshot = {
        "userId": user_ctx["userId"], "userEmail": user_ctx["userEmail"],
        "userRole": user_ctx["userRole"], "currentScreen": start_screen,
        "visibleTestIds": visible_ids,
        "featureFlags": {"forum_enabled": True, "qgroup_enabled": True, "payments_enabled": True, "qti_export_enabled": True},
    }
    be_ctx = {**user_ctx, "currentScreen": start_screen, "visibleTestIds": visible_ids, "uiSnapshot": {"global": snapshot}}
    be_res = run_coro_sync(executor.execute_plan(
        steps=fixture["steps"], snapshot=snapshot, context=be_ctx,
        user_message=f"[CAPABILITY_RUNNER] {fixture['id']}",
        enforce_preconditions=True, allow_disambiguation=False,
    ))
    emitted = list(be_res.v3Commands or [])
    emitted_ids = [str(c.get("commandId") or c.get("command") or "") for c in emitted]
    if not be_res.ok:
        return {"planOk": False, "beStatus": be_res.status, "beErrorCode": be_res.errorCode, "beErrorMessage": be_res.errorMessage, "emittedCommandIds": emitted_ids, "feResults": [], "allFeOk": False}
    fe_results = page.evaluate(
        """async (cmds) => {
            const { registerDefaultQuantaCommands, runCommand } = await import('/src/services/quantaCommandRegistry.ts');
            registerDefaultQuantaCommands();
            const out = [];
            for (const c of cmds) {
                const cid = c.commandId || c.command;
                const params = { ...(c.params || {}), skipVisual: true };
                const res = await runCommand(cid, params);
                out.push({ commandId: cid, actionType: params.actionType || null, targetName: params.elementId || params.targetName || null, res });
                if (!res || !res.ok) break;
            }
            return out;
        }""",
        emitted,
    )
    all_fe_ok = len(fe_results) == len(emitted) and all(bool((r.get("res") or {}).get("ok")) for r in fe_results)
    return {"planOk": True, "beStatus": be_res.status, "beErrorCode": "", "beErrorMessage": "", "emittedCommandIds": emitted_ids, "feResults": fe_results, "allFeOk": all_fe_ok}
