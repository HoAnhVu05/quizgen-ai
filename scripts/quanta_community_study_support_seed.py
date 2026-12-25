# -*- coding: utf-8 -*-
"""
Đợt 7/8 — Seed & Cleanup helpers cô lập cho shard `community_study_support` (s8).
- Chỉ thao tác dữ liệu synthetic gắn tiền tố `tkt-cap-s8-` / `msg-cap-s8-` / `__CAP_S8_`.
- Tuyệt đối KHÔNG gọi `cleanup_all_cap_data()`, KHÔNG chạm user thật, KHÔNG hardcode mật khẩu.
- Tài khoản `hod` (`usr-cap-hod-lec`) được cấp phát/dọn tạm để kiểm chứng 4 nút Dashboard Trưởng bộ môn.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict

from quanta_dot5b_seed import pg_exec
from quanta_shard_isolation import cleanup_shard_only, provision_user_by_key
from quanta_shard_utils import write_sample_png

REPO_ROOT = Path(__file__).resolve().parents[1]
S8_PNG_PATH = REPO_ROOT / "scratch" / "cap_s8_support_sample.png"

S8_RESOLVED_TICKET_ID = "tkt-cap-s8-resolved"
S8_RESOLVED_TICKET_CODE = "TK-CAPS8-001"
S8_RESOLVED_MSG_ID = "msg-cap-s8-agent-1"
S8_CREATED_SUBJECT = "__CAP_S8_Loi_OMR_Kho_A4"
ORPHANED_STUDY_GROUPS_COUNT = 0


def _sql_esc(value: str) -> str:
    return str(value).replace("'", "''")


def write_s8_sample_png() -> Path:
    return write_sample_png(S8_PNG_PATH, width=32, height=32)


def cleanup_s8_support_data(user_id: str) -> bool:
    uid = _sql_esc(user_id)
    stmts = [
        f"DELETE FROM support.support_attachments WHERE ticket_id IN (SELECT id FROM support.support_tickets WHERE id LIKE 'tkt-cap-s8-%' OR user_id = '{uid}' OR subject LIKE '__CAP_S8_%');",
        f"DELETE FROM support.support_feedbacks WHERE user_id = '{uid}' OR ticket_id IN (SELECT id FROM support.support_tickets WHERE id LIKE 'tkt-cap-s8-%' OR user_id = '{uid}' OR subject LIKE '__CAP_S8_%');",
        f"DELETE FROM support.support_ticket_messages WHERE sender_id = '{uid}' OR id LIKE 'msg-cap-s8-%' OR ticket_id IN (SELECT id FROM support.support_tickets WHERE id LIKE 'tkt-cap-s8-%' OR user_id = '{uid}' OR subject LIKE '__CAP_S8_%');",
        f"DELETE FROM support.support_tickets WHERE id LIKE 'tkt-cap-s8-%' OR user_id = '{uid}' OR subject LIKE '__CAP_S8_%';",
    ]
    ok = True
    for sql in stmts:
        res = pg_exec(sql)
        if res.returncode != 0:
            ok = False
    return ok


def seed_s8_resolved_ticket(user_id: str, user_email: str, full_name: str) -> Dict[str, str]:
    """Tạo 1 phiếu hỗ trợ RESOLVED chưa có CSAT kèm 1 phản hồi kỹ sư để test reply + CSAT."""
    uid = _sql_esc(user_id)
    email = _sql_esc(user_email)
    subject = _sql_esc("__CAP_S8_Phieu_Da_Xu_Ly_Test_CSAT")
    desc = _sql_esc("__CAP_S8_ Kiểm thử luồng hội thoại 2 chiều và đánh giá CSAT 5 sao trên phiếu RESOLVED.")
    msg_body = _sql_esc(f"__CAP_S8_ Chào {full_name}, đội ngũ kỹ thuật đã khắc phục lỗi canh lề OMR A4.")

    ticket_sql = f"""
    INSERT INTO support.support_tickets (
      id, ticket_code, user_id, user_email, user_role, user_tier,
      category, priority, status, subject, description,
      sla_first_response_due, sla_resolution_due,
      first_responded_at, resolved_at, created_at, updated_at
    ) VALUES (
      '{S8_RESOLVED_TICKET_ID}', '{S8_RESOLVED_TICKET_CODE}', '{uid}', '{email}', 'LECTURER', 'FREE',
      'EXAM_EXPORT_ERROR', 'HIGH', 'RESOLVED', '{subject}', '{desc}',
      NOW() + INTERVAL '2 hours', NOW() + INTERVAL '12 hours',
      NOW() - INTERVAL '30 minutes', NOW() - INTERVAL '5 minutes',
      NOW() - INTERVAL '1 hour', NOW() - INTERVAL '5 minutes'
    )
    ON CONFLICT (id) DO UPDATE SET
      status = 'RESOLVED',
      user_id = EXCLUDED.user_id,
      user_email = EXCLUDED.user_email,
      updated_at = NOW();
    """
    r1 = pg_exec(ticket_sql)
    if r1.returncode != 0:
        raise RuntimeError(f"seed_s8_resolved_ticket failed: {r1.stderr.strip()}")

    # Đảm bảo chưa có feedback trước đó để form CSAT luôn hiển thị.
    pg_exec(f"DELETE FROM support.support_feedbacks WHERE ticket_id = '{S8_RESOLVED_TICKET_ID}';")

    msg_sql = f"""
    INSERT INTO support.support_ticket_messages (
      id, ticket_id, sender_id, sender_name, sender_role, message_body, is_internal_note, created_at
    ) VALUES (
      '{S8_RESOLVED_MSG_ID}', '{S8_RESOLVED_TICKET_ID}', 'usr-admin-support-cap',
      'Kỹ sư Hỗ trợ QuizGen', 'ADMIN', '{msg_body}', false, NOW() - INTERVAL '15 minutes'
    )
    ON CONFLICT (id) DO UPDATE SET
      message_body = EXCLUDED.message_body;
    """
    r2 = pg_exec(msg_sql)
    if r2.returncode != 0:
        raise RuntimeError(f"seed_s8_resolved_ticket message failed: {r2.stderr.strip()}")

    return {
        "ticketId": S8_RESOLVED_TICKET_ID,
        "ticketCode": S8_RESOLVED_TICKET_CODE,
        "messageId": S8_RESOLVED_MSG_ID,
    }


def count_s8_tickets(user_id: str) -> int:
    uid = _sql_esc(user_id)
    res = pg_exec(f"SELECT COUNT(*) FROM support.support_tickets WHERE user_id = '{uid}';")
    return int(res.stdout.strip()) if res.returncode == 0 and res.stdout.strip().isdigit() else 0


def count_s8_messages(ticket_id: str) -> int:
    tid = _sql_esc(ticket_id)
    res = pg_exec(f"SELECT COUNT(*) FROM support.support_ticket_messages WHERE ticket_id = '{tid}';")
    return int(res.stdout.strip()) if res.returncode == 0 and res.stdout.strip().isdigit() else 0


def count_s8_feedbacks(ticket_id: str) -> int:
    tid = _sql_esc(ticket_id)
    res = pg_exec(f"SELECT COUNT(*) FROM support.support_feedbacks WHERE ticket_id = '{tid}';")
    return int(res.stdout.strip()) if res.returncode == 0 and res.stdout.strip().isdigit() else 0


def provision_hod_for_dashboard() -> Dict[str, str]:
    """Cấp phát tạm tài khoản HOD tổng hợp (`usr-cap-hod-lec`) để kiểm chứng 4 nút Dashboard HOD."""
    return provision_user_by_key("hod")


def cleanup_hod_for_dashboard(hod_id: str) -> bool:
    return cleanup_shard_only("hod", [hod_id], remove_users=False)
