# -*- coding: utf-8 -*-
"""Playwright E2E smoke test: public unauthenticated auth screens & Bloom Intro."""

from __future__ import annotations

import unittest

from playwright.sync_api import sync_playwright

try:
    from _e2e_harness import (
        E2EServer,
        attach_error_collectors,
        install_api_mocks,
        stub_realtime_websocket,
    )
except ImportError:
    from tests.e2e._e2e_harness import (
        E2EServer,
        attach_error_collectors,
        install_api_mocks,
        stub_realtime_websocket,
    )


class TestSmokePublicAndAuth(unittest.TestCase):
    server: E2EServer
    base_url: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = E2EServer()
        cls.base_url = cls.server.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.stop()

    def test_login_bloom_intro_once_and_switch_to_register(self) -> None:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()
            try:
                stub_realtime_websocket(page)
                install_api_mocks(page)
                console_errors, page_errors = attach_error_collectors(page)

                page.goto(self.base_url, wait_until="domcontentloaded")
                # Confirm zero WebGL canvas and zero gray skeleton pulse
                self.assertEqual(page.locator("canvas").count(), 0)
                self.assertEqual(page.locator(".animate-pulse").count(), 0)

                # Wait ~2.45s for Bloom & Dissolve intro to complete and unmount
                intro = page.locator('[data-auth-bloom-intro="active"]')
                intro.wait_for(state="hidden", timeout=5000)

                submit_btn = page.locator('[data-testid="login-submit-btn"]')
                submit_btn.wait_for(state="visible", timeout=10000)
                self.assertEqual(page.locator("canvas").count(), 0)
                self.assertEqual(page.locator(".animate-pulse").count(), 0)

                # Confirm core login controls are visible
                for testid in [
                    "login-email-input",
                    "login-password-input",
                    "login-submit-btn",
                    "login-go-register-btn",
                ]:
                    loc = page.locator(f'[data-testid="{testid}"]')
                    self.assertTrue(loc.is_visible(), f"Missing visible {testid}")

                # Reload same tab: intro must NOT replay
                page.reload(wait_until="domcontentloaded")
                submit_btn.wait_for(state="visible", timeout=10000)
                self.assertEqual(intro.count(), 0, "AuthBloomIntro must not replay after reload in same tab")

                # Navigate Login -> Register -> Login
                page.locator('[data-testid="login-go-register-btn"]').click()
                page.locator('[data-testid="register-main-screen"]').wait_for(state="visible", timeout=10000)
                self.assertTrue(page.locator('[data-testid="register-go-login-btn"]').is_visible())

                page.locator('[data-testid="register-go-login-btn"]').click()
                submit_btn.wait_for(state="visible", timeout=10000)

                self.assertEqual(page_errors, [], f"Unexpected pageerror(s): {page_errors}")
                self.assertEqual(console_errors, [], f"Unexpected console.error(s): {console_errors}")
            finally:
                context.close()
                browser.close()


if __name__ == "__main__":
    unittest.main()
