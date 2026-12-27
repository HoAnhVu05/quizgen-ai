# -*- coding: utf-8 -*-
"""User profile update, lookup/search, and avatars endpoints."""

from __future__ import annotations

import hashlib
import logging
import re
import sys
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

try:
    from jose import jwt
except ImportError:
    import jwt

from ..auth_profiles import _apply_profile_to_user_mirror, _ensure_role_profile, _get_role_profile, _resolve_user_from_token_payload, serialize_user
from ..auth_security import _is_trusted_gateway_secret, _resolve_authenticated_actor, check_user_lock_or_raise
from ..database import get_db
from ..models import LecturerResponse, UpdateProfileRequest, UserDB, UserRoleProfileDB, get_portal_scope_for_role

logger = logging.getLogger("auth-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.put(
    "/profile",
    response_model=LecturerResponse,
    tags=["quanta_tool"],
    description="Cập nhật hồ sơ giảng viên (họ tên, học hàm/học vị, khoa, trường, ảnh đại diện).",
)
@router.put("/auth/profile", response_model=LecturerResponse)
def update_profile(
    profile_in: UpdateProfileRequest,
    token: Optional[str] = Depends(_main().oauth2_scheme),
    authorization: Optional[str] = Header(None),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    db: Session = Depends(get_db)
):
    """
    Cập nhật thông tin người dùng trực tiếp vào auth.db:
    Họ tên, Học hàm/Học vị, Trường, Khoa, Vai trò.
    Hỗ trợ xác thực qua Bearer Token hoặc đối chiếu email tài khoản.
    """
    raw_token = token
    if not raw_token and authorization:
        auth_str = authorization.strip()
        if auth_str.lower().startswith("bearer "):
            raw_token = auth_str[7:].strip()
        else:
            raw_token = auth_str

    user = None
    if raw_token:
        token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        if _main().cache.is_token_revoked(token_hash):
            raise HTTPException(status_code=401, detail="Phiên làm việc đã kết thúc (Token đã bị thu hồi).")
        try:
            payload = jwt.decode(raw_token, _main().SECRET_KEY, algorithms=[_main().ALGORITHM])
            token_email = (payload.get("email") or payload.get("sub") or "").strip().lower()
            req_email = (profile_in.email or "").strip().lower()
            if req_email and token_email and req_email != token_email:
                raise HTTPException(
                    status_code=403,
                    detail="EMAIL_TOKEN_MISMATCH: Email cập nhật không khớp với tài khoản đang đăng nhập.",
                )
            user = _resolve_user_from_token_payload(db, payload)
        except HTTPException:
            raise
        except Exception:
            pass

    if not user and _is_trusted_gateway_secret(x_internal_gateway_secret):
        req_email = (profile_in.email or "").strip().lower()
        if x_user_email and x_user_email.strip():
            hdr_email = x_user_email.strip().lower()
            if req_email and req_email != hdr_email:
                raise HTTPException(
                    status_code=403,
                    detail="EMAIL_TOKEN_MISMATCH: Email cập nhật không khớp với tài khoản đang đăng nhập.",
                )
            user = db.execute(select(UserDB).filter(func.lower(UserDB.email) == hdr_email)).scalar_one_or_none()
        if not user and x_user_id and x_user_id.strip():
            uid = x_user_id.strip()
            user = db.execute(select(UserDB).filter_by(id=uid)).scalar_one_or_none()
            if not user:
                prof = db.execute(select(UserRoleProfileDB).filter_by(scoped_user_id=uid)).scalar_one_or_none()
                if prof:
                    user = db.execute(select(UserDB).filter_by(id=prof.user_id)).scalar_one_or_none()
            if user and req_email and (user.email or "").strip().lower() != req_email:
                raise HTTPException(
                    status_code=403,
                    detail="EMAIL_TOKEN_MISMATCH: Email cập nhật không khớp với tài khoản đang đăng nhập.",
                )
        if user:
            check_user_lock_or_raise(user, db)

    if not user:
        raise HTTPException(status_code=401, detail="Yêu cầu tiêu đề Authorization (Bearer JWT) hợp lệ để cập nhật hồ sơ.")

    try:
        active_scope = get_portal_scope_for_role(user.role)
        active_prof = _ensure_role_profile(db, user, active_scope)
        if profile_in.full_name is not None and profile_in.full_name.strip():
            active_prof.full_name = profile_in.full_name.strip()
        if profile_in.academic_title is not None:
            active_prof.academic_title = profile_in.academic_title.strip()
        if profile_in.staff_id is not None:
            active_prof.staff_id = profile_in.staff_id.strip()
        if profile_in.academic_position is not None:
            active_prof.academic_position = profile_in.academic_position.strip()
        if profile_in.university is not None:
            active_prof.university = profile_in.university.strip()
        if profile_in.faculty is not None:
            active_prof.faculty = profile_in.faculty.strip()
        if profile_in.department is not None:
            active_prof.department = profile_in.department.strip()
        if profile_in.phone_number is not None:
            active_prof.phone_number = profile_in.phone_number.strip()
        if profile_in.office_room is not None:
            active_prof.office_room = profile_in.office_room.strip()
        if profile_in.primary_subjects is not None:
            ps_val = profile_in.primary_subjects
            if isinstance(ps_val, list):
                active_prof.primary_subjects = ", ".join(str(x).strip() for x in ps_val if str(x).strip())
            else:
                active_prof.primary_subjects = str(ps_val).strip()
        if profile_in.research_interests is not None:
            ri_val = profile_in.research_interests
            if isinstance(ri_val, list):
                active_prof.research_interests = ", ".join(str(x).strip() for x in ri_val if str(x).strip())
            else:
                active_prof.research_interests = str(ri_val).strip()
        if profile_in.bio is not None:
            active_prof.bio = profile_in.bio.strip()
        if profile_in.avatar_url is not None:
            clean_avt = profile_in.avatar_url.strip()
            if clean_avt:
                if "$IMAGE_" in clean_avt.upper() or not re.match(
                    r"^(?:https?://|/|data:image/[a-z0-9.+-]+;base64,)",
                    clean_avt,
                    re.IGNORECASE,
                ):
                    raise HTTPException(
                        status_code=400,
                        detail="INVALID_AVATAR_URL: URL ảnh đại diện không hợp lệ (không chấp nhận placeholder hoặc định dạng ngoài ảnh/URL).",
                    )
            active_prof.avatar_url = clean_avt
        now_utc = _main().datetime.now(timezone.utc).replace(tzinfo=None)
        active_prof.updated_at = now_utc

        # Không cho phép tự leo thang role qua PUT /profile (Student không thể tự lên Lecturer; Admin đổi vai trò trong Admin Portal)
        if (
            profile_in.role
            and profile_in.role.strip().lower() in ("lecturer", "head_of_department")
            and (user.role or "").lower() in ("lecturer", "head_of_department")
        ):
            user.role = profile_in.role.strip().lower()

        # Chỉ đồng bộ các trường hiển thị lên users cho tư cách đang kích hoạt; hồ sơ của tư cách còn lại vẫn giữ nguyên 100%
        _apply_profile_to_user_mirror(user, active_prof)
        user.updated_at = now_utc

        db.commit()
        db.refresh(user)
        logger.info(f"[AUTH PROFILE UPDATED] User {user.email} ({active_scope}) -> {active_prof.academic_title} {active_prof.full_name}")
        return serialize_user(user, db=db)
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        logger.error(f"[AUTH PROFILE UPDATE ERROR] {e}")
        raise HTTPException(status_code=500, detail=f"Lỗi cập nhật hồ sơ vào cơ sở dữ liệu: {str(e)}")

