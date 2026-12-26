# -*- coding: utf-8 -*-
"""Login, password change, token refresh, and logout endpoints."""

from __future__ import annotations

import hashlib
import logging
import sys
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

try:
    from jose import jwt
except ImportError:
    import jwt

from ..auth_profiles import _ensure_role_profile, _resolve_user_from_token_payload, serialize_user
from ..auth_security import (
    _emit_session_revoked_realtime,
    _is_strong_password,
    _is_token_blocked_by_barrier,
    check_user_lock_or_raise,
    hash_password,
    verify_password,
)
from ..database import get_db
from ..models import RefreshTokenRequest, TokenResponse, UserDB, UserTokenDB, get_portal_scope_for_role

logger = logging.getLogger("auth-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


class ChangePasswordRequest(BaseModel):
    current_password: str = ""
    new_password: str
    confirm_password: str

@router.post("/login", response_model=TokenResponse)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    """
    Xác thực đăng nhập người dùng thực tế:
    - Khóa tạm 60 giây trên Redis/server sau 5 lần đăng nhập sai liên tiếp (chống F5 bypass)
    - Kiểm tra email và mật khẩu qua bcrypt native
    - Cấp phát đồng thời Access Token và Refresh Token
    """
    normalized_email = form_data.username.strip().lower()
    active_lock_ttl = _main().cache.get_login_lock_ttl(normalized_email)
    if active_lock_ttl > 0:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "LOGIN_TEMP_LOCKED",
                "message": f"Tài khoản tạm thời bị khóa do đăng nhập sai quá 5 lần liên tiếp. Vui lòng thử lại sau {active_lock_ttl} giây.",
                "retry_after_seconds": active_lock_ttl,
                "failed_attempts": 5,
                "max_attempts": 5,
            },
            headers={"Retry-After": str(active_lock_ttl)},
        )

    user = db.execute(select(UserDB).filter_by(email=normalized_email)).scalar_one_or_none()
    if not user:
        attempts, lock_sec = _main().cache.record_login_failure(normalized_email)
        if lock_sec > 0:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "code": "LOGIN_TEMP_LOCKED",
                    "message": f"Tài khoản tạm thời bị khóa {lock_sec} giây do đăng nhập sai 5 lần liên tiếp.",
                    "retry_after_seconds": lock_sec,
                    "failed_attempts": attempts,
                    "max_attempts": 5,
                },
                headers={"Retry-After": str(lock_sec)},
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không chính xác.",
            headers={"X-Login-Remaining-Attempts": str(max(0, 5 - attempts))},
        )

    check_user_lock_or_raise(user, db)

    if not verify_password(form_data.password, user.password_hash):
        attempts, lock_sec = _main().cache.record_login_failure(normalized_email)
        if lock_sec > 0:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={
                    "code": "LOGIN_TEMP_LOCKED",
                    "message": f"Tài khoản tạm thời bị khóa {lock_sec} giây do đăng nhập sai 5 lần liên tiếp.",
                    "retry_after_seconds": lock_sec,
                    "failed_attempts": attempts,
                    "max_attempts": 5,
                },
                headers={"Retry-After": str(lock_sec)},
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email hoặc mật khẩu không chính xác.",
            headers={"X-Login-Remaining-Attempts": str(max(0, 5 - attempts))},
        )

    _main().cache.clear_login_failures(normalized_email)
    active_prof = _ensure_role_profile(db, user, get_portal_scope_for_role(user.role), commit=True)
    sid = uuid.uuid4().hex[:16]
    access_token = _main().create_access_token(user, session_id=sid, db=db, profile=active_prof)
    refresh_token, refresh_exp = _main().create_refresh_token(user, session_id=sid, db=db, profile=active_prof)

    # Lưu vết refresh token vào bảng user_tokens
    token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
    token_record = UserTokenDB(
        id=f"tok-{uuid.uuid4().hex[:12]}",
        user_id=user.id,
        token_hash=token_hash,
        token_type="refresh",
        session_id=sid,
        device_info="web",
        expires_at=refresh_exp,
        revoked=False
    )
    db.add(token_record)
    db.commit()

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": _main().ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": serialize_user(user, db=db)
    }

