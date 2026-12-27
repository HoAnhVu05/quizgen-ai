# -*- coding: utf-8 -*-
"""
Đợt 7/8 — Cleanup SQL bổ sung cho các bảng Forum, Support, Payments, Auth, Copilot/AI
(tách khỏi `quanta_shard_isolation.py` để mỗi module giữ < 320 dòng).
"""

from __future__ import annotations

from typing import List

from quanta_dot5b_seed import pg_exec


def _sql_esc(s: str) -> str:
    return s.replace("'", "''")


def build_extra_scoped_cleanup_stmts(tag: str, user_ids: List[str]) -> List[str]:
    t = str(tag).strip().lower()
    pfx = f"__CAP_{t.upper()}_"
    uid_in = ", ".join(f"'{_sql_esc(u)}'" for u in user_ids) if user_ids else "'__none__'"
    uk_likes = " OR ".join(f"LOWER(user_key) LIKE '%{_sql_esc(u.lower())}%'" for u in user_ids) if user_ids else "false"
    return [
        # Forum posts (social.forum_posts)
        f"DELETE FROM social.forum_posts WHERE id LIKE 'post-cap-{t}-%' OR author_email LIKE '__cap_{t}_%' OR payload::text LIKE '%{pfx}%';",
        # Support tables (FK order: attachments, feedbacks, messages -> tickets)
        f"DELETE FROM support.support_attachments WHERE ticket_id IN (SELECT id FROM support.support_tickets WHERE id LIKE 'tkt-cap-{t}-%' OR user_id IN ({uid_in}) OR subject LIKE '{pfx}%');",
        f"DELETE FROM support.support_feedbacks WHERE user_id IN ({uid_in}) OR ticket_id IN (SELECT id FROM support.support_tickets WHERE id LIKE 'tkt-cap-{t}-%' OR user_id IN ({uid_in}) OR subject LIKE '{pfx}%');",
        f"DELETE FROM support.support_ticket_messages WHERE sender_id IN ({uid_in}) OR ticket_id IN (SELECT id FROM support.support_tickets WHERE id LIKE 'tkt-cap-{t}-%' OR user_id IN ({uid_in}) OR subject LIKE '{pfx}%');",
        f"DELETE FROM support.support_tickets WHERE id LIKE 'tkt-cap-{t}-%' OR user_id IN ({uid_in}) OR user_email LIKE '__cap_{t}_%' OR subject LIKE '{pfx}%';",
        # Payments orders
        f"DELETE FROM payments.orders WHERE id LIKE 'ord-cap-{t}-%' OR user_id IN ({uid_in}) OR user_email LIKE '__cap_{t}_%';",
        # Auth tokens / prefs / reset OTPs
        f"DELETE FROM auth.user_tokens WHERE user_id IN ({uid_in});",
        f"DELETE FROM auth.user_preferences WHERE {uk_likes} OR LOWER(user_key) LIKE '%__cap_{t}_%';",
        f"DELETE FROM auth.password_reset_tokens WHERE LOWER(email) LIKE '__cap_{t}_%';",
        # Copilot / Quanta v3 memory & sessions
        f"DELETE FROM ai.copilot_messages WHERE user_id IN ({uid_in});",
        f"DELETE FROM ai.quanta_v3_flow_sessions WHERE {uk_likes} OR LOWER(user_key) LIKE '%__cap_{t}_%';",
        f"DELETE FROM ai.quanta_v3_working_memory WHERE {uk_likes} OR LOWER(user_key) LIKE '%__cap_{t}_%';",
    ]


