# -*- coding: utf-8 -*-
"""Forgot/reset password, Admin 2FA OTP, and Admin password reset endpoints."""

from __future__ import annotations

import hashlib
import logging
import secrets
import sys
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth_security import (
    _emit_session_revoked_realtime,
    _is_strong_password,
    _resolve_authenticated_actor,
    _validate_email_syntax,
    hash_password,
)
from ..database import get_db
from ..models import PasswordResetTokenDB, UserDB, UserTokenDB
from ..otp_mail import (
    Admin2FASendOtpRequest,
    Admin2FAVerifyOtpRequest,
    AdminDirectResetPasswordRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    _issue_otp_token,
    _make_2fa_key,
    _send_otp_email_smtp,
    _verify_otp_token,
)

logger = logging.getLogger("auth-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.post("/forgot-password")
@router.post("/auth/forgot-password")
def forgot_password_endpoint(req_data: ForgotPasswordRequest, db: Session = Depends(get_db)):
    """API Bước 1 Quên mật khẩu: Sinh mã OTP an toàn và gửi về email người dùng."""
    email = req_data.email.strip().lower()
    if not email or "@" not in email:
        raise HTTPException(status_code=400, detail="Vui lòng nhập địa chỉ email học thuật hợp lệ.")

    user = db.execute(select(UserDB).filter_by(email=email)).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail=f"Tài khoản email {email} chưa được đăng ký trong hệ thống.")
    if getattr(user, "status", None) == "deleted":
        raise HTTPException(
            status_code=403,
            detail="Tài khoản này đã bị xóa tạm (trong Thùng rác). Vui lòng liên hệ Quản trị viên để khôi phục trước khi đặt lại mật khẩu."
        )

    otp = f"{secrets.randbelow(900000) + 100000}"
    email_sent, err_msg = _send_otp_email_smtp(email, otp, purpose="reset_password")
    if not email_sent:
        print(f"[AUTH-SERVICE] Không thể gửi OTP reset password qua SMTP cho {email} ({err_msg}).")
        raise HTTPException(
            status_code=503,
            detail=f"Không thể gửi email OTP về {email}: {err_msg}"
        )

    otp_hash = hashlib.sha256(otp.encode()).hexdigest()
    reset_record = PasswordResetTokenDB(
        id=str(uuid.uuid4()),
        email=email,
        otp_code="******",
        otp_hash=otp_hash,
        expires_at=_main().datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=5),
        is_used=False
    )
    db.add(reset_record)
    db.commit()
    print(f"[AUTH-SERVICE] Đã gửi OTP reset password qua email tới {email}.")

    return {
        "status": "success",
        "message": f"Mã OTP đã được gửi tới hòm thư {email}.",
        "expires_in": 300,
        "email_sent": True,
    }


@router.post("/reset-password")
@router.post("/auth/reset-password")
def reset_password_endpoint(req_data: ResetPasswordRequest, db: Session = Depends(get_db)):
    """API Bước 2 Quên mật khẩu: Xác thực mã OTP, cập nhật mật khẩu mới và thu hồi phiên cũ."""
    email = req_data.email.strip().lower()
    otp = req_data.otp.strip()
    new_password = req_data.new_password

    if not _is_strong_password(new_password):
        raise HTTPException(
            status_code=400,
            detail="Mật khẩu mới phải có tối thiểu 8 ký tự, gồm chữ hoa (A-Z), chữ số (0-9) và ký tự đặc biệt.",
        )

    user = db.execute(select(UserDB).filter_by(email=email)).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản người dùng.")

    now = _main().datetime.now(timezone.utc).replace(tzinfo=None)
    otp_hash = hashlib.sha256(otp.encode()).hexdigest()
    query = select(PasswordResetTokenDB).filter(
        PasswordResetTokenDB.email == email,
        PasswordResetTokenDB.is_used == False,
        PasswordResetTokenDB.expires_at > now
    ).order_by(PasswordResetTokenDB.created_at.desc())

    token_row = db.execute(query).scalar_one_or_none()
    is_valid_otp = bool(token_row and ((token_row.otp_hash and token_row.otp_hash == otp_hash) or (token_row.otp_code == otp)))
    if not is_valid_otp:
        if token_row:
            token_row.attempts_count = (token_row.attempts_count or 0) + 1
            if token_row.attempts_count >= 3:
                token_row.is_used = True
            db.commit()
        raise HTTPException(status_code=400, detail="Mã xác minh OTP không chính xác hoặc đã hết thời gian hiệu lực (5 phút).")

    token_row.is_used = True
    user.password_hash = hash_password(new_password)
    user.updated_at = now

    # Thu hồi toàn bộ token đăng nhập cũ của tài khoản này để mật khẩu/phiên cũ không thể dùng lại
    old_tokens = db.execute(select(UserTokenDB).filter_by(user_id=user.id, revoked=False)).scalars().all()
    for tok in old_tokens:
        tok.revoked = True
        _main().cache.revoke_token(tok.token_hash, ttl=_main().REFRESH_TOKEN_EXPIRE_DAYS * 86400)

    barrier_ts = int(_main().time.time())
    user.session_revoked_before = barrier_ts
    user.active_keep_sid = ""
    _main().cache.set_user_session_barrier(user.id, barrier_ts, keep_sid="")

    db.commit()
    _emit_session_revoked_realtime(
        user,
        keep_sid="",
        revoked_before=barrier_ts,
        reason="Mật khẩu tài khoản vừa được đặt lại. Vui lòng đăng nhập lại.",
    )

    print(f"[AUTH-SERVICE] Đặt lại mật khẩu thành công cho {email} & thu hồi phiên cũ.")
    return {
        "status": "success",
        "message": "Mật khẩu mới đã được cập nhật thành công vào hệ thống."
    }

