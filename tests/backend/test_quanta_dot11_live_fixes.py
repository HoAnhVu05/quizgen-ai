# -*- coding: utf-8 -*-
"""
Đợt 11 — Unit & Regression Tests cho 5 lỗi thực chiến & Chính sách riêng tư Q-Group 3 trạng thái:
1–10. Q-Group 3 trạng thái (friends / formerFriends / strangers exact email / exact room code) + Huddle guard
11–13. Payment timeout (`UPSTREAM_TIMEOUT`), timeout >= 15.0s, Idempotency 5 phút (1 lần PayOS)
14–16. Chống ảo giác UI & giả badge tick xanh (`_sanitize_agent_history`, `enforce_zero_tool_truth_guard`, `strip_forged_ui_confirm_badge`)
17–19. `studyGroup.list(scope='my')` cho Giảng viên, `exam.export(format='save')`, trần token & chặn lặp read
20–21. Multi-step Narrator (`click` FB + YT, `forum.managePost` like + comment, `exam.export(save)` + `assign_exam`)
22. Short UI follow-up turn (`lastUiAction`) không bị hạ cấp xuống casual 0-tool
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import httpx

ROOT = Path(__file__).resolve().parents[2]
AI_DIR = ROOT / "services" / "ai-service"
if str(AI_DIR) not in sys.path:
    sys.path.insert(0, str(AI_DIR))

from src.quanta_v3.error_catalog import INTERNAL_ERR_CODE_VI_MAP
from src.quanta_v3.executors import (
    account_exec,
    common as exec_common,
    exam_exec,
    social_exec,
    social_helpers,
    study_group_exec,
    support_exec,
)
from src.quanta_v3.group_and_workflow_guard import should_prevent_casual_downgrade
from src.quanta_v3.llm_runtime import _sanitize_agent_history, verify_and_sanitize_reply
from src.quanta_v3.narrator_templates import build_fast_phase3_reply
from src.quanta_v3.planner_recovery import cap_phase1_tool_response, split_duplicate_read_calls
from src.quanta_v3.turn_truth_guard import (
    enforce_zero_tool_truth_guard,
    strip_forged_ui_confirm_badge,
)


def _sample_qgroups():
    return [
        {
            "id": "dm-friend-1",
            "isDirect": True,
            "type": "direct",
            "isUnfriended": False,
            "ownerEmail": "gv@ut.edu.vn",
            "directPartnerEmail": "hieu.friend@ut.edu.vn",
            "directPartnerName": "Hồ Hiệu",
            "members": ["gv@ut.edu.vn", "hieu.friend@ut.edu.vn"],
            "updatedAt": 200,
        },
        {
            "id": "dm-unfriended-1",
            "isDirect": True,
            "type": "direct",
            "isUnfriended": True,
            "ownerEmail": "gv@ut.edu.vn",
            "directPartnerEmail": "bancu@ut.edu.vn",
            "directPartnerName": "Bạn Cũ",
            "members": ["gv@ut.edu.vn", "bancu@ut.edu.vn"],
            "updatedAt": 150,
            "unfriendedAt": 160,
        },
        {
            "id": "qg-secret-other",
            "isDirect": False,
            "type": "group",
            "name": "Nhóm Chưa Vào",
            "code": "SECRET99",
            "ownerEmail": "other@ut.edu.vn",
            "members": ["other@ut.edu.vn"],
        },
    ]


class TestDot11LiveFixes(unittest.IsolatedAsyncioTestCase):
    # --- HẠNG MỤC 1: Q-GROUP 3 TRẠNG THÁI ---

    async def test_01_find_contacts_all_does_not_leak_stranger(self):
        groups = _sample_qgroups()
        with (
            mock.patch.object(social_exec, "fetch_social_list", new=mock.AsyncMock(side_effect=[groups, [], []])),
            mock.patch.object(social_exec, "_search_lecturers_for_exec", new=mock.AsyncMock()) as m_lec,
        ):
            res = await social_exec.exec_qgroup_find_contacts(
                {"kind": "all", "query": "Hiệu"},
                {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer"},
                "tìm Hiệu",
            )
        self.assertTrue(res["ok"])
        m_lec.assert_not_called()
        self.assertEqual(len(res["friends"]), 1)
        self.assertEqual(res["friends"][0]["email"], "hieu.friend@ut.edu.vn")
        self.assertEqual(res["lecturers"], [])

    async def test_02_find_contacts_stranger_returns_empty_without_directory_call(self):
        groups = _sample_qgroups()
        with (
            mock.patch.object(social_exec, "fetch_social_list", new=mock.AsyncMock(side_effect=[groups, [], []])),
            mock.patch.object(social_exec, "_search_lecturers_for_exec", new=mock.AsyncMock()) as m_lec,
        ):
            res = await social_exec.exec_qgroup_find_contacts(
                {"kind": "all", "query": "Người Lạ"},
                {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer"},
                "tìm Người Lạ",
            )
        self.assertTrue(res["ok"])
        m_lec.assert_not_called()
        self.assertEqual(res["items"], [])
        self.assertIn("email", str(res.get("hint") or "").lower())

    async def test_03_find_contacts_former_friends_flags(self):
        groups = _sample_qgroups()
        with mock.patch.object(social_exec, "fetch_social_list", new=mock.AsyncMock(side_effect=[groups, [], []])):
            res = await social_exec.exec_qgroup_find_contacts(
                {"kind": "all", "query": "Bạn Cũ"},
                {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer"},
                "tìm Bạn Cũ",
            )
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["formerFriends"]), 1)
        ff = res["formerFriends"][0]
        self.assertEqual(ff["id"], "dm-unfriended-1")
        self.assertTrue(ff["canSendMessage"])
        self.assertTrue(ff["canSelectConversation"])
        self.assertFalse(ff["canCallHuddle"])
        self.assertTrue(ff["canRefriend"])
        self.assertEqual(ff["friendshipStatus"], "unfriended")

    async def test_04_ui_select_usr_id_blocked(self):
        res = await support_exec.exec_ui_open_view(
            {
                "actionType": "select_item",
                "targetScreen": "qgroup",
                "targetName": "qgroup-conversation-item",
                "itemId": "usr-gg-f4bc9982",
            },
            {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer", "currentScreen": "qgroup"},
            "mở chat với người lạ",
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "NOT_FRIENDS_NO_CONVERSATION")

    async def test_05_unfriended_huddle_blocked_but_message_allowed(self):
        groups = _sample_qgroups()
        with mock.patch.object(social_helpers, "fetch_social_list", new=mock.AsyncMock(return_value=groups)), \
             mock.patch.object(social_exec, "fetch_social_list", new=mock.AsyncMock(return_value=groups)), \
             mock.patch.object(social_exec, "_check_qgroup_maintenance", new=mock.AsyncMock(return_value=False)):
            res_atomic_huddle = await social_exec.exec_qgroup_chat_manage(
                {"action": "start_huddle", "targetId": "dm-unfriended-1"},
                {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer", "currentScreen": "qgroup"},
                "gọi cho Bạn Cũ",
            )
            res_click_huddle = await support_exec.exec_ui_open_view(
                {
                    "actionType": "click",
                    "targetScreen": "qgroup",
                    "targetName": "qgroup-header-huddle-btn",
                },
                {
                    "userId": "u1",
                    "userEmail": "gv@ut.edu.vn",
                    "userRole": "lecturer",
                    "currentScreen": "qgroup",
                    "_priorSelectedQGroupId": "dm-unfriended-1",
                },
                "bấm gọi huddle",
            )
        self.assertFalse(res_atomic_huddle["ok"])
        self.assertEqual(res_atomic_huddle["error"], "UNFRIENDED_HUDDLE_REFRIEND_REQUIRED")
        self.assertFalse(res_click_huddle["ok"])
        self.assertEqual(res_click_huddle["error"], "UNFRIENDED_HUDDLE_REFRIEND_REQUIRED")

        with (
            mock.patch.object(social_exec, "fetch_social_list", new=mock.AsyncMock(return_value=groups)),
            mock.patch.object(social_exec, "resolve_verified_user_profile", return_value={"user_id": "u1", "email": "gv@ut.edu.vn", "role": "lecturer"}),
            mock.patch.object(social_exec, "http_json_with_status", new=mock.AsyncMock(return_value={"ok": True, "status_code": 200, "data": {"message": {"id": "m1"}}})),
        ):
            res_msg = await social_exec.exec_qgroup_send_message(
                {"targetId": "dm-unfriended-1", "message": "Chào bạn cũ"},
                {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer"},
                "nhắn cho Bạn Cũ",
            )
        self.assertTrue(res_msg["ok"])

    async def test_06_resolve_and_authorize_unfriended_and_non_member_group(self):
        groups = _sample_qgroups()
        grp_ok, err_ok, rid_ok = social_helpers.resolve_and_authorize_qgroup_target(
            groups, "gv@ut.edu.vn", target_id="dm-unfriended-1", allow_unfriended=True
        )
        self.assertEqual(err_ok, "")
        self.assertEqual(rid_ok, "dm-unfriended-1")
        self.assertIsNotNone(grp_ok)

        grp_blk, err_blk, _ = social_helpers.resolve_and_authorize_qgroup_target(
            groups, "gv@ut.edu.vn", target_id="dm-unfriended-1", allow_unfriended=False
        )
        self.assertEqual(err_blk, "UNFRIENDED_HUDDLE_REFRIEND_REQUIRED")
        self.assertIsNotNone(grp_blk)

        grp_stranger, err_stranger, _ = social_helpers.resolve_and_authorize_qgroup_target(
            groups, "gv@ut.edu.vn", target_name="Nhóm Chưa Vào"
        )
        self.assertIsNone(grp_stranger)
        self.assertEqual(err_stranger, "QGROUP_TARGET_NOT_FOUND")

    async def test_07_find_lecturers_rejects_fuzzy_and_partial_queries(self):
        groups = _sample_qgroups()
        for bad_q in ("Hiệu", "CNTT", "hieu@"):
            with mock.patch.object(social_exec, "fetch_social_list", new=mock.AsyncMock(side_effect=[groups, [], []])):
                res = await social_exec.exec_qgroup_find_contacts(
                    {"kind": "lecturers", "query": bad_q},
                    {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer"},
                    f"tìm {bad_q}",
                )
            self.assertFalse(res["ok"], f"Query {bad_q} should be rejected")
            self.assertEqual(res["error"], "EXACT_EMAIL_REQUIRED")

    async def test_08_find_lecturers_exact_email_sets_privacy_flags(self):
        raw_users = [
            {"id": "u-hieu", "email": "hieuhieu@ut.edu.vn", "fullName": "Hồ Hiệu", "department": "CNTT", "role": "lecturer"},
            {"id": "u-other", "email": "hieuhieu2@ut.edu.vn", "fullName": "Hồ Hiệu 2", "department": "CNTT", "role": "lecturer"},
        ]
        matched = social_helpers._filter_lecturers_from_users(
            raw_users,
            "hieuhieu@ut.edu.vn",
            "gv@ut.edu.vn",
            {"friends": [], "channels": [], "formerFriends": []},
            {"incomingFriendRequests": [], "outgoingFriendRequests": []},
            10,
        )
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]["email"], "hieuhieu@ut.edu.vn")
        self.assertFalse(matched[0]["canCallHuddle"])
        self.assertFalse(matched[0]["canSelectConversation"])
        self.assertFalse(matched[0]["canSendMessage"])
        self.assertFalse(matched[0]["isFriend"])

    async def test_09_send_friend_request_blocks_stranger_name_allows_former_friend(self):
        groups = _sample_qgroups()
        with (
            mock.patch.object(social_exec, "fetch_social_list", new=mock.AsyncMock(return_value=groups)),
            mock.patch.object(social_exec, "_search_lecturers_for_exec", new=mock.AsyncMock()) as m_lec,
        ):
            res_stranger = await social_exec.exec_qgroup_friend(
                {"action": "send_request", "targetName": "Người Lạ"},
                {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer"},
                "kết bạn Người Lạ",
            )
        self.assertFalse(res_stranger["ok"])
        self.assertEqual(res_stranger["error"], "EXACT_EMAIL_REQUIRED")
        m_lec.assert_not_called()

        with (
            mock.patch.object(social_exec, "fetch_social_list", new=mock.AsyncMock(return_value=groups)),
            mock.patch.object(social_exec, "http_json_with_status", new=mock.AsyncMock(return_value={"ok": True, "status_code": 200, "data": {}})) as m_post,
        ):
            res_ff = await social_exec.exec_qgroup_friend(
                {"action": "send_request", "targetName": "Bạn Cũ"},
                {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer"},
                "kết bạn lại Bạn Cũ",
            )
        self.assertTrue(res_ff["ok"])
        sent_body = m_post.call_args.kwargs.get("json_body") or {}
        self.assertEqual(sent_body.get("targetEmail"), "bancu@ut.edu.vn")

    async def test_10_qgroup_join_requires_exact_room_code(self):
        res_no_code = await social_exec.exec_qgroup_group(
            {"action": "join", "groupName": "Nhóm Chưa Vào"},
            {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer"},
            "tham gia Nhóm Chưa Vào",
        )
        self.assertFalse(res_no_code["ok"])
        self.assertEqual(res_no_code["error"], "EXACT_ROOM_CODE_REQUIRED")

        with mock.patch.object(
            social_exec,
            "http_json_with_status",
            new=mock.AsyncMock(return_value={"ok": True, "status_code": 200, "data": {"status": "joined", "group": {"id": "qg-1", "name": "Nhóm Test"}}}),
        ):
            res_with_code = await social_exec.exec_qgroup_group(
                {"action": "join", "joinCode": "SECRET99"},
                {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer"},
                "vào nhóm mã SECRET99",
            )
        self.assertTrue(res_with_code["ok"])

    # --- HẠNG MỤC 2: PAYMENT TIMEOUT & IDEMPOTENCY ---

    async def test_11_http_json_timeout_returns_upstream_timeout(self):
        fake_client = mock.AsyncMock()
        fake_client.request = mock.AsyncMock(side_effect=httpx.ReadTimeout(""))
        cm = mock.AsyncMock()
        cm.__aenter__.return_value = fake_client
        with mock.patch.object(exec_common.httpx, "AsyncClient", return_value=cm):
            res = await exec_common.http_json_with_status("POST", "http://payment.local/orders/create")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "UPSTREAM_TIMEOUT:ReadTimeout")
        self.assertIn("UPSTREAM_TIMEOUT", INTERNAL_ERR_CODE_VI_MAP)

    async def test_12_payment_create_order_uses_timeout_ge_15(self):
        seen_timeouts = []

        async def _fake_http(method, url, headers=None, params=None, json_body=None, timeout=6.0):
            seen_timeouts.append(timeout)
            return {
                "ok": True,
                "status_code": 200,
                "data": {"order_id": "ord-1", "order_code": "QZ123456", "amount_vnd": 99000, "qr_url": "https://img.vietqr.io/test"},
                "error": "",
            }

        with (
            mock.patch.object(account_exec, "resolve_verified_user_profile", return_value={"user_id": "u1", "email": "gv@ut.edu.vn", "role": "lecturer"}),
            mock.patch.object(account_exec, "http_get_json", new=mock.AsyncMock(return_value={"plans": [{"id": "pro_monthly", "code": "PRO", "name": "Pro", "price_vnd": 99000}]})),
            mock.patch.object(account_exec, "http_json_with_status", side_effect=_fake_http),
        ):
            res = await account_exec.exec_payment_manage(
                {"action": "create_order", "plan_id": "pro_monthly"},
                {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer"},
                "mua gói pro",
            )
        self.assertTrue(res["ok"], f"exec_payment_manage failed: {res}")
        self.assertTrue(seen_timeouts and seen_timeouts[0] >= 15.0, f"Expected timeout>=15.0, got {seen_timeouts}")

    async def test_13_payment_service_idempotency_reuses_pending_order(self):
        import types as _types

        pay_root = ROOT / "services" / "payment-service"
        pay_src = pay_root / "src"
        pay_path = pay_src / "main.py"
        pkg_name = "payment_svc_dot11_pkg"
        pkg = _types.ModuleType(pkg_name)
        pkg.__path__ = [str(pay_src)]
        email_stub = _types.ModuleType(f"{pkg_name}.email_sender")
        email_stub.send_payment_success_email = lambda *a, **kw: None
        shared_stub = _types.ModuleType("shared")
        shared_stub.__path__ = [str(ROOT / "shared")]
        spec = importlib.util.spec_from_file_location(f"{pkg_name}.main", pay_path)
        assert spec and spec.loader
        pay_mod = importlib.util.module_from_spec(spec)
        with tempfile.TemporaryDirectory() as td:
            db_file = os.path.join(td, "pay.db")
            old_env = os.environ.get("DATABASE_URL")
            os.environ["DATABASE_URL"] = f"sqlite:///{db_file}"
            added_path = False
            if str(pay_root) not in sys.path:
                sys.path.insert(0, str(pay_root))
                added_path = True
            try:
                with mock.patch.dict(
                    sys.modules,
                    {
                        pkg_name: pkg,
                        f"{pkg_name}.email_sender": email_stub,
                        f"{pkg_name}.main": pay_mod,
                    },
                ):
                    spec.loader.exec_module(pay_mod)
                    pay_mod.BANK_ID = "970422"
                    pay_mod.BANK_ACCOUNT_NO = "0123456789"
                    pay_mod.BANK_ACCOUNT_NAME = "TEST"
                    conn = sqlite3.connect(db_file)
                    conn.row_factory = sqlite3.Row
                    conn.executescript(
                        """
                        CREATE TABLE plans (id TEXT PRIMARY KEY, code TEXT, name TEXT, price_vnd INTEGER, is_active INTEGER DEFAULT 1);
                        INSERT INTO plans (id, code, name, price_vnd, is_active) VALUES ('pro', 'PRO', 'Pro Plan', 99000, 1);
                        CREATE TABLE orders (
                            id TEXT PRIMARY KEY, order_code TEXT, user_id TEXT, user_email TEXT, user_name TEXT,
                            plan_id TEXT, plan_code TEXT, plan_name TEXT, amount_vnd INTEGER, original_amount_vnd INTEGER,
                            discount_percent INTEGER, voucher_code TEXT, payment_method TEXT, status TEXT, qr_url TEXT,
                            transfer_content TEXT, bank_name TEXT, bank_account TEXT, bank_account_name TEXT,
                            expires_at TEXT, payos_order_code INTEGER,
                            created_at TEXT DEFAULT (datetime('now'))
                        );
                        """
                    )
                    conn.commit()
                    conn.close()

                    def _conn_factory():
                        c = sqlite3.connect(db_file)
                        c.row_factory = sqlite3.Row
                        return c

                    fake_payos = mock.MagicMock()
                    fake_payos.payment_requests.create.return_value = SimpleNamespace(
                        account_number="999999", account_name="MB TEST", bin="970422"
                    )
                    fake_payos_types = SimpleNamespace(CreatePaymentLinkRequest=lambda **kw: kw)
                    payload = pay_mod.OrderCreateRequest(
                        plan_id="pro", user_id="u1", user_email="gv@ut.edu.vn", user_name="GV", payment_method="VIETQR"
                    )
                    with (
                        mock.patch.object(pay_mod, "get_db_connection", side_effect=_conn_factory),
                        mock.patch.object(pay_mod, "payos_client", fake_payos),
                        mock.patch.dict(sys.modules, {"payos.types": fake_payos_types}),
                    ):
                        o1 = pay_mod.create_order(payload)
                        o2 = pay_mod.create_order(payload)
                    self.assertEqual(o1["order_id"], o2["order_id"])
                    self.assertEqual(o1["order_code"], o2["order_code"])
                    self.assertTrue(o2.get("reused_existing"))
                    self.assertEqual(fake_payos.payment_requests.create.call_count, 1)
            finally:
                if added_path and str(pay_root) in sys.path:
                    sys.path.remove(str(pay_root))
                if old_env is None:
                    os.environ.pop("DATABASE_URL", None)
                else:
                    os.environ["DATABASE_URL"] = old_env

    # --- HẠNG MỤC 3: CHỐNG ẢO GIÁC UI & GIẢ BADGE XANH ---

    def test_14_sanitize_agent_history_strips_frontend_badge(self):
        hist = [
            {"role": "user", "content": "mở fb và ytb"},
            {
                "role": "assistant",
                "content": "Dạ em đã mở Facebook và YouTube ạ.\n\n> **✓ Đã xác nhận hoàn tất trên giao diện thực tế** (2/2 bước).",
            },
        ]
        cleaned = _sanitize_agent_history(hist)
        self.assertNotIn("Đã xác nhận hoàn tất", cleaned[1]["content"])
        self.assertNotIn("✓", cleaned[1]["content"])

    def test_15_zero_tool_truth_guard_blocks_tiktok_hallucination(self):
        hallucinated = (
            "Dạ, em đã thực hiện thao tác bấm trên Nút icon mở kênh TikTok...\n"
            "> **✓ Đã xác nhận hoàn tất trên giao diện thực tế** (1/1 bước)."
        )
        flags = []
        out = enforce_zero_tool_truth_guard(hallucinated, actions=[], executed_tools_ok=0, flags=flags)
        self.assertNotIn("Đã xác nhận hoàn tất", out)
        self.assertIn("forged_ui_badge_stripped", flags)

    def test_16_strip_forged_ui_badge_even_when_tool_ran(self):
        raw = "Dạ em đã mở trang Facebook.\n> **✓ Đã xác nhận hoàn tất trên giao diện thực tế** (1/1 bước)."
        cleaned, stripped = strip_forged_ui_confirm_badge(raw)
        self.assertTrue(stripped)
        self.assertNotIn("Đã xác nhận hoàn tất", cleaned)
        flags = []
        out = verify_and_sanitize_reply(
            raw,
            actions=[{"type": "virtual_hands", "data": {"actionType": "click"}}],
            user_message="mở fb",
            executed_tools_ok=1,
            verifier_flags=flags,
        )
        self.assertNotIn("Đã xác nhận hoàn tất", out)
        self.assertIn("forged_ui_badge_stripped", flags)

    # --- HẠNG MỤC 4: STUDYGROUP.LIST(MY), EXAM.EXPORT(SAVE), TOKEN CAP ---

    async def test_17_study_group_list_my_for_lecturer_returns_created_groups(self):
        async def _fake_http(method, url, headers=None, params=None, json_body=None, timeout=3.5):
            if url.endswith("/student/groups/lecturer"):
                return {"ok": True, "status_code": 200, "data": {"groups": [{"id": "sgrp-abc", "name": "Lớp ABC", "joinCode": "ABC123"}]}, "error": ""}
            if url.endswith("/student/groups/my"):
                return {"ok": True, "status_code": 200, "data": {"groups": []}, "error": ""}
            return {"ok": False, "status_code": 404, "data": None, "error": "HTTP_404"}

        with (
            mock.patch.object(study_group_exec, "_resolve_actor", new=mock.AsyncMock(return_value=({}, "u1", "gv@ut.edu.vn", "lecturer", {}, None))),
            mock.patch.object(study_group_exec, "http_json_with_status", side_effect=_fake_http),
        ):
            res = await study_group_exec.exec_study_group_list(
                {"scope": "my", "search": "ABC"},
                {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer"},
                "tìm lớp ABC",
            )
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["items"]), 1)
        self.assertEqual(res["items"][0]["id"], "sgrp-abc")

    async def test_18_exam_export_save_calls_exams_save_and_returns_id(self):
        fake_qs = [{"id": "q1", "question": "1+1=?", "options": ["1", "2", "3", "4"], "correctAnswerId": "B"}]
        with (
            mock.patch.object(exam_exec, "resolve_verified_user_profile", return_value={"user_id": "u1", "email": "gv@ut.edu.vn", "role": "lecturer"}),
            mock.patch.object(
                exam_exec,
                "load_workspace_and_chat_questions_async",
                new=mock.AsyncMock(return_value={"ws_qs": fake_qs, "exam_db_qs": [], "job_qs": [], "chat_qs": [], "ws_meta": {}, "title": "Đề Test Lưu"}),
            ),
            mock.patch.object(
                exam_exec,
                "http_json_with_status",
                new=mock.AsyncMock(return_value={"ok": True, "status_code": 201, "data": {"id": "exam-saved99"}}),
            ) as m_save,
        ):
            res = await exam_exec.exec_exam_export(
                {"format": "save", "examTitle": "Đề Test Lưu"},
                {"userId": "u1", "userEmail": "gv@ut.edu.vn", "userRole": "lecturer"},
                "lưu đề",
            )
        self.assertTrue(res["ok"])
        self.assertEqual(res["id"], "exam-saved99")
        self.assertEqual(res["examId"], "exam-saved99")
        self.assertIn("/exams/save", m_save.call_args.args[1])

    def test_19_phase1_response_cap_and_duplicate_skip(self):
        huge_qs = [{"id": f"q-{i}", "question": "X" * 500} for i in range(40)]
        raw_out = {
            "ok": True,
            "count": 2,
            "items": [
                {"id": "ex-1", "title": "Đề 1", "subject": "Toán", "questions": huge_qs},
                {"id": "ex-2", "title": "Đề 2", "subject": "Lý", "questions": huge_qs},
            ],
        }
        capped = cap_phase1_tool_response("exam.list", raw_out, max_chars=6000)
        self.assertLessEqual(len(json.dumps(capped, ensure_ascii=False)), 6000)
        self.assertNotIn("questions", capped["items"][0])
        self.assertEqual(capped["items"][0]["questionCount"], 40)

        seen = {("exam.list", json.dumps({"scope": "exams"}, sort_keys=True, ensure_ascii=False)[:400])}
        fresh, _, dups, _ = split_duplicate_read_calls(
            [
                {"id": "s1", "tool": "exam.list", "args": {"scope": "exams"}},
                {"id": "s2", "tool": "studyGroup.list", "args": {"scope": "lecturer"}},
            ],
            ["exam.list", "studyGroup.list"],
            seen,
        )
        self.assertEqual(len(dups), 1)
        self.assertEqual(dups[0]["tool"], "exam.list")
        self.assertEqual(len(fresh), 1)
        self.assertEqual(fresh[0]["tool"], "studyGroup.list")

    # --- HẠNG MỤC 5: MULTI-STEP NARRATOR ---

    def test_20_multistep_narrator_lists_both_fb_and_yt(self):
        exec_res = SimpleNamespace(
            stepsExecuted=[
                {"id": "s1", "tool": "ui.openView", "ok": True, "args": {"actionType": "click", "targetName": "sidebar-social-fb-btn", "intentSummary": "Nút icon mở trang Facebook chính thức"}},
                {"id": "s2", "tool": "ui.openView", "ok": True, "args": {"actionType": "click", "targetName": "sidebar-social-yt-btn", "intentSummary": "Nút icon mở kênh YouTube chính thức"}},
            ],
            stepOutputs={
                "s1": {"ok": True, "v3_command": {"params": {"actionType": "click", "targetName": "sidebar-social-fb-btn", "intentSummary": "Nút icon mở trang Facebook chính thức"}}},
                "s2": {"ok": True, "v3_command": {"params": {"actionType": "click", "targetName": "sidebar-social-yt-btn", "intentSummary": "Nút icon mở kênh YouTube chính thức"}}},
            },
            v3Commands=[],
            actions=[],
        )
        reply = build_fast_phase3_reply(exec_res, lambda _: "fallback")
        self.assertIn("Facebook", reply)
        self.assertIn("YouTube", reply)
        self.assertIn("2 thao tác", reply)

    def test_21_multistep_narrator_lists_both_like_and_comment(self):
        exec_res = SimpleNamespace(
            stepsExecuted=[
                {"id": "s1", "tool": "forum.managePost", "ok": True, "args": {"operation": "like", "postId": "p1"}},
                {"id": "s2", "tool": "forum.managePost", "ok": True, "args": {"operation": "comment", "postId": "p1", "content": "Hay quá"}},
            ],
            stepOutputs={
                "s1": {"ok": True, "v3_command": {"params": {"operation": "like", "postId": "p1"}}},
                "s2": {"ok": True, "v3_command": {"params": {"operation": "comment", "postId": "p1"}}},
            },
            v3Commands=[],
            actions=[],
        )
        reply = build_fast_phase3_reply(exec_res, lambda _: "fallback")
        self.assertIn("thả tim", reply.lower())
        self.assertIn("bình luận", reply.lower())
        self.assertIn("Diễn đàn", reply)

    def test_22_short_ui_followup_not_downgraded_to_casual(self):
        # Dot C6 Mục 10: only has_paused_clarify=True forces domain override; casual chitchat/active WM alone does NOT.
        doms_paused = should_prevent_casual_downgrade(
            "tiktok",
            "dashboard",
            [],
            {},
            has_paused_clarify=True,
        )
        self.assertIsNotNone(doms_paused)
        self.assertGreater(len(doms_paused), 0)
        doms_free = should_prevent_casual_downgrade(
            "Nói chuyện phím không",
            "qgroup",
            [],
            {"lastUiAction": {"tool": "ui.openView", "actionType": "click", "targetName": "sidebar-social-yt-btn", "ok": True}},
            has_paused_clarify=False,
        )
        self.assertIsNone(doms_free)


if __name__ == "__main__":
    unittest.main()
