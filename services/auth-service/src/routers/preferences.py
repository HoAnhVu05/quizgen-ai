# -*- coding: utf-8 -*-
"""User preferences endpoints for auth-service."""

from __future__ import annotations

import hashlib
import json
import logging
import sys
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

try:
    from jose import jwt
except ImportError:
    import jwt

from ..auth_profiles import _resolve_user_from_token_payload
from ..auth_security import _is_token_blocked_by_barrier, _is_trusted_gateway_secret, _resolve_authenticated_actor, check_user_lock_or_raise
from ..database import Base, engine, get_db
from ..models import UserDB, UserPreferencesDB, UserPreferencesResponse, UserPreferencesUpdateRequest, UserRoleProfileDB

logger = logging.getLogger("auth-service")
router = APIRouter()
_PREFERENCES_TABLE_READY = False


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


def _ensure_user_preferences_table() -> None:
    """Đảm bảo bảng user_preferences (và các bảng auth nền) tồn tại ngay cả khi bỏ qua lifespan startup."""
    global _PREFERENCES_TABLE_READY
    if _PREFERENCES_TABLE_READY:
        return
    try:
        Base.metadata.create_all(bind=engine)
        _PREFERENCES_TABLE_READY = True
    except Exception as exc:
        logger.warning(f"[PREFERENCES] Không thể tự tạo bảng user_preferences: {exc}")

def _resolve_preferences_user_key(
    db: Session,
    token: Optional[str],
    authorization: Optional[str],
    x_user_id: Optional[str],
    x_user_email: Optional[str],
    x_internal_gateway_secret: Optional[str],
) -> str:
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
            pass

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
            fallback_key = (x_user_email or x_user_id or "").strip().lower()
            if fallback_key:
                return fallback_key

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.",
        )

    check_user_lock_or_raise(user, db)
    return (user.email or user.id).strip().lower()


def _parse_json_str_list(raw_json: Optional[str]) -> List[str]:
    if not raw_json:
        return []
    try:
        data = json.loads(raw_json)
        if isinstance(data, list):
            return [str(x).strip() for x in data if str(x).strip()]
    except Exception:
        pass
    return []


def _serialize_preferences(user_key: str, row: Optional[UserPreferencesDB]) -> UserPreferencesResponse:
    if row is None:
        return UserPreferencesResponse(
            userKey=user_key,
            mutedGroups=[],
            pinnedGroups=[],
            showParticles=True,
            visualMode=True,
            updatedAt=None,
        )
    return UserPreferencesResponse(
        userKey=row.user_key,
        mutedGroups=_parse_json_str_list(row.muted_groups_json),
        pinnedGroups=_parse_json_str_list(row.pinned_groups_json),
        showParticles=bool(row.show_particles),
        visualMode=bool(row.visual_mode),
        updatedAt=row.updated_at,
    )


@router.get(
    "/preferences",
    response_model=UserPreferencesResponse,
    tags=["quanta_tool"],
    description="Lấy cấu hình tùy chọn cá nhân của giảng viên (nhóm ghim, tắt thông báo, hiệu ứng giao diện).",
)
@router.get("/auth/preferences", response_model=UserPreferencesResponse)
def get_user_preferences(
    token: Optional[str] = Depends(_main().oauth2_scheme),
    authorization: Optional[str] = Header(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    db: Session = Depends(get_db),
):
    """Đọc tùy chọn cá nhân (mutedGroups, pinnedGroups, showParticles, visualMode) của tài khoản hiện tại."""
    _ensure_user_preferences_table()
    user_key = _resolve_preferences_user_key(
        db, token, authorization, x_user_id, x_user_email, x_internal_gateway_secret
    )
    row = db.execute(select(UserPreferencesDB).filter_by(user_key=user_key)).scalar_one_or_none()
    return _serialize_preferences(user_key, row)


@router.put(
    "/preferences",
    response_model=UserPreferencesResponse,
    tags=["quanta_tool"],
    description="Cập nhật cấu hình tùy chọn cá nhân của giảng viên (nhóm ghim, tắt thông báo, hiệu ứng giao diện).",
)
@router.put("/auth/preferences", response_model=UserPreferencesResponse)
def update_user_preferences(
    payload: UserPreferencesUpdateRequest,
    token: Optional[str] = Depends(_main().oauth2_scheme),
    authorization: Optional[str] = Header(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    db: Session = Depends(get_db),
):
    """Cập nhật tùy chọn cá nhân của tài khoản hiện tại và lưu bền vững vào CSDL."""
    _ensure_user_preferences_table()
    user_key = _resolve_preferences_user_key(
        db, token, authorization, x_user_id, x_user_email, x_internal_gateway_secret
    )
    row = db.execute(select(UserPreferencesDB).filter_by(user_key=user_key)).scalar_one_or_none()
    now_utc = _main().datetime.now(timezone.utc).replace(tzinfo=None)
    if row is None:
        row = UserPreferencesDB(
            user_key=user_key,
            muted_groups_json="[]",
            pinned_groups_json="[]",
            show_particles=True,
            visual_mode=True,
            updated_at=now_utc,
        )
        db.add(row)

    if payload.mutedGroups is not None:
        cleaned_muted = [str(x).strip() for x in payload.mutedGroups if str(x).strip()]
        row.muted_groups_json = json.dumps(cleaned_muted, ensure_ascii=False)
    if payload.pinnedGroups is not None:
        cleaned_pinned = [str(x).strip() for x in payload.pinnedGroups if str(x).strip()]
        row.pinned_groups_json = json.dumps(cleaned_pinned, ensure_ascii=False)
    if payload.showParticles is not None:
        row.show_particles = bool(payload.showParticles)
    if payload.visualMode is not None:
        row.visual_mode = bool(payload.visualMode)
    row.updated_at = now_utc

    db.commit()
    db.refresh(row)
    return _serialize_preferences(user_key, row)
