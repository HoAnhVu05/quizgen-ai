from datetime import datetime, timezone


def _utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

from typing import Any, List, Optional, Union, List
from pydantic import BaseModel, EmailStr, ConfigDict, Field, AliasChoices
from sqlalchemy import Column, String, Boolean, DateTime, ForeignKey, Text, Integer, UniqueConstraint
from sqlalchemy.orm import relationship
from .database import Base, DATABASE_URL

# Xác định schema PostgreSQL nếu dùng PostgreSQL
SCHEMA_NAME = "auth" if DATABASE_URL.startswith("postgresql") else None


def get_portal_scope_for_role(role: Optional[str]) -> str:
    """Chuẩn hóa phạm vi cổng theo vai trò hiện hành: 'student' vs 'staff' (lecturer/hod/admin)."""
    return "student" if (role or "").strip().lower() == "student" else "staff"

# ====================================================================
# SQLALCHEMY ORM MODELS
# ====================================================================
class UniversityDB(Base):
    __tablename__ = "universities"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True)
    code = Column(String(20), unique=True, nullable=False)
    name = Column(String(200), nullable=False)
    city = Column(String(100), default="Hà Nội")
    website = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=_utc_now)

    faculties = relationship("FacultyDB", back_populates="university", cascade="all, delete-orphan")


class FacultyDB(Base):
    __tablename__ = "faculties"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True)
    university_id = Column(
        String(50), 
        ForeignKey(f"{SCHEMA_NAME}.universities.id" if SCHEMA_NAME else "universities.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    code = Column(String(20), nullable=False)
    name = Column(String(200), nullable=False)
    dean_name = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=_utc_now)

    university = relationship("UniversityDB", back_populates="faculties")


class UserDB(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True, index=True)
    email = Column(String(100), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    full_name = Column(String(100), nullable=False, default="")
    academic_title = Column(String(20), default="")
    staff_id = Column(String(60), nullable=True, default="")
    academic_position = Column(String(120), nullable=True, default="")
    university = Column(String(150), nullable=False, default="")
    faculty = Column(String(160), nullable=True, default="")
    department = Column(String(150), nullable=False, default="")
    phone_number = Column(String(32), nullable=True, default="")
    office_room = Column(String(80), nullable=True, default="")
    primary_subjects = Column(String(240), nullable=True, default="")
    research_interests = Column(String(300), nullable=True, default="")
    bio = Column(Text, nullable=True, default="")
    role = Column(String(30), default="lecturer") # lecturer, head_of_department, admin
    is_active = Column(Boolean, default=True)
    google_id = Column(String(100), unique=True, nullable=True, index=True) # [SCRUM-84]
    avatar_url = Column(Text, nullable=True) # [SCRUM-84]
    auth_provider = Column(String(30), default="local") # local, google [SCRUM-84]
    status = Column(String(20), default="active") # active, locked, deleted
    lock_type = Column(String(20), nullable=True) # temporary, permanent
    lock_reason = Column(Text, nullable=True)
    locked_until = Column(DateTime, nullable=True)
    locked_at = Column(DateTime, nullable=True)
    deleted_at = Column(DateTime, nullable=True)
    deleted_by = Column(String(100), nullable=True)
    delete_reason = Column(Text, nullable=True)
    plan_tier = Column(String(30), default="free")
    plan_expires_at = Column(DateTime, nullable=True)
    custom_quota_exams = Column(Integer, nullable=True)
    custom_quota_storage_mb = Column(Integer, nullable=True)
    session_revoked_before = Column(Integer, nullable=True, default=0)
    active_keep_sid = Column(String(64), nullable=True, default="")
    verification_status = Column(String(30), default="approved") # approved, pending, rejected
    proof_file_url = Column(Text, nullable=True)
    proof_file_name = Column(String(255), nullable=True)
    proof_note = Column(Text, nullable=True)
    reject_reason = Column(Text, nullable=True)
    reviewed_by = Column(String(100), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_utc_now)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)

    tokens = relationship("UserTokenDB", back_populates="user", cascade="all, delete-orphan")
    role_profiles = relationship("UserRoleProfileDB", back_populates="user", cascade="all, delete-orphan")


class UserRoleProfileDB(Base):
    """Hồ sơ tách biệt theo tư cách (staff vs student) gắn dưới 1 tài khoản đăng nhập chung email/mật khẩu."""
    __tablename__ = "user_role_profiles"
    __table_args__ = (
        UniqueConstraint("user_id", "portal_scope", name="uq_user_role_profile_scope"),
        {"schema": SCHEMA_NAME} if SCHEMA_NAME else {},
    )

    id = Column(String(64), primary_key=True)
    user_id = Column(
        String(50),
        ForeignKey(f"{SCHEMA_NAME}.users.id" if SCHEMA_NAME else "users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    portal_scope = Column(String(20), nullable=False, index=True)  # staff | student
    scoped_user_id = Column(String(64), unique=True, nullable=False, index=True)
    full_name = Column(String(100), nullable=False, default="")
    academic_title = Column(String(20), default="")
    staff_id = Column(String(60), nullable=True, default="")
    academic_position = Column(String(120), nullable=True, default="")
    university = Column(String(150), nullable=False, default="")
    faculty = Column(String(160), nullable=True, default="")
    department = Column(String(150), nullable=False, default="")
    phone_number = Column(String(32), nullable=True, default="")
    office_room = Column(String(80), nullable=True, default="")
    primary_subjects = Column(String(240), nullable=True, default="")
    research_interests = Column(String(300), nullable=True, default="")
    bio = Column(Text, nullable=True, default="")
    avatar_url = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utc_now)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)

    user = relationship("UserDB", back_populates="role_profiles")


class PasswordResetTokenDB(Base):
    __tablename__ = "password_reset_tokens"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True)
    email = Column(String(100), nullable=False, index=True)
    otp_code = Column(String(10), nullable=False)
    otp_hash = Column(String(255), nullable=True)
    expires_at = Column(DateTime, nullable=False)
    is_used = Column(Boolean, default=False)
    attempts_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=_utc_now)


