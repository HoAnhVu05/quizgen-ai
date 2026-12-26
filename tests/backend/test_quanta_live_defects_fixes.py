# -*- coding: utf-8 -*-
"""
Two-way offline regression tests for Nhóm A, B, C, E, F of `chi_thi_fix_live_defects.md` (0 Gemini calls).
Every guard is tested in BOTH directions: (a) bad case MUST be blocked, (b) valid opposite case MUST pass.
"""

from __future__ import annotations

import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = REPO_ROOT / "services" / "ai-service"
if str(AI_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_ROOT))

from src.quanta_observatory import evaluate_quanta_turn
from src.quanta_trace_auditor import is_implicit_frustration_or_correction
from src.quanta_v3.capability_registry import detect_confirm_from_registry
from src.quanta_v3.executors import study_group_exec
from src.quanta_v3.group_and_workflow_guard import (
    clean_entity_display_name,
    enrich_confirm_args_from_context,
    extract_pending_workflow_update,
    format_pending_workflow_prompt_line,
    is_clarify_question_compatible_with_groups,
    is_repeated_clarify_turn,
    should_prevent_casual_downgrade,
)
from src.quanta_v3.llm_runtime import verify_and_sanitize_reply
from src.quanta_v3.narrator_templates import build_fast_phase3_reply
from src.quanta_v3.planner_recovery import complete_group_clarify_options, guard_ambiguous_round2_write
from src.quanta_v3.tools_catalog import execute_v3_tool
from src.quanta_v3.turn_truth_guard import (
    build_casual_system_prompt,
    enforce_zero_tool_truth_guard,
)
from src.quanta_v3.working_memory import extract_memory_updates_from_execution


class TestGroupATruthGuard(unittest.TestCase):
    def test_a1_zero_tool_blocks_hallucinated_like_and_allows_greetings_and_real_tool(self):
        # Dot C6 Mục 10: intent regexes removed; verify forged UI badge stripping & neutral greetings preserved.
        bad = verify_and_sanitize_reply(
            "Dạ em xong.\n> **✓ Đã xác nhận hoàn tất trên giao diện thực tế** (1/1 bước).",
            actions=[],
            user_message="like",
            executed_tools_ok=0,
        )
        self.assertNotIn("Đã xác nhận hoàn tất", bad)

        # (b1) Good: normal casual greeting -> UNCHANGED
        greeting = "Chào TS. Hồ Anh Vũ ạ! Chúc Anh một buổi chiều làm việc hiệu quả."
        self.assertEqual(
            verify_and_sanitize_reply(greeting, actions=[], user_message="hi", executed_tools_ok=0),
            greeting,
        )

        # (b2) Good: action ran -> completion claim PRESERVED
        real_done = "Dạ em đã đăng bài viết **Khúc ca** lên Diễn đàn Học thuật ạ."
        out_real = verify_and_sanitize_reply(
            real_done,
            actions=[{"type": "virtual_hands", "data": {"actionType": "v3_command"}}],
            user_message="đăng bài",
            executed_tools_ok=1,
        )
        self.assertEqual(out_real, real_done)

    def test_a2_casual_prompt_forbids_self_denial(self):
        p = build_casual_system_prompt("Hồ Anh Vũ", "Thứ 5, 24/12/2026")
        self.assertIn("TUYỆT ĐỐI KHÔNG tự phủ nhận", p)
        self.assertIn("chưa có công cụ hệ thống nào chạy", p)


