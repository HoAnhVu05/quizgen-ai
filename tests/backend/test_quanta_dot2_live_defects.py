# -*- coding: utf-8 -*-
"""
Đợt 2 — Bộ test tái hiện ĐỎ → XANH cho 5 lỗi mới từ 3 tài khoản test sáng 25/12 (08:46–09:15)
+ kiểm chứng quan sát "alo" (usr-lec-qt04) + lỗi phụ lặp chữ "xuất đề **đề thi**" (usr-lec-qt02).

Mỗi chốt chặn đều có test 2 chiều:
- Chiều (a): trường hợp lỗi BẮT BUỘC phải chặn / chuẩn hóa.
- Chiều (b): trường hợp hợp lệ ngược lại BẮT BUỘC phải cho qua.
"""

from __future__ import annotations

import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
AI_DIR = os.path.join(REPO_ROOT, "services", "ai-service")
if AI_DIR not in sys.path:
    sys.path.insert(0, AI_DIR)

from src.quanta_v3.executors import execute_domain_tool
from src.quanta_v3.executors import exam_exec
from src.quanta_v3.error_catalog import INTERNAL_ERR_CODE_VI_MAP
from src.quanta_v3.group_and_workflow_guard import should_prevent_casual_downgrade
from src.quanta_v3.llm_runtime import _generate_step_with_fallback
from src.quanta_v3.narrator_templates import build_fast_phase3_reply
from src.quanta_v3.plan_executor import ExecutionResult
from src.quanta_v3.planner_recovery import execute_plan_with_bounded_recovery
from src.quanta_v3.turn_truth_guard import build_casual_system_prompt
from src.quanta_v3.working_memory import extract_memory_updates_from_execution
from src.quanta_observatory import evaluate_quanta_turn


class _FakeExecutor:
    def __init__(self) -> None:
        self.called_plans = []

    async def execute_plan(self, *, steps, **kwargs):
        self.called_plans.append(list(steps))
        return ExecutionResult(ok=True, status="completed", stepsExecuted=[])


