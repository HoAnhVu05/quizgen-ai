# -*- coding: utf-8 -*-
"""Playwright E2E smoke tests: Lecturer 4-step, Student Portal, and Admin Portal."""

from __future__ import annotations

import json
import unittest
from typing import Any, Dict, List

from playwright.sync_api import Route, sync_playwright

try:
    from _e2e_harness import (
        DEFAULT_ADMIN_CHARTS_PAYLOAD,
        E2EServer,
        attach_error_collectors,
        fulfill_json,
        inject_session,
        install_api_mocks,
        make_fake_jwt,
        route_dist_origin,
        stub_realtime_websocket,
    )
except ImportError:
    from tests.e2e._e2e_harness import (
        DEFAULT_ADMIN_CHARTS_PAYLOAD,
        E2EServer,
        attach_error_collectors,
        fulfill_json,
        inject_session,
        install_api_mocks,
        make_fake_jwt,
        route_dist_origin,
        stub_realtime_websocket,
    )

SHARED_DOC_ID = "doc-shared-other"
MOODLE_PLACEHOLDER = "https://courses.ut.edu.vn hoặc https://moodle-demo.hoanhvu.id.vn"

SAMPLE_SHARED_DOC: Dict[str, Any] = {
    "id": SHARED_DOC_ID,
    "name": "Giao_Trinh_CTDL_Shared.pdf",
    "size": "2.4 MB",
    "total_pages": 120,
    "chapters_count": 6,
    "status": "ready",
    "is_shared": True,
    "sharing_scope": "department",
    "is_owner": False,
    "user_id": "usr-other-lecturer",
    "author_name": "TS. Nguyễn Văn B",
    "subject": "Cấu trúc dữ liệu",
    "major": "CNTT",
    "faculty": "Khoa CNTT",
    "uploaded_at": "2026-12-01T08:00:00Z",
    "version_number": 1,
    "version_count": 1,
}

SAMPLE_QUESTIONS: List[Dict[str, Any]] = [
    {
        "id": "q-e2e-1",
        "question": "Độ phức tạp thời gian trung bình của QuickSort là gì?",
        "content": "Độ phức tạp thời gian trung bình của QuickSort là gì?",
        "chapter": "Chương 1: Sắp xếp",
        "textbookName": "Giao_Trinh_CTDL_Shared.pdf",
        "options": ["O(n)", "O(n log n)", "O(n^2)", "O(log n)"],
        "correctAnswer": "B",
        "correct_answer": "B",
        "bloomLevel": "Thông hiểu",
        "status": "approved",
        "subject": "Cấu trúc dữ liệu",
        "type": "mcq",
        "confidence": 0.92,
        "pageRef": 12,
        "citation": "QuickSort đạt độ phức tạp trung bình O(n log n).",
        "explanation": "QuickSort đạt O(n log n) ở trường hợp trung bình.",
    }
]


def _lecturer_user() -> Dict[str, Any]:
    return {
        "id": "usr-lec-e2e",
        "email": "lecturer.e2e@uth.edu.vn",
        "fullName": "TS. Trần Thị E2E",
        "role": "lecturer",
        "planTier": "PRO_MONTH",
        "department": "CNTT",
        "university": "UTH",
    }


def _lecturer_api_handler(route: Route, path: str, query: str) -> bool:
    if path.endswith(f"/documents/{SHARED_DOC_ID}/versions"):
        fulfill_json(
            route,
            {
                "canSetDefault": False,
                "versions": [
                    {
                        "id": SHARED_DOC_ID,
                        "name": SAMPLE_SHARED_DOC["name"],
                        "size": SAMPLE_SHARED_DOC["size"],
                        "totalPages": 120,
                        "chaptersCount": 6,
                        "status": "ready",
                        "isShared": True,
                        "sharingScope": "department",
                        "isOwner": False,
                        "isActiveVersion": True,
                        "versionNumber": 1,
                        "uploadedAt": "2026-12-01T08:00:00Z",
                    }
                ],
            },
        )
        return True
    if path.endswith("/documents/documents"):
        if "scope=shared" in query:
            extras = [
                {**SAMPLE_SHARED_DOC, "id": f"doc-shared-extra-{i}", "name": f"Giao_Trinh_Mau_{i}.pdf"}
                for i in range(1, 5)
            ]
            fulfill_json(route, [SAMPLE_SHARED_DOC, *extras])
        else:
            fulfill_json(route, [])
        return True
    if path.endswith("/exams/questions") or path.endswith("/questions"):
        fulfill_json(route, SAMPLE_QUESTIONS)
        return True
    if path.endswith("/exams/saved") or path.endswith("/exams"):
        fulfill_json(route, [])
        return True
    return False


