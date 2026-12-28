from datetime import datetime, timezone


def _utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Column, String, Integer, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from .database import Base, DATABASE_URL

SCHEMA_NAME = "documents" if DATABASE_URL.startswith("postgresql") else None

# ====================================================================
# SQLALCHEMY ORM MODELS
# ====================================================================
class DocumentDB(Base):
    __tablename__ = "documents"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True, index=True)
    user_id = Column(String(50), nullable=False, default="lec-001", index=True)
    name = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size = Column(String(20), nullable=False)
    total_pages = Column(Integer, default=0)
    chapters_count = Column(Integer, default=0)
    file_hash = Column(String(64), nullable=True, index=True) # [SCRUM-99] Mã băm SHA-256 chống trùng lặp
    author_name = Column(String(100), nullable=True, default="Giảng viên UTH")
    subject = Column(String(150), nullable=True, index=True)
    major = Column(String(150), nullable=True, index=True)
    faculty = Column(String(150), nullable=True, index=True)
    university = Column(String(200), nullable=True, index=True)
    academic_level = Column(String(80), nullable=True)
    is_shared = Column(Integer, default=0, index=True) # 0: Private (Riêng tư), 1: Shared (Chia sẻ)
    sharing_scope = Column(String(50), default="private", index=True) # 'private', 'department', 'public'
    is_approved = Column(Integer, default=0, index=True) # 0: Chưa thẩm định, 1: HOD đã thẩm định
    approved_by = Column(String(100), nullable=True) # Tên/học vị của HOD hoặc Admin phê duyệt
    approved_at = Column(DateTime, nullable=True) # Thời điểm thẩm định
    usage_count = Column(Integer, default=0) # Số lần giáo trình được dùng để tạo đề thi
    status = Column(String(30), default="extracting", index=True) # screening, extracting, embedding, ready, error, quarantined, appealing, rejected_final
    progress = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    scan_language = Column(String(20), nullable=True, default="auto")
    moderation_status = Column(String(30), nullable=True, default="pending", index=True)
    moderation_category = Column(String(60), nullable=True)
    moderation_reason = Column(Text, nullable=True)
    moderation_confidence = Column(Integer, nullable=True)
    moderation_evidence_json = Column(Text, nullable=True)
    quarantine_path = Column(String(500), nullable=True)
    appeal_status = Column(String(30), nullable=True)
    appeal_reason = Column(Text, nullable=True)
    appealed_at = Column(DateTime, nullable=True)
    reviewed_by = Column(String(150), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    admin_review_note = Column(Text, nullable=True)
    lineage_id = Column(String(50), nullable=True, index=True)
    version_number = Column(Integer, nullable=False, default=1)
    is_active_version = Column(Integer, nullable=False, default=1, index=True)
    version_note = Column(String(300), nullable=True)
    text_simhash = Column(String(20), nullable=True, index=True)
    text_shingles = Column(Text, nullable=True)
    ocr_meta_json = Column(Text, nullable=True)
    similar_meta_json = Column(Text, nullable=True)
    active_run_id = Column(String(40), nullable=True)
    worker_status = Column(String(30), nullable=True, default="none", index=True)
    created_at = Column(DateTime, default=_utc_now, index=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)

    chapters = relationship("DocumentChapterDB", back_populates="document", cascade="all, delete-orphan")
    chunks = relationship("DocumentChunkDB", back_populates="document", cascade="all, delete-orphan")


class DocumentAbuseLogDB(Base):
    __tablename__ = "document_abuse_logs"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(60), primary_key=True, index=True)
    user_id = Column(String(64), nullable=False, index=True)
    user_email = Column(String(200), nullable=True)
    document_id = Column(String(50), nullable=True, index=True)
    filename = Column(String(255), nullable=True)
    violation_type = Column(String(60), nullable=False)
    severity = Column(String(20), nullable=False, default="low")
    strike_points = Column(Integer, nullable=False, default=1)
    action_taken = Column(String(60), nullable=False, default="quarantined")
    detail = Column(Text, nullable=True)
    resolved = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=_utc_now, index=True)


class DocumentChapterDB(Base):
    __tablename__ = "document_chapters"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True)
    document_id = Column(
        String(50), 
        ForeignKey(f"{SCHEMA_NAME}.documents.id" if SCHEMA_NAME else "documents.id", ondelete="CASCADE"), 
        nullable=False,
        index=True
    )
    chapter_index = Column(Integer, nullable=False)
    title = Column(String(255), nullable=False)
    page_start = Column(Integer, default=1)
    page_end = Column(Integer, default=1)
    created_at = Column(DateTime, default=_utc_now)

    document = relationship("DocumentDB", back_populates="chapters")


class DocumentChunkDB(Base):
    __tablename__ = "document_chunks"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(100), primary_key=True)
    document_id = Column(
        String(50), 
        ForeignKey(f"{SCHEMA_NAME}.documents.id" if SCHEMA_NAME else "documents.id", ondelete="CASCADE"), 
        nullable=False,
        index=True
    )
    page_number = Column(Integer, nullable=False)
    chapter = Column(String(255), nullable=False)
    char_count = Column(Integer, nullable=False, default=0)
    text_snippet = Column(Text, nullable=False)
    images_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utc_now)

    document = relationship("DocumentDB", back_populates="chunks")


