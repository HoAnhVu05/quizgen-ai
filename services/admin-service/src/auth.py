import os
import hmac
import hashlib
import base64
import json
import time
from typing import Optional, Dict, Any
from fastapi import Header, HTTPException, status, Security
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

SECRET_KEY = os.getenv("SECRET_KEY", "quizgen-super-secret-academic-key-2026")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ALLOW_MOCK_AUTH = os.getenv("ALLOW_MOCK_AUTH", "false").lower() == "true"

security = HTTPBearer(auto_error=False)


def _is_trusted_gateway(secret_header: Optional[str]) -> bool:
    expected = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if not expected:
        return True
    if not secret_header:
        return False
    return hmac.compare_digest(secret_header.strip(), expected)


def decode_jwt_token(token: str) -> Dict[str, Any]:
    if token.strip().startswith("mock-jwt-"):
        if not ALLOW_MOCK_AUTH:
            raise ValueError("Mock token bị vô hiệu hóa ở môi trường hiện tại.")
        parts_mock = token.strip().split("-")
        role_part = "lecturer"
        for part in parts_mock:
            if part in ["admin", "head_of_department", "lecturer"]:
                role_part = part
                break
        uid = "usr-adm-quizgen" if role_part == "admin" else ("usr-hod-001" if role_part == "head_of_department" else "usr-lec-001")
        return {
            "id": uid,
            "user_id": uid,
            "role": role_part,
            "sub": uid,
            "email": "quizgen.ai.team@gmail.com" if role_part == "admin" else "nguyentann0804@gmail.com"
        }

    parts = token.strip().split(".")
    if len(parts) != 3:
        raise ValueError("Cấu trúc JWT không hợp lệ.")

    header_b64, payload_b64, signature_b64 = parts
    msg = f"{header_b64}.{payload_b64}".encode("utf-8")
    expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).digest()

    sig_padding = "=" * (-len(signature_b64) % 4)
    try:
        actual_sig = base64.urlsafe_b64decode(signature_b64 + sig_padding)
    except Exception:
        raise ValueError("Chữ ký base64 không hợp lệ.")

    if not hmac.compare_digest(expected_sig, actual_sig):
        raise ValueError("Chữ ký token không hợp lệ.")

    payload_padding = "=" * (-len(payload_b64) % 4)
    payload_bytes = base64.urlsafe_b64decode(payload_b64 + payload_padding)
    payload = json.loads(payload_bytes.decode("utf-8"))

    exp = payload.get("exp")
    if exp is not None and time.time() > exp:
        raise ValueError("Token đã hết hạn.")

    return payload

def get_current_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
) -> Dict[str, Any]:
    """Xác thực danh tính Quản trị viên hệ thống (Admin Role)"""
    trusted_gw = _is_trusted_gateway(x_internal_gateway_secret)
    user_info = {
        "id": x_user_id.strip() if (trusted_gw and x_user_id) else None,
        "role": x_user_role.strip().lower() if (trusted_gw and x_user_role) else None,
        "email": x_user_email.strip().lower() if (trusted_gw and x_user_email) else None,
    }

    token = None
    if credentials and credentials.credentials:
        token = credentials.credentials.strip()
    elif authorization:
        auth_str = authorization.strip()
        if auth_str.lower().startswith("bearer "):
            token = auth_str[7:].strip()
        else:
            token = auth_str

    if token:
        try:
            payload = decode_jwt_token(token)
            uid = payload.get("id") or payload.get("user_id") or payload.get("sub")
            if uid:
                user_info["id"] = str(uid)
            if payload.get("role"):
                user_info["role"] = str(payload.get("role")).lower()
            if payload.get("email"):
                user_info["email"] = str(payload.get("email")).lower()
            elif payload.get("sub") and "@" in str(payload.get("sub")):
                user_info["email"] = str(payload.get("sub")).lower()
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token Quản trị viên không hợp lệ hoặc đã hết hạn.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    # Dev bypass CHỈ bật tường minh bằng ALLOW_DEV_ADMIN_BYPASS=true và khi KHÔNG có thông tin non-admin
    env = os.getenv("ENVIRONMENT", "development").lower()
    allow_dev_bypass = os.getenv("ALLOW_DEV_ADMIN_BYPASS", "false").strip().lower() == "true"
    if (
        allow_dev_bypass
        and env in ["development", "dev", "local"]
        and not token
        and not user_info.get("id")
        and not user_info.get("role")
        and not user_info.get("email")
    ):
        return {
            "id": "usr-adm-quizgen",
            "role": "admin",
            "email": "quizgen.ai.team@gmail.com",
        }

    if not user_info.get("id"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Yêu cầu xác thực tài khoản Quản trị viên.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    is_admin_role = (user_info.get("role") or "") in ("admin", "super_admin")
    is_admin_email = (user_info.get("email") or "") == "quizgen.ai.team@gmail.com"
    if not (is_admin_role or is_admin_email):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tài khoản không có quyền Quản trị viên (Admin).",
        )

    return user_info


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
) -> Dict[str, Any]:
    """Authenticate any logged-in user (lecturer, student, HOD, or admin)."""
    trusted_gw = _is_trusted_gateway(x_internal_gateway_secret)
    user_info = {
        "id": x_user_id.strip() if (trusted_gw and x_user_id) else None,
        "role": x_user_role.strip().lower() if (trusted_gw and x_user_role) else None,
        "email": x_user_email.strip().lower() if (trusted_gw and x_user_email) else None,
    }
    token = None
    if credentials and credentials.credentials:
        token = credentials.credentials.strip()
    elif authorization:
        auth_str = authorization.strip()
        token = auth_str[7:].strip() if auth_str.lower().startswith("bearer ") else auth_str
    if token:
        try:
            payload = decode_jwt_token(token)
            uid = payload.get("id") or payload.get("user_id") or payload.get("sub")
            if uid:
                user_info["id"] = str(uid)
            if payload.get("role"):
                user_info["role"] = str(payload.get("role")).lower()
            if payload.get("email"):
                user_info["email"] = str(payload.get("email")).lower()
            elif payload.get("sub") and "@" in str(payload.get("sub")):
                user_info["email"] = str(payload.get("sub")).lower()
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Phiên đăng nhập không hợp lệ hoặc đã hết hạn.",
                headers={"WWW-Authenticate": "Bearer"},
            )
    if not user_info.get("id"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập để thực hiện thao tác này.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user_info
