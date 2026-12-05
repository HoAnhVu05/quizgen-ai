import json
from datetime import datetime, timezone


def _utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)

from typing import List, Dict, Any, Optional
from pydantic import BaseModel
from sqlalchemy import Column, String, Integer, Text, DateTime, Boolean, JSON, ForeignKey
from .database import Base, DATABASE_URL

SCHEMA_NAME = "ai" if DATABASE_URL.startswith("postgresql") else None

# ====================================================================
# SQLALCHEMY ORM MODELS
# ====================================================================
class AIGenerationJobDB(Base):
    __tablename__ = "generation_jobs"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True, index=True)
    user_id = Column(String(50), nullable=False, default="lec-001", index=True)
    document_id = Column(String(50), nullable=False, index=True)
    chapters = Column(JSON, nullable=False)
    bloom_matrix = Column(JSON, nullable=False)
    total_requested = Column(Integer, nullable=False, default=0)
    total_generated = Column(Integer, default=0)
    status = Column(String(20), default="queued", index=True) # queued, processing, completed, failed
    llm_provider = Column(String(50), default="gemini")
    model_version = Column(String(50), default="gemini-1.5-pro")
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_utc_now, index=True)
    completed_at = Column(DateTime, nullable=True)


class AIJobQuestionDB(Base):
    __tablename__ = "job_questions"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    job_id = Column(
        String(50), 
        ForeignKey(f"{SCHEMA_NAME}.generation_jobs.id" if SCHEMA_NAME else "generation_jobs.id", ondelete="CASCADE"),
        primary_key=True
    )
    question_id = Column(String(50), primary_key=True)
    bloom_level = Column(String(30), nullable=False)
    created_at = Column(DateTime, default=_utc_now)


class BloomPresetDB(Base):
    __tablename__ = "bloom_presets"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(50), primary_key=True)
    name = Column(String(100), nullable=False)
    description = Column(String(255), nullable=True)
    nhan_biet_pct = Column(Integer, default=40)
    thong_hieu_pct = Column(Integer, default=40)
    van_dung_pct = Column(Integer, default=20)
    phan_tich_pct = Column(Integer, default=0)
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime, default=_utc_now)


class CopilotChatMessageDB(Base):
    __tablename__ = "copilot_messages"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(80), primary_key=True, index=True)
    user_id = Column(String(120), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # 'user' | 'assistant'
    content = Column(Text, nullable=False)
    attachments = Column(JSON, nullable=True)
    actions = Column(JSON, nullable=True)
    suggested_actions = Column(JSON, nullable=True)
    rag_sources = Column(JSON, nullable=True)
    screen = Column(String(50), nullable=True)
    document_id = Column(String(80), nullable=True)
    created_at = Column(DateTime, default=_utc_now, index=True)


class UserAcademicMemoryDB(Base):
    __tablename__ = "user_academic_memories"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    user_id = Column(String(120), primary_key=True, index=True)
    subject_areas = Column(JSON, nullable=False, default=list)
    preferred_bloom_ratio = Column(JSON, nullable=True)
    preferred_difficulty = Column(String(50), nullable=True)
    pedagogical_style = Column(Text, nullable=True)
    recent_edits = Column(JSON, nullable=False, default=list)
    custom_notes = Column(JSON, nullable=False, default=list)
    conversation_summary = Column(Text, nullable=True)
    summarized_until_count = Column(Integer, default=0)
    interaction_count = Column(Integer, default=0)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)


class AITokenUsageLogDB(Base):
    __tablename__ = "ai_token_usage_logs"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(80), primary_key=True, index=True)
    user_id = Column(String(120), nullable=False, index=True)
    operation = Column(String(40), nullable=False, index=True)  # generate | regenerate | copilot_chat | copilot_stream
    model_name = Column(String(80), nullable=True)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    reference_id = Column(String(80), nullable=True)
    created_at = Column(DateTime, default=_utc_now, index=True)


# ====================================================================
# PYDANTIC SCHEMAS
# ====================================================================
class GenerateRequest(BaseModel):
    document_id: Optional[str] = None
    documentId: Optional[str] = None
    document_ids: Optional[List[str]] = None
    documentIds: Optional[List[str]] = None
    document_name: Optional[str] = None
    documentName: Optional[str] = None
    chapters: List[str] = []
    bloom_matrix: Optional[Dict[str, int]] = None
    bloomMatrix: Optional[Dict[str, int]] = None
    blueprint: Optional[Dict[str, Any]] = None
    images: Optional[List[Dict[str, Any]]] = None
    pedagogical_prompt: Optional[str] = None
    pedagogicalPrompt: Optional[str] = None
    domain: Optional[str] = None
    domain_mode: Optional[str] = None

    def get_document_id(self) -> str:
        return self.documentId or self.document_id or (self.get_document_ids()[0] if self.get_document_ids() else "tb-001")

    def get_document_ids(self) -> List[str]:
        ids = self.documentIds or self.document_ids or []
        if not ids:
            single = self.documentId or self.document_id
            if single:
                ids = [single]
        return ids

    def get_blueprint(self) -> Optional[Dict[str, Any]]:
        return self.blueprint

    def get_bloom_matrix(self) -> Dict[str, int]:
        return self.bloomMatrix or self.bloom_matrix or {"nhanBiet": 4, "thongHieu": 4, "vanDung": 2, "phanTich": 0}

    def get_images(self) -> List[Dict[str, Any]]:
        return self.images or []

    def get_pedagogical_prompt(self) -> str:
        return (self.pedagogicalPrompt or self.pedagogical_prompt or "").strip()

    def get_domain(self) -> str:
        return (self.domain or self.domain_mode or "auto").strip()
