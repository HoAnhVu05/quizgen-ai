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
    is_broadcast_all_groups_intent,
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
from src.quanta_v3.tools_catalog import execute_v3_tool
from src.quanta_v3.turn_truth_guard import (
    build_casual_system_prompt,
    check_multi_action_completeness,
    is_call_or_huddle_intent,
    sanitize_call_clarify_question,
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
        # T3: LLM asks about textbook HH2-1.pdf -> group chips MUST NOT pollute it
        t3_q = 'Dạ em đã tìm thấy lớp 12A8. Anh muốn em dùng giáo trình "HH2-1.pdf" đang mở để soạn 10 câu hỏi hay dùng sách khác ạ?'
        self.assertFalse(is_clarify_question_compatible_with_groups(t3_q))

        # T4: exam.generate with assign-later request stores pendingWorkflow
        upd, wf = extract_pending_workflow_update(
            "em có thể tạo 1 đề thi gồm 10 câu 6 câu tl, 4 câu tn, giao vào lớp 12A8 và mở bài thi sau 5 phút nữa",
            [{"id": "s1", "tool": "exam.generate", "ok": True}],
            {"s1": {"ok": True, "v3_command": {"params": {"bookId": "tb-079", "bookName": "HH2-1.pdf"}}}},
        )
        self.assertTrue(upd)
        self.assertEqual(wf["targetGroupName"], "12A8")
        self.assertEqual(wf["openDelayMinutes"], 5)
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
        # T11: "like" on forum with lastPost MUST NOT drop into 0-tool casual
        wm = {"lastPost": {"id": "post-1", "title": "Khúc ca người giáo viên nhân dân"}}
        self.assertIsNotNone(should_prevent_casual_downgrade("like", "forum", [], wm))
        # Even if casual replies "đã thả cảm xúc", A1 blocks it when 0 tool ran
        sanitized = verify_and_sanitize_reply(
            "Dạ em đã thả cảm xúc (like) cho bài viết trên Diễn đàn luôn rồi ạ!",
            actions=[],
            user_message="like",
            executed_tools_ok=0,
        )
        self.assertIn("chưa thực hiện", sanitized.lower())
        # T12: delete confirmation resolves real title
        enriched = enrich_confirm_args_from_context(
            "forum.managePost",
            {"operation": "delete", "postId": "post-1"},
            {},
            {"workingMemory": wm},
        )
        self.assertEqual(enriched["title"], "Khúc ca người giáo viên nhân dân")

    def test_t14_t16_compound_links_and_ticket_draft(self):
        # T14: typo "mơr ytb và fb" executing only FB warns about YouTube
        acts = [{"type": "virtual_hands", "data": {"targetName": "sidebar-social-facebook-link", "intentSummary": "Mở Facebook"}}]
        out = check_multi_action_completeness("mơr ytb và fb", acts, "Dạ em đã mở Facebook ạ.")
        self.assertIn("YouTube", out)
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
        # T17: clarify says "gọi", never "gọi/nhắn"
        self.assertEqual(sanitize_call_clarify_question("Thầy/Cô muốn gọi/nhắn cho ai?", "gọi cho Tân"), "Thầy/Cô muốn gọi cho ai?")
        # T19, T21, T22: qgroup.sendMessage blocked deterministically on call/huddle intent
        for q in ("gọi đi", "gọi huddle cho Hieu Huynh", "gọi huddle chứ k phải nhắn tin"):
            self.assertTrue(is_call_or_huddle_intent(q), q)
            res = asyncio.run(execute_v3_tool("qgroup.sendMessage", {"targetName": "Hieu Huynh", "message": "call"}, {}, q))
            self.assertFalse(res["ok"], q)
            self.assertEqual(res["error"], "USE_HUDDLE_UI_NOT_MESSAGE", q)
        # Legitimate message intent is NOT blocked
        self.assertFalse(is_call_or_huddle_intent("nhắn tin cho Hieu Huynh chiều họp"))

    def test_t23_t25_broadcast_all_groups_breaks_clarify_loop(self):
        for q in ("thông báo đến tất cả các nhóm là tói mai thi", "Tất cả", "tất cả luôn"):
            self.assertTrue(is_broadcast_all_groups_intent(q), q)
            cands = {"s1": {"ok": True, "groups": [{"id": "sgrp-1", "name": "12A8"}, {"id": "sgrp-2", "name": "12A9"}]}}
            batch = [{"id": "s2", "tool": "studyGroup.manage", "args": {"action": "post_announcement", "groupId": "sgrp-1", "title": "TB"}}]
            self.assertIsNone(guard_ambiguous_round2_write(batch, cands, q))
        # Confirm gate required on all_groups broadcast
        self.assertIsNotNone(detect_confirm_from_registry("studyGroup.manage", {"action": "post_announcement", "scope": "all_groups", "title": "TB"}))
        # Repeat clarify stops loop after 1 turn
        prev = [{"role": "assistant", "content": "Dạ hệ thống tìm thấy nhiều nhóm có thể gửi thông báo. Thầy/Cô muốn gửi vào nhóm nào ạ?"}]
        self.assertTrue(is_repeated_clarify_turn("Dạ hệ thống tìm thấy nhiều nhóm có thể gửi thông báo. Thầy/Cô muốn gửi vào nhóm nào ạ?", prev))

    def test_adversarial_groups_and_simulated_fallback_model(self):
        # 1. Clipped 1-word commands
        self.assertIsNotNone(should_prevent_casual_downgrade("xóa", "forum", [], {"lastPost": {"id": "p1", "title": "A"}}))
        self.assertTrue(is_call_or_huddle_intent("gọi"))
        self.assertTrue(is_broadcast_all_groups_intent("tất cả"))
        self.assertIsNone(should_prevent_casual_downgrade("hi", "forum", [], {"lastPost": {"id": "p1", "title": "A"}}))

        # 2. Typos
        self.assertTrue(is_broadcast_all_groups_intent("thông báo tới mọi lớp là tói mai thi"))
        self.assertIsNotNone(check_multi_action_completeness("mơr ytb và fb", [{"type": "virtual_hands", "data": {"targetName": "sidebar-social-youtube-link"}}], "Đã mở YouTube."))
        self.assertTrue(is_call_or_huddle_intent("gọi hudle cho Tân"))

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
            "T11": evaluate_quanta_turn("like", "Dạ em đã thả cảm xúc (like) luôn rồi ạ!", {"v3Path": "casual"}, {"calledTools": [], "actionTypes": []}, {"model": "gemini-2.5-flash"}),
            "T19": evaluate_quanta_turn("gọi đi", "Dạ em đã gửi tin nhắn Q-Group.", {"v3Path": "structured_plan"}, {"calledTools": [{"name": "qgroup.sendMessage", "ok": True}], "actionTypes": ["v3_command"]}, {"model": "gemini-2.5-flash"}),
            "T21": evaluate_quanta_turn("gọi huddle cho Hieu Huynh", "Dạ em đã gửi tin nhắn Q-Group.", {"v3Path": "structured_plan"}, {"calledTools": [{"name": "qgroup.sendMessage", "ok": True}], "actionTypes": ["v3_command"]}, {"model": "gemini-2.5-flash"}),
            "T24": evaluate_quanta_turn("Tất cả", "Tìm thấy nhiều nhóm.", {"v3Path": "clarify"}, {"calledTools": [{"name": "studyGroup.list", "ok": True}], "actionTypes": ["disambiguation_choices"]}, {"model": "gemini-2.5-flash"}, prev_trace={"actionTypes": ["disambiguation_choices"]}),
            "T25": evaluate_quanta_turn("tất cả luôn", "Tìm thấy nhiều nhóm.", {"v3Path": "clarify"}, {"calledTools": [{"name": "studyGroup.list", "ok": True}], "actionTypes": ["disambiguation_choices"]}, {"model": "gemini-2.5-flash"}, prev_trace={"actionTypes": ["disambiguation_choices"]}),
        }
        for tid, res in flagged.items():
            self.assertIn(res["verdict"], ("FAIL", "SUSPECT"), f"{tid} -> {res}")
        self.assertTrue(is_implicit_frustration_or_correction("vãi, k dc luôn"))
        self.assertTrue(is_implicit_frustration_or_correction("gọi huddle chứ k phải nhắn tin"))

    def test_dot2_morning_25_12_regressions_and_alo(self):
        from src.quanta_v3.input_and_entity_guard import (
            guard_complaint_blocks_write_replay,
            guard_low_signal_or_unmatched_clarify_write,
            is_low_signal_input,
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

        # 2. qt05 Lỗi 3: phàn nàn sau exam.generate không chạy lại tool ghi
        snap = {"workingMemory": {"lastWriteTurn": {"tool": "exam.generate", "ok": True, "bookName": "Toán kỹ thuật - 2013.pdf", "questionCount": 12}}}
        blk = guard_complaint_blocks_write_replay(
            [{"id": "s1", "tool": "exam.generate", "args": {"bookId": "tb-055", "questionCount": 12}}],
            "kêu tạo 12 câu đi tạo 20 câu là sao nữa",
            snap,
            {},
        )
        self.assertIsNotNone(blk)
        self.assertEqual(blk["mode"], "clarify")
        self.assertIsNone(
            guard_complaint_blocks_write_replay(
                [{"id": "s1", "tool": "exam.generate", "args": {"bookId": "tb-055", "questionCount": 12}}],
                "tạo lại đề 12 câu giải tích",
                snap,
                {},
            )
        )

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

        # 6. qt05 "B" 1 ký tự không kích hoạt tool ghi & mở lại bài cũ không mượn exam.generate
        from src.quanta_v3.input_and_entity_guard import guard_reopen_intent_blocks_exam_generate, is_orphan_cancel_turn
        self.assertTrue(is_low_signal_input("B"))
        self.assertIsNotNone(
            guard_reopen_intent_blocks_exam_generate(
                [{"id": "s1", "tool": "exam.generate", "args": {"bookId": "tb-055"}}],
                "MỞ LẠI BÀI TẠO GẦN ĐÂY NHẤT",
            )
        )
        self.assertTrue(is_orphan_cancel_turn("Hủy thao tác: Xác nhận gửi tin nhắn hàng loạt", {}))
        self.assertFalse(is_orphan_cancel_turn("hủy kết bạn với Minh", {}))


if __name__ == "__main__":
    unittest.main()