def build_extra_global_cleanup_stmts() -> List[str]:
    return [
        "DELETE FROM social.forum_posts WHERE id LIKE 'post-cap-%' OR author_email LIKE '%@cap-pw.local' OR author_email LIKE '%@cap-pw.vnu.edu.vn' OR payload::text LIKE '%__CAP_%';",
        "DELETE FROM support.support_attachments WHERE ticket_id IN (SELECT id FROM support.support_tickets WHERE id LIKE 'tkt-cap-%' OR user_id LIKE 'usr-cap-%' OR user_email LIKE '%@cap-pw.local' OR user_email LIKE '%@cap-pw.vnu.edu.vn' OR subject LIKE '__CAP_%');",
        "DELETE FROM support.support_feedbacks WHERE user_id LIKE 'usr-cap-%' OR ticket_id IN (SELECT id FROM support.support_tickets WHERE id LIKE 'tkt-cap-%' OR user_id LIKE 'usr-cap-%' OR user_email LIKE '%@cap-pw.local' OR user_email LIKE '%@cap-pw.vnu.edu.vn' OR subject LIKE '__CAP_%');",
        "DELETE FROM support.support_ticket_messages WHERE sender_id LIKE 'usr-cap-%' OR ticket_id IN (SELECT id FROM support.support_tickets WHERE id LIKE 'tkt-cap-%' OR user_id LIKE 'usr-cap-%' OR user_email LIKE '%@cap-pw.local' OR user_email LIKE '%@cap-pw.vnu.edu.vn' OR subject LIKE '__CAP_%');",
        "DELETE FROM support.support_tickets WHERE id LIKE 'tkt-cap-%' OR user_id LIKE 'usr-cap-%' OR user_email LIKE '%@cap-pw.local' OR user_email LIKE '%@cap-pw.vnu.edu.vn' OR subject LIKE '__CAP_%';",
        "DELETE FROM payments.orders WHERE id LIKE 'ord-cap-%' OR user_id LIKE 'usr-cap-%' OR user_email LIKE '%@cap-pw.local' OR user_email LIKE '%@cap-pw.vnu.edu.vn';",
        "DELETE FROM auth.user_tokens WHERE user_id LIKE 'usr-cap-%' OR user_id IN (SELECT id FROM auth.users WHERE email LIKE '%@cap-pw.local' OR email LIKE '%@cap-pw.vnu.edu.vn');",
        "DELETE FROM auth.user_preferences WHERE LOWER(user_key) LIKE '%usr-cap-%' OR LOWER(user_key) LIKE '%@cap-pw.local%' OR LOWER(user_key) LIKE '%@cap-pw.vnu.edu.vn%';",
        "DELETE FROM auth.password_reset_tokens WHERE LOWER(email) LIKE '%@cap-pw.local' OR LOWER(email) LIKE '%@cap-pw.vnu.edu.vn';",
        "DELETE FROM ai.copilot_messages WHERE user_id LIKE 'usr-cap-%' OR user_id IN (SELECT id FROM auth.users WHERE email LIKE '%@cap-pw.local' OR email LIKE '%@cap-pw.vnu.edu.vn');",
        "DELETE FROM ai.quanta_v3_flow_sessions WHERE LOWER(user_key) LIKE '%usr-cap-%' OR LOWER(user_key) LIKE '%@cap-pw.local%' OR LOWER(user_key) LIKE '%@cap-pw.vnu.edu.vn%';",
        "DELETE FROM ai.quanta_v3_working_memory WHERE LOWER(user_key) LIKE '%usr-cap-%' OR LOWER(user_key) LIKE '%@cap-pw.local%' OR LOWER(user_key) LIKE '%@cap-pw.vnu.edu.vn%';",
    ]


def verify_extra_global_cleanup_zero() -> bool:
    checks = [
        "SELECT COUNT(*) FROM social.forum_posts WHERE id LIKE 'post-cap-%' OR author_email LIKE '%@cap-pw.local' OR author_email LIKE '%@cap-pw.vnu.edu.vn' OR payload::text LIKE '%__CAP_%';",
        "SELECT COUNT(*) FROM support.support_tickets WHERE id LIKE 'tkt-cap-%' OR user_id LIKE 'usr-cap-%' OR user_email LIKE '%@cap-pw.local' OR user_email LIKE '%@cap-pw.vnu.edu.vn' OR subject LIKE '__CAP_%';",
        "SELECT COUNT(*) FROM support.support_ticket_messages WHERE sender_id LIKE 'usr-cap-%';",
        "SELECT COUNT(*) FROM support.support_feedbacks WHERE user_id LIKE 'usr-cap-%';",
        "SELECT COUNT(*) FROM payments.orders WHERE id LIKE 'ord-cap-%' OR user_id LIKE 'usr-cap-%' OR user_email LIKE '%@cap-pw.local' OR user_email LIKE '%@cap-pw.vnu.edu.vn';",
        "SELECT COUNT(*) FROM auth.user_tokens WHERE user_id LIKE 'usr-cap-%';",
        "SELECT COUNT(*) FROM auth.user_preferences WHERE LOWER(user_key) LIKE '%usr-cap-%' OR LOWER(user_key) LIKE '%@cap-pw.vnu.edu.vn%';",
        "SELECT COUNT(*) FROM auth.password_reset_tokens WHERE LOWER(email) LIKE '%@cap-pw.vnu.edu.vn';",
        "SELECT COUNT(*) FROM ai.copilot_messages WHERE user_id LIKE 'usr-cap-%';",
        "SELECT COUNT(*) FROM ai.quanta_v3_flow_sessions WHERE LOWER(user_key) LIKE '%usr-cap-%' OR LOWER(user_key) LIKE '%@cap-pw.vnu.edu.vn%';",
        "SELECT COUNT(*) FROM ai.quanta_v3_working_memory WHERE LOWER(user_key) LIKE '%usr-cap-%' OR LOWER(user_key) LIKE '%@cap-pw.vnu.edu.vn%';",
    ]
    ok = True
    for sql in checks:
        chk = pg_exec(sql)
        if chk.returncode != 0 or chk.stdout.strip() != "0":
            print(f"[EXTRA_CLEANUP_VERIFY_FAIL] {sql[:90]} -> {chk.stdout.strip()} {chk.stderr.strip()}")
            ok = False
    return ok
