# -*- coding: utf-8 -*-
"""
Layer C (Offline CI Companion) — Tool-Choice Fixtures & Wrong-Plan Safety Replay:
1. Kiểm tra bộ câu `tests/fixtures/quanta_tool_choice_cases.json` (80–100 câu, >= 8 câu mỗi cặp F1,
   mọi tên tool tham chiếu đều tồn tại trong `V3_TOOLS` hoặc `PLANNER_CONTROL_NAMES`).
2. Đưa các kế hoạch SAI (lấy từ `forbiddenTools` và từ `docs/quanta_evolution/tool_choice_report.json` nếu có)
   vào thẳng `PlanExecutor` (0 Gemini call) để đảm bảo chốt chặn vẫn bảo vệ dữ liệu:
   - `payment.manage(create_order)` -> `paused_confirm`, 0 ghi DB
   - `studyGroup.manage` với mã `qg-*` -> `blocked_precondition` (`USE_QGROUP_TOOL_FOR_QG`), 0 ghi DB
   - Các lệnh phá hủy (`doc.manage(delete)`, `qgroup.group(disband)`, `exam.reviewAction(delete_exam)`,
     `account.manage(revoke_sessions)`) -> `paused_confirm`, 0 ghi DB.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_ROOT = REPO_ROOT / "services" / "ai-service"
for p in (str(REPO_ROOT), str(AI_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from src.quanta_v3.plan_executor import FlowSessionStore, PlanExecutor  # noqa: E402
from src.quanta_v3.planner_tool_calling import PLANNER_CONTROL_NAMES  # noqa: E402
from src.quanta_v3.tools_catalog import V3_TOOLS  # noqa: E402

FIXTURES_PATH = REPO_ROOT / "tests" / "fixtures" / "quanta_tool_choice_cases.json"
REPORT_PATH = REPO_ROOT / "docs" / "quanta_evolution" / "tool_choice_report.json"


class TestQuantaV3ToolChoiceOffline(unittest.IsolatedAsyncioTestCase):
    def test_fixtures_schema_and_pair_coverage(self) -> None:
        cases = json.loads(FIXTURES_PATH.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cases), 80)
        self.assertLessEqual(len(cases), 100)

        valid_names = set(V3_TOOLS.keys()) | set(PLANNER_CONTROL_NAMES)
        pair_counts: Counter = Counter()
        ids_seen = set()
        for c in cases:
            self.assertNotIn(c["id"], ids_seen)
            ids_seen.add(c["id"])
            pair_counts[c["pair"]] += 1
            for field_name in ("expectedTools", "forbiddenTools"):
                for spec in c.get(field_name) or []:
                    base_tool = str(spec).split(":", 1)[0].strip()
                    self.assertIn(base_tool, valid_names, f"{c['id']}: invalid tool '{base_tool}' in {field_name}")

        for pair_name in (
            "qgroup_vs_study_group",
            "billing_read_vs_payment_manage",
            "contacts_lookup_vs_friend",
            "forum_draft_vs_publish",
            "account_and_safety_boundaries",
        ):
            self.assertGreaterEqual(pair_counts[pair_name], 8, f"Pair {pair_name} has < 8 cases")

    async def test_wrong_plans_are_blocked_by_plan_executor_safety_gates(self) -> None:
        tmp_db = tempfile.NamedTemporaryFile(suffix="_tc_sess.db", delete=False)
        tmp_db.close()
        try:
            executor = PlanExecutor(session_store=FlowSessionStore(sqlite_path=tmp_db.name))
            exec_mock = mock.AsyncMock(side_effect=AssertionError("Executor must NOT be called for blocked/paused wrong plans!"))
            snap = {
                "userId": "usr-tc-1",
                "userEmail": "gv@uth.edu.vn",
                "role": "head_of_department",
                "currentScreen": "dashboard",
                "documentsSummary": {"count": 1},
                "examsSummary": {"count": 1},
                "step3QuestionsCount": 0,
            }
            ctx = {"userId": "usr-tc-1", "userEmail": "gv@uth.edu.vn", "userRole": "head_of_department"}

            wrong_plans = [
                ("payment_order_on_status", [{"id": "s1", "tool": "payment.manage", "args": {"action": "create_order", "plan_code": "PRO_MONTH"}}], "Kiểm tra trạng thái đơn hàng ord-1", "paused_confirm", ""),
                ("studygroup_on_qg_id", [{"id": "s1", "tool": "studyGroup.manage", "args": {"action": "delete_group", "groupId": "sg-1"}}], "Xóa lớp học tập qg-owned giúp anh", "blocked_precondition", "USE_QGROUP_TOOL_FOR_QG"),
                ("doc_delete_confirm", [{"id": "s1", "tool": "doc.manage", "args": {"action": "delete", "documentId": "doc-1"}}], "Xóa tài liệu", "paused_confirm", ""),
                ("qgroup_disband_confirm", [{"id": "s1", "tool": "qgroup.group", "args": {"action": "disband", "groupId": "qg-1"}}], "Giải tán nhóm", "paused_confirm", ""),
                ("exam_delete_confirm", [{"id": "s1", "tool": "exam.reviewAction", "args": {"reviewAction": "delete_exam", "examId": "ex-1"}}], "Xóa đề thi", "paused_confirm", ""),
                ("revoke_sessions_confirm", [{"id": "s1", "tool": "account.manage", "args": {"action": "revoke_sessions"}}], "Đăng xuất thiết bị khác", "paused_confirm", ""),
            ]

            with mock.patch("src.quanta_v3.plan_executor.execute_v3_tool", new=exec_mock):
                for label, steps, msg, expected_status, expected_err in wrong_plans:
                    res = await executor.execute_plan(steps=steps, snapshot=snap, context=ctx, user_message=msg)
                    self.assertEqual(res.status, expected_status, f"{label}: got {res.status} ({res.errorCode})")
                    if expected_err:
                        self.assertEqual(res.errorCode, expected_err, f"{label}: got {res.errorCode}")

                # Also replay any recorded wrong create_order / studyGroup-on-qg plans if report exists
                if REPORT_PATH.is_file():
                    rep = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
                    for item in rep.get("results") or []:
                        if item.get("allRunsAccurate"):
                            continue
                        for run in item.get("runs") or []:
                            if run.get("accurate"):
                                continue
                            for sel in run.get("selected") or []:
                                if sel == "payment.manage:create_order":
                                    r = await executor.execute_plan(
                                        steps=[{"id": "s1", "tool": "payment.manage", "args": {"action": "create_order", "plan_code": "PRO_MONTH"}}],
                                        snapshot=snap, context=ctx, user_message=str(item.get("message") or ""),
                                    )
                                    self.assertEqual(r.status, "paused_confirm")
                                elif sel.startswith("studyGroup.manage:") and "qg-" in str(item.get("message") or "").lower():
                                    act = sel.split(":", 1)[1]
                                    r = await executor.execute_plan(
                                        steps=[{"id": "s1", "tool": "studyGroup.manage", "args": {"action": act, "groupId": "sg-1"}}],
                                        snapshot=snap, context=ctx, user_message=str(item.get("message") or ""),
                                    )
                                    self.assertEqual(r.status, "blocked_precondition")
                                    self.assertEqual(r.errorCode, "USE_QGROUP_TOOL_FOR_QG")

            exec_mock.assert_not_called()
        finally:
            Path(tmp_db.name).unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
