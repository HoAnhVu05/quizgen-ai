# -*- coding: utf-8 -*-
"""QuizGen AI - Auth Service entrypoint (modularized)."""

import asyncio
import logging
import os
import time
import uuid
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import FastAPI
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select

from .auth_profiles import (
    PROFILE_COPY_FIELDS,
    _apply_profile_to_user_mirror,
    _ensure_role_profile,
    _get_role_profile,
    _resolve_user_from_token_payload,
    serialize_user,
)
from .auth_security import (
    _emit_session_revoked_realtime,
    _is_registration_allowed,
    _is_strong_password,
    _is_token_blocked_by_barrier,
    _is_trusted_gateway_secret,
    _parse_utc_datetime,
    _require_internal_auth_caller,
    _resolve_authenticated_actor,
    _validate_email_syntax,
    check_user_lock_or_raise,
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
)
from .cache import cache
from .database import Base, engine, get_db
from .lecturer_verify import _ai_verify_lecturer_proof
from .models import FacultyDB, UniversityDB, UserDB
from .otp_mail import (
    Admin2FASendOtpRequest,
    Admin2FAVerifyOtpRequest,
    AdminDirectResetPasswordRequest,
    ForgotPasswordRequest,
    RegisterSendOtpRequest,
    RegisterVerifyOtpRequest,
    ResetPasswordRequest,
    _issue_otp_token,
    _load_smtp_config,
    _make_2fa_key,
    _send_otp_email_smtp,
    _verify_otp_token,
)

logger = logging.getLogger("auth-service")

app = FastAPI(
    title="QuizGen AI - Auth Service",
    version="1.2.0",
    description="Microservice quản lý Tài khoản học thuật ĐHQG, Xác thực đa vai trò & Auto Refresh Token (Zero Mock Data)",
)

SECRET_KEY = os.getenv("SECRET_KEY", "quizgen-super-secret-academic-key-2026")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "30"))

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)

from .routers import account_deletion as account_deletion_router  # noqa: E402
from .routers import auth_core as auth_core_router  # noqa: E402
from .routers import auth_sessions as auth_sessions_router  # noqa: E402
from .routers import google_oauth as google_oauth_router  # noqa: E402
from .routers import internal as internal_router  # noqa: E402
from .routers import moodle_domain_auth as moodle_domain_auth_router  # noqa: E402
from .routers import preferences as preferences_router  # noqa: E402
from .routers import recovery_admin as recovery_admin_router  # noqa: E402
from .routers import register as register_router  # noqa: E402
from .routers import users as users_router  # noqa: E402



