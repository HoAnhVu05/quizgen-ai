# -*- coding: utf-8 -*-
"""Account registration endpoints (OTP + proof verification)."""

from __future__ import annotations

import hashlib
import logging
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth_profiles import _ensure_role_profile, serialize_user
from ..auth_security import _is_registration_allowed, _is_strong_password, _validate_email_syntax, hash_password
from ..database import get_db
from ..lecturer_verify import _ai_verify_lecturer_proof
from ..models import LecturerCreate, UserDB, UserTokenDB, get_portal_scope_for_role
from ..otp_mail import RegisterSendOtpRequest, RegisterVerifyOtpRequest, _issue_otp_token, _send_otp_email_smtp, _verify_otp_token

logger = logging.getLogger("auth-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.post("/register/send-otp")
@router.post("/auth/register/send-otp")
def register_send_otp(req_data: RegisterSendOtpRequest, db: Session = Depends(get_db)):
    """Bước 1 Đăng ký: Gửi mã OTP 6 chữ số xác nhận email trước khi tạo tài khoản."""
    if not _is_registration_allowed():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cổng đăng ký tự do hiện đang tạm khóa bởi Quản trị viên. Vui lòng liên hệ Ban Quản trị để được cấp tài khoản."
        )
    normalized_email = _validate_email_syntax(req_data.email, "email đăng ký")
    existing = db.execute(select(UserDB).filter(func.lower(UserDB.email) == normalized_email)).scalar_one_or_none()
    if existing:
        if getattr(existing, "status", None) == "deleted":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email này thuộc tài khoản đã bị xóa tạm (đang trong Thùng rác). Vui lòng liên hệ Quản trị viên để khôi phục tài khoản và dữ liệu cũ."
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tài khoản email này đã được đăng ký trong hệ thống."
        )

    reg_key = f"reg:{normalized_email}"
    otp = _issue_otp_token(db, reg_key)
    email_sent, err_msg = _send_otp_email_smtp(
        normalized_email,
        otp,
        purpose="register",
        admin_email=(req_data.full_name or "").strip() or None,
    )
    if not email_sent:
        print(f"[AUTH-SERVICE REGISTER] Không thể gửi SMTP ({err_msg}).")
        raise HTTPException(
            status_code=503,
            detail=f"Không thể gửi email xác nhận OTP về {normalized_email}: {err_msg}"
        )

    print(f"[AUTH-SERVICE REGISTER] Đã gửi OTP xác nhận đăng ký tới {normalized_email}.")
    return {
        "status": "success",
        "email_sent": True,
        "email": normalized_email,
        "expires_in": 300,
        "message": f"Đã gửi mã xác nhận OTP 6 chữ số về email {normalized_email}."
    }

@router.post("/register/verify-otp")
@router.post("/auth/register/verify-otp")
def register_verify_otp(req_data: RegisterVerifyOtpRequest, db: Session = Depends(get_db)):
    """Bước 2 Đăng ký: Xác minh OTP hợp lệ trước khi hiển thị 2 lựa chọn vai trò (HS/SV hoặc Giảng viên)."""
    normalized_email = _validate_email_syntax(req_data.email, "email đăng ký")
    _verify_otp_token(db, f"reg:{normalized_email}", req_data.otp, consume=False)
    return {"status": "success", "verified": True, "email": normalized_email}

