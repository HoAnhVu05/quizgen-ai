import asyncio
import copy
import importlib
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_SERVICE_ROOT = REPO_ROOT / "services" / "document-service"


def _load_doc_module(module_name: str = "src.routers.qgroups"):
    prev_src_modules = {
        k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")
    }
    for k in list(prev_src_modules.keys()):
        sys.modules.pop(k, None)

    injected_optional = []
    for optional_mod in ("fitz", "pdfplumber", "pptx", "docx", "chromadb"):
        if optional_mod not in sys.modules:
            sys.modules[optional_mod] = types.ModuleType(optional_mod)
            injected_optional.append(optional_mod)

    sys.path.insert(0, str(DOC_SERVICE_ROOT))
    try:
        return importlib.import_module(module_name)
    finally:
        if sys.path and sys.path[0] == str(DOC_SERVICE_ROOT):
            sys.path.pop(0)
        for k in list(sys.modules.keys()):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(prev_src_modules)
        for optional_mod in injected_optional:
            sys.modules.pop(optional_mod, None)


def _load_qgroups_module():
    return _load_doc_module("src.routers.qgroups")


class _FakeRequest:
    def __init__(self, body=None, headers=None):
        self._body = body or {}
        self.headers = headers or {}

    async def json(self):
        return self._body


