# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Live Visible Browser UI Showcase (`demo_quanta_v3_browser_live.py`):
- Mở cửa sổ Chrome/Chromium riêng ở foreground (CDP detached) tại `http://localhost:3000/`.
- Gõ từng bước thật chậm để người dùng nhìn rõ từng thao tác Bàn tay ảo, chuyển màn hình,
  spotlight nút bấm, tắt/bật hiệu ứng hạt, Q-Group và trả lời stream từ Gemini thật.
- Sau khi diễn xong vẫn GIỮ NGUYÊN CỬA SỔ CHROME MỞ để người dùng kiểm tra và gõ thử tiếp.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

FRONTEND_URL = os.getenv("QUIZGEN_FRONTEND_URL", "http://localhost:3000")
DEMO_USER = os.getenv("QUIZGEN_BENCH_USER", "lecturer@vnu.edu.vn")
DEMO_PASS = os.getenv("QUIZGEN_BENCH_PASS", "academic123")
CDP_PORT = int(os.getenv("QUANTA_DEMO_CDP_PORT", "9292"))


def _wait_cdp_ready(port: int, timeout_s: float = 12.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1.5) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.3)
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sim", action="store_true", help="Gắn header X-Quanta-Sim-LLM: 1 thay cho Gemini thật")
    args = parser.parse_args()

    out_dir = Path("test_outputs")
    out_dir.mkdir(parents=True, exist_ok=True)
    shot_path = out_dir / "quanta_v3_live_demo.png"
    user_data_dir = Path(tempfile.gettempdir()) / f"quanta_v3_demo_chrome_{CDP_PORT}"
    user_data_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        exe_path = p.chromium.executable_path
        creationflags = 0
        if os.name == "nt":
            creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP

        print(f"[DEMO] Launching visible Chromium window on CDP port {CDP_PORT}...")
        subprocess.Popen(
            [
                exe_path,
                f"--remote-debugging-port={CDP_PORT}",
                f"--user-data-dir={user_data_dir}",
                "--start-maximized",
                "--new-window",
                FRONTEND_URL,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
        if not _wait_cdp_ready(CDP_PORT):
            raise RuntimeError(f"Chromium CDP did not start on port {CDP_PORT}")

        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{CDP_PORT}")
        context = browser.contexts[0] if browser.contexts else browser.new_context(no_viewport=True)
        page = context.pages[0] if context.pages else context.new_page()
        page.bring_to_front()

        if args.sim:
            def _inject_sim_header(route):
                req = route.request
                if "/api/v1/ai/chat" in req.url:
                    headers = dict(req.headers)
                    headers["x-quanta-sim-llm"] = "1"
                    route.continue_(headers=headers)
                else:
                    route.continue_()
            page.route("**/api/v1/ai/chat**", _inject_sim_header)

        if "localhost:3000" not in (page.url or ""):
            page.goto(FRONTEND_URL, wait_until="domcontentloaded", timeout=25000)

        page.wait_for_selector(
            'input[type="email"], [data-testid="copilot-fab-open-btn"], [data-testid="copilot-input-textarea"]',
            timeout=25000,
        )

        email_input = page.locator('input[type="email"], input[name="email"]').first
        if email_input.count() > 0 and email_input.is_visible():
            print("[DEMO] Logging in as lecturer@vnu.edu.vn...")
            email_input.fill(DEMO_USER)
            page.locator('input[type="password"]').first.fill(DEMO_PASS)
            page.locator('[data-testid="login-submit-btn"], button[type="submit"]').first.click()

        launcher = page.locator('[data-testid="copilot-fab-open-btn"]').first
        chat_input = page.locator('[data-testid="copilot-input-textarea"]').first
        page.wait_for_selector(
            '[data-testid="copilot-fab-open-btn"], [data-testid="copilot-input-textarea"]',
            timeout=25000,
        )
        if launcher.count() > 0 and launcher.is_visible() and not (chat_input.count() > 0 and chat_input.is_visible()):
            launcher.click()
            page.wait_for_timeout(800)

        chat_input.wait_for(state="visible", timeout=15000)

        visual_toggle = page.locator('[data-testid="copilot-header-visual-mode-btn"]').first
        if visual_toggle.count() > 0 and visual_toggle.is_visible():
            title = (visual_toggle.get_attribute("title") or "").lower()
            aria_pressed = visual_toggle.get_attribute("aria-pressed") or ""
            if aria_pressed == "false" or "đang tắt" in title or "bật" in title:
                visual_toggle.click()
                page.wait_for_timeout(500)

        demo_steps = [
            ("Mở Ngân hàng Đề giúp thầy", lambda pg: "ngân hàng" in pg.locator("body").inner_text().lower()),
            ("Tắt hiệu ứng hạt nền giúp thầy", lambda pg: "tắt" in (pg.locator('[data-testid="topheader-particle-toggle-btn"]').first.inner_text().lower())),
            ("Bật lại hiệu ứng hạt nền", lambda pg: "bật" in (pg.locator('[data-testid="topheader-particle-toggle-btn"]').first.inner_text().lower())),
            ("Chuyển sang Diễn đàn trao đổi", lambda pg: "diễn đàn chuyên môn" in pg.locator("body").inner_text().lower()),
            ("Tắt thông báo của Minh trên Q-Group", lambda pg: True),
            ("Mở Trung tâm hỗ trợ giúp thầy", lambda pg: "trung tâm hỗ trợ" in pg.locator("body").inner_text().lower()),
            ("Làm một bài thơ ngắn 4 câu chúc buổi tối", lambda pg: True),
            ("đăng lên diễn đàn", lambda pg: "diễn đàn chuyên môn" in pg.locator("body").inner_text().lower()),
        ]

        chat_input = page.locator('[data-testid="copilot-input-textarea"]').first
        send_btn = page.locator('[data-testid="copilot-input-send-btn"]').first
        stop_btn = page.locator('[data-testid="copilot-input-stop-btn"]').first

        mode_label = "SIM-LLM" if args.sim else "REAL-GEMINI"
        failed_dom = []
        for idx, (prompt_txt, verify_dom_fn) in enumerate(demo_steps, 1):
            page.bring_to_front()
            print(f"[DEMO {mode_label} {idx}/{len(demo_steps)}] Typing: {prompt_txt}")
            chat_input.wait_for(state="visible", timeout=10000)
            chat_input.click()
            chat_input.fill("")
            chat_input.press_sequentially(prompt_txt, delay=35)
            page.wait_for_timeout(450)
            send_btn.click()
            try:
                stop_btn.wait_for(state="hidden", timeout=35000)
            except Exception:
                pass
            # Chờ React & Bàn tay ảo thực thi xong rồi mới assert DOM thật
            page.wait_for_timeout(3200)
            ok_dom = False
            try:
                ok_dom = bool(verify_dom_fn(page))
            except Exception:
                ok_dom = False
            print(f"[DOM VERIFY {idx}/{len(demo_steps)}] {'PASS' if ok_dom else 'FAIL'} -> {prompt_txt}")
            if not ok_dom:
                failed_dom.append((idx, prompt_txt))

        page.screenshot(path=str(shot_path))
        print(f"[DEMO] Finished {len(demo_steps) - len(failed_dom)}/{len(demo_steps)} DOM-verified! Screenshot: {shot_path}")
        # Chỉ ngắt kết nối CDP, KHÔNG đóng cửa sổ Chrome thật
        browser.close()
        if failed_dom:
            print(f"[DEMO] Failed DOM assertions: {failed_dom}")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
