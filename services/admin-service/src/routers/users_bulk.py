# -*- coding: utf-8 -*-
"""Admin user bulk-lock, bulk-unlock, and batch import routes."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_current_admin
from ..database import get_db
from ..models import AdminAuditLogDB
from ..shared import (
    BulkLockUsersRequest,
    BulkUnlockUsersRequest,
    ImportUsersBatchRequest,
    ROOT_ADMIN_EMAIL,
    get_auth_connection,
    get_payment_connection,
    is_postgres_active,
)
from .users_helpers import (
    _clear_user_upload_guard_state,
    _ensure_user_columns,
    _normalize_granted_plan_tier,
    _normalize_locked_until_utc,
)

router = APIRouter()

@router.post("/users/bulk-lock")
@router.post("/admin/users/bulk-lock")
def bulk_lock_users_endpoint(req: BulkLockUsersRequest, db: Session = Depends(get_db)):
    """Khóa tài khoản hàng loạt và thu hồi toàn bộ token đăng nhập"""
    if not req.user_ids:
        raise HTTPException(status_code=400, detail="Danh sách người dùng không được để trống.")
    
    clean_actor = (req.actor_email or "").strip().lower() or ROOT_ADMIN_EMAIL
    now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    locked_until_str = None
    if req.lock_type == "temporary":
        if not req.locked_until or not req.locked_until.strip():
            raise HTTPException(status_code=400, detail="Vui lòng chọn thời gian tự động mở khóa cho hình thức tạm khóa.")
        locked_until_str = _normalize_locked_until_utc(req.locked_until)
    locked_emails = []

    with get_auth_connection() as conn:
        for uid in req.user_ids:
            user = conn.execute("SELECT id, email, status FROM users WHERE id = ?", (uid,)).fetchone()
            if not user or user["email"] == ROOT_ADMIN_EMAIL or user["status"] == "deleted":
                continue
            u_email = user["email"].strip().lower()
            conn.execute(
                """UPDATE users 
                   SET is_active = FALSE, status = 'locked', lock_type = ?, lock_reason = ?, locked_until = ?, locked_at = ?, updated_at = ?
                   WHERE id = ?""",
                (req.lock_type, req.lock_reason, locked_until_str, now_str, now_str, uid)
            )
            conn.execute("UPDATE user_tokens SET revoked = TRUE WHERE user_id = ?", (uid,))
            locked_emails.append(u_email)
        conn.commit()

    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_BULK_LOCK_USER",
        detail=f"Tạm khóa hàng loạt {len(locked_emails)} tài khoản. Lý do: {req.lock_reason}",
        severity="warning"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã khóa thành công {len(locked_emails)} tài khoản.",
        "lockedCount": len(locked_emails)
    }

@router.post("/users/bulk-unlock")
@router.post("/admin/users/bulk-unlock")
def bulk_unlock_users_endpoint(req: BulkUnlockUsersRequest, db: Session = Depends(get_db)):
    """Mở khóa tài khoản hàng loạt"""
    if not req.user_ids:
        raise HTTPException(status_code=400, detail="Danh sách người dùng không được để trống.")

    clean_actor = (req.actor_email or "").strip().lower() or ROOT_ADMIN_EMAIL
    now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    unlocked_emails = []
    unlocked_ids = []

    with get_auth_connection() as conn:
        for uid in req.user_ids:
            user = conn.execute("SELECT id, email, status FROM users WHERE id = ?", (uid,)).fetchone()
            if not user or user["status"] == "deleted":
                continue
            u_email = user["email"].strip().lower()
            conn.execute(
                """UPDATE users 
                   SET is_active = TRUE, status = 'active', lock_type = NULL, lock_reason = NULL, locked_until = NULL, locked_at = NULL, updated_at = ?
                   WHERE id = ?""",
                (now_str, uid)
            )
            unlocked_emails.append(u_email)
            unlocked_ids.append(uid)
        conn.commit()

    _clear_user_upload_guard_state(unlocked_ids)

    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_BULK_UNLOCK_USER",
        detail=f"Mở khóa hàng loạt cho {len(unlocked_emails)} tài khoản.",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã mở khóa thành công {len(unlocked_emails)} tài khoản.",
        "unlockedCount": len(unlocked_emails)
    }

@router.post("/users/import-batch")
@router.post("/admin/users/import-batch")
def import_users_batch_endpoint(req: ImportUsersBatchRequest, db: Session = Depends(get_db)):
    """Nạp danh sách giảng viên hàng loạt từ Excel/CSV vào auth.db"""
    if not req.users:
        raise HTTPException(status_code=400, detail="Danh sách giảng viên cần nạp không được để trống.")

    clean_actor = (req.actor_email or "").strip().lower() or ROOT_ADMIN_EMAIL
    now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)

    # Chuẩn bị mật khẩu mặc định
    import bcrypt
    default_pass = req.default_password or "Admin@123456"
    pwd_bytes = default_pass.encode('utf-8')[:72]
    default_pwd_hash = bcrypt.hashpw(pwd_bytes, bcrypt.gensalt()).decode('utf-8')

    results = []
    imported_users = []

    with get_auth_connection() as conn:
        # Lấy toàn bộ email hiện có để so sánh
        existing_rows = conn.execute("SELECT email FROM users").fetchall()
        existing_emails = {r["email"].strip().lower() for r in existing_rows if r["email"]}

        batch_emails_seen = set()

        for item in req.users:
            email_clean = (item.email or "").strip().lower()
            if not email_clean or "@" not in email_clean:
                results.append({"email": item.email, "status": "failed", "reason": "Địa chỉ email không hợp lệ"})
                continue

            if email_clean in existing_emails or email_clean in batch_emails_seen:
                results.append({"email": email_clean, "status": "skipped", "reason": "Tài khoản email này đã tồn tại trên hệ thống"})
                continue

            batch_emails_seen.add(email_clean)

            # Phân quyền & gói cước
            u_role = item.role if item.role in ["lecturer", "head_of_department", "admin"] else "lecturer"
            if u_role == "admin" and clean_actor != ROOT_ADMIN_EMAIL:
                u_role = "lecturer"  # Chỉ root admin mới được nạp admin

            norm_tier = _normalize_granted_plan_tier(item.plan_tier or req.default_plan_tier or "FREE")

            uid = f"usr-{u_role[:3]}-{uuid.uuid4().hex[:8]}"

            # Hash mật khẩu riêng nếu có chỉ định, không thì dùng default hash
            if item.password and item.password.strip():
                p_bytes = item.password.strip().encode('utf-8')[:72]
                user_pwd_hash = bcrypt.hashpw(p_bytes, bcrypt.gensalt()).decode('utf-8')
            else:
                user_pwd_hash = default_pwd_hash

            conn.execute(
                """INSERT INTO users 
                   (id, email, password_hash, full_name, academic_title, university, department, role, is_active, status, plan_tier, created_at, updated_at) 
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, TRUE, ?, ?, ?, ?)""",
                (
                    uid,
                    email_clean,
                    user_pwd_hash,
                    (item.full_name or email_clean.split("@")[0]).strip(),
                    item.academic_title or "TS.",
                    item.university or "Trường Đại học Giao thông Vận tải TP.HCM (UTH)",
                    item.department or "Khoa Công nghệ Thông tin",
                    u_role,
                    "active",
                    norm_tier,
                    now_str,
                    now_str
                )
            )

            imported_users.append({
                "id": uid,
                "email": email_clean,
                "fullName": item.full_name,
                "role": u_role,
                "planTier": norm_tier
            })
            results.append({"email": email_clean, "fullName": item.full_name, "status": "success", "userId": uid, "planTier": norm_tier})

        conn.commit()

    # Đồng bộ các user có gói trả phí sang payment.db
    paid_imported = [u for u in imported_users if u["planTier"] != "FREE"]
    if paid_imported:
        try:
            p_conn = get_payment_connection()
            if p_conn:
                p_cur = p_conn.cursor()
                for pu in paid_imported:
                    p_tier = pu["planTier"]
                    p_cur.execute("SELECT id FROM plans WHERE code = ? LIMIT 1", (p_tier,))
                    p_row = p_cur.fetchone()
                    plan_id = p_row["id"] if p_row else "plan_pro_monthly"
                    sub_id = f"sub_imp_{uuid.uuid4().hex[:12]}"
                    exp_30d = (now_dt + timedelta(days=30)).strftime("%Y-%m-%d %H:%M:%S")
                    p_cur.execute(
                        """INSERT INTO subscriptions (id, user_id, plan_id, plan_code, status, starts_at, expires_at, created_at, updated_at)
                           VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?)""",
                        (sub_id, pu["id"], plan_id, p_tier, now_str, exp_30d, now_str, now_str)
                    )
                    reset_date = (now_dt + timedelta(days=30)).strftime("%Y-%m-%d")
                    p_cur.execute(
                        """INSERT INTO user_quotas (user_id, plan_code, documents_used, questions_used_month, exams_used_month, quota_reset_date, updated_at)
                           VALUES (?, ?, 0, 0, 0, ?, ?)""",
                        (pu["id"], p_tier, reset_date, now_str)
                    )
                p_conn.commit()
                p_conn.close()
        except Exception as e:
            print(f"[ADMIN-SERVICE - WARNING] Lỗi đồng bộ import sang payment.db: {e}")

    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_IMPORT_USERS",
        detail=f"Nạp hàng loạt {len(imported_users)} tài khoản giảng viên mới từ danh sách Excel/CSV (Bỏ qua/Trùng: {len(results) - len(imported_users)}).",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Nạp thành công {len(imported_users)}/{len(req.users)} tài khoản.",
        "importedCount": len(imported_users),
        "skippedCount": len(results) - len(imported_users),
        "total": len(req.users),
        "results": results
    }