@router.get(
    "/users/lookup",
    tags=["quanta_tool"],
    description="Tra cứu thông tin đồng nghiệp hoặc người dùng theo địa chỉ email.",
)
@router.get("/auth/users/lookup")
def lookup_user_by_email(
    email: str = Query(...),
    role: Optional[str] = Query(None),
    for_profile: bool = Query(False),
    token: Optional[str] = Depends(_main().oauth2_scheme),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    db: Session = Depends(get_db),
):
    """Tra cứu người dùng theo email (bắt buộc xác thực JWT/Gateway tin cậy; cấm tin ?role= từ client)."""
    _actor_key, actor_role = _resolve_authenticated_actor(
        db, token, authorization, x_user_id, x_user_email, x_user_role, x_internal_gateway_secret
    )
    clean_email = email.strip().lower()
    caller_role = actor_role
    user = db.execute(select(UserDB).filter(func.lower(UserDB.email) == clean_email)).scalar_one_or_none()
    if user:
        if getattr(user, "status", None) == "deleted":
            return {
                "exists": False,
                "message": "Tài khoản này đã bị đưa vào Thùng rác lưu trữ."
            }
        u_role = (user.role or "lecturer").strip().lower()
        # Học sinh/Sinh viên không thể tra cứu tài khoản Giảng viên qua tìm kiếm toàn cục
        # (nhưng vẫn được xem hồ sơ công khai khi mở từ Kênh học tập / Diễn đàn với for_profile=1).
        if not for_profile and caller_role == "student" and u_role in ("lecturer", "head_of_department", "admin", "super_admin"):
            return {
                "exists": False,
                "message": "Sinh viên chỉ có thể tìm kiếm bạn học hoặc liên hệ Giảng viên thông qua Kênh học tập."
            }
        # Tài khoản Quản trị luôn ẩn khỏi danh bạ tìm kiếm công khai
        if u_role in ("admin", "super_admin"):
            return {
                "exists": False,
                "message": "Không tìm thấy người dùng trong danh bạ."
            }
        prof = _get_role_profile(db, user, get_portal_scope_for_role(u_role))
        src = prof if prof is not None else user
        effective_id = prof.scoped_user_id if prof is not None else user.id
        return {
            "exists": True,
            "user": {
                "id": effective_id,
                "email": user.email,
                "fullName": (getattr(src, "full_name", None) or "").strip() or ("Sinh viên" if u_role == "student" else "Giảng viên UTH"),
                "academicTitle": getattr(src, "academic_title", None) if getattr(src, "academic_title", None) is not None else "",
                "staffId": getattr(src, "staff_id", None) or "",
                "academicPosition": getattr(src, "academic_position", None) or "",
                "faculty": getattr(src, "faculty", None) or "",
                "department": (getattr(src, "department", None) or "").strip() or "Khoa Công nghệ Thông tin",
                "university": (getattr(src, "university", None) or "").strip() or "Trường Đại học Giao thông Vận tải TP.HCM (UTH)",
                "officeRoom": getattr(src, "office_room", None) or "",
                "primarySubjects": getattr(src, "primary_subjects", None) or "",
                "researchInterests": getattr(src, "research_interests", None) or "",
                "bio": getattr(src, "bio", None) or "",
                "role": user.role,
                "avatar_url": getattr(src, "avatar_url", None) or "",
                "avatarUrl": getattr(src, "avatar_url", None) or "",
                "is_active": user.is_active
            }
        }

    # Hỗ trợ tìm kiếm & mời đồng nghiệp qua email hợp lệ ở luồng Giảng viên
    if caller_role != "student" and "@" in clean_email and "." in clean_email:
        name_guess = clean_email.split("@")[0].replace(".", " ").replace("_", " ").title()
        return {
            "exists": True,
            "is_invited": True,
            "user": {
                "id": f"usr-ext-{clean_email.replace('@', '-at-')}",
                "email": clean_email,
                "fullName": name_guess,
                "academicTitle": "ThS.",
                "department": "Khoa Công nghệ Thông tin",
                "university": "Trường Đại học Giao thông Vận tải TP.HCM (UTH)",
                "role": "lecturer",
                "is_active": True
            }
        }

    return {
        "exists": False,
        "message": "Người dùng không tồn tại trên hệ thống hoặc email chưa được dùng để đăng ký tài khoản."
    }


