import importlib.util
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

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


if not _has_pkg("google.generativeai"):
    genai_client = types.ModuleType("google.generativeai.client")
    genai_types = types.ModuleType("google.generativeai.types")
    genai_mod = types.ModuleType("google.generativeai")
    genai_mod.configure = lambda **k: None
    genai_mod.GenerativeModel = mock.MagicMock()
    genai_mod.types = mock.MagicMock()
    genai_mod.protos = SimpleNamespace(
        Type=SimpleNamespace(STRING="STRING", INTEGER="INTEGER", BOOLEAN="BOOLEAN", OBJECT="OBJECT", ARRAY="ARRAY"),
        Schema=lambda **kw: SimpleNamespace(**kw),
        FunctionDeclaration=lambda **kw: SimpleNamespace(**kw),
        Tool=lambda **kw: SimpleNamespace(**kw),
    )
    sys.modules.setdefault("google.generativeai.client", genai_client)
    sys.modules.setdefault("google.generativeai.types", genai_types)
    sys.modules.setdefault("google.generativeai", genai_mod)
    sys.modules.setdefault("google", SimpleNamespace(generativeai=genai_mod))

from fastapi import HTTPException  # noqa: E402
from src.auth import require_admin_actor  # noqa: E402
from src.database import Base  # noqa: E402
from src import quanta_observatory as obs  # noqa: E402


