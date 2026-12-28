# -*- coding: utf-8 -*-
"""Session revocation, /me profile, universities, and faculties endpoints."""

from __future__ import annotations

import hashlib
import logging
import sys
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

try:
    from jose import JWTError, jwt
except ImportError:
    import jwt
    JWTError = Exception

from ..auth_profiles import _ensure_role_profile, _resolve_user_from_token_payload, serialize_user
from ..auth_security import _emit_session_revoked_realtime, _is_token_blocked_by_barrier, _is_trusted_gateway_secret, check_user_lock_or_raise
from ..database import get_db
from ..models import (
    FacultyDB,
    FacultyResponse,
    LecturerResponse,
    RefreshTokenRequest,
    UniversityDB,
    UniversityResponse,
    UserDB,
    UserRoleProfileDB,
    UserTokenDB,
    get_portal_scope_for_role,
)

logger = logging.getLogger("auth-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.post(
    "/revoke-other-sessions",
    tags=["quanta_tool"],
    description="Thu hồi phiên đăng nhập trên tất cả thiết bị khác và giữ lại phiên hiện tại.",
)
def revoke_other_sessions(
    req: Optional[RefreshTokenRequest] = None,
    token: Optional[str] = Depends(_main().oauth2_scheme),
    authorization: Optional[str] = Header(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    db: Session = Depends(get_db)
):
    """Đăng xuất khỏi tất cả các thiết bị khác:
    Thu hồi toàn bộ Refresh Token khác của người dùng trong CSDL và Redis Blacklist,
    giữ lại phiên làm việc hiện tại trên thiết bị đang sử dụng.
    """
    raw_token = token
    if not raw_token and authorization:
        auth_str = authorization.strip()
        if auth_str.lower().startswith("bearer "):
            raw_token = auth_str[7:].strip()
        else:
            raw_token = auth_str

    user = None
    current_sid = ""
    if raw_token and not raw_token.startswith("mock-jwt-"):
        try:
            payload = jwt.decode(raw_token, _main().SECRET_KEY, algorithms=[_main().ALGORITHM])
            current_sid = str(payload.get("sid") or "")
            email = payload.get("sub") or payload.get("email")
            uid = payload.get("id") or payload.get("user_id")
            if email:
                user = db.execute(select(UserDB).filter(func.lower(UserDB.email) == email.strip().lower())).scalar_one_or_none()
            if not user and uid:
                user = db.execute(select(UserDB).filter_by(id=uid)).scalar_one_or_none()
        except Exception as exc:
            logger.warning("JWT resolve fallback in revoke_other_sessions: %s", exc)

    if not user and x_user_email and x_user_email.strip():
        user = db.execute(select(UserDB).filter(func.lower(UserDB.email) == x_user_email.strip().lower())).scalar_one_or_none()

    if not user and x_user_id and x_user_id.strip():
        user = db.execute(select(UserDB).filter_by(id=x_user_id.strip())).scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Không tìm thấy phiên người dùng hợp lệ để thực hiện thao tác."
        )

    current_rf_hash = None
    if req and req.refresh_token:
        current_rf_hash = hashlib.sha256(req.refresh_token.encode()).hexdigest()
        if not current_sid:
            try:
                rf_payload = jwt.decode(req.refresh_token, _main().SECRET_KEY, algorithms=[_main().ALGORITHM])
                current_sid = str(rf_payload.get("sid") or "")
            except (JWTError, ValueError, TypeError) as exc:
                logger.debug("Refresh token sid decode skipped: %s", exc)

    all_tokens = db.execute(select(UserTokenDB).filter_by(user_id=user.id, revoked=False)).scalars().all()
    revoked_count = 0
    for tok in all_tokens:
        if current_rf_hash and tok.token_hash == current_rf_hash:
            continue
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
        reason="Phiên đăng nhập trên thiết bị này đã bị đăng xuất từ xa. Vui lòng đăng nhập lại.",
    )
    return {
        "status": "success",
        "revoked_count": revoked_count,
        "message": (
            f"Đã đăng xuất ngay lập tức khỏi tất cả thiết bị khác (đã thu hồi {revoked_count} phiên làm mới). Thiết bị hiện tại vẫn duy trì an toàn."
        ),
    }


