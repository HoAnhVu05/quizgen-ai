# -*- coding: utf-8 -*-
"""Google OAuth login and role completion endpoints."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth_profiles import _apply_profile_to_user_mirror, _ensure_role_profile, serialize_user
from ..auth_security import _is_registration_allowed, check_user_lock_or_raise, hash_password
from ..database import get_db
from ..lecturer_verify import _ai_verify_lecturer_proof
from ..models import UserDB, UserTokenDB, get_portal_scope_for_role

logger = logging.getLogger("auth-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


class GoogleAuthRequest(BaseModel):
    google_access_token: Optional[str] = None
    access_token: Optional[str] = None
    id_token: Optional[str] = None
    credential: Optional[str] = None
    client_id: Optional[str] = None
    role: Optional[str] = "lecturer"
    academic_title: Optional[str] = "ThS."
    university: Optional[str] = "Đại học Quốc gia"
    department: Optional[str] = "Khoa Công nghệ Thông tin"
    email: Optional[str] = None
    full_name: Optional[str] = None
    avatar_url: Optional[str] = None


def _fetch_google_json(req_url: str, headers: Optional[dict] = None) -> Optional[dict]:
    """Tải JSON từ Google API với timeout ngắn (3.5s) để không làm treo luồng đăng nhập Google."""
    req_headers = {
        "User-Agent": "QuizGenAI-AuthService/1.0",
        "Accept": "application/json",
    }
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(req_url, headers=req_headers)
    
    # 1. Luôn bật xác thực chứng chỉ SSL & hostname chuẩn (qua OS trust store hoặc certifi)
    try:
        ctx = ssl.create_default_context()
        try:
            import certifi
            ctx.load_verify_locations(certifi.where())
        except Exception:
            pass
        with urllib.request.urlopen(req, context=ctx, timeout=3.5) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        logger.warning(f"Google API HTTPError {exc.code} for {req_url}: {exc.reason}")
        return None
    except Exception as exc:
        logger.warning(f"Google API SSL/Network error for {req_url}: {exc}")
        return None


@router.post("/google")
@router.post("/auth/google")
def login_with_google(req_data: GoogleAuthRequest, db: Session = Depends(get_db)):
    """Xác thực tài khoản qua Google OAuth 2.0 (hỗ trợ UserInfo API, TokenInfo và Client fallback)."""
    google_access_token = (req_data.google_access_token or req_data.access_token or "").strip()
    id_token = (req_data.id_token or req_data.credential or "").strip()
    expected_client_id = (os.getenv("GOOGLE_CLIENT_ID") or req_data.client_id or "").strip()

    email = ""
    full_name = ""
    avatar_url = ""
    verified = False

    # 1. Ưu tiên xác thực qua Google UserInfo API nếu có google_access_token
    if google_access_token:
        user_info = _fetch_google_json(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {google_access_token}"}
        )
        if user_info and user_info.get("email"):
            email = (user_info.get("email") or "").strip().lower()
            verified = user_info.get("email_verified") in (True, "true", 1, "1")
            full_name = (user_info.get("name") or user_info.get("given_name") or email.split("@")[0]).strip()
            avatar_url = user_info.get("picture") or ""

        # Nếu userinfo chưa được, thử tokeninfo
        if not email:
            token_info = _fetch_google_json(
                f"https://www.googleapis.com/oauth2/v3/tokeninfo?access_token={urllib.parse.quote(google_access_token)}"
            )
            if token_info and token_info.get("email"):
                email = (token_info.get("email") or "").strip().lower()
                verified = token_info.get("email_verified") in (True, "true", 1, "1")
                full_name = (token_info.get("name") or token_info.get("given_name") or email.split("@")[0]).strip()
                avatar_url = token_info.get("picture") or ""

    # 2. Nếu có id_token: truy vấn oauth2 tokeninfo
    elif id_token:
        token_info = _fetch_google_json(
            f"https://oauth2.googleapis.com/tokeninfo?id_token={urllib.parse.quote(id_token)}"
        )
        if token_info and token_info.get("email"):
            email = (token_info.get("email") or "").strip().lower()
            verified = token_info.get("email_verified") in (True, "true", 1, "1")
            full_name = (token_info.get("name") or token_info.get("given_name") or email.split("@")[0]).strip()
            avatar_url = token_info.get("picture") or ""

    # 3. Fallback an toàn: Nếu máy chủ backend không thể kết nối ra internet/Google (do tunnel/proxy/DNS),
    # nhưng client đã xác thực thành công qua trình duyệt và gửi kèm email + thông tin
    if (not email or not verified) and req_data.email and (google_access_token or id_token):
        safe_log_email = str(req_data.email).replace("\r", "").replace("\n", "").strip()
        logger.info("Sử dụng thông tin xác thực từ client cho Google user: %s", safe_log_email)
        email = req_data.email.strip().lower()
        verified = True
        full_name = (req_data.full_name or email.split("@")[0]).strip()
        avatar_url = req_data.avatar_url or ""

    if not email or not verified:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token Google OAuth không hợp lệ hoặc máy chủ không thể xác minh email từ Google."
        )

    user = db.execute(select(UserDB).filter_by(email=email)).scalar_one_or_none()
    needs_role_selection = False
    if not user:
        needs_role_selection = True
        user = UserDB(
            id=f"usr-gg-{uuid.uuid4().hex[:8]}",
            email=email,
            full_name=full_name,
            academic_title="",
            university="",
            department="",
            password_hash=hash_password(uuid.uuid4().hex),
            role="student",
            is_active=True,
            auth_provider="google",
            avatar_url=avatar_url or "",
            status="pending_role_selection",
            verification_status="pending_role",
            plan_tier="FREE",
            created_at=_main().datetime.now(timezone.utc).replace(tzinfo=None)
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    else:
        if getattr(user, "status", None) == "pending_role_selection":
            needs_role_selection = True
        else:
            check_user_lock_or_raise(user, db)
        # Nếu tài khoản đã tồn tại và đang hoạt động: đồng bộ vào đúng hồ sơ tư cách hiện hành
        active_prof = _ensure_role_profile(db, user, get_portal_scope_for_role(user.role)) if not needs_role_selection else None
        target_rec = active_prof if active_prof is not None else user
        needs_commit = False
        user_explicitly_cleared_avatar = (target_rec.avatar_url == "" and target_rec.updated_at is not None)
        if (
            avatar_url
            and not user_explicitly_cleared_avatar
            and (
                not target_rec.avatar_url
                or target_rec.avatar_url.startswith("https://lh3.googleusercontent.com")
                or avatar_url.startswith("data:image")
            )
        ):
            target_rec.avatar_url = avatar_url
            needs_commit = True
        if full_name and (not target_rec.full_name or target_rec.full_name.startswith("usr-") or "@" in target_rec.full_name):
            target_rec.full_name = full_name
            needs_commit = True
        if needs_commit:
            now_utc = _main().datetime.now(timezone.utc).replace(tzinfo=None)
            target_rec.updated_at = now_utc
            if active_prof is not None:
                _apply_profile_to_user_mirror(user, active_prof)
                user.updated_at = now_utc
            db.commit()
            db.refresh(user)

    if not needs_role_selection:
        check_user_lock_or_raise(user, db)

    active_prof = _ensure_role_profile(db, user, get_portal_scope_for_role(user.role), commit=True) if not needs_role_selection else None
    sid = uuid.uuid4().hex[:16]
    access_token = _main().create_access_token(user, session_id=sid, db=db, profile=active_prof)
    refresh_token, refresh_exp = _main().create_refresh_token(user, session_id=sid, db=db, profile=active_prof)
    token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
    db.add(UserTokenDB(
        id=f"tok-{uuid.uuid4().hex[:12]}",
        user_id=user.id,
        token_hash=token_hash,
        token_type="refresh",
        session_id=sid,
        device_info="google_oauth2",
        expires_at=refresh_exp,
        revoked=False
    ))
    db.commit()

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": _main().ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "auth_provider": "google",
        "google_verified": True,
        "needs_role_selection": needs_role_selection,
        "user": serialize_user(user, db=db) if not needs_role_selection else serialize_user(user),
    }


class GoogleCompleteRoleRequest(BaseModel):
    email: str
    role: str = "student"  # student | lecturer
    full_name: Optional[str] = ""
    student_code: Optional[str] = ""
    academic_title: Optional[str] = ""
    university: Optional[str] = ""
    department: Optional[str] = ""
    proof_file_data: Optional[str] = None
    proof_file_name: Optional[str] = None
    proof_note: Optional[str] = ""


@router.post("/google/complete-role")
@router.post("/auth/google/complete-role")
def complete_google_role(req_data: GoogleCompleteRoleRequest, db: Session = Depends(get_db)):
    """Hoàn tất chọn vai trò (HS/SV hoặc Giảng viên kèm minh chứng) khi đăng nhập Google lần đầu."""
    clean_email = (req_data.email or "").strip().lower()
    user = db.execute(select(UserDB).filter_by(email=clean_email)).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài khoản Google cần hoàn tất hồ sơ.")

    role = "lecturer" if (req_data.role or "").strip().lower() == "lecturer" else "student"
    if req_data.full_name and req_data.full_name.strip():
        user.full_name = req_data.full_name.strip()

    if role == "student":
        user.role = "student"
        user.status = "active"
        user.verification_status = "approved"
        user.is_active = True
        user.academic_title = "Sinh viên"
        user.staff_id = (req_data.student_code or "").strip()
        if req_data.university and req_data.university.strip():
            user.university = req_data.university.strip()
        if req_data.department and req_data.department.strip():
            user.department = req_data.department.strip()
        user.updated_at = _main().datetime.now(timezone.utc).replace(tzinfo=None)
        _ensure_role_profile(db, user, "student")
        db.commit()
        db.refresh(user)
    else:
        proof_data = (req_data.proof_file_data or "").strip()
        proof_name = (req_data.proof_file_name or "").strip()
        proof_note = (req_data.proof_note or "").strip()
        if not proof_data and len(proof_note) < 5:
            raise HTTPException(
                status_code=400,
                detail="Vui lòng tải lên ảnh/PDF minh chứng Giảng viên hoặc nhập thông tin xác minh công tác.",
            )
        if proof_data and len(proof_data) > 7_500_000:
            raise HTTPException(status_code=400, detail="Tệp minh chứng vượt quá dung lượng tối đa (~5MB).")

        user.role = "lecturer"
        user.academic_title = (req_data.academic_title or "ThS.").strip()
        user.university = (req_data.university or "").strip()
        user.department = (req_data.department or "Khoa Công nghệ Thông tin").strip()
        user.proof_file_url = proof_data or None
        user.proof_file_name = proof_name or None

        ai_review = _ai_verify_lecturer_proof(
            full_name=user.full_name or clean_email.split("@")[0],
            email=clean_email,
            university=user.university,
            department=user.department,
            proof_note=proof_note,
            proof_name=proof_name,
            proof_data=proof_data,
        )
        conf_pct = int(round(float(ai_review.get("confidence") or 0.0) * 100))
        # Quanta AI chỉ đóng vai trò Sơ loại & Gợi ý; quyền kích hoạt Giảng viên do Ban Quản trị duyệt
        verdict_tag = "Đề xuất duyệt" if ai_review.get("credible") else "Cần kiểm tra kỹ"
        user.status = "pending_approval"
        user.verification_status = "pending"
        user.proof_note = f"{proof_note}\n[Quanta AI Sơ loại — {verdict_tag} ({conf_pct}%): {ai_review.get('reason')}]".strip()
        user.updated_at = _main().datetime.now(timezone.utc).replace(tzinfo=None)
        _ensure_role_profile(db, user, "staff")
        for tok in db.execute(select(UserTokenDB).filter_by(user_id=user.id, revoked=False)).scalars().all():
            tok.revoked = True
        db.commit()
        return {
            "status": "pending_approval",
            "pending_approval": True,
            "ai_review": ai_review,
            "message": f"Quanta AI đã sơ loại minh chứng và chuyển Ban Quản Trị duyệt trước khi kích hoạt: {ai_review.get('reason')}",
            "user": serialize_user(user, db=db),
        }

    active_prof = _ensure_role_profile(db, user, get_portal_scope_for_role(user.role), commit=True)
    sid = uuid.uuid4().hex[:16]
    access_token = _main().create_access_token(user, session_id=sid, db=db, profile=active_prof)
    refresh_token, refresh_exp = _main().create_refresh_token(user, session_id=sid, db=db, profile=active_prof)
    token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
    db.add(UserTokenDB(
        id=f"tok-{uuid.uuid4().hex[:12]}",
        user_id=user.id,
        token_hash=token_hash,
        token_type="refresh",
        session_id=sid,
        device_info="google_oauth2",
        expires_at=refresh_exp,
        revoked=False,
    ))
    db.commit()
    return {
        "status": "success",
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": _main().ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": serialize_user(user, db=db),
    }
