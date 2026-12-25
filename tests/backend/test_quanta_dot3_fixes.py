# -*- coding: utf-8 -*-
"""
Đợt 3 — Bộ test ĐỎ → XANH cho Nhóm 3A (đầu nối thực thi) & Nhóm 3B (tầng não & năng lực).

Nguồn bằng chứng: log 09:43–09:45 của `avanimechannel@gmail.com` và 09:26–09:30 của `usr-lec-qt05`.
Mỗi chốt chặn đều có test 2 chiều (chặn đúng / cho qua đúng).
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
AI_DIR = os.path.join(REPO_ROOT, "services", "ai-service")
if AI_DIR not in sys.path:
    sys.path.insert(0, AI_DIR)

from src.quanta_observatory import evaluate_quanta_turn
from src.quanta_v3.executors.support_exec import exec_ui_open_view
from src.quanta_v3.input_and_entity_guard import (
    guard_reopen_intent_blocks_exam_generate,
    is_low_signal_input,
    is_orphan_cancel_turn,
)
from src.quanta_v3.narrator_templates import build_fast_phase3_reply
from src.quanta_v3.plan_executor import ExecutionResult, PlanExecutor
from src.quanta_v3.tools_catalog import V3_TOOLS
from src.quanta_v3.turn_truth_guard import build_casual_system_prompt
from src.quanta_v3.v3_command_normalizer import _normalize_v3_command


class TestQuantaDot3Fixes(unittest.IsolatedAsyncioTestCase):
    # ------------------------------------------------------------------
    # 3A.1: select_item được chuẩn hóa sang ui.interact + Single Source of Truth UI verbs
    # ------------------------------------------------------------------
    async def test_3a1_select_item_normalizes_to_ui_interact_with_element_id(self):
        # Test qua normalizer trực tiếp (trước sửa: trả commandId == 'ui.openView' do thiếu 'select_item')
        norm = _normalize_v3_command(
            "ui.openView",
            {
                "actionType": "select_item",
                "targetName": "qgroup-conversation-item",
                "itemId": "dm-1795172998430",
                "kind": "qgroup",
                "targetScreen": "qgroup",
            },
            {
                "ok": True,
                "v3_command": {
                    "command": "ui.openView",
                    "targetScreen": "qgroup",
                    "params": {
                        "actionType": "select_item",
                        "targetName": "qgroup-conversation-item",
                        "itemId": "dm-1795172998430",
                        "kind": "qgroup",
                    },
                },
            },
        )
        self.assertIsNotNone(norm)
        self.assertEqual(norm.get("commandId"), "ui.interact")
        self.assertEqual(norm["params"].get("actionType"), "select_item")
        self.assertEqual(norm["params"].get("elementId"), "qgroup-conversation-item")
        self.assertEqual(norm["params"].get("itemId"), "dm-1795172998430")

        # Test qua exec_ui_open_view
        res = await exec_ui_open_view(
            {
                "actionType": "select_item",
                "targetName": "qgroup-conversation-item",
                "itemId": "dm-1795172998430",
                "kind": "qgroup",
                "targetScreen": "qgroup",
            },
            {"userId": "usr-lec-005", "userRole": "lecturer", "currentScreen": "qgroup"},
            "gọi cho Văn Tân",
        )
        self.assertTrue(res.get("ok"), res)
        self.assertEqual(res["v3_command"].get("command"), "ui.interact")
        self.assertEqual(res["v3_command"]["params"].get("elementId"), "qgroup-conversation-item")
        self.assertEqual(res["v3_command"]["params"].get("itemId"), "dm-1795172998430")

        # Single source JSON file exists and matches
        verbs_path = Path(REPO_ROOT) / "src" / "config" / "quantaUIVerbs.json"
        self.assertTrue(verbs_path.is_file(), "Missing src/config/quantaUIVerbs.json")
        verbs_data = json.loads(verbs_path.read_text(encoding="utf-8"))
        self.assertIn("select_item", verbs_data.get("interactVerbs") or [])

    # ------------------------------------------------------------------
    # 3A.2: currentScreen cập nhật giữa các bước sau navigate trong cùng plan
    # ------------------------------------------------------------------
    async def test_3a2_navigate_updates_current_screen_for_subsequent_steps(self):
        pe = PlanExecutor()
        snapshot = {"userId": "usr-lec-005", "role": "lecturer", "currentScreen": "upload", "visibleTestIds": ["upload-dropzone-btn"]}
        ctx = {"userId": "usr-lec-005", "userRole": "lecturer", "currentScreen": "upload", "visibleTestIds": ["upload-dropzone-btn"]}
        steps = [
            {"id": "s1", "tool": "ui.openView", "args": {"actionType": "navigate", "targetScreen": "qgroup"}},
            {
                "id": "s2",
                "tool": "ui.openView",
                "args": {
                    "actionType": "select_item",
                    "targetName": "qgroup-conversation-item",
                    "itemId": "dm-1795172998430",
                    "kind": "qgroup",
                },
            },
            {
                "id": "s3",
                "tool": "ui.openView",
                "args": {"actionType": "click", "targetName": "qgroup-header-huddle-btn"},
            },
        ]
        with patch("src.quanta_v3.executors.support_exec.get_system_feature_flags", return_value={"qgroup_enabled": True}):
            res = await pe.execute_plan(
                steps=steps,
                snapshot=snapshot,
                context=ctx,
                user_message="gọi cho Tân",
                enforce_preconditions=False,
            )
        self.assertTrue(res.ok, f"Expected ok=True after navigate->select_item->click, got {res.errorCode}: {res.errorMessage}")
        self.assertEqual(res.status, "completed")
        self.assertEqual(len(res.v3Commands), 3)
        self.assertEqual(res.v3Commands[1].get("commandId"), "ui.interact")
        self.assertEqual(res.v3Commands[1]["params"].get("elementId"), "qgroup-conversation-item")

        # Chiều ngược: bấm nút Huddle trực tiếp từ upload (KHÔNG navigate) => vẫn bị chặn OFF_SCREEN
        with patch("src.quanta_v3.executors.support_exec.get_system_feature_flags", return_value={"qgroup_enabled": True}):
            res_bad = await pe.execute_plan(
                steps=[{"id": "s1", "tool": "ui.openView", "args": {"actionType": "click", "targetName": "qgroup-header-huddle-btn"}}],
                snapshot={"userId": "usr-lec-005", "role": "lecturer", "currentScreen": "upload", "visibleTestIds": ["upload-dropzone-btn"]},
                context={"userId": "usr-lec-005", "userRole": "lecturer", "currentScreen": "upload", "visibleTestIds": ["upload-dropzone-btn"]},
                user_message="gọi cho Tân",
                enforce_preconditions=False,
            )
        self.assertFalse(res_bad.ok)
        self.assertEqual(res_bad.errorCode, "UI_ELEMENT_OFF_SCREEN")

    # ------------------------------------------------------------------
    # 3A.3: Bấm Hủy xác nhận không bị chấm FAIL & hủy lặp lần 2 an toàn
    # ------------------------------------------------------------------
    def test_3a3_cancel_turn_passes_auditor_and_orphan_cancel_detected(self):
        audit = evaluate_quanta_turn(
            user_query="Hủy thao tác: Xác nhận gửi tin nhắn hàng loạt",
            reply_text="Dạ vâng, em đã hủy thao tác vừa rồi ạ. Thầy/Cô cần hỗ trợ việc khác cứ nhắn em nhé!",
            routing={"routeMode": "resume_flow", "v3Path": "resume_flow"},
            telemetry={"calledTools": [], "toolErrors": [], "verifierFlags": [], "actionTypes": []},
            usage={"model": "gemini-3-flash-preview"},
        )
        self.assertEqual(audit.get("verdict"), "PASS", f"Cancel turn must PASS, got {audit}")
        self.assertGreaterEqual(audit.get("autoScore", 0), 85)

        # Orphan cancel (lần 2 khi paused_session đã đóng)
        self.assertTrue(is_orphan_cancel_turn("Hủy thao tác: Xác nhận gửi tin nhắn hàng loạt", {}))
        self.assertTrue(is_orphan_cancel_turn("bất kỳ", {"disambiguationChoiceId": "__cancel__"}))
        # Chiều ngược: câu hỏi nghiệp vụ thật chứa từ "hủy" KHÔNG được coi là orphan cancel
        self.assertFalse(is_orphan_cancel_turn("hủy kết bạn với Minh", {}))
        self.assertFalse(is_orphan_cancel_turn("hủy đơn hàng Pro", {}))

    # ------------------------------------------------------------------
    # 3A.4: Xác nhận & thuyết minh broadcast tổng hợp ĐỦ cả 2 vế (Q-Group + Lớp học tập)
    # ------------------------------------------------------------------
    async def test_3a4_broadcast_confirm_and_reply_cover_both_domains(self):
        pe = PlanExecutor()
        steps = [
            {"id": "s1", "tool": "qgroup.sendMessage", "args": {"scope": "all_groups", "message": "helo"}},
            {"id": "s2", "tool": "studyGroup.manage", "args": {"action": "send_message", "scope": "all_groups", "content": "helo"}},
        ]
        res_pause = await pe.execute_plan(
            steps=steps,
            snapshot={"userId": "usr-lec-005", "role": "lecturer", "currentScreen": "dashboard"},
            context={"userId": "usr-lec-005", "userRole": "lecturer", "currentScreen": "dashboard"},
            user_message="gửi tin nhắn đến tất cả các nhóm: helo",
            enforce_preconditions=False,
        )
        self.assertEqual(res_pause.status, "paused_confirm")
        confirm_act = next(a for a in res_pause.actions if a.get("type") == "confirmation_required")
        summary_low = (confirm_act["data"].get("summary") or "").lower()
        target_low = (confirm_act["data"].get("targetLabel") or "").lower()
        combined = summary_low + " " + target_low
        self.assertIn("q-group", combined, f"Confirm missing Q-Group: {confirm_act['data']}")
        self.assertIn("lớp học tập", combined, f"Confirm missing study groups: {confirm_act['data']}")

        # Thuyết minh sau khi chạy xong cả 2 bước ghi
        exec_done = ExecutionResult(
            ok=True,
            status="completed",
            stepsExecuted=[
                {"id": "s1", "tool": "qgroup.sendMessage", "ok": True},
                {"id": "s2", "tool": "studyGroup.manage", "ok": True},
            ],
            stepOutputs={
                "s1": {"ok": True, "recipientCount": 1},
                "s2": {"ok": True, "targetCount": 2, "groupNames": ["Lớp 12A8", "Lớp 12A4"]},
            },
            v3Commands=[
                {
                    "commandId": "qgroup.sendMessage",
                    "params": {"scope": "all_groups", "recipientCount": 1, "message": "helo"},
                    "deltaPayload": {"scope": "all_groups", "recipientCount": 1},
                },
                {
                    "commandId": "studyGroup.manage",
                    "params": {"action": "send_message", "scope": "all_groups", "content": "helo", "sentCount": 2, "groupNames": ["Lớp 12A8", "Lớp 12A4"]},
                    "deltaPayload": {"action": "send_message", "scope": "all_groups", "sentCount": 2, "groupNames": ["Lớp 12A8", "Lớp 12A4"]},
                },
            ],
        )
        reply = build_fast_phase3_reply(exec_done, lambda _: "")
        self.assertIn("q-group", reply.lower(), f"Reply missing Q-Group part: {reply}")
        self.assertIn("lớp học tập", reply.lower(), f"Reply missing study group part: {reply}")
        self.assertIn("Lớp 12A8", reply)

    # ------------------------------------------------------------------
    # 3B.5: patch_question hướng dẫn đổi mức Bloom phải viết lại nội dung câu hỏi
    # ------------------------------------------------------------------
    def test_3b5_patch_question_bloom_guidance_in_catalog(self):
        rev_desc = str(V3_TOOLS["exam.reviewAction"].get("description") or "").lower()
        patch_props = V3_TOOLS["exam.reviewAction"]["schema"].properties["patch"].properties
        bloom_desc = str(getattr(patch_props["bloomLevel"], "description", "") or "").lower()
        self.assertTrue(
            "viết lại" in rev_desc or "biên tập lại" in rev_desc or "viết lại" in bloom_desc or "biên tập lại" in bloom_desc,
            f"Missing Bloom rewrite guidance in exam.reviewAction: {rev_desc} | {bloom_desc}",
        )

    # ------------------------------------------------------------------
    # 3B.6: Mở lại bài cũ không mượn exam.generate & casual có ngữ cảnh lastWriteTurn
    # ------------------------------------------------------------------
    def test_3b6_reopen_blocks_exam_generate_and_casual_sees_last_write_turn(self):
        blk = guard_reopen_intent_blocks_exam_generate(
            [{"id": "s1", "tool": "exam.generate", "args": {"bookId": "tb-055", "questionCount": 12}}],
            "MỞ LẠI BÀI TẠO GẦN ĐÂY NHẤT",
        )
        self.assertIsNotNone(blk, "Must block exam.generate for reopen intent")
        self.assertEqual(blk.get("mode"), "clarify")

        # Chiều ngược: lệnh tạo đề mới vẫn đi qua
        ok_new = guard_reopen_intent_blocks_exam_generate(
            [{"id": "s1", "tool": "exam.generate", "args": {"bookId": "tb-055", "questionCount": 12}}],
            "tạo bộ đề mới 12 câu giải tích",
        )
        self.assertIsNone(ok_new)

        # Casual prompt nhúng lastWriteTurn
        prompt = build_casual_system_prompt(
            "Thầy Linh",
            "25/12/2026",
            working_memory={"lastWriteTurn": {"tool": "exam.generate", "bookName": "Toán kỹ thuật - 2013.pdf", "questionCount": 12}},
        )
        self.assertIn("Toán kỹ thuật - 2013.pdf", prompt)
        self.assertIn("12", prompt)

    # ------------------------------------------------------------------
    # 3B.7: Xác nhận Đợt 2 + "B"
    # ------------------------------------------------------------------
    def test_3b7_single_char_B_blocked_as_low_signal(self):
        self.assertTrue(is_low_signal_input("B"))
        self.assertTrue(is_low_signal_input("h"))
        self.assertFalse(is_low_signal_input("2"))


if __name__ == "__main__":
    unittest.main()
