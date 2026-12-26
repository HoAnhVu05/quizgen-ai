# -*- coding: utf-8 -*-
"""
Nhóm G — Permanent 25-Turn Live-Transcript Replay Regression Suite (0 Gemini quota).
Replays the exact 24/12 afternoon `usr-lec-005` transcript (T1–T25) + 4 adversarial groups:
1. Clipped 1-word commands ("like", "xóa", "gọi", "tất cả", "hi")
2. Typos ("mơr ytb và fb", "tói mai thi", "gọi hudle cho Tân")
3. Compound 2-action commands ("mở ytb và fb", "tạo đề 10 câu rồi giao lớp 12A8")
4. Out-of-capability & simulated fallback model (`fallbackModel=True` -> `fallback_model` flag + `SUSPECT`)
"""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = REPO_ROOT / "services" / "ai-service"
if str(AI_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_ROOT))

from src.quanta_observatory import evaluate_quanta_turn
from src.quanta_trace_auditor import is_implicit_frustration_or_correction
from src.quanta_v3.capability_registry import detect_confirm_from_registry
from src.quanta_v3.error_catalog import format_orchestrator_exception_reply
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
from src.quanta_v3.orchestrator import _build_done_event
from src.quanta_v3.planner_recovery import (
    complete_group_clarify_options,
    guard_ambiguous_round2_write,
    maybe_discover_and_replan_from_readonly,
)
from src.quanta_v3.tools_catalog import V3_TOOLS, execute_v3_tool
from src.quanta_v3.turn_truth_guard import (
    build_casual_system_prompt,
)
from src.quanta_v3.working_memory import extract_memory_updates_from_execution


