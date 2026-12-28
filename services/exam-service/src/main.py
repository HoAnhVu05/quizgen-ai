# -*- coding: utf-8 -*-
"""QuizGen AI - Exam & Question Bank Service entrypoint (modularized)."""

import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import _is_trusted_gateway, get_current_user, get_current_user_id, get_optional_user_id
from .cache import RedisCacheClient
from .database import Base, DATABASE_URL, SessionLocal, engine, get_db
from .exam_bloom import BLOOM_LEVEL_STANDARDS, calculate_bloom_taxonomy_stats
from .exam_formatters import (
    STAFF_EXAM_ROLES,
    _assert_exam_staff_access,
    _format_inspect_question_item,
    _merge_question_extra_metadata,
    _reject_if_student_request,
    _resolve_exam_owner_aliases,
    _resolve_questions,
    _strip_accents_exam,
    _upsert_exam_questions_to_db,
    _vn_now,
    format_audit_log_response,
    format_exam_response,
    format_question_response,
    record_question_audit_log,
)
from .models import QuestionAuditLogDB, SCHEMA_NAME, SubjectDB, SystemActivityDB
from .routers import analytics as analytics_router
from .routers import exam_download as exam_download_router
from .routers import exams as exams_router
from .routers import exports as exports_router
from .routers import internal_api as internal_api_router
from .routers import moodle as moodle_router
from .routers import question_review as question_review_router
from .routers import questions as questions_router
from .routers import unified_export as unified_export_router

logger = logging.getLogger("exam-service")

