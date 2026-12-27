# -*- coding: utf-8 -*-
"""
Đợt C1 — Bộ test kiểm định bảo mật & toàn vẹn dữ liệu thực tế (>= 20 test cases):
1. Auth: Lockout 5 lần / 60s HTTP 429 + Retry-After (chống F5); đổi mật khẩu & thu hồi token cũ; Quanta mở tab bảo mật an toàn.
2. Payment/PayOS: Khóa RBAC/IDOR, xóa hardcode PayOS keys, chuẩn UTC, voucher atomic + chống dùng trùng, cộng dồn ngày nâng cấp,
   gói hết hạn trả quota FREE, PayOS webhook v2 idempotency.
3. Student/SEB: review_json bền vững, /review chặn 403 khi in_progress, /submit idempotent, join-as-lecturer pending, out_count tăng đều,
   /announcements chặn người ngoài 403.
4. Support/Admin/Document: Chặn usr-guest-001 (401), IDOR attachment (403), /admin/metrics (403), SLA PRO_YEAR, chuyển trạng thái WAITING_USER/IN_PROGRESS,
   admin-service chặn non-admin JWT cả khi ENVIRONMENT=development, document-service chặn xóa sách & email file riêng tư.
5. Observatory v3.4 & Piggyback AI Judge: chặn promote trace FAIL, revoked_set chặn truy xuất, JSONL merge bảo toàn trường,
   strip [[PREV_EVAL]], hạ PASS->SUSPECT khi satisfied=false + revoke episode, KHÔNG lật FAIL->PASS khi satisfied=true.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import types
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

try:
    from jose import jwt
except ImportError:
    import jwt

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVICES_DIR = REPO_ROOT / "services"
AI_SERVICE_DIR = SERVICES_DIR / "ai-service"
SHARED_DIR = REPO_ROOT / "shared"
TEST_SECRET = "quizgen-c1-test-secret-2026"

for _p in (str(REPO_ROOT), str(SHARED_DIR), str(AI_SERVICE_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _load_pkg(pkg_name: str, service_dir: Path, submod: str = "main"):
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(service_dir / "src")]
    pkg.__package__ = pkg_name
    sys.modules[pkg_name] = pkg
    return importlib.import_module(f"{pkg_name}.{submod}")


def _cleanup_pkg(pkg_name: str) -> None:
    db_mod = sys.modules.get(f"{pkg_name}.database")
    if db_mod is not None and hasattr(db_mod, "engine"):
        try:
            db_mod.engine.dispose()
        except Exception:
            pass
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)


def _jwt_tok(uid: str, email: str, role: str, secret: str = TEST_SECRET, sid: str = "sid-1") -> str:
    now = int(datetime.now(timezone.utc).timestamp())
    return jwt.encode(
        {"sub": email, "email": email, "id": uid, "account_id": uid, "role": role, "sid": sid, "iat": now, "exp": now + 3600},
        secret,
        algorithm="HS256",
    )


class _EnvGuard:
    def __init__(self, updates: dict):
        self.updates = updates
        self.prev = {}

    def __enter__(self):
        for k, v in self.updates.items():
            self.prev[k] = os.environ.get(k)
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        return self

    def __exit__(self, *_args):
        for k, v in self.prev.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


class TestDotC1Auth(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="c1_auth_"))
        self.pkg = "c1_auth_svc"
        self.env = _EnvGuard({
            "DATABASE_URL": f"sqlite:///{(self.tmp / 'auth.db').as_posix()}",
            "SECRET_KEY": TEST_SECRET,
            "REDIS_HOST": "127.0.0.1",
            "REDIS_PORT": "16399",
            "ENVIRONMENT": "testing",
        })
        self.env.__enter__()
        self.main = _load_pkg(self.pkg, SERVICES_DIR / "auth-service", "main")
        # Cô lập in-memory cache (tránh MagicMock redis rò rỉ từ module khác khi chạy unittest discover)
        self.main.cache.is_connected = False
        self.main.cache.client = None
        self.main.cache._memory_store.clear()
        self.db_mod = sys.modules[f"{self.pkg}.database"]
        self.models = sys.modules[f"{self.pkg}.models"]
        self.db_mod.Base.metadata.create_all(bind=self.db_mod.engine)
        self.client = TestClient(self.main.app)
        with self.db_mod.SessionLocal() as db:
            db.add(self.models.UserDB(
                id="usr-c1-1",
                email="lec1@uth.edu.vn",
                full_name="GV C1",
                password_hash=self.main.hash_password("OldPass@123"),
                role="lecturer",
                auth_provider="local",
                is_active=True,
                status="active",
                verification_status="approved",
            ))
            db.commit()

    def tearDown(self):
        self.client.close()
        _cleanup_pkg(self.pkg)
        self.env.__exit__(None, None, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_01_login_lockout_5_fails_returns_429_and_survives_new_client(self):
        self.main.cache.clear_login_failures("lec1@uth.edu.vn")
        for i in range(4):
            r = self.client.post("/login", data={"username": "lec1@uth.edu.vn", "password": f"Wrong{i}!"})
            self.assertEqual(r.status_code, 401)
            self.assertEqual(r.headers.get("X-Login-Remaining-Attempts"), str(4 - i))
        r5 = self.client.post("/login", data={"username": "lec1@uth.edu.vn", "password": "WrongFinal!"})
        self.assertEqual(r5.status_code, 429)
        self.assertGreater(int(r5.headers.get("Retry-After", "0")), 0)
        self.assertEqual(r5.json()["detail"]["code"], "LOGIN_TEMP_LOCKED")

        # Giả lập F5 / client mới gửi đúng mật khẩu khi đang bị khóa vẫn bị 429
        c2 = TestClient(self.main.app)
        try:
            r_locked = c2.post("/login", data={"username": "lec1@uth.edu.vn", "password": "OldPass@123"})
            self.assertEqual(r_locked.status_code, 429)
        finally:
            c2.close()

    def test_02_login_success_clears_lockout_counter(self):
        self.main.cache.clear_login_failures("lec1@uth.edu.vn")
        for _ in range(3):
            self.assertEqual(
                self.client.post("/login", data={"username": "lec1@uth.edu.vn", "password": "Bad"}).status_code, 401
            )
        r_ok = self.client.post("/login", data={"username": "lec1@uth.edu.vn", "password": "OldPass@123"})
        self.assertEqual(r_ok.status_code, 200)
        self.assertEqual(self.main.cache.get_login_lock_ttl("lec1@uth.edu.vn"), 0)
        # Sau khi đăng nhập đúng thì đếm lại từ đầu -> sai 1 lần còn 4 lượt
        r_fail = self.client.post("/login", data={"username": "lec1@uth.edu.vn", "password": "Bad"})
        self.assertEqual(r_fail.status_code, 401)
        self.assertEqual(r_fail.headers.get("X-Login-Remaining-Attempts"), "4")

    def test_03_change_password_validation_and_revokes_other_sessions(self):
        self.main.cache.clear_login_failures("lec1@uth.edu.vn")
        login1 = self.client.post("/login", data={"username": "lec1@uth.edu.vn", "password": "OldPass@123"}).json()
        login2 = self.client.post("/login", data={"username": "lec1@uth.edu.vn", "password": "OldPass@123"}).json()
        hdr1 = {"Authorization": f"Bearer {login1['access_token']}"}

        # Sai mật khẩu cũ -> 400
        self.assertEqual(
            self.client.post("/auth/change-password", json={
                "current_password": "Wrong@123", "new_password": "NewStrong@123", "confirm_password": "NewStrong@123"
            }, headers=hdr1).status_code, 400
        )
        # Mật khẩu yếu -> 400
        self.assertEqual(
            self.client.post("/auth/change-password", json={
                "current_password": "OldPass@123", "new_password": "weak", "confirm_password": "weak"
            }, headers=hdr1).status_code, 400
        )
        # Đổi thành công -> 200 + thu hồi phiên khác
        r_ok = self.client.post("/auth/change-password", json={
            "current_password": "OldPass@123", "new_password": "NewStrong@123", "confirm_password": "NewStrong@123"
        }, headers=hdr1)
        self.assertEqual(r_ok.status_code, 200, r_ok.text)
        self.assertGreaterEqual(r_ok.json()["revoked_sessions"], 1)

        # MK cũ fail, MK mới OK
        self.assertEqual(
            self.client.post("/login", data={"username": "lec1@uth.edu.vn", "password": "OldPass@123"}).status_code, 401
        )
        self.assertEqual(
            self.client.post("/login", data={"username": "lec1@uth.edu.vn", "password": "NewStrong@123"}).status_code, 200
        )
        # Kiểm tra refresh token của phiên cũ (login2) đã bị revoke trong DB
        import hashlib
        h2 = hashlib.sha256(login2["refresh_token"].encode()).hexdigest()
        with self.db_mod.SessionLocal() as db:
            tok2 = db.query(self.models.UserTokenDB).filter_by(token_hash=h2).first()
            self.assertIsNotNone(tok2)
            self.assertTrue(bool(tok2.revoked))

    def test_04_quanta_open_change_password_opens_security_tab_safely(self):
        from src.quanta_v3.executors.account_exec import exec_account_manage
        res = asyncio.run(exec_account_manage({"action": "open_change_password"}, {"userId": "usr-c1-1", "userEmail": "lec1@uth.edu.vn"}, "mở đổi mật khẩu"))
        self.assertTrue(res["ok"])
        self.assertEqual(res["v3_command"]["actionType"], "open_profile")
        self.assertEqual(res["v3_command"]["tab"], "security")
        self.assertFalse(res["alreadyExecutedByBackend"])


class TestDotC1Payment(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="c1_pay_"))
        self.pay_db = self.tmp / "payment.db"
        self.auth_db = self.tmp / "auth.db"
        self.pkg = "c1_pay_svc"
        self.env = _EnvGuard({
            "DATABASE_URL": f"sqlite:///{self.pay_db.as_posix()}",
            "SECRET_KEY": TEST_SECRET,
            "INTERNAL_GATEWAY_SECRET": "gw-c1-secret",
            "ENVIRONMENT": "production",
            "PAYOS_CLIENT_ID": "",
            "PAYOS_API_KEY": "",
            "PAYOS_CHECKSUM_KEY": "",
        })
        self.env.__enter__()
        self.main = _load_pkg(self.pkg, SERVICES_DIR / "payment-service", "main")
        self.main.PAYMENT_DB_PATH = str(self.pay_db)
        self.main.AUTH_DB_PATH = str(self.auth_db)
        self.main.init_db()
        self.client = TestClient(self.main.app)
        self.user_hdr = {"Authorization": f"Bearer {_jwt_tok('u-pay-1', 'u1@uth.edu.vn', 'lecturer')}"}
        self.user2_hdr = {"Authorization": f"Bearer {_jwt_tok('u-pay-2', 'u2@uth.edu.vn', 'lecturer')}"}
        self.admin_hdr = {"Authorization": f"Bearer {_jwt_tok('adm-1', 'quizgen.ai.team@gmail.com', 'admin')}"}
        # Seed/reuse plans + 1 single-use 100% voucher
        conn = self.main.get_db_connection()
        conn.execute("INSERT OR IGNORE INTO plans (id, name, code, price_vnd, duration_days, token_limit, is_active) VALUES ('plan_free', 'FREE', 'FREE', 0, 3650, 200000, 1)")
        conn.execute("INSERT OR IGNORE INTO plans (id, name, code, price_vnd, duration_days, token_limit, is_active) VALUES ('plan_pro_m', 'Pro Tháng', 'PRO_MONTH', 99000, 30, 1000000, 1)")
        conn.execute("INSERT OR IGNORE INTO plans (id, name, code, price_vnd, duration_days, token_limit, is_active) VALUES ('plan_pro_y', 'Pro Năm', 'PRO_YEAR', 990000, 365, 2000000, 1)")
        self.plan_pro_m_id = conn.execute("SELECT id FROM plans WHERE code = 'PRO_MONTH' LIMIT 1").fetchone()["id"]
        self.plan_pro_y_id = conn.execute("SELECT id FROM plans WHERE code = 'PRO_YEAR' LIMIT 1").fetchone()["id"]
        conn.execute("INSERT OR REPLACE INTO vouchers (code, discount_percent, max_uses, used_count, is_active) VALUES ('FREE1ONCE', 100, 1, 0, 1)")
        conn.commit()
        conn.close()

    def tearDown(self):
        self.client.close()
        _cleanup_pkg(self.pkg)
        self.env.__exit__(None, None, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_05_payos_defaults_empty_no_hardcoded_keys(self):
        self.assertEqual(self.main.PAYOS_CLIENT_ID, "")
        self.assertEqual(self.main.PAYOS_API_KEY, "")
        self.assertEqual(self.main.PAYOS_CHECKSUM_KEY, "")

    def test_06_admin_routes_block_unauth_and_non_admin(self):
        self.assertEqual(self.client.post("/admin/orders/ord-x/approve").status_code, 401)
        self.assertEqual(self.client.post("/admin/orders/ord-x/approve", headers=self.user_hdr).status_code, 403)
        self.assertEqual(self.client.put(f"/plans/{self.plan_pro_m_id}", json={"price_vnd": 0}, headers=self.user_hdr).status_code, 403)
        self.assertEqual(self.client.get("/admin/overview", headers=self.user_hdr).status_code, 403)
        self.assertEqual(self.client.get("/admin/overview", headers=self.admin_hdr).status_code, 200)

    def test_07_utc_order_not_marked_expired_on_poll(self):
        r = self.client.post("/orders/create", json={
            "user_id": "u-pay-1", "user_email": "u1@uth.edu.vn", "user_name": "U1", "plan_id": self.plan_pro_m_id,
        }, headers=self.user_hdr)
        self.assertEqual(r.status_code, 200, r.text)
        oid = r.json()["order_id"]
        st = self.client.get(f"/orders/{oid}/status", headers=self.user_hdr)
        self.assertEqual(st.status_code, 200)
        self.assertEqual(st.json()["status"], "PENDING")
        # User khác không thể xem trạng thái đơn của u-pay-1
        self.assertEqual(self.client.get(f"/orders/{oid}/status", headers=self.user2_hdr).status_code, 403)

    def test_08_voucher_atomic_max_uses_1_and_no_reuse_by_same_user(self):
        with mock.patch.object(self.main, "send_payment_success_email", return_value=True):
            r1 = self.client.post("/orders/create", json={
                "user_id": "u-pay-1", "user_email": "u1@uth.edu.vn", "user_name": "U1",
                "plan_id": self.plan_pro_m_id, "voucher_code": "FREE1ONCE",
            }, headers=self.user_hdr)
            self.assertEqual(r1.status_code, 200, r1.text)
            self.assertTrue(r1.json()["instant_activated"])

            # User thứ 2 dùng lại voucher max_uses=1 -> bị chặn
            r2 = self.client.post("/orders/create", json={
                "user_id": "u-pay-2", "user_email": "u2@uth.edu.vn", "user_name": "U2",
                "plan_id": self.plan_pro_m_id, "voucher_code": "FREE1ONCE",
            }, headers=self.user2_hdr)
            self.assertIn(r2.status_code, (400, 409))

            # Cùng user dùng lại voucher trên đơn đã COMPLETED -> 409
            conn = self.main.get_db_connection()
            conn.execute("UPDATE vouchers SET max_uses = 5 WHERE code = 'FREE1ONCE'")
            conn.commit()
            conn.close()
            r3 = self.client.post("/orders/create", json={
                "user_id": "u-pay-1", "user_email": "u1@uth.edu.vn", "user_name": "U1",
                "plan_id": self.plan_pro_y_id, "voucher_code": "FREE1ONCE",
            }, headers=self.user_hdr)
            self.assertEqual(r3.status_code, 409)

    def test_09_upgrade_stacks_remaining_days_and_expired_returns_free_quotas(self):
        now_utc = self.main._utc_now_naive()
        rem_20 = (now_utc + timedelta(days=20)).strftime("%Y-%m-%d %H:%M:%S")
        conn = self.main.get_db_connection()
        conn.execute(
            "INSERT INTO subscriptions (id, user_id, plan_id, plan_code, status, starts_at, expires_at) VALUES ('sub_old', 'u-pay-1', ?, 'PRO_MONTH', 'active', ?, ?)",
            (self.plan_pro_m_id, now_utc.strftime("%Y-%m-%d %H:%M:%S"), rem_20),
        )
        conn.execute(
            "INSERT INTO orders (id, order_code, user_id, user_email, user_name, plan_id, plan_code, plan_name, amount_vnd, payment_method, transfer_content, bank_name, bank_account, bank_account_name, expires_at, status) VALUES ('ord_up', 'QZ888111', 'u-pay-1', 'u1@uth.edu.vn', 'U1', ?, 'PRO_YEAR', 'Pro Năm', 990000, 'VIETQR', 'QUIZGEN QZ888111', 'MB Bank', '0000000000', 'QUIZGEN', ?, 'PENDING')",
            (self.plan_pro_y_id, rem_20),
        )
        conn.commit()
        conn.close()

        with mock.patch.object(self.main, "send_payment_success_email", return_value=True) as mail_mock:
            order_dict = {"id": "ord_up", "order_code": "QZ888111", "user_id": "u-pay-1", "user_email": "u1@uth.edu.vn", "user_name": "U1", "plan_id": self.plan_pro_y_id, "plan_code": "PRO_YEAR", "plan_name": "Pro Năm", "amount_vnd": 990000}
            self.main._activate_subscription(order_dict, bank_ref="TEST_REF")
            # Gọi lặp lại lần 2 -> idempotent không tạo trùng subscription & không gửi mail lần 2
            self.main._activate_subscription(order_dict, bank_ref="TEST_REF")
            self.assertEqual(mail_mock.call_count, 1)

        conn = self.main.get_db_connection()
        subs = conn.execute("SELECT * FROM subscriptions WHERE user_id='u-pay-1' AND status='active'").fetchall()
        self.assertEqual(len(subs), 1)
        exp_dt = self.main._parse_dt_naive(subs[0]["expires_at"])
        self.assertGreaterEqual((exp_dt - now_utc).days, 383)  # 20 + 365 = 385 ngày

        # Test gói hết hạn -> trả effective_plan_code=FREE và token_limit FREE
        past = (now_utc - timedelta(days=5)).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute("UPDATE subscriptions SET expires_at = ? WHERE id = ?", (past, subs[0]["id"]))
        conn.commit()
        conn.close()

        r_sub = self.client.get("/subscription/my", params={"user_id": "u-pay-1"}, headers=self.user_hdr)
        self.assertEqual(r_sub.status_code, 200)
        d = r_sub.json()
        self.assertEqual(d["status"], "expired")
        self.assertEqual(d["effective_plan_code"], "FREE")
        self.assertEqual(d["token_limit"], 200000)
        self.assertEqual(d["quotas"]["token_limit"], 200000)

    def test_10_payos_webhook_v2_verify_and_idempotency(self):
        conn = self.main.get_db_connection()
        exp_fut = (self.main._utc_now_naive() + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            "INSERT INTO orders (id, order_code, user_id, user_email, user_name, plan_id, plan_code, plan_name, amount_vnd, payment_method, transfer_content, bank_name, bank_account, bank_account_name, expires_at, status, payos_order_code) VALUES ('ord_wh', 'QZ777222', 'u-pay-2', 'u2@uth.edu.vn', 'U2', ?, 'PRO_MONTH', 'Pro Tháng', 99000, 'VIETQR', 'QUIZGEN QZ777222', 'MB Bank', '0000000000', 'QUIZGEN', ?, 'PENDING', 123456789)",
            (self.plan_pro_m_id, exp_fut),
        )
        conn.commit()
        conn.close()

        fake_client = mock.MagicMock()
        fake_verified = types.SimpleNamespace(order_code=123456789, amount=99000, code="00")
        fake_client.webhooks.verify.return_value = fake_verified
        payload = {"code": "00", "data": {"orderCode": 123456789, "amount": 99000}, "signature": "ok"}

        with mock.patch.object(self.main, "payos_client", fake_client), \
             mock.patch.object(self.main, "send_payment_success_email", return_value=True) as mail_mock:
            r1 = self.client.post("/webhook", json=payload, headers={"x-idempotency-key": "idem-c1-1"})
            r2 = self.client.post("/webhook", json=payload, headers={"x-idempotency-key": "idem-c1-1"})
            self.assertEqual(r1.status_code, 200, r1.text)
            self.assertEqual(r2.status_code, 200, r2.text)
            self.assertTrue(r2.json().get("isIdempotentDuplicate"))
            self.assertEqual(mail_mock.call_count, 1)


class TestDotC1StudentExam(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="c1_stu_"))
        self.pkg = "c1_stu_svc"
        self.env = _EnvGuard({
            "DATABASE_URL": f"sqlite:///{(self.tmp / 'student.db').as_posix()}",
            "SECRET_KEY": TEST_SECRET,
            "ENVIRONMENT": "production",
        })
        self.env.__enter__()
        self.main = _load_pkg(self.pkg, SERVICES_DIR / "student-service", "main")
        self.db_mod = sys.modules[f"{self.pkg}.database"]
        self.models = sys.modules[f"{self.pkg}.models"]
        self.db_mod.Base.metadata.create_all(bind=self.db_mod.engine)
        self.client = TestClient(self.main.app)
        self.lec_hdr = {"Authorization": f"Bearer {_jwt_tok('lec-a', 'gva@uth.edu.vn', 'lecturer')}"}
        self.lecb_hdr = {"Authorization": f"Bearer {_jwt_tok('lec-b', 'gvb@uth.edu.vn', 'lecturer')}"}
        self.stu_hdr = {"Authorization": f"Bearer {_jwt_tok('stu-1', 'sv1@uth.edu.vn', 'student')}"}
        self.out_hdr = {"Authorization": f"Bearer {_jwt_tok('stu-2', 'out@uth.edu.vn', 'student')}"}

        rg = self.client.post("/student/groups", json={"lecturer_id": "lec-a", "lecturer_email": "gva@uth.edu.vn", "name": "C1 Class", "join_policy": "closed"}, headers=self.lec_hdr)
        self.grp = rg.json()["group"]
        import uuid
        with self.db_mod.SessionLocal() as db:
            db.add(self.models.StudyGroupMemberDB(id=f"sgm-{uuid.uuid4().hex[:8]}", group_id=self.grp["id"], student_id="stu-1", student_email="sv1@uth.edu.vn", student_name="SV1", member_role="student", status="approved"))
            db.commit()
        ra = self.client.post("/student/assignments", json={
            "group_id": self.grp["id"], "lecturer_email": "gva@uth.edu.vn", "title": "Exam C1", "mode": "exam",
            "duration_minutes": 30, "result_policy": "after_submit", "essay_grading_mode": "manual",
            "questions": [
                {"id": "q1", "question": "1+1=?", "questionType": "SINGLE_CHOICE", "options": ["1", "2"], "correctAnswer": "2"},
                {"id": "q2", "question": "Trình bày khái niệm AI", "questionType": "ESSAY", "options": [], "maxScore": 5},
            ],
        }, headers=self.lec_hdr)
        self.assertEqual(ra.status_code, 200, ra.text)
        asg_body = ra.json()
        self.asg = asg_body["assignment"] if "assignment" in asg_body else asg_body["assignments"][0]

    def tearDown(self):
        self.client.close()
        _cleanup_pkg(self.pkg)
        self.env.__exit__(None, None, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_11_review_blocked_while_in_progress_for_student_only(self):
        att = self.client.post(f"/student/assignments/{self.asg['id']}/start", json={"student_email": "sv1@uth.edu.vn"}, headers=self.stu_hdr).json()["attempt"]
        self.assertIn("deadlineAt", att)
        self.assertIn("serverNow", att)
        self.assertEqual(self.client.get(f"/student/attempts/{att['id']}/review", headers=self.stu_hdr).status_code, 403)
        self.assertEqual(self.client.get(f"/student/attempts/{att['id']}/review", headers=self.lec_hdr).status_code, 200)

    def test_12_submit_idempotent_and_manual_grade_persists_in_review_json(self):
        att = self.client.post(f"/student/assignments/{self.asg['id']}/start", json={"student_email": "sv1@uth.edu.vn"}, headers=self.stu_hdr).json()["attempt"]
        s1 = self.client.post(f"/student/attempts/{att['id']}/submit", json={"answers": {"q1": "2", "q2": "AI là trí tuệ nhân tạo"}}, headers=self.stu_hdr)
        self.assertEqual(s1.status_code, 200)
        # Nộp đúp lần 2 với đáp án sai -> không ghi đè
        s2 = self.client.post(f"/student/attempts/{att['id']}/submit", json={"answers": {"q1": "1", "q2": "WRONG"}}, headers=self.stu_hdr)
        self.assertEqual(s2.status_code, 200)
        self.assertTrue(s2.json().get("alreadySubmitted"))

        # Chấm tay tự luận -> lưu bền vững trong review_json sau reload DB
        gm = self.client.post(f"/student/attempts/{att['id']}/grade-manual", json={"grades": {"q2": {"score": 4.5, "maxScore": 5.0, "comment": "Rất tốt"}}}, headers=self.lec_hdr)
        self.assertEqual(gm.status_code, 200, gm.text)
        with self.db_mod.SessionLocal() as db:
            row = db.query(self.models.StudentAttemptDB).filter_by(id=att["id"]).first()
            saved = json.loads(row.review_json)
            q2_item = next(x for x in saved if x["questionId"] == "q2")
            self.assertEqual(q2_item["manualScore"], 4.5)
            self.assertEqual(q2_item["manualComment"], "Rất tốt")
            self.assertFalse(q2_item["manualPending"])

    def test_13_out_count_monotonic_even_after_f5_client_reset(self):
        att = self.client.post(f"/student/assignments/{self.asg['id']}/start", json={"student_email": "sv1@uth.edu.vn"}, headers=self.stu_hdr).json()["attempt"]
        for expected in (1, 2, 3):
            r = self.client.put(f"/student/attempts/{att['id']}/save", json={"out_count": 1, "violation_event": {"type": "tab_blur"}}, headers=self.stu_hdr)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["outCount"], expected)

    def test_14_join_as_lecturer_pending_no_groupid_and_announcements_guarded(self):
        # Không cho tra theo raw group.id
        self.assertEqual(self.client.post("/student/groups/join-as-lecturer", json={"join_code": self.grp["id"]}, headers=self.lecb_hdr).status_code, 404)
        # Join bằng join_code chưa có lời mời -> pending
        rj = self.client.post("/student/groups/join-as-lecturer", json={"join_code": self.grp["joinCode"]}, headers=self.lecb_hdr)
        self.assertEqual(rj.status_code, 200)
        self.assertEqual(rj.json()["memberStatus"], "pending")
        # Outsider đọc announcements -> 403; thành viên đọc -> 200
        self.assertEqual(self.client.get(f"/student/groups/{self.grp['id']}/announcements", headers=self.out_hdr).status_code, 403)
        self.assertEqual(self.client.get(f"/student/groups/{self.grp['id']}/announcements", headers=self.stu_hdr).status_code, 200)


class TestDotC1SupportAdminDoc(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="c1_sad_"))
        self.env = _EnvGuard({
            "DATABASE_URL": f"sqlite:///{(self.tmp / 'sup.db').as_posix()}",
            "SECRET_KEY": TEST_SECRET,
            "ENVIRONMENT": "development",
            "ALLOW_DEV_ADMIN_BYPASS": "false",
        })
        self.env.__enter__()
        self.sup_main = _load_pkg("c1_sup_svc", SERVICES_DIR / "support-service", "main")
        self.sup_db = sys.modules["c1_sup_svc.database"]
        self.sup_db.Base.metadata.create_all(bind=self.sup_db.engine)
        self.sup_client = TestClient(self.sup_main.app)

        self.adm_auth = _load_pkg("c1_adm_svc", SERVICES_DIR / "admin-service", "auth")
        self.adm_app = importlib.import_module("c1_adm_svc.main").app
        self.adm_client = TestClient(self.adm_app)

    def tearDown(self):
        self.sup_client.close()
        self.adm_client.close()
        _cleanup_pkg("c1_sup_svc")
        _cleanup_pkg("c1_adm_svc")
        self.env.__exit__(None, None, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_15_support_no_guest_fallback_and_admin_metrics_blocked(self):
        self.assertEqual(self.sup_client.get("/tickets").status_code, 401)
        lec_hdr = {"Authorization": f"Bearer {_jwt_tok('u-sup-1', 'sup1@uth.edu.vn', 'lecturer')}"}
        adm_hdr = {"Authorization": f"Bearer {_jwt_tok('adm-1', 'quizgen.ai.team@gmail.com', 'admin')}"}
        self.assertEqual(self.sup_client.get("/admin/metrics", headers=lec_hdr).status_code, 403)
        rm = self.sup_client.get("/admin/metrics", headers=adm_hdr)
        self.assertEqual(rm.status_code, 200)
        self.assertIn("waiting_user_tickets", rm.json())

    def test_16_support_sla_pro_year_status_transitions_and_attachment_idor(self):
        now = datetime(2026, 12, 26, 0, 0, 0)
        fr, res = self.sup_main.calculate_sla_deadlines("PRO_YEAR", now)
        self.assertEqual(int((fr - now).total_seconds()), 4 * 3600)
        self.assertEqual(int((res - now).total_seconds()), 12 * 3600)

        u1_hdr = {"Authorization": f"Bearer {_jwt_tok('u-sup-1', 'sup1@uth.edu.vn', 'lecturer')}"}
        u2_hdr = {"Authorization": f"Bearer {_jwt_tok('u-sup-2', 'sup2@uth.edu.vn', 'lecturer')}"}
        adm_hdr = {"Authorization": f"Bearer {_jwt_tok('adm-1', 'quizgen.ai.team@gmail.com', 'admin')}"}
        tk = self.sup_client.post("/tickets", json={"subject": "C1 Test", "description": "Testing support flow", "category": "OTHER", "priority": "MEDIUM"}, headers=u1_hdr).json()
        tid = tk["id"]

        # IDOR upload attachment -> 403
        self.assertEqual(self.sup_client.post(f"/tickets/{tid}/attachments", files={"files": ("a.png", b"pngdata", "image/png")}, headers=u2_hdr).status_code, 403)
        up = self.sup_client.post(f"/tickets/{tid}/attachments", files={"files": ("ok.png", b"pngdata", "image/png")}, headers=u1_hdr)
        self.assertEqual(up.status_code, 200, up.text)
        fname = up.json()[0]["file_name"]
        # IDOR download attachment -> 403; owner -> 200
        self.assertEqual(self.sup_client.get(f"/attachments/{fname}", headers=u2_hdr).status_code, 403)
        self.assertEqual(self.sup_client.get(f"/attachments/{fname}", headers=u1_hdr).status_code, 200)

        # Admin reply -> WAITING_USER; user reply -> IN_PROGRESS
        self.assertEqual(self.sup_client.post(f"/tickets/{tid}/messages", json={"message_body": "Admin trả lời 1"}, headers=adm_hdr).status_code, 200)
        self.assertEqual(self.sup_client.get(f"/tickets/{tid}", headers=u1_hdr).json()["status"], "WAITING_USER")
        self.assertEqual(self.sup_client.post(f"/tickets/{tid}/messages", json={"message_body": "User trả lời lại"}, headers=u1_hdr).status_code, 200)
        self.assertEqual(self.sup_client.get(f"/tickets/{tid}", headers=u1_hdr).json()["status"], "IN_PROGRESS")

    def test_17_admin_service_blocks_non_admin_jwt_even_in_development(self):
        stu_hdr = {"Authorization": f"Bearer {_jwt_tok('stu-x', 'sv@uth.edu.vn', 'student')}"}
        from fastapi import HTTPException
        with self.assertRaises(HTTPException) as ctx:
            self.adm_auth.get_current_admin(credentials=None, authorization=stu_hdr["Authorization"], x_user_id=None, x_user_role=None, x_user_email=None, x_internal_gateway_secret=None)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_18_document_service_blocks_delete_and_private_share_email(self):
        # Kiểm tra trực tiếp trên AST/code source của document-service tránh nặng import PyMuPDF/OCR
        src_txt = (SERVICES_DIR / "document-service" / "src" / "routers" / "doc_manage_share.py").read_text(encoding="utf-8")
        del_slice = src_txt[src_txt.index("def delete_document("):src_txt.index("safe_doc_id = str(doc.id")]
        self.assertIn("_assert_doc_write_permission(doc, user_info", del_slice)
        self.assertNotIn("is_dev_sample", del_slice)
        share_start = src_txt.index("async def share_document_via_email(")
        share_slice = src_txt[share_start : share_start + 2200]
        self.assertIn("status_code=401", share_slice)
        self.assertIn("_assert_doc_read_permission(doc, user_info", share_slice)


class TestDotC1ObservatoryAndPiggybackJudge(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="c1_obs_"))
        self.ep_file = self.tmp / "quanta_episodes.jsonl"
        self.env = _EnvGuard({
            "DATABASE_URL": f"sqlite:///{(self.tmp / 'ai.db').as_posix()}",
            "QUANTA_EPISODES_PATH": str(self.ep_file),
        })
        self.env.__enter__()
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from src.database import Base
        from src.models import QuantaEpisodicMemoryDB, QuantaTurnTraceDB
        self.engine = create_engine(f"sqlite:///{(self.tmp / 'ai.db').as_posix()}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.TraceModel = QuantaTurnTraceDB
        self.EpModel = QuantaEpisodicMemoryDB

    def tearDown(self):
        self.engine.dispose()
        self.env.__exit__(None, None, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_19_piggyback_judge_strips_tags_completely(self):
        from src.quanta_v3.phase3_narrator import _finalize_reply
        tally = {}
        clean, _, _, _ = _finalize_reply(
            'Dạ xong rồi ạ.\n[[PREV_EVAL: {"satisfied": false, "reason": "chọn sai giáo trình"}]]',
            [], "sai rồi", [], token_tally=tally,
        )
        self.assertNotIn("PREV_EVAL", clean)
        self.assertEqual(tally["prevEval"]["satisfied"], False)

        # Malformed tag cũng phải strip sạch
        clean2, _, _, _ = _finalize_reply("Chào Thầy/Cô [[PREV_EVAL: {bad json", [], "hi", [])
        self.assertNotIn("PREV_EVAL", clean2)

    def test_20_piggyback_downgrades_pass_to_suspect_and_never_flips_fail_to_pass(self):
        import src.quanta_observatory as obs
        with self.Session() as db, mock.patch.object(obs, "ensure_observatory_schema"), \
             mock.patch.object(obs, "_revoke_episode_by_trace_id") as rev_mock:
            now = datetime.now(timezone.utc).replace(tzinfo=None)
            db.add(self.TraceModel(
                id="tr-pass-1", user_id="u-obs", user_email="u@uth.edu.vn", screen="dashboard",
                user_query="Tóm tắt sách", assistant_reply="OK", route_mode="onnx", domains=["doc"],
                auto_score=95, verdict="PASS", verifier_flags=[], created_at=now - timedelta(seconds=30),
            ))
            db.commit()
            changed = obs._apply_piggyback_prev_eval(db, "u-obs", {"satisfied": False, "reason": "Sai sách"})
            db.commit()
            self.assertTrue(changed)
            row = db.query(self.TraceModel).filter_by(id="tr-pass-1").first()
            self.assertEqual(row.verdict, "SUSPECT")
            self.assertEqual(row.auto_score, 70)
            self.assertIn("ai_prev_turn_unsatisfied", row.verifier_flags)
            rev_mock.assert_called_once_with("tr-pass-1")

            # FAIL không bao giờ lật thành PASS khi satisfied=True
            db.add(self.TraceModel(
                id="tr-fail-1", user_id="u-obs2", user_email="u2@uth.edu.vn", screen="dashboard",
                user_query="Xóa đề", assistant_reply="Lỗi", route_mode="onnx", domains=["exam"],
                auto_score=20, verdict="FAIL", verifier_flags=[], created_at=now - timedelta(seconds=10),
            ))
            db.commit()
            changed2 = obs._apply_piggyback_prev_eval(db, "u-obs2", {"satisfied": True, "reason": "Tốt"})
            self.assertFalse(changed2)
            self.assertEqual(db.query(self.TraceModel).filter_by(id="tr-fail-1").first().verdict, "FAIL")

    def test_21_freeze_and_resolve_fail_trace_do_not_create_active_episode(self):
        import src.quanta_observatory as obs
        with self.Session() as db, mock.patch.object(obs, "ensure_observatory_schema"), \
             mock.patch.object(obs, "_resolve_evo_dir", return_value=self.tmp), \
             mock.patch.object(obs, "_record_episode_from_trace") as rec_mock, \
             mock.patch.object(obs, "_revoke_episode_by_trace_id") as rev_mock:
            db.add(self.TraceModel(
                id="tr-fail-fz", user_id="u-obs", user_email="u@uth.edu.vn", screen="dashboard",
                user_query="Câu lỗi", assistant_reply="Bị lỗi", route_mode="onnx", domains=["exam"],
                auto_score=15, verdict="FAIL", resolution_status="OPEN",
            ))
            db.commit()
            obs.freeze_trace_to_gate(db, "tr-fail-fz")
            obs.resolve_trace(db, "tr-fail-fz", resolution_status="FIXED", fixed_version="v3.4")
            self.assertEqual(rec_mock.call_count, 0)
            self.assertGreaterEqual(rev_mock.call_count, 2)

    def test_22_sync_db_to_jsonl_preserves_metadata_and_revoked_set_blocks(self):
        import src.quanta_observatory_episodes as oep
        import src.quanta_v3.episodic_memory as em
        self.ep_file.write_text(json.dumps({
            "id": "ep-keep-1", "traceId": "tr-1", "userQuery": "Tạo đề chương 1",
            "screen": "generate", "actionTypes": ["generate_exam"], "expectedPlan": [{"tool": "exam.generate"}],
        }, ensure_ascii=False) + "\n", encoding="utf-8")

        with self.Session() as db:
            db.add(self.EpModel(id="ep-keep-1", trace_id="tr-1", user_query="Tạo đề chương 1", status="ACTIVE", domains=["exam"], called_tools=["exam.generate"]))
            db.add(self.EpModel(id="ep-rev-1", trace_id="tr-2", user_query="Câu bị thu hồi độc hại", status="REVOKED", domains=["exam"], called_tools=[]))
            db.commit()
            oep._sync_db_to_jsonl_backup(db)
            saved = json.loads(self.ep_file.read_text(encoding="utf-8").strip())
            self.assertEqual(saved["screen"], "generate")
            self.assertEqual(saved["expectedPlan"], [{"tool": "exam.generate"}])

            with mock.patch.object(em, "_import_db_models", return_value=(self.Session, self.TraceModel, self.EpModel)), \
                 mock.patch.object(em, "_load_frozen_cases_sync", return_value=[{"id": "f-1", "userQuery": "Câu bị thu hồi độc hại", "domains": ["exam"]}]), \
                 mock.patch.object(em, "_embed_texts", return_value=None):
                hits = asyncio.run(em.retrieve_episodic_examples("Câu bị thu hồi độc hại", domains=["exam"], top_k=3))
                self.assertEqual(hits, [])


if __name__ == "__main__":
    unittest.main()