@router.post("/change-password")
@router.post("/auth/change-password")
def change_password(
    req: ChangePasswordRequest,
    token: Optional[str] = Depends(_main().oauth2_scheme),
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
):
    """Đổi mật khẩu cho người dùng đã đăng nhập (JWT chặt) và thu hồi toàn bộ phiên cũ khác."""
    raw_token = token
    if not raw_token and authorization:
        auth_str = authorization.strip()
        raw_token = auth_str[7:].strip() if auth_str.lower().startswith("bearer ") else auth_str
    if not raw_token or raw_token.startswith("mock-jwt-"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập hợp lệ để đổi mật khẩu.",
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

    if not verify_password(req.current_password or "", user.password_hash):
        if (getattr(user, "auth_provider", "local") or "local").lower() == "google":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tài khoản đăng nhập bằng Google chưa có mật khẩu cục bộ hoặc mật khẩu hiện tại không chính xác. Vui lòng dùng tính năng Quên mật khẩu (OTP email) để thiết lập mật khẩu.",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mật khẩu hiện tại không chính xác.",
        )

    if req.new_password != req.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mật khẩu mới và xác nhận mật khẩu không khớp.",
        )
    if not _is_strong_password(req.new_password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mật khẩu mới phải có tối thiểu 8 ký tự, bao gồm chữ hoa, chữ số và ký tự đặc biệt.",
        )
    if req.new_password == req.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Mật khẩu mới không được trùng với mật khẩu hiện tại.",
        )

    user.password_hash = hash_password(req.new_password)
    current_sid = str(payload.get("sid") or "")
    all_tokens = db.execute(select(UserTokenDB).filter_by(user_id=user.id, revoked=False)).scalars().all()
    revoked_count = 0
    for tok in all_tokens:
        if current_sid and getattr(tok, "session_id", None) == current_sid:
            continue
        tok.revoked = True
        _main().cache.revoke_token(tok.token_hash, ttl=_main().REFRESH_TOKEN_EXPIRE_DAYS * 86400)
        revoked_count += 1

    now_ts = int(_main().time.time())
    user.session_revoked_before = now_ts
    user.active_keep_sid = current_sid
    _main().cache.set_user_session_barrier(
        user.id,
        revoked_before=now_ts,
        keep_sid=current_sid,
        ttl=max(_main().ACCESS_TOKEN_EXPIRE_MINUTES * 60 + 3600, 86400),
    )
    db.commit()
    _emit_session_revoked_realtime(
        user,
        keep_sid=current_sid,
        revoked_before=now_ts,
        reason="Mật khẩu đã được thay đổi. Vui lòng đăng nhập lại bằng mật khẩu mới.",
    )
    return {
        "status": "success",
        "message": "Đổi mật khẩu thành công. Các phiên đăng nhập cũ trên thiết bị khác đã được thu hồi.",
        "revoked_sessions": revoked_count,
    }



