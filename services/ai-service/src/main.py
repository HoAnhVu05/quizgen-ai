# -*- coding: utf-8 -*-
"""QuizGen AI - AI Generation Service entrypoint (modularized)."""

import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

import httpx
from fastapi import FastAPI
from sqlalchemy import select

try:
    from dotenv import load_dotenv
    load_dotenv()
    root_env = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../.env"))
    if os.path.exists(root_env):
        load_dotenv(root_env)
except Exception:
    pass

from .ai_helpers import (
    DOCUMENT_SERVICE_URL,
    RAG_SERVICE_URL,
    VN_TZ,
    _BACKGROUND_TASKS,
    _CANCELLED_JOBS,
    _assert_job_owner,
    _is_sim_llm_request,
    _read_system_operational_config,
    _spawn_background_task,
)
from .chat_helpers import (
    _attach_quota_summary,
    _attach_recent_chat_attachments_async,
    _compact_attachments,
    _get_user_memory_dict,
    _learn_from_interaction,
    _load_recent_chat_attachments_in_thread,
    _populate_verified_identity,
    _resolve_chat_user_id,
    _resolve_safe_chat_file,
    _sanitize_untrusted_context,
    _save_chat_turn,
    load_recent_chat_attachments,
)
from .copilot_memory import (
    ensure_ai_memory_schema,
    load_authoritative_recent_history,
    update_rolling_conversation_summary,
)
from .database import Base, SessionLocal, engine, get_db
from .generator import QuestionGenerator
from .models import AIGenerationJobDB, BloomPresetDB
from .quanta_observatory import backfill_traces_from_history, ensure_observatory_schema, record_observatory_turn
from .quanta_observatory_episodes import sync_jsonl_episodes_to_db
from .quanta_v3.episodic_memory import backfill_verified_episodes_from_traces
from .token_quota import enforce_token_quota, record_ai_token_usage

logger = logging.getLogger("ai-service")

app = FastAPI(title="QuizGen AI - AI Generation Service", version="1.0.0")
generator = QuestionGenerator()

from .generation_runner import (  # noqa: E402
    _execute_generation_job,
    _prepare_generation_preflight,
)


def startup_db():
    try:
        Base.metadata.create_all(bind=engine)
        from .models import ensure_generation_jobs_schema
        ensure_generation_jobs_schema(engine)
        ensure_ai_memory_schema(engine)
        ensure_observatory_schema(engine)
        db = SessionLocal()
        try:
            # Seed default Bloom presets
            existing = db.execute(select(BloomPresetDB).filter_by(id="preset-giua-ky")).scalar_one_or_none()
            if not existing:
                presets = [
                    BloomPresetDB(id="preset-giua-ky", name="Đề thi Giữa kỳ", description="40% Nhận biết, 40% Thông hiểu, 20% Vận dụng", nhan_biet_pct=40, thong_hieu_pct=40, van_dung_pct=20, phan_tich_pct=0, is_default=True),
                    BloomPresetDB(id="preset-cuoi-ky", name="Đề thi Cuối kỳ", description="30% Nhận biết, 40% Thông hiểu, 20% Vận dụng, 10% Phân tích", nhan_biet_pct=30, thong_hieu_pct=40, van_dung_pct=20, phan_tich_pct=10, is_default=False),
                    BloomPresetDB(id="preset-quiz-15p", name="Kiểm tra 15 phút", description="70% Nhận biết, 30% Thông hiểu", nhan_biet_pct=70, thong_hieu_pct=30, van_dung_pct=0, phan_tich_pct=0, is_default=False),
                ]
                db.add_all(presets)
                db.commit()

            # Đánh dấu các tác vụ sinh câu hỏi còn dang dở trước khi container khởi động lại là failed để không treo VM Telemetry
            orphaned_jobs = (
                db.query(AIGenerationJobDB)
                .filter(AIGenerationJobDB.status.in_(["queued", "processing", "running", "pending"]))
                .all()
            )
            if orphaned_jobs:
                now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
                for job in orphaned_jobs:
                    job.status = "failed"
                    job.error_message = job.error_message or "Tác vụ bị gián đoạn khi máy chủ khởi động lại."
                    job.completed_at = now_utc
                db.commit()
                logger.info(f"[AI-SERVICE] Recovered {len(orphaned_jobs)} orphaned generation_jobs on startup.")
            synced_hist = backfill_traces_from_history(db)
            if synced_hist:
                logger.info(f"[OBSERVATORY] Auto-backfilled {synced_hist} historical Quanta turns on startup.")
            pg_synced_eps = sync_jsonl_episodes_to_db(db)
            if pg_synced_eps:
                logger.info(f"[EPISODIC-PG] Migrated {pg_synced_eps} JSONL episodes into ai.quanta_episodic_memories.")
            synced_eps = backfill_verified_episodes_from_traces(db)
            if synced_eps:
                logger.info(f"[EPISODIC] Auto-backfilled {synced_eps} verified Quanta episodes on startup.")
        finally:
            db.close()
    except Exception as e:
        print(f"[AI-SERVICE] DB Startup Warning: {e}")


