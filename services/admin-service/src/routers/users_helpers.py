# -*- coding: utf-8 -*-
"""Admin users schema migration, role profile sync, auto-unlock, and plan helpers."""

from __future__ import annotations

import os
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from fastapi import HTTPException

from ..shared import AUTH_DB_PATH, DOC_DB_PATH, PAYMENT_DB_PATH, SERVICES_CONFIG, get_doc_connection, is_postgres_active

def _ensure_user_columns(conn):
    """Đảm bảo bảng users có đủ các cột gói cước và xóa mềm (an toàn transaction cho cả PostgreSQL và SQLite)."""
    try:
        if is_postgres_active():
            existing_cols = {
                str(r[0]).lower()
                for r in conn.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = 'users'"
                ).fetchall()
            }
        else:
            existing_cols = {str(r[1]).lower() for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        existing_cols = set()

    for col in [
        "plan_tier VARCHAR(30) DEFAULT 'free'",
        "plan_expires_at TIMESTAMP",
        "custom_quota_exams INTEGER",
        "custom_quota_storage_mb INTEGER",
        "deleted_at TIMESTAMP",
        "deleted_by VARCHAR(100)",
        "delete_reason TEXT",
        "verification_status VARCHAR(30) DEFAULT 'approved'",
        "proof_file_url TEXT",
        "proof_file_name VARCHAR(255)",
        "proof_note TEXT",
        "reject_reason TEXT",
        "reviewed_by VARCHAR(100)",
        "reviewed_at TIMESTAMP",
    ]:
        col_name = col.split()[0].lower()
        if existing_cols and col_name in existing_cols:
            continue
        try:
            conn.execute(f"ALTER TABLE users ADD COLUMN {col}")
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass

    try:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS user_role_profiles (
                id VARCHAR(64) PRIMARY KEY,
                user_id VARCHAR(50) NOT NULL,
                portal_scope VARCHAR(20) NOT NULL,
                scoped_user_id VARCHAR(64) UNIQUE NOT NULL,
                full_name VARCHAR(100) NOT NULL DEFAULT '',
                academic_title VARCHAR(20) DEFAULT '',
                staff_id VARCHAR(60) DEFAULT '',
                academic_position VARCHAR(120) DEFAULT '',
                university VARCHAR(150) NOT NULL DEFAULT '',
                faculty VARCHAR(160) DEFAULT '',
                department VARCHAR(150) NOT NULL DEFAULT '',
                phone_number VARCHAR(32) DEFAULT '',
                office_room VARCHAR(80) DEFAULT '',
                primary_subjects VARCHAR(240) DEFAULT '',
                research_interests VARCHAR(300) DEFAULT '',
                bio TEXT DEFAULT '',
                avatar_url TEXT,
                created_at TIMESTAMP,
                updated_at TIMESTAMP
            )"""
        )
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass


_ROLE_PROFILE_FIELDS = (
    "full_name",
    "academic_title",
    "staff_id",
    "academic_position",
    "university",
    "faculty",
    "department",
    "phone_number",
    "office_room",
    "primary_subjects",
    "research_interests",
    "bio",
    "avatar_url",
)


def _sync_role_profiles_on_switch(conn, user_id: str, old_role: str, new_role: str, now_str: str) -> None:
    """Bảo toàn hồ sơ tư cách cũ và nạp/khởi tạo lười hồ sơ tư cách mới hoàn toàn độc lập."""
    _ensure_user_columns(conn)
    old_scope = "student" if (old_role or "").strip().lower() == "student" else "staff"
    new_scope = "student" if (new_role or "").strip().lower() == "student" else "staff"

    row = conn.execute(
        "SELECT id, full_name, academic_title, staff_id, academic_position, university, faculty, department, "
        "phone_number, office_room, primary_subjects, research_interests, bio, avatar_url "
        "FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if not row:
        return

    # 1. Lưu snapshot hồ sơ của tư cách cũ trước khi chuyển
    old_prof = conn.execute(
        "SELECT id FROM user_role_profiles WHERE user_id = ? AND portal_scope = ?",
        (user_id, old_scope),
    ).fetchone()
    if old_prof:
        conn.execute(
            "UPDATE user_role_profiles SET full_name=?, academic_title=?, staff_id=?, academic_position=?, "
            "university=?, faculty=?, department=?, phone_number=?, office_room=?, primary_subjects=?, "
            "research_interests=?, bio=?, avatar_url=?, updated_at=? WHERE id=?",
            (
                row["full_name"] or "",
                row["academic_title"] or "",
                row["staff_id"] or "",
                row["academic_position"] or "",
                row["university"] or "",
                row["faculty"] or "",
                row["department"] or "",
                row["phone_number"] or "",
                row["office_room"] or "",
                row["primary_subjects"] or "",
                row["research_interests"] or "",
                row["bio"] or "",
                row["avatar_url"] or "",
                now_str,
                old_prof["id"],
            ),
        )
    else:
        conn.execute(
            "INSERT INTO user_role_profiles (id, user_id, portal_scope, scoped_user_id, full_name, academic_title, "
            "staff_id, academic_position, university, faculty, department, phone_number, office_room, "
            "primary_subjects, research_interests, bio, avatar_url, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                f"prof-{user_id}-{old_scope}"[:64],
                user_id,
                old_scope,
                user_id,
                row["full_name"] or "",
                row["academic_title"] or "",
                row["staff_id"] or "",
                row["academic_position"] or "",
                row["university"] or "",
                row["faculty"] or "",
                row["department"] or "",
                row["phone_number"] or "",
                row["office_room"] or "",
                row["primary_subjects"] or "",
                row["research_interests"] or "",
                row["bio"] or "",
                row["avatar_url"] or "",
                now_str,
                now_str,
            ),
        )

    if old_scope == new_scope:
        return

    # 2. Nạp hoặc khởi tạo lười hồ sơ tư cách mới với scoped_user_id tách biệt hoàn toàn
    new_prof = conn.execute(
        "SELECT full_name, academic_title, staff_id, academic_position, university, faculty, department, "
        "phone_number, office_room, primary_subjects, research_interests, bio, avatar_url "
        "FROM user_role_profiles WHERE user_id = ? AND portal_scope = ?",
        (user_id, new_scope),
    ).fetchone()
    if new_prof:
        target_vals = dict(new_prof)
    else:
        suffix = "__stu" if new_scope == "student" else "__staff"
        target_vals = {
            "full_name": row["full_name"] or "",
            "academic_title": "Sinh viên" if new_scope == "student" else "TS.",
            "staff_id": "",
            "academic_position": "",
            "university": row["university"] or "",
            "faculty": "",
            "department": "",
            "phone_number": "",
            "office_room": "",
            "primary_subjects": "",
            "research_interests": "",
            "bio": "",
            "avatar_url": "",
        }
        conn.execute(
            "INSERT INTO user_role_profiles (id, user_id, portal_scope, scoped_user_id, full_name, academic_title, "
            "staff_id, academic_position, university, faculty, department, phone_number, office_room, "
            "primary_subjects, research_interests, bio, avatar_url, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                f"prof-{user_id}-{new_scope}"[:64],
                user_id,
                new_scope,
                f"{user_id}{suffix}"[:64],
                target_vals["full_name"],
                target_vals["academic_title"],
                "",
                "",
                target_vals["university"],
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                "",
                now_str,
                now_str,
            ),
        )

    # 3. Chiếu hồ sơ mới lên users để giao diện và truy vấn tương thích ngược hiển thị đúng tư cách mới
    conn.execute(
        "UPDATE users SET full_name=?, academic_title=?, staff_id=?, academic_position=?, university=?, "
        "faculty=?, department=?, phone_number=?, office_room=?, primary_subjects=?, research_interests=?, "
        "bio=?, avatar_url=?, updated_at=? WHERE id=?",
        (
            target_vals.get("full_name") or "",
            target_vals.get("academic_title") or "",
            target_vals.get("staff_id") or "",
            target_vals.get("academic_position") or "",
            target_vals.get("university") or "",
            target_vals.get("faculty") or "",
            target_vals.get("department") or "",
            target_vals.get("phone_number") or "",
            target_vals.get("office_room") or "",
            target_vals.get("primary_subjects") or "",
            target_vals.get("research_interests") or "",
            target_vals.get("bio") or "",
            target_vals.get("avatar_url") or "",
            now_str,
            user_id,
        ),
    )


def _auto_unlock_expired_users(conn) -> None:
    """Tự động mở khóa các tài khoản tạm khóa đã hết hạn trong auth.db (so sánh chuẩn UTC)."""
    now_iso = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    rows = conn.execute(
        "SELECT id, locked_until FROM users WHERE lock_type='temporary' AND locked_until IS NOT NULL AND COALESCE(status, 'active') != 'deleted' AND (status='locked' OR is_active=FALSE)"
    ).fetchall()
    for row in rows:
        raw_until = str(row["locked_until"] or "").strip()
        if not raw_until:
            continue
        norm_until = raw_until.replace("T", " ").rstrip("Z")[:19]
        if norm_until <= now_iso:
            conn.execute(
                """UPDATE users SET
                   status='active', is_active=TRUE, lock_type=NULL, lock_reason=NULL,
                   locked_until=NULL, locked_at=NULL, updated_at=?
                   WHERE id=?""",
                (now_iso, row["id"]),
            )
    conn.commit()


def _normalize_locked_until_utc(raw_val: Optional[str]) -> Optional[str]:
    """Chuẩn hóa chuỗi locked_until từ client về định dạng UTC 'YYYY-MM-DD HH:MM:SS' và kiểm tra phải ở tương lai."""
    if not raw_val or not raw_val.strip():
        return None
    cleaned = raw_val.strip()
    try:
        iso = cleaned.replace(" ", "T")
        if iso.endswith("Z"):
            iso = iso[:-1] + "+00:00"
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    except Exception:
        raise HTTPException(status_code=400, detail="Định dạng thời gian mở khóa không hợp lệ.")
    if dt <= datetime.now(timezone.utc).replace(tzinfo=None):
        raise HTTPException(status_code=400, detail="Thời gian tự động mở khóa phải lớn hơn thời điểm hiện tại.")
    return dt.strftime("%Y-%m-%d %H:%M:%S")



def _clear_user_upload_guard_state(user_ids: List[str]) -> None:
    """Dọn sạch Redis upload_cooldown + auth:session_barrier và đánh dấu đã xử lý các Strike 24h trong document_abuse_logs."""
    clean_ids = [str(uid).strip() for uid in (user_ids or []) if str(uid).strip()]
    if not clean_ids:
        return

    # 1. Xóa Redis upload_cooldown & auth:session_barrier
    try:
        import redis
        redis_url = os.getenv("REDIS_URL")
        if redis_url:
            r_client = redis.from_url(redis_url, decode_responses=True, socket_connect_timeout=1.5, socket_timeout=1.5)
        else:
            r_client = redis.Redis(
                host=os.getenv("REDIS_HOST", "localhost"),
                port=int(os.getenv("REDIS_PORT", "6379")),
                db=int(os.getenv("REDIS_DB", "0")),
                password=os.getenv("REDIS_PASSWORD") or None,
                decode_responses=True,
                socket_connect_timeout=1.5,
                socket_timeout=1.5,
            )
        keys_to_del: List[str] = []
        for uid in clean_ids:
            keys_to_del.append(f"upload_cooldown:{uid}")
            keys_to_del.append(f"auth:session_barrier:{uid}")
        if keys_to_del:
            r_client.delete(*keys_to_del)
    except Exception:
        pass

    # 2. Đánh dấu các bản ghi document_abuse_logs unresolved là resolved = 1
    try:
        with get_doc_connection() as d_conn:
            for uid in clean_ids:
                d_conn.execute(
                    "UPDATE document_abuse_logs SET resolved = 1 WHERE user_id = ? AND resolved = 0",
                    (uid,),
                )
            d_conn.commit()
    except Exception:
        pass



def _normalize_granted_plan_tier(raw_plan: Optional[str]) -> str:
    raw = (raw_plan or "FREE").strip().upper()
    if raw in ["PRO", "STANDARD", "PRO_MONTH"]:
        return "PRO_MONTH"
    if raw in ["PRO_YEAR", "YEAR"]:
        return "PRO_YEAR"
    if raw == "ENTERPRISE":
        return "ENTERPRISE"
    if raw == "FREE":
        return "FREE"
    import re as _re
    if _re.fullmatch(r"[A-Z0-9_-]{2,40}", raw):
        return raw
    return "FREE"
