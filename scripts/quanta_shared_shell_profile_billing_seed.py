# -*- coding: utf-8 -*-
"""
Đợt 8 — Seed & Cleanup cô lập cho shard `shared_shell_profile_billing` (`s9`).
Chỉ thao tác dữ liệu tag `s9` / `@cap-pw.vnu.edu.vn`. Tuyệt đối không đụng user thật.
"""

from __future__ import annotations

import json
import time
from typing import Dict

from quanta_dot5b_seed import pg_exec

S9_TAG = "s9"
S9_PREFIX = "__CAP_S9_"
S9_LEC_ID = "usr-cap-s9-lec"
S9_LEC_EMAIL = "__cap_s9_lec@cap-pw.vnu.edu.vn"
S9_PEER_ID = "usr-cap-s9-peer"
S9_PEER_EMAIL = "__cap_s9_peer@cap-pw.vnu.edu.vn"
S9_PEER_NAME = "__CAP_S9_PEER__"
S9_FORUM_POST_ID = "post-cap-s9-peer-01"
S9_QGROUP_ID = "qg-cap-s9-peer-dm"
S9_COMPLETED_ORDER_ID = "ord-cap-s9-completed"
S9_COMPLETED_ORDER_CODE = "CAPS9DONE01"


def _sql_esc(s: str) -> str:
    return str(s).replace("'", "''")


def seed_s9_peer_user() -> Dict[str, str]:
    """Tạo giảng viên tổng hợp `usr-cap-s9-peer` (copy password_hash trong SQL, 0 hardcode)."""
    sql = f"""
    INSERT INTO auth.users (
      id, email, password_hash, full_name, academic_title, university, department,
      role, is_active, status, verification_status
    )
    SELECT
      '{S9_PEER_ID}', '{S9_PEER_EMAIL}', src.password_hash, '{S9_PEER_NAME}',
      'ThS.', 'ĐH Kiểm Thử S9', 'Bộ môn Kỹ thuật Phần mềm',
      'lecturer', true, 'active', 'approved'
    FROM auth.users src
    WHERE src.email = 'lecturer@vnu.edu.vn'
    ON CONFLICT (id) DO UPDATE SET
      email = EXCLUDED.email,
      full_name = EXCLUDED.full_name,
      role = 'lecturer',
      is_active = true,
      status = 'active',
      verification_status = 'approved';
    """
    r = pg_exec(sql)
    if r.returncode != 0:
        raise RuntimeError(f"seed_s9_peer_user failed: {r.stderr.strip()}")
    return {"id": S9_PEER_ID, "email": S9_PEER_EMAIL, "name": S9_PEER_NAME}


def seed_s9_forum_post() -> str:
    """Seed 1 bài viết diễn đàn của peer tổng hợp để test hồ sơ công khai S9."""
    now_ms = int(time.time() * 1000)
    payload = {
        "id": S9_FORUM_POST_ID,
        "title": f"{S9_PREFIX} Bài thảo luận kiểm thử hồ sơ công khai",
        "content": f"{S9_PREFIX} Nội dung kiểm thử cô lập shard s9.",
        "category": "Kinh nghiệm giảng dạy",
        "authorEmail": S9_PEER_EMAIL,
        "authorName": S9_PEER_NAME,
        "authorRole": "lecturer",
        "authorTitle": "ThS.",
        "likes": 1,
        "likedBy": [],
        "comments": [],
        "createdAt": "Vừa xong",
        "createdAtMs": now_ms,
    }
    pj = _sql_esc(json.dumps(payload, ensure_ascii=False))
    sql = f"""
    INSERT INTO social.forum_posts (id, author_email, category, created_at_ms, payload)
    VALUES ('{S9_FORUM_POST_ID}', '{S9_PEER_EMAIL}', 'Kinh nghiệm giảng dạy', {now_ms}, '{pj}'::jsonb)
    ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload, updated_at = NOW();
    """
    r = pg_exec(sql)
    if r.returncode != 0:
        raise RuntimeError(f"seed_s9_forum_post failed: {r.stderr.strip()}")
    return S9_FORUM_POST_ID


def seed_s9_peer_qgroup_dm(owner_email: str, owner_name: str) -> str:
    """Seed 1 kênh chat 1-1 giả định giữa S9 và S9 peer để test trạng thái đã kết bạn / hủy kết bạn."""
    now_ms = int(time.time() * 1000)
    payload = {
        "id": S9_QGROUP_ID,
        "code": "CAPS9DM",
        "name": S9_PEER_NAME,
        "description": f"{S9_PREFIX} Kênh DM tạm test PublicProfile",
        "type": "direct",
        "isDirect": True,
        "isStudyChannel": False,
        "isUnfriended": False,
        "ownerEmail": owner_email,
        "ownerName": owner_name,
        "directPartnerEmail": S9_PEER_EMAIL,
        "directPartnerName": S9_PEER_NAME,
        "members": [owner_email, S9_PEER_EMAIL],
        "pinnedBy": [],
        "messages": [],
    }
    pj = _sql_esc(json.dumps(payload, ensure_ascii=False))
    sql = f"""
    INSERT INTO social.qgroups (id, code, is_direct, owner_email, direct_partner_email, updated_at_ms, payload)
    VALUES ('{S9_QGROUP_ID}', 'CAPS9DM', true, '{_sql_esc(owner_email)}', '{S9_PEER_EMAIL}', {now_ms}, '{pj}'::jsonb)
    ON CONFLICT (id) DO UPDATE SET payload = EXCLUDED.payload, updated_at_ms = EXCLUDED.updated_at_ms, updated_at = NOW();
    """
    r = pg_exec(sql)
    if r.returncode != 0:
        raise RuntimeError(f"seed_s9_peer_qgroup_dm failed: {r.stderr.strip()}")
    return S9_QGROUP_ID


