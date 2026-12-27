import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any, Dict, Optional

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

SECRET_KEY = os.getenv("SECRET_KEY", "quizgen-super-secret-academic-key-2026")
ALGORITHM = "HS256"
_ADMIN_EMAILS = {"quizgen.ai.team@gmail.com"}
_ADMIN_ROLES = {"admin", "super_admin"}
_bearer = HTTPBearer(auto_error=False)


def _strip_role_suffix(uid: str) -> str:
    raw = (uid or "").strip()
    for suf in ("__staff", "__stu"):
        if raw.endswith(suf):
            return raw[: -len(suf)]
    return raw


def _is_trusted_gateway_secret(secret_val: Optional[str]) -> bool:
    expected = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if not expected:
        return os.getenv("ENVIRONMENT", "development").strip().lower() not in ("production", "prod")
    if not secret_val:
        return False
    return hmac.compare_digest(secret_val.strip(), expected)


def _is_admin_actor(actor: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(actor, dict):
        return False
    role = str(actor.get("role") or "").strip().lower()
    email = str(actor.get("email") or "").strip().lower()
    return role in _ADMIN_ROLES or email in _ADMIN_EMAILS


def decode_jwt_token(raw_token: str) -> Dict[str, Any]:
    token = (raw_token or "").strip()
    if not token or token.startswith("mock-jwt-"):
        raise ValueError("Invalid token")
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Invalid JWT structure")
    header_b64, payload_b64, sig_b64 = parts
    try:
        hdr_pad = "=" * (-len(header_b64) % 4)
        header = json.loads(base64.urlsafe_b64decode(header_b64 + hdr_pad).decode("utf-8"))
        if str(header.get("alg") or "").upper() != "HS256":
            raise ValueError("Unsupported JWT algorithm")
        expected = hmac.new(
            SECRET_KEY.encode("utf-8"),
            f"{header_b64}.{payload_b64}".encode("utf-8"),
            hashlib.sha256,
        ).digest()
        sig_pad = "=" * (-len(sig_b64) % 4)
        actual = base64.urlsafe_b64decode(sig_b64 + sig_pad)
    except Exception as exc:
        raise ValueError(f"Invalid JWT signature: {exc}")
    if not hmac.compare_digest(expected, actual):
        raise ValueError("JWT signature mismatch")
    try:
        pay_pad = "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64 + pay_pad).decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Invalid JWT payload: {exc}")
    exp = payload.get("exp")
    if exp is not None and int(time.time()) > int(exp):
        raise ValueError("JWT expired")
    return payload


def require_actor(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    authorization: Optional[str] = Header(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_service_caller: Optional[str] = Header(None, alias="X-Service-Caller"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
) -> Dict[str, str]:
    """Xác thực caller qua JWT Bearer hoặc trusted internal gateway headers (fail-closed)."""
    raw_token = credentials.credentials.strip() if (credentials and credentials.credentials) else ""
    if not raw_token and authorization:
        s = authorization.strip()
        raw_token = s[7:].strip() if s.lower().startswith("bearer ") else s

    if raw_token:
        try:
            payload = decode_jwt_token(raw_token)
            uid = str(payload.get("account_id") or payload.get("id") or payload.get("user_id") or payload.get("sub") or "").strip()
            email = str(payload.get("email") or (payload.get("sub") if "@" in str(payload.get("sub") or "") else "") or "").strip().lower()
            role = str(payload.get("role") or "lecturer").strip().lower()
            if uid or email:
                return {"user_id": uid, "email": email, "role": role, "source": "jwt"}
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token xác thực không hợp lệ hoặc đã hết hạn.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    trusted_gw = _is_trusted_gateway_secret(x_internal_gateway_secret)
    uid_h = (x_user_id or "").strip()
    email_h = (x_user_email or "").strip().lower()
    role_h = (x_user_role or "").strip().lower()
    caller_h = (x_service_caller or "").strip().lower()

    if trusted_gw and (uid_h or email_h):
        return {
            "user_id": uid_h,
            "email": email_h,
            "role": role_h or "lecturer",
            "source": "gateway",
            "service_caller": caller_h,
        }

    if trusted_gw and caller_h in ("admin-service", "ai-service", "api-gateway") and os.getenv("INTERNAL_GATEWAY_SECRET", "").strip():
        return {
            "user_id": uid_h or f"svc:{caller_h}",
            "email": email_h,
            "role": role_h or ("admin" if caller_h == "admin-service" else "service"),
            "source": "service",
            "service_caller": caller_h,
        }

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Yêu cầu xác thực tài khoản để truy cập dịch vụ thanh toán.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_admin_actor(actor: Dict[str, str] = Depends(require_actor)) -> Dict[str, str]:
    """Chỉ cho phép Admin / Super Admin thao tác gói cước, duyệt/hủy đơn và báo cáo doanh thu."""
    if not _is_admin_actor(actor):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Quản trị viên (Admin) mới có quyền thực hiện thao tác này.",
        )
    return actor


def assert_owner_or_admin(
    actor: Optional[Dict[str, Any]],
    owner_user_id: Optional[str] = None,
    owner_email: Optional[str] = None,
) -> None:
    """Chặn IDOR: chỉ chính chủ (hỗ trợ hậu tố __staff/__stu) hoặc Admin được xem/thao tác."""
    if not isinstance(actor, dict):
        return
    if _is_admin_actor(actor):
        return
    act_uid = _strip_role_suffix(str(actor.get("user_id") or ""))
    act_email = str(actor.get("email") or "").strip().lower()
    tgt_uid = _strip_role_suffix(str(owner_user_id or ""))
    tgt_email = str(owner_email or "").strip().lower()

    if act_uid and tgt_uid and act_uid == tgt_uid:
        return
    if act_email and tgt_email and act_email == tgt_email:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Bạn không có quyền truy cập thông tin thanh toán của tài khoản khác.",
    )