class TestQuantaDot2LiveDefects(unittest.IsolatedAsyncioTestCase):
    # ------------------------------------------------------------------
    # Lỗi 1: Yêu cầu 12 câu nhưng payload thiếu mcqCount (dẫn tới mặc định 20 ở FE)
    # ------------------------------------------------------------------
    async def test_defect1_question_count_12_populates_mcq_count_and_preserves_mixed(self):
        ctx = {
            "userId": "usr-lec-qt05",
            "userEmail": "quanta.test5@uth.edu.vn",
            "role": "lecturer",
            "activeBookId": "tb-055",
            "activeBookName": "Toán kỹ thuật - 2013.pdf",
            "_contentVerifiedBookIds": ["tb-055"],
        }
        fake_book = {"ok": True, "bookId": "tb-055", "bookName": "Toán kỹ thuật - 2013.pdf"}
        with patch.object(exam_exec, "_verify_accessible_book_async", new=AsyncMock(return_value=fake_book)):
            # (a) questionCount=12 không có mcqCount => phải map rõ mcqCount=12
            res_12 = await exam_exec.exec_exam_generate(
                {"bookId": "tb-055", "bookName": "Toán kỹ thuật - 2013.pdf", "questionCount": 12, "mode": "ui_workflow"},
                ctx,
                "soạn bộ đề thi 12 câu giải tích",
            )
            self.assertTrue(res_12.get("ok"), res_12)
            p12 = res_12["v3_command"]["params"]
            self.assertEqual(p12.get("questionCount"), 12)
            self.assertEqual(p12.get("mcqCount"), 12)

            # (b) mcqCount=4, essayCount=6 (không truyền questionCount) => tổng 10 đúng loại
            res_mix = await exam_exec.exec_exam_generate(
                {"bookId": "tb-055", "mcqCount": 4, "essayCount": 6, "mode": "ui_workflow"},
                ctx,
                "tạo đề 4 câu trắc nghiệm và 6 câu tự luận",
            )
            self.assertTrue(res_mix.get("ok"), res_mix)
            pmix = res_mix["v3_command"]["params"]
            self.assertEqual(pmix.get("questionCount"), 10)
            self.assertEqual(pmix.get("mcqCount"), 4)
            self.assertEqual(pmix.get("essayCount"), 6)

            # (c) Không nêu số câu => giữ blueprint mặc định hợp lệ (20) và ui_workflow không bị ép sai
            res_bp = await exam_exec.exec_exam_generate(
                {"bookId": "tb-055", "mode": "blueprint"},
                ctx,
                "lập ma trận đề thi cho môn Toán kỹ thuật",
            )
            self.assertTrue(res_bp.get("ok"), res_bp)
            self.assertEqual(res_bp["action"]["data"].get("questionCount"), 20)

    # ------------------------------------------------------------------
    # Lỗi 2: data-testid rò vào exam_id / questionId / postId / groupId
    # ------------------------------------------------------------------
    async def test_defect2_ui_testid_blocked_or_mapped_to_real_entity_id(self):
        # (a) exam_id là testid review-list-item-q-40244-1-btn => bị chặn chuẩn INVALID_ENTITY_ID_IS_UI_TESTID
        res_exam = await execute_domain_tool(
            "exam.list",
            {"exam_id": "review-list-item-q-40244-1-btn", "scope": "exams"},
            {"userId": "usr-lec-qt05", "userEmail": "quanta.test5@uth.edu.vn"},
            "dang sửa câu mấy vậy",
        )
        self.assertFalse(res_exam.get("ok"))
        self.assertEqual(res_exam.get("error"), "INVALID_ENTITY_ID_IS_UI_TESTID")
        self.assertIn("INVALID_ENTITY_ID_IS_UI_TESTID", INTERNAL_ERR_CODE_VI_MAP)

        # (b) Registered UI testid vào postId / groupId => bị chặn
        for tname, arg_key, bad_id in (
            ("forum.managePost", "postId", "forum-post-submit-btn"),
            ("qgroup.sendMessage", "groupId", "qgroup-header-huddle-btn"),
            ("doc.manage", "documentId", "generate-exam-start-btn"),
        ):
            r = await execute_domain_tool(
                tname,
                {arg_key: bad_id, "operation": "like", "content": "hi", "action": "preview"},
                {"userId": "usr-lec-qt05", "userEmail": "quanta.test5@uth.edu.vn"},
                "thao tác",
            )
            self.assertFalse(r.get("ok"), f"{tname}.{arg_key} accepted {bad_id}")
            self.assertEqual(r.get("error"), "INVALID_ENTITY_ID_IS_UI_TESTID", f"{tname}.{arg_key}: {r}")

        # (c) questionId là testid nhưng workspaceQuestions có thật q-40244-1 => tự ánh xạ an toàn
        ctx_ws = {
            "userId": "usr-lec-qt05",
            "userEmail": "quanta.test5@uth.edu.vn",
            "currentScreen": "review",
            "step3QuestionsCount": 1,
            "workspaceQuestions": [{"id": "q-40244-1", "question": "Câu 1"}],
        }
        res_mapped = await execute_domain_tool(
            "exam.reviewAction",
            {
                "reviewAction": "patch_question",
                "questionId": "review-list-item-q-40244-1-btn",
                "patch": {"correctAnswerId": "D"},
            },
            ctx_ws,
            "sửa câu 1",
        )
        self.assertTrue(res_mapped.get("ok"), res_mapped)
        self.assertEqual(res_mapped.get("id"), "q-40244-1")
        self.assertEqual(res_mapped["action"]["data"].get("questionId"), "q-40244-1")

        # (d) Chiều ngược: questionId thật q-40244-1 => chạy bình thường
        res_ok = await execute_domain_tool(
            "exam.reviewAction",
            {
                "reviewAction": "patch_question",
                "questionId": "q-40244-1",
                "patch": {"correctAnswerId": "D"},
            },
            ctx_ws,
            "sửa câu 1",
        )
        self.assertTrue(res_ok.get("ok"), res_ok)
        self.assertEqual(res_ok.get("id"), "q-40244-1")

    # ------------------------------------------------------------------
    # Lỗi 3: Câu phàn nàn về lượt ghi vừa rồi KHÔNG được tự chạy lại tool ghi
    # ------------------------------------------------------------------
    async def test_defect3_complaint_blocks_write_replay_but_explicit_command_runs(self):
        # Xác nhận working_memory lưu lastWriteTurn khi vừa chạy exam.generate
        wm_patch = extract_memory_updates_from_execution(
            [{"id": "s1", "tool": "exam.generate", "ok": True, "args": {"bookId": "tb-055", "questionCount": 12}}],
            {"s1": {"ok": True, "v3_command": {"params": {"bookId": "tb-055", "bookName": "Toán kỹ thuật - 2013.pdf", "questionCount": 12}}}},
        )
        self.assertIn("lastWriteTurn", wm_patch)

        wm_state = {"lastWriteTurn": wm_patch["lastWriteTurn"]}
        snapshot = {"currentScreen": "review", "workingMemory": wm_state}
        raw_steps = [{"id": "s1", "tool": "exam.generate", "args": {"bookId": "tb-055", "questionCount": 12}}]

        # (a) Phàn nàn sau exam.generate => 0 lần gọi tool ghi, chuyển clarify
        fake_exec = _FakeExecutor()
        events = []
        async for ev in execute_plan_with_bounded_recovery(
            executor=fake_exec,
            raw_steps=raw_steps,
            snapshot=snapshot,
            ctx={"userId": "usr-lec-qt05", "_safeHistory": [{"role": "assistant", "content": "Dạ em đã khởi chạy quy trình sinh đề thi từ Toán kỹ thuật - 2013.pdf."}]},
            message="kêu tạo 12 câu đi tạo 20 câu là sao nữa",
            generator=MagicMock(),
            status_callback=AsyncMock(),
            read_res=None,
            planner_sys="",
            planner_contents=[],
            planner_tools=[],
            token_tally={},
            executed_plan=[],
            bridge=None,
            is_sim_llm=True,
            turn_deadline=None,
        ):
            events.append(ev)
        done = next(e for e in events if e.get("type") == "_exec_recovery_done")
        self.assertEqual(len(fake_exec.called_plans), 0, "Complaint must NOT replay write tool!")
        self.assertEqual(done.get("mode"), "clarify")

        # (b) Chiều ngược: Lệnh thật "tạo lại đề 12 câu giải tích" => VẪN ĐƯỢC CHẠY
        fake_exec_ok = _FakeExecutor()
        events_ok = []
        async for ev in execute_plan_with_bounded_recovery(
            executor=fake_exec_ok,
            raw_steps=raw_steps,
            snapshot=snapshot,
            ctx={"userId": "usr-lec-qt05", "_safeHistory": []},
            message="tạo lại đề 12 câu giải tích",
            generator=MagicMock(),
            status_callback=AsyncMock(),
            read_res=None,
            planner_sys="",
            planner_contents=[],
            planner_tools=[],
            token_tally={},
            executed_plan=[],
            bridge=None,
            is_sim_llm=True,
            turn_deadline=None,
        ):
            events_ok.append(ev)
        self.assertEqual(len(fake_exec_ok.called_plans), 1, "Explicit recreate command must run!")

    # ------------------------------------------------------------------
    # Lỗi 4: Gõ "h" (hoặc chuỗi vô nghĩa) khi đang chờ chọn sách KHÔNG được gọi exam.generate
    # ------------------------------------------------------------------
    async def test_defect4_low_signal_or_unmatched_clarify_blocks_write(self):
        # (a1) Router downgrade guard không ép "h" / "hnnthhgnht" sang action_command
        wm = {"lastDoc": {"id": "tb-055", "name": "Toán kỹ thuật - 2013.pdf"}}
        hist_clarify = [{"role": "assistant", "content": "Thầy/Cô muốn chọn giáo trình nào ạ?"}]
        self.assertIsNone(should_prevent_casual_downgrade("h", "dashboard", hist_clarify, wm, has_paused_clarify=True))
        self.assertIsNone(should_prevent_casual_downgrade("hnnthhgnht", "dashboard", hist_clarify, wm, has_paused_clarify=True))

        # (a2) Execution guard chặn 0 lần gọi exam.generate khi user gõ "h" sau phiên clarify chờ chọn sách
        superseded = {
            "entityType": "clarify_intent",
            "pendingTool": "exam.generate",
            "question": "Thầy/Cô muốn tạo đề từ giáo trình nào ạ?",
            "choices": [
                {"index": 1, "id": "tb-055", "label": "Toán kỹ thuật - 2013.pdf"},
                {"index": 2, "id": "tb-090", "label": "Giải tích nâng cao.pdf"},
            ],
        }
        fake_exec = _FakeExecutor()
        events = []
        async for ev in execute_plan_with_bounded_recovery(
            executor=fake_exec,
            raw_steps=[{"id": "s1", "tool": "exam.generate", "args": {"bookId": "tb-090", "questionCount": 10}}],
            snapshot={"currentScreen": "dashboard"},
            ctx={"userId": "usr-lec-qt05", "_supersededClarifySession": superseded},
            message="h",
            generator=MagicMock(),
            status_callback=AsyncMock(),
            read_res=None,
            planner_sys="",
            planner_contents=[],
            planner_tools=[],
            token_tally={},
            executed_plan=[],
            bridge=None,
            is_sim_llm=True,
            turn_deadline=None,
        ):
            events.append(ev)
        done = next(e for e in events if e.get("type") == "_exec_recovery_done")
        self.assertEqual(len(fake_exec.called_plans), 0, "'h' must NOT trigger exam.generate!")
        self.assertEqual(done.get("mode"), "clarify")

        # (b) Chiều ngược: Câu trả lời rõ tên sách => vẫn cho qua chạy bình thường
        fake_exec_ok = _FakeExecutor()
        async for _ in execute_plan_with_bounded_recovery(
            executor=fake_exec_ok,
            raw_steps=[{"id": "s1", "tool": "exam.generate", "args": {"bookId": "tb-055", "questionCount": 12}}],
            snapshot={"currentScreen": "dashboard"},
            ctx={"userId": "usr-lec-qt05", "_supersededClarifySession": superseded},
            message="Toán kỹ thuật - 2013.pdf",
            generator=MagicMock(),
            status_callback=AsyncMock(),
            read_res=None,
            planner_sys="",
            planner_contents=[],
            planner_tools=[],
            token_tally={},
            executed_plan=[],
            bridge=None,
            is_sim_llm=True,
            turn_deadline=None,
        ):
            pass
        self.assertEqual(len(fake_exec_ok.called_plans), 1, "Matched book reply must run!")

    # ------------------------------------------------------------------
    # Lỗi 5: fallback_model phải so với primaryModel cấu hình (không phải model đã promote sau cooldown)
    # ------------------------------------------------------------------
    def test_defect5_fallback_model_flag_uses_configured_primary(self):
        fake_resp = SimpleNamespace(usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=5))
        fake_client = MagicMock()
        fake_client.models.generate_content.return_value = fake_resp

        # Giả lập generator.model_name đã bị promote thành gemini-2.5-flash do cooldown ở lượt trước
        gen = SimpleNamespace(model_name="gemini-2.5-flash", api_keys=["k-test"], current_key_idx=0)
        tally_fb = {}
        with patch("src.quanta_v3.llm_runtime._load_generator_helpers", return_value=(1, lambda x: x, lambda k: fake_client, lambda k: "fp1")), \
             patch("src.quanta_v3.llm_runtime.is_model_in_cooldown", return_value=False), \
             patch("src.quanta_v3.llm_runtime.get_quanta_model_ladder", side_effect=lambda primary_model=None, role=None: ["gemini-3-flash-preview", "gemini-2.5-flash"] if primary_model is None else [primary_model, "gemini-3-flash-preview"]):
            _generate_step_with_fallback(gen, "sys", ["hi"], tools=None, token_tally=tally_fb, model_role="planner")

        self.assertEqual(tally_fb.get("primaryModel"), "gemini-3-flash-preview")
        self.assertEqual(tally_fb.get("actualModel"), "gemini-2.5-flash")
        self.assertTrue(tally_fb.get("fallbackModel"), f"Expected fallbackModel=True, got {tally_fb}")

        # Chấm trace phải gắn SUSPECT 80
        audit = evaluate_quanta_turn(
            user_query="tạo đề 12 câu",
            reply_text="Dạ em đã khởi chạy quy trình sinh đề thi.",
            routing={"routeMode": "onnx_router_int8"},
            telemetry={
                "calledTools": [{"name": "exam.generate", "ok": True}],
                "toolErrors": [],
                "verifierFlags": ["fallback_model"],
                "actionTypes": ["virtual_hands"],
            },
            usage={"model": "gemini-2.5-flash", "primaryModel": "gemini-3-flash-preview", "fallbackModel": True},
        )
        self.assertEqual(audit.get("verdict"), "SUSPECT")
        self.assertLessEqual(audit.get("autoScore", audit.get("auto_score", 100)), 80)

        # (b) Chiều ngược: actual == configured primary => không gắn cờ fallback_model
        gen_ok = SimpleNamespace(model_name="gemini-3-flash-preview", api_keys=["k-test"], current_key_idx=0)
        tally_ok = {}
        with patch("src.quanta_v3.llm_runtime._load_generator_helpers", return_value=(1, lambda x: x, lambda k: fake_client, lambda k: "fp1")), \
             patch("src.quanta_v3.llm_runtime.is_model_in_cooldown", return_value=False), \
             patch("src.quanta_v3.llm_runtime.get_quanta_model_ladder", return_value=["gemini-3-flash-preview", "gemini-2.5-flash"]):
            _generate_step_with_fallback(gen_ok, "sys", ["hi"], tools=None, token_tally=tally_ok, model_role="planner")
        self.assertFalse(tally_ok.get("fallbackModel", False))

    # ------------------------------------------------------------------
    # Lỗi phụ qt02: examTitle rỗng làm lặp chữ "xuất đề **đề thi**"
    # ------------------------------------------------------------------
    def test_defect5_bonus_exam_export_no_duplicate_de_thi(self):
        exec_empty = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[{"id": "s1", "tool": "exam.export", "ok": True}],
            v3Commands=[{"commandId": "exam.export", "params": {"format": "docx", "examTitle": ""}, "deltaPayload": {"format": "docx", "examTitle": ""}}],
        )
        txt_empty = build_fast_phase3_reply(exec_empty, lambda _: "")
        self.assertNotIn("đề **đề thi**", txt_empty.lower(), f"Got duplicated noun: {txt_empty}")

        exec_named = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[{"id": "s1", "tool": "exam.export", "ok": True}],
            v3Commands=[{"commandId": "exam.export", "params": {"format": "pdf", "examTitle": "Đề giữa kỳ 2026"}, "deltaPayload": {"format": "pdf", "examTitle": "Đề giữa kỳ 2026"}}],
        )
        txt_named = build_fast_phase3_reply(exec_named, lambda _: "")
        self.assertIn("Đề giữa kỳ 2026", txt_named)

    # ------------------------------------------------------------------
    # Quan sát thêm usr-lec-qt04: "alo" ở màn upload có lịch sử cũ "cày game"
    # ------------------------------------------------------------------
    def test_observation_qt04_alo_stays_casual_without_self_denial(self):
        hist_old = [
            {"role": "user", "content": "xóa nhóm cày game giúp tôi"},
            {"role": "assistant", "content": "Thầy/Cô xác nhận xóa nhóm cày game không ạ?"},
        ]
        wm = {"lastStudyGroup": {"id": "sg-game", "name": "cày game"}}
        self.assertIsNone(should_prevent_casual_downgrade("alo", "upload", hist_old, wm, has_paused_clarify=False))
        sys_prompt = build_casual_system_prompt("ThS. Phạm Quốc Bảo", "25/12/2026")
        self.assertIn("không", sys_prompt.lower())
        self.assertTrue(
            ("phủ nhận" in sys_prompt.lower()) or ("tra cứu" in sys_prompt.lower()),
            f"Casual prompt must forbid self-denial: {sys_prompt}",
        )


if __name__ == "__main__":
    unittest.main()