class TestQGroupPersistenceAndMembership(unittest.TestCase):
    def test_post_qgroups_merges_non_destructively_and_join_updates_members(self):
        qgroups_mod = _load_qgroups_module()
        store = [
            {
                "id": "sgrp-test1",
                "code": "ABC123",
                "name": "Kênh Kiểm Tra",
                "ownerEmail": "gv@uth.edu.vn",
                "joinPolicy": "open",
                "members": ["gv@uth.edu.vn", "sv1@uth.edu.vn", "sv2@uth.edu.vn"],
                "memberCount": 3,
                "messages": [
                    {"id": "msg-1", "senderEmail": "gv@uth.edu.vn", "text": "Bài thi số 1"},
                    {"id": "msg-2", "senderEmail": "sv1@uth.edu.vn", "text": "Em đã nhận đề ạ"},
                ],
                "updatedAt": 1000,
            }
        ]
        invs = [
            {
                "id": "inv-1",
                "groupId": "sgrp-test1",
                "groupCode": "ABC123",
                "groupName": "Kênh Kiểm Tra",
                "inviterEmail": "gv@uth.edu.vn",
                "inviterName": "Giảng viên",
                "targetEmail": "sv3@uth.edu.vn",
                "status": "pending",
            }
        ]
        emitted_targets = []

        def _fake_load():
            return copy.deepcopy(store)

        def _fake_save(groups, **kwargs):
            store[:] = copy.deepcopy(groups)
            emitted_targets.append((kwargs.get("event_type"), kwargs.get("target_emails")))

        def _fake_load_inv():
            return copy.deepcopy(invs)

        def _fake_save_inv(next_invs, **kwargs):
            invs[:] = copy.deepcopy(next_invs)

        with (
            mock.patch.object(qgroups_mod, "load_server_qgroups", side_effect=_fake_load),
            mock.patch.object(qgroups_mod, "save_server_qgroups", side_effect=_fake_save),
            mock.patch.object(qgroups_mod, "load_server_invitations", side_effect=_fake_load_inv),
            mock.patch.object(qgroups_mod, "save_server_invitations", side_effect=_fake_save_inv),
            mock.patch.object(qgroups_mod, "get_system_avatar_map", return_value={}),
        ):
            # 1. Client B syncs stale snapshot with empty messages and fewer members -> MUST NOT wipe
            asyncio.run(
                qgroups_mod.save_qgroups_endpoint(
                    _FakeRequest(
                        {
                            "id": "sgrp-test1",
                            "code": "ABC123",
                            "name": "Kênh Kiểm Tra",
                            "ownerEmail": "gv@uth.edu.vn",
                            "members": ["sv2@uth.edu.vn"],
                            "messages": [],
                            "updatedAt": 2000,
                        }
                    ),
                    user_info={"id": "u-sv2", "email": "sv2@uth.edu.vn", "role": "student", "is_admin": False},
                )
            )
            self.assertEqual(len(store[0]["messages"]), 2)
            self.assertEqual(
                set(store[0]["members"]),
                {"gv@uth.edu.vn", "sv1@uth.edu.vn", "sv2@uth.edu.vn"},
            )

            # 2. Join by code adds sv4 cleanly & targets all members in realtime event
            join_res = asyncio.run(
                qgroups_mod.join_qgroup_by_code(
                    "ABC123",
                    _FakeRequest({"userEmail": "sv4@uth.edu.vn", "userName": "Sinh viên 4"}),
                    user_info={"id": "u-sv4", "email": "sv4@uth.edu.vn", "role": "student", "is_admin": False},
                )
            )
            self.assertEqual(join_res["status"], "joined")
            self.assertIn("sv4@uth.edu.vn", store[0]["members"])
            self.assertIn("sv4@uth.edu.vn", emitted_targets[-1][1])

            # 3. Accept invitation adds sv3 cleanly without dropping earlier messages/members
            inv_res = asyncio.run(
                qgroups_mod.respond_qgroup_invitation(
                    "inv-1",
                    _FakeRequest({"action": "accept", "userEmail": "sv3@uth.edu.vn", "userName": "Sinh viên 3"}),
                    user_info={"id": "u-sv3", "email": "sv3@uth.edu.vn", "role": "student", "is_admin": False},
                )
            )
            self.assertEqual(inv_res["status"], "success")
            self.assertIn("sv3@uth.edu.vn", store[0]["members"])
            self.assertGreaterEqual(len(store[0]["messages"]), 4)

            # 4. Posting message to missing group returns HTTP 404 (not silent HTTP 200 error)
            with self.assertRaises(qgroups_mod.HTTPException) as ctx404:
                asyncio.run(
                    qgroups_mod.add_qgroup_message(
                        "nonexistent-group-id",
                        _FakeRequest({"id": "msg-x", "senderEmail": "gv@uth.edu.vn", "text": "Hello"}),
                        user_info={"id": "u-gv", "email": "gv@uth.edu.vn", "role": "lecturer", "is_admin": False},
                    )
                )
            self.assertEqual(ctx404.exception.status_code, 404)

            # 5. Filtered GET returns full group & memberCount for joined user
            fetched = qgroups_mod.get_qgroups(
                email="sv3@uth.edu.vn",
                user_info={"id": "u-sv3", "email": "sv3@uth.edu.vn", "role": "student", "is_admin": False},
            )
            self.assertEqual(len(fetched), 1)
            self.assertEqual(fetched[0]["memberCount"], len(store[0]["members"]))
            self.assertIn("sv4@uth.edu.vn", fetched[0]["members"])

    def test_enforce_group_kind_invariants_and_lecturer_study_channel_filter(self):
        qgroups_mod = _load_qgroups_module()
        fn = qgroups_mod.enforce_group_kind_invariants

        # 1. Kênh học thuật (qg-*) bị corrupt thành isDirect=True phải được chữa lành hoàn toàn
        corrupted_qg = fn(
            {
                "id": "qg-1794974234661",
                "code": "QGRP-CS101",
                "name": "Nhóm Cơ sở Dữ liệu",
                "ownerEmail": "avanimechannel@gmail.com",
                "isDirect": True,
                "type": "direct",
                "directPartnerEmail": "nguyencuongpy2005@gmail.com",
                "directPartnerName": "Cường",
                "isUnfriended": True,
                "isStudyChannel": True,
                "members": ["avanimechannel@gmail.com", "nguyencuongpy2005@gmail.com"],
            }
        )
        self.assertFalse(corrupted_qg["isDirect"])
        self.assertNotIn("directPartnerEmail", corrupted_qg)
        self.assertNotIn("isUnfriended", corrupted_qg)
        self.assertNotIn("isStudyChannel", corrupted_qg)
        self.assertEqual(corrupted_qg["memberCount"], 2)

        # 2. Kênh học tập sinh viên (sgrp-*) luôn giữ isStudyChannel=True & isDirect=False
        study_grp = fn(
            {
                "id": "sgrp-a45efb7ba1",
                "code": "UW2EEJ",
                "ownerEmail": "tan@ut.edu.vn",
                "isDirect": True,
                "members": ["tan@ut.edu.vn", "sv1@ut.edu.vn"],
            }
        )
        self.assertFalse(study_grp["isDirect"])
        self.assertTrue(study_grp["isStudyChannel"])

        # 3. Chat 1-1 (dm-*) giữ isDirect=True và tối đa 2 thành viên
        dm_grp = fn(
            {
                "id": "dm-a-b",
                "ownerEmail": "a@ut.edu.vn",
                "directPartnerEmail": "b@ut.edu.vn",
                "members": ["a@ut.edu.vn", "b@ut.edu.vn", "intruder@ut.edu.vn"],
            }
        )
        self.assertTrue(dm_grp["isDirect"])
        self.assertEqual(sorted(dm_grp["members"]), ["a@ut.edu.vn", "b@ut.edu.vn"])

        # 4. Giảng viên không phải chủ phòng & không nằm trong members bị lọc sgrp-*; nhưng nếu ĐÃ nằm trong members thì vẫn thấy kênh
        study_grp_with_lec = {**study_grp, "members": ["tan@ut.edu.vn", "sv1@ut.edu.vn", "lec2@ut.edu.vn"]}
        mixed_store = [corrupted_qg, study_grp_with_lec]
        with mock.patch.object(qgroups_mod, "load_server_qgroups", side_effect=lambda: copy.deepcopy(mixed_store)):
            res_lec_outsider = qgroups_mod.get_qgroups(
                email="avanimechannel@gmail.com",
                request=_FakeRequest(headers={"x-user-role": "lecturer"}),
                user_info={"id": "u-av", "email": "avanimechannel@gmail.com", "role": "lecturer", "is_admin": False},
            )
            self.assertEqual([g["id"] for g in res_lec_outsider], ["qg-1794974234661"])
            res_lec_member = qgroups_mod.get_qgroups(
                email="lec2@ut.edu.vn",
                request=_FakeRequest(headers={"x-user-role": "lecturer"}),
                user_info={"id": "u-lec2", "email": "lec2@ut.edu.vn", "role": "lecturer", "is_admin": False},
            )
            self.assertEqual([g["id"] for g in res_lec_member], ["sgrp-a45efb7ba1"])

    def test_cleanup_helper_scrubs_dm_third_party_channel_notices_and_cross_room_dups(self):
        storage_mod = _load_doc_module("src.storage_helpers")
        helper = importlib.import_module("scripts.cleanup_mixed_qgroup_messages")

        sample_groups = [
            {
                "id": "dm-a-b",
                "isDirect": True,
                "ownerEmail": "a@ut.edu.vn",
                "directPartnerEmail": "b@ut.edu.vn",
                "members": ["a@ut.edu.vn", "b@ut.edu.vn", "c@ut.edu.vn"],
                "messages": [
                    {"id": "dm-ok-1", "senderEmail": "a@ut.edu.vn", "text": "Chào thầy B"},
                    {"id": "dm-ok-2", "senderEmail": "b@ut.edu.vn", "text": "Chào cô A"},
                    {"id": "dm-sys-ok", "isSystem": True, "senderEmail": "system", "text": "🎉 A và B đã trở thành bạn bè!"},
                    {"id": "dm-leak-3rd", "senderEmail": "c@ut.edu.vn", "text": "Tin nhắn nhóm của người thứ 3"},
                    {"id": "dm-leak-sys", "isSystem": True, "senderEmail": "system", "text": "🎉 A đã thêm C vào kênh #Báo đời."},
                    {"id": "dm-leak-req", "isSystem": True, "isJoinRequest": True, "senderEmail": "system", "text": "🔔 Yêu cầu xin gia nhập"},
                ],
            },
            {
                "id": "qg-nhom-a",
                "code": "QGRP-AAA",
                "name": "Nhóm A",
                "ownerEmail": "a@ut.edu.vn",
                "members": ["a@ut.edu.vn", "c@ut.edu.vn"],
                "messages": [
                    {"id": "dup-1", "senderEmail": "c@ut.edu.vn", "text": "Thảo luận đề thi", "replyTo": {"id": "base-a", "text": "Gốc"}},
                    {"id": "base-a", "senderEmail": "a@ut.edu.vn", "text": "Gốc"},
                    {"id": "ex-member-solo", "senderEmail": "former@ut.edu.vn", "text": "Tin cũ trước khi rời nhóm"},
                    {"id": "leak-friend", "isSystem": True, "senderEmail": "system", "text": "🎉 A và B đã trở thành bạn bè!"},
                ],
            },
            {
                "id": "qg-nhom-b",
                "code": "QGRP-BBB",
                "name": "Nhóm B",
                "ownerEmail": "b@ut.edu.vn",
                "members": ["b@ut.edu.vn", "d@ut.edu.vn"],
                "messages": [
                    {"id": "dup-1", "senderEmail": "c@ut.edu.vn", "text": "Thảo luận đề thi", "replyTo": {"id": "base-a", "text": "Gốc"}},
                    {"id": "msg-b-ok", "senderEmail": "d@ut.edu.vn", "text": "Tin thật của Nhóm B"},
                ],
            },
        ]

        cleaned = storage_mod.deduplicate_qgroups(copy.deepcopy(sample_groups))
        by_id = {g["id"]: g for g in cleaned}

        self.assertEqual(
            [m["id"] for m in by_id["dm-a-b"]["messages"]],
            ["dm-ok-1", "dm-ok-2", "dm-sys-ok"],
        )
        self.assertEqual(
            [m["id"] for m in by_id["qg-nhom-a"]["messages"]],
            ["dup-1", "base-a", "ex-member-solo"],
        )
        self.assertEqual(
            [m["id"] for m in by_id["qg-nhom-b"]["messages"]],
            ["msg-b-ok"],
        )

        # CLI run_cleanup --dry-run / --apply trên file JSON tạm
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            json_path = tmp_path / "qgroups.json"
            json_path.write_text(json.dumps(sample_groups, ensure_ascii=False), encoding="utf-8")

            _, audit_dry, backup_dry = helper.run_cleanup(apply_changes=False, json_file=json_path)
            self.assertIsNone(backup_dry)
            self.assertGreaterEqual(len(audit_dry), 4)
            # Dry-run không làm thay đổi file
            self.assertEqual(len(json.loads(json_path.read_text(encoding="utf-8"))[0]["messages"]), 6)

            _, audit_apply, backup_apply = helper.run_cleanup(apply_changes=True, json_file=json_path, backup_dir=tmp_path)
            self.assertIsNotNone(backup_apply)
            self.assertTrue(backup_apply.exists())
            saved = {g["id"]: g for g in json.loads(json_path.read_text(encoding="utf-8"))}
            self.assertEqual([m["id"] for m in saved["dm-a-b"]["messages"]], ["dm-ok-1", "dm-ok-2", "dm-sys-ok"])
            self.assertEqual([m["id"] for m in saved["qg-nhom-b"]["messages"]], ["msg-b-ok"])

    def test_post_qgroups_rejects_client_messages_and_add_message_enforces_exact_id_and_membership(self):
        qgroups_mod = _load_qgroups_module()
        store = [
            {
                "id": "qg-room-1",
                "code": "CODE-SHARED",
                "name": "Nhóm 1",
                "ownerEmail": "a@uth.edu.vn",
                "members": ["a@uth.edu.vn", "b@uth.edu.vn"],
                "messages": [
                    {"id": "srv-1", "groupId": "qg-room-1", "senderEmail": "a@uth.edu.vn", "text": "Tin gốc server"}
                ],
                "updatedAt": 1000,
            },
            {
                "id": "dm-a-b",
                "code": "DM-AB",
                "name": "Chat 1-1",
                "isDirect": True,
                "ownerEmail": "a@uth.edu.vn",
                "directPartnerEmail": "b@uth.edu.vn",
                "members": ["a@uth.edu.vn", "b@uth.edu.vn"],
                "messages": [],
                "updatedAt": 1000,
            },
        ]

        def _fake_load():
            return copy.deepcopy(store)

        def _fake_save(groups, **kwargs):
            store[:] = copy.deepcopy(groups)

        with (
            mock.patch.object(qgroups_mod, "load_server_qgroups", side_effect=_fake_load),
            mock.patch.object(qgroups_mod, "save_server_qgroups", side_effect=_fake_save),
            mock.patch.object(qgroups_mod, "get_system_avatar_map", return_value={}),
        ):
            # 1. Client sync POST /documents/qgroups mang messages[] lạ/cũ trên phòng đã tồn tại -> BẮT BUỘC bỏ qua messages[]
            asyncio.run(
                qgroups_mod.save_qgroups_endpoint(
                    _FakeRequest(
                        {
                            "groups": [
                                {
                                    "id": "qg-room-1",
                                    "code": "CODE-SHARED",
                                    "name": "Nhóm 1 cập nhật",
                                    "ownerEmail": "a@uth.edu.vn",
                                    "members": ["a@uth.edu.vn", "b@uth.edu.vn"],
                                    "pinnedBy": ["b@uth.edu.vn"],
                                    "messages": [
                                        {"id": "rogue-leak", "senderEmail": "c@uth.edu.vn", "text": "Tin trộn từ cache"}
                                    ],
                                    "updatedAt": 2000,
                                }
                            ]
                        }
                    ),
                    user_info={"id": "u-a", "email": "a@uth.edu.vn", "role": "lecturer", "is_admin": False},
                )
            )
            self.assertEqual([m["id"] for m in store[0]["messages"]], ["srv-1"])
            self.assertEqual(store[0]["pinnedBy"], ["b@uth.edu.vn"])

            # 2. add_qgroup_message KHÔNG được fallback sang code (tránh đụng nhầm phòng khác)
            with self.assertRaises(qgroups_mod.HTTPException) as code_ctx:
                asyncio.run(
                    qgroups_mod.add_qgroup_message(
                        "CODE-SHARED",
                        _FakeRequest({"id": "m-code", "senderEmail": "a@uth.edu.vn", "text": "Gửi qua code"}),
                        user_info={"id": "u-a", "email": "a@uth.edu.vn", "role": "lecturer", "is_admin": False},
                    )
                )
            self.assertEqual(code_ctx.exception.status_code, 404)

            # 3. Cấm người thứ 3 gửi vào phòng DM 1-1
            with self.assertRaises(qgroups_mod.HTTPException) as dm_ctx:
                asyncio.run(
                    qgroups_mod.add_qgroup_message(
                        "dm-a-b",
                        _FakeRequest({"id": "m-3rd", "senderEmail": "outsider@uth.edu.vn", "text": "Xen ngang 1-1"}),
                        user_info={"id": "u-out", "email": "outsider@uth.edu.vn", "role": "lecturer", "is_admin": False},
                    )
                )
            self.assertEqual(dm_ctx.exception.status_code, 403)

            # 4. Cấm người không phải thành viên tự ý gửi (và tự ghi tên vào members) của Nhóm
            with self.assertRaises(qgroups_mod.HTTPException) as grp_ctx:
                asyncio.run(
                    qgroups_mod.add_qgroup_message(
                        "qg-room-1",
                        _FakeRequest({"id": "m-out", "senderEmail": "outsider@uth.edu.vn", "text": "Xen ngang nhóm"}),
                        user_info={"id": "u-out", "email": "outsider@uth.edu.vn", "role": "lecturer", "is_admin": False},
                    )
                )
            self.assertEqual(grp_ctx.exception.status_code, 403)
            self.assertNotIn("outsider@uth.edu.vn", store[0]["members"])

            # 5. Tin nhắn hợp lệ được gắn cứng groupId chuẩn của phòng
            ok_res = asyncio.run(
                qgroups_mod.add_qgroup_message(
                    "dm-a-b",
                    _FakeRequest({"id": "m-dm-ok", "senderEmail": "b@uth.edu.vn", "text": "Chào A"}),
                    user_info={"id": "u-b", "email": "b@uth.edu.vn", "role": "lecturer", "is_admin": False},
                )
            )
            self.assertEqual(ok_res["message"]["groupId"], "dm-a-b")
            self.assertEqual(store[1]["messages"][0]["groupId"], "dm-a-b")


if __name__ == "__main__":
    unittest.main()
