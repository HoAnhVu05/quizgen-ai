# -*- coding: utf-8 -*-
"""SQLAlchemy ORM models for exam-service."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import Boolean, BigInteger, Column, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import relationship

from .database import Base, DATABASE_URL


def _utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


SCHEMA_NAME = "exams" if DATABASE_URL.startswith("postgresql") else None

# ====================================================================
# SQLALCHEMY ORM MODELS
# ====================================================================
class SubjectDB(Base):
    __tablename__ = "subjects"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True)
    code = Column(String(30), unique=True, nullable=False, index=True)
    name = Column(String(200), nullable=False)
    credits = Column(Integer, default=3)
    faculty_id = Column(String(50), nullable=True)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utc_now)

    learning_outcomes = relationship("LearningOutcomeDB", back_populates="subject", cascade="all, delete-orphan")


class LearningOutcomeDB(Base):
    __tablename__ = "learning_outcomes"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True)
    subject_id = Column(
        String(50), 
        ForeignKey(f"{SCHEMA_NAME}.subjects.id" if SCHEMA_NAME else "subjects.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    code = Column(String(20), nullable=False)
    description = Column(Text, nullable=False)
    bloom_target = Column(String(30), default="Thông hiểu")
    created_at = Column(DateTime, default=_utc_now)

    subject = relationship("SubjectDB", back_populates="learning_outcomes")


class QuestionCLODB(Base):
    __tablename__ = "question_clos"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    question_id = Column(String(50), primary_key=True)
    clo_id = Column(String(50), primary_key=True)


class QuestionDB(Base):
    __tablename__ = "questions"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True, index=True)
    document_id = Column(String(50), nullable=True, index=True)
    source_chunk_id = Column(String(100), nullable=False, index=True)
    textbook_name = Column(String(255), nullable=False)
    chapter = Column(String(255), nullable=False)
    bloom_level = Column(String(30), nullable=False, index=True) # Nhận biết, Thông hiểu, Vận dụng, Phân tích
    question_text = Column(Text, nullable=False)
    options = Column(JSON, nullable=False) # [{"id": "opt-a", "label": "A", "text": "..."}]
    correct_answer_id = Column(Text, nullable=False)
    explanation = Column(Text, nullable=True)
    confidence_score = Column(Integer, default=95)
    status = Column(String(20), default="pending", index=True) # pending, approved, rejected
    image_url = Column(Text, nullable=True) # [SCRUM-90] Đường dẫn ảnh sơ đồ / đồ thị hoặc base64 data URI
    has_formula = Column(Boolean, default=False, nullable=False) # [SCRUM-90] Cờ câu hỏi có công thức LaTeX
    image_caption = Column(Text, nullable=True) # [SCRUM-90] Chú thích hình vẽ
    extra_metadata = Column(JSON, nullable=True) # [DOT6] Dữ liệu đa định dạng (questionType, answerMode, rubric, statements...)
    created_by = Column(String(50), default="lecturer")
    created_at = Column(DateTime, default=_utc_now, index=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)


class ExamDB(Base):
    __tablename__ = "exams"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True, index=True)
    user_id = Column(String(50), nullable=False, default="lecturer", index=True)
    title = Column(String(255), nullable=False)
    subject = Column(String(150), nullable=False)
    faculty = Column(String(150), default="Khoa Kinh tế & Quản trị")
    university = Column(String(150), default="ĐẠI HỌC QUỐC GIA")
    duration_minutes = Column(Integer, default=60)
    exam_codes = Column(JSON, nullable=False) # ["101", "102", "103", "104"]
    selected_question_ids = Column(JSON, nullable=False) # ["q-1", "q-2"]
    questions_snapshot = Column(JSON, nullable=True) # Full rich question objects for cross-browser restore
    format = Column(String(20), default="docx") # docx, pdf, qti
    created_at = Column(DateTime, default=_utc_now, index=True)

    variants = relationship("ExamVariantDB", back_populates="exam", cascade="all, delete-orphan")


class UserWorkspaceSyncDB(Base):
    """Lưu trạng thái đề thi & câu hỏi đang làm dở của giảng viên để đồng bộ xuyên trình duyệt/thiết bị."""
    __tablename__ = "user_workspace_syncs"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    user_id = Column(String(100), primary_key=True, index=True)
    questions_json = Column(JSON, nullable=False, default=list)
    exam_meta_json = Column(JSON, nullable=True)
    updated_at_ms = Column(BigInteger, nullable=False, default=0)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)


class UserMoodleConnectionDB(Base):
    """Lưu token liên kết Moodle/Courses đã mã hóa theo từng tài khoản (không lưu mật khẩu Moodle)."""
    __tablename__ = "user_moodle_connections"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    user_id = Column(String(100), primary_key=True, index=True)
    moodle_url = Column(String(512), nullable=False)
    institution_name = Column(String(200), nullable=False, default="Moodle / Courses")
    moodle_username = Column(String(150), nullable=False, default="")
    auth_method = Column(String(30), nullable=False, default="credentials")
    ws_token_encrypted = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=_utc_now)
    updated_at = Column(DateTime, nullable=False, default=_utc_now, onupdate=_utc_now)


class ExamVariantDB(Base):
    __tablename__ = "exam_variants"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True)
    exam_id = Column(
        String(50), 
        ForeignKey(f"{SCHEMA_NAME}.exams.id" if SCHEMA_NAME else "exams.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    exam_code = Column(String(10), nullable=False)
    question_sequence = Column(JSON, nullable=False)
    options_permutation = Column(JSON, nullable=True)
    answer_keys = Column(JSON, nullable=False)
    file_path = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=_utc_now)

    exam = relationship("ExamDB", back_populates="variants")


class SystemActivityDB(Base):
    __tablename__ = "system_activities"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True)
    user_id = Column(String(50), nullable=False, default="lecturer", index=True)
    action_type = Column(String(100), nullable=False) # export_exam, approve_question, extract_textbook
    title = Column(String(255), nullable=False)
    detail = Column(Text, nullable=False)
    icon_name = Column(String(50), default="FileText")
    badge_color = Column(String(100), default="text-indigo-400 bg-indigo-500/10 border-indigo-500/20")
    meta_info = Column("metadata" if DATABASE_URL.startswith("postgresql") else "meta_info", JSON, nullable=True)
    created_at = Column(DateTime, default=_utc_now, index=True)


class ExamAuditLogDB(Base):
    __tablename__ = "exam_audit_logs"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True)
    exam_id = Column(
        String(50),
        ForeignKey(f"{SCHEMA_NAME}.exams.id" if SCHEMA_NAME else "exams.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    user_id = Column(String(50), nullable=False, index=True)
    action = Column(String(50), nullable=False, index=True)
    details = Column(JSON, nullable=True)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(255), nullable=True)
    performed_at = Column(DateTime, default=_utc_now, index=True)

    exam = relationship("ExamDB")


class QuestionAuditLogDB(Base):
    """
    [SCRUM-58] Bảng ghi nhận lịch sử khảo thí và toàn bộ vết chỉnh sửa câu hỏi của giảng viên
    """
    __tablename__ = "question_audit_logs"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True)
    question_id = Column(
        String(50),
        ForeignKey(f"{SCHEMA_NAME}.questions.id" if SCHEMA_NAME else "questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    lecturer_id = Column(String(50), nullable=False, index=True)
    action = Column(String(50), nullable=False, index=True) # inline_edit, approve, reject, status_change, regenerate, update_bloom
    previous_state = Column(JSON, nullable=True)
    new_state = Column(JSON, nullable=True)
    change_summary = Column(Text, nullable=True)
    field_changes = Column(JSON, nullable=True)
    edit_reason = Column(Text, nullable=True)
    ip_address = Column(String(45), nullable=True)
    user_agent = Column(String(255), nullable=True)
    performed_at = Column(DateTime, default=_utc_now, index=True)

    question = relationship("QuestionDB")