@router.post("/admin/2fa/send-otp")
@router.post("/auth/admin/2fa/send-otp")
def admin_2fa_send_otp(req_data: Admin2FASendOtpRequest, db: Session = Depends(get_db)):
    """Bước 2A Admin 2FA: Gửi mã OTP 6 chữ số về email cá nhân của Admin đang đăng nhập."""
    admin_email = req_data.admin_email.strip().lower()
    personal_email = _validate_email_syntax(req_data.personal_email, "email cá nhân")

    user = db.execute(select(UserDB).filter(func.lower(UserDB.email) == admin_email)).scalar_one_or_none()
    if not user or (user.role or "").lower() not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Tài khoản không có quyền Quản trị viên.")

    key_2fa = _make_2fa_key(admin_email, personal_email)
    otp = _issue_otp_token(db, key_2fa)

    email_sent, err_msg = _send_otp_email_smtp(personal_email, otp, purpose="admin_2fa", admin_email=admin_email)
    if email_sent:
        print(f"[AUTH-SERVICE 2FA] Đã gửi OTP xác thực Admin ({admin_email}) tới email cá nhân {personal_email}.")
        return {
            "status": "success",
            "email_sent": True,
            "personal_email": personal_email,
            "expires_in": 300,
            "message": f"Đã gửi mã OTP 6 chữ số về email cá nhân {personal_email}."
        }
    else:
        print(f"[AUTH-SERVICE 2FA] Không thể gửi SMTP ({err_msg}).")
        raise HTTPException(
            status_code=503,
            detail=f"Không thể gửi email OTP về {personal_email}: {err_msg}"
        )


@router.post("/admin/2fa/verify-otp")
@router.post("/auth/admin/2fa/verify-otp")
def admin_2fa_verify_otp(req_data: Admin2FAVerifyOtpRequest, db: Session = Depends(get_db)):
    """Bước 2B Admin 2FA: Xác minh mã OTP 6 chữ số đã gửi về email cá nhân."""
    admin_email = req_data.admin_email.strip().lower()
    personal_email = req_data.personal_email.strip().lower()
    _verify_otp_token(db, _make_2fa_key(admin_email, personal_email), req_data.otp)
    return {
        "status": "success",
        "verified": True,
        "message": "Xác thực 2FA qua email cá nhân thành công."
    }

@router.post("/users/{user_id}/reset-password")
@router.post("/admin/users/{user_id}/reset-password")
def admin_reset_user_password(user_id: str, req_data: AdminDirectResetPasswordRequest, db: Session = Depends(get_db)):
    """Đặt lại mật khẩu trực tiếp cho người dùng (Admin) và thu hồi phiên trên thiết bị khác"""
    if not req_data.new_password or len(req_data.new_password.strip()) < 6:
        raise HTTPException(status_code=400, detail="Mật khẩu mới phải có tối thiểu 6 ký tự.")

    clean_target = user_id.strip()
    user = db.execute(select(UserDB).filter_by(id=clean_target)).scalar_one_or_none()
    if not user:
        user = db.execute(select(UserDB).filter(func.lower(UserDB.email) == clean_target.lower())).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")

    user.password_hash = hash_password(req_data.new_password.strip())
    user.updated_at = _main().datetime.now(timezone.utc).replace(tzinfo=None)

    revoked_count = 0
    if req_data.revoke_other_sessions:
        current_rf_hash = None
        if req_data.current_refresh_token:
            current_rf_hash = hashlib.sha256(req_data.current_refresh_token.strip().encode()).hexdigest()

        keep_sid = ""
        all_tokens = db.execute(select(UserTokenDB).filter_by(user_id=user.id, revoked=False)).scalars().all()
        for tok in all_tokens:
            if current_rf_hash and tok.token_hash == current_rf_hash:
                keep_sid = getattr(tok, "session_id", "") or ""
                continue
            tok.revoked = True
            _main().cache.revoke_token(tok.token_hash, ttl=_main().REFRESH_TOKEN_EXPIRE_DAYS * 86400)
            revoked_count += 1

        barrier_ts = int(_main().time.time())
        user.session_revoked_before = barrier_ts
        user.active_keep_sid = keep_sid
        _main().cache.set_user_session_barrier(user.id, barrier_ts, keep_sid=keep_sid)

    db.commit()
    return {
        "status": "success",
        "message": f"Đã đặt lại mật khẩu thành công cho {user.email}.",
        "userId": user.id,
        "email": user.email,
        "revokedSessionsCount": revoked_count
    }
