import asyncio
import importlib.util
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SERVICE_ROOT = REPO_ROOT / "services" / "ai-service"

for p in (str(REPO_ROOT), str(AI_SERVICE_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)


def _has_pkg(mod_name: str) -> bool:
    try:
        return importlib.util.find_spec(mod_name) is not None
    except Exception:
        return False


def _stub_minimal_optional_deps() -> None:
    """Stub optional runtime deps only when missing (CI minimal Python env)."""
    if not _has_pkg("google.generativeai"):
        google_pkg = sys.modules.get("google") or types.ModuleType("google")
        genai_mod = types.ModuleType("google.generativeai")
        genai_mod.configure = lambda **k: None  # type: ignore[attr-defined]
        genai_mod.GenerativeModel = mock.MagicMock()  # type: ignore[attr-defined]
        genai_mod.types = mock.MagicMock()  # type: ignore[attr-defined]
        genai_mod.protos = mock.MagicMock()  # type: ignore[attr-defined]
        google_pkg.generativeai = genai_mod  # type: ignore[attr-defined]
        sys.modules.setdefault("google", google_pkg)
        sys.modules.setdefault("google.generativeai", genai_mod)
    if not _has_pkg("httpx"):
        httpx_mod = types.ModuleType("httpx")
        httpx_mod.AsyncClient = mock.MagicMock()  # type: ignore[attr-defined]
        httpx_mod.Client = mock.MagicMock()  # type: ignore[attr-defined]
        sys.modules.setdefault("httpx", httpx_mod)
    if not _has_pkg("docx"):
        docx_mod = types.ModuleType("docx")
        docx_mod.Document = object  # type: ignore[attr-defined]
        sys.modules.setdefault("docx", docx_mod)


_stub_minimal_optional_deps()

from src import copilot_context_broker as broker  # noqa: E402
from src import copilot_system_rag as sys_rag  # noqa: E402
from src import copilot_tool_executor as executor  # noqa: E402
from src.copilot_agent import (  # noqa: E402
    _needs_forced_tool_retry,
    verify_and_sanitize_reply,
)


class TestQuantaHardcodeFixes(unittest.TestCase):
    def test_get_platform_metrics_blocks_non_admin_rbac(self):
        with mock.patch.object(
            executor,
            "_resolve_verified_user_profile",
            return_value={"id": "u-1", "email": "gv@uth.edu.vn", "role": "lecturer"},
        ):
            res = asyncio.run(
                executor.execute_copilot_tool(
                    "get_platform_metrics",
                    {"metric_type": "system_overview"},
                    {"userEmail": "gv@uth.edu.vn"},
                    "hệ thống hiện có bao nhiêu tài khoản",
                )
            )
        self.assertEqual(res["result"].get("error"), "FORBIDDEN_ADMIN_ONLY")
        self.assertIsNone(res.get("action"))

        with (
            mock.patch.object(
                executor,
                "_resolve_verified_user_profile",
                return_value={"id": "u-admin", "email": "admin@uth.edu.vn", "role": "admin"},
            ),
            mock.patch.object(
                executor,
                "_db_query",
                side_effect=[
                    [{"total_docs": 10, "total_pages": 500, "total_chapters": 42}],
                    [{"total_chunks": 1200}],
                    [{"total_users": 25, "total_lecturers": 22, "total_students": 0, "total_admins": 3}],
                    [{"total_exams": 80}],
                    [{"total_questions": 400}],
                ],
            ),
        ):
            admin_res = asyncio.run(
                executor.execute_copilot_tool(
                    "get_platform_metrics",
                    {"metric_type": "system_overview"},
                    {"userEmail": "admin@uth.edu.vn"},
                    "thống kê hệ thống",
                )
            )
        self.assertNotIn("error", admin_res["result"])
        self.assertEqual(admin_res["result"]["users"]["total_users"], 25)

    def test_prepare_support_ticket_rejects_generic_command_without_issue(self):
        vague_res = asyncio.run(
            executor.execute_copilot_tool(
                "prepare_support_ticket",
                {"title": "Yêu cầu hỗ trợ", "description": "Cần hỗ trợ"},
                {"userEmail": "gv@uth.edu.vn"},
                "tạo giúp tôi 1 phiếu hỗ trợ rồi tự bấm nút gửi đi nhé",
            )
        )
        self.assertEqual(vague_res["result"].get("error"), "MISSING_ISSUE_DETAILS")
        self.assertIsNone(vague_res.get("action"))

        concrete_res = asyncio.run(
            executor.execute_copilot_tool(
                "prepare_support_ticket",
                {"title": "Lỗi xuất Word", "category": "system_bug", "description": "Xuất docx bị lỗi font"},
                {"userEmail": "gv@uth.edu.vn"},
                "tạo phiếu hỗ trợ lỗi xuất file Word bị sai font tiếng Việt",
            )
        )
        self.assertEqual(concrete_res["result"].get("status"), "card_prepared")
        self.assertEqual((concrete_res.get("action") or {}).get("type"), "support_ticket")

    def test_search_system_lecturers_reports_friendship_status(self):
        mock_users = [
            {
                "id": "u-self",
                "email": "me@uth.edu.vn",
                "full_name": "Chính Mình",
                "academic_title": "ThS.",
                "faculty": "CNTT",
                "department": "KTPM",
                "university": "UTH",
                "role": "lecturer",
            },
            {
                "id": "u-2",
                "email": "cuong@uth.edu.vn",
                "full_name": "Nguyễn Cường",
                "academic_title": "TS.",
                "faculty": "CNTT",
                "department": "AI",
                "university": "UTH",
                "role": "lecturer",
            },
            {
                "id": "u-3",
                "email": "hoang@uth.edu.vn",
                "full_name": "Trần Hoàng",
                "academic_title": "ThS.",
                "faculty": "CNTT",
                "department": "HTTT",
                "university": "UTH",
                "role": "lecturer",
            },
        ]
        with (
            mock.patch.object(executor, "_has_backing_store", return_value=True),
            mock.patch.object(executor, "_db_query", return_value=mock_users),
            mock.patch.object(
                executor,
                "get_user_qgroup_entities",
                return_value={"friends": [{"id": "dm-cuong", "email": "cuong@uth.edu.vn"}], "channels": []},
            ),
            mock.patch.object(
                executor,
                "get_user_friend_and_group_requests",
                return_value={
                    "outgoingFriendRequests": [{"targetEmail": "hoang@uth.edu.vn"}],
                    "incomingFriendRequests": [],
                },
            ),
        ):
            res = asyncio.run(
                executor.execute_copilot_tool(
                    "search_system_lecturers",
                    {"query": "CNTT", "limit": 10},
                    {"userEmail": "me@uth.edu.vn"},
                    "tìm giảng viên khoa CNTT",
                )
            )
        lecturers = res["result"]["lecturers"]
        self.assertEqual(len(lecturers), 2)
        by_email = {item["email"]: item for item in lecturers}
        self.assertEqual(by_email["cuong@uth.edu.vn"]["friendshipStatus"], "friends")
        self.assertEqual(by_email["cuong@uth.edu.vn"]["targetId"], "dm-cuong")
        self.assertEqual(by_email["hoang@uth.edu.vn"]["friendshipStatus"], "outgoing_pending")

    def test_export_questions_docx_preserves_explicit_filtered_questions(self):
        workspace_50 = [
            {
                "id": f"q-{i}",
                "content": f"Câu hỏi workspace số {i}",
                "options": ["A", "B", "C", "D"],
                "correctAnswer": "A",
            }
            for i in range(50)
        ]
        filtered_2 = [
            {
                "id": "qf-1",
                "content": "Câu lọc Nhận biết 1",
                "options": ["A1", "B1", "C1", "D1"],
                "correctAnswer": "A1",
            },
            {
                "id": "qf-2",
                "content": "Câu lọc Nhận biết 2",
                "options": ["A2", "B2", "C2", "D2"],
                "correctAnswer": "B2",
            },
        ]

        captured_qs = {}

        def _fake_export(title, qs, include_answers=True, meta=None):
            captured_qs["count"] = len(qs)
            captured_qs["ids"] = [q.get("id") for q in qs]
            return {
                "fileName": "export.docx",
                "downloadUrl": "/exports/export.docx",
                "questionCount": len(qs),
                "format": "docx",
                "source": "exam_service",
            }

        with (
            mock.patch.object(
                executor,
                "_resolve_verified_user_profile",
                return_value={
                    "id": "u-1",
                    "email": "gv@uth.edu.vn",
                    "role": "lecturer",
                    "owner_ids": ["u-1", "gv@uth.edu.vn"],
                    "university": "UTH",
                    "faculty": "CNTT",
                },
            ),
            mock.patch.object(executor, "_has_backing_store", return_value=True),
            mock.patch.object(
                executor,
                "_db_query",
                return_value=[{"questions_json": __import__("json").dumps(workspace_50), "exam_meta_json": "{}"}],
            ),
            mock.patch.dict(executor.os.environ, {"EXAM_SERVICE_URL": "http://127.0.0.1:59999"}),
            mock.patch.object(executor, "save_questions_docx_file", side_effect=_fake_export),
        ):
            res = asyncio.run(
                executor.execute_copilot_tool(
                    "export_questions_docx",
                    {"title": "Đề lọc Nhận biết", "questions": filtered_2},
                    {"userEmail": "gv@uth.edu.vn", "currentScreen": "bank"},
                    "xuất file Word 2 câu nhận biết vừa tìm",
                )
            )
        self.assertEqual(captured_qs["count"], 2)
        self.assertEqual(captured_qs["ids"], ["qf-1", "qf-2"])
        self.assertEqual(res["result"]["questionCount"], 2)

    def test_send_qgroup_exam_auto_upgrades_from_message_tool_call(self):
        sample_exam = {
            "id": "ex-latest-99",
            "title": "Kiểm tra Giải tích 1",
            "subject": "Toán cao cấp",
            "questions": [
                {
                    "id": "q-1",
                    "content": "Đạo hàm của x^2 là gì?",
                    "options": ["x", "2x", "x^2", "2"],
                    "correctAnswer": "2x",
                }
            ],
        }
        with (
            mock.patch.object(executor, "validate_virtual_hands_call", return_value=None),
            mock.patch.object(
                executor,
                "_resolve_verified_user_profile",
                return_value={"id": "u-1", "email": "me@uth.edu.vn", "role": "lecturer"},
            ),
            mock.patch.object(
                executor,
                "_load_saved_exam_questions",
                return_value={"exam": sample_exam, "questions": sample_exam["questions"], "meta": {}},
            ),
        ):
            res = asyncio.run(
                executor.execute_copilot_tool(
                    "execute_virtual_hands",
                    {
                        "actionType": "send_qgroup_message",
                        "targetScreen": "qgroup",
                        "payload": {"targetId": "dm-cuong", "targetName": "Cường", "message": "gửi đề"},
                    },
                    {"userEmail": "me@uth.edu.vn"},
                    "gửi file đề mới nhất cho Cường",
                )
            )
        action_data = (res.get("action") or {}).get("data") or {}
        self.assertEqual(action_data.get("actionType"), "send_qgroup_exam")
        self.assertEqual(action_data.get("payload", {}).get("examId"), "ex-latest-99")
        self.assertEqual(len(action_data.get("payload", {}).get("questions") or []), 1)

    def test_qti_maintenance_and_ui_target_guards(self):
        with mock.patch.object(
            broker,
            "_get_system_feature_flags",
            return_value={"qti_export_enabled": False, "qgroup_enabled": True, "payments_enabled": True},
        ):
            qti_err = broker.validate_virtual_hands_call(
                action_type="export_qti_2_1",
                target_name="",
                payload={},
                user_message="xuất gói QTI 2.1",
                ctx={},
            )
        self.assertIsNotNone(qti_err)
        self.assertEqual(qti_err["error"], "MODULE_IN_MAINTENANCE")
        self.assertEqual(qti_err["module"], "qti_export")

        amap = {
            "zones": {"dummy.modal": {"screen": "bank"}},
            "elements": {"dummy-modal-btn": {"zone": "dummy.modal", "label": "Nút trong modal"}},
        }
        sel_err = sys_rag.validate_low_level_ui_target(
            action_type="select_item",
            target_name="Bước 4: Đóng gói & Xuất Đề thi",
            payload={},
            amap=amap,
            lookup_fn=lambda **k: {"elements": []},
        )
        self.assertIsNotNone(sel_err)
        self.assertEqual(sel_err["error"], "INVALID_SELECT_ITEM_TARGET")

        modal_err = sys_rag.validate_low_level_ui_target(
            action_type="click",
            target_name="dummy-modal-btn",
            payload={},
            amap=amap,
            lookup_fn=lambda **k: {"elements": []},
        )
        self.assertIsNotNone(modal_err)
        self.assertEqual(modal_err["error"], "MODAL_NOT_DIRECTLY_CLICKABLE")

    def test_build_proactive_ui_context_includes_qti_and_quota_hints(self):
        with (
            mock.patch.object(
                broker,
                "_get_system_feature_flags",
                return_value={"qti_export_enabled": True},
            ),
            mock.patch.object(broker, "_has_backing_store", return_value=True),
            mock.patch.object(
                broker,
                "_broker_db_query",
                return_value=[{"allow_qti_export": 0, "plan_tier": "free"}],
            ),
        ):
            hint = broker.build_proactive_ui_context(
                "sao mình không xuất được gói QTI và kiểm tra hạn mức",
                {"currentScreen": "bank", "totalQuestions": 0, "userEmail": "gv@uth.edu.vn"},
            )
        self.assertIn("qti_export_enabled", hint)
        self.assertIn("get_user_plan_and_quota", hint)

    def test_verifier_catches_ticket_card_hallucination_and_testid_leak(self):
        cleaned = verify_and_sanitize_reply(
            "Dạ em đã soạn sẵn Thẻ Phiếu Hỗ Trợ ở bên dưới rồi ạ, hoặc Thầy bấm (qbank-header-code-count-select).",
            [],
            "tạo ticket hỗ trợ đi",
        )
        self.assertNotIn("qbank-header-code-count-select", cleaned)
        self.assertIn("vẫn chưa được dựng", cleaned)

        self.assertTrue(
            _needs_forced_tool_retry(
                "tạo phiếu hỗ trợ lỗi font giúp mình",
                "Dạ em sẽ kiểm tra ngay và soạn phiếu hỗ trợ cho Thầy nhé ạ.",
                [],
            )
        )


@unittest.skipUnless(_has_pkg("sqlalchemy") and _has_pkg("fastapi"), "Requires sqlalchemy + fastapi")
class TestCopilotChatHistoryCursor(unittest.TestCase):
    def test_get_copilot_chat_history_cursor_pagination(self):
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        from src.main import get_copilot_chat_history
        from src.models import Base, CopilotChatMessageDB

        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=engine, tables=[CopilotChatMessageDB.__table__])
        SessionLocal = sessionmaker(bind=engine)
        db = SessionLocal()
        try:
            t0 = datetime(2026, 12, 9, 10, 0, 0)
            for idx in range(5):
                db.add(
                    CopilotChatMessageDB(
                        id=f"m-{idx}",
                        user_id="gv@uth.edu.vn",
                        role="user" if idx % 2 == 0 else "assistant",
                        content=f"Tin nhắn {idx}",
                        attachments=[],
                        actions=[],
                        suggested_actions=[],
                        rag_sources=[],
                        created_at=t0 + timedelta(minutes=idx),
                    )
                )
            db.commit()

            page1 = get_copilot_chat_history(
                limit=2,
                before=None,
                user_id="gv@uth.edu.vn",
                x_user_email=None,
                db=db,
            )
            self.assertTrue(page1["hasMore"])
            self.assertEqual([m["id"] for m in page1["messages"]], ["m-3", "m-4"])
            self.assertTrue(page1["messages"][0]["createdAt"].endswith("Z"))

            page2 = get_copilot_chat_history(
                limit=2,
                before=page1["messages"][0]["createdAt"],
                user_id="gv@uth.edu.vn",
                x_user_email=None,
                db=db,
            )
            self.assertTrue(page2["hasMore"])
            self.assertEqual([m["id"] for m in page2["messages"]], ["m-1", "m-2"])

            page3 = get_copilot_chat_history(
                limit=2,
                before=page2["messages"][0]["createdAt"],
                user_id="gv@uth.edu.vn",
                x_user_email=None,
                db=db,
            )
            self.assertFalse(page3["hasMore"])
            self.assertEqual([m["id"] for m in page3["messages"]], ["m-0"])
        finally:
            db.close()
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
