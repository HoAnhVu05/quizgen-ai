# -*- coding: utf-8 -*-
"""
Unit tests verifying Batches A, B3, and C of the Quanta v3 audit remediation:
- A1: support.prepareTicket draft vs BE-first autoSubmit, CSAT feedback rating default.
- A2: forum.managePost draftOnly / edit_comment / delete_comment & studyGroup.manage narration without raw ID.
- A3: qgroup.sendMessage single & broadcast HTTP 422/500 failure returns ok=False.
- A4: PREFERENCES_SYNC_FAILED, CREATE_ORDER_FAILED, 100%-voucher instantActivated.
- A5: ambiguity rejection on lecturer/document/study_group/member/comment + Round-2 guard + doc.readPages chapter + plan_healer auto_detect.
- A6: PAUSED_CONFIRM gates, exam.reviewAction 10 actions preconditions, no chat_qs fallback, ui.openView.command delegation.
- B3: minimal sync_spotlight for account.manage / payment.manage.
- C2: 5 read tools return ok=False on HTTP error when cross-DB fallback is disabled.
"""

from __future__ import annotations

import pathlib
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

AI_SERVICE_ROOT = pathlib.Path(__file__).resolve().parents[2] / "services" / "ai-service"
if str(AI_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_ROOT))

from src.quanta_v3 import execute_v3_tool  # noqa: E402
from src.quanta_v3.capability_registry import detect_confirm_from_registry  # noqa: E402
from src.quanta_v3.llm_runtime import verify_and_sanitize_reply  # noqa: E402
from src.quanta_v3.narrator_templates import build_fast_phase3_reply  # noqa: E402
from src.quanta_v3.plan_executor import ExecutionResult  # noqa: E402
from src.quanta_v3.plan_healer import _build_lookup_step  # noqa: E402
from src.quanta_v3.planner_recovery import guard_ambiguous_round2_write  # noqa: E402
from src.quanta_v3.state_snapshot import check_plan_preconditions  # noqa: E402
from src.quanta_v3.working_memory import extract_memory_updates_from_execution  # noqa: E402