@router.get(
    "/users/search",
    tags=["quanta_tool"],
    description="Tìm kiếm danh bạ giảng viên/người dùng theo tên, email hoặc khoa.",
)
@router.get("/auth/users/search")
def search_users(
    q: str = Query("", min_length=0),
    role: Optional[str] = Query(None, description="Lọc vai trò: staff (lecturer/hod), student, hoặc all"),
    token: Optional[str] = Depends(_main().oauth2_scheme),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    db: Session = Depends(get_db),
):
    """Tìm kiếm nhanh người dùng theo vai trò đã xác thực; người dùng thường BẮT BUỘC nhập chính xác email đầy đủ."""
    _actor_key, caller_role_raw = _resolve_authenticated_actor(
        db, token, authorization, x_user_id, x_user_email, x_user_role, x_internal_gateway_secret
    )
    clean_q = q.strip().lower()
    is_admin_caller = caller_role_raw in ("admin", "super_admin")
    if not is_admin_caller:
        if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$", clean_q):
            return []
        stmt = select(UserDB).where(func.lower(UserDB.email) == clean_q).limit(1)
    else:
        stmt = select(UserDB)
        if clean_q:
            stmt = stmt.where(
                or_(
                    func.lower(UserDB.email).like(f"%{clean_q}%"),
                    func.lower(UserDB.full_name).like(f"%{clean_q}%"),
                    func.lower(UserDB.department).like(f"%{clean_q}%"),
                )
            )
        stmt = stmt.limit(80)
    users = db.execute(stmt).scalars().all()

    role_filter = (role or "").strip().lower()
    if not role_filter and x_user_role:
        caller_role = x_user_role.strip().lower()
        if caller_role == "student":
            role_filter = "student"
        elif caller_role in ("lecturer", "head_of_department"):
            role_filter = "all"

    # Ẩn hoàn toàn tài khoản Quản trị viên hệ thống và tách danh bạ theo luồng vai trò
    filtered_users = [
        u for u in users
        if getattr(u, "status", "active") != "deleted"
        and u.email.lower() != "quizgen.ai.team@gmail.com"
        and (u.role or "").lower() not in ["admin", "super_admin"]
        and "admin" not in u.email.lower()
        and "ban quản trị" not in (u.full_name or "").lower()
        and (
            role_filter in ("", "all")
            or (role_filter == "staff" and (u.role or "lecturer").lower() in ("lecturer", "head_of_department"))
            or (role_filter == "student" and (u.role or "").lower() == "student")
        )
    ]
    return [
        {
            "id": u.id,
            "email": u.email,
            "fullName": u.full_name or u.email.split("@")[0],
            "academicTitle": u.academic_title or "ThS.",
            "faculty": getattr(u, "faculty", None) or "",
            "department": u.department or "Khoa Công nghệ Thông tin",
            "university": u.university or "Trường Đại học Giao thông Vận tải TP.HCM (UTH)",
            "role": u.role,
            "avatar_url": getattr(u, "avatar_url", None) or "",
            "avatarUrl": getattr(u, "avatar_url", None) or "",
            "is_active": u.is_active,
        }
        for u in filtered_users
    ]

