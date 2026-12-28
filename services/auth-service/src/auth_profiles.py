# -*- coding: utf-8 -*-
"""Role profile isolation and user serialization helpers for auth-service."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import UserDB, UserRoleProfileDB, get_portal_scope_for_role

PROFILE_COPY_FIELDS = (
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


def _get_role_profile(db: Optional[Session], user: UserDB, portal_scope: Optional[str] = None) -> Optional[UserRoleProfileDB]:
    """Đọc hồ sơ theo tư cách (chỉ đọc, không tự tạo hồ sơ cho tư cách còn lại)."""
    if db is None or not getattr(user, "id", None):
        return None
    scope = portal_scope or get_portal_scope_for_role(getattr(user, "role", "lecturer"))
    try:
        return (
            db.execute(
                select(UserRoleProfileDB).filter_by(user_id=user.id, portal_scope=scope)
            )
            .scalars()
            .first()
        )
    except Exception:
        return None


def _ensure_role_profile(
    db: Optional[Session],
    user: UserDB,
    portal_scope: Optional[str] = None,
    *,
    commit: bool = False,
) -> Optional[UserRoleProfileDB]:
    """Khởi tạo lười (Lazy Creation) đúng 1 hồ sơ tương ứng tư cách được cấp; hồ sơ còn lại luôn độc lập."""
    if db is None or not getattr(user, "id", None):
        return None
    scope = portal_scope or get_portal_scope_for_role(getattr(user, "role", "lecturer"))
    existing = _get_role_profile(db, user, scope)
    if existing:
        return existing

    try:
        other_profiles = (
            db.execute(select(UserRoleProfileDB).filter_by(user_id=user.id))
            .scalars()
            .all()
        )
    except Exception:
        return None

    is_first_profile = len(other_profiles) == 0
    if is_first_profile:
        scoped_uid = user.id
        profile_kwargs = {f: getattr(user, f, None) for f in PROFILE_COPY_FIELDS}
    else:
        suffix = "__stu" if scope == "student" else "__staff"
        scoped_uid = f"{user.id}{suffix}"[:64]
        profile_kwargs = {
            "full_name": (user.full_name or "").strip(),
            "academic_title": "Sinh viên" if scope == "student" else "TS.",
            "staff_id": "",
            "academic_position": "",
            "university": (user.university or "").strip(),
            "faculty": "",
            "department": "",
            "phone_number": "",
            "office_room": "",
            "primary_subjects": "",
            "research_interests": "",
            "bio": "",
            "avatar_url": "",
        }

    prof = UserRoleProfileDB(
        id=f"prof-{user.id}-{scope}"[:64],
        user_id=user.id,
        portal_scope=scope,
        scoped_user_id=scoped_uid,
        full_name=profile_kwargs.get("full_name") or "",
        academic_title=profile_kwargs.get("academic_title") or "",
        staff_id=profile_kwargs.get("staff_id") or "",
        academic_position=profile_kwargs.get("academic_position") or "",
        university=profile_kwargs.get("university") or "",
        faculty=profile_kwargs.get("faculty") or "",
        department=profile_kwargs.get("department") or "",
        phone_number=profile_kwargs.get("phone_number") or "",
        office_room=profile_kwargs.get("office_room") or "",
        primary_subjects=profile_kwargs.get("primary_subjects") or "",
        research_interests=profile_kwargs.get("research_interests") or "",
        bio=profile_kwargs.get("bio") or "",
        avatar_url=profile_kwargs.get("avatar_url") or "",
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db.add(prof)
    db.flush()
    if commit:
        db.commit()
        db.refresh(prof)
    return prof


def _apply_profile_to_user_mirror(user: UserDB, profile: UserRoleProfileDB) -> None:
    """Đồng bộ cột hiển thị trên users khớp với hồ sơ tư cách đang kích hoạt (chỉ để các truy vấn cũ đọc đúng)."""
    for f in PROFILE_COPY_FIELDS:
        setattr(user, f, getattr(profile, f, None))


def _resolve_user_from_token_payload(db: Session, payload: dict) -> Optional[UserDB]:
    account_id = str(payload.get("account_id") or "").strip()
    if account_id:
        u = db.execute(select(UserDB).filter_by(id=account_id)).scalar_one_or_none()
        if u:
            return u
    email_or_sub = str(payload.get("email") or payload.get("sub") or "").strip().lower()
    if email_or_sub and "@" in email_or_sub:
        u = db.execute(select(UserDB).filter(func.lower(UserDB.email) == email_or_sub)).scalar_one_or_none()
        if u:
            return u
    uid = str(payload.get("id") or payload.get("user_id") or "").strip()
    if uid:
        u = db.execute(select(UserDB).filter_by(id=uid)).scalar_one_or_none()
        if u:
            return u
        prof = db.execute(select(UserRoleProfileDB).filter_by(scoped_user_id=uid)).scalar_one_or_none()
        if prof:
            return db.execute(select(UserDB).filter_by(id=prof.user_id)).scalar_one_or_none()
    return None


def serialize_user(user: UserDB, db: Optional[Session] = None) -> dict:
    """Chuẩn hóa dữ liệu người dùng theo đúng hồ sơ của tư cách hiện hành (staff vs student)."""
    active_scope = get_portal_scope_for_role(getattr(user, "role", "lecturer"))
    profile = _ensure_role_profile(db, user, active_scope, commit=True) if db is not None else None
    src = profile if profile is not None else user
    effective_id = profile.scoped_user_id if profile is not None else user.id

    full_name = getattr(src, "full_name", None) or ""
    university = getattr(src, "university", None) or ""
    department = getattr(src, "department", None) or ""
    has_info = bool(
        full_name and
        full_name.strip() and
        full_name.strip() != "Chưa cập nhật" and
        university and
        university.strip() and
        department and
        department.strip()
    )
    return {
        "id": effective_id,
        "account_id": user.id,
        "portal_scope": active_scope,
        "email": user.email,
        "full_name": full_name,
        "academic_title": getattr(src, "academic_title", None) if getattr(src, "academic_title", None) is not None else "",
        "staff_id": getattr(src, "staff_id", None) or "",
        "academic_position": getattr(src, "academic_position", None) or "",
        "university": university,
        "faculty": getattr(src, "faculty", None) or "",
        "department": department,
        "phone_number": getattr(src, "phone_number", None) or "",
        "office_room": getattr(src, "office_room", None) or "",
        "primary_subjects": getattr(src, "primary_subjects", None) or "",
        "research_interests": getattr(src, "research_interests", None) or "",
        "bio": getattr(src, "bio", None) or "",
        "role": user.role or "lecturer",
        "auth_provider": getattr(user, "auth_provider", None) or "local",
        "is_active": user.is_active if user.is_active is not None else True,
        "status": getattr(user, "status", None) or ("active" if getattr(user, "is_active", True) else "locked"),
        "lock_type": getattr(user, "lock_type", None),
        "lock_reason": getattr(user, "lock_reason", None),
        "locked_until": getattr(user, "locked_until", None),
        "locked_at": getattr(user, "locked_at", None),
        "deleted_at": getattr(user, "deleted_at", None),
        "plan_tier": getattr(user, "plan_tier", "free") or "free",
        "plan_expires_at": getattr(user, "plan_expires_at", None),
        "custom_quota_exams": getattr(user, "custom_quota_exams", None),
        "custom_quota_storage_mb": getattr(user, "custom_quota_storage_mb", None),
        "avatar_url": getattr(src, "avatar_url", None) or "",
        "profile_completed": has_info,
        "created_at": user.created_at or datetime.now(timezone.utc).replace(tzinfo=None)
    }
