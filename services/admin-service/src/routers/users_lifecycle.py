# -*- coding: utf-8 -*-
"""Admin user soft-delete, restore, and full-details routes."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import AdminAuditLogDB
from ..shared import ROOT_ADMIN_EMAIL, get_auth_connection, is_postgres_active
from .users_helpers import _auto_unlock_expired_users, _ensure_user_columns

router = APIRouter()

@router.delete("/users/{user_id}")
def delete_user_endpoint(
    user_id: str,
    reason: Optional[str] = Query(None),
    actor_email: Optional[str] = Query(None),
    permanent: bool = Query(False),
    db: Session = Depends(get_db),
):
    """Xóa mềm (mặc định -> Thùng rác) hoặc xóa vĩnh viễn tài khoản khỏi database khi permanent=true."""
    clean_actor = (actor_email or "").strip().lower() or ROOT_ADMIN_EMAIL
    clean_reason = (reason or "").strip() or "Quản trị viên đưa tài khoản vào Thùng rác lưu trữ"
    now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")

    with get_auth_connection() as conn:
        _ensure_user_columns(conn)
        user = conn.execute("SELECT id, email, status, full_name FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")

        if (user["email"] or "").lower() == ROOT_ADMIN_EMAIL:
            raise HTTPException(status_code=400, detail="Không thể xóa tài khoản Quản trị viên Tối cao.")

        user_email = user["email"]
        if permanent:
            if user["status"] != "deleted":
                raise HTTPException(
                    status_code=400,
                    detail="Chỉ có thể xóa vĩnh viễn tài khoản đã nằm trong Thùng rác."
                )
            conn.execute("DELETE FROM user_tokens WHERE user_id = ?", (user_id,))
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
            conn.commit()
        else:
            if user["status"] == "deleted":
                return {
                    "status": "success",
                    "softDeleted": True,
                    "userId": user_id,
                    "message": f"Tài khoản {user_email} hiện đã nằm trong Thùng rác.",
                }

            conn.execute(
                """UPDATE users SET
                   status = 'deleted',
                   is_active = FALSE,
                   deleted_at = ?,
                   deleted_by = ?,
                   delete_reason = ?,
                   updated_at = ?
                   WHERE id = ?""",
                (now_str, clean_actor, clean_reason, now_str, user_id),
            )
            conn.execute("UPDATE user_tokens SET revoked = TRUE WHERE user_id = ?", (user_id,))
            conn.commit()

    if permanent:
        db.add(AdminAuditLogDB(
            actor_email=clean_actor,
            action="ADMIN_PERMANENT_DELETE_USER",
            detail=f"Đã xóa vĩnh viễn tài khoản {user_email} (ID: {user_id}) khỏi cơ sở dữ liệu auth.",
            severity="critical"
        ))
        db.commit()

        return {
            "status": "success",
            "permanentDeleted": True,
            "userId": user_id,
            "message": f"Đã xóa vĩnh viễn tài khoản {user_email} khỏi cơ sở dữ liệu. Email này có thể đăng ký lại như mới."
        }

    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_SOFT_DELETE_USER",
        detail=f"Xóa mềm (đưa vào Thùng rác) tài khoản {user_email} (ID: {user_id}). Lý do: {clean_reason}. Toàn bộ dữ liệu được bảo lưu để khôi phục.",
        severity="warning"
    ))
    db.commit()

    return {
        "status": "success",
        "softDeleted": True,
        "userId": user_id,
        "deletedAt": now_str,
        "message": f"Đã chuyển tài khoản {user_email} vào Thùng rác (toàn bộ dữ liệu được bảo lưu và có thể khôi phục)."
    }

@router.post("/users/{user_id}/restore")
def restore_user_endpoint(
    user_id: str,
    payload: Optional[Dict[str, Any]] = None,
    db: Session = Depends(get_db),
):
    """Khôi phục tài khoản người dùng từ Thùng rác (Soft Delete -> Active), giữ nguyên mật khẩu và dữ liệu đa dịch vụ."""
    clean_actor = ((payload or {}).get("actor_email") or "").strip().lower() or ROOT_ADMIN_EMAIL
    now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")

    with get_auth_connection() as conn:
        _ensure_user_columns(conn)
        user = conn.execute("SELECT id, email, status FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng để khôi phục.")

        user_email = user["email"]
        conn.execute(
            """UPDATE users SET
               status = 'active',
               is_active = TRUE,
               deleted_at = NULL,
               deleted_by = NULL,
               delete_reason = NULL,
               lock_type = NULL,
               lock_reason = NULL,
               locked_until = NULL,
               locked_at = NULL,
               updated_at = ?
               WHERE id = ?""",
            (now_str, user_id),
        )
        conn.commit()

    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_RESTORE_USER",
        detail=f"Quản trị viên đã khôi phục tài khoản {user_email} (ID: {user_id}) từ Thùng rác về trạng thái Hoạt động.",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "restored": True,
        "userId": user_id,
        "message": f"Đã khôi phục tài khoản {user_email} cùng toàn bộ dữ liệu thành công."
    }
