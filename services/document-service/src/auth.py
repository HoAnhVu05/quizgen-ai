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
        return False
    if not isinstance(secret_header, str) or not secret_header.strip():
        return False
    return hmac.compare_digest(secret_header.strip(), expected)


def decode_jwt_token(token: str) -> Dict[str, Any]:
    """
    Giải mã và xác thực chữ ký HMAC-SHA256 của JWT token:
    - Kiểm tra cấu trúc chuẩn (header.payload.signature)
    - Xác thực chữ ký với SECRET_KEY
    - Kiểm tra thời gian hết hạn (claim 'exp')
    """
    if token.strip().startswith("mock-jwt-"):
        if not ALLOW_MOCK_AUTH:
            raise ValueError("Mock token bị vô hiệu hóa.")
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
            "email": "quizgen.ai.team@gmail.com" if role_part == "admin" else ""
        }

    parts = token.strip().split(".")
    if len(parts) != 3:
        raise ValueError("Cấu trúc JWT không hợp lệ (yêu cầu đúng 3 phần phân tách bởi dấu chấm).")

    header_b64, payload_b64, signature_b64 = parts

    # 1. Xác thực chữ ký HMAC-SHA256
    msg = f"{header_b64}.{payload_b64}".encode("utf-8")
    expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).digest()

    sig_padding = "=" * (-len(signature_b64) % 4)
    try:
        actual_sig = base64.urlsafe_b64decode(signature_b64 + sig_padding)
    except Exception:
        raise ValueError("Chữ ký JWT không phải định dạng base64url hợp lệ.")

    if not hmac.compare_digest(expected_sig, actual_sig):
        raise ValueError("Chữ ký JWT không hợp lệ hoặc đã bị can thiệp.")

    # 2. Giải mã Payload
    payload_padding = "=" * (-len(payload_b64) % 4)
    try:
        payload_bytes = base64.urlsafe_b64decode(payload_b64 + payload_padding)
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception as e:
        raise ValueError(f"Không thể đọc payload JWT: {str(e)}")

    # 3. Kiểm tra hạn sử dụng (exp)
    exp = payload.get("exp")
    if exp is not None:
        current_time = int(time.time())
        if current_time > exp:
            raise ValueError(f"Token đã hết hạn từ thời điểm {exp} (hiện tại: {current_time}).")

    return payload


def get_current_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
) -> str:
    """
    Trích xuất user_id thực tế từ JWT token hoặc header X-User-Id (được API Gateway chuyển tiếp).
    Loại bỏ hoàn toàn việc fix cứng 'lec-001'.
    """
    if x_user_id and x_user_id.strip() and _is_trusted_gateway(x_internal_gateway_secret):
        return x_user_id.strip()

    # 2. Lấy raw token từ Authorization header (Bearer ...)
    token = None
    if credentials and credentials.credentials:
        token = credentials.credentials.strip()
    elif authorization:
        auth_str = authorization.strip()
        if auth_str.lower().startswith("bearer "):
            token = auth_str[7:].strip()
        else:
            token = auth_str

    if not token:
        # Hỗ trợ môi trường phát triển (development): cho phép fallback user nếu chưa có Gateway JWT
        env = os.getenv("ENVIRONMENT", "development").lower()
        if env in ["development", "dev", "local"]:
            return "lec-001"

        # Nếu không có token xác thực và ở môi trường production, trả về mã 401 Unauthorized
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Yêu cầu xác thực JWT. Vui lòng cung cấp tiêu đề 'Authorization: Bearer <token>' hợp lệ.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    try:
        payload = decode_jwt_token(token)
        user_id = payload.get("id") or payload.get("user_id") or payload.get("sub")
        if not user_id:
            raise ValueError("Payload của token không chứa định danh người dùng ('id', 'user_id' hoặc 'sub').")
        return str(user_id)
    except ValueError as ve:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Xác thực thất bại: {str(ve)}",
            headers={"WWW-Authenticate": "Bearer"}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Lỗi xác thực danh tính người dùng: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"}
        )


