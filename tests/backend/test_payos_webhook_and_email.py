# -*- coding: utf-8 -*-
"""KT-6A unit tests for PayOS webhook ping handling and RFC 5322 invoice emails."""

from __future__ import annotations

import importlib
import logging
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
PAYMENT_SVC_DIR = REPO_ROOT / "services" / "payment-service"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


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
    for key in list(sys.modules.keys()):
        if key == pkg_name or key.startswith(f"{pkg_name}."):
            sys.modules.pop(key, None)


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


class TestPayOSWebhookAndEmail(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="kt6a_pay_"))
        self.pay_db = self.tmp / "payment.db"
        self.auth_db = self.tmp / "auth.db"
        self.pkg = "kt6a_pay_svc"
        self.env = _EnvGuard({
            "DATABASE_URL": f"sqlite:///{self.pay_db.as_posix()}",
            "SECRET_KEY": "kt6a-test-secret-key-2026",
            "INTERNAL_GATEWAY_SECRET": "kt6a-gw-secret",
            "ENVIRONMENT": "production",
            "PAYMENT_WEBHOOK_SECRET": "strict-webhook-secret",
            "PAYOS_CLIENT_ID": "",
            "PAYOS_API_KEY": "",
            "PAYOS_CHECKSUM_KEY": "",
        })
        self.env.__enter__()
        self.main = _load_pkg(self.pkg, PAYMENT_SVC_DIR, "main")
        self.main.PAYMENT_DB_PATH = str(self.pay_db)
        self.main.AUTH_DB_PATH = str(self.auth_db)
        self.main.init_db()
        self.client = TestClient(self.main.app)

    def tearDown(self):
        self.main.payos_client = None
        _cleanup_pkg(self.pkg)
        self.env.__exit__(None, None, None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_verified_payos_ping_unknown_order_returns_200_ignored(self):
        fake_payos = types.SimpleNamespace(
            webhooks=types.SimpleNamespace(
                verify=lambda _data: types.SimpleNamespace(order_code=123, amount=3000, code="00")
            )
        )
        self.main.payos_client = fake_payos
        resp = self.client.post(
            "/webhook",
            json={"code": "00", "data": {"orderCode": 123, "amount": 3000, "reference": "PING-123"}},
        )
        self.assertEqual(resp.status_code, 200, resp.text)
        body = resp.json()
        self.assertEqual(body["status"], "ignored")
        self.assertEqual(body["code"], "00")
        self.assertIn("123", body["message"])

        conn = self.main.get_db_connection()
        row = conn.execute(
            "SELECT COUNT(*) FROM webhook_idempotency_logs WHERE idempotency_key = ?", ("PING-123",)
        ).fetchone()
        conn.close()
        self.assertEqual(int(row[0]), 0)

    def test_payos_invalid_signature_returns_401(self):
        def _bad_verify(_data):
            raise ValueError("Invalid HMAC signature")

        self.main.payos_client = types.SimpleNamespace(
            webhooks=types.SimpleNamespace(verify=_bad_verify)
        )
        resp = self.client.post(
            "/webhook",
            json={"code": "00", "data": {"orderCode": 123, "amount": 3000}},
        )
        self.assertEqual(resp.status_code, 401, resp.text)

    def test_verified_payos_existing_order_activates_and_is_idempotent(self):
        conn = self.main.get_db_connection()
        conn.execute(
            "INSERT OR IGNORE INTO plans (id, name, code, price_vnd, duration_days, token_limit, is_active) "
            "VALUES ('plan_pro_m', 'Pro Tháng', 'PRO_MONTH', 99000, 30, 1000000, 1)"
        )
        conn.execute(
            "INSERT INTO orders (id, order_code, user_id, user_email, user_name, plan_id, plan_code, plan_name, "
            "amount_vnd, payment_method, status, transfer_content, bank_name, bank_account, bank_account_name, "
            "expires_at, payos_order_code) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "ord_kt6a_1",
                "QZ584024",
                "usr_kt6a_1",
                "gv@ut.edu.vn",
                "Thầy A",
                "plan_pro_m",
                "PRO_MONTH",
                "Pro Tháng",
                5000,
                "VIETQR",
                "PENDING",
                "QUIZGEN QZ584024",
                "MB Bank",
                "0000000000",
                "QUIZGEN TEST",
                "2099-01-01 00:00:00",
                584024,
            ),
        )
        conn.commit()
        conn.close()

        self.main.payos_client = types.SimpleNamespace(
            webhooks=types.SimpleNamespace(
                verify=lambda _data: types.SimpleNamespace(order_code=584024, amount=5000, code="00")
            )
        )
        with mock.patch.object(self.main, "send_payment_success_email", return_value=True) as mock_mail:
            r1 = self.client.post(
                "/webhook",
                json={"code": "00", "data": {"orderCode": 584024, "amount": 5000, "reference": "REF-584024"}},
            )
            r2 = self.client.post(
                "/webhook",
                json={"code": "00", "data": {"orderCode": 584024, "amount": 5000, "reference": "REF-584024"}},
            )
        self.assertEqual(r1.status_code, 200, r1.text)
        self.assertEqual(r1.json()["status"], "success")
        self.assertEqual(r2.status_code, 200, r2.text)
        self.assertTrue(r2.json().get("isIdempotentDuplicate"))
        self.assertEqual(mock_mail.call_count, 1)

    def test_email_sender_uses_rfc5322_ascii_headers_and_real_support_email(self):
        email_mod = sys.modules[f"{self.pkg}.email_sender"]
        captured = {}

        class _FakeSMTP:
            def __init__(self, host, port, timeout=10):
                captured["host"] = host
                captured["port"] = port

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def starttls(self):
                captured["starttls"] = True

            def login(self, user, password):
                captured["login_user"] = user

            def send_message(self, msg):
                captured["msg"] = msg

        secret_pw = "ultra-secret-smtp-app-pw"
        with (
            mock.patch.object(email_mod, "SMTP_PASSWORD", secret_pw),
            mock.patch.object(email_mod, "SMTP_USER", "quizgen.ai.team@gmail.com"),
            mock.patch.object(email_mod, "SENDER_NAME", "QuizGen AI — Cổng Khảo Thí & Đề Thi"),
            mock.patch.dict(os.environ, {"SUPPORT_EMAIL": "support-test@quizgen.example"}, clear=False),
            mock.patch.object(email_mod.smtplib, "SMTP", _FakeSMTP),
            self.assertLogs(email_mod.logger.name, level=logging.INFO) as log_ctx,
        ):
            ok = email_mod.send_payment_success_email(
                to_email="vuha3608@ut.edu.vn",
                user_name="Hồ Anh Vũ",
                order_code="QZ584024",
                plan_name="Pro Tháng",
                amount_vnd=5000,
                expires_at_str="29/12/2026 đến 28/01/2027",
            )

        self.assertTrue(ok)
        msg = captured["msg"]
        self.assertTrue(msg["From"].isascii(), f"Non-ASCII From header: {msg['From']!r}")
        self.assertTrue(msg["Subject"].isascii(), f"Non-ASCII Subject header: {msg['Subject']!r}")
        self.assertIn("quizgen.ai.team@gmail.com", msg["From"])
        html_part = msg.get_payload()[0].get_payload(decode=True).decode("utf-8")
        self.assertNotIn("1900-QUIZGEN", html_part)
        self.assertIn("support-test@quizgen.example", html_part)
        joined_logs = "\n".join(log_ctx.output)
        self.assertNotIn(secret_pw, joined_logs)


if __name__ == "__main__":
    unittest.main()