class TestQuantaObservatoryAndGate(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.engine = create_engine(f"sqlite:///{self._tmp.name}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=self.engine)
        obs.ensure_observatory_schema(self.engine)
        self.Session = sessionmaker(bind=self.engine)

    def tearDown(self):
        try:
            self.engine.dispose()
        except Exception:
            pass
        Path(self._tmp.name).unlink(missing_ok=True)

    def test_four_signal_auto_evaluation_and_implicit_user_rejection(self):
        db = self.Session()
        try:
            # 1. Clean turn -> PASS (100)
            tid_ok = obs.record_observatory_turn(
                db,
                user_id="u-1",
                user_email="gv1@uth.edu.vn",
                message="Xem gói cước của tôi còn bao nhiêu token?",
                context={"currentScreen": "dashboard"},
                final_event={
                    "reply": "Hiện tại thầy đang dùng gói FREE còn 30.000 token.",
                    "routing": {"domains": ["billing_support"], "routeMode": "semantic_e5", "toolCount": 7},
                    "telemetry": {
                        "latencyMs": 1850,
                        "calledTools": [{"name": "get_user_plan_and_quota", "ok": True, "latencyMs": 32}],
                        "toolErrors": [],
                        "verifierFlags": [],
                        "incidentTriggered": False,
                    },
                    "usage": {"promptTokens": 12500, "completionTokens": 120, "model": "gemini-2.5-flash"},
                },
            )
            self.assertIsNotNone(tid_ok)

            # 2. UI lookup miss turn -> FAIL
            tid_ui_fail = obs.record_observatory_turn(
                db,
                user_id="u-1",
                user_email="gv1@uth.edu.vn",
                message="Bấm nút đổi mật khẩu",
                context={"currentScreen": "dashboard"},
                final_event={
                    "reply": "Không tìm thấy nút này.",
                    "routing": {"domains": ["billing_support"], "routeMode": "semantic_e5", "toolCount": 7},
                    "telemetry": {
                        "latencyMs": 2200,
                        "calledTools": [{"name": "execute_virtual_hands", "ok": False, "errorCode": "UI_ELEMENT_NOT_FOUND"}],
                        "toolErrors": ["execute_virtual_hands:UI_ELEMENT_NOT_FOUND"],
                        "verifierFlags": [],
                    },
                    "usage": {"promptTokens": 11000, "completionTokens": 60},
                },
            )

            # 3. Clean turn that user rejects at next turn -> retroactively flipped to FAIL (user_rejected)
            tid_rejected = obs.record_observatory_turn(
                db,
                user_id="u-2",
                user_email="gv2@uth.edu.vn",
                message="Mở hội nhóm Q-Group giúp tôi",
                context={"currentScreen": "dashboard"},
                final_event={
                    "reply": "Đã mở diễn đàn cho thầy.",
                    "routing": {"domains": ["qgroup_forum"], "routeMode": "semantic_e5", "toolCount": 11},
                    "telemetry": {"latencyMs": 1400, "calledTools": [{"name": "execute_virtual_hands", "ok": True}]},
                    "usage": {"promptTokens": 9000, "completionTokens": 50},
                },
            )
            _ = obs.record_observatory_turn(
                db,
                user_id="u-2",
                user_email="gv2@uth.edu.vn",
                message="Nhầm rồi, không phải cái này làm lại đi",
                context={"currentScreen": "forum"},
                final_event={
                    "reply": "Xin lỗi thầy, em mở lại Q-Group ngay.",
                    "routing": {"domains": ["qgroup_forum"], "routeMode": "semantic_e5", "toolCount": 11},
                    "telemetry": {"latencyMs": 1500, "calledTools": [{"name": "execute_virtual_hands", "ok": True}]},
                    "usage": {"promptTokens": 9200, "completionTokens": 55},
                },
            )

            # Explicit thumbs down on u-1 first turn
            fb = obs.record_user_feedback(db, "u-1", tid_ok, "down", reason="Sai số liệu")
            self.assertEqual(fb["verdict"], "FAIL")

            ov = obs.get_observatory_overview(db, days=7)
            self.assertEqual(ov["kpis"]["totalTurns"], 4)
            self.assertGreaterEqual(ov["kpis"]["failCount"], 3)
            self.assertEqual(ov["kpis"]["dislikeCount"], 1)

            listed = obs.list_observatory_traces(db, verdict="FAIL")
            rej_item = next((x for x in listed["items"] if x["id"] == tid_rejected), None)
            self.assertIsNotNone(rej_item)
            assert rej_item is not None
            self.assertEqual(rej_item["failCategory"], "user_rejected")

            # Freeze & Resolve lifecycle without mutating real repo file during test
            with mock.patch.object(obs, "_resolve_evo_dir", return_value=None):
                fr = obs.freeze_trace_to_gate(db, tid_ui_fail)
                self.assertTrue(fr["trace"]["frozenInGate"])
                res = obs.resolve_trace(db, tid_ui_fail, resolution_status="FIXED", fixed_version="v2.1")
                self.assertEqual(res["resolutionStatus"], "FIXED")
                self.assertEqual(res["fixedVersion"], "v2.1")
        finally:
            db.close()

    def test_evolution_ledger_seeds_and_admin_rbac_enforced(self):
        db = self.Session()
        try:
            releases = obs.get_evolution_history(db)
            versions = [r["version"] for r in releases]
            self.assertIn("v1.0", versions)
            self.assertIn("v2.0", versions)
            gate = obs.get_release_gate_report(db)
            self.assertIn(gate["overallStatus"], ("PASSED", "PASSED_WITH_STALE"))
            self.assertGreaterEqual(len(gate["checks"]), 5)
        finally:
            db.close()

        # Non-admin request blocked (403)
        with mock.patch.dict("os.environ", {"INTERNAL_GATEWAY_SECRET": ""}):
            with self.assertRaises(HTTPException) as ctx:
                require_admin_actor(
                    credentials=None,
                    authorization=None,
                    x_user_id="usr-lec-01",
                    x_user_role="lecturer",
                    x_internal_gateway_secret=None,
                )
            self.assertEqual(ctx.exception.status_code, 403)

            admin_id = require_admin_actor(
                credentials=None,
                authorization=None,
                x_user_id="usr-admin-01",
                x_user_role="admin",
                x_internal_gateway_secret=None,
            )
            self.assertEqual(admin_id, "usr-admin-01")

    def test_backfill_traces_from_copilot_history_is_idempotent_and_grades_errors(self):
        from datetime import datetime, timedelta
        from src.models import CopilotChatMessageDB

        db = self.Session()
        try:
            t0 = datetime(2026, 12, 8, 9, 0, 0)
            db.add_all(
                [
                    CopilotChatMessageDB(
                        id="msg-u-1",
                        user_id="usr-hist-1",
                        role="user",
                        content="Sinh 10 câu hỏi từ chương 1 giáo trình Kinh tế",
                        screen="generate",
                        created_at=t0,
                    ),
                    CopilotChatMessageDB(
                        id="msg-a-1",
                        user_id="usr-hist-1",
                        role="assistant",
                        content="Em đã kích hoạt AI sinh câu hỏi cho Thầy theo đúng chương 1.",
                        actions=[{"type": "click", "target": "gen-submit-btn"}],
                        screen="generate",
                        created_at=t0 + timedelta(seconds=3),
                    ),
                    CopilotChatMessageDB(
                        id="msg-u-2",
                        user_id="usr-hist-1",
                        role="user",
                        content="Xuất đề thi giúp tôi",
                        screen="bank",
                        created_at=t0 + timedelta(seconds=30),
                    ),
                    CopilotChatMessageDB(
                        id="msg-a-2",
                        user_id="usr-hist-1",
                        role="assistant",
                        content="Hệ thống trả về mã lỗi 500 Internal Server Error khi xuất file.",
                        screen="bank",
                        created_at=t0 + timedelta(seconds=32),
                    ),
                    CopilotChatMessageDB(
                        id="msg-u-3",
                        user_id="usr-hist-1",
                        role="user",
                        content="Mở hội nhóm Q-Group giúp tôi",
                        screen="dashboard",
                        created_at=t0 + timedelta(seconds=120),
                    ),
                    CopilotChatMessageDB(
                        id="msg-a-3",
                        user_id="usr-hist-1",
                        role="assistant",
                        content="Đã mở trang diễn đàn cho thầy.",
                        screen="forum",
                        created_at=t0 + timedelta(seconds=122),
                    ),
                    CopilotChatMessageDB(
                        id="msg-u-4",
                        user_id="usr-hist-1",
                        role="user",
                        content="Nhầm rồi, làm lại đi",
                        screen="forum",
                        created_at=t0 + timedelta(seconds=145),
                    ),
                    CopilotChatMessageDB(
                        id="msg-a-4",
                        user_id="usr-hist-1",
                        role="assistant",
                        content="Xin lỗi thầy, em mở Q-Group ngay đây.",
                        actions=[{"type": "click", "target": "nav-qgroup-btn"}],
                        screen="qgroup",
                        created_at=t0 + timedelta(seconds=148),
                    ),
                ]
            )
            db.commit()

            inserted_1 = obs.backfill_traces_from_history(db)
            self.assertEqual(inserted_1, 4)

            # Lần chạy thứ 2 phải idempotent 100% (không chèn trùng)
            inserted_2 = obs.backfill_traces_from_history(db)
            self.assertEqual(inserted_2, 0)

            ov_live = obs.get_observatory_overview(db, days=30)
            self.assertEqual(ov_live["kpis"]["totalTurns"], 0)
            self.assertEqual(ov_live["kpis"]["backfillTurnsCount"], 4)

            ov = obs.get_observatory_overview(db, days=30, include_backfill=True)
            self.assertEqual(ov["kpis"]["totalTurns"], 4)
            self.assertGreaterEqual(ov["kpis"]["failCount"], 2)

            listed = obs.list_observatory_traces(db, verdict="FAIL")
            fail_map = {item["id"]: item for item in listed["items"]}
            self.assertIn("hist-msg-a-2", fail_map)
            self.assertEqual(fail_map["hist-msg-a-2"]["failCategory"], "tool_error")
            self.assertIn("hist-msg-a-3", fail_map)
            self.assertEqual(fail_map["hist-msg-a-3"]["failCategory"], "user_rejected")

            # Thêm 2 tin nhắn mới sau backfill đầu -> lần backfill thứ 2 phải chèn đúng 2 ca mới
            db.add_all(
                [
                    CopilotChatMessageDB(
                        id="msg-u-5",
                        user_id="usr-hist-1",
                        role="user",
                        content="Cho tôi xem danh sách gói",
                        screen="dashboard",
                        created_at=t0 + timedelta(seconds=200),
                    ),
                    CopilotChatMessageDB(
                        id="msg-a-5",
                        user_id="usr-hist-1",
                        role="assistant",
                        content="Dạ thầy đang dùng gói Pro.",
                        screen="dashboard",
                        created_at=t0 + timedelta(seconds=202),
                    ),
                ]
            )
            db.commit()
            self.assertEqual(obs.backfill_traces_from_history(db), 0)
            self.assertEqual(obs.backfill_traces_from_history(db, force=True), 1)
        finally:
            db.close()

    def test_seed_syncs_new_changelog_and_routing_miss_checks_args_sig(self):
        from src.models import QuantaEvolutionReleaseDB

        db = self.Session()
        try:
            # Giả lập DB đã có v2.1 thiếu overallPassRatePct (như bản cũ)
            db.add(
                QuantaEvolutionReleaseDB(
                    id="rel-v2.1-observatory",
                    version="v2.1",
                    title="Quanta AI Observatory",
                    summary="Old partial metrics",
                    metrics={"toolCountAll": 26},
                    gate_status="PASSED",
                )
            )
            db.commit()

            obs._seed_releases_if_empty(db)
            rels = {r.version: r for r in db.query(QuantaEvolutionReleaseDB).all()}
            self.assertIn("v2.2", rels)
            self.assertIn("overallPassRatePct", rels["v2.1"].metrics)
            self.assertEqual(rels["v2.1"].metrics.get("toolCountAll"), 26)
        finally:
            db.close()

        # 2 lần click các element khác nhau (argsSig khác nhau) KHÔNG bị đánh routing_miss
        ev_distinct = obs.evaluate_quanta_turn(
            "Mở tab rồi bấm lưu",
            "Đã bấm lần lượt 2 nút thành công.",
            routing={"domains": ["docs_generate"], "routeMode": "semantic_e5"},
            telemetry={
                "calledTools": [
                    {"name": "click_ui_element", "argsSig": "nav-library-btn", "ok": True},
                    {"name": "click_ui_element", "argsSig": "library-save-btn", "ok": True},
                ]
            },
        )
        self.assertEqual(ev_distinct["verdict"], "PASS")
        self.assertEqual(ev_distinct["failCategory"], "")

        # 3 lần gọi lặp lại hệt cùng (name, argsSig) -> bắt lỗi routing_miss / tool loop
        ev_loop = obs.evaluate_quanta_turn(
            "Bấm giúp tôi",
            "Đang thử lại.",
            routing={"domains": ["docs_generate"], "routeMode": "semantic_e5"},
            telemetry={
                "calledTools": [
                    {"name": "click_ui_element", "argsSig": "same-btn", "ok": True},
                    {"name": "click_ui_element", "argsSig": "same-btn", "ok": True},
                    {"name": "click_ui_element", "argsSig": "same-btn", "ok": True},
                ]
            },
        )
        self.assertNotEqual(ev_loop["verdict"], "PASS")
        self.assertEqual(ev_loop["failCategory"], "routing_miss")


if __name__ == "__main__":
    unittest.main()