class BlockedDocumentHashDB(Base):
    """Danh sách dấu vân tay SHA-256 của tệp rác/18+/manga đã bị chặn hoặc Admin từ chối vĩnh viễn."""
    __tablename__ = "blocked_file_hashes"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    file_hash = Column(String(64), primary_key=True, index=True)
    filename = Column(String(255), nullable=True)
    category = Column(String(60), nullable=False, default="unrelated_junk")
    reason = Column(Text, nullable=True)
    blocked_by = Column(String(150), nullable=True)
    text_simhash = Column(String(20), nullable=True, index=True)
    text_shingles = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utc_now, index=True)


class DocumentReportDB(Base):
    """Báo cáo từ giảng viên/người dùng đối với giáo trình đang lưu hành trên Thư viện."""
    __tablename__ = "document_reports"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(60), primary_key=True, index=True)
    document_id = Column(String(50), nullable=False, index=True)
    document_name = Column(String(255), nullable=True)
    reporter_user_id = Column(String(64), nullable=False, index=True)
    reporter_email = Column(String(200), nullable=True)
    reporter_name = Column(String(150), nullable=True)
    category = Column(String(60), nullable=False, default="font_or_math_error")
    reason = Column(Text, nullable=False)
    page_hint = Column(String(80), nullable=True)
    status = Column(String(30), nullable=False, default="open", index=True)
    admin_note = Column(Text, nullable=True)
    resolved_by = Column(String(150), nullable=True)
    created_at = Column(DateTime, default=_utc_now, index=True)
    resolved_at = Column(DateTime, nullable=True)


class WorkerTokenDB(Base):
    """Token xác thực cho các máy trạm GPU/CPU Worker bên ngoài."""
    __tablename__ = "worker_tokens"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(60), primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    token_hash = Column(String(64), nullable=False, unique=True, index=True)
    token_prefix = Column(String(24), nullable=False)
    created_by = Column(String(150), nullable=True)
    is_active = Column(Integer, nullable=False, default=1, index=True)
    created_at = Column(DateTime, default=_utc_now, index=True)
    last_used_at = Column(DateTime, nullable=True)


class WorkerNodeDB(Base):
    """Theo dõi trạng thái hoạt động & phần cứng của từng máy Worker đang kết nối."""
    __tablename__ = "worker_nodes"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(80), primary_key=True, index=True)
    token_id = Column(String(60), nullable=True, index=True)
    hostname = Column(String(120), nullable=True)
    device_type = Column(String(20), nullable=False, default="cpu")
    gpu_name = Column(String(120), nullable=True)
    vram_mb = Column(Integer, nullable=False, default=0)
    cpu_cores = Column(Integer, nullable=False, default=1)
    status = Column(String(20), nullable=False, default="online", index=True)
    current_job_id = Column(String(60), nullable=True)
    current_doc_id = Column(String(50), nullable=True)
    current_doc_name = Column(String(255), nullable=True)
    current_progress = Column(Integer, nullable=False, default=0)
    processed_count = Column(Integer, nullable=False, default=0)
    last_heartbeat_at = Column(DateTime, default=_utc_now, index=True)
    created_at = Column(DateTime, default=_utc_now)


class WorkerUpgradeJobDB(Base):
    """Hàng đợi nâng cấp sâu (OCR/Layout/LaTeX/Ảnh) dành cho Distributed Worker."""
    __tablename__ = "worker_upgrade_jobs"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(60), primary_key=True, index=True)
    document_id = Column(String(50), nullable=False, index=True)
    run_id = Column(String(40), nullable=False, index=True)
    bundle_path = Column(String(500), nullable=False)
    scan_language = Column(String(20), nullable=False, default="auto")
    total_slots = Column(Integer, nullable=False, default=0)
    status = Column(String(30), nullable=False, default="pending", index=True)
    worker_id = Column(String(80), nullable=True, index=True)
    lease_token = Column(String(64), nullable=True)
    claimed_at = Column(DateTime, nullable=True)
    heartbeat_at = Column(DateTime, nullable=True)
    lease_expires_at = Column(DateTime, nullable=True, index=True)
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    progress = Column(Integer, nullable=False, default=0)
    stage = Column(String(60), nullable=True, default="queued")
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utc_now, index=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)
    completed_at = Column(DateTime, nullable=True)


# ====================================================================
# PYDANTIC SCHEMAS
# ====================================================================
class DocumentResponse(BaseModel):
    id: str
    userId: Optional[str] = None
    name: str
    size: str
    totalPages: int
    chaptersCount: int
    status: str
    progress: int
    fileHash: Optional[str] = None
    authorName: Optional[str] = None
    subject: Optional[str] = None
    major: Optional[str] = None
    faculty: Optional[str] = None
    university: Optional[str] = None
    academicLevel: Optional[str] = None
    isShared: Optional[bool] = False
    sharingScope: Optional[str] = "private"
    scanLanguage: Optional[str] = "auto"
    moderationStatus: Optional[str] = None
    moderationCategory: Optional[str] = None
    moderationReason: Optional[str] = None
    appealStatus: Optional[str] = None
    appealReason: Optional[str] = None
    adminReviewNote: Optional[str] = None
    lineageId: Optional[str] = None
    versionNumber: int = 1
    isActiveVersion: bool = True
    versionNote: Optional[str] = None
    versionCount: Optional[int] = 1
    latestVersionNumber: Optional[int] = 1
    similarMeta: Optional[Dict[str, Any]] = None
    pendingVersion: Optional[Dict[str, Any]] = None
    workerStatus: Optional[str] = "none"
    workerProgress: Optional[int] = None
    workerStage: Optional[str] = None
    workerCompletedAt: Optional[str] = None
    uploadedAt: str

    model_config = ConfigDict(from_attributes=True)

class ChunkResponse(BaseModel):
    chunkId: str
    pageNumber: int
    chapter: str
    textSnippet: str
