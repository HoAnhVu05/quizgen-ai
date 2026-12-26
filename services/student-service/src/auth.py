import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any, Dict, Optional

from fastapi import Depends, Header, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

SECRET_KEY = os.getenv("SECRET_KEY", "quizgen-super-secret-academic-key-2026")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ALLOW_MOCK_AUTH = os.getenv("ALLOW_MOCK_AUTH", "false").lower() == "true"
STAFF_ROLES = {"lecturer", "head_of_department", "admin"}

security = HTTPBearer(auto_error=False)


def _is_trusted_gateway(secret_header: Optional[str]) -> bool:
    expected = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if not expected:
        return True
    if not isinstance(secret_header, str) or not secret_header.strip():
        return False
    return hmac.compare_digest(secret_header.strip(), expected)


def decode_jwt_token(token: str) -> Dict[str, Any]:
    if token.strip().startswith("mock-jwt-"):
        if not ALLOW_MOCK_AUTH:
            raise ValueError("Mock token bị vô hiệu hóa.")
        parts_mock = token.strip().split("-")
        role_part = parts_mock[3] if len(parts_mock) > 3 else "lecturer"
        return {"id": "usr-lec-005", "user_id": "usr-lec-005", "role": role_part, "sub": "usr-lec-005"}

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
        raise ValueError("Chữ ký JWT không hợp lệ.")
    if not hmac.compare_digest(expected_sig, actual_sig):
        raise ValueError("Chữ ký JWT không hợp lệ hoặc đã bị can thiệp.")

    payload_padding = "=" * (-len(payload_b64) % 4)
    try:
        payload_bytes = base64.urlsafe_b64decode(payload_b64 + payload_padding)
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Không thể đọc payload JWT: {exc}")

    exp = payload.get("exp")
    if exp is not None and int(time.time()) > int(exp):
        raise ValueError("Phiên đăng nhập đã hết hạn.")
    return payload


def require_actor(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
) -> Dict[str, str]:
    """Xác thực người dùng từ Gateway header tin cậy (chỉ khi có user claim) hoặc Bearer JWT."""
    uid = (x_user_id or "").strip()
    uemail = (x_user_email or "").strip().lower()
    urole = (x_user_role or "").strip().lower()

    token = None
    if credentials and credentials.credentials:
        token = credentials.credentials.strip()
    elif authorization and authorization.strip():
        token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else authorization.strip()

    if (uid or uemail) and _is_trusted_gateway(x_internal_gateway_secret):
        resolved_role = urole
        if not resolved_role and token:
            try:
                tok_payload = decode_jwt_token(token)
                resolved_role = str(tok_payload.get("role") or "").strip().lower()
            except Exception:
                resolved_role = ""
        return {
            "user_id": uid,
            "email": uemail,
            "role": resolved_role or "student",
        }

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập để sử dụng phân hệ Học tập & Thi cử.",
        )

    try:
        payload = decode_jwt_token(token)
        tok_uid = str(payload.get("id") or payload.get("user_id") or payload.get("sub") or "").strip()
        tok_email = str(payload.get("email") or "").strip().lower()
        tok_role = str(payload.get("role") or urole or "student").strip().lower()
        if not tok_uid and not tok_email:
            raise ValueError("Token thiếu thông tin định danh.")
        return {
            "user_id": tok_uid,
            "email": tok_email or uemail,
            "role": tok_role,
        }
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Phiên đăng nhập không hợp lệ: {exc}",
        )


def require_staff_actor(actor: Dict[str, str] = Depends(require_actor)) -> Dict[str, str]:
    if actor.get("role") not in STAFF_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Giảng viên, Trưởng bộ môn hoặc Quản trị viên mới được phép thực hiện thao tác này.",
        )
    return actor