class TestSmokeCoreFlows(unittest.TestCase):
    server: E2EServer
    base_url: str

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = E2EServer()
        cls.base_url = cls.server.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.stop()

    def test_lecturer_4_steps_shared_doc_guard_and_moodle_modal(self) -> None:
        user = _lecturer_user()
        token = make_fake_jwt(user["email"], user["role"], user["id"])
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()
            try:
                stub_realtime_websocket(page)
                inject_session(page, user, token)
                page.add_init_script(
                    f"localStorage.setItem('quizgen_questions_{user['id']}', {json.dumps(json.dumps(SAMPLE_QUESTIONS))});"
                )
                install_api_mocks(page, user=user, custom_handler=_lecturer_api_handler)
                console_errors, page_errors = attach_error_collectors(page)

                page.goto(self.base_url, wait_until="domcontentloaded")
                page.locator('[data-testid="nav-upload-btn"]').wait_for(state="visible", timeout=15000)

                # Dashboard: duplicate view-more button removed; open-btn navigates straight to Shared Library tab
                page.locator('[data-testid="dashboard-library-open-btn"]').wait_for(state="visible", timeout=10000)
                self.assertEqual(
                    page.locator('[data-testid="dashboard-library-view-more-btn"]').count(),
                    0,
                    "Duplicate dashboard-library-view-more-btn must be removed.",
                )
                page.locator('[data-testid="dashboard-library-open-btn"]').click()
                page.locator(f'[data-testid="textbook-library-card-{SHARED_DOC_ID}"]').wait_for(state="visible", timeout=10000)
                page.locator(f'[data-testid="textbook-library-lineage-btn-{SHARED_DOC_ID}"]').click()
                page.locator('[data-testid="textbook-lineage-modal"]').wait_for(state="visible", timeout=10000)
                page.wait_for_timeout(300)
                self.assertEqual(
                    page.locator(f'[data-testid="textbook-lineage-download-btn-{SHARED_DOC_ID}"]').count(),
                    0,
                    "Shared doc owned by another lecturer must hide download button.",
                )
                page.locator('[data-testid="textbook-lineage-close-btn"]').click()

                # Step 2: Sinh đề Bloom
                page.locator('[data-testid="nav-generate-btn"]').click()
                page.wait_for_timeout(400)

                # Step 3: Đối soát
                page.locator('[data-testid="nav-review-btn"]').click()
                page.wait_for_timeout(400)

                # Step 4: Ngân hàng đề -> open MoodlePushModal
                page.locator('[data-testid="nav-bank-btn"]').click()
                page.locator('[data-testid="qbank-main-workspace"]').wait_for(state="visible", timeout=10000)
                page.locator('[data-testid="qbank-header-export-menu-btn"]').click()
                page.locator('[data-testid="qbank-header-push-moodle-btn"]').click()
                page.locator('[data-testid="qbank-moodle-push-modal"]').wait_for(state="visible", timeout=10000)
                url_input = page.locator('[data-testid="qbank-moodle-url-input"]')
                self.assertEqual(url_input.get_attribute("placeholder"), MOODLE_PLACEHOLDER)

                self.assertEqual(page_errors, [], f"Unexpected pageerror(s): {page_errors}")
                self.assertEqual(console_errors, [], f"Unexpected console.error(s): {console_errors}")
            finally:
                context.close()
                browser.close()

    def test_moodle_url_empty_on_production_origin(self) -> None:
        user = _lecturer_user()
        token = make_fake_jwt(user["email"], user["role"], user["id"])
        prod_origin = "https://quizgenai.hoanhvu.id.vn"
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()
            try:
                route_dist_origin(page, prod_origin)
                stub_realtime_websocket(page)
                inject_session(page, user, token)
                install_api_mocks(page, user=user, custom_handler=_lecturer_api_handler)
                console_errors, page_errors = attach_error_collectors(page)

                page.goto(prod_origin, wait_until="domcontentloaded")
                page.locator('[data-testid="nav-bank-btn"]').wait_for(state="visible", timeout=15000)
                page.locator('[data-testid="nav-bank-btn"]').click()
                page.locator('[data-testid="qbank-main-workspace"]').wait_for(state="visible", timeout=10000)
                page.locator('[data-testid="qbank-header-export-menu-btn"]').click()
                page.locator('[data-testid="qbank-header-push-moodle-btn"]').click()
                url_input = page.locator('[data-testid="qbank-moodle-url-input"]')
                url_input.wait_for(state="visible", timeout=10000)
                self.assertEqual(url_input.input_value(), "")
                self.assertEqual(url_input.get_attribute("placeholder"), MOODLE_PLACEHOLDER)

                self.assertEqual(page_errors, [], f"Unexpected pageerror(s): {page_errors}")
                self.assertEqual(console_errors, [], f"Unexpected console.error(s): {console_errors}")
            finally:
                context.close()
                browser.close()

    def test_student_portal_smoke(self) -> None:
        user = {
            "id": "usr-stu-e2e",
            "email": "student.e2e@uth.edu.vn",
            "fullName": "Nguyễn Sinh Viên E2E",
            "role": "student",
            "planTier": "FREE",
        }
        token = make_fake_jwt(user["email"], user["role"], user["id"])
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()
            try:
                stub_realtime_websocket(page)
                inject_session(page, user, token)
                install_api_mocks(page, user=user)
                console_errors, page_errors = attach_error_collectors(page)

                page.goto(self.base_url, wait_until="domcontentloaded")
                page.locator('[data-testid="nav-student-overview-btn"]').wait_for(state="visible", timeout=15000)
                page.locator('[data-testid="nav-student-groups-btn"]').click()
                page.wait_for_timeout(400)

                self.assertEqual(page_errors, [], f"Unexpected pageerror(s): {page_errors}")
                self.assertEqual(console_errors, [], f"Unexpected console.error(s): {console_errors}")
            finally:
                context.close()
                browser.close()

    def test_admin_portal_smoke(self) -> None:
        user = {
            "id": "usr-adm-e2e",
            "email": "admin.e2e@uth.edu.vn",
            "fullName": "Admin E2E",
            "role": "admin",
            "planTier": "ENTERPRISE",
        }
        token = make_fake_jwt(user["email"], user["role"], user["id"])

        def _admin_handler(route: Route, path: str, _query: str) -> bool:
            if "/admin/analytics/dashboard-charts" in path:
                fulfill_json(route, DEFAULT_ADMIN_CHARTS_PAYLOAD)
                return True
            if "/admin/dashboard" in path or "/admin/stats" in path or "/admin/overview" in path:
                fulfill_json(route, {"total_users": 10, "total_documents": 5, "total_exams": 3, "services": []})
                return True
            if "/admin/users" in path:
                fulfill_json(route, {"items": [], "users": [], "total": 0})
                return True
            if "/admin/documents" in path or "/admin/exams" in path:
                fulfill_json(route, {"items": [], "total": 0})
                return True
            return False

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()
            try:
                stub_realtime_websocket(page)
                inject_session(page, user, token)
                install_api_mocks(page, user=user, custom_handler=_admin_handler)
                console_errors, page_errors = attach_error_collectors(page)

                page.goto(self.base_url, wait_until="domcontentloaded")
                page.locator('[data-testid="nav-admin-overview-btn"]').wait_for(state="visible", timeout=15000)
                # Verify Hiệu ứng quick theme modal stays open (no ErrorBoundary remount storm)
                page.locator('[data-testid="topheader-admin-themes-btn"]').click()
                page.locator('[data-testid="admin-quick-theme-modal"]').wait_for(state="visible", timeout=5000)
                page.wait_for_timeout(500)
                self.assertTrue(
                    page.locator('[data-testid="admin-quick-theme-modal"]').is_visible(),
                    "Admin QuickThemeModal must stay open without remounting.",
                )
                page.locator('[data-testid="admin-quick-theme-close-btn"]').click()
                page.locator('[data-testid="nav-admin-users-btn"]').click()
                page.wait_for_timeout(400)
                page.locator('[data-testid="nav-admin-exams-btn"]').click()
                page.wait_for_timeout(400)

                self.assertEqual(page_errors, [], f"Unexpected pageerror(s): {page_errors}")
                self.assertEqual(console_errors, [], f"Unexpected console.error(s): {console_errors}")
            finally:
                context.close()
                browser.close()


if __name__ == "__main__":
    unittest.main()
