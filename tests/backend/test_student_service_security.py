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
class StudentServiceSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        db_file = Path(cls._tmp.name) / "student_test.db"
        cls._prev_db = os.environ.get("DATABASE_URL")
        cls._prev_sec = os.environ.get("INTERNAL_GATEWAY_SECRET")
        cls._prev_jwt = os.environ.get("SECRET_KEY")

        os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
        os.environ["INTERNAL_GATEWAY_SECRET"] = "test-gateway-secret-123"
        os.environ["SECRET_KEY"] = "test-jwt-secret-key"

        pkg = types.ModuleType("student_svc")
        pkg.__path__ = [str(STUDENT_SRC)]
        pkg.__package__ = "student_svc"
        sys.modules["student_svc"] = pkg

        import student_svc.database as student_db  # type: ignore
        import student_svc.main as student_main  # type: ignore
        from fastapi.testclient import TestClient

        cls.engine = student_db.engine
        cls.app = student_main.app
        cls.client = TestClient(cls.app)
        cls.secret = "test-jwt-secret-key"

        exp = int(time.time()) + 3600
        cls.lecturer_hdr = {
            "Authorization": "Bearer " + _make_jwt({"id": "lec-1", "email": "gv@uth.edu.vn", "role": "lecturer", "exp": exp}, cls.secret)
        }
        cls.student_hdr = {
            "Authorization": "Bearer " + _make_jwt({"id": "stu-1", "email": "sv1@uth.edu.vn", "role": "student", "exp": exp}, cls.secret)
        }
        cls.student2_hdr = {
            "Authorization": "Bearer " + _make_jwt({"id": "stu-2", "email": "sv2@uth.edu.vn", "role": "student", "exp": exp}, cls.secret)
        }
        cls.admin_hdr = {
            "Authorization": "Bearer " + _make_jwt({"id": "adm-1", "email": "admin@uth.edu.vn", "role": "admin", "exp": exp}, cls.secret)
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
            if k == "student_svc" or k.startswith("student_svc."):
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

    def test_anonymous_and_empty_gateway_secret_rejected_401(self) -> None:
        # Anonymous direct call -> 401
        r1 = self.client.get("/student/groups/admin/overview")
        self.assertEqual(r1.status_code, 401)

        # Gateway secret WITHOUT authenticated user claim must STILL be rejected (401)!
        r2 = self.client.get(
            "/student/groups/admin/overview",
            headers={"X-Internal-Gateway-Secret": "test-gateway-secret-123"},
        )
        self.assertEqual(r2.status_code, 401)

        r3 = self.client.post(
            "/student/ai/chat",
            json={"student_email": "sv1@uth.edu.vn", "message": "giải bài"},
            headers={"X-Internal-Gateway-Secret": "test-gateway-secret-123"},
        )
        self.assertEqual(r3.status_code, 401)

    def test_rbac_ownership_and_anti_spoiler_review_guard(self) -> None:
        # 1. Student cannot create a study group or read admin overview
        r_stu_create = self.client.post(
            "/student/groups",
            json={"lecturer_id": "stu-1", "lecturer_email": "sv1@uth.edu.vn", "name": "Fake"},
            headers=self.student_hdr,
        )
        self.assertEqual(r_stu_create.status_code, 403)
        self.assertEqual(self.client.get("/student/groups/admin/overview", headers=self.student_hdr).status_code, 403)

        # 2. Lecturer creates group & hidden-solution assignment
        rg = self.client.post(
            "/student/groups",
            json={"lecturer_id": "lec-1", "lecturer_email": "gv@uth.edu.vn", "name": "K12 Toán", "join_policy": "auto"},
            headers=self.lecturer_hdr,
        )
        self.assertEqual(rg.status_code, 200)
        grp = rg.json()["group"]

        ra = self.client.post(
            "/student/assignments",
            json={
                "group_id": grp["id"],
                "lecturer_email": "gv@uth.edu.vn",
                "title": "Kiểm tra ẩn đáp án",
                "mode": "practice",
                "result_policy": "score_only",
                "questions": [{"id": "q1", "question": "1+1=?", "options": ["1", "2"], "correctAnswer": "2"}],
            },
            headers=self.lecturer_hdr,
        )
        self.assertEqual(ra.status_code, 200)
        asg_id = ra.json()["assignments"][0]["id"]

        # 3. Student joins, starts, and submits
        self.assertEqual(
            self.client.post(
                "/student/groups/join",
                json={"join_code": grp["joinCode"], "student_id": "stu-1", "student_email": "sv1@uth.edu.vn"},
                headers=self.student_hdr,
            ).status_code,
            200,
        )
        rs = self.client.post(
            f"/student/assignments/{asg_id}/start",
            json={"student_id": "stu-1", "student_email": "sv1@uth.edu.vn"},
            headers=self.student_hdr,
        )
        self.assertEqual(rs.status_code, 200)
        att_id = rs.json()["attempt"]["id"]

        self.assertEqual(
            self.client.post(
                f"/student/attempts/{att_id}/submit",
                json={"answers": {"q1": "2"}},
                headers=self.student_hdr,
            ).status_code,
            200,
        )

        # 4. Student spoofing ?viewer_role=lecturer MUST STILL NOT see hidden solutions
        rev = self.client.get(
            f"/student/attempts/{att_id}/review?viewer_role=lecturer",
            headers=self.student_hdr,
        )
        self.assertEqual(rev.status_code, 200)
        self.assertFalse(rev.json()["review"]["canViewSolutions"])
        self.assertEqual(rev.json()["review"]["items"], [])

        # 5. Another student cannot read sv1's attempt review or AI history (IDOR -> 403)
        self.assertEqual(
            self.client.get(f"/student/attempts/{att_id}/review", headers=self.student2_hdr).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/student/ai/history?student_email=sv1@uth.edu.vn", headers=self.student2_hdr).status_code,
            403,
        )

        # 6. Lecturer/HoD cannot enroll as student (403) or start exam attempt (403); student cannot read peer attempts via IDOR (403)
        r_lec_join = self.client.post(
            "/student/groups/join",
            json={"join_code": grp["joinCode"], "student_id": "lec-1", "student_email": "gv@uth.edu.vn"},
            headers=self.lecturer_hdr,
        )
        self.assertEqual(r_lec_join.status_code, 403)

        r_lec_start = self.client.post(
            f"/student/assignments/{asg_id}/start",
            json={"student_id": "lec-1", "student_email": "gv@uth.edu.vn"},
            headers=self.lecturer_hdr,
        )
        self.assertEqual(r_lec_start.status_code, 403)

        self.assertEqual(
            self.client.post(
                "/student/groups/join",
                json={"join_code": grp["joinCode"], "student_id": "stu-2", "student_email": "sv2@uth.edu.vn"},
                headers=self.student2_hdr,
            ).status_code,
            200,
        )
        r_idor_asg = self.client.get(
            f"/student/assignments/group/{grp['id']}?student_email=sv1@uth.edu.vn",
            headers=self.student2_hdr,
        )
        self.assertEqual(r_idor_asg.status_code, 403)

        # Student viewing own assignments gets only own attempts (no cross-student leakage)
        r_sv2_own = self.client.get(
            f"/student/assignments/group/{grp['id']}",
            headers=self.student2_hdr,
        )
        self.assertEqual(r_sv2_own.status_code, 200)
        self.assertEqual(r_sv2_own.json()["assignments"][0]["myAttempts"], [])

        # 7. Admin internal service call & admin overview allowed
        r_int = self.client.get(
            "/student/groups/admin/overview",
            headers={"X-Internal-Gateway-Secret": "test-gateway-secret-123", "X-Service-Caller": "admin-service"},
        )
        self.assertEqual(r_int.status_code, 200)
        self.assertGreaterEqual(len(r_int.json()["groups"]), 1)

    def test_exam_service_rejects_student_role(self) -> None:
        exam_src = REPO_ROOT / "services" / "exam-service" / "src"
        tmp_exam = tempfile.TemporaryDirectory()
        prev_env = os.environ.get("DATABASE_URL")
        injected_stubs = []

        def _stub_mod(name: str, attrs: dict, is_pkg: bool = False) -> types.ModuleType:
            mod = types.ModuleType(name)
            if is_pkg:
                mod.__path__ = []
            for k, v in attrs.items():
                setattr(mod, k, v)
            sys.modules[name] = mod
            injected_stubs.append(name)
            return mod

        eclient = exam_db = None
        try:
            # CI (SonarQube) installs sqlalchemy/fastapi/httpx without PDF/DOCX/PIL exporter deps
            if not _has_pkg("PIL"):
                img_mod = _stub_mod("PIL.Image", {"Image": object})
                _stub_mod("PIL", {"Image": img_mod}, is_pkg=True)
            if not _has_pkg("fpdf"):
                _stub_mod("fpdf", {"FPDF": type("FPDF", (), {})})
            if not _has_pkg("docx"):
                shared_mod = _stub_mod("docx.shared", {"Inches": lambda x: x, "Pt": lambda x: x, "RGBColor": lambda *a: a})
                enum_text = _stub_mod("docx.enum.text", {
                    "WD_ALIGN_PARAGRAPH": types.SimpleNamespace(CENTER=1, LEFT=0, RIGHT=2),
                    "WD_TAB_ALIGNMENT": types.SimpleNamespace(LEFT=0, CENTER=1, RIGHT=2),
                    "WD_TAB_LEADER": types.SimpleNamespace(SPACES=0, DOTS=1, DASHES=2, LINES=3),
                })
                enum_tbl = _stub_mod("docx.enum.table", {"WD_TABLE_ALIGNMENT": types.SimpleNamespace(CENTER=1, LEFT=0, RIGHT=2)})
                enum_mod = _stub_mod("docx.enum", {"text": enum_text, "table": enum_tbl}, is_pkg=True)
                oxml_ns = _stub_mod("docx.oxml.ns", {"qn": lambda x: x, "nsdecls": lambda *a: ""})
                oxml_mod = _stub_mod("docx.oxml", {"OxmlElement": lambda *a, **k: None, "parse_xml": lambda *a, **k: None, "ns": oxml_ns}, is_pkg=True)
                _stub_mod("docx", {"Document": lambda *a, **k: None, "shared": shared_mod, "enum": enum_mod, "oxml": oxml_mod}, is_pkg=True)

            db_file = Path(tmp_exam.name) / "exam_role_test.db"
            os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
            epkg = types.ModuleType("exam_svc_test")
            epkg.__path__ = [str(exam_src)]
            epkg.__package__ = "exam_svc_test"
            sys.modules["exam_svc_test"] = epkg
            import exam_svc_test.database as exam_db  # type: ignore
            import exam_svc_test.main as exam_main  # type: ignore
            from fastapi.testclient import TestClient

            eclient = TestClient(exam_main.app)
            self.assertEqual(eclient.get("/exams", headers=self.student_hdr).status_code, 403)
            self.assertEqual(eclient.get("/questions", headers=self.student_hdr).status_code, 403)
            self.assertEqual(eclient.get("/exams/workspace/sync", headers=self.student_hdr).status_code, 403)
            self.assertEqual(eclient.get("/exams/ex-1", headers=self.student_hdr).status_code, 403)
            self.assertEqual(eclient.get("/exams/ex-1/download", headers=self.student_hdr).status_code, 403)
            self.assertEqual(eclient.delete("/exams/ex-1", headers=self.student_hdr).status_code, 403)
            self.assertEqual(eclient.get("/exams", headers=self.lecturer_hdr).status_code, 200)
        finally:
            if eclient is not None: eclient.close()
            if exam_db is not None: exam_db.engine.dispose()
            for k in list(sys.modules.keys()):
                if k == "exam_svc_test" or k.startswith("exam_svc_test."):
                    sys.modules.pop(k, None)
            for mod_name in injected_stubs:
                sys.modules.pop(mod_name, None)
            if prev_env is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = prev_env
            tmp_exam.cleanup()

    def test_co_lecturer_join_parity_and_isolated_study_group_chat(self) -> None:
        exp = int(time.time()) + 3600
        lec2_hdr = {
            "Authorization": "Bearer " + _make_jwt(
                {"id": "lec-2", "email": "gvb@uth.edu.vn", "role": "lecturer", "exp": exp},
                self.secret,
            )
        }
        outsider_stu_hdr = {
            "Authorization": "Bearer " + _make_jwt(
                {"id": "stu-out", "email": "outsider@uth.edu.vn", "role": "student", "exp": exp},
                self.secret,
            )
        }

        # 1. GV A tạo lớp học tập
        rg = self.client.post(
            "/student/groups",
            json={"lecturer_id": "lec-1", "lecturer_email": "gv@uth.edu.vn", "name": "Mạng Máy Tính K24", "join_policy": "auto"},
            headers=self.lecturer_hdr,
        )
        self.assertEqual(rg.status_code, 200)
        grp = rg.json()["group"]

        # 2. GV B xin tham gia qua join-as-lecturer -> chờ chủ lớp duyệt (pending, chống tự leo thang co_lecturer)
        rj = self.client.post(
            "/student/groups/join-as-lecturer",
            json={"join_code": grp["joinCode"], "lecturer_id": "lec-2", "lecturer_email": "gvb@uth.edu.vn", "lecturer_name": "GV B"},
            headers=lec2_hdr,
        )
        self.assertEqual(rj.status_code, 200)
        self.assertEqual(rj.json()["memberRole"], "co_lecturer")
        self.assertEqual(rj.json()["memberStatus"], "pending")

        # Chưa được chủ lớp duyệt thì GV B chưa thể giao bài
        ra_denied = self.client.post(
            "/student/assignments",
            json={
                "group_id": grp["id"],
                "lecturer_email": "gvb@uth.edu.vn",
                "title": "Bài tập chưa được duyệt",
                "mode": "practice",
                "questions": [{"id": "q1", "question": "2+2=?", "options": ["3", "4"], "correctAnswer": "4"}],
            },
            headers=lec2_hdr,
        )
        self.assertEqual(ra_denied.status_code, 403)

        # Chủ lớp GV A duyệt mời đồng giảng -> GV B có quyền xuất hiện trong /lecturer, KHÔNG vào /my student
        rinv = self.client.post(
            f"/student/groups/{grp['id']}/invite-lecturer",
            json={"lecturer_email": "gvb@uth.edu.vn", "lecturer_name": "GV B"},
            headers=self.lecturer_hdr,
        )
        self.assertEqual(rinv.status_code, 200)

        r_lec2_list = self.client.get("/student/groups/lecturer?lecturer_email=gvb@uth.edu.vn", headers=lec2_hdr)
        self.assertEqual(r_lec2_list.status_code, 200)
        matched = [g for g in r_lec2_list.json()["groups"] if g["id"] == grp["id"]]
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]["myMemberRole"], "co_lecturer")

        r_lec2_as_stu = self.client.get("/student/groups/my?student_email=gvb@uth.edu.vn", headers=lec2_hdr)
        self.assertEqual(r_lec2_as_stu.status_code, 200)
        self.assertFalse(any(g["id"] == grp["id"] for g in r_lec2_as_stu.json()["groups"]))

        # 3. GV B có quyền giao bài và chat bình thường, nhưng KHÔNG thể xóa nhóm gốc của GV A (403)
        ra = self.client.post(
            "/student/assignments",
            json={
                "group_id": grp["id"],
                "lecturer_email": "gvb@uth.edu.vn",
                "title": "Bài tập GV B giao",
                "mode": "practice",
                "questions": [{"id": "q1", "question": "2+2=?", "options": ["3", "4"], "correctAnswer": "4"}],
            },
            headers=lec2_hdr,
        )
        self.assertEqual(ra.status_code, 200)
        self.assertEqual(self.client.delete(f"/student/groups/{grp['id']}", headers=lec2_hdr).status_code, 403)

        # 4. Thảo luận lớp nằm gọn trong student-service (/student/groups/{id}/messages); người ngoài bị chặn 403
        self.assertEqual(self.client.get(f"/student/groups/{grp['id']}/messages", headers=outsider_stu_hdr).status_code, 403)
        rm = self.client.post(
            f"/student/groups/{grp['id']}/messages",
            json={"text": "Chào các em, tuần này làm bài kiểm tra nhé.", "sender_name": "GV B"},
            headers=lec2_hdr,
        )
        self.assertEqual(rm.status_code, 200)
        self.assertEqual(rm.json()["message"]["senderRole"], "co_lecturer")

        msgs = self.client.get(f"/student/groups/{grp['id']}/messages", headers=lec2_hdr)
        self.assertEqual(msgs.status_code, 200)
        self.assertGreaterEqual(len(msgs.json()["messages"]), 2)