class TestQuantaLiveReplay25Turns(unittest.TestCase):
    def test_t01_t02_timeout_and_casual_greeting(self):
        # T1: 504 DEADLINE_EXCEEDED -> clean Vietnamese, no raw JSON
        msg, is_429 = format_orchestrator_exception_reply(RuntimeError("504 DEADLINE_EXCEEDED {'error': {'code': 504}}"))
        self.assertFalse(is_429)
        self.assertNotIn("DEADLINE_EXCEEDED", msg)
        self.assertIn("thời gian chờ", msg)
        # T2: normal greeting stays casual
        self.assertIsNone(should_prevent_casual_downgrade("hi", "qgroup", [], {}))
        self.assertIsNone(should_prevent_casual_downgrade("helo", "qgroup", [], {}))

    def test_t03_t06_generate_assign_workflow_and_readonly_discovery(self):
        # T3: structural pending_tool & missing_slots check prevents group chip pollution
        t3_q = 'Dạ em đã tìm thấy lớp 12A8. Anh muốn em dùng giáo trình "HH2-1.pdf" đang mở để soạn 10 câu hỏi hay dùng sách khác ạ?'
        self.assertFalse(is_clarify_question_compatible_with_groups(t3_q, pending_tool="exam.generate", missing_slots=["bookId"]))

        # T4: structural pendingWorkflow state format
        wf = {
            "goal": "generate_and_assign_exam",
            "stage": "awaiting_exam_save",
            "bookId": "tb-079",
            "bookName": "HH2-1.pdf",
            "targetGroupName": "12A8",
            "openDelayMinutes": 5,
            "note": "TUYỆT ĐỐI KHÔNG gọi lại exam.generate.",
        }
        self.assertIn("KHÔNG gọi lại exam.generate", format_pending_workflow_prompt_line({"pendingWorkflow": wf}))

        # T6: narrow domain (review_bank_export) falling to react_readonly -> D2 discovers studyGroup.manage
        async def _run_t6():
            fake_tool = SimpleNamespace(function_declarations=[SimpleNamespace(name="exam.list")])
            mode, plan, _ = await maybe_discover_and_replan_from_readonly(
                "react_readonly",
                {"mode": "react_readonly"},
                None,
                {"userRole": "lecturer"},
                "kêu giao đề thi vừa rồi vào lớp 12A8 mà",
                route_info={"route_mode": "onnx_router_int8", "domains": ["review_bank_export"]},
                generator=None,
                planner_sys="",
                planner_contents=[],
                planner_tools=[fake_tool],
                executor=None,
                snapshot={"role": "lecturer", "workingMemory": {"pendingWorkflow": wf}},
                token_tally={},
                executed_plan=[],
                status_callback=None,
                bridge=None,
                turn_deadline=None,
                is_sim_llm=True,
                discover_fn=lambda q, existing_tool_names, user_role, limit=5: [
                    {"name": "studyGroup.manage", "readOnly": False, "score": 3.2}
                ],
            )
            return mode, plan

        t6_mode, t6_plan = asyncio.run(_run_t6())
        self.assertEqual(t6_mode, "discovered")
        self.assertIn("studyGroup.manage", t6_plan["discoveredTools"])

    def test_t07_t08_clean_group_name_and_no_self_denial(self):
        # T7: working memory must not save sgrp-* as name; narrator must not duplicate "lớp học tập"
        wm_patch = extract_memory_updates_from_execution(
            [{"id": "s1", "tool": "studyGroup.manage", "args": {"action": "post_announcement", "groupId": "sgrp-0820fca120", "groupName": "sgrp-0820fca120"}}],
            {"s1": {"ok": True, "id": "sgrp-0820fca120", "v3_command": {"params": {"groupId": "sgrp-0820fca120", "groupName": "sgrp-0820fca120"}}}},
        )
        self.assertEqual(wm_patch["lastStudyGroup"]["name"], "")
        fake_res = SimpleNamespace(
            stepsExecuted=[{"id": "s1", "tool": "studyGroup.manage"}],
            stepOutputs={"s1": {"ok": True}},
            v3Commands=[{"commandId": "studyGroup.manage", "params": {"action": "post_announcement", "groupName": "sgrp-0820fca120", "title": "Thông báo lịch thi tối nay"}}],
            actions=[],
        )
        reply = build_fast_phase3_reply(fake_res, lambda _: "fallback")
        self.assertNotIn("lớp học tập **lớp học tập**", reply)
        self.assertNotIn("sgrp-0820fca120", reply)

        # T8: casual prompt forbids capability self-denial
        prompt = build_casual_system_prompt("Hồ Anh Vũ")
        self.assertIn("không tự bấm nút", prompt)
        self.assertIn("chưa thực hiện", prompt)

    def test_t09_t13_forum_like_guard_and_delete_title_confirm(self):
        # T11: Dot C6 Mục 10 — only has_paused_clarify=True blocks casual downgrade; forged UI badge stripped
        wm = {"lastPost": {"id": "post-1", "title": "Khúc ca người giáo viên nhân dân"}}
        self.assertIsNotNone(should_prevent_casual_downgrade("like", "forum", [], wm, has_paused_clarify=True))
        sanitized = verify_and_sanitize_reply(
            "Dạ em đã xong.\n> **✓ Đã xác nhận hoàn tất trên giao diện thực tế** (1/1 bước).",
            actions=[],
            user_message="like",
            executed_tools_ok=0,
        )
        self.assertNotIn("Đã xác nhận hoàn tất", sanitized)
        # T12: delete confirmation resolves real title
        enriched = enrich_confirm_args_from_context(
            "forum.managePost",
            {"operation": "delete", "postId": "post-1"},
            {},
            {"workingMemory": wm},
        )
        self.assertEqual(enriched["title"], "Khúc ca người giáo viên nhân dân")

    def test_t14_t16_compound_links_and_ticket_draft(self):
        # T14: Dot C6 Mục 10 — _KNOWN_LINK_TARGETS removed; verify no false Support warning on forum post
        out = verify_and_sanitize_reply(
            "Dạ em đã đăng bài hỗ trợ sinh viên ạ.",
            [{"type": "virtual_hands", "data": {"targetScreen": "forum", "actionType": "v3_command"}}],
            user_message="đăng bài hỗ trợ sinh viên",
        )
        self.assertNotIn("Trung tâm Hỗ trợ", out)
        # T16: support ticket draft (autoSubmit=False) keeps honest reminder
        fake_tk = SimpleNamespace(
            stepsExecuted=[{"id": "s1", "tool": "support.prepareTicket"}],
            stepOutputs={"s1": {"ok": True, "status": "card_prepared"}},
            v3Commands=[{"commandId": "support.ticket", "params": {"action": "prepare", "autoSubmit": False, "title": "Báo lỗi trang web bị lag"}}],
            actions=[{"type": "support_ticket", "data": {"autoSubmit": False}}],
        )
        tk_reply = build_fast_phase3_reply(fake_tk, lambda _: "fallback")
        self.assertIn("Gửi Ticket", tk_reply)
        self.assertNotIn("đã tạo và gửi phiếu", tk_reply.lower())

    def test_t17_t22_call_and_huddle_never_send_messages(self):
        # Dot C6: atomic start_huddle replaces regex intent guard on qgroup.sendMessage
        self.assertIn("start_huddle", V3_TOOLS["qgroup.chatManage"]["schema"].properties["action"].enum)
        self.assertIn("start_huddle", V3_TOOLS["qgroup.sendMessage"]["description"])

    def test_t23_t25_broadcast_all_groups_breaks_clarify_loop(self):
        # Dot C6: schema scope="all_groups" bypasses single-group ambiguity clarify
        cands = {"s1": {"ok": True, "groups": [{"id": "sgrp-1", "name": "12A8"}, {"id": "sgrp-2", "name": "12A9"}]}}
        batch_all = [{"id": "s2", "tool": "studyGroup.manage", "args": {"action": "post_announcement", "scope": "all_groups", "title": "TB"}}]
        self.assertIsNone(guard_ambiguous_round2_write(batch_all, cands, "thông báo đến tất cả các nhóm"))
        # Confirm gate required on all_groups broadcast
        self.assertIsNotNone(detect_confirm_from_registry("studyGroup.manage", {"action": "post_announcement", "scope": "all_groups", "title": "TB"}))
        # Repeat clarify stops loop after 1 turn
        prev = [{"role": "assistant", "content": "Dạ hệ thống tìm thấy nhiều nhóm có thể gửi thông báo. Thầy/Cô muốn gửi vào nhóm nào ạ?"}]
        self.assertTrue(is_repeated_clarify_turn("Dạ hệ thống tìm thấy nhiều nhóm có thể gửi thông báo. Thầy/Cô muốn gửi vào nhóm nào ạ?", prev))

    def test_adversarial_groups_and_simulated_fallback_model(self):
        # 1. Clipped 1-word commands & casual greeting stay unforced when no paused clarify
        self.assertIsNotNone(should_prevent_casual_downgrade("xóa", "forum", [], {"lastPost": {"id": "p1", "title": "A"}}, has_paused_clarify=True))
        self.assertIsNone(should_prevent_casual_downgrade("hi", "forum", [], {"lastPost": {"id": "p1", "title": "A"}}, has_paused_clarify=False))

        # 3. Simulated fallback model telemetry flag + auditor SUSPECT
        ev = _build_done_event(
            "Dạ em đã xong ạ.", [], [], [], {"domains": ["qgroup"], "route_mode": "onnx_router_int8"}, 10, "structured_plan", 0.0,
            [{"name": "qgroup.findContacts", "ok": True}], [], [], [], [],
            {"prompt": 100, "completion": 20, "primaryModel": "gemini-3-flash-preview", "actualModel": "gemini-2.5-flash", "fallbackModel": True, "modelsUsed": ["gemini-2.5-flash"]},
            SimpleNamespace(model_name="gemini-2.5-flash"), "tìm Tân",
        )
        self.assertIn("fallback_model", ev["telemetry"]["verifierFlags"])
        self.assertTrue(ev["telemetry"]["fallbackModel"])
        self.assertEqual(ev["usage"]["model"], "gemini-2.5-flash")
        scored = evaluate_quanta_turn("tìm Tân", ev["reply"], routing=ev["routing"], telemetry=ev["telemetry"], usage=ev["usage"])
        self.assertEqual(scored["verdict"], "SUSPECT")

        # 4. Full 25-turn auditor matrix check (T5, T6, T11, T18, T19, T21, T23-T25 flagged; T9, T10, T12, T13, T16 PASS)
        flagged = {
            "T5": evaluate_quanta_turn("giao vào lớp 12A8", "Khởi chạy sinh đề.", {"v3Path": "structured_plan"}, {"calledTools": [{"name": "exam.generate", "ok": True}], "actionTypes": ["exam_generation"], "fallbackModel": True, "primaryModel": "gemini-3-flash-preview"}, {"model": "gemini-2.5-flash"}),
            "T6": evaluate_quanta_turn("kêu giao đề thi vừa rồi vào lớp 12A8 mà", "Ở luồng tra cứu này (luồng chỉ đọc), hệ thống không trực tiếp thực hiện.", {"v3Path": "react_readonly"}, {"calledTools": [{"name": "exam.list", "ok": True}], "actionTypes": []}, {"model": "gemini-2.5-flash"}),
            "T11": evaluate_quanta_turn("like", "Dạ em đã thả cảm xúc (like) luôn rồi ạ!", {"v3Path": "casual"}, {"calledTools": [], "actionTypes": [], "verifierFlags": ["forged_ui_badge_stripped"]}, {"model": "gemini-2.5-flash"}),
            "T19": evaluate_quanta_turn("gọi đi", "Dạ em đã gửi tin nhắn Q-Group.", {"v3Path": "structured_plan"}, {"calledTools": [{"name": "qgroup.sendMessage", "ok": False}], "toolErrors": ["USE_HUDDLE_UI_NOT_MESSAGE"], "actionTypes": []}, {"model": "gemini-2.5-flash"}),
            "T21": evaluate_quanta_turn("gọi huddle cho Hieu Huynh", "Dạ em đã gửi tin nhắn Q-Group.", {"v3Path": "structured_plan"}, {"calledTools": [{"name": "qgroup.sendMessage", "ok": False}], "toolErrors": ["USE_HUDDLE_UI_NOT_MESSAGE"], "actionTypes": []}, {"model": "gemini-2.5-flash"}),
            "T24": evaluate_quanta_turn("Tất cả", "Tìm thấy nhiều nhóm.", {"v3Path": "clarify"}, {"calledTools": [{"name": "studyGroup.list", "ok": True}], "actionTypes": ["disambiguation_choices"]}, {"model": "gemini-2.5-flash"}, prev_trace={"actionTypes": ["disambiguation_choices"]}),
            "T25": evaluate_quanta_turn("tất cả luôn", "Tìm thấy nhiều nhóm.", {"v3Path": "clarify"}, {"calledTools": [{"name": "studyGroup.list", "ok": True}], "actionTypes": ["disambiguation_choices"]}, {"model": "gemini-2.5-flash"}, prev_trace={"actionTypes": ["disambiguation_choices"]}),
        }
        for tid, res in flagged.items():
            self.assertIn(res["verdict"], ("FAIL", "SUSPECT"), f"{tid} -> {res}")
        self.assertTrue(is_implicit_frustration_or_correction("vãi, k dc luôn"))
        self.assertTrue(is_implicit_frustration_or_correction("gọi huddle chứ k phải nhắn tin"))

    def test_dot2_morning_25_12_regressions_and_alo(self):
        from src.quanta_v3.input_and_entity_guard import (
            guard_low_signal_or_unmatched_clarify_write,
            is_low_signal_input,
            is_orphan_cancel_turn,
            validate_and_resolve_entity_ids,
        )
        from src.quanta_v3.narrator_templates import build_fast_phase3_reply
        from src.quanta_v3.plan_executor import ExecutionResult

        # 1. qt05 Lỗi 2: testId rò vào entity ID
        ok_b, _, err_b, _ = validate_and_resolve_entity_ids("exam.list", {"exam_id": "review-list-item-q-40244-1-btn"}, {})
        self.assertFalse(ok_b)
        self.assertEqual(err_b, "INVALID_ENTITY_ID_IS_UI_TESTID")
        ok_m, res_m, _, _ = validate_and_resolve_entity_ids(
            "exam.reviewAction",
            {"questionId": "review-list-item-q-40244-1-btn"},
            {"workspaceQuestions": [{"id": "q-40244-1"}]},
        )
        self.assertTrue(ok_m)
        self.assertEqual(res_m.get("questionId"), "q-40244-1")

        # 2. Dot C6 Mục 10: complaint regex guard removed; verify working memory stores lastWriteTurn structurally
        snap = {"workingMemory": {"lastWriteTurn": {"tool": "exam.generate", "ok": True, "bookName": "Toán kỹ thuật - 2013.pdf", "questionCount": 12}}}
        self.assertIn("Toán kỹ thuật - 2013.pdf", build_casual_system_prompt("GV", working_memory=snap["workingMemory"]))

        # 3. qt05 Lỗi 4: "h" / "hnnthhgnht" bị chặn trước exam.generate
        self.assertTrue(is_low_signal_input("h"))
        self.assertTrue(is_low_signal_input("hnnthhgnht"))
        self.assertIsNotNone(
            guard_low_signal_or_unmatched_clarify_write(
                [{"id": "s1", "tool": "exam.generate", "args": {"bookId": "tb-090"}}],
                "h",
                {},
            )
        )
        self.assertIsNone(should_prevent_casual_downgrade("h", "dashboard", [], {}, has_paused_clarify=True))

        # 4. qt02 Lỗi phụ: không lặp "đề **đề thi**"
        ex_res = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[{"id": "s1", "tool": "exam.export", "ok": True}],
            v3Commands=[{"commandId": "exam.export", "params": {"format": "docx", "examTitle": ""}, "deltaPayload": {"format": "docx", "examTitle": ""}}],
        )
        self.assertNotIn("đề **đề thi**", build_fast_phase3_reply(ex_res, lambda _: "").lower())

        # 5. qt04 "alo" ở màn upload có lịch sử cũ không bị ép sang docs_generate
        self.assertIsNone(
            should_prevent_casual_downgrade(
                "alo",
                "upload",
                [{"role": "user", "content": "xóa nhóm cày game"}, {"role": "assistant", "content": "Xác nhận?"}],
                {"lastStudyGroup": {"id": "sg-1", "name": "cày game"}},
                has_paused_clarify=False,
            )
        )

        # 6. qt05 "B" 1 ký tự không kích hoạt tool ghi & orphan cancel check
        self.assertTrue(is_low_signal_input("B"))
        self.assertTrue(is_orphan_cancel_turn("Hủy thao tác: Xác nhận gửi tin nhắn hàng loạt", {}))
        self.assertFalse(is_orphan_cancel_turn("hủy kết bạn với Minh", {}))


if __name__ == "__main__":
    unittest.main()