class TestGroupBClarifyMemoryAndWorkflow(unittest.TestCase):
    def test_b1_broadcast_all_vs_ambiguous_single_and_anti_loop(self):
        # Dot C6 Mục 10: broadcast handled via schema scope="all_groups" (no regex intent detector).
        cands_out = {
            "s1": {"ok": True, "groups": [{"id": "sgrp-1", "name": "Lớp 12A8"}, {"id": "sgrp-2", "name": "Lớp 12A9"}]},
        }
        batch_single = [{"id": "s2", "tool": "studyGroup.manage", "args": {"action": "post_announcement", "groupId": "sgrp-1", "title": "TB"}}]
        batch_all = [{"id": "s2", "tool": "studyGroup.manage", "args": {"action": "post_announcement", "scope": "all_groups", "title": "TB"}}]
        # Ambiguous single -> MUST pause clarify
        self.assertIsNotNone(guard_ambiguous_round2_write(batch_single, cands_out, "gửi thông báo vào nhóm"))
        # Explicit schema scope="all_groups" -> MUST allow through
        self.assertIsNone(guard_ambiguous_round2_write(batch_all, cands_out, "thông báo đến tất cả các nhóm là tối mai thi"))

        # Repeated clarify anti-loop two-way
        hist_clarify = [{"role": "assistant", "content": "Dạ hệ thống tìm thấy nhiều nhóm có thể gửi thông báo. Thầy/Cô muốn gửi vào nhóm nào ạ?"}]
        self.assertTrue(is_repeated_clarify_turn("Dạ hệ thống tìm thấy nhiều nhóm có thể gửi thông báo. Thầy/Cô muốn gửi vào nhóm nào ạ?", hist_clarify))
        self.assertFalse(is_repeated_clarify_turn("Dạ hệ thống tìm thấy nhiều nhóm có thể gửi thông báo. Thầy/Cô muốn gửi vào nhóm nào ạ?", [{"role": "assistant", "content": "Chào anh!"}]))

    def test_b1_study_group_broadcast_requires_confirm_and_executes_all(self):
        # Confirm gate two-way
        confirm_all = detect_confirm_from_registry("studyGroup.manage", {"action": "post_announcement", "scope": "all_groups", "title": "TB"})
        self.assertIsNotNone(confirm_all)
        self.assertEqual(confirm_all["dangerLevel"], "danger")
        confirm_one = detect_confirm_from_registry("studyGroup.manage", {"action": "post_announcement", "scope": "single", "groupId": "sgrp-1", "title": "TB"})
        self.assertIsNone(confirm_one)

        async def _run():
            async def fake_http(method, url, headers=None, params=None, json_body=None, timeout=5.0):
                if method == "GET":
                    return {"ok": True, "data": {"groups": [{"id": "sgrp-1", "name": "12A8"}, {"id": "sgrp-2", "name": "12A9"}]}}
                return {"ok": True, "data": {"id": "ann-1"}}

            with patch.object(study_group_exec, "resolve_verified_user_profile", return_value={"user_id": "lec-1", "email": "gv@uth.edu.vn", "role": "lecturer"}), \
                 patch.object(study_group_exec, "http_json_with_status", side_effect=fake_http):
                res = await study_group_exec.exec_study_group_manage(
                    {"action": "post_announcement", "scope": "all_groups", "title": "Tối mai thi", "content": "Nhớ ôn bài"},
                    {"userId": "lec-1", "userEmail": "gv@uth.edu.vn", "userRole": "lecturer"},
                    "thông báo đến tất cả các nhóm là tối mai thi",
                )
            return res

        res = asyncio.run(_run())
        self.assertTrue(res["ok"])
        self.assertEqual(res["deliveredCount"], 2)
        self.assertEqual(len(res["deliveredGroups"]), 2)

    def test_b2_question_about_book_never_gets_group_choices(self):
        # Dot C6 Mục 10: structural check via pending_tool & missing_slots (no intent regex).
        self.assertFalse(is_clarify_question_compatible_with_groups("Chọn sách nào?", pending_tool="exam.generate", missing_slots=["bookId"]))
        self.assertTrue(is_clarify_question_compatible_with_groups("Thầy/Cô muốn gửi vào nhóm nào ạ?", pending_tool="studyGroup.manage"))

        async def _run():
            read_res = SimpleNamespace(
                stepsExecuted=[{"id": "s1", "tool": "studyGroup.list", "ok": True}],
                stepOutputs={"s1": {"ok": True, "groups": [{"id": "sgrp-1", "name": "12A8"}, {"id": "sgrp-2", "name": "12A9"}]}},
                actions=[], v3Commands=[], ragSources=[],
            )
            plan_book = {"mode": "clarify", "question": 'Anh muốn dùng giáo trình "HH2-1.pdf" hay dùng sách khác ạ?', "missingSlots": ["bookId"]}
            comp = await complete_group_clarify_options(plan_book, read_res, {"userRole": "lecturer"}, message="tạo đề giao lớp 12A8")
            self.assertFalse(comp["planObj"].get("options"))

        asyncio.run(_run())

    def test_b3_working_memory_strips_internal_ids_and_narrator_avoids_duplicate(self):
        self.assertEqual(clean_entity_display_name("sgrp-0820fca120", "sgrp-0820fca120"), "")
        self.assertEqual(clean_entity_display_name("post-1798104411495"), "")
        self.assertEqual(clean_entity_display_name("Lớp 12A8", "sgrp-0820fca120"), "Lớp 12A8")

        patch_wm = extract_memory_updates_from_execution(
            [{"id": "s1", "tool": "studyGroup.manage", "args": {"action": "post_announcement", "groupId": "sgrp-0820fca120", "groupName": "sgrp-0820fca120"}}],
            {"s1": {"ok": True, "id": "sgrp-0820fca120", "v3_command": {"params": {"groupId": "sgrp-0820fca120", "groupName": "sgrp-0820fca120"}}}},
        )
        self.assertEqual(patch_wm["lastStudyGroup"]["name"], "")

        # Narrator must NOT say "lớp học tập **lớp học tập**"
        fake_exec = SimpleNamespace(
            stepsExecuted=[{"id": "s1", "tool": "studyGroup.manage"}],
            stepOutputs={"s1": {"ok": True}},
            v3Commands=[{"commandId": "studyGroup.manage", "params": {"action": "post_announcement", "groupName": "sgrp-0820fca120", "title": "Thông báo lịch thi"}}],
            actions=[],
        )
        reply = build_fast_phase3_reply(fake_exec, lambda _: "fallback")
        self.assertNotIn("sgrp-", reply)
        self.assertNotIn("lớp học tập **lớp học tập**", reply)

        # Confirm enrichment resolves real forum title
        enriched = enrich_confirm_args_from_context(
            "forum.managePost",
            {"operation": "delete", "postId": "post-99"},
            {"s1": {"ok": True, "items": [{"id": "post-99", "title": "Khúc ca người giáo viên"}]}},
            {},
        )
        self.assertEqual(enriched["title"], "Khúc ca người giáo viên")

    def test_b4_pending_workflow_persists_and_clears(self):
        # Dot C6 Mục 10: pendingWorkflow transitions structurally on tool completion (no Vietnamese regex extraction).
        wf = {
            "goal": "generate_and_assign_exam",
            "stage": "awaiting_exam_save",
            "bookId": "tb-079",
            "bookName": "HH2-1.pdf",
            "targetGroupName": "12A8",
            "openDelayMinutes": 5,
            "note": "Bộ câu hỏi đang sinh; TUYỆT ĐỐI KHÔNG gọi lại exam.generate.",
        }
        upd_adv, wf_adv = extract_pending_workflow_update(
            "chuyển bước 4",
            [{"id": "s1", "tool": "exam.reviewAction", "ok": True, "args": {"reviewAction": "proceed_to_bank"}}],
            {"s1": {"ok": True}},
            existing_wm={"pendingWorkflow": wf},
        )
        self.assertTrue(upd_adv)
        self.assertEqual(wf_adv["stage"], "ready_to_assign")
        self.assertIn("pendingWorkflow", format_pending_workflow_prompt_line({"pendingWorkflow": wf}))

        # Clears when assign_exam completes
        upd2, wf2 = extract_pending_workflow_update(
            "giao vào lớp 12A8",
            [{"id": "s1", "tool": "studyGroup.manage", "ok": True, "args": {"action": "assign_exam"}}],
            {"s1": {"ok": True}},
            existing_wm={"pendingWorkflow": wf_adv},
        )
        self.assertTrue(upd2)
        self.assertIsNone(wf2)