def seed_s9_completed_order(user_id: str, user_email: str, user_name: str) -> str:
    """Seed 1 đơn COMPLETED của riêng S9 để test tab lọc lịch sử thanh toán (không đổi subscription)."""
    sql = f"""
    INSERT INTO payments.orders (
      id, order_code, user_id, user_email, user_name,
      plan_id, plan_code, plan_name, amount_vnd, original_amount_vnd,
      payment_method, status, transfer_content,
      bank_name, bank_account, bank_account_name,
      paid_at, created_at, expires_at
    ) VALUES (
      '{S9_COMPLETED_ORDER_ID}', '{S9_COMPLETED_ORDER_CODE}',
      '{_sql_esc(user_id)}', '{_sql_esc(user_email)}', '{_sql_esc(user_name)}',
      'plan_pro_monthly', 'PRO_MONTH', 'Gói PRO Giảng Viên (Tháng)', 2000, 2000,
      'VIETQR', 'COMPLETED', '{S9_PREFIX}TEST',
      'TPBank', '0000000000', 'QUIZGEN TEST',
      NOW(), NOW(), NOW() + INTERVAL '15 minutes'
    )
    ON CONFLICT (id) DO UPDATE SET status = 'COMPLETED', paid_at = NOW();
    """
    r = pg_exec(sql)
    if r.returncode != 0:
        raise RuntimeError(f"seed_s9_completed_order failed: {r.stderr.strip()}")
    return S9_COMPLETED_ORDER_ID


def cleanup_s9_friend_state() -> None:
    """Xóa friend_requests và DM tạm giữa S9 và peer."""
    stmts = [
        f"DELETE FROM social.friend_requests WHERE sender_email IN ('{S9_LEC_EMAIL}', '{S9_PEER_EMAIL}') OR receiver_email IN ('{S9_LEC_EMAIL}', '{S9_PEER_EMAIL}');",
        f"DELETE FROM social.qgroups WHERE id = '{S9_QGROUP_ID}';",
    ]
    for s in stmts:
        pg_exec(s)


def cleanup_s9_orders() -> None:
    """Xóa toàn bộ đơn hàng thanh toán test của riêng S9."""
    pg_exec(f"DELETE FROM payments.orders WHERE id LIKE 'ord-cap-s9-%' OR user_id = '{S9_LEC_ID}' OR user_email = '{S9_LEC_EMAIL}';")


def cleanup_s9_extra() -> bool:
    """Dọn sạch dữ liệu phụ do suite `s9` tạo thêm (không đụng shard khác hay user thật)."""
    stmts = [
        f"DELETE FROM social.friend_requests WHERE sender_email IN ('{S9_LEC_EMAIL}', '{S9_PEER_EMAIL}') OR receiver_email IN ('{S9_LEC_EMAIL}', '{S9_PEER_EMAIL}');",
        f"DELETE FROM social.forum_posts WHERE id = '{S9_FORUM_POST_ID}' OR author_email = '{S9_PEER_EMAIL}';",
        f"DELETE FROM social.qgroups WHERE id = '{S9_QGROUP_ID}' OR owner_email = '{S9_PEER_EMAIL}' OR direct_partner_email = '{S9_PEER_EMAIL}';",
        f"DELETE FROM payments.orders WHERE id LIKE 'ord-cap-s9-%' OR user_id IN ('{S9_LEC_ID}', '{S9_PEER_ID}') OR user_email IN ('{S9_LEC_EMAIL}', '{S9_PEER_EMAIL}');",
        f"DELETE FROM auth.user_tokens WHERE user_id = '{S9_PEER_ID}';",
        f"DELETE FROM auth.users WHERE id = '{S9_PEER_ID}';",
        # Reset synthetic S9 profile fields to clean baseline so re-runs are deterministic
        f"UPDATE auth.users SET full_name = '__CAP_S9_LEC__', academic_title = 'TS.', university = 'ĐH Kiểm Thử', department = 'CNTT', avatar_url = NULL, bio = NULL, phone_number = NULL, office_room = NULL, staff_id = NULL, academic_position = NULL, faculty = NULL, primary_subjects = NULL, research_interests = NULL WHERE id = '{S9_LEC_ID}';",
    ]
    ok = True
    for sql in stmts:
        res = pg_exec(sql)
        if res.returncode != 0:
            print(f"[S9_EXTRA_CLEANUP_ERR] {sql[:90]} -> {res.stderr.strip()}")
            ok = False
    return ok