class TestQuantaV3AuditRemediation(unittest.IsolatedAsyncioTestCase):
    async def test_a1_support_ticket_draft_and_be_first_autosubmit_and_feedback(self):
        ctx = {"userId": "u-1", "userEmail": "gv@uth.edu.vn", "currentScreen": "dashboard"}
        draft_res = await execute_v3_tool(
            "support.prepareTicket",
            {"mode": "prepare", "title": "Lỗi xuất Word", "description": "Xuất Word bị lỗi 500 trên đề thi mẫu", "autoSubmit": False},
            ctx,
            "báo lỗi",
        )
        self.assertTrue(draft_res["ok"])
        self.assertEqual(draft_res["status"], "card_prepared")
        fake_exec = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[{"id": "s1", "tool": "support.prepareTicket", "ok": True}],
            stepOutputs={"s1": draft_res},
            actions=draft_res["actions"],
            v3Commands=[draft_res["v3_command"]],
        )
        reply = build_fast_phase3_reply(fake_exec, lambda _e: "")
        self.assertIn("soạn sẵn", reply.lower())
        self.assertNotIn("đã tạo và gửi", reply.lower())

        # Dot C6 Mục 10: post-narrator sent_pats rewrite removed; Grounded Narrator (build_fast_phase3_reply above) enforces honest draft wording.
        sanitized = verify_and_sanitize_reply(
            reply,
            draft_res["actions"],
            "báo lỗi",
        )
        self.assertIn("soạn sẵn", sanitized.lower())
        self.assertNotIn("đã tạo và gửi", sanitized.lower())

        async def _fake_post_ticket(method, url, headers=None, json_body=None, params=None, timeout=5.0):
            return {"ok": True, "status_code": 201, "data": {"id": "tk-real-1", "ticket_code": "TK-2026-999"}, "error": ""}

        with mock.patch("src.quanta_v3.executors.support_exec.http_json_with_status", side_effect=_fake_post_ticket):
            sub_res = await execute_v3_tool(
                "support.prepareTicket",
                {"mode": "prepare", "title": "Lỗi OCR", "description": "Trang 3 bị lỗi nhận dạng công thức toán", "autoSubmit": True},
                ctx,
                "gửi ngay",
            )
        self.assertTrue(sub_res["ok"])
        self.assertEqual(sub_res["ticketId"], "tk-real-1")
        self.assertTrue(sub_res["v3_command"]["params"]["alreadyExecutedByBackend"])

        captured_fb = {}

        async def _fake_fb(method, url, headers=None, json_body=None, params=None, timeout=4.0):
            captured_fb.update(json_body or {})
            return {"ok": True, "status_code": 200, "data": {"ok": True}, "error": ""}

        with mock.patch("src.quanta_v3.executors.support_exec.http_json_with_status", side_effect=_fake_fb):
            fb_res = await execute_v3_tool(
                "support.prepareTicket",
                {"mode": "feedback", "ticket_id": "tk-real-1", "rating": 2},
                ctx,
                "đánh giá 2 sao",
            )
        self.assertTrue(fb_res["ok"])
        self.assertIs(captured_fb["resolved_efficiently"], False)

    def test_a2_forum_draft_comments_and_study_group_narration(self):
        draft_exec = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[{"id": "s1", "tool": "forum.managePost", "ok": True}],
            stepOutputs={"s1": {"ok": True}},
            v3Commands=[{"commandId": "forum.managePost", "params": {"operation": "create", "title": "Nháp bài", "draftOnly": True}}],
        )
        txt = build_fast_phase3_reply(draft_exec, lambda _e: "")
        self.assertIn("bản nháp", txt.lower())
        self.assertNotIn("đã đăng bài viết", txt.lower())

        sg_exec = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[{"id": "s1", "tool": "studyGroup.manage", "ok": True}],
            stepOutputs={"s1": {"ok": True}},
            v3Commands=[{"commandId": "studyGroup.manage", "params": {"action": "post_announcement", "groupId": "sg-1", "groupName": "Lớp Sức Bền K25", "title": "Lịch thi"}}],
        )
        sg_txt = build_fast_phase3_reply(sg_exec, lambda _e: "")
        self.assertIn("Lớp Sức Bền K25", sg_txt)
        self.assertNotIn("sg-1", sg_txt)

        ec_exec = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[{"id": "s1", "tool": "forum.managePost", "ok": True}],
            stepOutputs={"s1": {"ok": True}},
            v3Commands=[{"commandId": "forum.managePost", "params": {"operation": "delete_comment"}}],
        )
        self.assertIn("xóa bình luận", build_fast_phase3_reply(ec_exec, lambda _e: "").lower())

    async def test_a3_qgroup_send_message_does_not_swallow_http_422(self):
        ctx = {"userId": "u-1", "userEmail": "gv@uth.edu.vn", "currentScreen": "qgroup"}
        fail_422 = mock.AsyncMock(return_value={"ok": False, "status_code": 422, "data": {}, "error": "HTTP_422:invalid"})
        with (
            mock.patch("src.quanta_v3.executors.social_exec.get_system_feature_flags", return_value={}),
            mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", new=mock.AsyncMock(return_value=[{"id": "qg-1", "name": "Nhóm A", "members": ["gv@uth.edu.vn"]}])),
            mock.patch("src.quanta_v3.executors.social_exec.http_json_with_status", new=fail_422),
        ):
            res_single = await execute_v3_tool("qgroup.sendMessage", {"targetId": "qg-1", "message": "Chào nhóm"}, ctx, "nhắn")
            self.assertFalse(res_single["ok"])
            self.assertIn("HTTP_422", res_single["error"])

            res_bc = await execute_v3_tool("qgroup.sendMessage", {"scope": "all_groups", "message": "Thông báo"}, ctx, "phát sóng")
            self.assertFalse(res_bc["ok"])
            self.assertIn("HTTP_422", res_bc["error"])

    async def test_a4_prefs_sync_failed_and_instant_voucher_100(self):
        ctx = {"userId": "u-1", "userEmail": "gv@uth.edu.vn", "currentScreen": "dashboard"}
        with (
            mock.patch("src.quanta_v3.executors.account_exec.sync_auth_preferences", new=mock.AsyncMock(return_value=None)),
            mock.patch("src.quanta_v3.executors.account_exec.is_cross_db_fallback_allowed", return_value=False),
        ):
            p_res = await execute_v3_tool("account.manage", {"action": "set_prefs", "showParticles": False}, ctx, "lưu tùy chọn")
            self.assertFalse(p_res["ok"])
            self.assertEqual(p_res["error"], "PREFERENCES_SYNC_FAILED")

        async def _fake_pay_get(url, headers=None, params=None, timeout=3.0):
            return {"plans": [{"id": "plan-pro-m", "code": "PRO_MONTH", "name": "Pro Tháng", "price_vnd": 99000}]}

        async def _fake_pay_no_id(method, url, headers=None, json_body=None, params=None, timeout=6.0):
            return {"ok": True, "status_code": 200, "data": {}, "error": ""}

        with (
            mock.patch("src.quanta_v3.executors.account_exec.http_get_json", side_effect=_fake_pay_get),
            mock.patch("src.quanta_v3.executors.account_exec.http_json_with_status", side_effect=_fake_pay_no_id),
        ):
            no_id_res = await execute_v3_tool("payment.manage", {"action": "create_order", "plan_code": "PRO_MONTH"}, ctx, "mua gói")
            self.assertFalse(no_id_res["ok"])
            self.assertEqual(no_id_res["error"], "CREATE_ORDER_FAILED")

        async def _fake_pay_free_voucher(method, url, headers=None, json_body=None, params=None, timeout=6.0):
            return {"ok": True, "status_code": 200, "data": {"order_id": "ord-free-1", "status": "COMPLETED", "amount_vnd": 0, "qr_url": "", "plan_code": "PRO_MONTH"}, "error": ""}

        with (
            mock.patch("src.quanta_v3.executors.account_exec.http_get_json", side_effect=_fake_pay_get),
            mock.patch("src.quanta_v3.executors.account_exec.http_json_with_status", side_effect=_fake_pay_free_voucher),
        ):
            inst_res = await execute_v3_tool("payment.manage", {"action": "create_order", "plan_code": "PRO_MONTH", "voucher_code": "FREE100"}, ctx, "mua gói voucher 100%")
            self.assertTrue(inst_res["ok"])
            self.assertTrue(inst_res["instantActivated"])
            self.assertEqual(inst_res["v3_command"]["visualSteps"][0]["kind"], "sync_spotlight")
            inst_exec = ExecutionResult(
                ok=True,
                status="completed",
                stepsExecuted=[{"id": "s1", "tool": "payment.manage", "ok": True}],
                stepOutputs={"s1": inst_res},
                v3Commands=[inst_res["v3_command"]],
            )
            inst_txt = build_fast_phase3_reply(inst_exec, lambda _e: "")
            self.assertIn("kích hoạt ngay", inst_txt.lower())
            self.assertNotIn("quét mã", inst_txt.lower())

    async def test_a5_ambiguity_guards_and_round2_clarify(self):
        ctx = {"userId": "u-1", "userEmail": "gv@uth.edu.vn", "currentScreen": "qgroup"}
        # 1) qgroup.friend send_request blocks stranger name (EXACT_EMAIL_REQUIRED) and guards ambiguous formerFriends (AMBIGUOUS_LECTURER)
        two_former_friends = [
            {"id": "dm-t1", "isDirect": True, "isUnfriended": True, "ownerEmail": "gv@uth.edu.vn", "directPartnerEmail": "tan1@uth.edu.vn", "directPartnerName": "Nguyễn Văn Tân", "members": ["gv@uth.edu.vn", "tan1@uth.edu.vn"]},
            {"id": "dm-t2", "isDirect": True, "isUnfriended": True, "ownerEmail": "gv@uth.edu.vn", "directPartnerEmail": "tan2@uth.edu.vn", "directPartnerName": "Trần Văn Tân", "members": ["gv@uth.edu.vn", "tan2@uth.edu.vn"]},
        ]
        with (
            mock.patch("src.quanta_v3.executors.social_exec.get_system_feature_flags", return_value={}),
            mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", new=mock.AsyncMock(return_value=[])),
        ):
            fr_stranger = await execute_v3_tool("qgroup.friend", {"action": "send_request", "targetName": "Tân"}, ctx, "kết bạn Tân")
            self.assertFalse(fr_stranger["ok"])
            self.assertEqual(fr_stranger["error"], "EXACT_EMAIL_REQUIRED")
        with (
            mock.patch("src.quanta_v3.executors.social_exec.get_system_feature_flags", return_value={}),
            mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", new=mock.AsyncMock(return_value=two_former_friends)),
        ):
            fr = await execute_v3_tool("qgroup.friend", {"action": "send_request", "targetName": "Tân"}, ctx, "kết bạn lại Tân")
            self.assertFalse(fr["ok"])
            self.assertEqual(fr["error"], "AMBIGUOUS_LECTURER")

        # 2) doc.manage write ambiguous document
        two_docs = {"documents": [{"id": "d1", "name": "Toán cao cấp tập 1", "user_id": "u-1"}, {"id": "d2", "name": "Toán cao cấp tập 2", "user_id": "u-1"}]}
        with mock.patch("src.quanta_v3.executors.docs_exec.http_get_json", new=mock.AsyncMock(return_value=two_docs)):
            dm = await execute_v3_tool("doc.manage", {"action": "delete", "documentName": "Toán cao cấp"}, ctx, "xóa toán")
            self.assertFalse(dm["ok"])
            self.assertEqual(dm["error"], "AMBIGUOUS_DOCUMENT")

        # 3) forum.managePost delete_comment never touches other users' comments
        post = {"id": "p-1", "comments": [{"id": "c-other", "authorEmail": "other@uth.edu.vn", "content": "rất hay"}]}
        with (
            mock.patch("src.quanta_v3.executors.social_exec.get_system_feature_flags", return_value={}),
            mock.patch("src.quanta_v3.executors.social_exec.fetch_social_list", new=mock.AsyncMock(return_value=[post])),
        ):
            dc = await execute_v3_tool("forum.managePost", {"operation": "delete_comment", "postId": "p-1", "content": "rất hay"}, ctx, "xóa cmt")
            self.assertFalse(dc["ok"])
            self.assertEqual(dc["error"], "COMMENT_NOT_FOUND")

        # 4) Round-2 guard blocks hardcoded sg-1 when multiple groups exist
        clarify = guard_ambiguous_round2_write(
            [{"id": "s2", "tool": "studyGroup.manage", "args": {"action": "post_announcement", "groupId": "sg-1", "title": "Nhắc"}}],
            {
                "s1": {"ok": True, "groups": [{"id": "sg-1", "name": "Lớp Sức Bền K25"}, {"id": "sg-2", "name": "Lớp Giải Tích K25"}]},
                "s1b": {"ok": True, "channels": [{"id": "qg-1", "name": "Nhóm Sức Bền UTH"}]},
            },
            "Liệt kê đề thi rồi gửi thông báo nhắc làm đề vào nhóm giúp anh",
        )
        self.assertIsNotNone(clarify)
        self.assertEqual(clarify["mode"], "clarify")
        self.assertGreaterEqual(len(clarify["options"]), 2)

        # 5) doc.readPages prefers page chapter over chapters[0]
        upd = extract_memory_updates_from_execution(
            [{"id": "s1", "tool": "doc.readPages", "args": {"document_id": "tb-034"}}],
            {"s1": {"ok": True, "id": "tb-034", "document_name": "Đường lối", "pages": [{"chapter": "Chương 3"}], "chapters": [{"title": "Chương 1"}]}},
        )
        self.assertEqual(upd["lastDoc"]["chapter"], "Chương 3")

        # 6) plan_healer does not insert list_plans for auto_detect
        self.assertIsNone(_build_lookup_step("s1", "payment.manage", {"action": "auto_detect"}, ""))

    def test_a6_confirm_gates_and_review_preconditions(self):
        self.assertIsNotNone(detect_confirm_from_registry("qgroup.group", {"action": "transfer_owner", "targetName": "A"}))
        self.assertIsNotNone(detect_confirm_from_registry("qgroup.group", {"action": "kick_member", "targetName": "A"}))
        self.assertIsNotNone(detect_confirm_from_registry("qgroup.chatManage", {"action": "delete_message", "targetId": "qg-1"}))
        self.assertIsNotNone(detect_confirm_from_registry("qgroup.chatManage", {"action": "recall_message", "targetId": "qg-1"}))
        self.assertIsNotNone(detect_confirm_from_registry("studyGroup.manage", {"action": "leave_group", "groupId": "sg-1"}))
        self.assertIsNotNone(detect_confirm_from_registry("studyGroup.manage", {"action": "member_action", "memberAction": "remove", "groupId": "sg-1"}))
        self.assertIsNotNone(detect_confirm_from_registry("exam.reviewAction", {"reviewAction": "delete_exam", "examId": "ex-1"}))
        self.assertIsNotNone(detect_confirm_from_registry("exam.reviewAction", {"reviewAction": "delete_question", "questionId": "q-1"}))
        self.assertIsNotNone(detect_confirm_from_registry("support.prepareTicket", {"mode": "update_status", "ticket_id": "tk-1", "status": "CLOSED"}))

        snap_empty_s3 = {"userId": "u-1", "userEmail": "gv@uth.edu.vn", "step3QuestionsCount": 0}
        pc_del = check_plan_preconditions(
            [{"id": "s1", "tool": "exam.reviewAction", "args": {"reviewAction": "delete_exam", "examId": "ex-1"}}],
            snap_empty_s3,
        )
        self.assertTrue(pc_del["ok"])
        pc_create = check_plan_preconditions(
            [{"id": "s1", "tool": "exam.reviewAction", "args": {"reviewAction": "create_question"}}],
            snap_empty_s3,
        )
        self.assertTrue(pc_create["ok"])

    async def test_c2_read_tools_fail_honestly_when_fallback_disabled(self):
        ctx = {"userId": "u-1", "userEmail": "gv@uth.edu.vn", "currentScreen": "dashboard"}
        down_res = mock.AsyncMock(return_value={"ok": False, "status_code": 0, "data": None, "error": "SERVICE_UNAVAILABLE:down"})
        with (
            mock.patch("src.quanta_v3.executors.docs_exec.http_json_with_status", new=down_res),
            mock.patch("src.quanta_v3.executors.docs_exec.is_cross_db_fallback_allowed", return_value=False),
            mock.patch("src.quanta_v3.executors.exam_exec.http_json_with_status", new=down_res),
            mock.patch("src.quanta_v3.executors.exam_exec.is_cross_db_fallback_allowed", return_value=False),
            mock.patch("src.quanta_v3.executors.social_helpers.http_json_with_status", new=down_res),
            mock.patch("src.quanta_v3.executors.social_helpers.is_cross_db_fallback_allowed", return_value=False),
            mock.patch("src.quanta_v3.executors.account_exec.http_json_with_status", new=down_res),
            mock.patch("src.quanta_v3.executors.account_exec.is_cross_db_fallback_allowed", return_value=False),
        ):
            self.assertFalse((await execute_v3_tool("doc.list", {}, ctx, "list"))["ok"])
            self.assertFalse((await execute_v3_tool("doc.searchRag", {"query": "chương 1"}, ctx, "tìm"))["ok"])
            self.assertFalse((await execute_v3_tool("exam.list", {}, ctx, "đề"))["ok"])
            self.assertFalse((await execute_v3_tool("forum.listPosts", {}, ctx, "bài"))["ok"])
            self.assertFalse((await execute_v3_tool("payment.manage", {"action": "list_plans"}, ctx, "gói"))["ok"])
            self.assertFalse((await execute_v3_tool("payment.manage", {"action": "order_history"}, ctx, "đơn"))["ok"])

    async def test_batch_e_root_cause_fixes(self):
        from types import SimpleNamespace
        from src.quanta_v3.planner_recovery import (
            build_read_round_response_parts,
            normalize_planner_fn_name,
            partition_planner_fn_calls,
        )
        from src.quanta_v3.tools_catalog import V3_TOOLS
        from src.quanta_v3.executors import social_exec, support_exec
        from src.quanta_v3.narrator_templates import build_fast_phase3_reply
        from src.quanta_v3.llm_runtime import verify_and_sanitize_reply
        from src.quanta_v3.plan_executor import ExecutionResult

        # 1) Control tool normalization + read-before-clarify priority + unknown __planner_* blocked
        self.assertEqual(normalize_planner_fn_name("__planner_clarify__:"), "__planner_clarify__")
        self.assertEqual(normalize_planner_fn_name("default_api:__planner_refuse__:"), "__planner_refuse__")
        fc_read = SimpleNamespace(name="qgroup.findContacts", args={"query": "Sức Bền"})
        fc_clar = SimpleNamespace(name="__planner_clarify__:", args={"question": "Nhóm nào?", "options": []})
        fc_bad = SimpleNamespace(name="__planner_unknown_ctrl", args={})
        part = partition_planner_fn_calls(
            [fc_read, fc_clar, fc_bad],
            control_names=("__planner_clarify__", "__planner_refuse__", "__planner_react_readonly__"),
            is_readonly_fn=lambda t, _a: t == "qgroup.findContacts",
            normalize_tool_fn=lambda n: n,
            seen_calls=set(),
            prefix="r1_",
            read_round=0,
        )
        self.assertIsNone(part["control"])
        self.assertEqual([s["tool"] for s in part["batch_steps"]], ["qgroup.findContacts"])
        resp_parts = build_read_round_response_parts(
            [fc_read, fc_clar, fc_bad],
            part["batch_steps"],
            part["raw_fc_names"],
            {"s1": {"ok": True, "items": [{"id": "qg-1", "name": "Nhóm Sức Bền"}]}},
            lambda d, max_chars=2400: __import__("json").dumps(d, ensure_ascii=False),
            lambda n: n,
        )
        self.assertEqual(len(resp_parts), 3)
        self.assertEqual([p.function_response.name for p in resp_parts], ["qgroup.findContacts", "__planner_clarify__:", "__planner_unknown_ctrl"])
        self.assertTrue(resp_parts[1].function_response.response["result"]["deferred"])

        # Already seen readonly + clarify -> returns clarify control immediately (normalized!)
        seen = {("qgroup.findContacts", '{"query": "Sức Bền"}')}
        part_done = partition_planner_fn_calls(
            [fc_read, fc_clar],
            control_names=("__planner_clarify__", "__planner_refuse__", "__planner_react_readonly__"),
            is_readonly_fn=lambda t, _a: t == "qgroup.findContacts",
            normalize_tool_fn=lambda n: n,
            seen_calls=seen,
            prefix="r2_",
            read_round=1,
        )
        self.assertIsNotNone(part_done["control"])
        self.assertEqual(part_done["control"][0], "clarify")

        # 2) forum.managePost draftOnly schema & draft visualSteps omit fake_click submit
        self.assertIn("draftOnly", V3_TOOLS["forum.managePost"]["schema"].properties)
        with mock.patch.object(social_exec, "resolve_verified_user_profile", return_value={"user_id": "u-1", "email": "gv@uth.edu.vn", "role": "lecturer"}):
            draft_res = await social_exec.exec_forum_manage_post(
                {"operation": "create", "title": "Nháp ôn tập", "content": "Ôn chương 1", "draftOnly": True},
                {"userId": "u-1", "userEmail": "gv@uth.edu.vn", "currentScreen": "forum"},
                "Soạn nháp bài viết",
            )
        self.assertTrue(draft_res["ok"])
        v3c = draft_res["v3_command"]
        self.assertTrue(v3c["params"]["draftOnly"])
        self.assertFalse(v3c["params"]["alreadyExecutedByBackend"])
        self.assertFalse(any(s.get("kind") == "fake_click" and s.get("testId") == "forum-post-submit" for s in v3c["visualSteps"]))

        # 3) support.prepareTicket reply/update_status/feedback emit BE-first support.ticket action + honest narration
        fake_http = mock.AsyncMock(return_value={"ok": True, "status_code": 200, "data": {"id": "m-1", "ticket_code": "TK-2026-10001"}})
        with mock.patch.object(support_exec, "http_json_with_status", new=fake_http):
            r_rep = await support_exec.exec_support_prepare_ticket(
                {"mode": "reply", "ticket_id": "tk-1", "message": "Em đã bổ sung ảnh"},
                {"userId": "u-1", "userEmail": "gv@uth.edu.vn", "currentScreen": "support"},
                "Trả lời phiếu",
            )
        self.assertTrue(r_rep["ok"])
        self.assertEqual(r_rep["v3_command"]["command"], "support.ticket")
        self.assertTrue(r_rep["v3_command"]["params"]["alreadyExecutedByBackend"])
        self.assertEqual([s["kind"] for s in r_rep["v3_command"]["visualSteps"]], ["navigate", "sync_spotlight"])
        exec_r = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[{"id": "s1", "tool": "support.prepareTicket"}],
            stepOutputs={"s1": r_rep},
            actions=[r_rep["action"]],
            v3Commands=[r_rep["v3_command"]],
        )
        reply_txt = build_fast_phase3_reply(exec_r, lambda _e: "")
        self.assertIn("TK-2026-10001", reply_txt)
        sanitized = verify_and_sanitize_reply(reply_txt, [r_rep["action"]], "Trả lời phiếu")
        self.assertIn("gửi phản hồi", sanitized)
        self.assertNotIn("chưa được dựng", sanitized)
        # Also verify llm_runtime else branch does not clobber existing-ticket reply without ticket action
        self.assertNotIn(
            "chưa được dựng",
            verify_and_sanitize_reply("Dạ em đã gửi phản hồi vào phiếu hỗ trợ thành công ạ.", [], "Trả lời phiếu"),
        )

        # 4) check_plan_preconditions blocks studyGroup.manage targeting sg-1 when user named qg-owned
        pc_qg = check_plan_preconditions(
            [{"id": "s1", "tool": "studyGroup.manage", "args": {"action": "delete_group", "groupId": "sg-1"}}],
            {"userId": "u-1", "userEmail": "gv@uth.edu.vn"},
            user_message="Xóa lớp học tập qg-owned giúp anh",
        )
        self.assertFalse(pc_qg["ok"])
        self.assertEqual(pc_qg["errorCode"], "USE_QGROUP_TOOL_FOR_QG")

    async def test_g2_complete_group_clarify_options_both_directions_and_single_candidate(self):
        import tempfile
        from types import SimpleNamespace
        from src.quanta_v3 import orchestrator
        from src.quanta_v3.flow_session_store import FlowSessionStore
        from src.quanta_v3.plan_executor import ExecutionResult
        from src.quanta_v3.planner_recovery import complete_group_clarify_options

        # 1) Full orchestrator flow: fake generator reads studyGroup.list then calls __planner_clarify__ with empty options
        tmp_db = tempfile.NamedTemporaryFile(suffix="_g2.db", delete=False)
        tmp_db.close()
        write_calls = []

        async def _fake_exec(tool_name, args, context=None, user_message="", generator=None):
            if tool_name == "studyGroup.list":
                return {"ok": True, "items": [{"id": "sg-1", "name": "Lớp Sức Bền K24"}]}
            if tool_name == "qgroup.findContacts":
                return {"ok": True, "channels": [{"id": "qg-owned", "name": "Nhóm Sức Bền UTH"}]}
            write_calls.append((tool_name, dict(args)))
            return {"ok": True}

        llm_calls = {"n": 0}

        def _fake_llm(generator, sys_inst, contents, tools, tool_mode=None, token_tally=None, **kwargs):
            llm_calls["n"] += 1
            if llm_calls["n"] == 1:
                fc = SimpleNamespace(name="studyGroup.list", args={"scope": "lecturer"})
            else:
                fc = SimpleNamespace(name="__planner_clarify__", args={"question": "Thầy muốn chọn lớp học tập nào?", "options": []})
            return SimpleNamespace(
                candidates=[SimpleNamespace(content=SimpleNamespace(role="model", parts=[SimpleNamespace(function_call=fc, text=None)]))],
                usage_metadata=SimpleNamespace(prompt_token_count=20, candidates_token_count=10),
            )

        fake_gen = SimpleNamespace(
            model=object(),
            model_name="gemini-2.5-flash",
            _build_gemini_contents=lambda m, h, a: [SimpleNamespace(parts=[SimpleNamespace(text=m)])],
        )
        store = FlowSessionStore(sqlite_path=tmp_db.name)
        try:
            with (
                mock.patch.object(orchestrator, "get_flow_session_store", return_value=store),
                mock.patch.object(orchestrator, "route_intent", return_value={"domains": ["qgroup", "study_groups"], "route_mode": "fallback_all"}),
                mock.patch.object(orchestrator, "classify_execution_mode", return_value={"mode": "action_command", "source": "onnx_e5"}),
                mock.patch.object(orchestrator, "build_unified_state_snapshot", new=mock.AsyncMock(return_value={"currentScreen": "bank", "role": "lecturer", "userId": "u-g2", "userEmail": "gv@uth.edu.vn"})),
                mock.patch.object(orchestrator, "retrieve_episodic_examples", new=mock.AsyncMock(return_value=[])),
                mock.patch.object(orchestrator, "_generate_step_with_fallback", side_effect=_fake_llm),
                mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", side_effect=_fake_exec),
                mock.patch("src.quanta_v3.tools_catalog.execute_v3_tool", side_effect=_fake_exec),
            ):
                evs = [e async for e in orchestrator.run_quanta_v3_stream(fake_gen, "Gửi thông báo vào nhóm", history=[], context={"currentScreen": "bank", "userId": "u-g2", "userEmail": "gv@uth.edu.vn", "userRole": "lecturer"})]
                done = next(e for e in evs if e.get("type") == "done")

            self.assertEqual(write_calls, [], "No write tool must run during clarify completion")
            disamb = [a for a in (done.get("actions") or []) if a.get("type") == "disambiguation_choices"]
            self.assertEqual(len(disamb), 1)
            labels = [c["label"] for c in disamb[0]["data"]["choices"]]
            self.assertTrue(any("Lớp học tập" in lb for lb in labels), labels)
            self.assertTrue(any("Nhóm Q-Group" in lb for lb in labels), labels)

            # 2) Reverse direction: only qgroup.findContacts read -> auto-reads studyGroup.list
            r_rev = ExecutionResult(
                ok=True,
                status="completed",
                stepsExecuted=[{"id": "s1", "tool": "qgroup.findContacts", "ok": True}],
                stepOutputs={"s1": {"ok": True, "channels": [{"id": "qg-1", "name": "Hội đồng Toán"}]}},
            )
            comp_rev = await complete_group_clarify_options(
                {"mode": "clarify", "question": "Nhóm nào?", "options": []},
                r_rev,
                {"userId": "u-g2", "userEmail": "gv@uth.edu.vn", "userRole": "lecturer"},
                execute_tool_fn=_fake_exec,
            )
            opt_labels_rev = [o["label"] for o in comp_rev["planObj"]["options"]]
            self.assertTrue(any("Lớp học tập" in lb for lb in opt_labels_rev), opt_labels_rev)
            self.assertTrue(any("Nhóm Q-Group" in lb for lb in opt_labels_rev), opt_labels_rev)

            # 3) Single unique candidate across both types -> returns singleCandidate
            async def _fake_single(tool_name, args, context=None, user_message="", generator=None):
                if tool_name == "studyGroup.list":
                    return {"ok": True, "items": [{"id": "sg-only", "name": "Lớp Duy Nhất"}]}
                return {"ok": True, "channels": []}

            comp_one = await complete_group_clarify_options(
                {"mode": "clarify", "question": "Nhóm nào?", "options": []},
                ExecutionResult(ok=True, status="completed", stepsExecuted=[{"id": "s1", "tool": "studyGroup.list", "ok": True}], stepOutputs={"s1": {"ok": True, "items": [{"id": "sg-only", "name": "Lớp Duy Nhất"}]}}),
                {"userId": "u-g2", "userEmail": "gv@uth.edu.vn", "userRole": "lecturer"},
                execute_tool_fn=_fake_single,
            )
            self.assertIsNotNone(comp_one["singleCandidate"])
            self.assertEqual(comp_one["singleCandidate"]["id"], "sg-only")
        finally:
            pathlib.Path(tmp_db.name).unlink(missing_ok=True)


    def test_g2_clarify_resume_matches_reply_text_and_entity_id(self):
        """Khớp clarify_intent khi người dùng trả lời bằng replyText hoặc kèm entityId gốc (như MT-10 T2)."""
        from src.quanta_v3.flow_session_store import match_disambiguation_reply
        from src.quanta_v3.planner_recovery import (
            _build_group_clarify_options_payload,
            normalize_clarify_options,
            pack_clarify_session,
        )

        raw_opts = _build_group_clarify_options_payload(
            [
                {"id": "sg-1", "name": "Lớp Sức Bền K24", "kind": "Lớp học tập"},
                {"id": "qg-owned", "name": "Nhóm Sức Bền UTH", "kind": "Nhóm Q-Group"},
            ]
        )
        choices = normalize_clarify_options(raw_opts)
        sess = pack_clarify_session(
            "sid-mt10",
            "gv1@uth.edu.vn",
            "Liệt kê đề thi rồi gửi thông báo vào nhóm",
            "Chọn nhóm nào?",
            choices,
        )
        # 1) Khớp đúng theo replyText chuẩn mới
        st1, ch1 = match_disambiguation_reply(raw_opts[1]["replyText"], sess, {})
        self.assertEqual(st1, "matched")
        self.assertEqual(ch1.get("entityId"), "qg-owned")
        # 2) Khớp cả khi client gửi câu tự nhiên kèm entityId cũ
        st2, ch2 = match_disambiguation_reply("Chọn Nhóm Q-Group Nhóm Sức Bền UTH (qg-owned)", sess, {})
        self.assertEqual(st2, "matched")
        self.assertEqual(ch2.get("entityId"), "qg-owned")
        # 3) Câu trả lời không liên quan vẫn trả unrelated
        st3, _ = match_disambiguation_reply("Hôm nay thời tiết thế nào?", sess, {})
        self.assertEqual(st3, "unrelated")

    def test_mt01_exam_generate_uses_db_book_name_not_stale_active_name(self):
        """Khi bookId lấy từ working memory khác activeBookId, tên sách hiển thị phải khớp DB thật."""
        import asyncio
        from unittest.mock import AsyncMock, patch
        from src.quanta_v3.executors import exam_exec

        docs = [
            {"id": "doc-hh2", "name": "HH2-1.pdf", "user_id": "usr-lec-001", "is_shared": 0},
            {"id": "doc-duong-loi", "name": "Đường lối cách mạng - 2016.pdf", "user_id": "usr-lec-001", "is_shared": 0},
        ]
        with patch.object(exam_exec, "_fetch_accessible_docs_http", new=AsyncMock(return_value=docs)):
            res = asyncio.run(
                exam_exec.exec_exam_generate(
                    {"bookId": "doc-duong-loi", "questionCount": 10},
                    {
                        "userId": "usr-lec-001",
                        "userEmail": "gv1@uth.edu.vn",
                        "userRole": "lecturer",
                        "activeBookId": "doc-hh2",
                        "activeBookName": "HH2-1.pdf",
                    },
                    "Tạo 10 câu dựa trên nội dung vừa tóm tắt",
                )
            )
        self.assertTrue(res.get("ok"), msg=str(res))
        params = ((res.get("v3_command") or {}).get("params") or {})
        self.assertEqual(params.get("bookId"), "doc-duong-loi")
        self.assertEqual(params.get("bookName"), "Đường lối cách mạng - 2016.pdf")


if __name__ == "__main__":
    unittest.main()