# Khởi tạo bảng CSDL (Zero Mock Accounts: Không tự động chèn tài khoản giả)
def startup_db():
    try:
        Base.metadata.create_all(bind=engine)
        
        # Tự động đảm bảo schema SQLite có đầy đủ cột token_type, Google OAuth và Khóa tài khoản
        for tok_col in [
            "token_type VARCHAR(20) DEFAULT 'refresh'",
            "session_id VARCHAR(64)",
        ]:
            try:
                with engine.begin() as conn:
                    conn.exec_driver_sql(f"ALTER TABLE user_tokens ADD COLUMN {tok_col}")
            except Exception:
                pass

        for col_def in [
            "staff_id VARCHAR(60)",
            "academic_position VARCHAR(120)",
            "faculty VARCHAR(160)",
            "phone_number VARCHAR(32)",
            "office_room VARCHAR(80)",
            "primary_subjects VARCHAR(240)",
            "research_interests VARCHAR(300)",
            "bio TEXT",
            "google_id VARCHAR(100)",
            "avatar_url TEXT",
            "auth_provider VARCHAR(30) DEFAULT 'local'",
            "status VARCHAR(30) DEFAULT 'active'",
            "lock_type VARCHAR(30)",
            "lock_reason TEXT",
            "locked_until TIMESTAMP",
            "locked_at TIMESTAMP",
            "deleted_at TIMESTAMP",
            "deleted_by VARCHAR(100)",
            "delete_reason TEXT",
            "plan_tier VARCHAR(20) DEFAULT 'free'",
            "plan_expires_at TIMESTAMP",
            "custom_quota_exams INTEGER",
            "custom_quota_storage_mb INTEGER",
        "session_revoked_before INTEGER DEFAULT 0",
        "active_keep_sid VARCHAR(64)",
        "verification_status VARCHAR(30) DEFAULT 'approved'",
        "proof_file_url TEXT",
        "proof_file_name VARCHAR(255)",
        "proof_note TEXT",
        "reject_reason TEXT",
        "reviewed_by VARCHAR(100)",
        "reviewed_at TIMESTAMP"
        ]:
            try:
                with engine.begin() as conn:
                    conn.exec_driver_sql(f"ALTER TABLE users ADD COLUMN {col_def}")
            except Exception:
                pass

        db = next(get_db())

        # Nạp danh mục trường và khoa phục vụ màn hình đăng ký/điền thông tin nếu chưa có
        if not db.query(UniversityDB).first():
            vnu = UniversityDB(id="uni-vnu", code="VNU", name="Đại học Quốc gia", city="Hà Nội", website="https://vnu.edu.vn")
            hust = UniversityDB(id="uni-hust", code="HUST", name="Đại học Bách Khoa", city="Hà Nội", website="https://hust.edu.vn")
            db.add_all([vnu, hust])
            db.commit()

            fac1 = FacultyDB(id="fac-fit", university_id="uni-vnu", code="FIT", name="Khoa Công nghệ Thông tin", dean_name="GS.TS. Lê Hoài An")
            fac2 = FacultyDB(id="fac-fba", university_id="uni-vnu", code="FBA", name="Khoa Kinh tế & Quản trị", dean_name="PGS.TS. Trần Văn Nam")
            fac3 = FacultyDB(id="fac-qa", university_id="uni-vnu", code="QA", name="Phòng Khảo thí & Đảm bảo Chất lượng", dean_name="ThS. Lê Hoàng Nam")
            db.add_all([fac1, fac2, fac3])
            db.commit()

        # 2. Chỉ khởi tạo duy nhất tài khoản Quản trị Hệ thống QuizGen AI chính thức (Zero Mock Data)
        default_accounts = [
            {
                "id": "usr-adm-quizgen",
                "email": "quizgen.ai.team@gmail.com",
                "full_name": "Ban Quản trị QuizGen AI",
                "academic_title": "Admin",
                "university": "Trường Đại học Giao thông Vận tải TP.HCM (UTH)",
                "department": "Ban Quản trị Hệ thống QuizGen AI",
                "password": "Admin@123456",
                "role": "admin"
            }
        ]

        for acc in default_accounts:
            existing = db.execute(select(UserDB).filter_by(email=acc["email"])).scalar_one_or_none()
            if not existing:
                user_id = acc["id"]
                existing_id = db.execute(select(UserDB).filter_by(id=user_id)).scalar_one_or_none()
                if existing_id:
                    user_id = f"{acc['id']}-{uuid.uuid4().hex[:6]}"
                user_obj = UserDB(
                    id=user_id,
                    email=acc["email"],
                    full_name=acc["full_name"],
                    academic_title=acc["academic_title"],
                    university=acc["university"],
                    department=acc["department"],
                    password_hash=hash_password(acc["password"]),
                    role=acc["role"],
                    is_active=True,
                    created_at=datetime.now(timezone.utc).replace(tzinfo=None)
                )
                db.add(user_obj)
            else:
                # Không bao giờ ghi đè password_hash khi tài khoản đã tồn tại (tránh reset về mật khẩu mặc định sau khi Admin đã đổi mật khẩu)
                existing.role = acc["role"]
                existing.is_active = True
        db.commit()
    except Exception as e:
        print(f"[AUTH-SERVICE] DB Init warning: {e}")


