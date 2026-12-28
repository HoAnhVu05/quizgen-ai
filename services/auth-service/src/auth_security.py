# -*- coding: utf-8 -*-
"""Password hashing, JWT (with jti), lockout, and Zero-Trust auth guards for auth-service."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import re
import sqlite3
import sys
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

import bcrypt
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

try:
    from jose import jwt
except ImportError:
    import jwt

from .auth_profiles import _ensure_role_profile, _resolve_user_from_token_payload
from .models import UserDB, UserRoleProfileDB, get_portal_scope_for_role

logger = logging.getLogger("auth-service")


def _main():
    return sys.modules[f"{__package__}.main"]


def hash_password(password: str) -> str:
    """Mã hóa mật khẩu sử dụng thư viện bcrypt chuẩn, tương thích Python 3.11/3.12/3.13"""
    pwd_bytes = password.encode('utf-8')[:72]
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(pwd_bytes, salt).decode('utf-8')


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Xác thực mật khẩu người dùng đối chiếu với mã hash đã lưu trữ"""
    try:
        pwd_bytes = plain_password.encode('utf-8')[:72]
        return bcrypt.checkpw(pwd_bytes, hashed_password.encode('utf-8'))
    except Exception:
        return False

def _is_strong_password(pw: str) -> bool:
    if not pw or len(pw) < 8:
        return False
    return (
        bool(re.search(r"[A-Z]", pw))
        and bool(re.search(r"[0-9]", pw))
        and bool(re.search(r"[!@#$%^&*()_+\-=\[\]{};':\"\\|,.<>/?]", pw))
    )


def _emit_session_revoked_realtime(user: UserDB, keep_sid: str, revoked_before: int, reason: str) -> None:
    try:
        from shared.realtime_events import publish_realtime_event
        publish_realtime_event(
            event_type="session.revoked",
            payload={
                "userId": user.id,
                "keepSid": keep_sid or "",
                "revokedBefore": revoked_before,
                "reason": reason,
            },
            target_emails=[user.email],
            actor_email=user.email,
        )
    except Exception as exc:
        logger.debug(f"[AUTH-SERVICE] Realtime session.revoked emit skipped: {exc}")


def _is_token_blocked_by_barrier(user: UserDB, payload: dict) -> bool:
    token_iat = int(payload.get("iat") or 0)
    token_sid = str(payload.get("sid") or "")
    barrier = _main().cache.get_user_session_barrier(user.id)
    revoked_before = int((barrier or {}).get("revoked_before") or getattr(user, "session_revoked_before", 0) or 0)
    keep_sid = str((barrier or {}).get("keep_sid") or getattr(user, "active_keep_sid", "") or "")
    if revoked_before <= 0:
        return False
    if token_sid and keep_sid and token_sid == keep_sid:
        return False
    return token_iat <= revoked_before


def create_access_token(
    user: UserDB,
    session_id: Optional[str] = None,
    db: Optional[Session] = None,
    profile: Optional[UserRoleProfileDB] = None,
) -> str:
    """Tạo Access Token JWT có hạn dùng ngắn gắn mã phiên (sid) và định danh hồ sơ theo tư cách (scoped_user_id)."""
    revoked_before = int(getattr(user, "session_revoked_before", 0) or 0)
    now_ts = max(int(_main().time.time()), revoked_before + 1 if revoked_before > 0 else 0)
    expire = _main().datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=_main().ACCESS_TOKEN_EXPIRE_MINUTES)
    active_scope = get_portal_scope_for_role(getattr(user, "role", "lecturer"))
    resolved_prof = profile or (_ensure_role_profile(db, user, active_scope, commit=True) if db is not None else None)
    scoped_id = resolved_prof.scoped_user_id if resolved_prof is not None else user.id
    display_name = (resolved_prof.full_name if resolved_prof is not None else user.full_name) or ""
    to_encode = {
        "sub": user.email,
        "id": scoped_id,
        "account_id": user.id,
        "portal_scope": active_scope,
        "email": user.email,
        "role": user.role,
        "full_name": display_name,
        "token_type": "access",
        "sid": session_id or uuid.uuid4().hex[:16],
        "jti": uuid.uuid4().hex,
        "iat": now_ts,
        "exp": expire
    }
    return jwt.encode(to_encode, _main().SECRET_KEY, algorithm=_main().ALGORITHM)


