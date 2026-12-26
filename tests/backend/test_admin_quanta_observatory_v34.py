# -*- coding: utf-8 -*-
"""
Unit & Integration tests (SQLite DB thật, 0 mock DB) cho Chặng B:
- Quanta Observatory v3.4: 7 miền + lọc feedback/incident_only/user_email/days
- Export log chẩn đoán JSONL & JSON kèm KPI summary
- Bảng `quanta_episodic_memories`: sync idempotent từ JSONL -> DB, list/search/domain filter,
  revoke/restore, export JSONL sạch (chỉ ACTIVE), và không mất dữ liệu
- Đồng bộ `changelog.json` có mốc thật `v3.3` và `v3.4`
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
AI_SVC = REPO_ROOT / "services" / "ai-service"
if str(AI_SVC) not in sys.path:
    sys.path.insert(0, str(AI_SVC))


class TestAdminQuantaObservatoryV34(unittest.TestCase):
    def setUp(self) -> None:
        self._prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
        for k in list(self._prev_src.keys()):
            if k == "src" or k.startswith("src."):
                mod = sys.modules[k]
                if "exam-service" in str(getattr(mod, "__file__", "")):
                    sys.modules.pop(k, None)
        if str(AI_SVC) not in sys.path:
            sys.path.insert(0, str(AI_SVC))

        from src.models import Base, QuantaEpisodicMemoryDB, QuantaEvolutionReleaseDB, QuantaTurnTraceDB
        from src import quanta_observatory as obs
        from src import quanta_observatory_episodes as ep_svc

        self.obs = obs
        self.ep_svc = ep_svc
        self.TraceDB = QuantaTurnTraceDB
        self.EpDB = QuantaEpisodicMemoryDB
        self.RelDB = QuantaEvolutionReleaseDB

        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.db = self.Session()
        self.tmp_dir = tempfile.TemporaryDirectory()

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()
        self.tmp_dir.cleanup()

    def _seed_traces(self) -> None:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        rows = [
            self.TraceDB(
                id="tr-1",
                user_id="u1",
                user_email="gv1@uth.edu.vn",
                screen="qgroup",
                user_query="Nhắn nhóm Sức Bền",
                assistant_reply="Đã gửi",
                route_mode="onnx_router_int8",
                domains=["qgroup"],
                tool_count=6,
                called_tools=[{"name": "qgroup.sendMessage", "ok": True, "latencyMs": 120, "argsSig": "groupId=qg-1"}],
                tool_errors=[],
                action_types=["virtual_hands"],
                latency_ms=420,
                prompt_tokens=900,
                completion_tokens=120,
                model_name="gemini-3-flash-preview",
                verifier_flags=[],
                incident_triggered=False,
                auto_score=98,
                verdict="PASS",
                fail_category="",
                user_feedback="up",
                feedback_reason="",
                resolution_status="OPEN",
                created_at=now - timedelta(days=1),
            ),
            self.TraceDB(
                id="tr-2",
                user_id="u2",
                user_email="gv2@uth.edu.vn",
                screen="study_groups",
                user_query="Giao bài lớp CNTT01",
                assistant_reply="Lỗi kết nối",
                route_mode="onnx_router_int8",
                domains=["study_groups"],
                tool_count=7,
                called_tools=[{"name": "studyGroup.manage", "ok": False, "errorCode": "UPSTREAM_TIMEOUT", "latencyMs": 5000, "argsSig": "action=assign_exam"}],
                tool_errors=["UPSTREAM_TIMEOUT"],
                action_types=[],
                latency_ms=5200,
                prompt_tokens=1100,
                completion_tokens=80,
                model_name="gemini-3-flash-preview",
                verifier_flags=["verifier_sanitized"],
                incident_triggered=True,
                auto_score=25,
                verdict="FAIL",
                fail_category="frontend_incident",
                user_feedback="down",
                feedback_reason="Bị treo",
                resolution_status="OPEN",
                created_at=now - timedelta(days=2),
            ),
            self.TraceDB(
                id="tr-3",
                user_id="u1",
                user_email="gv1@uth.edu.vn",
                screen="forum",
                user_query="Đăng bài cũ",
                assistant_reply="OK",
                route_mode="onnx_router_int8",
                domains=["forum"],
                tool_count=5,
                called_tools=[],
                tool_errors=[],
                action_types=[],
                latency_ms=300,
                prompt_tokens=500,
                completion_tokens=50,
                model_name="gemini-3-flash-preview",
                verifier_flags=[],
                incident_triggered=False,
                auto_score=90,
                verdict="PASS",
                fail_category="",
                user_feedback="",
                resolution_status="OPEN",
                created_at=now - timedelta(days=45),
            ),
        ]
        self.db.add_all(rows)
        self.db.commit()

    def test_01_trace_filters_7_domains_feedback_incident_and_days(self) -> None:
        self._seed_traces()
        with mock.patch.object(self.obs, "ensure_observatory_schema"), mock.patch.object(self.obs, "backfill_traces_from_history", return_value=0):
            r_sg = self.obs.list_observatory_traces(self.db, domain="study_groups")
            self.assertEqual([x["id"] for x in r_sg["items"]], ["tr-2"])

            r_down = self.obs.list_observatory_traces(self.db, feedback="down")
            self.assertEqual([x["id"] for x in r_down["items"]], ["tr-2"])

            r_none = self.obs.list_observatory_traces(self.db, feedback="none")
            self.assertEqual([x["id"] for x in r_none["items"]], ["tr-3"])

            r_inc = self.obs.list_observatory_traces(self.db, incident_only=True)
            self.assertEqual([x["id"] for x in r_inc["items"]], ["tr-2"])

            r_email = self.obs.list_observatory_traces(self.db, user_email="gv1@uth.edu.vn", days=7)
            self.assertEqual([x["id"] for x in r_email["items"]], ["tr-1"])

            r_cat = self.obs.list_observatory_traces(self.db, fail_category="frontend_incident")
            self.assertEqual([x["id"] for x in r_cat["items"]], ["tr-2"])
            self.assertEqual(r_cat["items"][0]["calledTools"][0]["argsSig"], "action=assign_exam")

    def test_02_trace_export_jsonl_and_json_with_kpi_summary(self) -> None:
        self._seed_traces()
        with mock.patch.object(self.obs, "ensure_observatory_schema"), mock.patch.object(self.obs, "backfill_traces_from_history", return_value=0):
            res = self.obs.list_observatory_traces(self.db, days=7, max_limit=1000, limit=1000)
            body_jl, mt_jl, ext_jl = self.ep_svc.build_traces_export_payload(res, fmt="jsonl")
            self.assertEqual(ext_jl, "jsonl")
            self.assertIn("ndjson", mt_jl)
            lines = [json.loads(l) for l in body_jl.strip().splitlines()]
            self.assertEqual(len(lines), 2)

            body_j, mt_j, ext_j = self.ep_svc.build_traces_export_payload(res, fmt="json", filters={"days": 7})
            self.assertEqual(ext_j, "json")
            self.assertIn("application/json", mt_j)
            parsed = json.loads(body_j)
            self.assertEqual(parsed["summary"]["exportedCount"], 2)
            self.assertEqual(parsed["summary"]["passCount"], 1)
            self.assertEqual(parsed["summary"]["failCount"], 1)
            self.assertEqual(parsed["summary"]["incidentCount"], 1)
            self.assertEqual(parsed["summary"]["dislikeCount"], 1)

    def test_03_sync_jsonl_episodes_idempotent(self) -> None:
        jl = Path(self.tmp_dir.name) / "quanta_episodes.jsonl"
        sample = [
            {"id": "ep-1", "traceId": "tr-1", "userQuery": "Tóm tắt sách Giải tích", "domains": ["docs_generate"], "calledTools": [{"name": "doc.list", "ok": True}], "source": "runtime_episode"},
            {"id": "ep-2", "traceId": "tr-2", "userQuery": "Đăng bài lên diễn đàn", "domains": ["forum"], "calledTools": [{"name": "forum.managePost", "ok": True}], "correctionNote": "Admin fix"},
            {"id": "ep-1", "traceId": "tr-1", "userQuery": "Duplicate row", "domains": ["docs_generate"]},
        ]
        jl.write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in sample) + "\n", encoding="utf-8")

        imported_1 = self.ep_svc.sync_jsonl_episodes_to_db(self.db, jsonl_path=jl)
        self.assertEqual(imported_1, 2)
        imported_2 = self.ep_svc.sync_jsonl_episodes_to_db(self.db, jsonl_path=jl)
        self.assertEqual(imported_2, 0)  # idempotent: non-empty table skips re-import

    def test_04_list_filter_revoke_restore_episodes(self) -> None:
        self.ep_svc.upsert_episode_to_db(self.db, {"id": "ep-a", "traceId": "t-a", "userQuery": "Liệt kê đề thi học kỳ", "domains": ["review_bank_export"], "calledTools": [{"name": "exam.list"}]})
        self.ep_svc.upsert_episode_to_db(self.db, {"id": "ep-b", "traceId": "t-b", "userQuery": "Kiểm tra gói cước hiện tại", "domains": ["billing_support"], "calledTools": [{"name": "billing.read"}]})
        self.db.commit()

        backup_jl = Path(self.tmp_dir.name) / "backup_eps.jsonl"
        with mock.patch.object(self.ep_svc, "resolve_runtime_episodes_path", return_value=backup_jl), \
             mock.patch.object(self.ep_svc, "revoke_verified_episode", return_value=True):
            lst_all = self.ep_svc.list_observatory_episodes(self.db)
            self.assertEqual(lst_all["activeCount"], 2)
            self.assertEqual(lst_all["revokedCount"], 0)

            revoked = self.ep_svc.set_episode_status(self.db, "ep-a", "REVOKED")
            self.assertEqual(revoked["status"], "REVOKED")
            lst_after = self.ep_svc.list_observatory_episodes(self.db, status="ACTIVE")
            self.assertEqual(lst_after["activeCount"], 1)
            self.assertEqual(lst_after["revokedCount"], 1)
            self.assertEqual([x["id"] for x in lst_after["items"]], ["ep-b"])

            # Backup JSONL must exclude REVOKED
            backup_lines = [json.loads(l) for l in backup_jl.read_text(encoding="utf-8").strip().splitlines()]
            self.assertEqual([x["id"] for x in backup_lines], ["ep-b"])

            restored = self.ep_svc.set_episode_status(self.db, "ep-a", "ACTIVE")
            self.assertEqual(restored["status"], "ACTIVE")
            lst_dom = self.ep_svc.list_observatory_episodes(self.db, domain="review_bank_export", search="đề thi")
            self.assertEqual([x["id"] for x in lst_dom["items"]], ["ep-a"])

    def test_05_revoke_restore_missing_id_raises_key_error(self) -> None:
        with self.assertRaises(KeyError):
            self.ep_svc.set_episode_status(self.db, "ep-missing", "REVOKED")

    def test_06_export_episodes_jsonl_only_active(self) -> None:
        self.ep_svc.upsert_episode_to_db(self.db, {"id": "ep-1", "userQuery": "Active Q1", "domains": ["qgroup"]})
        self.ep_svc.upsert_episode_to_db(self.db, {"id": "ep-2", "userQuery": "Revoked Q2", "domains": ["qgroup"], "status": "REVOKED"})
        self.db.commit()

        jl_active = self.ep_svc.export_observatory_episodes_jsonl(self.db, status="ACTIVE", domain="qgroup")
        rows = [json.loads(l) for l in jl_active.strip().splitlines()]
        self.assertEqual([r["id"] for r in rows], ["ep-1"])

    def test_07_changelog_contains_verified_v33_and_v34(self) -> None:
        changelog = json.loads((REPO_ROOT / "docs" / "quanta_evolution" / "changelog.json").read_text(encoding="utf-8"))
        by_ver = {r["version"]: r for r in changelog["releases"]}
        self.assertIn("v3.3", by_ver)
        self.assertIn("v3.4", by_ver)
        self.assertEqual(by_ver["v3.3"]["metrics"]["a1VerifiedElements"], 1192)
        self.assertEqual(by_ver["v3.3"]["metrics"]["contractTestsPassed"], 36)
        self.assertEqual(by_ver["v3.4"]["metrics"]["onnxTrainingRows"], 10008)
        self.assertAlmostEqual(by_ver["v3.4"]["metrics"]["routerModeAccPct"], 98.0)
        self.assertAlmostEqual(by_ver["v3.4"]["metrics"]["postEscalationToolRecallPct"], 98.78)

    def test_08_overview_supports_7_domains_and_legacy_compat(self) -> None:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        self.db.add_all([
            self.TraceDB(id="d1", user_id="u1", user_query="q", assistant_reply="a", domains=["qgroup"], verdict="PASS", created_at=now),
            self.TraceDB(id="d2", user_id="u1", user_query="q", assistant_reply="a", domains=["study_groups"], verdict="PASS", created_at=now),
            self.TraceDB(id="d3", user_id="u1", user_query="q", assistant_reply="a", domains=["general_admin"], verdict="PASS", created_at=now),
        ])
        self.db.commit()
        with mock.patch.object(self.obs, "ensure_observatory_schema"), mock.patch.object(self.obs, "backfill_traces_from_history", return_value=0):
            ov = self.obs.get_observatory_overview(self.db, days=7)
        dom_map = {x["domain"]: x["total"] for x in ov["domainBreakdown"]}
        for d in ("docs_generate", "review_bank_export", "qgroup", "forum", "study_groups", "billing_support", "general"):
            self.assertIn(d, dom_map)
        self.assertEqual(dom_map["qgroup"], 1)
        self.assertEqual(dom_map["study_groups"], 1)
        self.assertEqual(dom_map["general"], 1)


if __name__ == "__main__":
    unittest.main()
