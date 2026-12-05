import uuid
from datetime import datetime, timezone


def _utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

from sqlalchemy import Column, String, DateTime, Text, Boolean, Integer, BigInteger
from .database import Base, DATABASE_URL

SCHEMA_NAME = "admin" if DATABASE_URL.startswith("postgresql") else None

class AdminAuditLogDB(Base):
    __tablename__ = "admin_audit_logs"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(64), primary_key=True, default=lambda: f"audit-{int(_utc_now().timestamp())}-{uuid.uuid4().hex[:6]}")
    timestamp = Column(DateTime, default=_utc_now, nullable=False)
    actor_email = Column(String(255), nullable=False, default="admin@uth.edu.vn")
    action = Column(String(100), nullable=False)
    detail = Column(Text, nullable=False)
    severity = Column(String(20), default="info", nullable=False)  # 'info', 'warning', 'critical'
    ip_address = Column(String(50), default="127.0.0.1 (Admin Console)")

class AdminConfigDB(Base):
    __tablename__ = "admin_configs"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    key = Column(String(100), primary_key=True)
    value = Column(Text, nullable=False)
    description = Column(String(255), nullable=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)

class AdminManagedUserDB(Base):
    __tablename__ = "admin_managed_users"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(64), primary_key=True, default=lambda: f"usr-{uuid.uuid4().hex[:8]}")
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(255), nullable=False)
    academic_title = Column(String(50), default="TS.")
    university = Column(String(255), default="Trường Đại học Giao thông Vận tải TP.HCM (UTH)")
    department = Column(String(255), default="Khoa Công nghệ Thông tin")
    role = Column(String(50), default="lecturer")  # 'admin', 'head_of_department', 'lecturer'
    status = Column(String(20), default="active")   # 'active', 'locked'
    password_hash = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=_utc_now)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)


class AdminCopilotMessageDB(Base):
    """Bảng lưu lịch sử hội thoại riêng của Quanta Admin AI trong schema admin (cô lập hoàn toàn khỏi Giảng viên)."""
    __tablename__ = "admin_copilot_messages"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(64), primary_key=True, default=lambda: f"aqm-{uuid.uuid4().hex[:12]}")
    admin_email = Column(String(255), nullable=False, index=True, default="quizgen.ai.team@gmail.com")
    role = Column(String(20), nullable=False)  # 'user' | 'assistant'
    content = Column(Text, nullable=False)
    actions_json = Column(Text, nullable=True)
    follow_ups_json = Column(Text, nullable=True)
    recommended_tab = Column(String(64), nullable=True)
    model = Column(String(80), nullable=True)
    latency_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=_utc_now, nullable=False)
