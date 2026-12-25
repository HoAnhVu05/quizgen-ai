# -*- coding: utf-8 -*-
"""
Tầng 2 Integration Test (Real FastAPI + Real SQLite/JSON Store, 0% Mock HTTP Response):
Kiểm chứng toàn bộ 23 tools & OpenAPI Bridge chạy trực tiếp qua `httpx.ASGITransport(app=...)`
trên cả 6 microservice thật (`auth`, `document`, `exam`, `payment`, `support`, `student`).
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

AI_SVC = str(Path(__file__).resolve().parents[2] / "services" / "ai-service")
AI_SRC = str(Path(__file__).resolve().parents[2] / "services" / "ai-service" / "src")
for _p in (AI_SRC, AI_SVC):
    if _p not in sys.path:
        sys.path.insert(0, _p)
TEST_DIR = str(Path(__file__).resolve().parent)
if TEST_DIR not in sys.path:
    sys.path.insert(0, TEST_DIR)

from _quanta_real_http_harness import QuantaRealServicesHarness
from quanta_v3.openapi_bridge import OpenAPIToolBridge
from quanta_v3.tools_catalog import execute_v3_tool


class TestQuantaV3RealHttpIntegration(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.h = QuantaRealServicesHarness().start()
        self.lec_ctx = {
            "userId": "usr-lec-001",
            "userEmail": "gv1@uth.edu.vn",
            "userName": "TS. Hồ Anh Vũ",
            "userRole": "head_of_department",
            "currentScreen": "dashboard",
        }
        self.adm_ctx = {
            "userId": "usr-adm-001",
            "userEmail": "admin@uth.edu.vn",
            "userName": "Admin UTH",
            "userRole": "admin",
            "currentScreen": "upload",
        }

    async def asyncTearDown(self) -> None:
        self.h.stop()

    async def test_01_six_fixed_http_bugs_end_to_end(self) -> None:
        # 1. revoke_sessions without refreshToken -> MUST NOT fail with HTTP 422
        r_rev = await execute_v3_tool("account.manage", {"action": "revoke_sessions"}, self.lec_ctx, "Đăng xuất thiết bị khác")
        self.assertTrue(r_rev["ok"], r_rev)

        # 2. account.manage(update_profile, email=...) -> persists email in auth.db
        r_prof = await execute_v3_tool("account.manage", {"action": "update_profile", "email": "gv1@uth.edu.vn", "faculty": "Khoa Cơ Khí"}, self.lec_ctx, "Cập nhật email & khoa")
        self.assertTrue(r_prof["ok"], r_prof)
        self.assertEqual(r_prof["v3_command"]["params"].get("faculty"), "Khoa Cơ Khí")

        # 3. exam.export sends config.examStandard & config.exportPartScope to real /exams/export
        captured_configs = []
        exam_mod = self.h.modules["exam"]
        for route in exam_mod.app.routes:
            if getattr(route, "path", None) == "/exams/export" and "POST" in (getattr(route, "methods", None) or set()):
                orig_ep = route.endpoint
                def _spy_export(*args, _orig=orig_ep, **kwargs):
                    req_obj = kwargs.get("req")
                    if req_obj is not None:
                        captured_configs.append(dict(req_obj.config or {}))
                    return _orig(*args, **kwargs)
                import functools
                functools.update_wrapper(_spy_export, orig_ep)
                route.endpoint = _spy_export
                route.dependant.call = _spy_export
        r_exp = await execute_v3_tool(
            "exam.export",
            {"examId": "ex-1", "format": "docx", "examStandard": "THPT_2025", "partScope": "separate_sheets"},
            self.lec_ctx,
            "Xuất đề chuẩn THPT 2025 tách phần",
        )
        self.assertTrue(r_exp["ok"], r_exp)
        self.assertTrue(r_exp.get("url", "").startswith("/api/v1/ai/chat/exports/"), r_exp)
        self.assertTrue(captured_configs, "Real /exams/export endpoint was not invoked")
        self.assertEqual(captured_configs[0].get("examStandard"), "THPT_2025")
        self.assertEqual(captured_configs[0].get("exportPartScope"), "separate_sheets")

        # 4. doc.manage(share) with sharingScope='public'/'private' updates is_shared in real docs.db
        r_sh_pub = await execute_v3_tool("doc.manage", {"action": "share", "documentId": "doc-ready", "sharingScope": "public"}, self.lec_ctx, "Chia sẻ công khai")
        self.assertTrue(r_sh_pub["ok"], r_sh_pub)
        with self.h.modules["doc_db"].SessionLocal() as db:
            d = db.query(self.h.modules["doc_models"].DocumentDB).filter_by(id="doc-ready").first()
            self.assertEqual(d.is_shared, 1)
            self.assertEqual(d.sharing_scope, "public")
        r_sh_priv = await execute_v3_tool("doc.manage", {"action": "share", "documentId": "doc-ready", "sharingScope": "private"}, self.lec_ctx, "Thu hồi chia sẻ")
        self.assertTrue(r_sh_priv["ok"], r_sh_priv)
        with self.h.modules["doc_db"].SessionLocal() as db:
            d = db.query(self.h.modules["doc_models"].DocumentDB).filter_by(id="doc-ready").first()
            self.assertEqual(d.is_shared, 0)

        # 5. billing.read(list_tickets, status=...) & (list_plans, plan_code=...)
        r_tks = await execute_v3_tool("billing.read", {"action": "list_tickets", "status": "OPEN"}, self.lec_ctx, "Xem ticket đang mở")
        self.assertTrue(r_tks["ok"], r_tks)
        self.assertEqual(len(r_tks["items"]), 1)
        self.assertEqual(r_tks["items"][0]["status"], "OPEN")

        r_plans = await execute_v3_tool("billing.read", {"action": "list_plans", "plan_code": "PRO_MONTH"}, self.lec_ctx, "Xem gói PRO_MONTH")
        self.assertTrue(r_plans["ok"], r_plans)
        self.assertEqual(len(r_plans["items"]), 1)
        self.assertEqual(r_plans["items"][0]["code"], "PRO_MONTH")

        # 6. payment.manage(validate_voucher, plan_code='PRO_MONTH') resolves plan_id and discounts non-zero amount
        r_vch = await execute_v3_tool("payment.manage", {"action": "validate_voucher", "code": "SALE20", "plan_code": "PRO_MONTH"}, self.lec_ctx, "Kiểm tra voucher")
        self.assertTrue(r_vch["ok"], r_vch)
        self.assertGreater(r_vch["voucher"]["original_amount_vnd"], 0)
        self.assertLess(r_vch["voucher"]["final_amount_vnd"], r_vch["voucher"]["original_amount_vnd"])

    async def test_02_silent_failure_guards_and_social_actions(self) -> None:
        # Silent failure guards (must return ok=False instead of HTTP 200 false success)
        r_inv = await execute_v3_tool("qgroup.group", {"action": "join", "joinCode": "INVITE1"}, self.lec_ctx, "Vào nhóm riêng tư")
        self.assertFalse(r_inv["ok"])
        self.assertEqual(r_inv["error"], "QGROUP_INVITE_ONLY")

        r_rj = await execute_v3_tool("qgroup.group", {"action": "respond_join", "groupId": "qg-owned", "requestId": "req-missing", "decision": "approve"}, self.lec_ctx, "Duyệt nhầm")
        self.assertFalse(r_rj["ok"])

        r_pm1 = await execute_v3_tool("qgroup.chatManage", {"action": "pin_message", "targetId": "qg-owned", "messageId": "qgmsg-1", "pinned": True}, self.lec_ctx, "Ghim tin nhắn")
        self.assertTrue(r_pm1["ok"], r_pm1)
        self.assertTrue(r_pm1["v3_command"]["params"]["isPinned"])
        r_pm2 = await execute_v3_tool("qgroup.chatManage", {"action": "pin_message", "targetId": "qg-owned", "messageId": "qgmsg-1", "pinned": True}, self.lec_ctx, "Đảm bảo vẫn ghim")
        self.assertTrue(r_pm2["ok"], r_pm2)
        self.assertTrue(r_pm2["v3_command"]["params"]["isPinned"])
        r_pm_miss = await execute_v3_tool("qgroup.chatManage", {"action": "pin_message", "targetId": "qg-owned", "messageId": "missing-msg", "pinned": True}, self.lec_ctx, "Ghim thiếu")
        self.assertFalse(r_pm_miss["ok"])

        r_fr_dup = await execute_v3_tool("qgroup.friend", {"action": "send_request", "targetEmail": "friend1@uth.edu.vn", "message": "Chào bạn"}, self.lec_ctx, "Kết bạn lại")
        self.assertFalse(r_fr_dup["ok"])
        self.assertEqual(r_fr_dup["error"], "ALREADY_FRIENDS")

        r_fr_new = await execute_v3_tool("qgroup.friend", {"action": "send_request", "targetEmails": ["c1@uth.edu.vn", "c2@uth.edu.vn"], "message": "Kết nối nhé"}, self.lec_ctx, "Kết bạn hàng loạt")
        self.assertTrue(r_fr_new["ok"], r_fr_new)
        fr_saved = json.loads(self.h.modules["doc_sh"].FRIEND_REQUESTS_FILE.read_text(encoding="utf-8"))
        self.assertTrue(any(r.get("targetEmail") == "c1@uth.edu.vn" and r.get("message") == "Kết nối nhé" for r in fr_saved))

        # Forum edit_comment
        r_ec = await execute_v3_tool("forum.managePost", {"operation": "edit_comment", "postId": "fp-1", "commentId": "cmt-1", "content": "Bình luận đã cập nhật"}, self.lec_ctx, "Sửa bình luận")
        self.assertTrue(r_ec["ok"], r_ec)
        posts_saved = json.loads(self.h.modules["doc_sh"].FORUM_POSTS_FILE.read_text(encoding="utf-8"))
        self.assertEqual(posts_saved[0]["comments"][0]["content"], "Bình luận đã cập nhật")

        # Q-Group chat message actions + group member/owner/invitation actions
        self.assertTrue((await execute_v3_tool("qgroup.chatManage", {"action": "edit_message", "targetId": "qg-owned", "messageId": "qgmsg-1", "content": "Tin đã sửa"}, self.lec_ctx, "Sửa tin"))["ok"])
        self.assertTrue((await execute_v3_tool("qgroup.chatManage", {"action": "react_message", "targetId": "qg-owned", "messageId": "qgmsg-1", "emoji": "👍"}, self.lec_ctx, "Thả tim"))["ok"])
        self.assertTrue((await execute_v3_tool("qgroup.chatManage", {"action": "recall_message", "targetId": "qg-owned", "messageId": "qgmsg-1"}, self.lec_ctx, "Thu hồi"))["ok"])
        self.assertTrue((await execute_v3_tool("qgroup.chatManage", {"action": "delete_message", "targetId": "qg-owned", "messageId": "qgmsg-1"}, self.lec_ctx, "Xóa tin"))["ok"])
        self.assertTrue((await execute_v3_tool("qgroup.group", {"action": "add_member", "groupId": "qg-owned", "targetEmails": ["added1@uth.edu.vn"]}, self.lec_ctx, "Thêm TV"))["ok"])
        self.assertTrue((await execute_v3_tool("qgroup.group", {"action": "kick_member", "groupId": "qg-owned", "targetEmail": "added1@uth.edu.vn"}, self.lec_ctx, "Loại TV"))["ok"])
        self.assertTrue((await execute_v3_tool("qgroup.group", {"action": "respond_invitation", "invitationId": "inv-1", "decision": "accept"}, self.lec_ctx, "Nhận lời mời"))["ok"])
        self.assertTrue((await execute_v3_tool("qgroup.group", {"action": "transfer_owner", "groupId": "qg-owned", "targetEmail": "colleague1@uth.edu.vn"}, self.lec_ctx, "Chuyển quyền"))["ok"])

    async def test_03_bank_doc_and_study_group_actions(self) -> None:
        # Exam Bank actions
        r_cq = await execute_v3_tool("exam.reviewAction", {"reviewAction": "create_question", "targetScreen": "bank", "subject": "Sức bền", "questionData": {"question": "Đơn vị ứng suất?", "options": [{"id": "A", "label": "A", "text": "MPa"}], "correctAnswerId": "A"}}, self.lec_ctx, "Tạo câu hỏi")
        self.assertTrue(r_cq["ok"], r_cq)
        new_qid = r_cq["id"]
        self.assertTrue((await execute_v3_tool("exam.reviewAction", {"reviewAction": "patch_question", "targetScreen": "bank", "questionId": new_qid, "patch": {"explanation": "1 MPa = 1 N/mm2"}}, self.lec_ctx, "Sửa câu hỏi"))["ok"])
        r_var = await execute_v3_tool("exam.reviewAction", {"reviewAction": "generate_variants", "examId": "ex-1", "codeCount": 2}, self.lec_ctx, "Trộn 2 mã đề")
        self.assertTrue(r_var["ok"], r_var)
        self.assertEqual(len(r_var["items"]), 2)
        # Assign exam with openAt/closeAt/maxAttempts BEFORE delete_exam removes ex-1
        r_asg = await execute_v3_tool(
            "studyGroup.manage",
            {
                "action": "assign_exam",
                "groupId": "sg-1",
                "examId": "ex-1",
                "title": "Kiểm tra cuối kỳ",
                "mode": "practice",
                "openAt": "2026-12-25T08:00:00Z",
                "closeAt": "2026-12-30T23:59:00Z",
                "maxAttempts": 2,
                "durationMinutes": 45,
            },
            self.lec_ctx,
            "Giao đề cho lớp",
        )
        self.assertTrue(r_asg["ok"], r_asg)
        with self.h.modules["stu_db"].SessionLocal() as db:
            new_asg = db.query(self.h.modules["stu_models"].StudyAssignmentDB).filter_by(id=r_asg["id"]).first()
            self.assertIsNotNone(new_asg)
            self.assertEqual(new_asg.max_attempts, 2)
            self.assertIsNotNone(new_asg.open_at)
            self.assertIsNotNone(new_asg.close_at)

        self.assertTrue((await execute_v3_tool("exam.reviewAction", {"reviewAction": "delete_question", "targetScreen": "bank", "questionId": new_qid, "note": "Không dùng"}, self.lec_ctx, "Xóa câu hỏi"))["ok"])
        self.assertTrue((await execute_v3_tool("exam.reviewAction", {"reviewAction": "delete_exam", "examId": "ex-1"}, self.lec_ctx, "Xóa đề"))["ok"])
        with self.h.modules["exam_db"].SessionLocal() as db:
            self.assertIsNone(db.query(self.h.modules["exam_models"].ExamDB).filter_by(id="ex-1").first())

        # Document actions
        self.assertTrue((await execute_v3_tool("doc.manage", {"action": "confirm_ocr", "documentId": "doc-ocr", "ocrAction": "cancel"}, self.lec_ctx, "Hủy OCR"))["ok"])
        r_canc = await execute_v3_tool("doc.manage", {"action": "cancel_ocr", "documentId": "doc-extract"}, self.lec_ctx, "Dừng xử lý")
        self.assertTrue(r_canc["ok"], r_canc)
        self.assertTrue((await execute_v3_tool("doc.manage", {"action": "set_default_version", "documentId": "doc-ready", "versionId": "doc-ready"}, self.lec_ctx, "Đặt bản mặc định"))["ok"])
        self.assertTrue((await execute_v3_tool("doc.manage", {"action": "report", "documentId": "doc-ready", "category": "font_or_math_error", "reason": "Lỗi công thức trang 2"}, self.lec_ctx, "Báo cáo lỗi"))["ok"])
        self.assertTrue((await execute_v3_tool("doc.manage", {"action": "appeal", "documentId": "doc-quar", "reason": "Đây là giáo trình học thuật chuẩn của bộ môn."}, self.lec_ctx, "Khiếu nại"))["ok"])
        self.assertTrue((await execute_v3_tool("doc.manage", {"action": "approve_hod", "documentId": "doc-ready", "isApproved": True}, self.lec_ctx, "Duyệt HOD"))["ok"])
        with mock.patch.object(self.h.modules["document"], "extract_textbook_metadata_with_ai", return_value={"subject": "Sức bền vật liệu", "major": "Cơ khí", "faculty": "CNTT", "university": "UTH", "academicLevel": "Đại học"}):
            self.assertTrue((await execute_v3_tool("doc.manage", {"action": "analyze_metadata", "documentId": "doc-ready"}, self.lec_ctx, "Gắn nhãn AI"))["ok"])
        self.assertTrue((await execute_v3_tool("doc.manage", {"action": "retry", "documentId": "doc-cancelled"}, self.lec_ctx, "Chạy lại"))["ok"])
        r_reproc = await execute_v3_tool("doc.manage", {"action": "reprocess", "documentId": "doc-v2", "mode": "font"}, self.adm_ctx, "Xử lý lại font")
        self.assertTrue(r_reproc["ok"], r_reproc)

        # StudyGroup list + manage (assign_exam above also posted 1 assignment message -> >= 2 messages)
        self.assertGreaterEqual(len((await execute_v3_tool("studyGroup.list", {"scope": "messages", "groupId": "sg-1"}, self.lec_ctx, "Tin nhắn lớp"))["items"]), 2)
        self.assertTrue((await execute_v3_tool("studyGroup.list", {"scope": "live_monitor", "assignmentId": "asg-1"}, self.lec_ctx, "Giám sát thi"))["ok"])
        self.assertTrue((await execute_v3_tool("studyGroup.list", {"scope": "attempt_review", "attemptId": "att-1"}, self.lec_ctx, "Xem bài làm"))["ok"])

        self.assertTrue((await execute_v3_tool("studyGroup.manage", {"action": "member_action", "groupId": "sg-1", "studentEmail": "sv1@uth.edu.vn", "memberAction": "approve"}, self.lec_ctx, "Duyệt SV qua email"))["ok"])
        self.assertTrue((await execute_v3_tool("studyGroup.manage", {"action": "pin", "groupId": "sg-1"}, self.lec_ctx, "Ghim lớp"))["ok"])
        self.assertTrue((await execute_v3_tool("studyGroup.manage", {"action": "archive", "groupId": "sg-1"}, self.lec_ctx, "Lưu trữ lớp"))["ok"])
        self.assertTrue((await execute_v3_tool("studyGroup.manage", {"action": "join_as_lecturer", "joinCode": "CL2026"}, self.lec_ctx, "Tham gia đồng giảng"))["ok"])
        self.assertTrue((await execute_v3_tool("studyGroup.manage", {"action": "grade_manual", "attemptId": "att-1", "questionId": "q-1", "score": 8.5, "comment": "Tốt"}, self.lec_ctx, "Chấm tự luận"))["ok"])
        self.assertTrue((await execute_v3_tool("studyGroup.manage", {"action": "lock_attempt", "attemptId": "att-1"}, self.lec_ctx, "Khóa bài làm"))["ok"])
        self.assertTrue((await execute_v3_tool("studyGroup.manage", {"action": "pin_message", "groupId": "sg-1", "messageId": "sgmsg-1", "pinned": True}, self.lec_ctx, "Ghim tin nhắn lớp"))["ok"])
        self.assertTrue((await execute_v3_tool("studyGroup.manage", {"action": "edit_message", "groupId": "sg-1", "messageId": "sgmsg-1", "content": "Chào lớp cập nhật"}, self.lec_ctx, "Sửa tin nhắn lớp"))["ok"])
        self.assertTrue((await execute_v3_tool("studyGroup.manage", {"action": "react_message", "groupId": "sg-1", "messageId": "sgmsg-1", "emoji": "🔥"}, self.lec_ctx, "Thả react"))["ok"])
        self.assertTrue((await execute_v3_tool("studyGroup.manage", {"action": "delete_message", "groupId": "sg-1", "messageId": "sgmsg-1"}, self.lec_ctx, "Xóa tin nhắn lớp"))["ok"])

    async def test_04_openapi_bridge_real_fastapi_execution(self) -> None:
        bridge = OpenAPIToolBridge(
            service_urls={
                "auth": "http://127.0.0.1:8001",
                "document": "http://127.0.0.1:8002",
                "exam": "http://127.0.0.1:8005",
                "payment": "http://127.0.0.1:8007",
                "support": "http://127.0.0.1:8008",
                "student": "http://127.0.0.1:8009",
            },
            discovery_timeout=5.0,
            exec_timeout=5.0,
        )
        # Step 7 contract: mọi route quanta_tool trên 6 microservice đã được Atomic V3_TOOLS bao phủ hoàn toàn
        await bridge.discover_tools(force_refresh=True)
        self.assertEqual(bridge.list_discovered_tools(), [])

        # Kiểm chứng cả 14 route thực qua Atomic V3_TOOLS trên FastAPI + SQLite thật
        r_sum = await execute_v3_tool("doc.list", {"scope": "dashboard_summary"}, self.lec_ctx, "Tổng quan giáo trình")
        self.assertTrue(r_sum["ok"], r_sum)
        self.assertGreater((r_sum.get("summary") or {}).get("stats", {}).get("textbooksIndexed", 0), 0, r_sum)
        self.assertTrue((await execute_v3_tool("doc.list", {"scope": "versions", "document_id": "doc-ready"}, self.lec_ctx, "Phiên bản tài liệu"))["ok"])
        self.assertTrue((await execute_v3_tool("doc.list", {"scope": "preflight", "document_id": "doc-ready"}, self.lec_ctx, "Kiểm tra tiền xử lý"))["ok"])
        self.assertTrue((await execute_v3_tool("doc.list", {"scope": "upload_guard"}, self.lec_ctx, "Trạng thái upload guard"))["ok"])

        # Exam analytics / activities / audit-logs qua Atomic exam.list
        self.assertTrue((await execute_v3_tool("exam.list", {"scope": "dashboard"}, self.lec_ctx, "Thống kê tổng quan đề"))["ok"])
        self.assertTrue((await execute_v3_tool("exam.list", {"scope": "analytics"}, self.lec_ctx, "Phân tích đề thi"))["ok"])
        self.assertTrue((await execute_v3_tool("exam.list", {"scope": "activities"}, self.lec_ctx, "Hoạt động gần đây"))["ok"])
        self.assertTrue((await execute_v3_tool("exam.list", {"scope": "audit_logs", "question_id": "q-1"}, self.lec_ctx, "Nhật ký kiểm duyệt câu hỏi"))["ok"])

        # Support ticket reply/status/feedback/faq_vote qua Atomic support.prepareTicket
        r_msg_empty = await execute_v3_tool("support.prepareTicket", {"mode": "reply", "ticket_id": "tk-1"}, self.lec_ctx, "Trả lời phiếu")
        self.assertFalse(r_msg_empty["ok"])
        self.assertEqual(r_msg_empty["error"], "MISSING_REPLY_MESSAGE", r_msg_empty)

        r_msg_ok = await execute_v3_tool("support.prepareTicket", {"mode": "reply", "ticket_id": "tk-1", "message": "Gửi thêm thông tin", "is_internal_note": True}, self.lec_ctx, "Trả lời phiếu")
        self.assertTrue(r_msg_ok["ok"], r_msg_ok)
        self.assertFalse((r_msg_ok.get("reply") or {}).get("is_internal_note"))

        self.assertTrue((await execute_v3_tool("support.prepareTicket", {"mode": "update_status", "ticket_id": "tk-1", "status": "RESOLVED"}, self.adm_ctx, "Cập nhật trạng thái phiếu"))["ok"])
        self.assertTrue((await execute_v3_tool("support.prepareTicket", {"mode": "feedback", "ticket_id": "tk-1", "rating": 5, "comment": "Nhanh"}, self.lec_ctx, "Đánh giá CSAT"))["ok"])
        self.assertTrue((await execute_v3_tool("support.prepareTicket", {"mode": "faq_vote", "article_id": "faq-art-1", "helpful": True}, self.lec_ctx, "Bình chọn FAQ"))["ok"])

        # Payment auto-detect (chưa chuyển khoản thật -> HTTP 400 sạch) & Student preview
        r_ad = await execute_v3_tool("payment.manage", {"action": "auto_detect", "order_id": "ord-1"}, self.lec_ctx, "Đối soát thanh toán ord-1")
        self.assertFalse(r_ad["ok"])
        self.assertIn("400", str(r_ad.get("error") or ""), r_ad)
        self.assertTrue((await execute_v3_tool("studyGroup.list", {"scope": "preview", "joinCode": "SB2026"}, self.lec_ctx, "Xem trước lớp SB2026"))["ok"])

        # Đồng thời giữ test cơ chế OpenAPIToolBridge trên FastAPI thật khi tạm bỏ lọc ATOMIC_HANDLED_ROUTES
        with mock.patch("quanta_v3.openapi_bridge._is_atomic_handled_route", return_value=False):
            await bridge.discover_tools(force_refresh=True)
        by_route = {(s["serviceName"], s["method"], s["path"]): s["toolName"] for s in bridge.list_discovered_tools()}
        self.assertIn(("document", "GET", "/documents/dashboard/summary"), by_route)
        self.assertIn(("support", "POST", "/tickets/{ticket_id}/messages"), by_route)
        r_oa_sum = await bridge.execute_tool(by_route[("document", "GET", "/documents/dashboard/summary")], {}, self.lec_ctx)
        self.assertTrue(r_oa_sum["ok"], r_oa_sum)
        r_oa_msg = await bridge.execute_tool(by_route[("support", "POST", "/tickets/{ticket_id}/messages")], {"ticket_id": "tk-1"}, self.lec_ctx)
        self.assertFalse(r_oa_msg["ok"])
        self.assertEqual(r_oa_msg["status_code"], 422, r_oa_msg)

    async def test_05_negative_cross_domain_and_mixed_exam_contracts(self) -> None:
        import sqlite3
        import httpx

        # Seed 1 student user + 1 lecturer có dấu vào auth.db thật để test invite_lecturer & findContacts với tiền tố xưng hô
        with sqlite3.connect(self.h.auth_db_path) as conn:
            conn.execute(
                "INSERT INTO users (id, email, password_hash, full_name, university, faculty, department, role, is_active, created_at) "
                "VALUES ('usr-sv-001', 'sv1@uth.edu.vn', 'h', 'Nguyễn Sinh Viên', 'UTH', 'CNTT', 'KTPM', 'student', 1, datetime('now'))"
            )
            conn.execute(
                "INSERT INTO users (id, email, password_hash, full_name, university, faculty, department, role, is_active, created_at) "
                "VALUES ('usr-lec-tan', 'tan.nguyen@uth.edu.vn', 'h', 'Nguyễn Văn Tân', 'UTH', 'CNTT', 'KTPM', 'lecturer', 1, datetime('now'))"
            )
            conn.commit()

        # 1. Cross-domain: qgroup.group không được chạm sgrp-*, studyGroup.* không được chạm qg-*
        r_qg_sgrp = await execute_v3_tool("qgroup.group", {"action": "disband_group", "groupId": "sgrp-999"}, self.lec_ctx, "Giải tán sgrp-999")
        self.assertFalse(r_qg_sgrp["ok"])
        self.assertEqual(r_qg_sgrp["error"], "USE_STUDY_GROUP_TOOL_FOR_SGRP")

        r_sg_qg = await execute_v3_tool("studyGroup.manage", {"action": "delete_group", "groupId": "qg-owned"}, self.lec_ctx, "Xóa nhóm qg-owned")
        self.assertFalse(r_sg_qg["ok"])
        self.assertEqual(r_sg_qg["error"], "USE_QGROUP_TOOL_FOR_QG")
        qgroups_after = json.loads(self.h.modules["doc_sh"].QGROUPS_FILE.read_text(encoding="utf-8"))
        self.assertTrue(any(g.get("id") == "qg-owned" for g in qgroups_after))

        # 2. qgroup.findContacts hỗ trợ alias `keyword` và truy vấn kèm tiền tố xưng hô có dấu ("bạn tân", "thầy ...")
        r_fc_kw = await execute_v3_tool("qgroup.findContacts", {"kind": "all", "keyword": "Sức Bền"}, self.lec_ctx, "Tìm nhóm Sức Bền")
        self.assertTrue(r_fc_kw["ok"], r_fc_kw)
        self.assertTrue(any(it.get("id") == "qg-owned" for it in (r_fc_kw.get("items") or [])))

        r_fc_hon = await execute_v3_tool("qgroup.findContacts", {"kind": "all", "query": "bạn tân"}, self.lec_ctx, "Bạn có biết bạn tân không")
        self.assertTrue(r_fc_hon["ok"], r_fc_hon)
        self.assertEqual(r_fc_hon.get("items") or [], [])
        self.assertEqual(r_fc_hon.get("lecturersCount"), 0)

        r_fc_title = await execute_v3_tool("qgroup.findContacts", {"kind": "lecturers", "query": "thầy Nguyễn Văn Tân"}, self.lec_ctx, "Tìm thầy Nguyễn Văn Tân")
        self.assertFalse(r_fc_title["ok"], r_fc_title)
        self.assertEqual(r_fc_title["error"], "EXACT_EMAIL_REQUIRED")

        r_fc_exact = await execute_v3_tool("qgroup.findContacts", {"kind": "lecturers", "query": "tan.nguyen@uth.edu.vn"}, self.lec_ctx, "Tìm tan.nguyen@uth.edu.vn")
        self.assertTrue(r_fc_exact["ok"], r_fc_exact)
        self.assertTrue(any(it.get("email") == "tan.nguyen@uth.edu.vn" for it in (r_fc_exact.get("items") or [])), r_fc_exact)

        r_fc_friends_fallback = await execute_v3_tool("qgroup.findContacts", {"kind": "friends", "query": "bạn tân"}, self.lec_ctx, "Bạn có biết bạn tân không")
        self.assertTrue(r_fc_friends_fallback["ok"], r_fc_friends_fallback)
        self.assertEqual(r_fc_friends_fallback["friendsCount"], 0)
        self.assertEqual(r_fc_friends_fallback.get("lecturers") or [], [])

        # 3. qgroup.friend(respond_request) tự resolve 1 pending request, lần sau hết -> NO_PENDING_FRIEND_REQUEST
        r_fr_acc = await execute_v3_tool("qgroup.friend", {"action": "respond_request", "decision": "accept"}, self.lec_ctx, "Đồng ý kết bạn")
        self.assertTrue(r_fr_acc["ok"], r_fr_acc)
        r_fr_none = await execute_v3_tool("qgroup.friend", {"action": "respond_request", "decision": "accept"}, self.lec_ctx, "Đồng ý kết bạn")
        self.assertFalse(r_fr_none["ok"])
        self.assertEqual(r_fr_none["error"], "NO_PENDING_FRIEND_REQUEST")

        # 4. studyGroup.manage(invite_lecturer) chặn tài khoản sinh viên thật trong auth.db
        r_inv_stu = await execute_v3_tool(
            "studyGroup.manage",
            {"action": "invite_lecturer", "groupId": "sg-1", "lecturerEmail": "sv1@uth.edu.vn"},
            self.lec_ctx,
            "Mời sv1 làm đồng giảng dạy",
        )
        self.assertFalse(r_inv_stu["ok"])
        self.assertEqual(r_inv_stu["error"], "CANNOT_INVITE_STUDENT_AS_LECTURER")

        # 5. Avatar placeholder $IMAGE_0$ bị chặn cả ở executor lẫn auth-service PUT /profile HTTP 400
        r_avt_bad = await execute_v3_tool("account.manage", {"action": "update_profile", "avatar_url": "$IMAGE_0$"}, self.lec_ctx, "Đổi ảnh đại diện")
        self.assertFalse(r_avt_bad["ok"])
        self.assertEqual(r_avt_bad["error"], "INVALID_AVATAR_URL")

        async with httpx.AsyncClient() as client:
            resp_400 = await client.put(
                "http://127.0.0.1:8001/profile",
                headers={
                    "X-Internal-Gateway-Secret": self.h.secret,
                    "X-User-Id": "usr-lec-001",
                    "X-User-Email": "gv1@uth.edu.vn",
                    "X-User-Role": "head_of_department",
                },
                json={"avatar_url": "$IMAGE_0$"},
            )
            self.assertEqual(resp_400.status_code, 400)
            self.assertIn("INVALID_AVATAR_URL", resp_400.text)

        # 6. exam.generate mixed 3 loại câu hỏi qua document-service thật
        r_gen_ok = await execute_v3_tool(
            "exam.generate",
            {
                "bookId": "doc-ready",
                "questionCount": 8,
                "mcqCount": 4,
                "essayCount": 2,
                "matchingCount": 2,
                "know": 25,
                "understand": 25,
                "apply": 25,
                "analyze": 25,
            },
            self.lec_ctx,
            "Sinh 8 câu gồm 4 trắc nghiệm 2 tự luận 2 nối cột",
        )
        self.assertTrue(r_gen_ok["ok"], r_gen_ok)
        self.assertEqual(r_gen_ok["v3_command"]["params"]["matchingCount"], 2)

        r_gen_bad = await execute_v3_tool(
            "exam.generate",
            {"bookId": "doc-ready", "questionCount": 10, "mcqCount": 4, "essayCount": 2, "matchingCount": 2},
            self.lec_ctx,
            "Sinh 10 câu nhưng chia tổng có 8 câu",
        )
        self.assertFalse(r_gen_bad["ok"])
        self.assertEqual(r_gen_bad["error"], "QUESTION_COUNT_MISMATCH")

        # 7. doc.list hỗ trợ offset/limit phân trang thật
        r_dl_page = await execute_v3_tool("doc.list", {"keyword": "", "include_shared": True, "limit": 1, "offset": 1}, self.lec_ctx, "Xem giáo trình khác")
        self.assertTrue(r_dl_page["ok"], r_dl_page)
        self.assertEqual(r_dl_page.get("offset"), 1)
        self.assertEqual(r_dl_page.get("limit"), 1)
        self.assertLessEqual(len(r_dl_page.get("items") or []), 1)

        # 8. exam.list() recentGenerationJobs đính kèm documentName từ document-service thật, không lộ document_id thô
        from unittest import mock
        fake_jobs = [{"id": "job-t05", "document_id": "doc-ready", "total_requested": 10, "total_generated": 10, "status": "completed", "created_at": "2026-12-23"}]
        with mock.patch("quanta_v3.executors.exam_exec._fetch_recent_generation_jobs_sync", return_value=fake_jobs):
            r_ex_list = await execute_v3_tool("exam.list", {"limit": 5}, self.lec_ctx, "Tìm đề thi theo môn học")
        self.assertTrue(r_ex_list["ok"], r_ex_list)
        r_jobs = r_ex_list.get("recentGenerationJobs") or []
        self.assertTrue(any(j.get("documentName") and "document_id" not in j for j in r_jobs), r_jobs)


if __name__ == "__main__":
    unittest.main()
