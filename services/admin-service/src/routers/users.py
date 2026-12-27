# -*- coding: utf-8 -*-
"""Admin users router facade (list/create + moderation, plans/bulk, lifecycle sub-routers)."""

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
    CreateUserRequest,
    get_auth_connection,
    is_postgres_active,
)
from .users_helpers import (
    _auto_unlock_expired_users,
    _clear_user_upload_guard_state,
    _ensure_user_columns,
    _normalize_granted_plan_tier,
    _normalize_locked_until_utc,
    _sync_role_profiles_on_switch,
)
from . import (
    users_bulk as _bulk,
    users_details as _details,
    users_lifecycle as _lifecycle,
    users_moderation as _moderation,
    users_plans as _plans,
)

router = APIRouter()

@router.get("/users")
def list_real_users(
    role: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None)
):
    """Lấy danh sách người dùng thực tế 100% từ auth.db kèm trạng thái khóa / xóa mềm chi tiết"""
    with get_auth_connection() as conn:
        _auto_unlock_expired_users(conn)

        _ensure_user_columns(conn)

        sql = "SELECT id, email, full_name, academic_title, university, department, role, is_active, status, lock_type, lock_reason, locked_until, locked_at, deleted_at, deleted_by, delete_reason, created_at, plan_tier, plan_expires_at, custom_quota_exams, custom_quota_storage_mb, verification_status, proof_file_url, proof_file_name, proof_note, reject_reason FROM users WHERE 1=1"
        params = []

        if role and role != "all":
            sql += " AND role = ?"
            params.append(role)
        if status and status != "all":
            if status == "deleted":
                sql += " AND status = 'deleted'"
            elif status == "pending_approval":
                sql += " AND (status = 'pending_approval' OR verification_status = 'pending')"
            elif status == "locked":
                sql += " AND COALESCE(status, 'active') != 'deleted' AND (status = 'locked' OR is_active = FALSE)"
            else:
                sql += " AND (status = 'active' OR status IS NULL) AND is_active = TRUE"
        if search:
            s = f"%{search.strip()}%"
            sql += " AND (full_name LIKE ? OR email LIKE ? OR department LIKE ?)"
            params.extend([s, s, s])

        sql += " ORDER BY created_at DESC"
        rows = conn.execute(sql, params).fetchall()

        role_labels = {
            "admin": "Quản trị Hệ thống",
            "head_of_department": "Trưởng bộ môn",
            "lecturer": "Giảng viên",
            "student": "Học sinh / Sinh viên",
        }

        result = []
        for r in rows:
            u_status = r["status"] or ("active" if r["is_active"] else "locked")
            u_role = r["role"] or "lecturer"
            result.append({
                "id": r["id"],
                "email": r["email"],
                "fullName": r["full_name"],
                "academicTitle": r["academic_title"] or ("Sinh viên" if u_role == "student" else "TS."),
                "university": r["university"] or "Trường Đại học Giao thông Vận tải TP.HCM (UTH)",
                "department": r["department"] or "Khoa Công nghệ Thông tin",
                "role": u_role,
                "roleLabel": role_labels.get(u_role, "Giảng viên"),
                "status": u_status,
                "isActive": bool(r["is_active"]),
                "lockType": r["lock_type"],
                "lockReason": r["lock_reason"],
                "lockedUntil": r["locked_until"],
                "lockedAt": r["locked_at"],
                "deletedAt": r["deleted_at"],
                "deletedBy": r["deleted_by"],
                "deleteReason": r["delete_reason"],
                "createdAt": r["created_at"] or "Chưa rõ",
                "planTier": r["plan_tier"] or "free",
                "planExpiresAt": r["plan_expires_at"],
                "customQuotaExams": r["custom_quota_exams"],
                "customQuotaStorageMb": r["custom_quota_storage_mb"],
                "verificationStatus": r["verification_status"] or "approved",
                "proofFileUrl": r["proof_file_url"] or "",
                "proofFileName": r["proof_file_name"] or "",
                "proofNote": r["proof_note"] or "",
                "rejectReason": r["reject_reason"] or "",
            })
        return result

@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_real_user(req: CreateUserRequest, db: Session = Depends(get_db)):
    """Tạo tài khoản người dùng thực tế trực tiếp vào auth.db"""
    clean_email = req.email.strip().lower()
    clean_actor = (req.actor_email or "").strip().lower()

    if req.role == "admin" and clean_actor != ROOT_ADMIN_EMAIL:
        raise HTTPException(
            status_code=403,
            detail="Chỉ tài khoản Quản trị viên chính gốc (quizgen.ai.team@gmail.com) mới có quyền khởi tạo tài khoản vai trò Admin."
        )

    with get_auth_connection() as conn:
        _ensure_user_columns(conn)
        existing = conn.execute("SELECT id, status FROM users WHERE lower(email) = ?", (clean_email,)).fetchone()
        if existing:
            if existing["status"] == "deleted":
                raise HTTPException(
                    status_code=400,
                    detail="Email này thuộc tài khoản đã bị xóa mềm và đang nằm trong Thùng rác. Vui lòng vào mục 'Đã xóa (Thùng rác)' để Khôi phục tài khoản cùng toàn bộ dữ liệu cũ."
                )
            raise HTTPException(status_code=400, detail="Tài khoản email này đã tồn tại.")

        # Mã hóa mật khẩu tạm thời
        import bcrypt
        pwd_bytes = (req.password or "Admin@123456").encode('utf-8')[:72]
        pwd_hash = bcrypt.hashpw(pwd_bytes, bcrypt.gensalt()).decode('utf-8')

        uid = f"usr-{req.role[:3]}-{int(time.time())}"
        now_str = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")

        conn.execute(
            """INSERT INTO users 
               (id, email, password_hash, full_name, academic_title, university, department, role, is_active, status, created_at, updated_at) 
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, TRUE, ?, ?, ?)""",
            (
                uid, clean_email, pwd_hash, req.full_name.strip(), req.academic_title or "TS.",
                req.university or "Trường Đại học Giao thông Vận tải TP.HCM (UTH)",
                req.department or "Khoa Công nghệ Thông tin", req.role or "lecturer",
                "active", now_str, now_str
            )
        )
        conn.commit()

    # Ghi nhận Audit Log
    db.add(AdminAuditLogDB(
        actor_email="quizgen.ai.team@gmail.com",
        action="ADMIN_CREATE_USER",
        detail=f"Quản trị viên tạo người dùng thực tế mới: {clean_email} ({req.full_name}) vai trò {req.role}.",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã khởi tạo tài khoản {clean_email} thành công.",
        "user": {
            "id": uid,
            "email": clean_email,
            "fullName": req.full_name,
            "role": req.role,
            "status": "active"
        }
    }


router.include_router(_moderation.router)
router.include_router(_plans.router)
router.include_router(_bulk.router)
router.include_router(_lifecycle.router)
router.include_router(_details.router)