def require_admin_or_internal(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_service_caller: Optional[str] = Header(None, alias="X-Service-Caller"),
) -> Dict[str, str]:
    if (x_service_caller or "").strip().lower() == "admin-service" and _is_trusted_gateway(x_internal_gateway_secret):
        expected = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
        if expected or (x_user_role or "").strip().lower() == "admin":
            return {"user_id": "service:admin-service", "email": "", "role": "admin"}

    actor = require_actor(
        credentials=credentials,
        authorization=authorization,
        x_user_id=x_user_id,
        x_user_email=x_user_email,
        x_user_role=x_user_role,
        x_internal_gateway_secret=x_internal_gateway_secret,
    )
    if actor.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Quản trị viên hệ thống mới được phép truy cập báo cáo toàn sàn.",
        )
    return actor


def assert_email_owner(actor: Dict[str, str], target_email: Optional[str]) -> None:
    if actor.get("role") == "admin":
        return
    actor_email = (actor.get("email") or "").strip().lower()
    tgt = (target_email or "").strip().lower()
    if actor_email and tgt and actor_email != tgt:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bạn không có quyền truy cập dữ liệu của tài khoản khác.",
        )


def assert_group_owner(
    actor: Dict[str, str],
    group: Any,
    db: Any = None,
    *,
    require_primary_owner: bool = False,
) -> None:
    if actor.get("role") == "admin":
        return
    actor_email = (actor.get("email") or "").strip().lower()
    actor_uid = (actor.get("user_id") or "").strip()
    owner_email = str(getattr(group, "lecturer_email", "") or "").strip().lower()
    owner_uid = str(getattr(group, "lecturer_id", "") or "").strip()
    if (actor_email and owner_email and actor_email == owner_email) or (actor_uid and owner_uid and actor_uid == owner_uid):
        return
    if not require_primary_owner and db is not None and actor_email and (actor.get("role") or "").strip().lower() in ("lecturer", "head_of_department"):
        try:
            from sqlalchemy import select as _sa_select
            from .models import StudyGroupMemberDB

            co = db.execute(
                _sa_select(StudyGroupMemberDB).filter_by(
                    group_id=getattr(group, "id", ""),
                    student_email=actor_email,
                    member_role="co_lecturer",
                    status="approved",
                )
            ).scalar_one_or_none()
            if co:
                return
        except Exception:
            pass
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Bạn không phải giảng viên phụ trách nhóm học tập này.",
    )


def assert_group_member_or_staff(actor: Dict[str, str], group: Any, db: Any) -> str:
    """Xác minh người gọi thuộc nhóm học tập với tư cách chủ nhóm, đồng giảng viên hoặc sinh viên đã duyệt."""
    if actor.get("role") == "admin":
        return "admin"
    actor_email = (actor.get("email") or "").strip().lower()
    actor_uid = (actor.get("user_id") or "").strip()
    actor_role = (actor.get("role") or "").strip().lower()
    owner_email = str(getattr(group, "lecturer_email", "") or "").strip().lower()
    owner_uid = str(getattr(group, "lecturer_id", "") or "").strip()
    if (actor_email and owner_email and actor_email == owner_email) or (actor_uid and owner_uid and actor_uid == owner_uid):
        return "owner_lecturer"
    from sqlalchemy import select as _sa_select
    from .models import StudyGroupMemberDB

    mem = db.execute(
        _sa_select(StudyGroupMemberDB).filter_by(
            group_id=getattr(group, "id", ""),
            student_email=actor_email,
            status="approved",
        )
    ).scalar_one_or_none()
    if mem:
        if (getattr(mem, "member_role", "student") or "student") == "co_lecturer":
            if actor_role in ("lecturer", "head_of_department"):
                return "co_lecturer"
        elif actor_role == "student" or not actor_role:
            return "student"
        elif actor_role in ("lecturer", "head_of_department") and getattr(mem, "member_role", "student") == "co_lecturer":
            return "co_lecturer"
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Bạn chưa là thành viên được duyệt trong nhóm học tập này.",
    )