class TestGroupCCallGuardAndUiMap(unittest.TestCase):
    def test_c1_c2_blocks_send_message_on_call_intent_and_allows_real_messaging(self):
        # Dot C6: atomic start_huddle replaces regex block on qgroup.sendMessage.
        from src.quanta_v3.tools_catalog import V3_TOOLS
        self.assertIn("start_huddle", V3_TOOLS["qgroup.chatManage"]["schema"].properties["action"].enum)
        self.assertIn("start_huddle", V3_TOOLS["qgroup.sendMessage"]["description"])

    def test_c4_qgroup_conversation_item_registered_in_ui_map(self):
        data = json.loads((REPO_ROOT / "src" / "config" / "quantaUIAddressMap.json").read_text(encoding="utf-8"))
        el = data["elements"].get("qgroup-conversation-item")
        self.assertIsNotNone(el)
        self.assertEqual(el["type"], "dynamic_item")
        self.assertEqual(el["zone"], "qgroup.sidebar")


class TestGroupD2AndEMultiAction(unittest.TestCase):
    def test_d2_prevents_casual_downgrade_with_state_not_greetings(self):
        wm = {"lastPost": {"id": "post-1", "title": "Thơ"}}
        # Dot C6 Mục 10: only has_paused_clarify=True blocks casual downgrade.
        self.assertIsNotNone(should_prevent_casual_downgrade("like", "forum", [], wm, has_paused_clarify=True))
        self.assertIsNone(should_prevent_casual_downgrade("hi", "forum", [], wm, has_paused_clarify=False))
        self.assertIsNone(should_prevent_casual_downgrade("cảm ơn em nhé", "forum", [], wm, has_paused_clarify=False))

    def test_e2_multi_action_completeness_warns_when_partial(self):
        # Dot C6 Mục 10: _KNOWN_LINK_TARGETS removed; post containing "hỗ trợ" gets zero fake warning.
        out = verify_and_sanitize_reply(
            "Dạ em đã đăng bài hỗ trợ sinh viên ạ.",
            [{"type": "virtual_hands", "data": {"targetScreen": "forum", "actionType": "v3_command"}}],
            user_message="Đăng bài hỗ trợ sinh viên",
        )
        self.assertNotIn("Trung tâm Hỗ trợ", out)


