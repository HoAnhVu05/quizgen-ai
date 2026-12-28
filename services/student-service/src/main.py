import asyncio
from contextlib import asynccontextmanager, suppress
import logging
import os
from datetime import datetime, timezone
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger("student-service")

from .database import Base, engine
from .assignment_notifier import run_30m_reminder_sweep
from .routers import assignments, assignments_upload, attempts, attempts_monitor, attempts_taking, groups, groups_join, groups_messages, social, student_ai

Base.metadata.create_all(bind=engine)


def _ensure_attempt_columns():
    cols = [
        ("current_question_index", "INTEGER NOT NULL DEFAULT 1"),
        ("flagged_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("out_count", "INTEGER NOT NULL DEFAULT 0"),
        ("last_out_at", "TIMESTAMP NULL"),
        ("violation_logs_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("review_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("updated_at", "TIMESTAMP NULL"),
    ]
    try:
        with engine.begin() as conn:
            for col_name, col_def in cols:
                try:
                    conn.execute(text(f"ALTER TABLE student_attempts ADD COLUMN IF NOT EXISTS {col_name} {col_def}"))
                except Exception:
                    try:
                        conn.execute(text(f"ALTER TABLE student_attempts ADD COLUMN {col_name} {col_def}"))
                    except SQLAlchemyError as exc:
                        logger.debug("Column student_attempts.%s skipped: %s", col_name, exc)
            for col_name, col_def in [("member_role", "VARCHAR(24) NOT NULL DEFAULT 'student'")]:
                try:
                    conn.execute(text(f"ALTER TABLE study_group_members ADD COLUMN IF NOT EXISTS {col_name} {col_def}"))
                except Exception:
                    try:
                        conn.execute(text(f"ALTER TABLE study_group_members ADD COLUMN {col_name} {col_def}"))
                    except SQLAlchemyError as exc:
                        logger.debug("Column study_group_members.%s skipped: %s", col_name, exc)
            for col_name, col_def in [
                ("essay_grading_mode", "VARCHAR(20) NOT NULL DEFAULT 'ai'"),
                ("is_pinned", "BOOLEAN NOT NULL DEFAULT FALSE"),
                ("reminder_30m_sent", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ]:
                try:
                    conn.execute(text(f"ALTER TABLE study_assignments ADD COLUMN IF NOT EXISTS {col_name} {col_def}"))
                except Exception:
                    try:
                        conn.execute(text(f"ALTER TABLE study_assignments ADD COLUMN {col_name} {col_def}"))
                    except SQLAlchemyError as exc:
                        logger.debug("Column study_assignments.%s skipped: %s", col_name, exc)
            for col_name, col_def in [
                ("reactions_json", "TEXT NULL"),
                ("reply_to_json", "TEXT NULL"),
                ("is_edited", "BOOLEAN NOT NULL DEFAULT FALSE"),
            ]:
                try:
                    conn.execute(text(f"ALTER TABLE study_group_messages ADD COLUMN IF NOT EXISTS {col_name} {col_def}"))
                except Exception:
                    try:
                        conn.execute(text(f"ALTER TABLE study_group_messages ADD COLUMN {col_name} {col_def}"))
                    except SQLAlchemyError as exc:
                        logger.debug("Column study_group_messages.%s skipped: %s", col_name, exc)
    except SQLAlchemyError as exc:
        logger.warning("Schema column ensure warning: %s", exc)


_ensure_attempt_columns()

app = FastAPI(
    title="QuizGen AI - Student Service",
    description="Microservice dành cho Cổng Học sinh / Sinh viên (100% Free): Nhóm học tập, Ôn tập & Thi thử hẹn giờ, Chấm điểm & Xem lại câu sai, Quanta Student AI Hỏi-Đáp.",
    version="1.0.0",
)

_CORS_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS",
        "https://quizgenai.hoanhvu.id.vn,http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


_background_tasks: set = set()


async def _start_assignment_reminder_worker():
    async def _loop():
        while True:
            try:
                await asyncio.to_thread(run_30m_reminder_sweep)
            except Exception as err:
                print(f"[STUDENT REMINDER LOOP] Error: {err}")
            await asyncio.sleep(30)

    task = asyncio.create_task(_loop())
    _background_tasks.add(task)
    task.add_done_callback(_background_tasks.discard)


@asynccontextmanager
async def _student_lifespan(_app: FastAPI):
    await _start_assignment_reminder_worker()
    try:
        yield
    finally:
        for task in list(_background_tasks):
            if not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task


app.router.lifespan_context = _student_lifespan


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "student-service",
        "port": 8009,
        "timestamp": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
    }


app.include_router(groups.router)
app.include_router(groups_join.router)
app.include_router(groups_messages.router)
app.include_router(assignments.router)
app.include_router(assignments_upload.router)
app.include_router(attempts.router)
app.include_router(attempts_taking.router)
app.include_router(attempts_monitor.router)
app.include_router(social.router)
app.include_router(student_ai.router)
