# -*- coding: utf-8 -*-
"""
Đợt C6 [SCRUM-275] — Kiểm thử hồi quy toàn diện cho 9 lỗi thực chiến Quanta (26/12/2026)
và kiểm toán dọn sạch regex đoán ý định + prompt chắp vá (Mục 10).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import importlib.util
import json
import os
import pathlib
import sys
import tempfile
import time
import unicodedata
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
AI_SERVICE_ROOT = REPO_ROOT / "services" / "ai-service"
STUDENT_SERVICE_ROOT = REPO_ROOT / "services" / "student-service"
AUTH_SERVICE_ROOT = REPO_ROOT / "services" / "auth-service"

if str(AI_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_ROOT))


def _make_hs256_jwt(payload: dict, secret: str = "quizgen-super-secret-academic-key-2026") -> str:
    hdr = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()).rstrip(b"=").decode()
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
    sig_raw = hmac.new(secret.encode(), f"{hdr}.{body}".encode(), hashlib.sha256).digest()
    sig = base64.urlsafe_b64encode(sig_raw).rstrip(b"=").decode()
    return f"{hdr}.{body}.{sig}"


def _load_module(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestDotC6QuantaLiveFixes(unittest.TestCase):
    # ------------------------------------------------------------------
    # Item 1: StudyGroup HTTP_403 auth propagation
    # ------------------------------------------------------------------
    def test_item1_resolve_profile_jwt_fallback_on_auth_403(self):
        from src.quanta_v3.executors import common

        tok = _make_hs256_jwt({
            "id": "usr-lec-c6",
            "email": "quanta.c6@uth.edu.vn",
            "role": "lecturer",
            "exp": int(time.time()) + 3600,
        })
        with patch.object(common, "http_get_json_sync", return_value=(None, 403)):
            prof = common.resolve_verified_user_profile(
                "usr-lec-c6",
                "quanta.c6@uth.edu.vn",
                {"authorization": f"Bearer {tok}"},
            )
        self.assertEqual(prof["role"], "lecturer")
        self.assertEqual(prof["email"], "quanta.c6@uth.edu.vn")
        self.assertIn("usr-lec-c6", prof["owner_ids"])

    def test_item1_study_group_actor_does_not_downgrade_to_student(self):
        from src.quanta_v3.executors import study_group_exec

        with patch.object(
            study_group_exec,
            "resolve_verified_user_profile",
            return_value={"user_id": "u-1", "email": "gv@uth.edu.vn", "role": ""},
        ):
            _, _, _, eff_role, headers, _ = asyncio.run(
                study_group_exec._resolve_actor({"userId": "u-1", "userEmail": "gv@uth.edu.vn"})
            )
        self.assertEqual(eff_role, "")
        self.assertNotIn("X-User-Role", headers)

    def test_item1_student_service_decodes_jwt_when_role_header_empty(self):
        student_auth = _load_module("c6_student_auth", STUDENT_SERVICE_ROOT / "src" / "auth.py")
        tok = _make_hs256_jwt({
            "id": "usr-lec-c6",
            "email": "gv@uth.edu.vn",
            "role": "lecturer",
            "exp": int(time.time()) + 3600,
        }, secret=student_auth.SECRET_KEY)
        with patch.dict(os.environ, {"INTERNAL_GATEWAY_SECRET": ""}):
            actor = student_auth.require_actor(
                credentials=None,
                authorization=f"Bearer {tok}",
                x_user_id="usr-lec-c6",
                x_user_email="gv@uth.edu.vn",
                x_user_role="",
                x_internal_gateway_secret=None,
            )
        self.assertEqual(actor["role"], "lecturer")

    def test_item1_auth_service_internal_caller_rules(self):
        src = (AUTH_SERVICE_ROOT / "src" / "auth_security.py").read_text(encoding="utf-8")
        self.assertIn("def _require_internal_auth_caller", src)
        self.assertIn("jwt.decode(raw_tok, SECRET_KEY, algorithms=[ALGORITHM])", src)
        self.assertIn("Forbidden: Invalid internal gateway secret.", src)
        self.assertIn("Forbidden: Missing internal gateway secret or valid bearer token.", src)

    # ------------------------------------------------------------------
    # Item 2: Casual chitchat NOT forced into tool calls
    # ------------------------------------------------------------------
    def test_item2_casual_chitchat_not_forced_by_active_wm(self):
        from src.quanta_v3.group_and_workflow_guard import should_prevent_casual_downgrade

        wm = {"lastStudyGroup": {"id": "sgrp-1", "name": "Lớp CNTT"}, "lastDoc": {"id": "tb-1", "name": "Giải tích"}}
        res = should_prevent_casual_downgrade(
            "Nói chuyện phím không",
            "qgroup",
            [{"role": "assistant", "content": "Dạ em đã mở lớp học tập ạ."}],
            wm,
            has_paused_clarify=False,
        )
        self.assertIsNone(res)

        res_paused = should_prevent_casual_downgrade(
            "Lớp CNTT",
            "qgroup",
            [],
            wm,
            has_paused_clarify=True,
        )
        self.assertIsNotNone(res_paused)
        self.assertIn("qgroup", res_paused)

    # ------------------------------------------------------------------
    # Item 3: Blueprint bloom_matrix priority & English keys
    # ------------------------------------------------------------------
    def test_item3_extract_bloom_ratios_english_keys(self):
        from src.generator import QuestionGenerator

        ratios = QuestionGenerator._extract_bloom_ratios({"know": 0, "understand": 0, "apply": 80, "analyze": 20})
        self.assertIsNotNone(ratios)
        self.assertAlmostEqual(ratios["nhanBiet"], 0.0)
        self.assertAlmostEqual(ratios["thongHieu"], 0.0)
        self.assertAlmostEqual(ratios["vanDung"], 0.8)
        self.assertAlmostEqual(ratios["phanTich"], 0.2)

    def test_item3_blueprint_bloom_matrix_overrides_default_ratio(self):
        gen_src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((AI_SERVICE_ROOT / "src").glob("generator*.py")))
        self.assertLess(
            gen_src.index("self._extract_bloom_ratios(bloom_matrix)"),
            gen_src.index("self._extract_bloom_ratios(blueprint.get(\"defaultBloomRatio\")"),
        )
        self.assertIn("TUYỆT ĐỐI KHÔNG sinh câu mức:", gen_src)
        self.assertIn("(not is_blueprint or bool(bloom_matrix))", gen_src)

    # ------------------------------------------------------------------
    # Item 4: Atomic qgroup.chatManage(action="start_huddle")
    # ------------------------------------------------------------------
    def test_item4_start_huddle_active_unfriended_and_denied(self):
        from src.quanta_v3.executors import social_exec
        from src.quanta_v3.narrator_templates import build_fast_phase3_reply

        ctx = {"userId": "u1", "userEmail": "a@uth.edu.vn", "userRole": "lecturer"}
        groups = [
            {
                "id": "dm-active",
                "name": "Bạn Active",
                "isDirect": True,
                "members": ["a@uth.edu.vn", "b@uth.edu.vn"],
            },
            {
                "id": "dm-unfriended",
                "name": "Cựu Bạn",
                "isDirect": True,
                "isUnfriended": True,
                "members": ["a@uth.edu.vn", "c@uth.edu.vn"],
            },
            {
                "id": "qg-secret",
                "name": "Nhóm Khác",
                "members": ["x@uth.edu.vn", "y@uth.edu.vn"],
            },
        ]

        with patch.object(social_exec, "fetch_social_list", new=AsyncMock(return_value=groups)), \
             patch.object(social_exec, "_check_qgroup_maintenance", new=AsyncMock(return_value=False)):
            ok_res = asyncio.run(
                social_exec.exec_qgroup_chat_manage({"action": "start_huddle", "targetId": "dm-active"}, ctx, "gọi huddle")
            )
            unf_res = asyncio.run(
                social_exec.exec_qgroup_chat_manage({"action": "start_huddle", "targetId": "dm-unfriended"}, ctx, "gọi huddle")
            )
            den_res = asyncio.run(
                social_exec.exec_qgroup_chat_manage({"action": "start_huddle", "targetId": "qg-secret"}, ctx, "gọi huddle")
            )

        self.assertTrue(ok_res["ok"])
        self.assertEqual(ok_res["v3_command"]["params"]["action"], "start_huddle")
        self.assertEqual(ok_res["v3_command"]["command"], "qgroup.chatManage")
        self.assertFalse(unf_res["ok"])
        self.assertEqual(unf_res["error"], "UNFRIENDED_HUDDLE_REFRIEND_REQUIRED")
        self.assertFalse(den_res["ok"])
        self.assertEqual(den_res["error"], "QGROUP_PERMISSION_DENIED")

        # Narrator template renders start_huddle accurately
        from types import SimpleNamespace
        fake_exec = SimpleNamespace(
            stepsExecuted=[{"id": "s1", "tool": "qgroup.chatManage", "ok": True}],
            stepOutputs={"s1": ok_res},
            v3Commands=[ok_res["v3_command"]],
        )
        reply = build_fast_phase3_reply(fake_exec, lambda _e: "")
        self.assertIn("Huddle", reply)
        self.assertNotIn("tắt thông báo", reply.lower())

    # ------------------------------------------------------------------
    # Item 5: NO_BOOK_MATCHING_TOPIC & appendMode
    # ------------------------------------------------------------------
    def test_item5_reconcile_rejects_single_token_overlap(self):
        from src.quanta_v3.executors.exam_exec import _reconcile_book_with_rows

        accessible = [
            {"id": "tb-1", "name": "Giải tích 1", "subject": "Toán"},
            {"id": "tb-2", "name": "Đối tượng phân tích thiết kế", "subject": "CNTT"},
        ]
        res = _reconcile_book_with_rows(accessible, "tb-1", "Giải tích 1", "tượng vật lý lượng tử", content_match=False)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error"], "NO_BOOK_MATCHING_TOPIC")
        # Single accidental token "tượng" must not pollute candidates
        self.assertEqual(res["candidates"], [])

    def test_item5_exam_generate_chapter_on_review_screen_with_append_mode(self):
        from src.quanta_v3.executors import exam_exec

        ctx = {
            "userId": "u1",
            "userEmail": "gv@uth.edu.vn",
            "userRole": "lecturer",
            "currentScreen": "review",
            "activeBookId": "tb-active",
            "activeBookName": "Mạng máy tính",
        }
        with patch.object(
            exam_exec,
            "_verify_accessible_book_async",
            new=AsyncMock(return_value={"ok": True, "bookId": "tb-active", "bookName": "Mạng máy tính"}),
        ), patch.object(
            exam_exec,
            "_reconcile_book_against_topic_async",
            new=AsyncMock(side_effect=AssertionError("Should NOT trigger topic guard on review screen with activeBookId")),
        ):
            res = asyncio.run(
                exam_exec.exec_exam_generate(
                    {
                        "bookId": "tb-active",
                        "chapterTitle": "Chương 3 Giao vận",
                        "questionCount": 5,
                        "appendMode": True,
                    },
                    ctx,
                    "Thêm 5 câu vận dụng chương 3",
                )
            )
        self.assertTrue(res["ok"])
        self.assertTrue(res["v3_command"]["params"].get("appendMode"))

    # ------------------------------------------------------------------
    # Item 6: Single Source of Truth SUPPORTED_EXAM_EXPORT_FORMATS
    # ------------------------------------------------------------------
    def test_item6_export_formats_single_source_of_truth(self):
        from src.quanta_v3.error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS
        from src.quanta_v3.state_snapshot import check_plan_preconditions
        from src.quanta_v3.tools_catalog import V3_TOOLS

        expected = ("docx", "pdf", "qti", "zip", "bundle", "print", "save", "omr")
        self.assertEqual(SUPPORTED_EXAM_EXPORT_FORMATS, expected)
        tool_enum = tuple(V3_TOOLS["exam.export"]["schema"].properties["format"].enum)
        self.assertEqual(tool_enum, expected)

        snap = {"step3QuestionsCount": 5, "step4QuestionsCount": 5, "savedExams": {"count": 1}}
        for fmt in expected:
            res = check_plan_preconditions([{"tool": "exam.export", "args": {"format": fmt}}], snap)
            self.assertTrue(res["ok"], f"Format {fmt} should be accepted: {res}")

        bad = check_plan_preconditions([{"tool": "exam.export", "args": {"format": "xlsx"}}], snap)
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["errorCode"], "UNSUPPORTED_EXPORT_FORMAT")

    # ------------------------------------------------------------------
    # Item 7: doc.manage(upload_from_chat), traversal block & read cap
    # ------------------------------------------------------------------
    def test_item7_upload_from_chat_and_traversal_block(self):
        from src.quanta_v3.executors import docs_exec

        ctx_empty = {"userId": "u1", "userEmail": "gv@uth.edu.vn", "userRole": "lecturer"}
        res_empty = asyncio.run(docs_exec.exec_doc_manage({"action": "upload_from_chat"}, ctx_empty, "tải sách lên"))
        self.assertFalse(res_empty["ok"])
        self.assertEqual(res_empty["error"], "MISSING_MEDIA_ATTACHMENT")

        with tempfile.TemporaryDirectory() as tmp:
            nfd_name = unicodedata.normalize("NFD", "Giáo trình Toán.pdf")
            fpath = pathlib.Path(tmp) / "chat_doc.pdf"
            fpath.write_bytes(b"%PDF-1.4 test content")
            ctx_ok = {
                **ctx_empty,
                "_chatAttachments": [{"storedName": "chat_doc.pdf", "name": nfd_name, "fileType": "application/pdf"}],
            }
            captured = {}

            class _FakeResp:
                status_code = 202
                content = b'{"id": "tb-new-1", "name": "Giao trinh Toan.pdf", "status": "processing"}'
                def json(self):
                    return json.loads(self.content.decode())

            class _FakeClient:
                def __init__(self, *a, **kw):
                    pass
                async def __aenter__(self):
                    return self
                async def __aexit__(self, *a):
                    return False
                async def post(self, url, headers=None, files=None, data=None):
                    captured["url"] = url
                    captured["filename"] = files["file"][0]
                    captured["headers"] = headers or {}
                    return _FakeResp()

            with patch("src.copilot_media.CHAT_UPLOADS_DIR", tmp), \
                 patch("httpx.AsyncClient", _FakeClient):
                res_ok = asyncio.run(docs_exec.exec_doc_manage({"action": "upload_from_chat"}, ctx_ok, "tải lên"))

        self.assertTrue(res_ok["ok"])
        self.assertTrue(captured["url"].endswith("/upload"))
        self.assertNotIn("Content-Type", captured["headers"])
        self.assertEqual(captured["filename"], unicodedata.normalize("NFC", nfd_name))

        # Traversal attempt rejected safely
        self.assertIsNone(docs_exec._read_chat_upload_bytes_safe(str(REPO_ROOT / "tests"), "../../README.md"))

    def test_item7_per_tool_read_cap_exempts_read_pages(self):
        from src.quanta_v3.planner_recovery import split_duplicate_read_calls

        seen = {("doc.list", '{"keyword":"a"}'), ("doc.list", '{"keyword":"b"}')}
        fresh, _, dup, _ = split_duplicate_read_calls(
            [{"id": "s3", "tool": "doc.list", "args": {"keyword": "c"}}],
            ["doc.list"],
            seen,
            max_per_tool=2,
        )
        self.assertEqual(fresh, [])
        self.assertEqual(len(dup), 1)

        seen_pages = {("doc.readPages", '{"page":1}'), ("doc.readPages", '{"page":2}')}
        fresh_p, _, dup_p, _ = split_duplicate_read_calls(
            [{"id": "s3", "tool": "doc.readPages", "args": {"page": 3}}],
            ["doc.readPages"],
            seen_pages,
            max_per_tool=2,
        )
        self.assertEqual(len(fresh_p), 1)
        self.assertEqual(dup_p, [])

    # ------------------------------------------------------------------
    # Item 8: Forum attachment.documentId, GMT+7 sort, no fake support warn
    # ------------------------------------------------------------------
    def test_item8_forum_attachment_doc_enrichment_and_gmt7_sort(self):
        from src.quanta_v3.executors import social_exec
        from src.quanta_v3.llm_runtime import verify_and_sanitize_reply

        media = social_exec._extract_forum_media_body({
            "attachments": [{"documentId": "tb-99", "name": "De cuong.pdf", "lineageId": "lin-1", "versionNumber": 2}]
        })
        self.assertEqual(media["documentId"], "tb-99")
        self.assertEqual(media["lineageId"], "lin-1")
        self.assertEqual(media["versionNumber"], "2")
        self.assertIn("/tb-99/download", media["attachmentDownloadUrl"])

        fake_posts = [
            {"id": "p-old", "title": "Cũ", "content": "x", "createdAtMs": 1700000000000},
            {"id": "p-new", "title": "Mới", "content": "y", "createdAtMs": 1766700000000},
        ]
        with patch.object(social_exec, "fetch_social_list", new=AsyncMock(return_value=fake_posts)):
            list_res = asyncio.run(social_exec.exec_forum_list_posts({"limit": 10}, {}, "xem bài"))
        self.assertTrue(list_res["ok"])
        self.assertEqual([p["id"] for p in list_res["items"]], ["p-new", "p-old"])
        self.assertTrue(list_res["items"][0]["createdAt"])

        # No fake "chưa mở Trung tâm Hỗ trợ" appended when post contains "hỗ trợ"
        out_reply = verify_and_sanitize_reply(
            "Dạ em đã đăng bài chia sẻ tài liệu hỗ trợ sinh viên ạ.",
            [{"type": "virtual_hands", "data": {"targetScreen": "forum", "actionType": "v3_command"}}],
            user_message="Đăng bài diễn đàn và chia sẻ tài liệu hỗ trợ sinh viên",
        )
        self.assertNotIn("Trung tâm Hỗ trợ", out_reply)

    # ------------------------------------------------------------------
    # Item 9: qgroup messages, primaryModel, auditor & observatory
    # ------------------------------------------------------------------
    def test_item9_qgroup_find_contacts_messages_auth_and_limit(self):
        from src.quanta_v3.executors import social_exec

        groups = [{
            "id": "qg-1",
            "name": "Nhóm AI",
            "members": ["gv@uth.edu.vn"],
            "messages": [{"id": f"m{i}", "text": f"hi {i}", "senderName": "GV"} for i in range(10)],
        }]
        ctx = {"userId": "u1", "userEmail": "gv@uth.edu.vn", "userRole": "lecturer"}
        with patch.object(social_exec, "http_json_with_status", new=AsyncMock(return_value={"ok": True, "data": {"groups": groups}})):
            ok_m = asyncio.run(social_exec.exec_qgroup_find_contacts({"kind": "messages", "targetId": "qg-1", "limit": 3}, ctx, "đọc tin"))
        self.assertTrue(ok_m["ok"])
        self.assertEqual(len(ok_m["items"]), 3)
        # With no targetId/targetName/targetEmail: aggregates across member groups,
        # prioritizes unread groups, sorts newest first, respects limit, never leaks non-member groups.
        multi_groups = [
            {
                "id": "qg-read",
                "name": "Nhóm Đã Đọc",
                "members": ["gv@uth.edu.vn"],
                "unreadCount": 0,
                "messages": [
                    {"id": "m-read-new", "text": "tin mới đã đọc", "senderName": "A", "createdAtMs": 2000},
                ],
            },
            {
                "id": "qg-unread",
                "name": "Nhóm Chưa Đọc",
                "members": ["gv@uth.edu.vn"],
                "unreadCount": 2,
                "messages": [
                    {"id": "m-unread-old", "text": "tin cũ chưa đọc", "senderName": "B", "createdAtMs": 1000},
                    {"id": "m-unread-new", "text": "tin mới chưa đọc", "senderName": "B", "createdAtMs": 1500},
                ],
            },
            {
                "id": "qg-foreign",
                "name": "Nhóm Bí Mật",
                "members": ["other@uth.edu.vn"],
                "unreadCount": 5,
                "messages": [
                    {"id": "m-secret", "text": "BÍ MẬT", "senderName": "C", "createdAtMs": 9999},
                ],
            },
        ]
        with patch.object(social_exec, "http_json_with_status", new=AsyncMock(return_value={"ok": True, "data": {"groups": multi_groups}})):
            agg_res = asyncio.run(social_exec.exec_qgroup_find_contacts({"kind": "messages", "limit": 2}, ctx, "kiểm tra tin nhắn mới"))
        self.assertTrue(agg_res["ok"])
        self.assertEqual(agg_res.get("mode"), "recent_across_groups")
        self.assertEqual(agg_res.get("unreadGroupsCount"), 1)
        self.assertEqual(agg_res.get("groupsChecked"), 2)
        self.assertEqual([m["id"] for m in agg_res["items"]], ["m-unread-new", "m-unread-old"])
        self.assertNotIn("m-secret", [m["id"] for m in agg_res["items"]])

    def test_item9_primary_model_auditor_and_observatory(self):
        from src.quanta_v3 import shared_runtime_store
        from src.quanta_trace_auditor import audit_turn_advanced_signals
        from src.quanta_observatory import evaluate_quanta_turn

        with patch.dict(os.environ, {"AI_MODEL": "gemini-3-flash-preview"}), \
             patch("src.quanta_v3.executors.common.fetch_system_master_config_sync", return_value={}):
            self.assertEqual(shared_runtime_store.resolve_configured_primary_model(), "gemini-3-flash-preview")

        # Auditor does NOT falsely penalize gemini-2.5 when primaryModel is unset
        delta, _, notes = audit_turn_advanced_signals(
            "liệt kê giáo trình",
            "Dạ em tìm thấy 3 giáo trình.",
            routing={},
            telemetry={"calledTools": [{"name": "doc.list", "ok": True}]},
            usage={"model": "gemini-2.5-flash"},
        )
        self.assertFalse(any("fallback_model" in n for n in notes))

        # Observatory exempts confirmation_required & disambiguation_choices from empty_tool_miss
        res_obs = evaluate_quanta_turn(
            "xóa nhóm qg-1",
            "Thầy/Cô xác nhận xóa nhóm?",
            routing={"routeMode": "action_command"},
            telemetry={"calledTools": [], "actionTypes": ["confirmation_required"]},
            usage={"model": "gemini-3-flash-preview"},
        )
        self.assertNotEqual(res_obs.get("failureCategory"), "empty_tool_miss")

    # ------------------------------------------------------------------
    # Item 10: Regex & prompt patch audit
    # ------------------------------------------------------------------
    def test_item10_intent_regexes_removed_and_rules_compressed(self):
        from src.quanta_v3.tools_catalog import V3_TOOLS, build_planner_tool_rules

        qv3 = AI_SERVICE_ROOT / "src" / "quanta_v3"
        forbidden_symbols = [
            "_KNOWN_LINK_TARGETS",
            "_CASUAL_SOCIAL_RE",
            "_DOMAIN_OR_ACTION_RE",
            "_POISON_HISTORY_RE",
            "_PURE_CASUAL_CHITCHAT_RE",
            "_BROADCAST_ALL_GROUPS_RE",
            "_COMPLAINT_DISCREPANCY_RE",
            "_CALL_INTENT_RE",
            "0364591363",
        ]
        for fname in ("turn_truth_guard.py", "group_and_workflow_guard.py", "input_and_entity_guard.py", "llm_runtime.py"):
            txt = (qv3 / fname).read_text(encoding="utf-8")
            for sym in forbidden_symbols:
                self.assertNotIn(sym, txt, f"{sym} should be removed from {fname}")

        rules = "\n".join(build_planner_tool_rules(set(V3_TOOLS.keys()), [], "test"))
        self.assertLess(len(rules), 1800)


if __name__ == "__main__":
    unittest.main()