@router.post("/register")
@router.post("/auth/register")
def register(user_in: LecturerCreate, db: Session = Depends(get_db)):
    """
    Đăng ký tài khoản người dùng mới:
    - Kiểm tra cổng đăng ký tự do từ cấu hình Admin (allow_registration)
    - Xác minh mã OTP 6 chữ số đã gửi về email đăng ký
    - Nếu đã điền đầy đủ thông tin (Họ tên, Trường, Khoa) -> profile_completed = True
    - Nếu là đăng ký nhanh chỉ có Email/Password -> profile_completed = False (yêu cầu điền tiếp thông tin)
    """
    if not _is_registration_allowed():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cổng đăng ký tự do hiện đang tạm khóa bởi Quản trị viên. Vui lòng liên hệ Ban Quản trị để được cấp tài khoản."
        )
    normalized_email = user_in.email.strip().lower()
    existing = db.execute(select(UserDB).filter(func.lower(UserDB.email) == normalized_email)).scalar_one_or_none()
    if existing:
        if getattr(existing, "status", None) == "deleted":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email này thuộc tài khoản đã bị xóa tạm (đang trong Thùng rác). Vui lòng liên hệ Quản trị viên để khôi phục tài khoản và dữ liệu cũ."
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tài khoản email này đã được đăng ký trong hệ thống."
        )

    _verify_otp_token(db, f"reg:{normalized_email}", (user_in.otp or "").strip(), consume=True)

    raw_role = (user_in.role or "student").strip().lower()
    role = "lecturer" if raw_role == "lecturer" else "student"
    count = db.query(UserDB).count()
    user_id = f"usr-{role[:3]}-{count + 1:03d}"

    full_name = (user_in.full_name or "").strip()
    university = (user_in.university or "").strip()
    department = (user_in.department or "").strip()
    academic_title = (user_in.academic_title or ("Sinh viên" if role == "student" else "TS.")).strip()

    proof_data = (user_in.proof_file_data or "").strip()
    proof_name = (user_in.proof_file_name or "").strip()
    proof_note = (user_in.proof_note or "").strip()
    if role == "lecturer" and not proof_data and len(proof_note) < 5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Vui lòng tải lên ảnh/PDF minh chứng Giảng viên hoặc nhập thông tin xác minh công tác."
        )
    if proof_data and len(proof_data) > 7_500_000:
        raise HTTPException(status_code=400, detail="Tệp minh chứng vượt quá dung lượng tối đa (~5MB).")

    ai_review = None
    is_pending_lecturer = False
    final_proof_note = proof_note
    reviewed_by = None
    reviewed_at = None

    if role == "lecturer":
        ai_review = _ai_verify_lecturer_proof(
            full_name=full_name,
            email=normalized_email,
            university=university,
            department=department,
            proof_note=proof_note,
            proof_name=proof_name,
            proof_data=proof_data,
        )
        conf_pct = int(round(float(ai_review.get("confidence") or 0.0) * 100))
        # Quanta AI chỉ đóng vai trò Sơ loại & Gợi ý; quyền kích hoạt Giảng viên do Ban Quản trị duyệt
        is_pending_lecturer = True
        verdict_tag = "Đề xuất duyệt" if ai_review.get("credible") else "Cần kiểm tra kỹ"
        tag = f"[Quanta AI Sơ loại — {verdict_tag} ({conf_pct}%): {ai_review.get('reason')}]"
        final_proof_note = f"{proof_note}\n{tag}".strip()

    new_user = UserDB(
        id=user_id,
        email=normalized_email,
        full_name=full_name,
        academic_title=academic_title,
        staff_id=(user_in.student_code or "").strip(),
        university=university,
        department=department,
        password_hash=hash_password(user_in.password),
        role=role,
        is_active=True,
        status="pending_approval" if is_pending_lecturer else "active",
        verification_status="pending" if is_pending_lecturer else "approved",
        proof_file_url=proof_data or None,
        proof_file_name=proof_name or None,
        proof_note=final_proof_note or None,
        reviewed_by=reviewed_by,
        reviewed_at=reviewed_at,
        created_at=_main().datetime.now(timezone.utc).replace(tzinfo=None)
    )
    db.add(new_user)
    db.flush()
    # Khởi tạo lười duy nhất hồ sơ tương ứng tư cách đăng ký (student không bao giờ tạo hồ sơ staff)
    active_prof = _ensure_role_profile(db, new_user, get_portal_scope_for_role(role))
    db.commit()
    db.refresh(new_user)

    if is_pending_lecturer:
        return {
            "status": "pending_approval",
            "pending_approval": True,
            "ai_review": ai_review,
            "message": f"Quanta AI đã tiếp nhận hồ sơ sơ loại và chuyển Ban Quản Trị phê duyệt: {ai_review.get('reason') if ai_review else ''}",
            "user": serialize_user(new_user, db=db),
        }

    sid = uuid.uuid4().hex[:16]
    access_token = _main().create_access_token(new_user, session_id=sid, db=db, profile=active_prof)
    refresh_token, refresh_exp = _main().create_refresh_token(new_user, session_id=sid, db=db, profile=active_prof)
    token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
    db.add(UserTokenDB(
        id=f"tok-{uuid.uuid4().hex[:12]}",
        user_id=new_user.id,
        token_hash=token_hash,
        token_type="refresh",
        session_id=sid,
        device_info="web_register",
        expires_at=refresh_exp,
        revoked=False
    ))
    db.commit()

    user_data = serialize_user(new_user, db=db)
    return {
        **user_data,
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "expires_in": _main().ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": user_data,
    }