@router.get(
    "/me",
    response_model=LecturerResponse,
    tags=["quanta_tool"],
    description="Lấy thông tin hồ sơ tài khoản giảng viên đang đăng nhập hiện tại.",
)
def get_me(
    token: Optional[str] = Depends(_main().oauth2_scheme),
    authorization: Optional[str] = Header(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    db: Session = Depends(get_db)
):
    """Lấy thông tin người dùng hiện tại dựa trên JWT Token hoặc headers Gateway từ auth.db thật"""
    raw_token = token
    if not raw_token and authorization:
        auth_str = authorization.strip()
        if auth_str.lower().startswith("bearer "):
            raw_token = auth_str[7:].strip()
        else:
            raw_token = auth_str

    user = None

    # 1. Thử giải mã JWT Token chuẩn
    decoded_payload = None
    if raw_token and not raw_token.startswith("mock-jwt-"):
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        if _main().cache.is_token_revoked(token_hash):
            raise HTTPException(status_code=401, detail="Phiên làm việc đã kết thúc (Token đã bị thu hồi).")
        try:
            payload = jwt.decode(raw_token, _main().SECRET_KEY, algorithms=[_main().ALGORITHM])
            decoded_payload = payload
            user = _resolve_user_from_token_payload(db, payload)
        except jwt.ExpiredSignatureError:
            raise HTTPException(status_code=401, detail="Token đã hết hạn. Vui lòng đăng nhập lại.")
        except (JWTError, ValueError, TypeError) as exc:
            logger.debug("JWT decode failed in /me: %s", exc)
        except Exception as exc:
            logger.warning("Unexpected error resolving /me token: %s", exc)

    if user and decoded_payload and _is_token_blocked_by_barrier(user, decoded_payload):
        raise HTTPException(
            status_code=401,
            detail="SESSION_REVOKED: Phiên đăng nhập đã bị đăng xuất từ thiết bị khác."
        )

    # 2. Hỗ trợ tra cứu qua Gateway Header / Email khi có INTERNAL_GATEWAY_SECRET hợp lệ
    trusted_gw = _is_trusted_gateway_secret(x_internal_gateway_secret)
    if not user and trusted_gw and x_user_email and x_user_email.strip():
        user = db.execute(select(UserDB).filter(func.lower(UserDB.email) == x_user_email.strip().lower())).scalar_one_or_none()

    if not user and trusted_gw and x_user_id and x_user_id.strip():
        uid = x_user_id.strip()
        user = db.execute(select(UserDB).filter_by(id=uid)).scalar_one_or_none()
        if not user:
            prof = db.execute(select(UserRoleProfileDB).filter_by(scoped_user_id=uid)).scalar_one_or_none()
            if prof:
                user = db.execute(select(UserDB).filter_by(id=prof.user_id)).scalar_one_or_none()

    # 3. Hỗ trợ mock token có chứa ID hoặc email của người dùng thật
    if not user and raw_token and raw_token.startswith("mock-jwt-"):
        all_users = db.execute(select(UserDB)).scalars().all()
        for u in all_users:
            if (u.id and u.id.lower() in raw_token.lower()) or (u.email and u.email.lower() in raw_token.lower()):
                user = u
                break
        # Nếu là mock token nhưng chưa khớp email, fallback sang user mặc định theo vai trò
        if not user:
            if "admin" in raw_token.lower():
                user = db.execute(select(UserDB).filter_by(email="quizgen.ai.team@gmail.com")).scalar_one_or_none()
            else:
                user = db.execute(select(UserDB).filter_by(email="avanimechannel@gmail.com")).scalar_one_or_none() or db.execute(select(UserDB).filter_by(email="nguyentann0804@gmail.com")).scalar_one_or_none()

    # 4. Nếu không tìm thấy người dùng trong CSDL:
    if not user:
        if trusted_gw and x_user_email and "avanime" in x_user_email.lower():
            user = db.execute(select(UserDB).filter_by(email="avanimechannel@gmail.com")).scalar_one_or_none()
        
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại."
        )

    check_user_lock_or_raise(user, db)
    return serialize_user(user, db=db)


@router.get("/universities", response_model=List[UniversityResponse])
def get_universities(db: Session = Depends(get_db)):
    """Danh mục các trường đại học cho màn hình Đăng ký / Điền thông tin"""
    return db.query(UniversityDB).all()


@router.get("/faculties", response_model=List[FacultyResponse])
def get_faculties(university_id: Optional[str] = None, db: Session = Depends(get_db)):
    """Danh mục các khoa đào tạo cho màn hình Đăng ký / Điền thông tin"""
    query = db.query(FacultyDB)
    if university_id:
        query = query.filter(FacultyDB.university_id == university_id)
    return query.all()