app = FastAPI(
    title="QuizGen AI - Exam & Question Bank Service",
    version="1.2.0",
    description="Microservice quản lý Ngân hàng câu hỏi, Kiểm toán Khảo thí (Audit Trail), Tỷ lệ Bloom, Đảo đa mã đề (Fisher-Yates) và Xuất bản Khảo thí (Word, PDF, QTI)",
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

cache_client = RedisCacheClient()

try:
    Base.metadata.create_all(bind=engine)
except Exception:
    pass


def startup_db():
    try:
        Base.metadata.create_all(bind=engine)

        # Tự động đảm bảo schema SQLite / PostgreSQL có đầy đủ cột Multimodal & Snapshot
        table_prefix = f"{SCHEMA_NAME}." if DATABASE_URL.startswith("postgresql") and SCHEMA_NAME else ""
        for tbl_name, col_def in [
            ("questions", "image_url TEXT"),
            ("questions", "has_formula BOOLEAN DEFAULT FALSE" if DATABASE_URL.startswith("postgresql") else "has_formula BOOLEAN DEFAULT 0"),
            ("questions", "image_caption TEXT"),
            ("questions", "extra_metadata JSON" if DATABASE_URL.startswith("postgresql") else "extra_metadata TEXT"),
            ("exams", "questions_snapshot JSON" if DATABASE_URL.startswith("postgresql") else "questions_snapshot TEXT"),
        ]:
            try:
                with engine.begin() as conn:
                    conn.exec_driver_sql(f"ALTER TABLE {table_prefix}{tbl_name} ADD COLUMN {col_def}")
            except Exception:
                pass

        db = SessionLocal()

        # 1. Seed Subjects if empty
        existing_sub = db.execute(select(SubjectDB).filter_by(id="sub-microecon")).scalar_one_or_none()
        if not existing_sub:
            subs = [
                SubjectDB(id="sub-microecon", code="ECO101", name="Kinh tế vi mô", credits=3, faculty_id="fac-fba", description="Nghiên cứu hành vi người tiêu dùng, cung cầu và giá cả thị trường."),
                SubjectDB(id="sub-macroecon", code="ECO102", name="Kinh tế vĩ mô", credits=3, faculty_id="fac-fba", description="Nghiên cứu tổng thể nền kinh tế, GDP, lạm phát và chính sách tài khóa."),
                SubjectDB(id="sub-accfin", code="ACC201", name="Nguyên lý Kế toán & Tài chính", credits=3, faculty_id="fac-fba", description="Báo cáo tài chính, tài sản, nợ và vốn chủ sở hữu.")
            ]
            db.add_all(subs)
            db.commit()

        # 2. Không nạp câu hỏi mẫu giả định - Hệ thống bắt đầu ở trạng thái sạch, sẵn sàng nạp từ giáo trình thực tế.

        # 3. Seed System Activities if empty
        existing_act = db.execute(select(SystemActivityDB).filter_by(id="act-001")).scalar_one_or_none()
        if not existing_act:
            acts = [
                SystemActivityDB(id="act-001", user_id="lec-001", action_type="export_exam", title="Xuất đề thi kết thúc học phần", detail="Kinh tế vĩ mô - Giữa kỳ (40 câu - 4 mã đề 101, 102, 103, 104) ra tệp Word .docx", icon_name="FileText", badge_color="text-indigo-400 bg-indigo-500/10 border-indigo-500/20"),
                SystemActivityDB(id="act-002", user_id="lec-001", action_type="approve_question", title="Phê duyệt câu hỏi tự động RAG", detail="Đã thẩm định 12 câu hỏi trắc nghiệm Chương 3: Cung - Cầu", icon_name="CheckCircle2", badge_color="text-emerald-400 bg-emerald-500/10 border-emerald-500/20"),
                SystemActivityDB(id="act-003", user_id="lec-001", action_type="extract_textbook", title="Hoàn tất trích xuất ngữ nghĩa", detail="Giáo trình Quản trị học hiện đại.pdf (240 trang, 68 chunks vector hóa)", icon_name="Layers", badge_color="text-blue-400 bg-blue-500/10 border-blue-500/20")
            ]
            db.add_all(acts)
            db.commit()

        # 4. Seed Question Audit Logs if empty
        existing_q_audit = db.execute(select(QuestionAuditLogDB).filter_by(id="q-audit-001")).scalar_one_or_none()
        if not existing_q_audit:
            audits = [
                QuestionAuditLogDB(
                    id="q-audit-001",
                    question_id="q-1",
                    lecturer_id="lec-001",
                    action="approve",
                    previous_state={"status": "pending", "bloom_level": "Nhận biết"},
                    new_state={"status": "approved", "bloom_level": "Nhận biết"},
                    change_summary="Phê duyệt câu hỏi trắc nghiệm kiểm định đạt chuẩn",
                    field_changes={"status": {"old": "pending", "new": "approved"}},
                    edit_reason="Câu hỏi chuẩn xác theo quy luật Cung - Cầu trong giáo trình",
                    ip_address=None,
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                    performed_at=datetime.now(timezone.utc).replace(tzinfo=None)
                ),
                QuestionAuditLogDB(
                    id="q-audit-002",
                    question_id="q-1",
                    lecturer_id="lec-001",
                    action="inline_edit",
                    previous_state={"question_text": "Theo quy luật cầu, điều gì xảy ra?", "bloom_level": "Nhận biết"},
                    new_state={"question_text": "Theo quy luật cầu, trong điều kiện các yếu tố khác không đổi, phát biểu nào sau đây là chính xác?", "bloom_level": "Nhận biết"},
                    change_summary="Chuẩn hóa câu hỏi: Thêm điều kiện ceteris paribus (các yếu tố khác không đổi)",
                    field_changes={"question_text": {"old": "Theo quy luật cầu, điều gì xảy ra?", "new": "Theo quy luật cầu, trong điều kiện các yếu tố khác không đổi, phát biểu nào sau đây là chính xác?"}},
                    edit_reason="Đảm bảo tính chặt chẽ về mặt khoa học kinh tế học",
                    ip_address=None,
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                    performed_at=datetime.now(timezone.utc).replace(tzinfo=None)
                ),
                QuestionAuditLogDB(
                    id="q-audit-003",
                    question_id="q-2",
                    lecturer_id="lec-002",
                    action="inline_edit",
                    previous_state={"bloom_level": "Nhận biết", "correct_answer_id": "opt-a"},
                    new_state={"bloom_level": "Thông hiểu", "correct_answer_id": "opt-c"},
                    change_summary="Nâng mức độ Bloom lên Thông hiểu và hiệu chỉnh đáp án đúng C",
                    field_changes={"bloom_level": {"old": "Nhận biết", "new": "Thông hiểu"}, "correct_answer_id": {"old": "opt-a", "new": "opt-c"}},
                    edit_reason="Yêu cầu suy luận về tác động chéo của hàng hóa thay thế",
                    ip_address=None,
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                    performed_at=datetime.now(timezone.utc).replace(tzinfo=None)
                )
            ]
            db.add_all(audits)
            db.commit()

        db.close()
    except Exception as e:
        print(f"[EXAM-SERVICE] DB Startup Warning: {e}")


@asynccontextmanager
async def _exam_lifespan(_app: FastAPI):
    startup_db()
    yield


app.router.lifespan_context = _exam_lifespan


# HEALTH CHECK
@app.get("/health")
def health(db: Session = Depends(get_db)):
    db_status = "connected"
    try:
        db.execute(select(1))
    except Exception:
        db_status = "unreachable"
    return {
        "status": "healthy",
        "service": "exam-service",
        "version": "1.2.0",
        "database": db_status,
        "cache": "connected" if cache_client.is_connected else "in-memory"
    }


# Strict static-before-dynamic router registration order
app.include_router(question_review_router.router)
app.include_router(analytics_router.router)
app.include_router(internal_api_router.router)
app.include_router(exports_router.router)
app.include_router(unified_export_router.router)
app.include_router(questions_router.router)
app.include_router(exams_router.router)
app.include_router(exam_download_router.router)
app.include_router(moodle_router.router)

# Backward-compatible re-exports & patchable functions
_is_qti_export_enabled = exports_router._is_qti_export_enabled
_split_separated_variant_parts = exports_router._split_separated_variant_parts
list_questions = questions_router.list_questions
create_question = questions_router.create_question
get_question = questions_router.get_question
update_question = questions_router.update_question
update_status = question_review_router.update_status
review_question = question_review_router.review_question
batch_approve = question_review_router.batch_approve
generate_variants = exports_router.generate_variants
export_word = exports_router.export_word
export_pdf = exports_router.export_pdf
export_omr_sheet = exports_router.export_omr_sheet
export_exam_bundle = exports_router.export_exam_bundle
export_qti = exports_router.export_qti
unified_export = unified_export_router.unified_export
save_exam_record = exams_router.save_exam_record
list_exams = exams_router.list_exams
get_exam = exams_router.get_exam
download_saved_exam = exam_download_router.download_saved_exam
delete_saved_exam = exams_router.delete_saved_exam
get_analytics = analytics_router.get_analytics
get_workspace_sync = internal_api_router.get_workspace_sync
upsert_workspace_sync = internal_api_router.upsert_workspace_sync
internal_inspect_exam = internal_api_router.internal_inspect_exam
get_bloom_taxonomy_analytics = analytics_router.get_bloom_taxonomy_analytics
get_dashboard_analytics = analytics_router.get_dashboard_analytics
list_activities = analytics_router.list_activities
list_subjects = analytics_router.list_subjects