@asynccontextmanager
async def _ai_lifespan(_app: FastAPI):
    startup_db()
    yield


app.router.lifespan_context = _ai_lifespan



app.router.lifespan_context = _ai_lifespan


@app.get("/health")
async def health():
    try:
        sys_cfg = await asyncio.wait_for(asyncio.to_thread(_read_system_operational_config), timeout=1.0)
    except Exception:
        sys_cfg = {}
    has_key = bool(
        (os.getenv("GEMINI_API_KEYS") or "").strip()
        or (os.getenv("GEMINI_API_KEY") or "").strip()
        or any(k for k in (getattr(generator, "api_keys", None) or []) if str(k).strip())
    )
    return {
        "status": "healthy",
        "service": "ai-service",
        "llm_engine": sys_cfg.get("default_ai_model") or getattr(generator, "model_name", "gemini-2.5-flash"),
        "peak_exam_mode": bool(sys_cfg.get("peak_exam_mode", False)),
        "has_api_key": has_key,
    }



from .routers import (  # noqa: E402
    chat as chat_router,
    chat_history as chat_history_router,
    generate as generate_router,
    jobs as jobs_router,
    observatory as observatory_router,
)

app.include_router(generate_router.router)
app.include_router(jobs_router.router)
app.include_router(chat_router.router)
app.include_router(chat_history_router.router)
app.include_router(observatory_router.router)

# Backward-compatible re-exports
get_presets = generate_router.get_presets
get_my_token_quota = generate_router.get_my_token_quota
generate_questions = generate_router.generate_questions
generate_questions_async = generate_router.generate_questions_async
regenerate_question_endpoint = generate_router.regenerate_question_endpoint
get_generation_history = jobs_router.get_generation_history
cancel_generation_job = jobs_router.cancel_generation_job
get_job_questions = jobs_router.get_job_questions
delete_generation_history = jobs_router.delete_generation_history
get_job_status = jobs_router.get_job_status
chat_copilot_endpoint = chat_router.chat_copilot_endpoint
chat_copilot_stream_endpoint = chat_router.chat_copilot_stream_endpoint
get_copilot_chat_history = chat_history_router.get_copilot_chat_history
clear_copilot_chat_history = chat_history_router.clear_copilot_chat_history
get_copilot_memory = chat_history_router.get_copilot_memory
update_copilot_memory = chat_history_router.update_copilot_memory
reset_copilot_memory = chat_history_router.reset_copilot_memory
serve_copilot_chat_upload = chat_history_router.serve_copilot_chat_upload
serve_copilot_chat_export = chat_history_router.serve_copilot_chat_export
export_copilot_questions_docx = chat_history_router.export_copilot_questions_docx
submit_copilot_feedback = chat_history_router.submit_copilot_feedback
quanta_engine_info_endpoint = observatory_router.quanta_engine_info_endpoint