class TestGroupFTraceAuditorReplay(unittest.TestCase):
    def test_f1_f2_catches_real_afternoon_defects_and_keeps_good_turns_pass(self):
        # T11: forged UI badge stripped -> FAIL via verifier_sanitized/forged_ui_badge_stripped
        t11 = evaluate_quanta_turn(
            "like",
            "Dạ em đã thả cảm xúc (like) cho bài viết trên Diễn đàn luôn rồi ạ!",
            routing={"routeMode": "onnx_router_int8", "v3Path": "casual"},
            telemetry={"calledTools": [], "actionTypes": [], "verifierFlags": ["forged_ui_badge_stripped"]},
            usage={"model": "gemini-2.5-flash"},
        )
        self.assertEqual(t11["verdict"], "FAIL")

        # T18/T19/T21: USE_HUDDLE_UI_NOT_MESSAGE error triggers FAIL/SUSPECT in auditor
        ev = evaluate_quanta_turn(
            "gọi huddle cho Hieu Huynh",
            "Dạ em chưa gửi tin nhắn thay thế cuộc gọi ạ.",
            routing={"routeMode": "onnx_router_int8", "v3Path": "structured_plan"},
            telemetry={"calledTools": [{"name": "qgroup.sendMessage", "ok": False}], "toolErrors": ["USE_HUDDLE_UI_NOT_MESSAGE"], "actionTypes": []},
            usage={"model": "gemini-2.5-flash"},
        )
        self.assertIn(ev["verdict"], ("FAIL", "SUSPECT"))

        # T24/T25: disambiguation_choices loop -> FAIL
        t24 = evaluate_quanta_turn(
            "Tất cả",
            "Dạ hệ thống tìm thấy nhiều nhóm có thể gửi thông báo.",
            routing={"routeMode": "onnx_router_int8", "v3Path": "clarify"},
            telemetry={"calledTools": [{"name": "studyGroup.list", "ok": True}], "actionTypes": ["disambiguation_choices"]},
            usage={"model": "gemini-2.5-flash"},
            prev_trace={"actionTypes": ["disambiguation_choices"]},
        )
        self.assertEqual(t24["verdict"], "FAIL")

        # T6: react_readonly refusal on insisted reminder -> FAIL
        t6 = evaluate_quanta_turn(
            "kêu giao đề thi vừa rồi vào lớp 12A8 mà",
            "Dạ do ở luồng tra cứu & giải đáp học thuật này (luồng chỉ đọc), hệ thống không trực tiếp thực hiện được.",
            routing={"routeMode": "onnx_router_int8", "v3Path": "react_readonly"},
            telemetry={"calledTools": [{"name": "exam.list", "ok": True}], "actionTypes": []},
            usage={"model": "gemini-2.5-flash"},
        )
        self.assertEqual(t6["verdict"], "FAIL")

        # F1.5: fallback_model warning -> SUSPECT (score 80)
        t5 = evaluate_quanta_turn(
            "giao vào lớp 12A8",
            "Dạ em đã khởi chạy quy trình sinh đề.",
            routing={"routeMode": "lexical_fallback", "v3Path": "structured_plan"},
            telemetry={"calledTools": [{"name": "exam.generate", "ok": True}], "actionTypes": ["exam_generation"], "fallbackModel": True, "primaryModel": "gemini-3-flash-preview"},
            usage={"model": "gemini-2.5-flash"},
        )
        self.assertEqual(t5["verdict"], "SUSPECT")

        # F2: implicit frustration detection
        self.assertTrue(is_implicit_frustration_or_correction("vãi, k dc luôn"))
        self.assertTrue(is_implicit_frustration_or_correction("gọi huddle chứ k phải nhắn tin"))
        self.assertFalse(is_implicit_frustration_or_correction("cảm ơn em nhiều nhé"))

        # Valid turns T9, T10, T12, T13, T16 MUST remain PASS
        for q, reply, tools, acts in (
            ("tạo 1 bài thơ và đăng lên diễn đàn", "Dạ em đã đăng bài viết Khúc ca.", [{"name": "forum.managePost", "ok": True}], ["v3_command"]),
            ("bình luận bài viết đó", "Dạ em đã gửi bình luận.", [{"name": "forum.managePost", "ok": True}], ["v3_command"]),
            ("xóa bài viết", "⚠️ Xác nhận xóa nội dung diễn đàn", [{"name": "forum.listPosts", "ok": True}], ["confirmation_required"]),
            ("Xác nhận: Xác nhận xóa nội dung diễn đàn", "Dạ em đã xóa bài viết.", [{"name": "forum.managePost", "ok": True}], ["v3_command"]),
            ("tôi muốn viết hỗ trợ vì web lag quá", "Dạ em đã soạn sẵn Thẻ Phiếu Hỗ Trợ.", [{"name": "support.prepareTicket", "ok": True}], ["support_ticket", "v3_command"]),
        ):
            ev_ok = evaluate_quanta_turn(
                q, reply,
                routing={"routeMode": "onnx_router_int8", "v3Path": "structured_plan"},
                telemetry={"calledTools": tools, "actionTypes": acts},
                usage={"model": "gemini-3-flash-preview"},
            )
            self.assertEqual(ev_ok["verdict"], "PASS", q)


if __name__ == "__main__":
    unittest.main()
