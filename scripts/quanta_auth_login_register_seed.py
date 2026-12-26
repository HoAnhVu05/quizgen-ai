# -*- coding: utf-8 -*-
"""
Đợt 8 — Seed, helper và cleanup cô lập cho shard `auth_login_register` (`s11`).
QUY TẮC:
- Chỉ dùng email tổng hợp `@cap-pw.vnu.edu.vn` và tag `s11`.
- KHÔNG hardcode mật khẩu trong file `.py`; luôn đọc `QUIZGEN_E2E_PASS` từ env.
- KHÔNG trả HTTP 500 trong bất kỳ `page.route` mock nào (chỉ HTTP 200/400/404/429 hoặc abort).
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any, Callable, Dict

from quanta_dot5b_seed import pg_exec

REPO_ROOT = Path(__file__).resolve().parents[1]
PROOF_PNG_PATH = REPO_ROOT / "scratch" / "__cap_s11_proof.png"

SHARD_TAG = "s11"
LOCKED_USER_ID = "usr-cap-s11-locked"
LOCKED_USER_EMAIL = "__cap_s11_locked@cap-pw.vnu.edu.vn"
REG_USER_EMAIL = "__cap_s11_reg@cap-pw.vnu.edu.vn"
ADMIN_STUB_EMAIL = "__cap_s11_admin_stub@cap-pw.vnu.edu.vn"
ADMIN_PERSONAL_EMAIL = "__cap_s11_admin_p@cap-pw.vnu.edu.vn"
GOOGLE_STUB_EMAIL = "__cap_s11_google_stub@cap-pw.vnu.edu.vn"
FORGOT_STUB_EMAIL = "__cap_s11_forgot_stub@cap-pw.vnu.edu.vn"

# 1x1 PNG hợp lệ tối thiểu để test upload minh chứng Giảng viên
_MIN_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def write_proof_png() -> Path:
    PROOF_PNG_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROOF_PNG_PATH.write_bytes(base64.b64decode(_MIN_PNG_B64))
    return PROOF_PNG_PATH


def cleanup_proof_png() -> None:
    try:
        if PROOF_PNG_PATH.exists():
            PROOF_PNG_PATH.unlink()
    except OSError:
        pass


def verify_locked_user_in_db() -> bool:
    sql = (
        f"SELECT status FROM auth.users "
        f"WHERE id = '{LOCKED_USER_ID}' AND email = '{LOCKED_USER_EMAIL}' LIMIT 1;"
    )
    res = pg_exec(sql)
    return res.returncode == 0 and res.stdout.strip() == "locked"


def count_s11_unlock_tickets() -> int:
    sql = (
        "SELECT COUNT(*) FROM support.support_tickets "
        f"WHERE LOWER(user_email) = '{LOCKED_USER_EMAIL.lower()}' "
        "OR LOWER(user_email) LIKE '__cap_s11_%' "
        "OR subject LIKE '%__CAP_S11_%';"
    )
    res = pg_exec(sql)
    if res.returncode != 0:
        return -1
    try:
        return int(res.stdout.strip())
    except ValueError:
        return -1


def cleanup_s11_auth_artifacts() -> bool:
    """Dọn sạch các dòng phát sinh trong auth/support của tag `s11` (không đụng tài khoản thật)."""
    stmts = [
        (
            "DELETE FROM support.support_attachments WHERE ticket_id IN ("
            "SELECT id FROM support.support_tickets "
            "WHERE LOWER(user_email) LIKE '__cap_s11_%' OR subject LIKE '%__CAP_S11_%' OR user_id = 'usr-cap-s11-locked'"
            ");"
        ),
        (
            "DELETE FROM support.support_feedbacks WHERE user_id = 'usr-cap-s11-locked' OR ticket_id IN ("
            "SELECT id FROM support.support_tickets "
            "WHERE LOWER(user_email) LIKE '__cap_s11_%' OR subject LIKE '%__CAP_S11_%' OR user_id = 'usr-cap-s11-locked'"
            ");"
        ),
        (
            "DELETE FROM support.support_ticket_messages WHERE sender_id = 'usr-cap-s11-locked' OR ticket_id IN ("
            "SELECT id FROM support.support_tickets "
            "WHERE LOWER(user_email) LIKE '__cap_s11_%' OR subject LIKE '%__CAP_S11_%' OR user_id = 'usr-cap-s11-locked'"
            ");"
        ),
        (
            "DELETE FROM support.support_tickets "
            "WHERE LOWER(user_email) LIKE '__cap_s11_%' OR subject LIKE '%__CAP_S11_%' OR user_id = 'usr-cap-s11-locked';"
        ),
        "DELETE FROM auth.password_reset_tokens WHERE LOWER(email) LIKE '__cap_s11_%';",
        (
            "DELETE FROM auth.user_tokens WHERE user_id IN ("
            "SELECT id FROM auth.users WHERE LOWER(email) LIKE '__cap_s11_%' AND id <> 'usr-cap-s11-locked'"
            ");"
        ),
        "DELETE FROM auth.user_preferences WHERE LOWER(user_key) LIKE '%__cap_s11_%';",
        (
            "DELETE FROM auth.users "
            "WHERE LOWER(email) LIKE '__cap_s11_%' AND id <> 'usr-cap-s11-locked';"
        ),
    ]
    ok = True
    for sql in stmts:
        res = pg_exec(sql)
        if res.returncode != 0:
            print(f"[S11_CLEANUP_ERR] {sql[:80]} -> {res.stderr.strip()}")
            ok = False
    return ok


def json_route(route: Any, body: Dict[str, Any], status: int = 200) -> None:
    route.fulfill(
        status=status,
        content_type="application/json",
        body=json.dumps(body, ensure_ascii=False),
    )


def build_gsi_stub_js(mode: str) -> str:
    """JS stub tối thiểu cho `accounts.google.com/gsi/client` (popup_blocked | success)."""
    if mode == "popup_blocked":
        cb_body = "if (cfg.error_callback) cfg.error_callback({ type: 'popup_failed_to_open' });"
    else:
        cb_body = "if (cfg.callback) cfg.callback({ access_token: 'cap-s11-stub-google-token', token_type: 'Bearer', expires_in: 3600 });"
    return (
        "window.google = window.google || {};"
        "window.google.accounts = window.google.accounts || {};"
        "window.google.accounts.oauth2 = {"
        "  initTokenClient: function(cfg) {"
        f"    return {{ requestAccessToken: function() {{ setTimeout(function() {{ {cb_body} }}, 20); }} }};"
        "  }"
        "};"
    )


def make_result_fn(capability: str = "auth_login_register") -> Callable[..., Dict[str, Any]]:
    def _mk(cid: str, ok: bool, detail: str, t0: float, screen: str = "login") -> Dict[str, Any]:
        import time

        return {
            "id": cid,
            "capabilityId": capability,
            "category": "auth",
            "status": "PASS" if ok else "FAIL",
            "durationMs": round((time.perf_counter() - t0) * 1000, 1),
            "startScreen": screen,
            "emittedCommandIds": [],
            "verbsCovered": [],
            "domCheck": detail,
            "reason": "" if ok else detail,
        }

    return _mk
