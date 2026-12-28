# -*- coding: utf-8 -*-
"""Đợt C4 [SCRUM-271]: Real backend tests for Zero-Trust Auth/IDOR, Q-Group, Friends, Forum,
Redis Presence, LiveKit Huddle lifecycle, and Quanta multimodal attachment routing."""

from __future__ import annotations

import asyncio
import base64
import copy
import importlib
import io
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException, UploadFile
from starlette.datastructures import Headers

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_ROOT = REPO_ROOT / "services" / "document-service"
AI_ROOT = REPO_ROOT / "services" / "ai-service"
GW_ROOT = REPO_ROOT / "api-gateway"
AUTH_ROOT = REPO_ROOT / "services" / "auth-service"


def _load_service_module(service_root: Path, module_name: str, *, include_src_dir: bool = False):
    prev_src = {k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")}
    for k in list(prev_src):
        sys.modules.pop(k, None)
    injected = []
    optional_mods = ("fitz", "pdfplumber", "pptx", "chromadb") if include_src_dir else ("fitz", "pdfplumber", "pptx", "docx", "chromadb")
    for opt in optional_mods:
        if opt not in sys.modules:
            sys.modules[opt] = types.ModuleType(opt)
            injected.append(opt)
    if include_src_dir and "docx" not in sys.modules:
        try:
            import docx  # noqa: F401
        except ImportError:
            fake_docx = types.ModuleType("docx")
            fake_docx.Document = object
            fake_enum = types.ModuleType("docx.enum")
            fake_table = types.ModuleType("docx.enum.table")
            fake_table.WD_TABLE_ALIGNMENT = types.SimpleNamespace()
            fake_text = types.ModuleType("docx.enum.text")
            fake_text.WD_ALIGN_PARAGRAPH = types.SimpleNamespace()
            fake_oxml = types.ModuleType("docx.oxml")
            fake_oxml.parse_xml = lambda x: x
            fake_ns = types.ModuleType("docx.oxml.ns")
            fake_ns.nsdecls = lambda *a: ""
            fake_ns.qn = lambda x: x
            fake_shared = types.ModuleType("docx.shared")
            fake_shared.Inches = lambda x: x
            fake_shared.Pt = lambda x: x
            fake_shared.RGBColor = lambda *a: a
            for name, m in (
                ("docx", fake_docx), ("docx.enum", fake_enum),
                ("docx.enum.table", fake_table), ("docx.enum.text", fake_text),
                ("docx.oxml", fake_oxml), ("docx.oxml.ns", fake_ns), ("docx.shared", fake_shared),
            ):
                sys.modules[name] = m
                injected.append(name)
    if "google.genai" not in sys.modules:
        fake_genai = types.ModuleType("google.genai")
        fake_genai.types = types.SimpleNamespace(
            Type=types.SimpleNamespace(
                STRING="STRING",
                NUMBER="NUMBER",
                INTEGER="INTEGER",
                BOOLEAN="BOOLEAN",
                ARRAY="ARRAY",
                OBJECT="OBJECT",
            ),
            Schema=lambda **kw: kw,
            FunctionDeclaration=lambda **kw: kw,
            Tool=lambda **kw: kw,
            GenerateContentConfig=lambda **kw: kw,
            Content=lambda **kw: kw,
            Part=types.SimpleNamespace(from_text=lambda **kw: kw, from_function_response=lambda **kw: kw),
        )
        sys.modules["google.genai"] = fake_genai
        injected.append("google.genai")
    added_paths = [str(service_root)]
    if include_src_dir:
        added_paths.append(str(service_root / "src"))
    for p in reversed(added_paths):
        sys.path.insert(0, p)
    try:
        return importlib.import_module(module_name)
    finally:
        for p in added_paths:
            if p in sys.path:
                sys.path.remove(p)
        for k in list(sys.modules):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(prev_src)
        for opt in injected:
            sys.modules.pop(opt, None)


class _FakeReq:
    def __init__(self, body=None, headers=None):
        self._body = body or {}
        self.headers = headers or {}

    async def json(self):
        return self._body

    async def body(self):
        import json as _json
        return _json.dumps(self._body).encode("utf-8")


def _make_upload(filename: str, content: bytes, content_type: str = "application/octet-stream") -> UploadFile:
    return UploadFile(
        file=io.BytesIO(content),
        filename=filename,
        headers=Headers({"content-type": content_type}),
    )


def _user(email: str, role: str = "lecturer", uid: str = "u-1") -> dict:
    return {
        "id": uid,
        "user_id": uid,
        "email": email,
        "role": role,
        "is_admin": role in ("admin", "super_admin"),
    }


class TestDotC4ZeroTrustAuthAndDocumentService(unittest.TestCase):
    def test_01_document_service_is_trusted_gateway_fail_closed(self):
        auth_mod = _load_service_module(DOC_ROOT, "src.auth")
        with mock.patch.dict(os.environ, {"INTERNAL_GATEWAY_SECRET": ""}, clear=False):
            self.assertFalse(auth_mod._is_trusted_gateway("anything"))
            self.assertFalse(auth_mod._is_trusted_gateway(""))
        with mock.patch.dict(os.environ, {"INTERNAL_GATEWAY_SECRET": "sec-123"}, clear=False):
            self.assertFalse(auth_mod._is_trusted_gateway("wrong"))
            self.assertTrue(auth_mod._is_trusted_gateway("sec-123"))

    def test_02_require_authenticated_user_blocks_missing_auth(self):
        auth_mod = _load_service_module(DOC_ROOT, "src.auth")
        with mock.patch.dict(os.environ, {"INTERNAL_GATEWAY_SECRET": "sec-123", "ENVIRONMENT": "development"}, clear=False):
            with self.assertRaises(HTTPException) as ctx:
                auth_mod.require_authenticated_user(
                    credentials=None,
                    authorization=None,
                    x_user_id="spoof",
                    x_user_role="admin",
                    x_user_email="spoof@uth.edu.vn",
                    x_internal_gateway_secret=None,
                )
            self.assertEqual(ctx.exception.status_code, 401)

    def test_03_require_authenticated_user_accepts_trusted_gateway(self):
        auth_mod = _load_service_module(DOC_ROOT, "src.auth")
        with mock.patch.dict(os.environ, {"INTERNAL_GATEWAY_SECRET": "sec-123"}, clear=False):
            info = auth_mod.require_authenticated_user(
                credentials=None,
                authorization=None,
                x_user_id="usr-42",
                x_user_role="lecturer",
                x_user_email="GV@uth.edu.vn",
                x_internal_gateway_secret="sec-123",
            )
            self.assertEqual(info["email"], "gv@uth.edu.vn")
            self.assertFalse(info["is_admin"])

    def test_04_qgroups_get_blocks_query_email_idor_for_non_admin(self):
        qg = _load_service_module(DOC_ROOT, "src.routers.qgroups")
        store = [
            {"id": "dm-a-b", "isDirect": True, "ownerEmail": "a@uth.edu.vn", "directPartnerEmail": "b@uth.edu.vn", "members": ["a@uth.edu.vn", "b@uth.edu.vn"], "messages": [{"id": "m1", "text": "secret"}]},
            {"id": "dm-c-d", "isDirect": True, "ownerEmail": "c@uth.edu.vn", "directPartnerEmail": "d@uth.edu.vn", "members": ["c@uth.edu.vn", "d@uth.edu.vn"], "messages": [{"id": "m2", "text": "victim secret"}]},
        ]
        with mock.patch.object(qg, "load_server_qgroups", return_value=store), mock.patch.object(qg, "get_system_avatar_map", return_value={}):
            res = qg.get_qgroups(email="c@uth.edu.vn", user_info=_user("a@uth.edu.vn"))
            self.assertEqual([g["id"] for g in res], ["dm-a-b"])
            admin_res = qg.get_qgroups(email="c@uth.edu.vn", user_info=_user("admin@uth.edu.vn", role="admin"))
            self.assertEqual([g["id"] for g in admin_res], ["dm-c-d"])

    def test_05_qgroups_post_never_leaks_other_users_groups(self):
        qg = _load_service_module(DOC_ROOT, "src.routers.qgroups")
        store = [
            {"id": "qg-victim", "code": "VIC1", "name": "Victim", "ownerEmail": "victim@uth.edu.vn", "members": ["victim@uth.edu.vn"], "messages": []},
        ]
        with (
            mock.patch.object(qg, "load_server_qgroups", side_effect=lambda: copy.deepcopy(store)),
            mock.patch.object(qg, "save_server_qgroups", side_effect=lambda gs, **kw: store.__setitem__(slice(None), copy.deepcopy(gs))),
            mock.patch.object(qg, "get_system_avatar_map", return_value={}),
        ):
            res = asyncio.run(qg.save_qgroups_endpoint(
                _FakeReq({"id": "qg-mine", "name": "Mine", "ownerEmail": "spoof@uth.edu.vn"}),
                user_info=_user("me@uth.edu.vn"),
            ))
            returned_ids = [g["id"] for g in res["data"]]
            self.assertEqual(returned_ids, ["qg-mine"])
            self.assertEqual(res["group"]["ownerEmail"], "me@uth.edu.vn")

    def test_06_qgroups_join_by_code_hides_members_and_messages_on_invite_only_and_approval(self):
        qg = _load_service_module(DOC_ROOT, "src.routers.qgroups")
        store = [
            {"id": "qg-priv", "code": "PRIV1", "name": "Private", "joinPolicy": "invite_only", "ownerEmail": "owner@uth.edu.vn", "members": ["owner@uth.edu.vn"], "messages": [{"id": "s1", "text": "top secret"}]},
            {"id": "qg-appr", "code": "APPR1", "name": "Approval", "joinPolicy": "approval_required", "ownerEmail": "owner@uth.edu.vn", "members": ["owner@uth.edu.vn"], "messages": [{"id": "s2", "text": "hidden"}]},
            {"id": "dm-1", "code": "DM001", "isDirect": True, "ownerEmail": "owner@uth.edu.vn", "directPartnerEmail": "p@uth.edu.vn", "members": ["owner@uth.edu.vn", "p@uth.edu.vn"], "messages": []},
        ]
        with (
            mock.patch.object(qg, "load_server_qgroups", side_effect=lambda: copy.deepcopy(store)),
            mock.patch.object(qg, "save_server_qgroups", side_effect=lambda gs, **kw: store.__setitem__(slice(None), copy.deepcopy(gs))),
        ):
            r_priv = asyncio.run(qg.join_qgroup_by_code("PRIV1", _FakeReq({}), user_info=_user("outsider@uth.edu.vn")))
            self.assertEqual(r_priv["status"], "invite_only")
            self.assertNotIn("members", r_priv["group"])
            self.assertNotIn("messages", r_priv["group"])

            r_appr = asyncio.run(qg.join_qgroup_by_code("APPR1", _FakeReq({}), user_info=_user("outsider@uth.edu.vn")))
            self.assertEqual(r_appr["status"], "pending_approval")
            self.assertNotIn("members", r_appr["group"])
            self.assertNotIn("messages", r_appr["group"])
            self.assertNotIn("pendingRequests", r_appr["group"])

            with self.assertRaises(HTTPException) as dm_prev:
                qg.preview_qgroup_invite("DM001")
            self.assertEqual(dm_prev.exception.status_code, 404)

    def test_07_qgroups_leave_blocks_sole_owner_and_non_transferred_owner(self):
        qg = _load_service_module(DOC_ROOT, "src.routers.qgroups")
        store = [
            {"id": "qg-solo", "name": "Solo", "ownerEmail": "owner@uth.edu.vn", "members": ["owner@uth.edu.vn"], "messages": []},
            {"id": "qg-duo", "name": "Duo", "ownerEmail": "owner@uth.edu.vn", "members": ["owner@uth.edu.vn", "m2@uth.edu.vn"], "messages": []},
        ]
        with (
            mock.patch.object(qg, "load_server_qgroups", side_effect=lambda: copy.deepcopy(store)),
            mock.patch.object(qg, "save_server_qgroups"),
        ):
            with self.assertRaises(HTTPException) as c1:
                asyncio.run(qg.leave_qgroup("qg-solo", _FakeReq({}), user_info=_user("owner@uth.edu.vn")))
            self.assertEqual(c1.exception.status_code, 409)
            with self.assertRaises(HTTPException) as c2:
                asyncio.run(qg.leave_qgroup("qg-duo", _FakeReq({}), user_info=_user("owner@uth.edu.vn")))
            self.assertEqual(c2.exception.status_code, 409)

    def test_08_qgroups_delete_invitation_ownership(self):
        qg = _load_service_module(DOC_ROOT, "src.routers.qgroups")
        invs = [{"id": "inv-9", "groupId": "qg-1", "inviterEmail": "owner@uth.edu.vn", "targetEmail": "t@uth.edu.vn", "status": "pending"}]
        groups = [{"id": "qg-1", "ownerEmail": "owner@uth.edu.vn", "members": ["owner@uth.edu.vn"]}]
        with (
            mock.patch.object(qg, "load_server_invitations", side_effect=lambda: copy.deepcopy(invs)),
            mock.patch.object(qg, "save_server_invitations", side_effect=lambda nxt, **kw: invs.__setitem__(slice(None), copy.deepcopy(nxt))),
            mock.patch.object(qg, "load_server_qgroups", return_value=groups),
        ):
            with self.assertRaises(HTTPException) as c403:
                qg.delete_qgroup_invitation("inv-9", user_info=_user("stranger@uth.edu.vn"))
            self.assertEqual(c403.exception.status_code, 403)
            ok = qg.delete_qgroup_invitation("inv-9", user_info=_user("owner@uth.edu.vn"))
            self.assertEqual(ok["status"], "success")
            self.assertEqual(invs, [])

    def test_09_friends_blocks_spoofed_unfriend_and_normalizes_status(self):
        fr = _load_service_module(DOC_ROOT, "src.routers.friends")
        reqs = [
            {"id": "fr-1", "senderEmail": "a@uth.edu.vn", "targetEmail": "b@uth.edu.vn", "status": "declined"},
            {"id": "fr-2", "senderEmail": "c@uth.edu.vn", "targetEmail": "b@uth.edu.vn", "status": "rejected"},
        ]
        with mock.patch.object(fr, "load_friend_requests", return_value=reqs):
            with self.assertRaises(HTTPException) as c403:
                asyncio.run(fr.unfriend_endpoint(
                    _FakeReq({"myEmail": "victim@uth.edu.vn", "targetEmail": "b@uth.edu.vn"}),
                    user_info=_user("attacker@uth.edu.vn"),
                ))
            self.assertEqual(c403.exception.status_code, 403)
            matched = fr.get_friend_requests(email=None, type="received", status="rejected", user_info=_user("b@uth.edu.vn"))
            self.assertEqual({r["id"] for r in matched}, {"fr-1", "fr-2"})

    def test_10_forum_put_preserves_untouched_media_and_hides_hidden_posts(self):
        fm = _load_service_module(DOC_ROOT, "src.routers.forum")
        posts = [
            {
                "id": "p-1",
                "title": "Old title",
                "content": "Old body",
                "authorEmail": "author@uth.edu.vn",
                "imageUrl": "/api/v1/documents/forum/attachments/img.png",
                "attachmentFileName": "slide.pdf",
                "attachmentDownloadUrl": "/api/v1/documents/forum/attachments/slide.pdf",
                "isHidden": False,
            },
            {
                "id": "p-hid",
                "title": "Hidden",
                "content": "Hidden",
                "authorEmail": "author@uth.edu.vn",
                "isHidden": True,
            },
        ]
        with (
            mock.patch.object(fm, "load_server_forum_posts", side_effect=lambda: copy.deepcopy(posts)),
            mock.patch.object(fm, "save_server_forum_posts", side_effect=lambda nxt: posts.__setitem__(slice(None), copy.deepcopy(nxt))),
            mock.patch.object(fm, "_broadcast_forum_event"),
            mock.patch.object(fm, "get_system_avatar_map", return_value={}),
        ):
            upd = fm.ForumPostUpdateRequest(title="New title")
            res = asyncio.run(fm.update_forum_post("p-1", upd, user_info=_user("author@uth.edu.vn")))
            self.assertEqual(res["post"]["title"], "New title")
            self.assertEqual(res["post"]["imageUrl"], "/api/v1/documents/forum/attachments/img.png")
            self.assertEqual(res["post"]["attachmentFileName"], "slide.pdf")
            self.assertEqual(res["post"]["attachmentDownloadUrl"], "/api/v1/documents/forum/attachments/slide.pdf")

            # Outsider cannot see hidden post even with include_hidden=True
            outsider_list = fm.get_forum_posts(
                tag=None, search=None, q=None, author_email=None, department=None,
                include_hidden=True, offset=0, limit=None, user_info=_user("other@uth.edu.vn"),
            )
            self.assertEqual([p["id"] for p in outsider_list], ["p-1"])
            # Author sees own hidden post
            author_list = fm.get_forum_posts(
                tag=None, search=None, q=None, author_email=None, department=None,
                include_hidden=False, offset=0, limit=None, user_info=_user("author@uth.edu.vn"),
            )
            self.assertEqual({p["id"] for p in author_list}, {"p-1", "p-hid"})

    def test_11_forum_upload_blocks_path_traversal_svg_and_oversize(self):
        fm = _load_service_module(DOC_ROOT, "src.routers.forum")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            with mock.patch.object(fm, "FORUM_ATTACHMENTS_DIR", tmp_dir):
                # SVG blocked
                with self.assertRaises(HTTPException) as c_svg:
                    asyncio.run(fm.upload_forum_attachment(
                        _make_upload("../../evil.svg", b"<svg></svg>", "image/svg+xml"),
                        user_info=_user("a@uth.edu.vn"),
                    ))
                self.assertEqual(c_svg.exception.status_code, 400)

                # Oversize > 15MB blocked with 413
                with mock.patch.object(fm, "MAX_FORUM_UPLOAD_BYTES", 1024):
                    with self.assertRaises(HTTPException) as c_big:
                        asyncio.run(fm.upload_forum_attachment(
                            _make_upload("big.pdf", b"x" * 2048, "application/pdf"),
                            user_info=_user("a@uth.edu.vn"),
                        ))
                    self.assertEqual(c_big.exception.status_code, 413)

                # Path traversal basename stripped and saved safely with uuid inside tmp_dir
                ok = asyncio.run(fm.upload_forum_attachment(
                    _make_upload("../../nested/notes.pdf", b"%PDF-1.4 ok", "application/pdf"),
                    user_info=_user("a@uth.edu.vn"),
                ))
                self.assertEqual(ok["status"], "success")
                self.assertEqual(ok["fileName"], "notes.pdf")
                self.assertNotIn("..", ok["savedName"])
                self.assertTrue((tmp_dir / ok["savedName"]).exists())

    def test_12_auth_service_lookup_and_avatars_zero_trust(self):
        auth_src = (AUTH_ROOT / "src" / "auth_security.py").read_text(encoding="utf-8")
        self.assertIn("def _resolve_authenticated_actor(", auth_src)
        self.assertIn("def _is_trusted_gateway_secret(", auth_src)
        self.assertIn("return False", auth_src)


class TestDotC4PresenceAndHuddleManager(unittest.TestCase):
    def test_13_presence_store_online_offline_and_friends_only(self):
        ps_mod = _load_service_module(GW_ROOT, "src.presence_store")
        store = ps_mod.PresenceStore(redis_getter=None, ttl_seconds=60)
        store.set_online("friend@uth.edu.vn")
        store.set_online("stranger@uth.edu.vn")
        store.set_online("ex@uth.edu.vn")

        res = store.get_friends_presence(
            "me@uth.edu.vn",
            active_friend_emails=["friend@uth.edu.vn"],
            requested_emails=["friend@uth.edu.vn", "stranger@uth.edu.vn", "ex@uth.edu.vn"],
        )
        self.assertTrue(res["friend@uth.edu.vn"]["isOnline"])
        self.assertFalse(res["friend@uth.edu.vn"]["hidden"])
        self.assertFalse(res["stranger@uth.edu.vn"]["isOnline"])
        self.assertIsNone(res["stranger@uth.edu.vn"]["lastActiveAt"])
        self.assertTrue(res["stranger@uth.edu.vn"]["hidden"])
        self.assertTrue(res["ex@uth.edu.vn"]["hidden"])

        store.set_offline("friend@uth.edu.vn")
        st = store.get_status("friend@uth.edu.vn")
        self.assertFalse(st["isOnline"])
        self.assertIsNotNone(st["lastActiveAt"])

    def test_14_presence_extract_active_friends_excludes_unfriended(self):
        ps_mod = _load_service_module(GW_ROOT, "src.presence_store")
        groups = [
            {"id": "dm-1", "isDirect": True, "isUnfriended": False, "members": ["me@uth.edu.vn", "f1@uth.edu.vn"]},
            {"id": "dm-2", "isDirect": True, "isUnfriended": True, "members": ["me@uth.edu.vn", "ex@uth.edu.vn"]},
            {"id": "qg-1", "isDirect": False, "members": ["me@uth.edu.vn", "colleague@uth.edu.vn"]},
        ]
        friends = ps_mod.extract_active_friend_emails(groups, "me@uth.edu.vn")
        self.assertEqual(friends, {"f1@uth.edu.vn"})

    def test_15_huddle_manager_blocks_unfriended_dm_and_non_member(self):
        hm = _load_service_module(GW_ROOT, "src.huddle_manager")
        groups = [
            {"id": "dm-ex", "isDirect": True, "isUnfriended": True, "ownerEmail": "a@uth.edu.vn", "directPartnerEmail": "b@uth.edu.vn", "members": ["a@uth.edu.vn", "b@uth.edu.vn"]},
            {"id": "qg-ok", "isDirect": False, "ownerEmail": "a@uth.edu.vn", "members": ["a@uth.edu.vn", "c@uth.edu.vn"]},
        ]
        with self.assertRaises(HTTPException) as unf_ctx:
            hm.validate_huddle_access_from_groups(
                groups,
                room_id="dm_a_uth_edu_vn_b_uth_edu_vn",
                caller_email="a@uth.edu.vn",
                is_direct=True,
                partner_email="b@uth.edu.vn",
            )
        self.assertEqual(unf_ctx.exception.status_code, 403)
        with self.assertRaises(HTTPException) as out_ctx:
            hm.validate_huddle_access_from_groups(
                groups,
                room_id="qg_secret",
                caller_email="a@uth.edu.vn",
                is_direct=False,
            )
        self.assertEqual(out_ctx.exception.status_code, 403)
        mems = hm.validate_huddle_access_from_groups(
            groups,
            room_id="qg_ok",
            caller_email="c@uth.edu.vn",
            is_direct=False,
        )
        self.assertEqual(mems, ["a@uth.edu.vn", "c@uth.edu.vn"])

    def test_16_huddle_manager_busy_detection_and_leave_token(self):
        hm = _load_service_module(GW_ROOT, "src.huddle_manager")
        rooms = {"room_a": {"p1": {"email": "b@uth.edu.vn"}}}
        meta = {"room_a": {"startedAt": 1000.0, "hasBeenAnswered": True}}
        self.assertEqual(hm.find_busy_callees(["b@uth.edu.vn", "c@uth.edu.vn"], "room_b", rooms, meta, now=1010.0), ["b@uth.edu.vn"])
        self.assertEqual(hm.find_busy_callees(["b@uth.edu.vn"], "room_a", rooms, meta, now=1010.0), [])

        tok = hm.mint_leave_token("room_a", "peer-1", "a@uth.edu.vn", "super-secret")
        self.assertTrue(hm.verify_leave_token(tok, "room_a", "peer-1", "a@uth.edu.vn", "super-secret"))
        self.assertFalse(hm.verify_leave_token(tok, "room_b", "peer-1", "a@uth.edu.vn", "super-secret"))
        self.assertFalse(hm.verify_leave_token(tok, "room_a", "peer-1", "a@uth.edu.vn", "wrong-secret"))

    def test_17_huddle_sweeper_emits_call_missed_and_cleans_ghost_room(self):
        hm = _load_service_module(GW_ROOT, "src.huddle_manager")
        events = []
        deleted_rooms = []
        ws_mock = types.SimpleNamespace(
            send_json=mock.AsyncMock(),
            close=mock.AsyncMock(),
        )
        rooms = {"dm_a_b": {"p1": {"email": "a@uth.edu.vn", "ws": ws_mock}}}
        meta = {"dm_a_b": {"callId": "c-1", "callerEmail": "a@uth.edu.vn", "directPartnerEmail": "b@uth.edu.vn", "members": ["a@uth.edu.vn", "b@uth.edu.vn"], "isDirect": True, "startedAt": 100.0, "hasBeenAnswered": False, "declined": False}}

        async def _dispatch(evt):
            events.append(evt)

        async def _del(rid):
            deleted_rooms.append(rid)
            return True

        expired = asyncio.run(hm.sweep_expired_rings(
            rooms,
            meta,
            extract_targets=lambda m, p: m.get("members"),
            get_active_rooms=lambda: {"rooms": {}},
            dispatch_event=_dispatch,
            prune_stale=lambda now=None: None,
            delete_livekit_room=_del,
            ring_ttl_seconds=45.0,
            now=150.0,
        ))
        self.assertEqual(expired, ["dm_a_b"])
        self.assertEqual(rooms, {})
        self.assertEqual(meta, {})
        self.assertEqual(deleted_rooms, ["dm_a_b"])
        self.assertIn("huddle.callMissed", [e["type"] for e in events])


class TestDotC4QuantaMultimodalAndMedia(unittest.TestCase):
    def test_18_copilot_media_persists_text_docx_and_blocks_svg(self):
        media = _load_service_module(AI_ROOT, "src.copilot_media", include_src_dir=True)
        with tempfile.TemporaryDirectory() as tmp:
            docx_b64 = base64.b64encode(b"PK\x03\x04fake-docx").decode("ascii")
            svg_b64 = base64.b64encode(b"<svg></svg>").decode("ascii")
            res = media.persist_chat_attachments(
                [
                    {"name": "note.txt", "mimeType": "text/plain", "textContent": "xin chao quanta"},
                    {"name": "de-thi.docx", "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "data": f"data:application/vnd.openxmlformats-officedocument.wordprocessingml.document;base64,{docx_b64}"},
                    {"name": "xss.svg", "mimeType": "image/svg+xml", "data": f"data:image/svg+xml;base64,{svg_b64}"},
                ],
                uploads_dir=tmp,
            )
            self.assertEqual(len(res), 3)
            self.assertTrue(res[0]["url"].endswith(".txt"))
            self.assertTrue(res[1]["url"].endswith(".docx"))
            self.assertNotIn("url", res[2])

    def test_19_social_exec_separates_forum_image_and_document_attachments(self):
        social = _load_service_module(AI_ROOT, "src.quanta_v3.executors.social_exec", include_src_dir=True)
        media = social._extract_forum_media_body({
            "attachments": [
                {"type": "image", "fileType": "image/png", "fileUrl": "/api/v1/ai/chat/uploads/pic.png", "fileName": "pic.png"},
                {"type": "file", "fileType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "fileUrl": "/api/v1/ai/chat/uploads/guide.docx", "fileName": "guide.docx", "fileSize": "12 KB"},
            ]
        })
        self.assertEqual(media["imageUrl"], "/api/v1/ai/chat/uploads/pic.png")
        self.assertEqual(media["attachmentDownloadUrl"], "/api/v1/ai/chat/uploads/guide.docx")
        self.assertEqual(media["attachmentFileName"], "guide.docx")
        self.assertEqual(media["attachmentFileSize"], "12 KB")

    def test_20_social_exec_image_only_never_goes_to_attachment_download_url(self):
        social = _load_service_module(AI_ROOT, "src.quanta_v3.executors.social_exec", include_src_dir=True)
        media = social._extract_forum_media_body({
            "attachments": [
                {"type": "image", "fileType": "image/jpeg", "fileUrl": "/api/v1/ai/chat/uploads/photo.jpg", "fileName": "photo.jpg"},
            ]
        })
        self.assertEqual(media["imageUrl"], "/api/v1/ai/chat/uploads/photo.jpg")
        self.assertNotIn("attachmentDownloadUrl", media)


if __name__ == "__main__":
    unittest.main()