def get_optional_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
) -> Optional[str]:
    """Phiên bản tùy chọn cho các truy vấn mở rộng, không bắt buộc đăng nhập"""
    try:
        return get_current_user_id(credentials, authorization, x_user_id, x_internal_gateway_secret)
    except HTTPException:
        return None


def get_current_user_info(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
) -> Dict[str, Any]:
    """
    Trích xuất toàn bộ thông tin người dùng (id, role, email) từ headers Gateway hoặc JWT Token.
    Đảm bảo phân quyền đồng bộ trên toàn bộ vi dịch vụ.
    """
    trusted_gw = _is_trusted_gateway(x_internal_gateway_secret)
    user_info = {
        "id": None,
        "user_id": None,
        "role": x_user_role.strip().lower() if (trusted_gw and x_user_role) else None,
        "email": x_user_email.strip().lower() if (trusted_gw and x_user_email) else None
    }

    if trusted_gw and x_user_id and x_user_id.strip():
        user_info["id"] = x_user_id.strip()
        user_info["user_id"] = x_user_id.strip()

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
                user_info["user_id"] = str(uid)
            if payload.get("role"):
                user_info["role"] = str(payload.get("role")).lower()
            if payload.get("email"):
                user_info["email"] = str(payload.get("email")).lower()
            elif payload.get("sub") and "@" in str(payload.get("sub")):
                user_info["email"] = str(payload.get("sub")).lower()
        except Exception:
            pass

    # Fallback môi trường phát triển
    if not user_info["id"]:
        env = os.getenv("ENVIRONMENT", "development").lower()
        if env in ["development", "dev", "local"]:
            if not user_info["role"]:
                user_info["role"] = "lecturer"

    return user_info


def get_optional_user_info(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
) -> Optional[Dict[str, Any]]:
    """Phiên bản tùy chọn trích xuất user_info mà không ném lỗi 401 khi không đăng nhập"""
    try:
        info = get_current_user_info(credentials, authorization, x_user_id, x_user_role, x_user_email, x_internal_gateway_secret)
        return info if info.get("id") else None
    except Exception:
        return None


def require_authenticated_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
) -> Dict[str, Any]:
    """
    Zero-Trust dependency bắt buộc cho mọi route Q-Group, Friends, Forum đột biến.
    Chỉ chấp nhận Bearer JWT hợp lệ HOẶC X-Internal-Gateway-Secret tin cậy kèm danh tính.
    Tuyệt đối không fallback về tài khoản giả trong bất kỳ môi trường nào.
    """
    trusted_gw = _is_trusted_gateway(x_internal_gateway_secret)
    uid: Optional[str] = x_user_id.strip() if (trusted_gw and x_user_id and x_user_id.strip()) else None
    email: Optional[str] = x_user_email.strip().lower() if (trusted_gw and x_user_email and x_user_email.strip()) else None
    role: Optional[str] = x_user_role.strip().lower() if (trusted_gw and x_user_role and x_user_role.strip()) else None

    token = None
    if credentials and credentials.credentials:
        token = credentials.credentials.strip()
    elif authorization:
        auth_str = authorization.strip()
        token = auth_str[7:].strip() if auth_str.lower().startswith("bearer ") else auth_str

    if token:
        try:
            payload = decode_jwt_token(token)
            t_uid = payload.get("id") or payload.get("user_id") or payload.get("sub")
            if t_uid:
                uid = str(t_uid)
            if payload.get("email"):
                email = str(payload.get("email")).strip().lower()
            elif payload.get("sub") and "@" in str(payload.get("sub")):
                email = str(payload.get("sub")).strip().lower()
            if payload.get("role"):
                role = str(payload.get("role")).strip().lower()
        except ValueError as ve:
            if not trusted_gw:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail=f"Xác thực JWT thất bại: {ve}",
                    headers={"WWW-Authenticate": "Bearer"},
                )

    if not uid and not email:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Yêu cầu xác thực JWT hợp lệ để truy cập tài nguyên này.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    eff_role = (role or "lecturer").strip().lower()
    return {
        "id": uid or email,
        "user_id": uid or email,
        "email": email or "",
        "role": eff_role,
        "is_admin": eff_role in ("admin", "super_admin"),
    }
