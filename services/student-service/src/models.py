from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text
from .database import Base


def _utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class StudyGroupDB(Base):
    __tablename__ = "study_groups"

    id = Column(String(64), primary_key=True, index=True)
    lecturer_id = Column(String(64), nullable=False, default="")
    lecturer_email = Column(String(120), nullable=False, index=True)
    lecturer_name = Column(String(120), nullable=False, default="Giảng viên")
    name = Column(String(200), nullable=False)
    subject = Column(String(160), nullable=False, default="Chung")
    semester = Column(String(80), nullable=False, default="HK1 2026-2027")
    description = Column(Text, nullable=False, default="")
    join_code = Column(String(16), unique=True, nullable=False, index=True)
    join_policy = Column(String(24), nullable=False, default="auto")  # auto | approval | closed
    is_public = Column(Boolean, default=False)
    is_pinned = Column(Boolean, default=False)
    is_archived = Column(Boolean, default=False)
    created_at = Column(DateTime, default=_utc_now)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)


class StudyGroupMemberDB(Base):
    __tablename__ = "study_group_members"

    id = Column(String(64), primary_key=True, index=True)
    group_id = Column(String(64), ForeignKey("study_groups.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id = Column(String(64), nullable=False, default="")
    student_email = Column(String(120), nullable=False, index=True)
    student_name = Column(String(120), nullable=False, default="")
    student_code = Column(String(40), nullable=False, default="")
    member_role = Column(String(24), nullable=False, default="student")  # student | co_lecturer
    status = Column(String(24), nullable=False, default="approved")  # pending | approved | rejected | removed
    joined_at = Column(DateTime, default=_utc_now)


class StudyGroupMessageDB(Base):
    """Bảng thảo luận tách biệt hoàn toàn bên trong schema student (không lưu chung social.qgroups)."""
    __tablename__ = "study_group_messages"

    id = Column(String(64), primary_key=True, index=True)
    group_id = Column(String(64), ForeignKey("study_groups.id", ondelete="CASCADE"), nullable=False, index=True)
    sender_id = Column(String(64), nullable=False, default="")
    sender_email = Column(String(120), nullable=False, index=True)
    sender_name = Column(String(120), nullable=False, default="")
    sender_title = Column(String(80), nullable=False, default="")
    sender_role = Column(String(24), nullable=False, default="student")  # owner_lecturer | co_lecturer | student
    sender_avatar_url = Column(Text, nullable=True)
    text = Column(Text, nullable=False, default="")
    attachment_json = Column(Text, nullable=True)
    reactions_json = Column(Text, nullable=True)
    reply_to_json = Column(Text, nullable=True)
    is_pinned = Column(Boolean, default=False)
    is_edited = Column(Boolean, default=False)
    created_at = Column(DateTime, default=_utc_now)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)


class StudyGroupAnnouncementDB(Base):
    __tablename__ = "study_group_announcements"

    id = Column(String(64), primary_key=True, index=True)
    group_id = Column(String(64), ForeignKey("study_groups.id", ondelete="CASCADE"), nullable=False, index=True)
    author_email = Column(String(120), nullable=False)
    author_name = Column(String(120), nullable=False, default="Giảng viên")
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False, default="")
    is_pinned = Column(Boolean, default=True)
    created_at = Column(DateTime, default=_utc_now)


class StudyAssignmentDB(Base):
    __tablename__ = "study_assignments"

    id = Column(String(64), primary_key=True, index=True)
    group_id = Column(String(64), ForeignKey("study_groups.id", ondelete="CASCADE"), nullable=False, index=True)
    lecturer_email = Column(String(120), nullable=False, index=True)
    exam_id = Column(String(64), nullable=False, default="")
    title = Column(String(220), nullable=False)
    mode = Column(String(24), nullable=False, default="practice")  # practice | mock_exam
    questions_snapshot_json = Column(Text, nullable=False, default="[]")
    open_at = Column(DateTime, nullable=True)
    close_at = Column(DateTime, nullable=True)
    duration_minutes = Column(Integer, nullable=False, default=30)
    max_attempts = Column(Integer, nullable=False, default=0)  # 0 = unlimited
    shuffle_questions = Column(Boolean, default=True)
    shuffle_options = Column(Boolean, default=False)
    result_policy = Column(String(24), nullable=False, default="after_submit")  # after_submit | after_close | score_only
    essay_grading_mode = Column(String(20), nullable=False, default="ai")  # ai | manual
    allow_ai_hint = Column(Boolean, default=True)
    is_pinned = Column(Boolean, default=False)
    reminder_30m_sent = Column(Boolean, default=False)
    created_at = Column(DateTime, default=_utc_now)


