# -*- coding: utf-8 -*-
"""
Quanta v3.1 — Tier 1 Deterministic 0-Token E2E & Full UI Sweep (`test_quanta_v31_tier1_sweep.py`):
- Cắt hoàn toàn gọi Gemini API (dùng `X-Quanta-Sim-LLM: 1` + `_simPlan` JSON tiêm thẳng vào cổ Orchestrator).
- Phần 1 (Plan -> Executor -> Gateway -> Microservices -> React FE -> DB): kiểm tra toàn bộ các Command cốt lõi (Hướng D, Hướng B, Confirm Modal, Replay Draft Guard, DB Preferences qua F5).
- Phần 2 (Full UI Map Crawler): tự động đi qua toàn bộ các màn hình, tab, modal Giảng viên từ `src/config/quantaUIAddressMap.json`, kiểm tra từng nút & ô nhập liệu thực tế trên DOM (`0` console error, `0` page error, `0` HTTP 5xx).
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from playwright.sync_api import Page, sync_playwright

REPO_ROOT = Path(__file__).resolve().parents[1]
UI_MAP_PATH = REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json"
REPORT_PATH = REPO_ROOT / "test_outputs" / "quanta_v31_tier1_sweep.json"

FRONTEND_URL = os.getenv("QUIZGEN_FRONTEND_URL", "http://localhost:3000").rstrip("/")
DEMO_USER = os.getenv("QUIZGEN_BENCH_USER", "lecturer@vnu.edu.vn")
DEMO_PASS = os.getenv("QUIZGEN_BENCH_PASS", "academic123")


def _load_ui_map() -> Tuple[Dict[str, Any], Dict[str, Any]]:
    raw = json.loads(UI_MAP_PATH.read_text(encoding="utf-8"))
    return raw.get("zones") or {}, raw.get("elements") or {}


def _wait_copilot_idle(page: Page, timeout_ms: int = 35000) -> str:
    page.wait_for_function(
        """() => {
            const ta = document.querySelector('[data-testid="copilot-input-textarea"]');
            if (!ta || ta.disabled) return false;
            if (document.querySelector('[data-testid="copilot-input-stop-btn"]')) return false;
            return true;
        }""",
        timeout=timeout_ms,
    )
    page.wait_for_timeout(350)
    bubbles = page.locator(".rounded-tl-none")
    return bubbles.last.inner_text() if bubbles.count() > 0 else ""


def _set_visual_mode(page: Page, enabled: bool) -> None:
    _ensure_copilot_open(page)
    btn = page.locator('[data-testid="copilot-header-visual-mode-btn"]').first
    btn.wait_for(state="visible", timeout=10000)
    is_active = page.evaluate("() => localStorage.getItem('quanta_visual_mode') !== 'false'")
    if bool(is_active) != enabled:
        btn.click()
        page.wait_for_timeout(250)


def _ensure_copilot_open(page: Page) -> None:
    ta = page.locator('[data-testid="copilot-input-textarea"]').first
    if ta.count() > 0 and ta.is_visible():
        return
    fab = page.locator('[data-testid="copilot-fab-open-btn"]').first
    if fab.count() > 0 and fab.is_visible():
        fab.click()
        ta.wait_for(state="visible", timeout=10000)


def _send_sim_turn(
    page: Page,
    sim_state: Dict[str, Any],
    prompt: str,
    sim_plan: Optional[Dict[str, Any]] = None,
) -> str:
    _ensure_copilot_open(page)
    sim_state["next_plan"] = sim_plan
    ta = page.locator('[data-testid="copilot-input-textarea"]').first
    ta.fill(prompt)
    send_btn = page.locator('[data-testid="copilot-input-send-btn"]').first
    if send_btn.count() > 0 and send_btn.is_visible() and send_btn.is_enabled():
        send_btn.click()
    else:
        ta.press("Enter")
    page.wait_for_timeout(350)
    reply = _wait_copilot_idle(page)
    sim_state["next_plan"] = None
    return reply


def _close_any_modal(page: Page, close_ids: List[str]) -> None:
    expanded: List[str] = []
    for raw_cid in close_ids:
        for part in str(raw_cid or "").split(","):
            p = part.strip()
            if p:
                expanded.append(p)
    for cid in expanded:
        loc = page.locator(f'[data-testid="{cid}"]').first
        if loc.count() > 0 and loc.is_visible():
            try:
                loc.click(timeout=2000)
                page.wait_for_timeout(220)
                return
            except Exception:
                pass
    try:
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
    except Exception:
        pass


def _probe_zone_elements(
    page: Page,
    zone_id: str,
    elements: Dict[str, Any],
    verified_elements: Set[str],
    tested_inputs: Set[str],
    broken_elements: List[str],
) -> int:
    zone_els = [
        (eid, meta)
        for eid, meta in elements.items()
        if isinstance(meta, dict) and meta.get("zone") == zone_id
    ]
    visible_count = 0
    for eid, meta in zone_els:
        loc = page.locator(f'[data-testid="{eid}"]').first
        if loc.count() == 0:
            continue
        try:
            if not loc.is_visible():
                continue
            box = loc.bounding_box()
            if not box or box["width"] <= 0 or box["height"] <= 0:
                broken_elements.append(f"{zone_id}/{eid}: zero bounding box")
                continue
            visible_count += 1
            verified_elements.add(eid)

            el_type = str(meta.get("type") or "")
            if el_type in ("input", "textarea") and eid not in tested_inputs:
                dom_info = page.evaluate(
                    """(id) => {
                        const el = document.querySelector('[data-testid="' + id + '"]');
                        if (!el) return null;
                        return {
                            tag: String(el.tagName || '').toUpperCase(),
                            readOnly: Boolean(el.readOnly),
                            type: String(el.type || 'text').toLowerCase(),
                        };
                    }""",
                    eid,
                )
                if not dom_info:
                    continue
                tag = dom_info["tag"]
                if tag not in ("INPUT", "TEXTAREA"):
                    broken_elements.append(f"{zone_id}/{eid}: UI map type='{el_type}' but DOM tag is <{tag.lower()}>")
                    continue
                if not loc.is_disabled() and not dom_info["readOnly"] and dom_info["type"] not in ("file", "checkbox", "radio", "range", "color"):
                    orig = loc.input_value()
                    test_val = "45" if dom_info["type"] == "number" else "tier1-check"
                    loc.fill(test_val)
                    val_after = loc.input_value()
                    if val_after.lower() != test_val.lower():
                        broken_elements.append(f"{zone_id}/{eid}: controlled input ignored fill (got '{val_after}')")
                    loc.fill(orig)
                    tested_inputs.add(eid)
        except Exception as exc:
            broken_elements.append(f"{zone_id}/{eid}: {str(exc)[:100]}")
    return visible_count


def _safe_click_buttons(
    page: Page,
    button_ids: List[str],
    clicked_buttons: Set[str],
    broken_elements: List[str],
    zone_id: str,
    wait_ms: int = 160,
) -> None:
    for bid in button_ids:
        loc = page.locator(f'[data-testid="{bid}"]').first
        if loc.count() == 0:
            continue
        try:
            if not loc.is_visible() or not loc.is_enabled():
                continue
            loc.click(timeout=2500)
            page.wait_for_timeout(wait_ms)
            clicked_buttons.add(bid)
        except Exception as exc:
            broken_elements.append(f"{zone_id}/{bid} (safe-click): {str(exc)[:100]}")


def _navigate_screen(page: Page, screen: str) -> bool:
    if screen == "support":
        btn = page.locator('[data-testid="topheader-support-btn"]').first
    else:
        btn = page.locator(f'[data-testid="nav-{screen}-btn"]').first
    if btn.count() > 0 and btn.is_visible():
        btn.click()
        page.wait_for_timeout(450)
        return True
    return False


def run_tier1_sweep() -> Dict[str, Any]:
    zones, elements = _load_ui_map()
    lec_zones = {
        k: v
        for k, v in zones.items()
        if isinstance(v, dict)
        and not k.startswith("admin")
        and v.get("screen") != "admin_portal"
        and not k.startswith("student")
    }
    lec_elements = {
        k: v
        for k, v in elements.items()
        if isinstance(v, dict) and v.get("zone") in lec_zones
    }

    report: Dict[str, Any] = {
        "mode": "tier1_zero_gemini_token_deterministic_sweep",
        "simLlmTokensUsed": 0,
        "part1CommandsPassed": [],
        "part1CommandsFailed": [],
        "part2ZonesVisited": [],
        "part2ZonesFailedCheck": [],
        "verifiedElementsCount": 0,
        "verifiedInputsCount": 0,
        "verifiedButtonsClickedCount": 0,
        "totalLecturerZonesInMap": len(lec_zones),
        "totalLecturerElementsInMap": len(lec_elements),
        "brokenElements": [],
        "consoleErrors": [],
        "pageErrors": [],
        "http5xx": [],
        "durationSec": 0.0,
    }

    t_start = time.perf_counter()
    sim_state: Dict[str, Any] = {"next_plan": None}
    verified_elements: Set[str] = set()
    tested_inputs: Set[str] = set()
    clicked_buttons: Set[str] = set()
    visited_zones: Set[str] = set()
    suppress_expected_403: Dict[str, bool] = {"active": False}
    part2_temp_post_id: Optional[str] = None
    auth_token: str = ""

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--use-fake-ui-for-media-stream",
                "--use-fake-device-for-media-stream",
            ],
        )
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            permissions=["microphone"],
        )
        page = context.new_page()

        def on_console(msg):
            if msg.type == "error":
                txt = msg.text or ""
                low = txt.lower()
                if "favicon" in low:
                    return
                if suppress_expected_403["active"] and "403" in low:
                    return
                report["consoleErrors"].append(txt[:240])

        def on_page_error(exc):
            report["pageErrors"].append(str(exc)[:240])

        def on_response(resp):
            if resp.status >= 500:
                report["http5xx"].append(f"{resp.status} {resp.url}")

        page.on("console", on_console)
        page.on("pageerror", on_page_error)
        page.on("response", on_response)

        def _sim_route(route):
            req = route.request
            headers = {**req.headers, "x-quanta-sim-llm": "1"}
            post_data = req.post_data
            if post_data and req.method == "POST":
                try:
                    body = json.loads(post_data)
                    if sim_state.get("next_plan") is not None:
                        ctx_obj = dict(body.get("context") or {})
                        ctx_obj["_simPlan"] = sim_state["next_plan"]
                        body["context"] = ctx_obj
                        post_data = json.dumps(body, ensure_ascii=False)
                except Exception:
                    pass
            route.continue_(headers=headers, post_data=post_data)

        page.route("**/api/v1/ai/chat**", _sim_route)

        try:
            # ------------------------------------------------------------------
            # PHASE 0: Unauthenticated Auth Zones (auth.login & auth.register)
            # ------------------------------------------------------------------
            page.goto(FRONTEND_URL, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_selector('[data-testid="login-submit-btn"], [data-testid="copilot-fab-open-btn"]', timeout=25000)

            if page.locator('[data-testid="login-submit-btn"]').count() > 0:
                visited_zones.add("auth.login")
                _probe_zone_elements(page, "auth.login", lec_elements, verified_elements, tested_inputs, report["brokenElements"])

                go_reg = page.locator('[data-testid="login-go-register-btn"]').first
                if go_reg.count() > 0 and go_reg.is_visible():
                    go_reg.click()
                    page.wait_for_timeout(400)
                    if page.locator('[data-testid="register-go-login-btn"], [data-testid="register-submit-btn"]').count() > 0:
                        visited_zones.add("auth.register")
                        _probe_zone_elements(page, "auth.register", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
                        _close_any_modal(page, ["register-go-login-btn", "register-back-step-btn"])
                        page.wait_for_timeout(400)

                # Probe auth.unlock_support_modal via synthetic 403 locked-account login probe
                def _locked_login_probe(route):
                    req = route.request
                    post_body = req.post_data or ""
                    if req.method == "POST" and "locked-probe" in post_body:
                        route.fulfill(
                            status=403,
                            content_type="application/json",
                            body=json.dumps({"detail": "Tài khoản tạm khóa kiểm thử Tier 1."}),
                        )
                    else:
                        route.continue_()

                page.route("**/api/v1/auth/login**", _locked_login_probe)
                try:
                    suppress_expected_403["active"] = True
                    page.locator('input[type="email"]').first.fill("locked-probe@vnu.edu.vn")
                    page.locator('input[type="password"]').first.fill("ProbePass123!")
                    page.locator('[data-testid="login-submit-btn"]').first.click()
                    lock_btn = page.locator('[data-testid="login-locked-support-btn"]').first
                    lock_btn.wait_for(state="visible", timeout=5000)
                    lock_btn.click()
                    clicked_buttons.add("login-locked-support-btn")
                    page.locator('[data-testid="login-unlock-support-modal"]').first.wait_for(state="visible", timeout=5000)
                    visited_zones.add("auth.unlock_support_modal")
                    _probe_zone_elements(page, "auth.unlock_support_modal", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
                    _close_any_modal(page, ["login-unlock-close-btn", "login-unlock-cancel-btn"])
                except Exception as exc:
                    report["part2ZonesFailedCheck"].append(f"auth.unlock_support_modal: {str(exc)[:120]}")
                finally:
                    suppress_expected_403["active"] = False
                    try:
                        page.unroute("**/api/v1/auth/login**", _locked_login_probe)
                    except Exception:
                        pass

                page.locator('input[type="email"]').first.fill(DEMO_USER)
                page.locator('input[type="password"]').first.fill(DEMO_PASS)
                page.locator('[data-testid="login-submit-btn"]').first.click()

            page.wait_for_selector('[data-testid="copilot-fab-open-btn"], [data-testid="copilot-input-textarea"]', timeout=25000)
            _ensure_copilot_open(page)
            token = page.evaluate("() => sessionStorage.getItem('quizgen_token') || localStorage.getItem('quizgen_token') || ''")
            auth_token = token
            assert token, "Missing JWT token after login"

            # ------------------------------------------------------------------
            # PART 1: Deterministic _simPlan E2E Pipeline (0 Gemini Tokens)
            # ------------------------------------------------------------------
            # 1) ui.openView navigation across all Lecturer screens
            _set_visual_mode(page, False)
            nav_targets = [
                ("upload", '[data-testid="textbook-main-screen"]'),
                ("generate", '[data-testid="generate-exam-start-btn"], [data-testid="aigen-header-tab-config-btn"]'),
                ("review", '[data-testid="review-main-workspace"], [data-testid="review-empty-generate-btn"]'),
                ("bank", '[data-testid="qbank-header-saved-exams-btn"], [data-testid="qbank-main-screen"]'),
                ("qgroup", '[data-testid="qgroup-sidebar"]'),
                ("forum", '[data-testid="create-post-btn"]'),
                ("support", '[data-testid="support-main-screen"]'),
                ("dashboard", '[data-testid="dashboard-hero-upload-btn"]'),
            ]
            nav_ok = True
            for scr, sel in nav_targets:
                _send_sim_turn(
                    page,
                    sim_state,
                    f"Mở màn {scr}",
                    {"mode": "plan", "steps": [{"id": "s1", "tool": "ui.openView", "args": {"targetScreen": scr, "actionType": "navigate"}}]},
                )
                try:
                    page.locator(sel).first.wait_for(state="visible", timeout=6000)
                except Exception:
                    nav_ok = False
                    report["part1CommandsFailed"].append(f"T1_NAV_{scr}: selector {sel} not visible")
            if nav_ok:
                report["part1CommandsPassed"].append("T1_ALL_SCREEN_NAVIGATION")

            # 2) account.manage update_profile (Huong D) + restore
            _set_visual_mode(page, True)
            orig_me = page.evaluate(
                "async (t) => await (await fetch('/api/v1/auth/me', { headers: { Authorization: 'Bearer ' + t } })).json()",
                token,
            )
            orig_phone = str(orig_me.get("phone_number") or "0901234567")
            _send_sim_turn(
                page,
                sim_state,
                "Đổi số điện thoại hồ sơ thành 0911222333",
                {"mode": "plan", "steps": [{"id": "s1", "tool": "account.manage", "args": {"action": "update_profile", "phone_number": "0911222333"}}]},
            )
            page.wait_for_timeout(1200)
            after_me = page.evaluate(
                "async (t) => await (await fetch('/api/v1/auth/me', { headers: { Authorization: 'Bearer ' + t } })).json()",
                token,
            )
            if after_me.get("phone_number") == "0911222333":
                report["part1CommandsPassed"].append("T1_ACCOUNT_UPDATE_PROFILE_HUONG_D")
            else:
                report["part1CommandsFailed"].append(f"T1_ACCOUNT_UPDATE_PROFILE_HUONG_D: got {after_me.get('phone_number')}")
            page.evaluate(
                """async ({t, p, e}) => {
                    await fetch('/api/v1/auth/profile', {
                        method: 'PUT',
                        headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + t },
                        body: JSON.stringify({ email: e, phone_number: p })
                    });
                }""",
                {"t": token, "p": orig_phone, "e": DEMO_USER},
            )

            # 3) forum.managePost create (Huong D) -> comment -> delete_comment (Confirm) -> delete (Cancel + Proceed)
            tier1_title = f"Tier1 Sweep Post {int(time.time())}"
            _send_sim_turn(
                page,
                sim_state,
                "Đăng bài mới lên diễn đàn",
                {
                    "mode": "plan",
                    "steps": [{"id": "s1", "tool": "forum.managePost", "args": {"operation": "create", "title": tier1_title, "content": "Nội dung Tier 1 Sweep 0 token."}}],
                },
            )
            page.wait_for_timeout(2600)
            pcard = page.locator('[data-testid="forum-post-card"]', has_text=tier1_title).first
            pcard.wait_for(state="visible", timeout=10000)
            post_id = pcard.get_attribute("data-post-id")
            assert post_id

            # Replay Draft Guard check
            page.locator('[data-testid="create-post-btn"]').first.click()
            leftover = page.locator('[data-testid="forum-composer-title-input"]').input_value()
            _close_any_modal(page, ["forum-composer-close-btn", "forum-composer-cancel-btn"])
            if leftover == "":
                report["part1CommandsPassed"].append("T1_FORUM_CREATE_AND_DRAFT_GUARD")
            else:
                report["part1CommandsFailed"].append(f"T1_FORUM_CREATE_AND_DRAFT_GUARD: leftover={leftover}")

            # Add comment via API then delete_comment via Confirm Modal
            cmt_resp = page.evaluate(
                """async ({t, pid}) => {
                    const r = await fetch('/api/v1/documents/forum/posts/' + encodeURIComponent(pid) + '/comments', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + t },
                        body: JSON.stringify({ content: 'Bình luận Tier 1', authorEmail: 'lecturer@vnu.edu.vn', authorName: 'TS. Nguyễn Văn A' })
                    });
                    return await r.json();
                }""",
                {"t": token, "pid": post_id},
            )
            cmt_id = (cmt_resp.get("comment") or {}).get("id") or ""
            _send_sim_turn(
                page,
                sim_state,
                "Xóa bình luận vừa thêm",
                {
                    "mode": "plan",
                    "steps": [{"id": "s1", "tool": "forum.managePost", "args": {"operation": "delete_comment", "postId": post_id, "commentId": cmt_id}}],
                },
            )
            page.locator('[data-testid="quanta-confirm-modal"]').first.wait_for(state="visible", timeout=10000)
            page.locator('[data-testid="quanta-confirm-proceed-btn"]').first.click()
            _wait_copilot_idle(page)
            page.wait_for_timeout(800)
            posts_now = page.evaluate("async () => await (await fetch('/api/v1/documents/forum/posts')).json()")
            found_p = next((x for x in posts_now if x.get("id") == post_id), None)
            if found_p is not None and len(found_p.get("comments") or []) == 0:
                report["part1CommandsPassed"].append("T1_FORUM_DELETE_COMMENT_CONFIRM")
            else:
                report["part1CommandsFailed"].append(f"T1_FORUM_DELETE_COMMENT_CONFIRM: post={found_p}")

            # Delete post -> Cancel keeps -> Proceed removes
            _send_sim_turn(
                page,
                sim_state,
                "Xóa bài viết Tier 1",
                {"mode": "plan", "steps": [{"id": "s1", "tool": "forum.managePost", "args": {"operation": "delete", "postId": post_id, "title": tier1_title}}]},
            )
            page.locator('[data-testid="quanta-confirm-modal"]').first.wait_for(state="visible", timeout=10000)
            page.locator('[data-testid="quanta-confirm-cancel-btn"]').first.click()
            _wait_copilot_idle(page)

            _send_sim_turn(
                page,
                sim_state,
                "Xóa bài viết Tier 1",
                {"mode": "plan", "steps": [{"id": "s1", "tool": "forum.managePost", "args": {"operation": "delete", "postId": post_id, "title": tier1_title}}]},
            )
            page.locator('[data-testid="quanta-confirm-modal"]').first.wait_for(state="visible", timeout=10000)
            page.locator('[data-testid="quanta-confirm-proceed-btn"]').first.click()
            _wait_copilot_idle(page)
            page.wait_for_timeout(800)
            posts_after = page.evaluate("async () => await (await fetch('/api/v1/documents/forum/posts')).json()")
            if not any(x.get("id") == post_id for x in posts_after):
                report["part1CommandsPassed"].append("T1_FORUM_DELETE_POST_CONFIRM_LIFECYCLE")
            else:
                report["part1CommandsFailed"].append("T1_FORUM_DELETE_POST_CONFIRM_LIFECYCLE: post still present")

            # 4) payment.manage create_order confirm gate (Cancel cleanly)
            _send_sim_turn(
                page,
                sim_state,
                "Tạo đơn nâng cấp gói Pro tháng",
                {
                    "mode": "plan",
                    "steps": [
                        {"id": "s1", "tool": "payment.manage", "args": {"action": "list_plans"}},
                        {"id": "s2", "tool": "payment.manage", "args": {"action": "create_order", "plan_id": "$s1.items[1].id", "plan_code": "PRO_MONTH"}},
                    ],
                },
            )
            cmodal = page.locator('[data-testid="quanta-confirm-modal"]').first
            cmodal.wait_for(state="visible", timeout=10000)
            cmodal.locator('[data-testid="quanta-confirm-cancel-btn"]').first.click()
            _wait_copilot_idle(page)
            report["part1CommandsPassed"].append("T1_PAYMENT_CONFIRM_GATE")

            # 5) support.prepareTicket (autoSubmit=false)
            _send_sim_turn(
                page,
                sim_state,
                "Soạn phiếu hỗ trợ lỗi kỹ thuật",
                {
                    "mode": "plan",
                    "steps": [{"id": "s1", "tool": "support.prepareTicket", "args": {"title": "Tier 1 Ticket", "description": "Mô tả chi tiết lỗi kiểm thử Tier 1 tự động.", "autoSubmit": False}}],
                },
            )
            try:
                subj_inp = page.locator('[data-testid="support-ticket-subject-input"]').first
                subj_inp.wait_for(state="visible", timeout=6000)
                page.wait_for_function(
                    "() => document.querySelector('[data-testid=\"support-ticket-subject-input\"]')?.value === 'Tier 1 Ticket'",
                    timeout=10000,
                )
                _wait_copilot_idle(page)
                report["part1CommandsPassed"].append("T1_SUPPORT_PREPARE_TICKET")
            except Exception:
                cur_val = page.locator('[data-testid="support-ticket-subject-input"]').first.input_value() if page.locator('[data-testid="support-ticket-subject-input"]').count() > 0 else None
                report["part1CommandsFailed"].append(f"T1_SUPPORT_PREPARE_TICKET: subject value={cur_val!r}")

            # 6) Huong B toggle_particles -> F5 persist -> restore
            _set_visual_mode(page, False)
            _send_sim_turn(
                page,
                sim_state,
                "Tắt hiệu ứng hạt nền",
                {"mode": "plan", "steps": [{"id": "s1", "tool": "account.manage", "args": {"action": "toggle_particles", "enabled": False}}]},
            )
            page.wait_for_timeout(500)
            prefs_db = page.evaluate(
                "async (t) => await (await fetch('/api/v1/auth/preferences', { headers: { Authorization: 'Bearer ' + t } })).json()",
                token,
            )
            page.reload(wait_until="domcontentloaded", timeout=25000)
            page.wait_for_selector('[data-testid="topheader-particle-toggle-btn"]', timeout=20000)
            page.wait_for_timeout(800)
            if prefs_db.get("showParticles") is False and page.evaluate("() => localStorage.getItem('quizgen_show_particles')") == "false":
                report["part1CommandsPassed"].append("T1_HUONG_B_DB_PREFS_F5")
            else:
                report["part1CommandsFailed"].append(f"T1_HUONG_B_DB_PREFS_F5: db={prefs_db}")
            page.evaluate(
                """async (t) => {
                    await fetch('/api/v1/auth/preferences', {
                        method: 'PUT',
                        headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + t },
                        body: JSON.stringify({ showParticles: true, visualMode: true })
                    });
                }""",
                token,
            )
            page.reload(wait_until="domcontentloaded", timeout=25000)
            page.wait_for_selector('[data-testid="dashboard-hero-upload-btn"], [data-testid="topheader-support-btn"]', timeout=20000)

            # ------------------------------------------------------------------
            # PART 2: Exhaustive Screen, Tab, Modal & Element DOM Sweep
            # ------------------------------------------------------------------
            # Global persistent zones
            for gz in ("app.global_ui", "app.header", "app.sidebar"):
                visited_zones.add(gz)
                _probe_zone_elements(page, gz, lec_elements, verified_elements, tested_inputs, report["brokenElements"])

            _safe_click_buttons(
                page,
                [
                    "topheader-search-desktop-btn",
                    "topheader-spotlight-close-btn",
                    "topheader-particle-toggle-btn",
                    "topheader-particle-toggle-btn",
                    "sidebar-workflow-toggle-btn",
                    "sidebar-workflow-toggle-btn",
                ],
                clicked_buttons,
                report["brokenElements"],
                "app.global",
            )

            _ensure_copilot_open(page)
            visited_zones.add("copilot.panel")
            _probe_zone_elements(page, "copilot.panel", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
            _close_any_modal(page, ["copilot-header-close-btn", "copilot-header-minimize-btn"])

            # Profile modal & its 3 tabs
            page.locator('[data-testid="sidebar-profile-btn"]').first.click()
            page.locator('[data-testid="profile-modal"]').first.wait_for(state="visible", timeout=8000)
            visited_zones.add("profile.modal")
            for ptab in ("profile-tab-profile-btn", "profile-tab-academic-btn", "profile-tab-security-btn", "profile-tab-profile-btn"):
                tloc = page.locator(f'[data-testid="{ptab}"]').first
                if tloc.count() > 0 and tloc.is_visible():
                    tloc.click()
                    clicked_buttons.add(ptab)
                    page.wait_for_timeout(200)
                    _probe_zone_elements(page, "profile.modal", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
            _safe_click_buttons(page, ["profile-tab-security-btn"], clicked_buttons, report["brokenElements"], "profile.modal")
            rev_btn = page.locator('[data-testid="profile-revoke-sessions-btn"]').first
            if rev_btn.count() > 0 and rev_btn.is_visible():
                rev_btn.click()
                clicked_buttons.add("profile-revoke-sessions-btn")
                page.wait_for_timeout(250)
                if page.locator('[data-testid="profile-revoke-confirm-modal"]').is_visible():
                    visited_zones.add("profile.revoke_confirm_modal")
                    _probe_zone_elements(page, "profile.revoke_confirm_modal", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
                    _close_any_modal(page, ["profile-revoke-cancel-btn"])
            _close_any_modal(page, ["profile-modal-close-btn", "profile-cancel-btn"])

            # Billing modal -> Pricing modal -> Safe Mocked payment_qr.modal
            page.locator('[data-testid="sidebar-billing-btn"]').first.click()
            page.locator('[data-testid="sidebar-account-modal"]').first.wait_for(state="visible", timeout=8000)
            visited_zones.add("billing.modal")
            _probe_zone_elements(page, "billing.modal", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
            _safe_click_buttons(
                page,
                ["billing-filter-completed-btn", "billing-filter-expired-btn", "billing-filter-all-btn"],
                clicked_buttons,
                report["brokenElements"],
                "billing.modal",
            )
            open_pricing = page.locator('[data-testid="billing-open-pricing-btn"]').first
            if open_pricing.count() > 0 and open_pricing.is_visible():
                open_pricing.click()
                clicked_buttons.add("billing-open-pricing-btn")
                page.locator('[data-testid="pricing-modal"]').first.wait_for(state="visible", timeout=8000)
                visited_zones.add("pricing.modal")
                _probe_zone_elements(page, "pricing.modal", lec_elements, verified_elements, tested_inputs, report["brokenElements"])

                # Safe mocked UI probe of payment_qr.modal (no real order or PayOS call)
                mock_order_payload = {
                    "order_id": "tier1-mock-order-001",
                    "order_code": "QGMOCK001",
                    "plan_id": "plan-mock-pro",
                    "plan_code": "PRO_MONTH",
                    "plan_name": "Gói Pro (Mock Probe)",
                    "amount_vnd": 99000,
                    "original_amount_vnd": 99000,
                    "discount_percent": 0,
                    "payment_method": "VIETQR",
                    "status": "PENDING",
                    "instant_activated": False,
                    "countdown_seconds": 900,
                    "transfer_content": "QGMOCK001",
                    "qr_url": "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='120' height='120'><rect width='120' height='120' fill='%23ffffff'/><rect x='20' y='20' width='80' height='80' fill='%23008689'/></svg>",
                    "bank_info": {
                        "bank_name": "TPBank (Mock)",
                        "account_no": "000012345678",
                        "account_name": "QUIZGEN AI MOCK",
                    },
                }

                def _mock_payment_route(route):
                    url = route.request.url
                    if "/orders/create" in url:
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps(mock_order_payload, ensure_ascii=False),
                        )
                    elif "/orders/tier1-mock-order-001/status" in url:
                        route.fulfill(
                            status=200,
                            content_type="application/json",
                            body=json.dumps({"status": "PENDING"}),
                        )
                    else:
                        route.continue_()

                page.route("**/api/v1/payment/orders/**", _mock_payment_route)
                try:
                    qr_modal = page.locator('[data-testid="payment-qr-modal"]').first
                    for plan_btn_id in (
                        "pricing-select-pro_month-btn",
                        "pricing-select-pro_year-btn",
                        "pricing-select-enterprise-btn",
                    ):
                        pbtn = page.locator(f'[data-testid="{plan_btn_id}"]').first
                        if pbtn.count() > 0 and pbtn.is_visible() and pbtn.is_enabled():
                            pbtn.click()
                            clicked_buttons.add(plan_btn_id)
                            page.wait_for_timeout(450)
                            if qr_modal.count() > 0 and qr_modal.is_visible():
                                break
                    if qr_modal.count() > 0 and qr_modal.is_visible():
                        visited_zones.add("payment_qr.modal")
                        _probe_zone_elements(page, "payment_qr.modal", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
                        _close_any_modal(page, ["payment-qr-close-btn"])
                finally:
                    try:
                        page.unroute("**/api/v1/payment/orders/**", _mock_payment_route)
                    except Exception:
                        pass

                if page.locator('[data-testid="pricing-modal"]').first.is_visible():
                    _close_any_modal(page, ["pricing-close-btn"])
            _close_any_modal(page, ["sidebar-account-close-btn", "sidebar-account-footer-close-btn"])

            # Screen-by-screen sweep + safe sub-zones
            screen_subzones: Dict[str, List[Tuple[str, Optional[str], Optional[str]]]] = {
                "dashboard": [("dashboard.main", None, None)],
                "upload": [
                    ("textbook.main", None, None),
                    ("textbook.library_tab", "textbook-header-tab-library-btn", None),
                    ("textbook.my_tab", "textbook-header-tab-my-btn", None),
                ],
                "generate": [
                    ("generate.main", None, None),
                    ("aigen.library_modal", "aigen-config-choose-library-btn", "aigen-library-close-btn"),
                    ("aigen.history_drawer", "aigen-header-tab-history-btn", None),
                ],
                "review": [
                    ("review.main", None, None),
                    ("latex.toolbar", "review-editor-edit-btn", "latex-panel-close-btn"),
                    ("review.attach_menu", "review-editor-attach-toggle-btn", None),
                    ("snipper.modal", "review-editor-snipper-btn", "snipper-close-btn"),
                ],
                "bank": [
                    ("qbank.main", None, None),
                    ("qbank.question_list", "qbank-header-tab-question_list-btn", None),
                    ("qbank.paper_preview", "qbank-header-tab-preview_paper-btn", None),
                    ("qbank.section_structure", "qbank-preview-open-structure-btn", "qbank-structure-close-x-btn"),
                    ("qbank.answer_key", "qbank-header-tab-answer_key-btn", None),
                    ("qbank.analytics", "qbank-header-tab-analytics-btn", None),
                    ("qbank.saved_exams_modal", "qbank-header-saved-exams-btn", "qbank-saved-close-x-btn,qbank-saved-close-btn"),
                    ("qbank.export_modal", "qbank-header-export-pdf-btn", "qbank-export-modal-close-btn,qbank-export-modal-cancel-btn"),
                ],
                "qgroup": [
                    ("qgroup.main", None, None),
                    ("qgroup.sidebar", None, None),
                    ("qgroup.create_group_modal", "qgroup-create-group-btn", "qgroup-create-modal-cancel-btn"),
                    ("qgroup.friend_modal", "qgroup-add-friend-btn", "qgroup-friend-modal-cancel-btn"),
                    ("qgroup.invitations_panel", "qgroup-filter-invitations-btn", "qgroup-invite-back-btn,qgroup-filter-all-btn"),
                ],
                "forum": [
                    ("forum.main", None, None),
                    ("forum.composer_modal", "create-post-btn", "forum-composer-close-btn"),
                ],
                "support": [
                    ("support.main", None, None),
                    ("support.create_ticket_tab", "support-tab-create-ticket-btn", None),
                    ("support.faq_tab", "support-tab-faq-btn", None),
                    ("support.my_tickets_tab", "support-tab-my-tickets-btn", None),
                ],
            }

            safe_zone_clicks: Dict[str, List[str]] = {
                "textbook.my_tab": ["textbook-my-rules-toggle-btn", "textbook-my-rules-toggle-btn"],
                "generate.main": [
                    "aigen-header-preset-quiz15p-btn",
                    "aigen-header-preset-giuaky-btn",
                    "aigen-config-single-bloom-mode-btn",
                    "aigen-config-single-bloom-mode-btn",
                ],
                "aigen.library_modal": ["aigen-library-tab-my-btn", "aigen-library-tab-shared-btn"],
                "review.main": [
                    "review-filter-status-pending-btn",
                    "review-filter-status-approved-btn",
                    "review-filter-status-flagged-btn",
                    "review-filter-status-all-btn",
                    "review-filter-part-omr-btn",
                    "review-filter-part-written-btn",
                    "review-filter-part-all-btn",
                ],
                "qbank.paper_preview": [
                    "qbank-preview-scope-omr-btn",
                    "qbank-preview-scope-written-btn",
                    "qbank-preview-scope-all-btn",
                    "qbank-preview-pagination-toggle-btn",
                    "qbank-preview-pagination-toggle-btn",
                ],
                "qgroup.sidebar": [
                    "qgroup-filter-unread-btn",
                    "qgroup-filter-all-btn",
                    "qgroup-sidebar-toggle-channels-btn",
                    "qgroup-sidebar-toggle-channels-btn",
                    "qgroup-sidebar-toggle-dms-btn",
                    "qgroup-sidebar-toggle-dms-btn",
                ],
                "qgroup.emoji_picker": ["emoji-picker-cat-frequently-btn"],
                "qgroup.textbook_picker_modal": [
                    "qgroup-textbook-tab-shared-btn",
                    "qgroup-textbook-tab-my-btn",
                    "qgroup-textbook-tab-all-btn",
                ],
                "qgroup.shared_media_drawer": [
                    "qgroup-media-drawer-tab-files-btn",
                    "qgroup-media-drawer-tab-textbooks-btn",
                    "qgroup-media-drawer-tab-links-btn",
                    "qgroup-media-drawer-tab-media-btn",
                ],
                "forum.main": [
                    "forum-category-exam-btn",
                    "forum-category-qa-btn",
                    "forum-category-textbook-btn",
                    "forum-category-all-btn",
                    "forum-filter-file-btn",
                    "forum-filter-file-btn",
                ],
            }

            for scr, zone_list in screen_subzones.items():
                if not _navigate_screen(page, scr):
                    report["part2ZonesFailedCheck"].append(f"{scr}: sidebar/header nav failed")
                    continue

                if scr == "qgroup":
                    try:
                        page.locator('[data-group-id]').first.wait_for(state="visible", timeout=4500)
                    except Exception:
                        pass
                    group_conv = page.locator('[data-group-id][data-is-direct="false"]').first
                    is_group_conv = group_conv.count() > 0 and group_conv.is_visible()
                    first_conv = group_conv if is_group_conv else page.locator('[data-group-id]').first
                    if first_conv.count() > 0 and first_conv.is_visible():
                        first_conv.click()
                        page.wait_for_timeout(500)
                        zone_list.extend([
                            ("qgroup.chat_header", None, None),
                            ("qgroup.chat_stream", None, None),
                            ("qgroup.composer", None, None),
                            ("qgroup.emoji_picker", "qgroup-composer-emoji-btn", "qgroup-composer-emoji-btn"),
                            ("qgroup.textbook_picker_modal", "qgroup-composer-textbook-btn", "qgroup-textbook-close-btn"),
                        ])
                        if is_group_conv:
                            zone_list.extend([
                                ("qgroup.direct_add_modal", "qgroup-header-add-member-btn", "qgroup-direct-add-close-btn,qgroup-direct-add-cancel-btn"),
                                ("qgroup.header_menu", "chat-header-menu", None),
                                ("qgroup.details_modal", "qgroup-menu-details-btn", "qgroup-details-close-btn"),
                            ])
                        else:
                            zone_list.extend([
                                ("qgroup.header_menu", "chat-header-menu", None),
                                ("public_profile.modal", "qgroup-menu-details-btn", "public-profile-close-btn,public-profile-footer-close-btn"),
                            ])
                        zone_list.extend([
                            ("qgroup.header_menu", "chat-header-menu", None),
                            ("qgroup.shared_media_drawer", "qgroup-menu-shared-media-btn", "qgroup-media-drawer-close-btn"),
                        ])

                for zid, trig_id, close_id in zone_list:
                    zmeta = lec_zones.get(zid)
                    if not zmeta:
                        continue
                    if trig_id:
                        tloc = page.locator(f'[data-testid="{trig_id}"]').first
                        if tloc.count() == 0 or not tloc.is_visible():
                            continue
                        try:
                            tloc.click(timeout=2500)
                            clicked_buttons.add(trig_id)
                            page.wait_for_timeout(350)
                        except Exception:
                            continue

                    check_sel = str(zmeta.get("openCheckSelector") or "").strip()
                    if check_sel:
                        first_check = page.locator(check_sel).first
                        if first_check.count() == 0 or not first_check.is_visible():
                            report["part2ZonesFailedCheck"].append(f"{zid}: openCheckSelector '{check_sel}' not visible")
                            if close_id:
                                _close_any_modal(page, [close_id])
                            continue

                    visited_zones.add(zid)
                    _probe_zone_elements(page, zid, lec_elements, verified_elements, tested_inputs, report["brokenElements"])

                    if zid in safe_zone_clicks:
                        _safe_click_buttons(page, safe_zone_clicks[zid], clicked_buttons, report["brokenElements"], zid)

                    if zid == "aigen.library_modal":
                        sel_book = page.locator('[data-testid^="aigen-library-select-"][data-testid$="-btn"]').first
                        if sel_book.count() == 0 or not sel_book.is_visible():
                            my_tab = page.locator('[data-testid="aigen-library-tab-my-btn"]').first
                            if my_tab.count() > 0 and my_tab.is_visible():
                                my_tab.click()
                                page.wait_for_timeout(250)
                                sel_book = page.locator('[data-testid^="aigen-library-select-"][data-testid$="-btn"]').first
                        if sel_book.count() > 0 and sel_book.is_visible():
                            sel_book.click()
                            page.wait_for_timeout(350)

                    if close_id:
                        _close_any_modal(page, [close_id])
                    elif zid == "forum.post_menu":
                        page.keyboard.press("Escape")
                        page.mouse.click(10, 10)
                        page.wait_for_timeout(150)

                # Extra deep probes per screen
                if scr == "upload":
                    # Probe textbook modals on first available book in Library tab (safe read/close)
                    lib_tab = page.locator('[data-testid="textbook-header-tab-library-btn"]').first
                    if lib_tab.count() > 0 and lib_tab.is_visible():
                        lib_tab.click()
                        page.wait_for_timeout(500)
                    for modal_zid, btn_prefix, close_ids, tabs in [
                        ("textbook.inspect_modal", "textbook-library-inspect-btn-", ["textbook-inspect-close-btn", "textbook-inspect-footer-close-btn"], []),
                        ("textbook.lineage_modal", "textbook-library-lineage-btn-", ["textbook-lineage-close-btn"], []),
                        (
                            "textbook.share_email_modal",
                            "textbook-library-share-btn-",
                            ["textbook-share-email-close-btn", "textbook-share-email-cancel-btn"],
                            [
                                "textbook-share-tab-qgroup-btn",
                                "textbook-share-qgroup-filter-groups-btn",
                                "textbook-share-qgroup-filter-direct-btn",
                                "textbook-share-qgroup-filter-all-btn",
                                "textbook-share-tab-forum-btn",
                                "textbook-share-tab-email-btn",
                            ],
                        ),
                        ("textbook.report_modal", "textbook-library-report-btn-", ["textbook-report-close-btn", "textbook-report-cancel-btn"], []),
                    ]:
                        trig = page.locator(f'[data-testid^="{btn_prefix}"]').first
                        if trig.count() == 0 or not trig.is_visible():
                            # Fallback to My Textbooks tab for inspect/lineage/share
                            my_tab = page.locator('[data-testid="textbook-header-tab-my-btn"]').first
                            if my_tab.count() > 0 and my_tab.is_visible():
                                my_tab.click()
                                page.wait_for_timeout(350)
                            alt_prefix = btn_prefix.replace("library-", "my-").replace("my-share-", "my-share-email-")
                            trig = page.locator(f'[data-testid^="{alt_prefix}"]').first
                        if trig.count() > 0 and trig.is_visible():
                            trig.click()
                            chk = str((lec_zones.get(modal_zid) or {}).get("openCheckSelector") or "")
                            try:
                                if chk:
                                    page.locator(chk).first.wait_for(state="visible", timeout=4000)
                                    visited_zones.add(modal_zid)
                                    _probe_zone_elements(page, modal_zid, lec_elements, verified_elements, tested_inputs, report["brokenElements"])
                                    if tabs:
                                        _safe_click_buttons(page, tabs, clicked_buttons, report["brokenElements"], modal_zid)
                            except Exception:
                                pass
                            _close_any_modal(page, close_ids)

                elif scr == "generate":
                    # Switch to Blueprint mode to expose & probe aigen.blueprint_modal
                    bp_mode = page.locator('[data-testid="aigen-config-mode-blueprint-btn"]').first
                    if bp_mode.count() > 0 and bp_mode.is_visible():
                        bp_mode.click()
                        clicked_buttons.add("aigen-config-mode-blueprint-btn")
                        page.wait_for_timeout(250)
                    bp_open = page.locator('[data-testid="aigen-config-blueprint-btn"]').first
                    if bp_open.count() > 0 and bp_open.is_visible():
                        bp_open.click()
                        clicked_buttons.add("aigen-config-blueprint-btn")
                        try:
                            page.locator('[data-testid="aigen-blueprint-modal"]').first.wait_for(state="visible", timeout=5000)
                            visited_zones.add("aigen.blueprint_modal")
                            _probe_zone_elements(page, "aigen.blueprint_modal", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
                            _safe_click_buttons(
                                page,
                                [
                                    "aigen-blueprint-standard-thpt2025-btn",
                                    "aigen-blueprint-standard-university-btn",
                                    "aigen-blueprint-numbering-continuous-btn",
                                    "aigen-blueprint-numbering-restart-btn",
                                ],
                                clicked_buttons,
                                report["brokenElements"],
                                "aigen.blueprint_modal",
                            )
                        except Exception as exc:
                            report["part2ZonesFailedCheck"].append(f"aigen.blueprint_modal: {str(exc)[:120]}")
                        finally:
                            _close_any_modal(page, ["aigen-blueprint-cancel-btn", "aigen-blueprint-close-x-btn"])
                    bloom_mode = page.locator('[data-testid="aigen-config-mode-bloom-btn"]').first
                    if bloom_mode.count() > 0 and bloom_mode.is_visible():
                        bloom_mode.click()
                        clicked_buttons.add("aigen-config-mode-bloom-btn")
                        page.wait_for_timeout(200)

                    cfg_tab = page.locator('[data-testid="aigen-header-tab-generate-btn"], [data-testid="aigen-header-tab-config-btn"]').first
                    if cfg_tab.count() > 0 and cfg_tab.is_visible():
                        cfg_tab.click()
                        page.wait_for_timeout(200)

                elif scr == "qgroup":
                    # Probe Huddle call modal -> minimize to mini_bar -> expand -> leave cleanly
                    huddle_btn = page.locator('[data-testid="qgroup-header-huddle-btn"]').first
                    if huddle_btn.count() > 0 and huddle_btn.is_visible():
                        try:
                            huddle_btn.click()
                            clicked_buttons.add("qgroup-header-huddle-btn")
                            leave_btn = page.locator('[data-testid="qgroup-huddle-leave-btn"]').first
                            leave_btn.wait_for(state="visible", timeout=8000)
                            visited_zones.add("qgroup.huddle_call_modal")
                            _probe_zone_elements(page, "qgroup.huddle_call_modal", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
                            _safe_click_buttons(
                                page,
                                ["qgroup-huddle-toggle-mute-btn", "qgroup-huddle-toggle-mute-btn"],
                                clicked_buttons,
                                report["brokenElements"],
                                "qgroup.huddle_call_modal",
                            )
                            min_btn = page.locator('[data-testid="qgroup-huddle-minimize-btn"]').first
                            if min_btn.count() > 0 and min_btn.is_visible():
                                min_btn.click()
                                clicked_buttons.add("qgroup-huddle-minimize-btn")
                                mini_bar = page.locator('[data-testid="qgroup-huddle-mini-bar"]').first
                                mini_bar.wait_for(state="visible", timeout=5000)
                                visited_zones.add("qgroup.huddle_mini_bar")
                                _probe_zone_elements(page, "qgroup.huddle_mini_bar", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
                                _safe_click_buttons(
                                    page,
                                    ["qgroup-huddle-mini-mute-btn", "qgroup-huddle-mini-mute-btn"],
                                    clicked_buttons,
                                    report["brokenElements"],
                                    "qgroup.huddle_mini_bar",
                                )
                                exp_btn = page.locator('[data-testid="qgroup-huddle-mini-expand-btn"]').first
                                if exp_btn.count() > 0 and exp_btn.is_visible():
                                    exp_btn.click()
                                    clicked_buttons.add("qgroup-huddle-mini-expand-btn")
                                    leave_btn.wait_for(state="visible", timeout=4000)
                        except Exception as exc:
                            report["part2ZonesFailedCheck"].append(f"qgroup.huddle: {str(exc)[:120]}")
                        finally:
                            for lbid in ("qgroup-huddle-leave-btn", "qgroup-huddle-mini-leave-btn"):
                                lb = page.locator(f'[data-testid="{lbid}"]').first
                                if lb.count() > 0 and lb.is_visible():
                                    lb.click()
                                    clicked_buttons.add(lbid)
                                    try:
                                        lb.wait_for(state="hidden", timeout=4000)
                                    except Exception:
                                        pass
                                    page.wait_for_timeout(350)
                                    break

                elif scr == "forum":
                    # Create a temporary post, sweep post_card, comments, share, public_profile, menu, edit_modal, delete_confirm_modal, and confirm delete!
                    p2_title = f"Tier1 Part2 Temp Post {int(time.time())}"
                    page.locator('[data-testid="create-post-btn"]').first.click()
                    page.locator('[data-testid="forum-composer-title-input"]').first.wait_for(state="visible", timeout=6000)
                    page.locator('[data-testid="forum-composer-title-input"]').first.fill(p2_title)
                    page.locator('[data-testid="forum-composer-content-input"]').first.fill("Bài viết tạm kiểm thử toàn bộ modal Diễn đàn (sẽ xóa ngay).")
                    page.locator('[data-testid="forum-post-submit"]').first.click()

                    pcard = page.locator('article[data-testid="forum-post-card"]', has_text=p2_title).first
                    pcard.wait_for(state="visible", timeout=10000)
                    part2_temp_post_id = pcard.get_attribute("data-post-id")

                    if part2_temp_post_id:
                        scoped_card = page.locator(f'article[data-post-id="{part2_temp_post_id}"]').first
                        visited_zones.add("forum.post_card")
                        _probe_zone_elements(page, "forum.post_card", lec_elements, verified_elements, tested_inputs, report["brokenElements"])

                        # Post comments
                        ctog = scoped_card.locator('[data-testid="forum-post-comment-toggle-btn"]').first
                        if ctog.count() > 0 and ctog.is_visible():
                            ctog.click()
                            clicked_buttons.add("forum-post-comment-toggle-btn")
                            page.wait_for_timeout(250)
                            if scoped_card.locator('[data-testid="forum-comment-input"]').first.is_visible():
                                visited_zones.add("forum.post_comments")
                                _probe_zone_elements(page, "forum.post_comments", lec_elements, verified_elements, tested_inputs, report["brokenElements"])

                        # Share modal
                        sbtn = scoped_card.locator('[data-testid="forum-post-share-btn"]').first
                        if sbtn.count() > 0 and sbtn.is_visible():
                            sbtn.click()
                            clicked_buttons.add("forum-post-share-btn")
                            page.locator('[data-testid="forum-share-modal"]').first.wait_for(state="visible", timeout=5000)
                            visited_zones.add("forum.share_modal")
                            _probe_zone_elements(page, "forum.share_modal", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
                            _close_any_modal(page, ["forum-share-close-btn", "forum-share-cancel-btn"])

                        # Author public profile modal
                        abtn = scoped_card.locator('[data-testid="forum-post-author-btn"]').first
                        if abtn.count() > 0 and abtn.is_visible():
                            abtn.click()
                            clicked_buttons.add("forum-post-author-btn")
                            try:
                                page.locator('[data-testid="public-profile-close-btn"]').first.wait_for(state="visible", timeout=5000)
                                visited_zones.add("public_profile.modal")
                                _probe_zone_elements(page, "public_profile.modal", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
                                _safe_click_buttons(
                                    page,
                                    ["public-profile-tab-textbooks-btn", "public-profile-tab-posts-btn", "public-profile-tab-info-btn"],
                                    clicked_buttons,
                                    report["brokenElements"],
                                    "public_profile.modal",
                                )
                            except Exception:
                                pass
                            _close_any_modal(page, ["public-profile-close-btn", "public-profile-footer-close-btn"])

                        # Post menu -> edit_modal -> close
                        obtn = scoped_card.locator('[data-testid="post-options-btn"]').first
                        if obtn.count() > 0 and obtn.is_visible():
                            obtn.click()
                            clicked_buttons.add("post-options-btn")
                            page.wait_for_timeout(200)
                            visited_zones.add("forum.post_menu")
                            _probe_zone_elements(page, "forum.post_menu", lec_elements, verified_elements, tested_inputs, report["brokenElements"])

                            ebtn = scoped_card.locator('[data-testid="forum-post-edit-btn"]').first
                            if ebtn.count() > 0 and ebtn.is_visible():
                                ebtn.click()
                                clicked_buttons.add("forum-post-edit-btn")
                                page.locator('[data-testid="forum-edit-modal"]').first.wait_for(state="visible", timeout=5000)
                                visited_zones.add("forum.edit_modal")
                                _probe_zone_elements(page, "forum.edit_modal", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
                                _close_any_modal(page, ["forum-edit-close-btn", "forum-edit-cancel-btn"])

                        # Re-open menu -> delete_confirm_modal -> confirm delete on temp post
                        obtn2 = scoped_card.locator('[data-testid="post-options-btn"]').first
                        if obtn2.count() > 0 and obtn2.is_visible():
                            obtn2.click()
                            page.wait_for_timeout(200)
                            dbtn = scoped_card.locator('[data-testid="post-delete-btn"]').first
                            if dbtn.count() > 0 and dbtn.is_visible():
                                dbtn.click()
                                clicked_buttons.add("post-delete-btn")
                                cdel = page.locator('[data-testid="forum-confirm-delete-btn"]').first
                                cdel.wait_for(state="visible", timeout=5000)
                                visited_zones.add("forum.delete_confirm_modal")
                                _probe_zone_elements(page, "forum.delete_confirm_modal", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
                                cdel.click()
                                clicked_buttons.add("forum-confirm-delete-btn")
                                page.wait_for_timeout(800)
                                part2_temp_post_id = None

            # Navigate to study_groups via deterministic ui.openView (0 Gemini tokens)
            _set_visual_mode(page, False)
            _send_sim_turn(
                page,
                sim_state,
                "Mở màn study_groups",
                {"mode": "plan", "steps": [{"id": "s1", "tool": "ui.openView", "args": {"targetScreen": "study_groups", "actionType": "navigate"}}]},
            )
            _close_any_modal(page, ["copilot-header-close-btn", "copilot-header-minimize-btn"])
            try:
                page.locator('[data-testid="lecturer-sg-create-open-btn"]').first.wait_for(state="visible", timeout=6000)
                visited_zones.add("lecturer.study_groups")
                _probe_zone_elements(page, "lecturer.study_groups", lec_elements, verified_elements, tested_inputs, report["brokenElements"])
                _safe_click_buttons(
                    page,
                    [
                        "lecturer-sg-refresh-btn",
                        "lecturer-sg-toggle-archive-btn",
                        "lecturer-sg-toggle-archive-btn",
                        "lecturer-sg-tab-members-btn",
                        "lecturer-sg-tab-announcements-btn",
                        "lecturer-sg-tab-chat-btn",
                        "lecturer-sg-tab-assignments-btn",
                    ],
                    clicked_buttons,
                    report["brokenElements"],
                    "lecturer.study_groups",
                )
            except Exception as exc:
                report["part2ZonesFailedCheck"].append(f"lecturer.study_groups: {str(exc)[:120]}")

        finally:
            if part2_temp_post_id and auth_token:
                try:
                    page.evaluate(
                        """async ({t, pid}) => {
                            await fetch('/api/v1/documents/forum/posts/' + encodeURIComponent(pid), {
                                method: 'DELETE',
                                headers: { Authorization: 'Bearer ' + t }
                            });
                        }""",
                        {"t": auth_token, "pid": part2_temp_post_id},
                    )
                except Exception:
                    pass
            browser.close()

    report["part2ZonesVisited"] = sorted(visited_zones)
    report["verifiedElementsCount"] = len(verified_elements)
    report["verifiedInputsCount"] = len(tested_inputs)
    report["verifiedButtonsClickedCount"] = len(clicked_buttons)
    report["durationSec"] = round(time.perf_counter() - t_start, 2)

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(
        {
            k: v
            for k, v in report.items()
            if k != "part2ZonesVisited"
        },
        ensure_ascii=False,
        indent=2,
    ))
    print(f"Zones visited ({len(visited_zones)}/{len(lec_zones)}): {report['part2ZonesVisited']}")
    return report


if __name__ == "__main__":
    out = run_tier1_sweep()
    has_err = bool(
        out["part1CommandsFailed"]
        or out["part2ZonesFailedCheck"]
        or out["brokenElements"]
        or out["consoleErrors"]
        or out["pageErrors"]
        or out["http5xx"]
    )
    raise SystemExit(1 if has_err else 0)