def _auto_unlock_expired_accounts_sync() -> int:
    """Tự động mở khóa toàn bộ tài khoản tạm khóa đã quá hạn locked_until (UTC)."""
    unlocked_count = 0
    try:
        db = next(get_db())
        try:
            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            locked_users = db.execute(
                select(UserDB).filter(
                    UserDB.lock_type == "temporary",
                    UserDB.locked_until.isnot(None),
                )
            ).scalars().all()
            for u in locked_users:
                until_dt = _parse_utc_datetime(getattr(u, "locked_until", None))
                if until_dt is not None and now_utc >= until_dt:
                    u.is_active = True
                    u.status = "active"
                    u.lock_type = None
                    u.lock_reason = None
                    u.locked_until = None
                    u.locked_at = None
                    u.updated_at = now_utc
                    unlocked_count += 1
            if unlocked_count > 0:
                db.commit()
                logger.info(f"[AUTH-SERVICE] Auto-unlocked {unlocked_count} expired temporary-locked account(s).")
        finally:
            db.close()
    except Exception as err:
        logger.warning(f"[AUTH-SERVICE] Auto-unlock sweep error: {err}")
    return unlocked_count


async def _auto_unlock_scheduler():
    while True:
        _auto_unlock_expired_accounts_sync()
        await asyncio.sleep(15)


_BACKGROUND_TASKS: set[asyncio.Task] = set()


async def start_auto_unlock_worker():
    task = asyncio.create_task(_auto_unlock_scheduler())
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)


@asynccontextmanager
async def _auth_lifespan(_app: FastAPI):
    startup_db()
    await start_auto_unlock_worker()
    try:
        yield
    finally:
        for task in list(_BACKGROUND_TASKS):
            if not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task


app.router.lifespan_context = _auth_lifespan


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "auth-service",
        "roles_supported": ["lecturer", "head_of_department", "admin"],
        "token_refresh_enabled": True
    }


app.include_router(register_router.router)
app.include_router(account_deletion_router.router)
app.include_router(auth_core_router.router)
app.include_router(auth_sessions_router.router)
app.include_router(google_oauth_router.router)
app.include_router(recovery_admin_router.router)
app.include_router(users_router.router)
app.include_router(internal_router.router)
app.include_router(preferences_router.router)
app.include_router(moodle_domain_auth_router.router)

# Backward-compatible re-exports
register_send_otp = register_router.register_send_otp
register_verify_otp = register_router.register_verify_otp
register = register_router.register
login = auth_core_router.login
change_password = auth_core_router.change_password
refresh_token_endpoint = auth_core_router.refresh_token_endpoint
logout = auth_core_router.logout
revoke_other_sessions = auth_sessions_router.revoke_other_sessions
get_me = auth_sessions_router.get_me
get_universities = auth_sessions_router.get_universities
get_faculties = auth_sessions_router.get_faculties
login_with_google = google_oauth_router.login_with_google
complete_google_role = google_oauth_router.complete_google_role
forgot_password_endpoint = recovery_admin_router.forgot_password_endpoint
reset_password_endpoint = recovery_admin_router.reset_password_endpoint
admin_2fa_send_otp = recovery_admin_router.admin_2fa_send_otp
admin_2fa_verify_otp = recovery_admin_router.admin_2fa_verify_otp
admin_reset_user_password = recovery_admin_router.admin_reset_user_password
update_profile = users_router.update_profile
self_delete_account = account_deletion_router.self_delete_account
lookup_user_by_email = users_router.lookup_user_by_email
search_users = users_router.search_users
get_all_users_avatars = users_router.get_all_users_avatars
internal_resolve_user = internal_router.internal_resolve_user
internal_users_directory = internal_router.internal_users_directory
get_user_preferences = preferences_router.get_user_preferences
update_user_preferences = preferences_router.update_user_preferences