@router.post("/refresh", response_model=TokenResponse)
def refresh_token_endpoint(
    req: Optional[RefreshTokenRequest] = None,
    authorization: Optional[str] = Header(None, alias="Authorization"),
    db: Session = Depends(get_db)
):
    """
    Tự động tái cấp mã truy cập mới (Auto Token Refresh) khi Access Token JWT hết hạn
    """
    token = None
    if req and req.refresh_token:
        token = req.refresh_token.strip()
    elif authorization:
        auth_str = authorization.strip()
        if auth_str.lower().startswith("bearer "):
            token = auth_str[7:].strip()
        else:
            token = auth_str

    if not token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Thiếu refresh_token trong yêu cầu (vui lòng gửi qua body JSON hoặc Authorization header)."
        )

    if token.strip().startswith("mock-jwt-"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mock token không hợp lệ cho thao tác làm mới phiên đăng nhập."
        )

    # Kiểm tra Redis Blacklist
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    if _main().cache.is_token_revoked(token_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mã làm mới (Refresh Token) đã bị thu hồi hoặc đã đăng xuất. Vui lòng đăng nhập lại."
        )

    # Kiểm tra trạng thái trong CSDL
    token_record = db.execute(select(UserTokenDB).filter_by(token_hash=token_hash)).scalar_one_or_none()
    if token_record and token_record.revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Mã làm mới này đã bị vô hiệu hóa."
        )

    try:
        payload = jwt.decode(token, _main().SECRET_KEY, algorithms=[_main().ALGORITHM])
        if payload.get("token_type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Mã xác thực gửi lên không phải Refresh Token hợp lệ."
            )

        user = _resolve_user_from_token_payload(db, payload)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Tài khoản người dùng không tồn tại."
            )
        check_user_lock_or_raise(user, db)
        if _is_token_blocked_by_barrier(user, payload):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="SESSION_REVOKED: Phiên đăng nhập đã bị đăng xuất từ thiết bị khác."
            )

        # Cấp cặp Token mới giữ nguyên mã phiên sid và đúng hồ sơ của tư cách hiện hành
        sid = str(payload.get("sid") or uuid.uuid4().hex[:16])
        active_prof = _ensure_role_profile(db, user, get_portal_scope_for_role(user.role), commit=True)
        new_access = _main().create_access_token(user, session_id=sid, db=db, profile=active_prof)
        new_refresh, new_exp = _main().create_refresh_token(user, session_id=sid, db=db, profile=active_prof)

        # Vô hiệu hóa refresh token cũ (Token Rotation)
        if token_record:
            token_record.revoked = True
        _main().cache.revoke_token(token_hash, ttl=3600)

        # Lưu refresh token mới
        new_hash = hashlib.sha256(new_refresh.encode()).hexdigest()
        new_tok_rec = UserTokenDB(
            id=f"tok-{uuid.uuid4().hex[:12]}",
            user_id=user.id,
            token_hash=new_hash,
            token_type="refresh",
            session_id=sid,
            device_info="web_rotated",
            expires_at=new_exp,
            revoked=False
        )
        db.add(new_tok_rec)
        db.commit()

        return {
            "access_token": new_access,
            "refresh_token": new_refresh,
            "token_type": "bearer",
            "expires_in": _main().ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "user": serialize_user(user, db=db)
        }
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên làm việc đã hết hạn hoàn toàn (Refresh Token expired). Vui lòng đăng nhập lại."
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Xác thực mã làm mới thất bại: {str(e)}"
        )


@router.post("/logout")
def logout(
    req: Optional[RefreshTokenRequest] = None,
    token: Optional[str] = Depends(_main().oauth2_scheme),
    db: Session = Depends(get_db)
):
    """Đăng xuất an toàn: Thu hồi đồng thời Access Token và Refresh Token vào Redis Blacklist"""
    if token:
        access_hash = hashlib.sha256(token.encode()).hexdigest()
        _main().cache.revoke_token(access_hash, ttl=_main().ACCESS_TOKEN_EXPIRE_MINUTES * 60)

    if req and req.refresh_token:
        rf_hash = hashlib.sha256(req.refresh_token.encode()).hexdigest()
        _main().cache.revoke_token(rf_hash, ttl=_main().REFRESH_TOKEN_EXPIRE_DAYS * 86400)
        tok_rec = db.execute(select(UserTokenDB).filter_by(token_hash=rf_hash)).scalar_one_or_none()
        if tok_rec:
            tok_rec.revoked = True
            db.commit()

    return {"status": "success", "message": "Đăng xuất thành công, toàn bộ token đã bị thu hồi."}
