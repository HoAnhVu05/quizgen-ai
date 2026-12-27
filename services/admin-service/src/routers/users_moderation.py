# -*- coding: utf-8 -*-
"""Admin user lock, unlock, password reset, role update, and proof review routes."""

from __future__ import annotations

import os
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from ..auth import get_current_admin
from ..database import SessionLocal, get_db
from ..models import AdminAuditLogDB, AdminConfigDB
from ..shared import (
    AUTH_DB_PATH,
    ROOT_ADMIN_EMAIL,
    SERVICES_CONFIG,
    AdminResetPasswordRequest,
    LockUserRequest,
    UpdateUserRoleRequest,
    get_auth_connection,
    get_from_analytics_cache,
    is_postgres_active,
    set_to_analytics_cache,
)
from .users_helpers import (
    _auto_unlock_expired_users,
    _clear_user_upload_guard_state,
    _ensure_user_columns,
    _normalize_locked_until_utc,
    _sync_role_profiles_on_switch,
)

router = APIRouter()

@router.post("/users/{user_id}/lock")
def lock_user_endpoint(user_id: str, req: LockUserRequest, db: Session = Depends(get_db)):
    """
    Quản trị viên khóa tài khoản:
    - Loại khóa: 'temporary' (tạm khóa có ngày giờ) hoặc 'permanent' (khóa vĩnh viễn)
    - Nhập lý do bắt buộc
    - Lập tức thu hồi phiên đăng nhập để tài khoản bị khóa bị đăng xuất ngay lập tức
    """
    if not req.lock_reason or not req.lock_reason.strip():
        raise HTTPException(status_code=400, detail="Vui lòng nhập lý do khóa tài khoản.")

    with get_auth_connection() as conn:
        user = conn.execute("SELECT id, email, role, status FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
        if user["status"] == "deleted":
            raise HTTPException(status_code=400, detail="Tài khoản đang ở trong Thùng rác (đã xóa mềm). Vui lòng khôi phục trước khi khóa/mở khóa.")

        if user["email"] == "quizgen.ai.team@gmail.com":
            raise HTTPException(status_code=400, detail="Không thể khóa Super Admin hệ thống.")

        now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
        locked_until_str = None
        if req.lock_type == "temporary":
            if not req.locked_until or not req.locked_until.strip():
                raise HTTPException(status_code=400, detail="Vui lòng chọn thời gian tự động mở khóa cho hình thức tạm khóa.")
            locked_until_str = _normalize_locked_until_utc(req.locked_until)

        # 1. Cập nhật trạng thái khóa
        conn.execute(
            """UPDATE users SET 
               status = 'locked', 
               is_active = FALSE, 
               lock_type = ?, 
               lock_reason = ?, 
               locked_until = ?, 
               locked_at = ?,
               updated_at = ?
               WHERE id = ?""",
            (req.lock_type, req.lock_reason.strip(), locked_until_str, now_str, now_str, user_id)
        )

        # 2. Thu hồi toàn bộ token của tài khoản để kích hoạt đăng xuất lập tức
        conn.execute("UPDATE user_tokens SET revoked = TRUE WHERE user_id = ?", (user_id,))
        conn.commit()

        user_email = user["email"]

    lock_label = "Tạm khóa" if req.lock_type == "temporary" else "Khóa vĩnh viễn"
    if locked_until_str:
        vn_until = (datetime.strptime(locked_until_str, "%Y-%m-%d %H:%M:%S") + timedelta(hours=7)).strftime("%H:%M %d/%m/%Y")
        time_label = f" đến {vn_until} (giờ VN)"
    else:
        time_label = ""
    log_detail = f"Quản trị viên đã {lock_label} tài khoản {user_email}{time_label}. Lý do: {req.lock_reason.strip()}."

    db.add(AdminAuditLogDB(
        actor_email="quizgen.ai.team@gmail.com",
        action="ADMIN_LOCK_USER",
        detail=log_detail,
        severity="critical"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã {lock_label.lower()} tài khoản {user_email} thành công.",
        "userId": user_id,
        "lockType": req.lock_type,
        "lockReason": req.lock_reason,
        "lockedUntil": locked_until_str
    }


@router.post("/users/{user_id}/unlock")
def unlock_user_endpoint(user_id: str, db: Session = Depends(get_db)):
    """Quản trị viên mở khóa tài khoản bất cứ lúc nào"""
    with get_auth_connection() as conn:
        user = conn.execute("SELECT id, email, status FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
        if user["status"] == "deleted":
            raise HTTPException(status_code=400, detail="Tài khoản đang ở trong Thùng rác (đã xóa mềm). Hãy dùng chức năng Khôi phục thay vì Mở khóa.")

        now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """UPDATE users SET 
               status = 'active', 
               is_active = TRUE, 
               lock_type = NULL, 
               lock_reason = NULL, 
               locked_until = NULL, 
               locked_at = NULL,
               updated_at = ?
               WHERE id = ?""",
            (now_str, user_id)
        )
        conn.commit()
        user_email = user["email"]

    _clear_user_upload_guard_state([user_id])

    db.add(AdminAuditLogDB(
        actor_email="quizgen.ai.team@gmail.com",
        action="ADMIN_UNLOCK_USER",
        detail=f"Quản trị viên đã mở khóa khôi phục quyền truy cập cho tài khoản {user_email}.",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã mở khóa tài khoản {user_email} thành công.",
        "userId": user_id
    }

@router.post("/users/{user_id}/reset-password")
@router.post("/admin/users/{user_id}/reset-password")
def reset_user_password_endpoint(user_id: str, req: AdminResetPasswordRequest, db: Session = Depends(get_db)):
    """
    Đặt lại mật khẩu tùy biến cho người dùng (hoặc chính tài khoản Quản trị viên)
    và tùy chọn đăng xuất tài khoản khỏi tất cả các thiết bị khác.
    """
    if not req.new_password or len(req.new_password.strip()) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mật khẩu mới phải có độ dài tối thiểu 6 ký tự."
        )

    clean_actor = (req.actor_email or "").strip().lower()
    clean_target = user_id.strip()

    with get_auth_connection() as conn:
        user = conn.execute("SELECT id, email, role, full_name, status FROM users WHERE id = ?", (clean_target,)).fetchone()
        if not user:
            user = conn.execute("SELECT id, email, role, full_name, status FROM users WHERE lower(email) = ?", (clean_target.lower(),)).fetchone()
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy tài khoản người dùng.")
        if user["status"] == "deleted":
            raise HTTPException(status_code=400, detail="Tài khoản đang ở trong Thùng rác (đã xóa mềm). Vui lòng khôi phục trước khi đặt lại mật khẩu.")

        actual_user_id = user["id"]
        target_email = user["email"]
        target_role = user["role"]

        # Mã hóa mật khẩu bằng bcrypt
        import bcrypt
        pwd_bytes = req.new_password.strip().encode('utf-8')[:72]
        pwd_hash = bcrypt.hashpw(pwd_bytes, bcrypt.gensalt()).decode('utf-8')
        now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")

        conn.execute(
            "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
            (pwd_hash, now_str, actual_user_id)
        )

        revoked_sessions_count = 0
        if req.revoke_other_sessions:
            current_rf_hash = None
            if req.current_refresh_token and req.current_refresh_token.strip():
                import hashlib
                current_rf_hash = hashlib.sha256(req.current_refresh_token.strip().encode()).hexdigest()

            if current_rf_hash:
                cursor = conn.execute(
                    "UPDATE user_tokens SET revoked = TRUE WHERE user_id = ? AND token_hash != ? AND revoked = FALSE",
                    (actual_user_id, current_rf_hash)
                )
            else:
                cursor = conn.execute(
                    "UPDATE user_tokens SET revoked = TRUE WHERE user_id = ? AND revoked = FALSE",
                    (actual_user_id,)
                )
            revoked_sessions_count = cursor.rowcount if cursor else 0

        conn.commit()

    # Ghi nhận vào Security Audit Log
    revoke_note = f" (Đã thu hồi {revoked_sessions_count} phiên thiết bị khác)" if req.revoke_other_sessions else " (Không thu hồi phiên)"
    is_self = (clean_actor and clean_actor == target_email.lower())
    actor_label = "Chính Admin" if is_self else f"Quản trị viên ({clean_actor or 'quizgen.ai.team@gmail.com'})"

    db.add(AdminAuditLogDB(
        actor_email=clean_actor or "quizgen.ai.team@gmail.com",
        action="ADMIN_RESET_PASSWORD",
        detail=f"{actor_label} đã đặt lại mật khẩu cho tài khoản {target_email}{revoke_note}.",
        severity="critical" if target_role == "admin" else "warning"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã đặt lại mật khẩu thành công cho tài khoản {target_email}." + (f" Đã đăng xuất khỏi {revoked_sessions_count} phiên thiết bị khác." if req.revoke_other_sessions else ""),
        "userId": actual_user_id,
        "email": target_email,
        "revokedSessionsCount": revoked_sessions_count
    }

@router.put("/users/{user_id}/role")
def update_user_role_endpoint(user_id: str, req: UpdateUserRoleRequest, db: Session = Depends(get_db)):
    """Nâng / Hạ quyền vai trò (Admin, Trưởng bộ môn, Giảng viên) trực tiếp trong auth.db"""
    clean_actor = (req.actor_email or "").strip().lower()
    raw_role = (req.role or "").strip().lower()
    role_map = {
        "lecturer": "lecturer",
        "giảng viên": "lecturer",
        "giang vien": "lecturer",
        "head_of_department": "head_of_department",
        "hod": "head_of_department",
        "trưởng bộ môn": "head_of_department",
        "truong bo mon": "head_of_department",
        "student": "student",
        "học sinh / sinh viên": "student",
        "hoc sinh / sinh vien": "student",
        "hssv": "student",
        "hs/sv": "student",
        "sinh viên": "student",
        "học sinh": "student",
        "admin": "admin",
        "quản trị viên": "admin",
        "quan tri vien": "admin",
    }
    norm_role = role_map.get(raw_role, raw_role)
    if norm_role not in ("lecturer", "head_of_department", "admin", "student"):
        raise HTTPException(status_code=400, detail=f"Vai trò không hợp lệ: {req.role}")
    req.role = norm_role

    with get_auth_connection() as conn:
        user = conn.execute("SELECT id, email, role, status FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")
        if user["status"] == "deleted":
            raise HTTPException(status_code=400, detail="Tài khoản đang ở trong Thùng rác (đã xóa mềm). Vui lòng khôi phục trước khi thay đổi vai trò.")

        user_email = user["email"].strip().lower()

        # Không thể hạ quyền Quản trị viên tối cao (quizgen.ai.team@gmail.com)
        if user_email == ROOT_ADMIN_EMAIL and req.role != "admin":
            raise HTTPException(status_code=400, detail="Không thể hạ quyền Quản trị viên tối cao.")

        # Quy tắc bảo mật: Chỉ Quản trị viên chính gốc mới được cấp vai trò Admin
        if req.role == "admin" and clean_actor != ROOT_ADMIN_EMAIL:
            raise HTTPException(
                status_code=403,
                detail="Chỉ tài khoản Quản trị viên chính gốc (quizgen.ai.team@gmail.com) mới có quyền cấp vai trò Quản trị viên (Admin)."
            )

        # Quy tắc bảo mật: Tài khoản được cấp quyền Admin không được phép thay đổi vai trò của Admin khác
        if user["role"] == "admin" and clean_actor != ROOT_ADMIN_EMAIL and user_email != clean_actor:
            raise HTTPException(
                status_code=403,
                detail="Chỉ Quản trị viên chính gốc mới có quyền thay đổi vai trò của Quản trị viên khác."
            )

        old_role = user["role"]
        now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
        _sync_role_profiles_on_switch(conn, user_id, old_role, req.role, now_str)
        revoke_ts = int(time.time())
        conn.execute(
            "UPDATE users SET role = ?, session_revoked_before = ?, updated_at = ? WHERE id = ?",
            (req.role, revoke_ts, now_str, user_id),
        )
        conn.commit()

    db.add(AdminAuditLogDB(
        actor_email=clean_actor or ROOT_ADMIN_EMAIL,
        action="ADMIN_UPDATE_USER_ROLE",
        detail=f"Thay đổi phân quyền tài khoản {user_email} từ '{old_role}' sang '{req.role}' (Bởi: {clean_actor or ROOT_ADMIN_EMAIL}).",
        severity="warning" if req.role == "admin" else "info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã cập nhật vai trò cho {user_email} thành {req.role}.",
        "userId": user_id,
        "newRole": req.role
    }


@router.post("/users/{user_id}/review-proof")
@router.post("/admin/users/{user_id}/review-proof")
def review_lecturer_proof(user_id: str, req: Dict[str, Any], db: Session = Depends(get_db)):
    """Admin phê duyệt hoặc từ chối hồ sơ minh chứng Giảng viên."""
    action = str(req.get("action") or "").strip().lower()
    reason = str(req.get("reason") or "").strip()
    clean_actor = str(req.get("actor_email") or ROOT_ADMIN_EMAIL).strip().lower()
    if action not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Hành động phải là 'approve' hoặc 'reject'.")

    with get_auth_connection() as conn:
        _ensure_user_columns(conn)
        user = conn.execute("SELECT id, email, full_name, role, status FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản cần duyệt.")
        now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
        if action == "approve":
            conn.execute(
                """UPDATE users
                   SET status = 'active', is_active = TRUE, verification_status = 'approved',
                       reject_reason = NULL, reviewed_by = ?, reviewed_at = ?, updated_at = ?
                   WHERE id = ?""",
                (clean_actor, now_str, now_str, user_id),
            )
            _sync_role_profiles_on_switch(conn, user_id, user["role"] or "lecturer", "lecturer", now_str)
        else:
            if not reason:
                reason = "Minh chứng chưa rõ ràng hoặc chưa hợp lệ."
            conn.execute(
                """UPDATE users
                   SET status = 'rejected', verification_status = 'rejected',
                       reject_reason = ?, reviewed_by = ?, reviewed_at = ?, updated_at = ?
                   WHERE id = ?""",
                (reason, clean_actor, now_str, now_str, user_id),
            )
        conn.commit()
        user_email = user["email"]

    db.add(AdminAuditLogDB(
        actor_email=clean_actor or ROOT_ADMIN_EMAIL,
        action="ADMIN_APPROVE_LECTURER_PROOF" if action == "approve" else "ADMIN_REJECT_LECTURER_PROOF",
        detail=f"{'Phê duyệt' if action == 'approve' else 'Từ chối'} minh chứng Giảng viên cho {user_email}. {reason}".strip(),
        severity="info" if action == "approve" else "warning",
    ))
    db.commit()
    return {
        "status": "success",
        "action": action,
        "message": f"Đã {'phê duyệt' if action == 'approve' else 'từ chối'} hồ sơ minh chứng cho {user_email}.",
    }