class UserTokenDB(Base):
    __tablename__ = "user_tokens"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True)
    user_id = Column(
        String(50), 
        ForeignKey(f"{SCHEMA_NAME}.users.id" if SCHEMA_NAME else "users.id", ondelete="CASCADE"), 
        nullable=False,
        index=True
    )
    token_hash = Column(String(255), nullable=False, index=True)
    token_type = Column(String(20), default="refresh") # access, refresh
    session_id = Column(String(64), nullable=True, index=True)
    device_info = Column(String(255), nullable=True)
    expires_at = Column(DateTime, nullable=False)
    revoked = Column(Boolean, default=False)
    created_at = Column(DateTime, default=_utc_now)

    user = relationship("UserDB", back_populates="tokens")


class UserPreferencesDB(Base):
    """Lưu trữ tùy chọn giao diện và danh sách nhóm ghim/tắt thông báo theo user_key."""
    __tablename__ = "user_preferences"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    user_key = Column(String(160), primary_key=True, index=True)
    muted_groups_json = Column(Text, nullable=False, default="[]")
    pinned_groups_json = Column(Text, nullable=False, default="[]")
    show_particles = Column(Boolean, nullable=False, default=True)
    visual_mode = Column(Boolean, nullable=False, default=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)


# ====================================================================
# PYDANTIC SCHEMAS (API REQUEST / RESPONSE)
# ====================================================================
class UniversityResponse(BaseModel):
    id: str
    code: str
    name: str
    city: Optional[str] = None
    website: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class FacultyResponse(BaseModel):
    id: str
    university_id: Optional[str] = None
    code: str
    name: str
    dean_name: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class LecturerBase(BaseModel):
    email: EmailStr
    full_name: Optional[str] = ""
    academic_title: Optional[str] = ""
    university: Optional[str] = ""
    department: Optional[str] = ""
    role: Optional[str] = "lecturer"


class LecturerCreate(BaseModel):
    email: EmailStr
    password: str
    full_name: Optional[str] = ""
    academic_title: Optional[str] = ""
    university: Optional[str] = ""
    department: Optional[str] = ""
    role: Optional[str] = "student"
    otp: Optional[str] = ""
    student_code: Optional[str] = ""
    proof_file_data: Optional[str] = None
    proof_file_name: Optional[str] = None
    proof_note: Optional[str] = ""


class UpdateProfileRequest(BaseModel):
    email: Optional[str] = None
    full_name: Optional[str] = None
    academic_title: Optional[str] = None
    staff_id: Optional[str] = None
    academic_position: Optional[str] = None
    university: Optional[str] = None
    faculty: Optional[str] = None
    department: Optional[str] = None
    phone_number: Optional[str] = None
    office_room: Optional[str] = None
    primary_subjects: Optional[Union[str, List[str]]] = None
    research_interests: Optional[Union[str, List[str]]] = None
    bio: Optional[str] = None
    role: Optional[str] = None
    avatar_url: Optional[str] = None


class LecturerResponse(BaseModel):
    id: str
    account_id: Optional[str] = None
    portal_scope: Optional[str] = None
    email: EmailStr
    full_name: str = ""
    academic_title: Optional[str] = ""
    staff_id: Optional[str] = ""
    academic_position: Optional[str] = ""
    university: str = ""
    faculty: Optional[str] = ""
    department: str = ""
    phone_number: Optional[str] = ""
    office_room: Optional[str] = ""
    primary_subjects: Optional[str] = ""
    research_interests: Optional[str] = ""
    bio: Optional[str] = ""
    role: str = "lecturer"
    avatar_url: Optional[str] = None
    auth_provider: Optional[str] = "local"
    is_active: bool = True
    status: Optional[str] = "active"
    lock_type: Optional[str] = None
    lock_reason: Optional[str] = None
    locked_until: Optional[datetime] = None
    locked_at: Optional[datetime] = None
    deleted_at: Optional[datetime] = None
    profile_completed: bool = False
    plan_tier: Optional[str] = "free"
    plan_expires_at: Optional[datetime] = None
    custom_quota_exams: Optional[int] = None
    custom_quota_storage_mb: Optional[int] = None
    created_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: Optional[str] = None
    token_type: str = "bearer"
    expires_in: int
    user: LecturerResponse
    moodle_session: Optional[dict] = None


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class UserPreferencesResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    userKey: Optional[str] = None
    mutedGroups: List[str] = Field(default_factory=list)
    pinnedGroups: List[str] = Field(default_factory=list)
    showParticles: bool = True
    visualMode: bool = True
    updatedAt: Optional[datetime] = None


class UserPreferencesUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    mutedGroups: Optional[List[str]] = Field(
        default=None,
        validation_alias=AliasChoices("mutedGroups", "muted_groups"),
    )
    pinnedGroups: Optional[List[str]] = Field(
        default=None,
        validation_alias=AliasChoices("pinnedGroups", "pinned_groups"),
    )
    showParticles: Optional[bool] = Field(
        default=None,
        validation_alias=AliasChoices("showParticles", "show_particles"),
    )
    visualMode: Optional[bool] = Field(
        default=None,
        validation_alias=AliasChoices("visualMode", "visual_mode"),
    )