def create_refresh_token(
    user: UserDB,
    session_id: Optional[str] = None,
    db: Optional[Session] = None,
    profile: Optional[UserRoleProfileDB] = None,
) -> Tuple[str, datetime]:
    """Tạo Refresh Token JWT có hạn dùng dài phục vụ tái cấp token tự động."""
    revoked_before = int(getattr(user, "session_revoked_before", 0) or 0)
    now_ts = max(int(_main().time.time()), revoked_before + 1 if revoked_before > 0 else 0)
    expire = _main().datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=_main().REFRESH_TOKEN_EXPIRE_DAYS)
    active_scope = get_portal_scope_for_role(getattr(user, "role", "lecturer"))
    resolved_prof = profile or (_ensure_role_profile(db, user, active_scope, commit=True) if db is not None else None)
    scoped_id = resolved_prof.scoped_user_id if resolved_prof is not None else user.id
    to_encode = {
        "sub": user.email,
        "id": scoped_id,
        "account_id": user.id,
        "portal_scope": active_scope,
        "email": user.email,
        "role": user.role,
        "token_type": "refresh",
        "sid": session_id or uuid.uuid4().hex[:16],
        "jti": uuid.uuid4().hex,
        "iat": now_ts,
        "exp": expire
    }
    token = jwt.encode(to_encode, _main().SECRET_KEY, algorithm=_main().ALGORITHM)
    return token, expire

def _parse_utc_datetime(raw_val) -> Optional[datetime]:
    """Chuẩn hóa timestamp lưu trong DB về datetime UTC naive để so sánh chính xác."""
    if raw_val is None:
        return None
    if isinstance(raw_val, datetime):
        if raw_val.tzinfo is not None:
            return raw_val.astimezone(timezone.utc).replace(tzinfo=None)
        return raw_val
    if isinstance(raw_val, str):
        cleaned = raw_val.strip()
        if not cleaned:
            return None
        try:
            iso = cleaned.replace(" ", "T")
            if iso.endswith("Z"):
                iso = iso[:-1] + "+00:00"
            parsed = datetime.fromisoformat(iso)
            if parsed.tzinfo is not None:
                return parsed.astimezone(timezone.utc).replace(tzinfo=None)
            return parsed
        except Exception:
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M"):
                try:
                    return datetime.strptime(cleaned[:19], fmt)
                except Exception:
                    continue
    return None

def check_user_lock_or_raise(user: UserDB, db: Session):
    """Kiểm tra tài khoản có bị xóa mềm (Thùng rác) hay bị khóa hay không, tự động mở khóa nếu hết hạn tạm khóa, hoặc ném 403 Forbidden."""
    user_status = getattr(user, "status", None) or ("active" if getattr(user, "is_active", True) else "locked")
    if user_status == "deleted":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tài khoản này đã bị xóa (chuyển vào Thùng rác lưu trữ) bởi Quản trị viên. Toàn bộ dữ liệu vẫn được bảo lưu — vui lòng liên hệ Ban Quản trị UTH nếu cần khôi phục."
        )
    v_status = getattr(user, "verification_status", None) or "approved"
    if user_status == "pending_approval" or v_status == "pending":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tài khoản Giảng viên của bạn đang chờ Ban Quản Trị duyệt minh chứng. Vui lòng đợi email xác nhận trước khi đăng nhập."
        )
    if user_status == "rejected" or v_status == "rejected":
        reason = getattr(user, "reject_reason", None) or "Minh chứng chưa hợp lệ."
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Hồ sơ minh chứng Giảng viên chưa được phê duyệt: {reason}"
        )
    if user_status == "locked" or not getattr(user, "is_active", True):
        lock_until = _parse_utc_datetime(getattr(user, "locked_until", None))
        lock_type = getattr(user, "lock_type", None) or "permanent"
        if lock_type == "temporary" and lock_until and _main().datetime.now(timezone.utc).replace(tzinfo=None) >= lock_until:
            user.is_active = True
            user.status = "active"
            user.lock_type = None
            user.lock_reason = None
            user.locked_until = None
            user.locked_at = None
            user.updated_at = _main().datetime.now(timezone.utc).replace(tzinfo=None)
            db.commit()
            return
        lock_desc = "tạm khóa" if lock_type == "temporary" else "khóa vĩnh viễn"
        reason_part = f" Lý do: {user.lock_reason}." if getattr(user, "lock_reason", None) else ""
        if lock_type == "temporary" and lock_until:
            vn_time = lock_until + timedelta(hours=7)
            until_part = f" Thời gian tự động mở khóa: {vn_time.strftime('%H:%M %d/%m/%Y')} (giờ VN)."
        else:
            until_part = ""
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Tài khoản của bạn đã bị {lock_desc} bởi Quản trị viên.{reason_part}{until_part} Vui lòng liên hệ Ban Quản trị UTH."
        )

