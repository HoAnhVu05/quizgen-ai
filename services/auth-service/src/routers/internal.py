# -*- coding: utf-8 -*-
"""Internal service-to-service user resolution and directory endpoints."""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..auth_profiles import _get_role_profile
from ..auth_security import _require_internal_auth_caller
from ..database import get_db
from ..models import UserDB, UserRoleProfileDB, get_portal_scope_for_role

logger = logging.getLogger("auth-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


def _find_real_user_by_cand(db: Session, cand: str) -> Optional[UserDB]:
    clean = (cand or "").strip()
    if not clean:
        return None
    if "@" in clean:
        u = db.execute(select(UserDB).filter(func.lower(UserDB.email) == clean.lower())).scalar_one_or_none()
        if u:
            return u
    u = db.execute(select(UserDB).filter_by(id=clean)).scalar_one_or_none()
    if u:
        return u
    prof = db.execute(select(UserRoleProfileDB).filter_by(scoped_user_id=clean)).scalar_one_or_none()
    if prof:
        return db.execute(select(UserDB).filter_by(id=prof.user_id)).scalar_one_or_none()
    return None


@router.get("/internal/users/resolve")
@router.get("/auth/internal/users/resolve")
def internal_resolve_user(
    user_id: Optional[str] = Query(None),
    email: Optional[str] = Query(None),
    identifier: Optional[str] = Query(None),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    db: Session = Depends(get_db),
):
    """Tra cứu user thật trong auth.db theo user_id/email/scoped_user_id (KHÔNG tạo user ma is_invited)."""
    _require_internal_auth_caller(x_internal_gateway_secret, x_forwarded_host, x_user_role, authorization)

    user: Optional[UserDB] = None
    for cand in (user_id, email, identifier):
        if cand and cand.strip():
            user = _find_real_user_by_cand(db, cand)
            if user:
                break

    if not user or getattr(user, "status", "active") == "deleted":
        return {"exists": False, "user": None}

    active_scope = get_portal_scope_for_role(getattr(user, "role", "lecturer"))
    prof = _get_role_profile(db, user, active_scope)
    src = prof if prof is not None else user
    effective_id = prof.scoped_user_id if prof is not None else user.id
    owner_ids: List[str] = []
    for cand_oid in (
        effective_id,
        user.id,
        (user.email or "").strip().lower(),
        "lec-001" if user.id == "usr-lec-001" else "",
    ):
        if cand_oid and cand_oid not in owner_ids:
            owner_ids.append(cand_oid)

    exp_val = getattr(user, "plan_expires_at", None)
    exp_iso = exp_val.isoformat() if isinstance(exp_val, datetime) else (str(exp_val) if exp_val else None)
    plan_tier = getattr(user, "plan_tier", "free") or "free"
    full_name = getattr(src, "full_name", None) or ""
    acad_title = getattr(src, "academic_title", None) or ""

    return {
        "exists": True,
        "user": {
            "id": effective_id,
            "account_id": user.id,
            "owner_ids": owner_ids,
            "email": user.email,
            "fullName": full_name,
            "full_name": full_name,
            "academicTitle": acad_title,
            "academic_title": acad_title,
            "role": user.role or "lecturer",
            "planTier": plan_tier,
            "plan_tier": plan_tier,
            "planExpiresAt": exp_iso,
            "plan_expires_at": exp_iso,
            "university": getattr(src, "university", None) or "",
            "faculty": getattr(src, "faculty", None) or "",
            "department": getattr(src, "department", None) or "",
            "isActive": bool(user.is_active if user.is_active is not None else True),
            "status": getattr(user, "status", None) or "active",
        },
    }


@router.get("/internal/users/directory")
@router.get("/auth/internal/users/directory")
def internal_users_directory(
    q: str = Query(""),
    role: Optional[str] = Query(None),
    limit: int = Query(200, ge=1, le=500),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    db: Session = Depends(get_db),
):
    """Danh bạ giảng viên nội bộ đầy đủ trường faculty/department/university cho Q-Group & ai-service."""
    _require_internal_auth_caller(x_internal_gateway_secret, x_forwarded_host, x_user_role, authorization)
    clean_q = (q or "").strip().lower()
    role_filter = (role or "").strip().lower()

    stmt = select(UserDB)
    if clean_q:
        stmt = stmt.where(
            or_(
                func.lower(UserDB.email).like(f"%{clean_q}%"),
                func.lower(UserDB.full_name).like(f"%{clean_q}%"),
                func.lower(UserDB.department).like(f"%{clean_q}%"),
                func.lower(UserDB.faculty).like(f"%{clean_q}%"),
                func.lower(UserDB.university).like(f"%{clean_q}%"),
            )
        )
    users = db.execute(stmt.limit(limit * 2)).scalars().all()
    items = []
    for u in users:
        if getattr(u, "status", "active") == "deleted":
            continue
        u_role = (u.role or "lecturer").strip().lower()
        if role_filter == "staff" and u_role not in ("lecturer", "head_of_department"):
            continue
        if role_filter == "student" and u_role != "student":
            continue
        items.append(
            {
                "id": u.id,
                "account_id": u.id,
                "email": u.email,
                "fullName": u.full_name or "",
                "full_name": u.full_name or "",
                "academicTitle": getattr(u, "academic_title", None) or "",
                "academic_title": getattr(u, "academic_title", None) or "",
                "faculty": getattr(u, "faculty", None) or "",
                "department": getattr(u, "department", None) or "",
                "university": getattr(u, "university", None) or "",
                "role": u.role or "lecturer",
                "is_active": bool(u.is_active if u.is_active is not None else True),
            }
        )
        if len(items) >= limit:
            break
    return {"users": items}