class StudentAttemptDB(Base):
    __tablename__ = "student_attempts"

    id = Column(String(64), primary_key=True, index=True)
    assignment_id = Column(String(64), ForeignKey("study_assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    group_id = Column(String(64), nullable=False, index=True)
    student_id = Column(String(64), nullable=False, default="")
    student_email = Column(String(120), nullable=False, index=True)
    student_name = Column(String(120), nullable=False, default="")
    attempt_number = Column(Integer, nullable=False, default=1)
    status = Column(String(24), nullable=False, default="in_progress")  # in_progress | submitted | auto_submitted
    answers_json = Column(Text, nullable=False, default="{}")
    question_order_json = Column(Text, nullable=False, default="[]")
    score = Column(Float, nullable=True)
    correct_count = Column(Integer, nullable=False, default=0)
    total_questions = Column(Integer, nullable=False, default=0)
    review_json = Column(Text, nullable=False, default="[]")
    started_at = Column(DateTime, default=_utc_now)
    submitted_at = Column(DateTime, nullable=True)
    duration_seconds = Column(Integer, nullable=False, default=0)
    current_question_index = Column(Integer, nullable=False, default=1)
    flagged_json = Column(Text, nullable=False, default="[]")
    out_count = Column(Integer, nullable=False, default=0)
    last_out_at = Column(DateTime, nullable=True)
    violation_logs_json = Column(Text, nullable=False, default="[]")
    updated_at = Column(DateTime, default=_utc_now)


class StudentAiMessageDB(Base):
    __tablename__ = "student_ai_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    student_email = Column(String(120), nullable=False, index=True)
    assignment_id = Column(String(64), nullable=True)
    question_id = Column(String(64), nullable=True)
    role = Column(String(20), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    visual_aid_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utc_now)


class StudentContactDB(Base):
    """Danh bạ kết bạn & DM 1-1 tách biệt hoàn toàn bên trong schema student."""
    __tablename__ = "student_contacts"

    id = Column(String(64), primary_key=True, index=True)
    pair_key = Column(String(260), unique=True, nullable=False, index=True)
    requester_email = Column(String(120), nullable=False, index=True)
    requester_name = Column(String(120), nullable=False, default="")
    requester_title = Column(String(80), nullable=False, default="Sinh viên")
    requester_avatar_url = Column(Text, nullable=True)
    target_email = Column(String(120), nullable=False, index=True)
    target_name = Column(String(120), nullable=False, default="")
    target_title = Column(String(80), nullable=False, default="Sinh viên")
    target_avatar_url = Column(Text, nullable=True)
    status = Column(String(24), nullable=False, default="pending")  # pending | accepted
    created_at = Column(DateTime, default=_utc_now)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)


class StudentDirectMessageDB(Base):
    """Tin nhắn 1-1 tách biệt hoàn toàn trong student-service (không dùng chung QGroup GV)."""
    __tablename__ = "student_direct_messages"

    id = Column(String(64), primary_key=True, index=True)
    pair_key = Column(String(260), nullable=False, index=True)
    sender_email = Column(String(120), nullable=False, index=True)
    sender_name = Column(String(120), nullable=False, default="")
    sender_title = Column(String(80), nullable=False, default="Sinh viên")
    sender_avatar_url = Column(Text, nullable=True)
    recipient_email = Column(String(120), nullable=False, index=True)
    text = Column(Text, nullable=False, default="")
    attachment_json = Column(Text, nullable=True)
    reactions_json = Column(Text, nullable=True)
    reply_to_json = Column(Text, nullable=True)
    is_pinned = Column(Boolean, default=False)
    is_edited = Column(Boolean, default=False)
    is_read = Column(Boolean, default=False)
    created_at = Column(DateTime, default=_utc_now)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)


class StudyUploadedExamDraftDB(Base):
    """Bảng lưu bản nháp đề thi có sẵn do Giảng viên tải lên riêng trong Kênh học tập."""
    __tablename__ = "study_uploaded_exam_drafts"

    id = Column(String(64), primary_key=True, index=True)
    group_id = Column(String(64), ForeignKey("study_groups.id", ondelete="CASCADE"), nullable=False, index=True)
    lecturer_email = Column(String(120), nullable=False, index=True)
    file_name = Column(String(255), nullable=False, default="")
    file_ext = Column(String(16), nullable=False, default="")
    file_size = Column(Integer, nullable=False, default=0)
    detected_title = Column(String(255), nullable=False, default="")
    questions_json = Column(Text, nullable=False, default="[]")
    type_summary_json = Column(Text, nullable=False, default="{}")
    question_count = Column(Integer, nullable=False, default=0)
    status = Column(String(24), nullable=False, default="parsed")  # parsed | assigned
    created_at = Column(DateTime, default=_utc_now)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)
