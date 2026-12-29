# -*- coding: utf-8 -*-
"""Self-service account deletion and PII anonymization (Nghị định 13/2023/NĐ-CP)."""

from __future__ import annotations

import hashlib
import logging
import sys
from datetime import timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

try:
    from jose import jwt
except ImportError:
    import jwt

from ..auth_profiles import _resolve_user_from_token_payload
from ..auth_security import _is_token_blocked_by_barrier, check_user_lock_or_raise, verify_password
from ..database import get_db
from ..models import PasswordResetTokenDB, UserDB, UserRoleProfileDB, UserTokenDB

logger = logging.getLogger("auth-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


class SelfDeleteAccountRequest(BaseModel):
    confirm_email: str
    password: Optional[str] = None
    reason: Optional[str] = None


def _is_sso_only_user(user: UserDB) -> bool:
    provider = (getattr(user, "auth_provider", "local") or "local").strip().lower()
    uid = str(getattr(user, "id", "") or "")
    return provider in ("google", "moodle", "sso") or uid.startswith("usr-mdl-")


def _is_sso_device_info(device_info: Optional[str]) -> bool:
    dev = str(device_info or "").strip().lower()
    return dev == "google_oauth2" or dev.startswith("moodle") or dev.startswith("sso")


def _is_sso_authenticated_session(db: Session, user_id: str, payload: dict) -> bool:
    sid = str(payload.get("sid") or "").strip()
    if not sid:
        return False
    tok = db.execute(
        select(UserTokenDB).filter_by(user_id=user_id, session_id=sid, revoked=False)
    ).scalars().first()
    if not tok:
        return False
    dev = str(getattr(tok, "device_info", "") or "").strip()
    if _is_sso_device_info(dev):
        return True
    if dev.lower() == "web_rotated":
        session_tokens = db.execute(
            select(UserTokenDB).filter_by(user_id=user_id, session_id=sid)
        ).scalars().all()
        return any(_is_sso_device_info(getattr(t, "device_info", "")) for t in session_tokens)
    return False


@router.delete("/me")
@router.delete("/auth/me")
def self_delete_account(
    req: SelfDeleteAccountRequest,
    token: Optional[str] = Depends(_main().oauth2_scheme),
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    """Tự xóa tài khoản và ẩn danh toàn bộ PII cho chính người dùng đang đăng nhập (chống IDOR)."""
    raw_token = token
    if not raw_token and authorization:
        auth_str = authorization.strip()
        raw_token = auth_str[7:].strip() if auth_str.lower().startswith("bearer ") else auth_str
    if not raw_token or raw_token.startswith("mock-jwt-"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập hợp lệ để thực hiện xóa tài khoản.",
        )

    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    if _main().cache.is_token_revoked(token_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập đã bị thu hồi. Vui lòng đăng nhập lại.",
        )

    try:
        payload = jwt.decode(raw_token, _main().SECRET_KEY, algorithms=[_main().ALGORITHM])
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập không hợp lệ hoặc đã hết hạn.",
        )

    user = _resolve_user_from_token_payload(db, payload)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Không tìm thấy tài khoản tương ứng với phiên hiện tại.",
        )
    if _is_token_blocked_by_barrier(user, payload):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập này đã bị thu hồi từ thiết bị khác. Vui lòng đăng nhập lại.",
        )
    check_user_lock_or_raise(user, db)

    role_lower = (getattr(user, "role", "") or "").strip().lower()
    old_email_lower = (getattr(user, "email", "") or "").strip().lower()
    if role_lower in ("admin", "super_admin") or old_email_lower == "quizgen.ai.team@gmail.com":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tài khoản Quản trị viên hệ thống không thể tự xóa.",
        )

    if (req.confirm_email or "").strip().lower() != old_email_lower:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email xác nhận không khớp với tài khoản hiện tại.",
        )

    is_sso_verified = _is_sso_only_user(user) or _is_sso_authenticated_session(db, user.id, payload)
    provided_pw = req.password or ""
    if not is_sso_verified:
        if not provided_pw or not verify_password(provided_pw, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Mật khẩu hiện tại không chính xác.",
            )
    elif provided_pw and not verify_password(provided_pw, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mật khẩu hiện tại không chính xác.",
        )

    now_ts = int(_main().time.time())
    now_utc = _main().datetime.now(timezone.utc).replace(tzinfo=None)
    user_id = user.id

    try:
        all_tokens = db.execute(select(UserTokenDB).filter_by(user_id=user_id, revoked=False)).scalars().all()
        for tok in all_tokens:
            tok.revoked = True
            _main().cache.revoke_token(tok.token_hash, ttl=_main().REFRESH_TOKEN_EXPIRE_DAYS * 86400)

        _main().cache.revoke_token(token_hash, ttl=_main().ACCESS_TOKEN_EXPIRE_MINUTES * 60)

        if old_email_lower:
            db.execute(
                delete(PasswordResetTokenDB).where(func.lower(PasswordResetTokenDB.email) == old_email_lower)
            )

        user.session_revoked_before = now_ts
        user.active_keep_sid = ""
        _main().cache.set_user_session_barrier(
            user_id,
            revoked_before=now_ts,
            keep_sid="",
            ttl=max(_main().ACCESS_TOKEN_EXPIRE_MINUTES * 60 + 3600, 86400),
        )

        # Ẩn danh toàn bộ thông tin định danh cá nhân (PII) trên bảng users
        user.email = f"deleted_{user_id}_{now_ts}@anonymized.local"
        user.full_name = "Tài khoản đã xóa"
        user.academic_title = ""
        user.staff_id = ""
        user.academic_position = ""
        user.university = ""
        user.faculty = ""
        user.department = ""
        user.phone_number = ""
        user.office_room = ""
        user.primary_subjects = ""
        user.research_interests = ""
        user.bio = ""
        user.avatar_url = None
        user.google_id = None
        user.proof_file_url = None
        user.proof_file_name = None
        user.proof_note = None
        user.password_hash = "DELETED_SELF"
        user.is_active = False
        user.status = "deleted"
        user.deleted_at = now_utc
        user.deleted_by = "self"
        user.delete_reason = (req.reason or "Người dùng tự yêu cầu xóa tài khoản").strip()[:500]
        user.updated_at = now_utc

        # Ẩn danh toàn bộ hồ sơ tách biệt theo vai trò (staff / student)
        role_profiles = db.execute(select(UserRoleProfileDB).filter_by(user_id=user_id)).scalars().all()
        for prof in role_profiles:
            prof.full_name = "Tài khoản đã xóa"
            prof.academic_title = ""
            prof.staff_id = ""
            prof.academic_position = ""
            prof.university = ""
            prof.faculty = ""
            prof.department = ""
            prof.phone_number = ""
            prof.office_room = ""
            prof.primary_subjects = ""
            prof.research_interests = ""
            prof.bio = ""
            prof.avatar_url = None
            prof.updated_at = now_utc

        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        logger.error("[AUTH SELF-DELETE ERROR] user_id=%s err=%s", user_id, type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Không thể hoàn tất yêu cầu xóa tài khoản lúc này. Vui lòng thử lại sau.",
        )

    try:
        import os

        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from shared.moodle_connection_store import delete_moodle_connection_cross_service

        delete_moodle_connection_cross_service(user_id)
    except Exception as exc:
        logger.debug("[AUTH SELF-DELETE] Skipped Moodle connection cleanup: %s", type(exc).__name__)

    logger.info("[AUTH SELF-DELETE] Account anonymized: user_id=%s", user_id)
    return {
        "status": "deleted",
        "message": "Tài khoản và thông tin cá nhân đã được ẩn danh thành công.",
    }
