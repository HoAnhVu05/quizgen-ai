import base64
import hashlib
import hmac
import importlib.util
import json
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
STUDENT_SRC = REPO_ROOT / "services" / "student-service" / "src"


def _has_pkg(mod_name: str) -> bool:
    try:
        return importlib.util.find_spec(mod_name) is not None
    except Exception:
        return False


def _make_jwt(payload: dict, secret: str) -> str:
    hdr = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode()).decode().rstrip("=")
    bdy = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")
    sig = base64.urlsafe_b64encode(
        hmac.new(secret.encode("utf-8"), f"{hdr}.{bdy}".encode("utf-8"), hashlib.sha256).digest()
    ).decode().rstrip("=")
    return f"{hdr}.{bdy}.{sig}"


@unittest.skipUnless(_has_pkg("fastapi") and _has_pkg("sqlalchemy") and _has_pkg("httpx"), "fastapi/sqlalchemy/httpx required")
class StudentSocialIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        db_file = Path(cls._tmp.name) / "student_social_test.db"
        cls._prev_db = os.environ.get("DATABASE_URL")
        cls._prev_sec = os.environ.get("INTERNAL_GATEWAY_SECRET")
        cls._prev_jwt = os.environ.get("SECRET_KEY")

        os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
        os.environ["INTERNAL_GATEWAY_SECRET"] = "test-gateway-secret-123"
        os.environ["SECRET_KEY"] = "test-jwt-secret-key"

        pkg = types.ModuleType("student_social_svc")
        pkg.__path__ = [str(STUDENT_SRC)]
        pkg.__package__ = "student_social_svc"
        sys.modules["student_social_svc"] = pkg

        import student_social_svc.database as student_db  # type: ignore
        import student_social_svc.main as student_main  # type: ignore
        from fastapi.testclient import TestClient

        cls.engine = student_db.engine
        cls.app = student_main.app
        cls.client = TestClient(cls.app)
        cls.secret = "test-jwt-secret-key"

        exp = int(time.time()) + 3600
        cls.lecturer_hdr = {
            "Authorization": "Bearer " + _make_jwt({"id": "lec-1", "email": "tan@uth.edu.vn", "role": "lecturer", "exp": exp}, cls.secret)
        }
        cls.sv1_hdr = {
            "Authorization": "Bearer " + _make_jwt({"id": "stu-1", "email": "sv1@uth.edu.vn", "role": "student", "exp": exp}, cls.secret)
        }
        cls.sv2_hdr = {
            "Authorization": "Bearer " + _make_jwt({"id": "stu-2", "email": "sv2@uth.edu.vn", "role": "student", "exp": exp}, cls.secret)
        }
        cls.stranger_hdr = {
            "Authorization": "Bearer " + _make_jwt({"id": "stu-3", "email": "stranger@uth.edu.vn", "role": "student", "exp": exp}, cls.secret)
        }

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            cls.client.close()
        except Exception:
            pass
        try:
            cls.engine.dispose()
        except Exception:
            pass
        for k in list(sys.modules.keys()):
            if k == "student_social_svc" or k.startswith("student_social_svc."):
                sys.modules.pop(k, None)
        if cls._prev_db is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = cls._prev_db
        if cls._prev_sec is None:
            os.environ.pop("INTERNAL_GATEWAY_SECRET", None)
        else:
            os.environ["INTERNAL_GATEWAY_SECRET"] = cls._prev_sec
        if cls._prev_jwt is None:
            os.environ.pop("SECRET_KEY", None)
        else:
            os.environ["SECRET_KEY"] = cls._prev_jwt
        cls._tmp.cleanup()

    def test_01_isolated_friend_requests_and_direct_messages(self) -> None:
        # Stranger cannot read DM before friendship or shared group
        r_denied = self.client.get("/student/social/dm/sv1@uth.edu.vn/messages", headers=self.stranger_hdr)
        self.assertEqual(r_denied.status_code, 403)

        # sv1 sends friend request to sv2
        r_req = self.client.post(
            "/student/social/friends/request",
            headers=self.sv1_hdr,
            json={
                "target_email": "sv2@uth.edu.vn",
                "target_name": "Sinh vien Hai",
                "sender_name": "Sinh vien Mot",
            },
        )
        self.assertEqual(r_req.status_code, 200)
        contact_id = r_req.json()["contactId"]

        # sv2 sees incoming request in overview
        ov2 = self.client.get("/student/social/overview", headers=self.sv2_hdr)
        self.assertEqual(ov2.status_code, 200)
        self.assertEqual(len(ov2.json()["friendRequests"]), 1)

        # sv2 accepts request
        acc = self.client.post(
            "/student/social/friends/respond",
            headers=self.sv2_hdr,
            json={"request_id": contact_id, "action": "accept"},
        )
        self.assertEqual(acc.status_code, 200)
        self.assertEqual(acc.json()["status"], "accepted")

        # sv1 sends DM message -> sv2 reads it and reacts + unread resets
        send_res = self.client.post(
            "/student/social/dm/sv2@uth.edu.vn/messages",
            headers=self.sv1_hdr,
            json={"text": "Chao ban cung lop!", "sender_name": "Sinh vien Mot"},
        )
        self.assertEqual(send_res.status_code, 200)
        msg_id = send_res.json()["message"]["id"]

        react_res = self.client.post(
            f"/student/social/dm/sv1@uth.edu.vn/messages/{msg_id}/react",
            headers=self.sv2_hdr,
            json={"emoji": "👍"},
        )
        self.assertEqual(react_res.status_code, 200)
        self.assertIn("sv2@uth.edu.vn", react_res.json()["reactions"]["👍"])

        msgs = self.client.get("/student/social/dm/sv1@uth.edu.vn/messages", headers=self.sv2_hdr)
        self.assertEqual(msgs.status_code, 200)
        self.assertEqual(len(msgs.json()["messages"]), 1)
        self.assertEqual(msgs.json()["messages"][0]["text"], "Chao ban cung lop!")

    def test_02_study_group_directory_and_message_edit_react(self) -> None:
        # Lecturer creates study group & sv1 joins
        g_res = self.client.post(
            "/student/groups",
            headers=self.lecturer_hdr,
            json={
                "lecturer_email": "tan@uth.edu.vn",
                "lecturer_name": "Nguyen Van Tan",
                "name": "Cau truc Du lieu",
                "subject": "CTDL",
            },
        )
        self.assertEqual(g_res.status_code, 200)
        grp = g_res.json()["group"]

        j_res = self.client.post(
            "/student/groups/join",
            headers=self.sv1_hdr,
            json={"join_code": grp["joinCode"], "student_email": "sv1@uth.edu.vn", "student_name": "Sinh vien Mot"},
        )
        self.assertEqual(j_res.status_code, 200)

        # Directory lists lecturer tan@uth.edu.vn for sv1
        d_res = self.client.get("/student/social/directory", headers=self.sv1_hdr)
        self.assertEqual(d_res.status_code, 200)
        peer_emails = [p["email"] for p in d_res.json()["peers"]]
        self.assertIn("tan@uth.edu.vn", peer_emails)

        # sv1 sends, edits, and reacts to message inside study group
        m_res = self.client.post(
            f"/student/groups/{grp['id']}/messages",
            headers=self.sv1_hdr,
            json={"text": "Thay oi cho em hoi cau 5", "sender_name": "Sinh vien Mot"},
        )
        self.assertEqual(m_res.status_code, 200)
        sg_msg_id = m_res.json()["message"]["id"]

        e_res = self.client.put(
            f"/student/groups/{grp['id']}/messages/{sg_msg_id}",
            headers=self.sv1_hdr,
            json={"text": "Thay oi cho em hoi cau 6"},
        )
        self.assertEqual(e_res.status_code, 200)
        self.assertTrue(e_res.json()["message"]["isEdited"])
        self.assertEqual(e_res.json()["message"]["text"], "Thay oi cho em hoi cau 6")

    def test_03_student_can_list_members_upload_audio_and_leave_group(self) -> None:
        g_res = self.client.post(
            "/student/groups",
            headers=self.lecturer_hdr,
            json={"lecturer_email": "tan@uth.edu.vn", "lecturer_name": "Nguyen Van Tan", "name": "Mang May Tinh", "subject": "MMT"},
        )
        self.assertEqual(g_res.status_code, 200)
        grp = g_res.json()["group"]

        j_res = self.client.post(
            "/student/groups/join",
            headers=self.sv1_hdr,
            json={"join_code": grp["joinCode"], "student_email": "sv1@uth.edu.vn", "student_name": "Sinh vien Mot"},
        )
        self.assertEqual(j_res.status_code, 200)

        # Student in group CAN list approved members + owner lecturer
        m_res = self.client.get(f"/student/groups/{grp['id']}/members", headers=self.sv1_hdr)
        self.assertEqual(m_res.status_code, 200)
        body = m_res.json()
        self.assertEqual(body["lecturer"]["email"], "tan@uth.edu.vn")
        self.assertTrue(any(m["studentEmail"] == "sv1@uth.edu.vn" for m in body["members"]))

        # Outsider stranger CANNOT view group members (403)
        m_denied = self.client.get(f"/student/groups/{grp['id']}/members", headers=self.stranger_hdr)
        self.assertEqual(m_denied.status_code, 403)

        # Voice/audio upload & fetch returns proper audio/wav content-type
        up = self.client.post(
            "/student/social/upload",
            headers=self.sv1_hdr,
            files={"file": ("voice_test.wav", b"RIFF0000WAVEfmt ", "audio/wav")},
        )
        self.assertEqual(up.status_code, 200)
        stored = up.json()["fileUrl"].split("/")[-1]
        dl = self.client.get(f"/student/social/uploads/{stored}")
        self.assertEqual(dl.status_code, 200)
        self.assertTrue(dl.headers["content-type"].startswith("audio/wav"))

        # Student can leave group cleanly
        lv = self.client.post(f"/student/groups/{grp['id']}/leave", headers=self.sv1_hdr)
        self.assertEqual(lv.status_code, 200)
        self.assertEqual(lv.json()["status"], "left")
