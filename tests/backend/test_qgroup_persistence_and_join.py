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


def _load_qgroups_module():
    prev_src_modules = {
        k: v for k, v in sys.modules.items() if k == "src" or k.startswith("src.")
    }
    for k in list(prev_src_modules.keys()):
        sys.modules.pop(k, None)

    for optional_mod in ("fitz", "pdfplumber", "pptx", "docx", "chromadb"):
        if optional_mod not in sys.modules:
            sys.modules[optional_mod] = types.ModuleType(optional_mod)

    sys.path.insert(0, str(DOC_SERVICE_ROOT))
    try:
        return importlib.import_module("src.routers.qgroups")
    finally:
        if sys.path and sys.path[0] == str(DOC_SERVICE_ROOT):
            sys.path.pop(0)
        for k in list(sys.modules.keys()):
            if k == "src" or k.startswith("src."):
                sys.modules.pop(k, None)
        sys.modules.update(prev_src_modules)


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
                    )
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
                    )
                )
            self.assertEqual(ctx404.exception.status_code, 404)

            # 5. Filtered GET returns full group & memberCount for joined user
            fetched = qgroups_mod.get_qgroups(email="sv3@uth.edu.vn")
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

        # 4. Giảng viên không phải chủ phòng sẽ bị lọc sgrp-* ở get_qgroups khi có X-User-Role=lecturer
        mixed_store = [corrupted_qg, study_grp]
        with mock.patch.object(qgroups_mod, "load_server_qgroups", side_effect=lambda: copy.deepcopy(mixed_store)):
            res_lec = qgroups_mod.get_qgroups(
                email="avanimechannel@gmail.com",
                request=_FakeRequest(headers={"x-user-role": "lecturer"}),
            )
            self.assertEqual([g["id"] for g in res_lec], ["qg-1794974234661"])


if __name__ == "__main__":
    unittest.main()