@router.get("/users/avatars")
@router.get("/auth/users/avatars")
def get_all_users_avatars(
    emails: Optional[str] = Query(None, description="Danh sách email cách nhau bằng dấu phẩy (tối đa 200)"),
    token: Optional[str] = Depends(_main().oauth2_scheme),
    authorization: Optional[str] = Header(None, alias="Authorization"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    db: Session = Depends(get_db),
):
    """Trả về ánh xạ avatar theo danh sách email được phép (bắt buộc xác thực JWT/Gateway tin cậy, chống đổ danh bạ)."""
    actor_key, actor_role = _resolve_authenticated_actor(
        db, token, authorization, x_user_id, x_user_email, x_user_role, x_internal_gateway_secret
    )
    is_admin = actor_role in ("admin", "super_admin")
    requested_emails: List[str] = []
    if emails and emails.strip():
        seen = set()
        for raw in emails.split(","):
            em = raw.strip().lower()
            if em and "@" in em and em not in seen:
                seen.add(em)
                requested_emails.append(em)
            if len(requested_emails) >= 200:
                break

    if is_admin and not requested_emails:
        users = db.execute(
            select(UserDB.email, UserDB.avatar_url).filter(
                UserDB.avatar_url.isnot(None),
                UserDB.avatar_url != "",
            ).limit(500)
        ).all()
    else:
        target_set = set(requested_emails)
        if "@" in actor_key:
            target_set.add(actor_key)
        if not target_set:
            return {"avatars": {}}
        users = db.execute(
            select(UserDB.email, UserDB.avatar_url).filter(
                func.lower(UserDB.email).in_(list(target_set)),
                UserDB.avatar_url.isnot(None),
                UserDB.avatar_url != "",
            )
        ).all()

    avatar_map = {}
    for email_val, avt in users:
        if email_val and avt:
            avatar_map[email_val.strip().lower()] = avt.strip()
    return {"avatars": avatar_map}