def _is_registration_allowed() -> bool:
    try:
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from shared.db_compat import open_db_connection
        admin_db = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "admin-service", "data", "admin.db")
        )
        conn = open_db_connection(admin_db, search_path="admin,public", readonly=True, timeout=2.0)
        if not conn:
            return True
        try:
            row = conn.execute(
                "SELECT value FROM admin_configs WHERE key = ?",
                ("system_master_config",),
            ).fetchone()
            if row and row[0]:
                cfg = json.loads(row[0])
                if isinstance(cfg, dict) and isinstance(cfg.get("allow_registration"), bool):
                    return cfg["allow_registration"]
        finally:
            conn.close()
    except Exception:
        pass
    return True

def _validate_email_syntax(email: str, label: str = "email") -> str:
    clean = (email or "").strip().lower()
    if not re.match(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$", clean):
        raise HTTPException(status_code=400, detail=f"Định dạng {label} không hợp lệ.")
    if any(bad in clean for bad in ("@gamil.", "@gmial.", "@gmai.")):
        raise HTTPException(status_code=400, detail="Bạn có thể đã nhập nhầm tên miền gmail.com. Vui lòng kiểm tra lại.")
    return clean

def _require_internal_auth_caller(
    x_internal_gateway_secret: Optional[str],
    x_forwarded_host: Optional[str],
    x_user_role: Optional[str],
    authorization: Optional[str] = None,
) -> None:
    expected = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if expected:
        if not _is_trusted_gateway_secret(x_internal_gateway_secret):
            raise HTTPException(status_code=403, detail="Forbidden: Invalid internal gateway secret.")
    else:
        if x_forwarded_host and (x_user_role or "").strip().lower() not in ("admin", "super_admin"):
            raise HTTPException(status_code=403, detail="Forbidden: Internal auth endpoint.")
        raw_auth = (authorization or "").strip()
        raw_tok = raw_auth[7:].strip() if raw_auth.lower().startswith("bearer ") else raw_auth
        if not raw_tok:
            raise HTTPException(status_code=403, detail="Forbidden: Missing internal gateway secret or valid bearer token.")
        try:
            SECRET_KEY = _main().SECRET_KEY
            ALGORITHM = _main().ALGORITHM
            jwt.decode(raw_tok, SECRET_KEY, algorithms=[ALGORITHM])
        except Exception:
            raise HTTPException(status_code=403, detail="Forbidden: Invalid internal bearer token.")
    if x_forwarded_host and (x_user_role or "").strip().lower() not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Forbidden: Internal auth endpoint.")

def _is_trusted_gateway_secret(secret_header: Optional[str]) -> bool:
    expected = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if not expected:
        return False
    if not isinstance(secret_header, str) or not secret_header.strip():
        return False
    return hmac.compare_digest(secret_header.strip(), expected)


def _resolve_authenticated_actor(
    db: Session,
    token: Optional[str],
    authorization: Optional[str],
    x_user_id: Optional[str],
    x_user_email: Optional[str],
    x_user_role: Optional[str],
    x_internal_gateway_secret: Optional[str],
) -> Tuple[str, str]:
    """Xác thực JWT hoặc header Gateway tin cậy; trả (email_hoặc_id_lower, role_lower), ném 401 nếu chưa xác thực."""
    raw_token = token
    if not raw_token and authorization:
        auth_str = authorization.strip()
        raw_token = auth_str[7:].strip() if auth_str.lower().startswith("bearer ") else auth_str

    user = None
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
        except Exception:
            user = None

    if user and decoded_payload and _is_token_blocked_by_barrier(user, decoded_payload):
        raise HTTPException(
            status_code=401,
            detail="SESSION_REVOKED: Phiên đăng nhập đã bị đăng xuất từ thiết bị khác.",
        )

    if not user and _is_trusted_gateway_secret(x_internal_gateway_secret):
        if x_user_email and x_user_email.strip():
            user = db.execute(
                select(UserDB).filter(func.lower(UserDB.email) == x_user_email.strip().lower())
            ).scalar_one_or_none()
        if not user and x_user_id and x_user_id.strip():
            uid = x_user_id.strip()
            user = db.execute(select(UserDB).filter_by(id=uid)).scalar_one_or_none()
            if not user:
                prof = db.execute(select(UserRoleProfileDB).filter_by(scoped_user_id=uid)).scalar_one_or_none()
                if prof:
                    user = db.execute(select(UserDB).filter_by(id=prof.user_id)).scalar_one_or_none()
        if not user:
            gw_key = (x_user_email or x_user_id or "").strip().lower()
            gw_role = (x_user_role or "lecturer").strip().lower()
            if gw_key:
                return gw_key, gw_role

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Yêu cầu đăng nhập để thực hiện thao tác này.",
        )

    actor_role = (getattr(user, "role", None) or "lecturer").strip().lower()
    if decoded_payload and decoded_payload.get("role"):
        actor_role = str(decoded_payload.get("role")).strip().lower()
    actor_key = (getattr(user, "email", None) or getattr(user, "id", None) or "").strip().lower()
    return actor_key, actor_role
