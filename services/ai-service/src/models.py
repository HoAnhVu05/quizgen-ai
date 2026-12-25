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
    trace_id = Column(String(80), nullable=True, index=True)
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


class QuantaTurnTraceDB(Base):
    __tablename__ = "quanta_turn_traces"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(80), primary_key=True, index=True)
    user_id = Column(String(120), nullable=False, index=True)
    user_email = Column(String(160), nullable=True, index=True)
    screen = Column(String(50), nullable=True, index=True)
    user_query = Column(Text, nullable=False)
    assistant_reply = Column(Text, nullable=False)
    route_mode = Column(String(40), nullable=True)
    domains = Column(JSON, nullable=False, default=list)
    tool_count = Column(Integer, default=0)
    called_tools = Column(JSON, nullable=False, default=list)
    tool_errors = Column(JSON, nullable=False, default=list)
    action_types = Column(JSON, nullable=False, default=list)
    latency_ms = Column(Integer, default=0)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    model_name = Column(String(80), nullable=True)
    verifier_flags = Column(JSON, nullable=False, default=list)
    incident_triggered = Column(Boolean, default=False)
    auto_score = Column(Integer, default=100)
    verdict = Column(String(20), nullable=False, default="PASS", index=True)  # PASS | SUSPECT | FAIL
    fail_category = Column(String(50), nullable=False, default="", index=True)
    diagnosis_note = Column(Text, nullable=True)
    user_feedback = Column(String(20), nullable=False, default="")  # "" | up | down
    feedback_reason = Column(String(255), nullable=True)
    resolution_status = Column(String(30), nullable=False, default="OPEN", index=True)  # OPEN | FROZEN_GATE | FIXED | IGNORED
    frozen_in_gate = Column(Boolean, default=False)
    fixed_version = Column(String(40), nullable=True)
    created_at = Column(DateTime, default=_utc_now, index=True)


class QuantaEvolutionReleaseDB(Base):
    __tablename__ = "quanta_evolution_releases"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(80), primary_key=True, index=True)
    version = Column(String(40), nullable=False, unique=True, index=True)
    title = Column(String(200), nullable=False)
    summary = Column(Text, nullable=True)
    commit_ref = Column(String(80), nullable=True)
    jira_refs = Column(JSON, nullable=False, default=list)
    metrics = Column(JSON, nullable=False, default=dict)
    fixed_issues = Column(JSON, nullable=False, default=list)
    gate_status = Column(String(30), nullable=False, default="PASSED")
    created_at = Column(DateTime, default=_utc_now, index=True)


class QuantaEpisodicMemoryDB(Base):
    __tablename__ = "quanta_episodic_memories"
    __table_args__ = {"schema": SCHEMA_NAME} if SCHEMA_NAME else ()

    id = Column(String(120), primary_key=True, index=True)
    trace_id = Column(String(120), nullable=True, index=True)
    user_query = Column(Text, nullable=False)
    domains = Column(JSON, nullable=False, default=list)
    route_mode = Column(String(50), nullable=False, default="")
    called_tools = Column(JSON, nullable=False, default=list)
    plan_summary = Column(Text, nullable=False, default="")
    correction_note = Column(Text, nullable=False, default="")
    status = Column(String(20), nullable=False, default="ACTIVE", index=True)  # ACTIVE | REVOKED
    source = Column(String(40), nullable=False, default="auto_verified")  # auto_verified | admin_fixed | manual
    quality_score = Column(Integer, nullable=False, default=90)
    usage_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=_utc_now, index=True)
    updated_at = Column(DateTime, default=_utc_now, onupdate=_utc_now)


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
