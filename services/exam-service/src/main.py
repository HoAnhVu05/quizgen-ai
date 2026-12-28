import io
import logging
import zipfile
from contextlib import asynccontextmanager
import os
import re
import sys
import json
import sqlite3
import unicodedata
import uuid
import random
import httpx
from typing import List, Dict, Any, Optional
from datetime import datetime, timedelta, timezone

_VN_TZ = timezone(timedelta(hours=7))
logger = logging.getLogger("exam-service")


def _vn_now() -> datetime:
    return datetime.now(_VN_TZ)
from fastapi import FastAPI, Response, HTTPException, Depends, Query, Request, Header, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import select, func, desc

from .database import engine, Base, get_db, SessionLocal, DATABASE_URL
from .models import (
    SCHEMA_NAME,
    QuestionDB, 
    ExamDB, 
    ExamVariantDB,
    UserWorkspaceSyncDB,
    SubjectDB,
    LearningOutcomeDB,
    SystemActivityDB,
    ExamAuditLogDB,
    QuestionAuditLogDB,
    OptionSchema,
    QuestionCreateSchema,
    QuestionUpdateSchema, 
    QuestionStatusUpdate, 
    BatchApproveRequest,
    QuestionReviewRequest,
    QuestionAuditLogResponse,
    BloomLevelStat,
    BloomTaxonomyResponse,
    GenerateVariantsRequest,
    ExportDocxRequest,
    ExportPdfRequest,
    UnifiedExportRequest,
    ExportQtiRequest,
    ExportMoodleXmlRequest,
    MoodleCoursesRequest,
    MoodlePushRequest,
    ExportOmrRequest,
    ExportBundleRequest,
    CreateExamRecordRequest,
    WorkspaceSyncRequest,
    SubjectResponse,
    ActivityResponse
)
from .exporters.word_exporter import WordExamExporter
from .exporters.pdf_exporter import PDFExamExporter
from .exporters.qti_exporter import QTIExporter
from .exporters.moodle_xml_exporter import MoodleXMLExporter
from .exporters.bundle_exporter import ExamBundleExporter
from .moodle_client import MoodleBridgeError, MoodleClient
from .shuffler import ExamShuffler
from .cache import RedisCacheClient
from .auth import get_current_user_id, get_optional_user_id, get_current_user, _is_trusted_gateway


app = FastAPI(
    title="QuizGen AI - Exam & Question Bank Service",
    version="1.2.0",
    description="Microservice quản lý Ngân hàng câu hỏi, Kiểm toán Khảo thí (Audit Trail), Tỷ lệ Bloom, Đảo đa mã đề (Fisher-Yates) và Xuất bản Khảo thí (Word, PDF, QTI)"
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

STAFF_EXAM_ROLES = ("lecturer", "head_of_department", "admin", "super_admin")


def _assert_exam_staff_access(current_user: Dict[str, Any], action: str = "truy cập kho đề thi Giảng viên") -> str:
    role = (current_user.get("role") or "lecturer").strip().lower()
    if role == "student" or role not in STAFF_EXAM_ROLES:
        raise HTTPException(
            status_code=403,
            detail=f"Tài khoản Sinh viên không có quyền {action}. Vui lòng làm bài tại Cổng Sinh viên / Lớp học tập.",
        )
    return role


def _reject_if_student_request(request: Request, action: str = "truy cập Ngân hàng câu hỏi Giảng viên") -> None:
    """Chặn truy cập khi caller mang vai trò student (qua JWT hoặc gateway header), giữ tương thích test không JWT."""
    auth_hdr = request.headers.get("Authorization")
    x_role = (request.headers.get("X-User-Role") or "").strip().lower()
    if x_role == "student":
        raise HTTPException(status_code=403, detail=f"Tài khoản Sinh viên không có quyền {action}.")
    if auth_hdr:
        try:
            user = get_current_user(
                credentials=None,
                authorization=auth_hdr,
                x_user_id=request.headers.get("X-User-Id"),
                x_user_role=request.headers.get("X-User-Role"),
                x_internal_gateway_secret=request.headers.get("X-Internal-Gateway-Secret"),
            )
            _assert_exam_staff_access(user, action)
        except HTTPException as exc:
            if exc.status_code == 403:
                raise

# SERIALIZATION & FORMATTING HELPERS
_MULTI_FORMAT_META_KEYS = (
    "questionType",
    "answerMode",
    "points",
    "sectionTitle",
    "correctAnswerIds",
    "shortAnswer",
    "sampleAnswer",
    "essayRubric",
    "statements",
    "matchingPairs",
    "answerLines",
    "imageWidthPct",
    "imagePositionPct",
)

_EMPTY_CLEAR_SENTINELS = (None, "", [], 0)


def _merge_question_extra_metadata(existing: Any, payload_obj: Any) -> Dict[str, Any]:
    """Gộp dữ liệu đa định dạng vào `extra_metadata`, xóa sạch các khóa gửi giá trị rỗng tường minh."""
    base: Dict[str, Any] = {}
    if isinstance(existing, dict):
        base = dict(existing)
    elif isinstance(existing, str):
        try:
            parsed = json.loads(existing or "{}")
            if isinstance(parsed, dict):
                base = parsed
        except Exception:
            base = {}

    for key in _MULTI_FORMAT_META_KEYS:
        val = getattr(payload_obj, key, None)
        if val is None:
            continue
        if key == "answerLines" and val == 0:
            base.pop(key, None)
        elif val == "" or val == []:
            base.pop(key, None)
        else:
            base[key] = val
    return base


def format_question_response(q: QuestionDB) -> dict:
    opts = q.options if isinstance(q.options, list) else json.loads(q.options or "[]")
    raw_meta = getattr(q, "extra_metadata", None)
    meta: Dict[str, Any] = {}
    if isinstance(raw_meta, dict):
        meta = raw_meta
    elif isinstance(raw_meta, str):
        try:
            parsed = json.loads(raw_meta or "{}")
            if isinstance(parsed, dict):
                meta = parsed
        except Exception:
            meta = {}
    res = {
        "id": q.id,
        "documentId": q.document_id,
        "sourceChunkId": q.source_chunk_id,
        "textbookName": q.textbook_name,
        "chapter": q.chapter,
        "bloomLevel": q.bloom_level,
        "question": q.question_text,
        "options": opts,
        "correctAnswerId": q.correct_answer_id,
        "explanation": q.explanation or "",
        "confidenceScore": q.confidence_score,
        "status": q.status,
        "imageUrl": getattr(q, "image_url", None),
        "image_url": getattr(q, "image_url", None),
        "hasFormula": getattr(q, "has_formula", False),
        "has_formula": getattr(q, "has_formula", False),
        "imageCaption": getattr(q, "image_caption", None),
        "image_caption": getattr(q, "image_caption", None),
        "createdBy": q.created_by,
        "createdAt": q.created_at.strftime("%d/%m/%Y") if q.created_at else "Hôm nay"
    }
    for key in _MULTI_FORMAT_META_KEYS:
        if key in meta and meta[key] is not None:
            res[key] = meta[key]
    return res


def format_exam_response(e: ExamDB) -> dict:
    codes = e.exam_codes if isinstance(e.exam_codes, list) else json.loads(e.exam_codes or "[]")
    q_ids = e.selected_question_ids if isinstance(e.selected_question_ids, list) else json.loads(e.selected_question_ids or "[]")
    snap = getattr(e, "questions_snapshot", None)
    if isinstance(snap, str):
        try:
            snap = json.loads(snap or "[]")
        except Exception:
            snap = []
    q_count = len(q_ids) if len(q_ids) > 0 else (len(snap) if isinstance(snap, list) else 0)
    return {
        "id": e.id,
        "userId": e.user_id,
        "title": e.title,
        "subject": e.subject,
        "faculty": e.faculty,
        "university": e.university,
        "durationMinutes": e.duration_minutes,
        "examCodes": codes,
        "selectedQuestionIds": q_ids,
        "questionCount": q_count,
        "format": e.format,
        "createdAt": e.created_at.isoformat() if e.created_at else datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
    }


def _upsert_exam_questions_to_db(db: Session, questions: Optional[List[Dict[str, Any]]], user_id: str) -> None:
    """Lưu hoặc cập nhật câu hỏi từ gói đề vào bảng questions để đồng bộ analytics và tải lại đề."""
    if not questions or not isinstance(questions, list):
        return
    for q in questions:
        if not isinstance(q, dict):
            continue
        raw_id = str(q.get("id") or "").strip()
        if not raw_id:
            continue
        qid = raw_id[:50]
        q_text = str(q.get("question") or q.get("questionText") or "").strip()
        if not q_text:
            continue
        opts = q.get("options") if isinstance(q.get("options"), list) else []
        corr_id = str(q.get("correctAnswerId") or (opts[0].get("id") if opts and isinstance(opts[0], dict) else "opt-a") or "opt-a")[:20]
        bloom = str(q.get("bloomLevel") or "Thông hiểu")[:30]
        tb_name = str(q.get("textbookName") or "Giáo trình tổng hợp")[:255]
        chapter = str(q.get("chapter") or "Chương tổng hợp")[:255]
        doc_id = str(q.get("documentId") or "")[:50] or None
        chunk_id = str(q.get("sourceChunkId") or "chunk-exam-saved")[:100]
        status_val = str(q.get("status") or "approved")[:20]
        img_url = q.get("imageUrl") or q.get("image_url")
        img_cap = q.get("imageCaption") or q.get("image_caption")
        has_formula = bool(q.get("hasFormula") or q.get("has_formula") or False)
        try:
            existing = db.query(QuestionDB).filter(QuestionDB.id == qid).first()
            if existing:
                existing.question_text = q_text
                existing.options = opts
                existing.correct_answer_id = corr_id
                existing.explanation = q.get("explanation") or existing.explanation
                existing.bloom_level = bloom
                existing.textbook_name = tb_name
                existing.chapter = chapter
                if doc_id:
                    existing.document_id = doc_id
                existing.source_chunk_id = chunk_id
                existing.status = status_val
                existing.image_url = img_url
                existing.image_caption = img_cap
                existing.has_formula = has_formula
            else:
                db.add(QuestionDB(
                    id=qid,
                    document_id=doc_id,
                    source_chunk_id=chunk_id,
                    textbook_name=tb_name,
                    chapter=chapter,
                    bloom_level=bloom,
                    question_text=q_text,
                    options=opts,
                    correct_answer_id=corr_id,
                    explanation=q.get("explanation") or "",
                    confidence_score=int(round(float(q.get("confidenceScore") or 0.95) * 100)) if float(q.get("confidenceScore") or 0) <= 1 else int(q.get("confidenceScore") or 95),
                    status=status_val,
                    image_url=img_url,
                    has_formula=has_formula,
                    image_caption=img_cap,
                    created_by=(user_id or "lecturer")[:50],
                ))
        except Exception as err:
            print(f"[EXAM-SERVICE] Upsert question {qid} warning: {err}")


def format_audit_log_response(log: QuestionAuditLogDB) -> dict:
    prev = log.previous_state if isinstance(log.previous_state, dict) else json.loads(log.previous_state or "{}") if isinstance(log.previous_state, str) else {}
    nxt = log.new_state if isinstance(log.new_state, dict) else json.loads(log.new_state or "{}") if isinstance(log.new_state, str) else {}
    diff = log.field_changes if isinstance(log.field_changes, dict) else json.loads(log.field_changes or "{}") if isinstance(log.field_changes, str) else {}
    return {
        "id": log.id,
        "questionId": log.question_id,
        "lecturerId": log.lecturer_id,
        "action": log.action,
        "changeSummary": log.change_summary or "",
        "fieldChanges": diff,
        "editReason": log.edit_reason or "",
        "previousState": prev,
        "newState": nxt,
        "ipAddress": log.ip_address or "",
        "performedAt": log.performed_at.strftime("%H:%M - %d/%m/%Y") if log.performed_at else "Hôm nay"
    }


def record_question_audit_log(
    db: Session,
    question_id: str,
    lecturer_id: str,
    action: str,
    previous_state: Optional[Dict[str, Any]] = None,
    new_state: Optional[Dict[str, Any]] = None,
    change_summary: Optional[str] = None,
    field_changes: Optional[Dict[str, Any]] = None,
    edit_reason: Optional[str] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None
) -> QuestionAuditLogDB:
    """[SCRUM-58] Ghi nhận vết khảo thí và lịch sử chỉnh sửa câu hỏi của giảng viên"""
    log_id = f"q-audit-{datetime.now(timezone.utc).replace(tzinfo=None).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"
    entry = QuestionAuditLogDB(
        id=log_id,
        question_id=question_id,
        lecturer_id=lecturer_id or "lecturer",
        action=action,
        previous_state=previous_state,
        new_state=new_state,
        change_summary=change_summary,
        field_changes=field_changes,
        edit_reason=edit_reason,
        ip_address=ip_address,
        user_agent=user_agent,
        performed_at=datetime.now(timezone.utc).replace(tzinfo=None)
    )
    db.add(entry)
    return entry


def _resolve_questions(
    questions: Optional[List[Dict[str, Any]]],
    question_ids: Optional[List[str]],
    db: Session
) -> List[Dict[str, Any]]:
    """Lấy danh sách câu hỏi từ payload hoặc truy vấn database nếu truyền id."""
    if questions and len(questions) > 0:
        norm_qs = []
        for q in questions:
            if not isinstance(q, dict):
                continue
            opts = q.get("options")
            if isinstance(opts, list) and any(not isinstance(o, dict) for o in opts):
                clean_opts = []
                for o_idx, o in enumerate(opts):
                    lbl = chr(65 + o_idx)
                    if isinstance(o, dict):
                        clean_opts.append(o)
                    else:
                        clean_opts.append({"id": lbl, "label": lbl, "text": str(o)})
                q = dict(q)
                q["options"] = clean_opts
            norm_qs.append(q)
        return norm_qs

    if question_ids and len(question_ids) > 0:
        db_questions = db.query(QuestionDB).filter(QuestionDB.id.in_(question_ids)).all()
        return [format_question_response(q) for q in db_questions]

    # Mặc định lấy các câu đã approved
    db_questions = db.query(QuestionDB).filter(QuestionDB.status == "approved").limit(20).all()
    if not db_questions:
        db_questions = db.query(QuestionDB).limit(20).all()
    return [format_question_response(q) for q in db_questions]

try:
    Base.metadata.create_all(bind=engine)
except Exception:
    pass

# Thang đo chuẩn mực sư phạm Bloom (40% - 30% - 20% - 10%)
BLOOM_LEVEL_STANDARDS = {
    "Nhận biết": {
        "english": "Remember",
        "targetPercentage": 40.0,
        "color": "#38bdf8",
        "badgeColor": "text-sky-400 bg-sky-500/10 border-sky-500/20"
    },
    "Thông hiểu": {
        "english": "Understand",
        "targetPercentage": 30.0,
        "color": "#2dd4bf",
        "badgeColor": "text-teal-400 bg-teal-500/10 border-teal-500/20"
    },
    "Vận dụng": {
        "english": "Apply",
        "targetPercentage": 20.0,
        "color": "#fbbf24",
        "badgeColor": "text-amber-400 bg-amber-500/10 border-amber-500/20"
    },
    "Phân tích": {
        "english": "Analyze",
        "targetPercentage": 10.0,
        "color": "#c084fc",
        "badgeColor": "text-purple-400 bg-purple-500/10 border-purple-500/20"
    }
}


def calculate_bloom_taxonomy_stats(
    db: Session,
    status: Optional[str] = None,
    document_id: Optional[str] = None,
    chapter: Optional[str] = None
) -> Dict[str, Any]:
    """[SCRUM-58] Thuật toán tính toán phân bổ tỷ lệ nhận thức Bloom toàn diện kèm khuyến nghị sư phạm AI"""
    query = db.query(QuestionDB)
    if status and status != "all":
        query = query.filter(QuestionDB.status == status)
    if document_id:
        query = query.filter(QuestionDB.document_id == document_id)
    if chapter:
        query = query.filter(QuestionDB.chapter.ilike(f"%{chapter}%"))

    all_questions = query.all()
    total_count = len(all_questions)

    # Đếm theo từng mức độ nhận thức
    counts: Dict[str, int] = {lvl: 0 for lvl in BLOOM_LEVEL_STANDARDS}
    for q in all_questions:
        lvl = q.bloom_level
        if lvl in counts:
            counts[lvl] += 1
        elif lvl:
            for standard_lvl in BLOOM_LEVEL_STANDARDS:
                if standard_lvl.lower() in lvl.lower():
                    counts[standard_lvl] += 1
                    break

    distribution = {}
    base_divisor = total_count if total_count > 0 else 1
    for lvl, std in BLOOM_LEVEL_STANDARDS.items():
        c = counts[lvl]
        pct = round((c / base_divisor) * 100, 1) if total_count > 0 else 0.0
        deviation = round(pct - std["targetPercentage"], 1)
        distribution[lvl] = {
            "level": lvl,
            "english": std["english"],
            "count": c,
            "percentage": pct,
            "targetPercentage": std["targetPercentage"],
            "deviation": deviation,
            "color": std["color"],
            "badgeColor": std["badgeColor"]
        }

    # Tổng hợp mức độ tư duy cơ bản (Nhận biết + Thông hiểu) và nâng cao (Vận dụng + Phân tích)
    basic_count = counts["Nhận biết"] + counts["Thông hiểu"]
    advanced_count = counts["Vận dụng"] + counts["Phân tích"]
    basic_pct = round((basic_count / base_divisor) * 100, 1) if total_count > 0 else 0.0
    advanced_pct = round((advanced_count / base_divisor) * 100, 1) if total_count > 0 else 0.0

    if 65.0 <= basic_pct <= 75.0:
        balance_status = "optimal"
        balance_label = "Chuẩn mực cân bằng sư phạm (65% - 75% cơ bản)"
    elif basic_pct > 75.0:
        balance_status = "skewed_basic"
        balance_label = "Thiên về kiến thức nền tảng & ghi nhớ (> 75%)"
    else:
        balance_status = "skewed_advanced"
        balance_label = "Độ phân hóa cao, nhiều câu hỏi vận dụng (> 35%)"

    # Khuyến nghị sư phạm AI
    if total_count == 0:
        rec = "Chưa có câu hỏi nào trong tập dữ liệu lọc. Khuyến nghị nạp giáo trình và sinh tự động câu hỏi bằng RAG."
    elif counts["Phân tích"] == 0:
        rec = (
            f"Ma trận hiện tại có {basic_pct}% câu hỏi cơ bản và {advanced_pct}% câu hỏi nâng cao. "
            "Cần sinh bổ sung thêm các câu hỏi mức độ 'Phân tích' để đáp ứng chuẩn đầu ra kỳ thi kết thúc học phần."
        )
    elif basic_pct > 75.0:
        needed_adv = max(1, round(total_count * 0.15))
        rec = (
            f"Tỷ lệ nhận thức đang tập trung nhiều vào mức độ ghi nhớ ({basic_pct}%). "
            f"Khuyến nghị bổ sung khoảng {needed_adv} câu hỏi Vận dụng & Tình huống thực tiễn để tăng tính phân loại thí sinh."
        )
    else:
        rec = (
            f"Ma trận nhận thức đạt tỷ lệ chuẩn mực sư phạm ({basic_pct}% cơ bản - {advanced_pct}% nâng cao). "
            "Rất phù hợp để tổ chức thi đánh giá năng lực toàn diện hoặc thi kết thúc học phần."
        )

    return {
        "totalQuestions": total_count,
        "filter": {
            "status": status or "all",
            "documentId": document_id,
            "chapter": chapter
        },
        "distribution": {
            "nhanBiet": distribution["Nhận biết"],
            "thongHieu": distribution["Thông hiểu"],
            "vanDung": distribution["Vận dụng"],
            "phanTich": distribution["Phân tích"]
        },
        "summary": {
            "basicCount": basic_count,
            "basicPercentage": basic_pct,
            "advancedCount": advanced_count,
            "advancedPercentage": advanced_pct,
            "balanceStatus": balance_status,
            "balanceLabel": balance_label
        },
        "pedagogicalRecommendation": rec,
        "generatedAt": datetime.now(timezone.utc).replace(tzinfo=None).strftime("%H:%M:%S %d/%m/%Y")
    }


# DATABASE STARTUP & SEEDING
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


# QUESTION BANK & CRUD WITH FULL AUDIT LOGGING
@app.get("/questions", tags=["quanta_tool"])
@app.get("/bank", tags=["quanta_tool"])
def list_questions(
    request: Request,
    search: Optional[str] = None,
    status: Optional[str] = Query(None, description="pending, approved, rejected"),
    chapter: Optional[str] = Query(None),
    bloomLevel: Optional[str] = Query(None),
    bloom_level: Optional[str] = Query(None),
    textbookName: Optional[str] = Query(None),
    user_id: Optional[str] = Query(None, description="Lọc theo người tạo câu hỏi"),
    limit: Optional[int] = Query(None, ge=1, le=200),
    offset: int = Query(0, ge=0),
    current_user_id: Optional[str] = Depends(get_optional_user_id),
    db: Session = Depends(get_db)
):
    _reject_if_student_request(request, "xem Ngân hàng câu hỏi Giảng viên")
    query = db.query(QuestionDB)
    target_user_id = user_id or (current_user_id if current_user_id and current_user_id != "usr-lec-001" else user_id)
    if target_user_id:
        query = query.filter(QuestionDB.created_by == target_user_id)
    if status and status != "all":
        query = query.filter(QuestionDB.status == status)
    if chapter:
        query = query.filter(QuestionDB.chapter == chapter)
    b_level = bloomLevel or bloom_level
    if b_level and b_level != "all":
        query = query.filter(QuestionDB.bloom_level == b_level)
    if textbookName:
        query = query.filter(QuestionDB.textbook_name.ilike(f"%{textbookName}%"))

    if search:
        query = query.filter(
            (QuestionDB.question_text.ilike(f"%{search}%")) |
            (QuestionDB.chapter.ilike(f"%{search}%"))
        )

    query = query.order_by(desc(QuestionDB.created_at))
    if offset:
        query = query.offset(offset)
    if limit:
        query = query.limit(limit)

    items = query.all()
    return [format_question_response(q) for q in items]


@app.post(
    "/questions",
    status_code=status.HTTP_201_CREATED,
    tags=["quanta_tool"],
    description="Tạo mới một câu hỏi trắc nghiệm vào Ngân hàng câu hỏi giảng viên.",
)
def create_question(
    payload: QuestionCreateSchema,
    current_user_id: str = Depends(get_current_user_id),
    db: Session = Depends(get_db)
):
    qid = payload.id or f"q-{uuid.uuid4().hex[:8]}"
    options_data = [opt.model_dump() for opt in payload.options]

    new_q = QuestionDB(
        id=qid,
        document_id=payload.documentId or payload.document_id,
        source_chunk_id=payload.get_source_chunk_id(),
        textbook_name=payload.get_textbook_name(),
        chapter=payload.chapter or "Chương 1",
        bloom_level=payload.get_bloom_level(),
        question_text=payload.get_question_text(),
        options=options_data,
        correct_answer_id=payload.get_correct_answer_id(),
        explanation=payload.explanation or "",
        confidence_score=payload.get_confidence_score(),
        status=payload.status or "pending",
        image_url=payload.get_image_url(),
        has_formula=payload.get_has_formula(),
        image_caption=payload.get_image_caption(),
        extra_metadata=_merge_question_extra_metadata({}, payload) or None,
        created_by=payload.created_by or current_user_id
    )
    db.add(new_q)
    db.commit()
    db.refresh(new_q)
    return format_question_response(new_q)


@app.get("/questions/{question_id}", tags=["quanta_tool"])
def get_question(question_id: str, request: Request, db: Session = Depends(get_db)):
    _reject_if_student_request(request, "xem chi tiết câu hỏi trong Ngân hàng Giảng viên")
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi với ID tương ứng.")
    return format_question_response(q)


@app.put(
    "/questions/{question_id}",
    tags=["quanta_tool"],
    description="Cập nhật nội dung, đáp án, giải thích hoặc mức độ Bloom của câu hỏi.",
)
def update_question(
    question_id: str, 
    payload: QuestionUpdateSchema, 
    request: Request,
    x_user_id: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    """
    [SCRUM-58] Cập nhật câu hỏi và tự động ghi nhận vết chỉnh sửa của giảng viên vào exams.question_audit_logs.
    Tính toán diff chi tiết (field_changes), lưu previous_state/new_state và tạo change_summary.
    """
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        creator_uid = (
            payload.lecturer_id
            or payload.lecturerId
            or x_user_id
            or get_optional_user_id(authorization=request.headers.get("Authorization"), x_user_id=x_user_id)
            or "lecturer"
        )
        opts_data = [opt.model_dump() for opt in (payload.options or [])]
        q = QuestionDB(
            id=question_id,
            source_chunk_id=payload.sourceChunkId or payload.source_chunk_id or "chunk-ai",
            textbook_name=payload.textbookName or payload.textbook_name or "Giáo trình chuẩn",
            chapter=payload.chapter or "Chương tổng hợp",
            bloom_level=payload.get_bloom_level() or "Thông hiểu",
            question_text=payload.get_question_text() or "",
            options=opts_data,
            correct_answer_id=payload.get_correct_answer_id() or "",
            explanation=payload.explanation or "",
            confidence_score=payload.get_confidence_score() or 95,
            status=payload.status or "pending",
            image_url=payload.imageUrl or payload.image_url,
            has_formula=bool(payload.hasFormula if payload.hasFormula is not None else payload.has_formula),
            image_caption=payload.imageCaption or payload.image_caption,
            extra_metadata=_merge_question_extra_metadata({}, payload) or None,
            created_by=creator_uid,
        )
        db.add(q)
        db.commit()
        db.refresh(q)
        return {
            "status": "success",
            "message": "Đã lưu và cập nhật câu hỏi mới vào CSDL.",
            "question": format_question_response(q),
        }

    # 1. Chụp lại snapshot trạng thái trước khi sửa
    previous_state = {
        "question": q.question_text,
        "options": q.options,
        "correctAnswerId": q.correct_answer_id,
        "explanation": q.explanation,
        "bloomLevel": q.bloom_level,
        "confidenceScore": q.confidence_score,
        "status": q.status
    }

    # 2. Phát hiện và ghi nhận các trường có thay đổi (field_changes)
    field_changes: Dict[str, Any] = {}
    changes_desc = []

    new_q_text = payload.get_question_text()
    if new_q_text is not None and new_q_text != q.question_text:
        field_changes["question"] = {"old": q.question_text, "new": new_q_text}
        changes_desc.append("nội dung câu hỏi")
        q.question_text = new_q_text

    if payload.options is not None:
        opts_dict = [opt.model_dump() for opt in payload.options]
        if opts_dict != q.options:
            field_changes["options"] = {"old": q.options, "new": opts_dict}
            changes_desc.append("các lựa chọn trả lời")
            q.options = opts_dict

    new_corr = payload.get_correct_answer_id()
    if new_corr is not None and new_corr != q.correct_answer_id:
        field_changes["correctAnswerId"] = {"old": q.correct_answer_id, "new": new_corr}
        changes_desc.append(f"đáp án đúng ({q.correct_answer_id} -> {new_corr})")
        q.correct_answer_id = new_corr

    if payload.explanation is not None and payload.explanation != q.explanation:
        field_changes["explanation"] = {"old": q.explanation, "new": payload.explanation}
        changes_desc.append("lời giải thích chi tiết")
        q.explanation = payload.explanation

    new_bloom = payload.get_bloom_level()
    if new_bloom is not None and new_bloom != q.bloom_level:
        field_changes["bloomLevel"] = {"old": q.bloom_level, "new": new_bloom}
        changes_desc.append(f"mức nhận thức Bloom ({q.bloom_level} -> {new_bloom})")
        q.bloom_level = new_bloom

    new_conf = payload.get_confidence_score()
    if new_conf is not None and new_conf != q.confidence_score:
        field_changes["confidenceScore"] = {"old": q.confidence_score, "new": new_conf}
        q.confidence_score = new_conf

    new_img = payload.imageUrl if payload.imageUrl is not None else payload.image_url
    if new_img is not None and new_img != q.image_url:
        field_changes["image_url"] = {"old": q.image_url, "new": new_img}
        changes_desc.append("hình vẽ sơ đồ")
        q.image_url = new_img

    new_formula = payload.hasFormula if payload.hasFormula is not None else payload.has_formula
    if new_formula is not None and new_formula != q.has_formula:
        field_changes["has_formula"] = {"old": q.has_formula, "new": new_formula}
        changes_desc.append("cờ công thức LaTeX")
        q.has_formula = new_formula

    new_caption = payload.imageCaption if payload.imageCaption is not None else payload.image_caption
    if new_caption is not None and new_caption != q.image_caption:
        field_changes["image_caption"] = {"old": q.image_caption, "new": new_caption}
        changes_desc.append("chú thích hình vẽ")
        q.image_caption = new_caption

    old_meta = dict(q.extra_metadata) if isinstance(q.extra_metadata, dict) else {}
    merged_meta = _merge_question_extra_metadata(old_meta, payload)
    if merged_meta != old_meta:
        field_changes["extra_metadata"] = {"old": old_meta, "new": merged_meta}
        changes_desc.append("cấu trúc đa định dạng")
        q.extra_metadata = merged_meta or None

    # 3. Snapshot trạng thái mới
    new_state = {
        "question": q.question_text,
        "options": q.options,
        "correctAnswerId": q.correct_answer_id,
        "explanation": q.explanation,
        "bloomLevel": q.bloom_level,
        "confidenceScore": q.confidence_score,
        "status": q.status
    }

    # 4. Xác định action & tạo change summary
    if payload.action:
        action_name = payload.action
    elif "bloomLevel" in field_changes and len(field_changes) == 1:
        action_name = "update_bloom"
    else:
        action_name = "inline_edit"

    if changes_desc:
        summary = f"Giảng viên chỉnh sửa {', '.join(changes_desc)}"
    else:
        summary = "Hiệu chỉnh và xác nhận nội dung câu hỏi"

    # 5. Lưu vào question_audit_logs
    lecturer = payload.get_lecturer_id() or x_user_id or get_optional_user_id(authorization=request.headers.get("Authorization"), x_user_id=x_user_id) or "lecturer"
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    record_question_audit_log(
        db=db,
        question_id=q.id,
        lecturer_id=lecturer,
        action=action_name,
        previous_state=previous_state,
        new_state=new_state,
        change_summary=summary,
        field_changes=field_changes,
        edit_reason=payload.get_edit_reason(),
        ip_address=client_ip,
        user_agent=user_agent
    )

    q.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(q)
    return format_question_response(q)


@app.patch(
    "/questions/{question_id}/status",
    tags=["quanta_tool"],
    description="Cập nhật trạng thái phê duyệt câu hỏi (pending, approved, rejected).",
)
def update_status(
    question_id: str, 
    payload: QuestionStatusUpdate, 
    request: Request,
    x_user_id: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    """[SCRUM-58] Cập nhật trạng thái câu hỏi và ghi nhận audit log"""
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Câu hỏi không tồn tại.")

    old_status = q.status
    q.status = payload.status
    q.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

    # Xác định action
    if payload.status == "approved":
        act_action = "approve"
        summary = f"Phê duyệt câu hỏi kiểm định (từ '{old_status}' sang 'approved')"
    elif payload.status == "rejected":
        act_action = "reject"
        summary = f"Từ chối câu hỏi kiểm định (từ '{old_status}' sang 'rejected')"
    else:
        act_action = "status_change"
        summary = f"Chuyển trạng thái câu hỏi từ '{old_status}' sang '{payload.status}'"

    lecturer = payload.lecturer_id or payload.lecturerId or x_user_id or get_optional_user_id(authorization=request.headers.get("Authorization"), x_user_id=x_user_id) or "lecturer"
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    # Ghi nhận vết khảo thí
    record_question_audit_log(
        db=db,
        question_id=q.id,
        lecturer_id=lecturer,
        action=act_action,
        previous_state={"status": old_status},
        new_state={"status": q.status},
        change_summary=summary,
        field_changes={"status": {"old": old_status, "new": q.status}},
        edit_reason=payload.reason,
        ip_address=client_ip,
        user_agent=user_agent
    )

    # Ghi nhật ký hệ thống chung nếu approved
    if payload.status == "approved":
        try:
            act = SystemActivityDB(
                id=f"act-{datetime.now(timezone.utc).replace(tzinfo=None).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4]}",
                user_id=lecturer,
                action_type="approve_question",
                title="Phê duyệt câu hỏi kiểm định",
                detail=f"Đã duyệt câu hỏi: {q.question_text[:50]}...",
                icon_name="CheckCircle2",
                badge_color="text-emerald-400 bg-emerald-500/10 border-emerald-500/20"
            )
            db.add(act)
        except Exception as act_err:
            logger.warning("[EXAM-SERVICE] Failed to record approve activity: %s", act_err)

    db.commit()
    db.refresh(q)
    return {"message": "Cập nhật trạng thái thành công.", "question": format_question_response(q)}


@app.post("/questions/{question_id}/review", tags=["quanta_tool"])
def review_question(
    question_id: str,
    payload: QuestionReviewRequest,
    request: Request,
    x_user_id: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    """[SCRUM-58] Endpoint khảo thí chuyên sâu cho giảng viên đánh giá, để lại nhận xét và điều chỉnh Bloom"""
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi.")

    old_status = q.status
    old_bloom = q.bloom_level
    field_changes: Dict[str, Any] = {}

    if payload.action == "approve":
        q.status = "approved"
        field_changes["status"] = {"old": old_status, "new": "approved"}
    elif payload.action == "reject":
        q.status = "rejected"
        field_changes["status"] = {"old": old_status, "new": "rejected"}

    new_bloom = payload.bloom_level or payload.bloomLevel
    if new_bloom and new_bloom != q.bloom_level:
        field_changes["bloomLevel"] = {"old": old_bloom, "new": new_bloom}
        q.bloom_level = new_bloom

    lecturer = payload.lecturer_id or payload.lecturerId or x_user_id or get_optional_user_id(authorization=request.headers.get("Authorization"), x_user_id=x_user_id) or "lecturer"
    reason = payload.edit_reason or payload.editReason or payload.comment or "Đánh giá chuyên môn từ giảng viên"
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    log_entry = record_question_audit_log(
        db=db,
        question_id=q.id,
        lecturer_id=lecturer,
        action=payload.action,
        previous_state={"status": old_status, "bloom_level": old_bloom},
        new_state={"status": q.status, "bloom_level": q.bloom_level},
        change_summary=f"Khảo thí viên thực hiện '{payload.action}' kèm nhận xét chuyên môn",
        field_changes=field_changes,
        edit_reason=reason,
        ip_address=client_ip,
        user_agent=user_agent
    )

    q.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(q)
    return {
        "status": "success",
        "question": format_question_response(q),
        "auditLog": format_audit_log_response(log_entry)
    }


@app.post("/questions/batch-approve", tags=["quanta_tool"])
def batch_approve(
    payload: BatchApproveRequest, 
    request: Request,
    x_user_id: Optional[str] = Header(None),
    db: Session = Depends(get_db)
):
    """[SCRUM-58] Phê duyệt hàng loạt câu hỏi và lưu vết audit log cho từng câu hỏi"""
    raw_ids = [str(qid).strip() for qid in (payload.get_ids() or []) if str(qid).strip()]
    target_ids = list(dict.fromkeys(raw_ids))
    if not target_ids:
        return {"message": "Không có câu hỏi nào cần phê duyệt.", "approvedIds": [], "skippedIds": []}

    lecturer = payload.lecturerId or x_user_id or get_optional_user_id(authorization=request.headers.get("Authorization"), x_user_id=x_user_id) or "lecturer"
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    # Chỉ ghi audit log & update đối với các câu hỏi thực sự tồn tại trong bảng questions để tránh FK violation (500)
    existing_ids = {
        row[0]
        for row in db.query(QuestionDB.id).filter(QuestionDB.id.in_(target_ids)).all()
    }
    valid_ids = [qid for qid in target_ids if qid in existing_ids]
    skipped_ids = [qid for qid in target_ids if qid not in existing_ids]

    for qid in valid_ids:
        record_question_audit_log(
            db=db,
            question_id=qid,
            lecturer_id=lecturer,
            action="approve",
            previous_state={"status": "pending"},
            new_state={"status": "approved"},
            change_summary="Phê duyệt hàng loạt qua giao diện thẩm định Khảo thí",
            field_changes={"status": {"old": "pending", "new": "approved"}},
            edit_reason="Phê duyệt hàng loạt theo ma trận đề thi",
            ip_address=client_ip,
            user_agent=user_agent
        )

    updated_count = 0
    if valid_ids:
        updated_count = db.query(QuestionDB).filter(
            QuestionDB.id.in_(valid_ids)
        ).update({"status": "approved", "updated_at": datetime.now(timezone.utc).replace(tzinfo=None)}, synchronize_session=False)

    db.commit()
    return {
        "message": f"Đã phê duyệt thành công {updated_count} câu hỏi.",
        "approvedIds": valid_ids,
        "skippedIds": skipped_ids,
    }


# [SCRUM-58] QUESTION AUDIT TRAIL & REVISION HISTORY ENDPOINTS
@app.get(
    "/questions/{question_id}/audit-logs",
    tags=["quanta_tool"],
    description="Lấy lịch sử chỉnh sửa và vết khảo thí của một câu hỏi.",
)
def get_question_audit_logs(question_id: str, db: Session = Depends(get_db)):
    """[SCRUM-58] Lấy toàn bộ lịch sử chỉnh sửa và vết khảo thí của một câu hỏi cụ thể"""
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi.")

    logs = (
        db.query(QuestionAuditLogDB)
        .filter(QuestionAuditLogDB.question_id == question_id)
        .order_by(QuestionAuditLogDB.performed_at.desc())
        .all()
    )
    return [format_audit_log_response(log) for log in logs]


@app.get(
    "/audit-logs/questions",
    tags=["quanta_tool"],
    description="Truy vấn danh sách vết khảo thí câu hỏi có bộ lọc và phân trang.",
)
def list_question_audit_logs(
    question_id: Optional[str] = None,
    lecturer_id: Optional[str] = None,
    action: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db)
):
    """[SCRUM-58] Truy vấn danh sách vết khảo thí toàn hệ thống có phân trang và bộ lọc"""
    query = db.query(QuestionAuditLogDB)
    if question_id:
        query = query.filter(QuestionAuditLogDB.question_id == question_id)
    if lecturer_id:
        query = query.filter(QuestionAuditLogDB.lecturer_id == lecturer_id)
    if action:
        query = query.filter(QuestionAuditLogDB.action == action)

    total = query.count()
    logs = query.order_by(QuestionAuditLogDB.performed_at.desc()).offset(offset).limit(limit).all()
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": [format_audit_log_response(l) for l in logs]
    }


# EXAM VARIANT GENERATION (Fisher-Yates Shuffler)
@app.post(
    "/generate-variants",
    tags=["quanta_tool"],
    description="Trộn đề thi ngẫu nhiên thành nhiều mã đề từ danh sách câu hỏi đã chọn.",
)
@app.post("/shuffle")
@app.post("/exams/generate-variants")
@app.post("/exams/shuffle")
def generate_variants(req: GenerateVariantsRequest, db: Session = Depends(get_db)):
    target_ids = req.selectedQuestionIds or req.questionIds
    resolved_questions = _resolve_questions(req.questions, target_ids, db)

    if not resolved_questions:
        raise HTTPException(status_code=400, detail="Không tìm thấy câu hỏi nào để tạo mã đề thi.")

    variants_data = ExamShuffler.generate_variants(
        questions=resolved_questions,
        exam_code_count=req.examCodeCount,
        base_exam_code=req.baseExamCode,
        shuffle_questions=req.shuffleQuestions,
        shuffle_options=req.shuffleOptions
    )
    return variants_data


# EXPORT ENDPOINTS (Word, PDF, QTI, Unified)
@app.post("/export/word")
def export_word(req: ExportDocxRequest, db: Session = Depends(get_db)):
    questions = _resolve_questions(req.questions, req.selectedQuestionIds, db)
    if not questions:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi không được rỗng.")

    docx_bytes = WordExamExporter.generate_docx(
        exam_title=req.get_title(),
        subject=req.get_subject(),
        exam_code=req.get_code(),
        questions=questions,
        university=req.get_university(),
        faculty=req.get_faculty(),
        duration_minutes=req.get_duration(),
        include_answer_key=req.get_include_answer_key(),
        include_explanation=req.get_include_explanation(),
        include_omr_sheet=req.get_include_omr_sheet()
    )

    filename = f"De_Thi_{req.get_code()}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@app.post("/export/pdf")
def export_pdf(req: ExportPdfRequest, db: Session = Depends(get_db)):
    questions = _resolve_questions(req.questions, req.selectedQuestionIds, db)
    if not questions:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi không được rỗng.")

    pdf_bytes = PDFExamExporter.generate_pdf(
        exam_title=req.get_title(),
        subject=req.get_subject(),
        exam_code=req.get_code(),
        questions=questions,
        university=req.get_university(),
        faculty=req.get_faculty(),
        duration_minutes=req.get_duration(),
        include_answer_key=req.get_include_answer_key(),
        include_explanation=req.get_include_explanation(),
        include_omr_sheet=req.get_include_omr_sheet()
    )

    filename = f"De_Thi_{req.get_code()}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )

@app.post("/export/omr")
@app.post("/exams/export/omr")
@app.post("/api/v1/exams/export/omr")
def export_omr_sheet(
    req: ExportOmrRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Xuất riêng Phiếu trả lời trắc nghiệm OMR động chuẩn 2025 (PDF hoặc DOCX, đồng bộ 100%)."""
    role = _assert_exam_staff_access(current_user, "xuất phiếu OMR")
    req_qs = list(req.questions) if req.questions else None
    req_qids = req.selectedQuestionIds or req.selected_question_ids
    subj = req.get_subject()
    exam_id = req.get_exam_id()
    if exam_id and not req_qs:
        exam_row = db.query(ExamDB).filter(ExamDB.id == exam_id).first()
        if not exam_row:
            raise HTTPException(status_code=404, detail="Không tìm thấy đề thi theo examId.")
        owner_aliases = _resolve_exam_owner_aliases(current_user)
        if role == "lecturer" and str(exam_row.user_id) not in owner_aliases:
            raise HTTPException(status_code=403, detail="Bạn không có quyền xuất phiếu OMR cho đề thi của giảng viên khác.")
        snap = getattr(exam_row, "questions_snapshot", None)
        if isinstance(snap, str):
            try:
                snap = json.loads(snap or "[]")
            except Exception:
                snap = []
        if isinstance(snap, list) and snap:
            req_qs = snap
        if not req_qids and exam_row.selected_question_ids:
            req_qids = exam_row.selected_question_ids
        if not (req.subjectName or req.subject) and exam_row.subject:
            subj = exam_row.subject

    resolved_qs = _resolve_questions(req_qs, req_qids, db) if (req_qs or req_qids) else []
    fmt = req.get_format()
    exam_code = req.get_code()
    exam_std = req.get_exam_standard()
    part_mode = req.get_part_numbering_mode()
    shared_blank = req.get_shared_blank_code()
    ts = _vn_now().strftime("%Y%m%d_%H%M%S")
    if fmt == "docx":
        docx_bytes = WordExamExporter.generate_omr_50_docx(
            university=req.get_university(),
            faculty=req.get_faculty(),
            subject=subj,
            exam_code=exam_code,
            questions=resolved_qs or None,
            exam_standard=exam_std,
            part_numbering_mode=part_mode,
            shared_blank_code=shared_blank,
        )
        filename = f"Phieu_Tra_Loi_OMR_{exam_code or 'Chung'}_{ts}.docx"
        return Response(
            content=docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    pdf_bytes = PDFExamExporter.generate_omr_50_pdf(
        university=req.get_university(),
        faculty=req.get_faculty(),
        subject=subj,
        exam_code=exam_code,
        questions=resolved_qs or None,
        exam_standard=exam_std,
        part_numbering_mode=part_mode,
        shared_blank_code=shared_blank,
    )
    filename = f"Phieu_Tra_Loi_OMR_{exam_code or 'Chung'}_{ts}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

@app.post("/export/bundle")
@app.post("/exams/bundle")
@app.post("/exams/export/bundle")
@app.post("/api/v1/exams/export/bundle")
def export_exam_bundle(
    req: ExportBundleRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Đóng gói toàn bộ tài nguyên khảo thí (PDF, DOCX, OMR động, Ma trận đáp án, LMS QTI 2.1 nếu bật) thành file ZIP."""
    _assert_exam_staff_access(current_user, "xuất trọn bộ gói đề thi")
    questions = _resolve_questions(req.questions, req.selectedQuestionIds, db)
    if not questions:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi không được rỗng.")

    zip_bytes = ExamBundleExporter.generate_exam_bundle_zip(
        exam_title=req.get_title(),
        subject=req.get_subject(),
        questions=questions,
        university=req.get_university(),
        faculty=req.get_faculty(),
        duration_minutes=req.get_duration(),
        exam_code_count=req.get_exam_code_count(),
        base_exam_code=req.get_base_code(),
        shuffle_questions=req.shuffleQuestions if req.shuffleQuestions is not None else True,
        shuffle_options=req.shuffleOptions if req.shuffleOptions is not None else True,
        include_answer_key=req.includeAnswerKey if req.includeAnswerKey is not None else True,
        include_explanation=req.includeExplanation if req.includeExplanation is not None else True,
        include_omr_sheet=req.includeOmrSheet if req.includeOmrSheet is not None else True,
        include_qti=_is_qti_export_enabled(),
    )

    filename = f"Bo_De_Thi_Khao_Thi_{_vn_now().strftime('%Y%m%d_%H%M%S')}.zip"
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )
def _is_qti_export_enabled() -> bool:
    try:
        repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from shared.db_compat import open_db_connection
        admin_db = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "admin-service", "data", "admin.db")
        )
        conn = open_db_connection(admin_db, search_path="admin,public", readonly=True, timeout=2.0)
        if not conn:
            return True
        try:
            row = conn.execute(
                "SELECT value FROM admin_configs WHERE key = ?",
                ("system_master_config",),
            ).fetchone()
            if row and row[0]:
                cfg = json.loads(row[0])
                flags = cfg.get("feature_flags") if isinstance(cfg, dict) else None
                if isinstance(flags, dict) and isinstance(flags.get("qti_export_enabled"), bool):
                    return flags["qti_export_enabled"]
        finally:
            conn.close()
    except Exception:
        pass
    return True


@app.post("/export/qti")
@app.post("/exams/export/qti")
@app.post("/api/v1/exams/export/qti")
def export_qti(
    req: ExportQtiRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_exam_staff_access(current_user, "xuất gói LMS QTI 2.1")
    if not _is_qti_export_enabled():
        raise HTTPException(
            status_code=403,
            detail="Phân hệ Xuất QTI LMS hiện đang tạm đóng bởi Quản trị viên."
        )
    questions = _resolve_questions(req.questions, req.selectedQuestionIds, db)
    if not questions:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi không được rỗng.")

    exam_standard = (req.config or {}).get("examStandard") or (req.config or {}).get("exam_standard")
    part_numbering_mode = (req.config or {}).get("partNumberingMode") or (req.config or {}).get("part_numbering_mode") or "restart"
    timestamp = _vn_now().strftime("%Y%m%d_%H%M%S")
    qti_format = (req.format or "zip").lower()

    if qti_format in ("zip", "package", "bundle"):
        # Xuất gói IMS QTI 2.1 Content Package chuẩn LMS
        zip_bytes = QTIExporter.export_qti21_package_zip(title=req.title, questions=questions)
        filename = f"Goi_LMS_QTI_2.1_{timestamp}.zip"
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    else:
        # Xuất file Moodle XML trực tiếp
        xml_content = MoodleXMLExporter.export_moodle_xml(title=req.title, questions=questions)
        filename = f"quiz_export_{timestamp}.xml"
        return Response(
            content=xml_content.encode("utf-8"),
            media_type="application/xml; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )


@app.post("/export/moodle-xml")
@app.post("/exams/export/moodle-xml")
@app.post("/api/v1/exams/export/moodle-xml")
def export_moodle_xml(
    req: ExportMoodleXmlRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_exam_staff_access(current_user, "xuất đề thi Moodle XML")
    questions = req.questions
    if not questions and req.examId:
        exam_row = db.query(ExamDB).filter(ExamDB.id == req.examId).first()
        if exam_row:
            snap = getattr(exam_row, "questions_snapshot", None)
            if isinstance(snap, str):
                try:
                    snap = json.loads(snap or "[]")
                except Exception:
                    snap = []
            if isinstance(snap, list) and snap:
                questions = snap
    resolved = _resolve_questions(questions, req.selectedQuestionIds, db)
    if not resolved:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi không được rỗng.")
    tf_mode = "split" if str(req.trueFalseMode or "cloze").lower() == "split" else "cloze"
    xml_content = MoodleXMLExporter.export_moodle_xml(
        title=req.title,
        questions=resolved,
        exam_standard=req.examStandard,
        exam_language=req.examLanguage,
        include_explanation=True if req.includeExplanation is None else bool(req.includeExplanation),
        true_false_mode=tf_mode,
        category_name=req.categoryName or req.title,
    )
    timestamp = _vn_now().strftime("%Y%m%d_%H%M%S")
    filename = f"UTH_Courses_Moodle_{timestamp}.xml"
    return Response(
        content=xml_content.encode("utf-8"),
        media_type="application/xml; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/exams/moodle/courses")
@app.post("/api/v1/exams/moodle/courses")
async def moodle_get_courses(
    req: MoodleCoursesRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    _assert_exam_staff_access(current_user, "kết nối Moodle / UTH Courses")
    try:
        return await MoodleClient.fetch_courses(req.moodleUrl, req.wsToken)
    except MoodleBridgeError as err:
        raise HTTPException(status_code=err.status_code, detail=err.message)


@app.post("/exams/moodle/push")
@app.post("/api/v1/exams/moodle/push")
async def moodle_push_exam(
    req: MoodlePushRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _assert_exam_staff_access(current_user, "đẩy đề sang Moodle / UTH Courses")
    questions = req.questions
    if not questions and req.examId:
        exam_row = db.query(ExamDB).filter(ExamDB.id == req.examId).first()
        if exam_row:
            snap = getattr(exam_row, "questions_snapshot", None)
            if isinstance(snap, str):
                try:
                    snap = json.loads(snap or "[]")
                except Exception:
                    snap = []
            if isinstance(snap, list) and snap:
                questions = snap
    resolved = _resolve_questions(questions, req.selectedQuestionIds, db)
    if not resolved:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi không được rỗng.")

    tf_mode = "split" if str(req.trueFalseMode or "cloze").lower() == "split" else "cloze"
    xml_content = MoodleXMLExporter.export_moodle_xml(
        title=req.title,
        questions=resolved,
        exam_standard=req.examStandard,
        exam_language=req.examLanguage,
        include_explanation=True if req.includeExplanation is None else bool(req.includeExplanation),
        true_false_mode=tf_mode,
        category_name=req.categoryName or req.title,
    )
    try:
        return await MoodleClient.push_moodle_xml(
            moodle_url=req.moodleUrl,
            ws_token=req.wsToken,
            course_id=req.courseId,
            category_id=req.categoryId or 0,
            xml_content=xml_content,
        )
    except MoodleBridgeError as err:
        raise HTTPException(status_code=err.status_code, detail=err.message)


def _split_separated_variant_parts(
    questions: List[Dict[str, Any]],
    exam_standard: Optional[str],
    paper_meta: Dict[str, Any],
    export_part_scope: str,
) -> tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Tách 1 mã đề hỗn hợp thành (phần Trắc nghiệm, phần Tự luận) khi xuất ZIP riêng từng phần."""
    if export_part_scope != "separate_sheets":
        return [], []
    from .exporters.blueprint_helpers import partition_exam_questions as _part_qs
    v_omr, v_written, _, _, _ = _part_qs(
        questions,
        exam_standard,
        preserve_order=bool(paper_meta.get("customSectionOrder") or paper_meta.get("custom_section_order")),
    )
    return v_omr, v_written


@app.post(
    "/export/unified",
    tags=["quanta_tool"],
    description="Xuất đề thi hợp nhất sang định dạng Word (.docx), PDF Vector, OMR, QTI hoặc gói ZIP nhiều mã đề.",
)
@app.post("/export")
@app.post("/exams/export")
def unified_export(
    req: UnifiedExportRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    role = _assert_exam_staff_access(current_user, "xuất đề thi")
    current_user_id = str(current_user.get("user_id") or "")
    owner_aliases = _resolve_exam_owner_aliases(current_user)
    req_questions = req.questions
    req_qids = req.selectedQuestionIds or req.selected_question_ids
    target_exam_id = req.get_exam_id()
    exam_row = None
    if target_exam_id:
        exam_row = db.query(ExamDB).filter(ExamDB.id == target_exam_id).first()
        if not exam_row:
            raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi đề thi theo exam_id.")
        if role == "lecturer" and str(exam_row.user_id) not in owner_aliases:
            raise HTTPException(status_code=403, detail="Bạn không có quyền xuất đề thi của giảng viên khác.")
        if not req_questions:
            snap = getattr(exam_row, "questions_snapshot", None)
            if isinstance(snap, str):
                try:
                    snap = json.loads(snap or "[]")
                except Exception:
                    snap = []
            if isinstance(snap, list) and snap:
                req_questions = snap
        if not req_qids:
            saved_qids = exam_row.selected_question_ids if isinstance(exam_row.selected_question_ids, list) else json.loads(exam_row.selected_question_ids or "[]")
            if isinstance(saved_qids, list) and saved_qids:
                req_qids = saved_qids
        if not (req.examTitle or req.exam_title or req.title) and exam_row.title:
            req.examTitle = exam_row.title
        if not (req.subjectName or req.subject) and exam_row.subject:
            req.subjectName = exam_row.subject
    questions = _resolve_questions(req_questions, req_qids, db)
    if not questions:
        raise HTTPException(status_code=400, detail="Danh sách câu hỏi trống.")

    export_fmt = (req.format or "docx").lower()

    # Tự động ghi nhật ký hệ thống & audit logs
    try:
        act_id = f"act-{uuid.uuid4().hex[:8]}"
        db.add(SystemActivityDB(
            id=act_id,
            user_id=current_user_id,
            action_type="export_exam",
            title=f"Xuất bản đề thi ({export_fmt.upper()})",
            detail=f"{req.subjectName or 'Đề thi'} - {len(questions)} câu - {req.examCodeCount or 1} mã đề",
            icon_name="Download",
            badge_color="text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
            created_at=datetime.now(timezone.utc).replace(tzinfo=None)
        ))
        db.commit()
    except Exception as exp_err:
        logger.warning("[EXAM-SERVICE] Failed to record export activity: %s", exp_err)

    university_name = req.get_university()
    faculty_name = req.get_faculty()
    exam_title = req.get_title()
    subject_name = req.get_subject()
    exam_code = req.get_code()
    duration_minutes = req.get_duration()
    include_answer_key = req.get_include_answer_key()
    include_explanation = req.get_include_explanation()
    include_omr = req.get_include_omr_sheet()
    omr_mode = req.get_omr_mode()

    exam_standard = req.get_exam_standard()
    part_numbering_mode = (req.config or {}).get("partNumberingMode") or (req.config or {}).get("part_numbering_mode") or "restart"
    exam_language = (req.config or {}).get("examLanguage") or (req.config or {}).get("exam_language")
    export_part_scope = str((req.config or {}).get("exportPartScope") or (req.config or {}).get("export_part_scope") or "all").strip()
    raw_meta = (req.config or {}).get("customPaperConfig") or (req.config or {}).get("paperMeta") or {}
    paper_meta: Dict[str, Any] = dict(raw_meta) if isinstance(raw_meta, dict) else {}
    if export_part_scope == "separate_sheets":
        paper_meta["separatePartSheets"] = True
    selected_codes = req.get_selected_codes()
    merge_mode = req.get_merge_mode()
    timestamp = _vn_now().strftime("%Y%m%d_%H%M%S")

    # Chuẩn bị danh sách biến thể cần xuất (tôn trọng lựa chọn 1/4, 2/4, 3/4, 4/4 và giữ đúng thứ tự Preview)
    selected_variants: List[Dict[str, Any]] = []
    if req.variants and isinstance(req.variants, list):
        for v in req.variants:
            if not isinstance(v, dict):
                continue
            v_code = str(v.get("examCode") or v.get("exam_code") or exam_code)
            v_qs = v.get("questions") or questions
            if not selected_codes or v_code in selected_codes:
                selected_variants.append({"examCode": v_code, "questions": v_qs})
    if not selected_variants:
        if selected_codes and len(selected_codes) > 1:
            shuffled_res = ExamShuffler.generate_variants(
                questions=questions,
                exam_code_count=max(len(selected_codes), req.get_exam_code_count()),
                base_exam_code=req.get_base_code(),
                shuffle_questions=req.shuffleQuestions if req.shuffleQuestions is not None else True,
                shuffle_options=req.shuffleOptions if req.shuffleOptions is not None else True,
            )
            all_vars = shuffled_res.get("variants") or []
            filtered = [v for v in all_vars if str(v.get("examCode")) in selected_codes]
            selected_variants = filtered or all_vars[:len(selected_codes)]
        else:
            single_code = selected_codes[0] if selected_codes else exam_code
            selected_variants = [{"examCode": single_code, "questions": questions}]

    code_label = selected_variants[0]["examCode"] if len(selected_variants) == 1 else f"{len(selected_variants)}_MaDe"

    if export_fmt in ("omr", "omr_pdf", "omr_docx"):
        omr_code = "" if (len(selected_variants) > 1 and omr_mode == "single_shared") else selected_variants[0]["examCode"]
        shared_blank = len(selected_variants) > 1 and omr_mode == "single_shared"
        if export_fmt == "omr_docx":
            omr_bytes = WordExamExporter.generate_omr_50_docx(
                university=university_name, faculty=faculty_name, subject=subject_name,
                exam_code=omr_code, questions=questions, exam_standard=exam_standard,
                part_numbering_mode=part_numbering_mode, shared_blank_code=shared_blank,
            )
            return Response(
                content=omr_bytes,
                media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                headers={"Content-Disposition": f'attachment; filename="Phieu_Tra_Loi_OMR_{code_label}_{timestamp}.docx"'},
            )
        omr_bytes = PDFExamExporter.generate_omr_50_pdf(
            university=university_name, faculty=faculty_name, subject=subject_name,
            exam_code=omr_code, questions=questions, exam_standard=exam_standard,
            part_numbering_mode=part_numbering_mode, shared_blank_code=shared_blank,
        )
        return Response(
            content=omr_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="Phieu_Tra_Loi_OMR_{code_label}_{timestamp}.pdf"'},
        )

    if export_fmt in ("moodle_xml", "moodlexml"):
        tf_mode = str((req.config or {}).get("trueFalseMode") or "cloze").lower()
        tf_mode = "split" if tf_mode == "split" else "cloze"
        if len(selected_variants) > 1 and merge_mode == "zip":
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for variant in selected_variants:
                    v_code = str(variant["examCode"])
                    v_qs = variant["questions"]
                    xml_str = MoodleXMLExporter.export_moodle_xml(
                        title=f"{exam_title} - Mã đề {v_code}",
                        questions=v_qs,
                        exam_standard=exam_standard,
                        exam_language=exam_language,
                        include_explanation=include_explanation,
                        true_false_mode=tf_mode,
                        category_name=f"{subject_name} - MaDe {v_code}",
                    )
                    zf.writestr(f"UTH_Courses_Moodle_MaDe_{v_code}.xml", xml_str.encode("utf-8"))
            zip_buf.seek(0)
            return Response(
                content=zip_buf.getvalue(),
                media_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="UTH_Courses_Moodle_{code_label}_{timestamp}.zip"'},
            )
        xml_str = MoodleXMLExporter.export_moodle_xml(
            title=f"{exam_title} - Mã đề {selected_variants[0]['examCode']}",
            questions=selected_variants[0]["questions"],
            exam_standard=exam_standard,
            exam_language=exam_language,
            include_explanation=include_explanation,
            true_false_mode=tf_mode,
            category_name=subject_name or exam_title,
        )
        return Response(
            content=xml_str.encode("utf-8"),
            media_type="application/xml; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="UTH_Courses_Moodle_{code_label}_{timestamp}.xml"'},
        )

    if export_fmt in ("zip", "bundle"):
        zip_bytes = ExamBundleExporter.generate_exam_bundle_zip(
            exam_title=exam_title,
            subject=subject_name,
            questions=questions,
            university=university_name,
            faculty=faculty_name,
            duration_minutes=duration_minutes,
            exam_code_count=req.get_exam_code_count(),
            base_exam_code=req.get_base_code(),
            shuffle_questions=req.shuffleQuestions if req.shuffleQuestions is not None else True,
            shuffle_options=req.shuffleOptions if req.shuffleOptions is not None else True,
            include_answer_key=include_answer_key,
            include_explanation=include_explanation,
            include_omr_sheet=include_omr,
            exam_standard=exam_standard,
            part_numbering_mode=part_numbering_mode,
            exam_language=exam_language,
            paper_meta=paper_meta,
            omr_mode=omr_mode,
            include_qti=_is_qti_export_enabled(),
        )
        filename = f"Bo_De_Thi_{exam_code}_{timestamp}.zip"
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )

    elif export_fmt == "pdf":
        is_sep_zip = merge_mode == "zip" and (len(selected_variants) > 1 or export_part_scope == "separate_sheets")
        if is_sep_zip:
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                per_var_omr = bool(include_omr and omr_mode == "per_variant")
                for variant in selected_variants:
                    v_code = str(variant["examCode"])
                    v_qs = variant["questions"]
                    p1_qs, p2_qs = _split_separated_variant_parts(v_qs, exam_standard, paper_meta, export_part_scope)
                    if p1_qs and p2_qs:
                        single_meta = {**paper_meta, "separatePartSheets": False}
                        p1_pdf = PDFExamExporter.generate_pdf(
                            exam_title=exam_title, subject=subject_name, exam_code=v_code, questions=p1_qs,
                            university=university_name, faculty=faculty_name, duration_minutes=duration_minutes,
                            include_answer_key=include_answer_key, include_explanation=include_explanation,
                            include_omr_sheet=per_var_omr, exam_standard=exam_standard,
                            part_numbering_mode=part_numbering_mode, exam_language=exam_language, paper_meta=single_meta,
                        )
                        p2_pdf = PDFExamExporter.generate_pdf(
                            exam_title=exam_title, subject=subject_name, exam_code=v_code, questions=p2_qs,
                            university=university_name, faculty=faculty_name, duration_minutes=duration_minutes,
                            include_answer_key=include_answer_key, include_explanation=include_explanation,
                            include_omr_sheet=False, exam_standard=exam_standard,
                            part_numbering_mode=part_numbering_mode, exam_language=exam_language, paper_meta=single_meta,
                        )
                        zf.writestr(f"De_Thi_MaDe_{v_code}_Phan1_TracNghiem.pdf", p1_pdf)
                        zf.writestr(f"De_Thi_MaDe_{v_code}_Phan2_TuLuan.pdf", p2_pdf)
                        continue
                    v_pdf = PDFExamExporter.generate_pdf(
                        exam_title=exam_title, subject=subject_name, exam_code=v_code, questions=v_qs,
                        university=university_name, faculty=faculty_name, duration_minutes=duration_minutes,
                        include_answer_key=include_answer_key, include_explanation=include_explanation,
                        include_omr_sheet=per_var_omr, exam_standard=exam_standard,
                        part_numbering_mode=part_numbering_mode, exam_language=exam_language, paper_meta=paper_meta,
                    )
                    zf.writestr(f"De_Thi_MaDe_{v_code}.pdf", v_pdf)
                if include_omr and omr_mode == "single_shared" and has_machine_scorable_omr(selected_variants[0]["questions"], exam_standard):
                    shared_pdf_omr = PDFExamExporter.generate_omr_50_pdf(
                        university=university_name, faculty=faculty_name, subject=subject_name,
                        exam_code="" if len(selected_variants) > 1 else str(selected_variants[0]["examCode"]),
                        questions=selected_variants[0]["questions"], exam_standard=exam_standard,
                        part_numbering_mode=part_numbering_mode, shared_blank_code=len(selected_variants) > 1,
                    )
                    zf.writestr("Phieu_Tra_Loi_OMR.pdf", shared_pdf_omr)
            zip_buf.seek(0)
            filename = f"Bo_De_PDF_{code_label}_{timestamp}.zip"
            return Response(
                content=zip_buf.getvalue(),
                media_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'}
            )

        pdf_bytes = PDFExamExporter.generate_multi_pdf(
            variants=selected_variants,
            exam_title=exam_title,
            subject=subject_name,
            university=university_name,
            faculty=faculty_name,
            duration_minutes=duration_minutes,
            include_answer_key=include_answer_key,
            include_explanation=include_explanation,
            include_omr_sheet=include_omr,
            exam_standard=exam_standard,
            part_numbering_mode=part_numbering_mode,
            exam_language=exam_language,
            paper_meta=paper_meta,
            omr_mode=omr_mode,
        )
        filename = f"De_Thi_{code_label}_{timestamp}.pdf"
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )

    elif export_fmt == "qti":
        if not _is_qti_export_enabled():
            raise HTTPException(
                status_code=403,
                detail="Phân hệ Xuất QTI LMS hiện đang tạm đóng bởi Quản trị viên."
            )
        if len(selected_variants) > 1:
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for variant in selected_variants:
                    v_code = str(variant["examCode"])
                    v_zip = QTIExporter.export_qti21_package_zip(
                        title=f"{exam_title} - Ma {v_code}",
                        questions=variant["questions"],
                        exam_standard=exam_standard,
                        part_numbering_mode=part_numbering_mode,
                        exam_language=exam_language,
                        include_answer_key=include_answer_key,
                        include_explanation=include_explanation,
                    )
                    zf.writestr(f"Goi_LMS_QTI_2.1_MaDe_{v_code}.zip", v_zip)
            zip_buf.seek(0)
            filename = f"Goi_LMS_QTI_2.1_{code_label}_{timestamp}.zip"
            return Response(
                content=zip_buf.getvalue(),
                media_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'}
            )

        zip_bytes = QTIExporter.export_qti21_package_zip(
            title=exam_title,
            questions=selected_variants[0]["questions"],
            exam_standard=exam_standard,
            part_numbering_mode=part_numbering_mode,
            exam_language=exam_language,
            include_answer_key=include_answer_key,
            include_explanation=include_explanation,
        )
        filename = f"Goi_LMS_QTI_2.1_{code_label}_{timestamp}.zip"
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )

    else:
        is_sep_zip = merge_mode == "zip" and (len(selected_variants) > 1 or export_part_scope == "separate_sheets")
        if is_sep_zip:
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                per_var_omr = bool(include_omr and omr_mode == "per_variant")
                for variant in selected_variants:
                    v_code = str(variant["examCode"])
                    v_qs = variant["questions"]
                    p1_qs, p2_qs = _split_separated_variant_parts(v_qs, exam_standard, paper_meta, export_part_scope)
                    if p1_qs and p2_qs:
                        single_meta = {**paper_meta, "separatePartSheets": False}
                        p1_docx = WordExamExporter.generate_docx(
                            exam_title=exam_title, subject=subject_name, exam_code=v_code, questions=p1_qs,
                            university=university_name, faculty=faculty_name, duration_minutes=duration_minutes,
                            include_answer_key=include_answer_key, include_explanation=include_explanation,
                            include_omr_sheet=per_var_omr, exam_standard=exam_standard,
                            part_numbering_mode=part_numbering_mode, exam_language=exam_language, paper_meta=single_meta,
                        )
                        p2_docx = WordExamExporter.generate_docx(
                            exam_title=exam_title, subject=subject_name, exam_code=v_code, questions=p2_qs,
                            university=university_name, faculty=faculty_name, duration_minutes=duration_minutes,
                            include_answer_key=include_answer_key, include_explanation=include_explanation,
                            include_omr_sheet=False, exam_standard=exam_standard,
                            part_numbering_mode=part_numbering_mode, exam_language=exam_language, paper_meta=single_meta,
                        )
                        zf.writestr(f"De_Thi_MaDe_{v_code}_Phan1_TracNghiem.docx", p1_docx)
                        zf.writestr(f"De_Thi_MaDe_{v_code}_Phan2_TuLuan.docx", p2_docx)
                        continue
                    v_docx = WordExamExporter.generate_docx(
                        exam_title=exam_title, subject=subject_name, exam_code=v_code, questions=v_qs,
                        university=university_name, faculty=faculty_name, duration_minutes=duration_minutes,
                        include_answer_key=include_answer_key, include_explanation=include_explanation,
                        include_omr_sheet=per_var_omr, exam_standard=exam_standard,
                        part_numbering_mode=part_numbering_mode, exam_language=exam_language, paper_meta=paper_meta,
                    )
                    zf.writestr(f"De_Thi_MaDe_{v_code}.docx", v_docx)
                if include_omr and omr_mode == "single_shared" and has_machine_scorable_omr(selected_variants[0]["questions"], exam_standard):
                    shared_docx_omr = WordExamExporter.generate_omr_50_docx(
                        university=university_name, faculty=faculty_name, subject=subject_name,
                        exam_code="" if len(selected_variants) > 1 else str(selected_variants[0]["examCode"]),
                        questions=selected_variants[0]["questions"], exam_standard=exam_standard,
                        part_numbering_mode=part_numbering_mode, shared_blank_code=len(selected_variants) > 1,
                    )
                    zf.writestr("Phieu_Tra_Loi_OMR.docx", shared_docx_omr)
            zip_buf.seek(0)
            filename = f"Bo_De_Word_{code_label}_{timestamp}.zip"
            return Response(
                content=zip_buf.getvalue(),
                media_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="{filename}"'}
            )

        docx_bytes = WordExamExporter.generate_multi_docx(
            variants=selected_variants,
            exam_title=exam_title,
            subject=subject_name,
            university=university_name,
            faculty=faculty_name,
            duration_minutes=duration_minutes,
            include_answer_key=include_answer_key,
            include_explanation=include_explanation,
            include_omr_sheet=include_omr,
            exam_standard=exam_standard,
            part_numbering_mode=part_numbering_mode,
            exam_language=exam_language,
            paper_meta=paper_meta,
            omr_mode=omr_mode,
        )
        filename = f"De_Thi_{code_label}_{timestamp}.docx"
        return Response(
            content=docx_bytes,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )


# EXAM RECORD ARCHIVE & HISTORY (POST /api/v1/exams/save)
@app.post("/api/v1/exams/save", status_code=status.HTTP_201_CREATED)
@app.post("/exams/save", status_code=status.HTTP_201_CREATED)
@app.post("/save", status_code=status.HTTP_201_CREATED)
@app.post("/exams", status_code=status.HTTP_201_CREATED)
def save_exam_record(
    payload: CreateExamRecordRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    role = _assert_exam_staff_access(current_user, "lưu đề thi vào Kho Đề")
    owner_aliases = _resolve_exam_owner_aliases(current_user)
    eid = payload.id or f"exam-{uuid.uuid4().hex[:8]}"
    # Không tin userId giả mạo từ client khi không phải admin/super_admin
    if role in ("admin", "super_admin"):
        user_id = payload.get_user_id() or current_user["user_id"]
    else:
        user_id = str(current_user["user_id"])
    title = payload.get_title()
    subject = payload.get_subject()
    faculty = payload.get_faculty()
    university = payload.get_university()
    duration = payload.get_duration()
    codes = payload.get_exam_codes()
    q_ids = payload.get_question_ids()
    export_fmt = payload.format or "docx"

    # 1. Upsert bài thi đã kiểm duyệt vào DB exams.exams (tránh tạo bản ghi trùng khi xuất nhiều định dạng)
    resolved_questions = list(payload.questions) if payload.questions else []
    if resolved_questions:
        _upsert_exam_questions_to_db(db, resolved_questions, user_id)
    elif q_ids:
        db_qs = db.query(QuestionDB).filter(QuestionDB.id.in_(q_ids)).all()
        by_id = {q.id: format_question_response(q) for q in db_qs}
        resolved_questions = [by_id[qid] for qid in q_ids if qid in by_id]

    existing_exam = db.query(ExamDB).filter(ExamDB.id == eid).first()
    if existing_exam and role == "lecturer" and str(existing_exam.user_id) not in owner_aliases:
        raise HTTPException(status_code=403, detail="Bạn không có quyền ghi đè đề thi của giảng viên khác.")
    if not resolved_questions and existing_exam and existing_exam.questions_snapshot:
        existing_snap = existing_exam.questions_snapshot
        if isinstance(existing_snap, str):
            try:
                existing_snap = json.loads(existing_snap or "[]")
            except Exception:
                existing_snap = []
        if isinstance(existing_snap, list) and existing_snap:
            resolved_questions = existing_snap
    if not resolved_questions:
        raise HTTPException(
            status_code=400,
            detail="Đề thi lưu kho bắt buộc phải có ít nhất 1 câu hỏi chi tiết (`questions` hoặc `selected_question_ids` hợp lệ).",
        )

    effective_q_ids = q_ids or [str(q.get("id") or "") for q in resolved_questions if isinstance(q, dict) and q.get("id")]
    if existing_exam:
        existing_exam.title = title
        existing_exam.subject = subject
        existing_exam.faculty = faculty
        existing_exam.university = university
        existing_exam.duration_minutes = duration
        existing_exam.exam_codes = codes
        existing_exam.selected_question_ids = effective_q_ids
        existing_exam.questions_snapshot = resolved_questions
        existing_exam.format = export_fmt
        new_exam = existing_exam
        db.query(ExamVariantDB).filter(ExamVariantDB.exam_id == eid).delete()
    else:
        new_exam = ExamDB(
            id=eid,
            user_id=user_id,
            title=title,
            subject=subject,
            faculty=faculty,
            university=university,
            duration_minutes=duration,
            exam_codes=codes,
            selected_question_ids=effective_q_ids,
            questions_snapshot=resolved_questions,
            format=export_fmt,
            created_at=datetime.now(timezone.utc).replace(tzinfo=None)
        )
        db.add(new_exam)

    # 2. Lưu chi tiết các biến thể mã đề vào DB exams.exam_variants
    variants_to_save = payload.variants
    if not variants_to_save and resolved_questions and len(codes) > 1:
        try:
            shuffled = ExamShuffler.generate_variants(
                questions=resolved_questions,
                exam_code_count=len(codes),
                base_exam_code=int(codes[0]) if codes[0].isdigit() else 101
            )
            variants_to_save = shuffled.get("variants", [])
        except Exception as e:
            print(f"[EXAM-SERVICE] Shuffler warning: {e}")

    if variants_to_save:
        for v in variants_to_save:
            var_id = f"var-{uuid.uuid4().hex[:8]}"
            var_code = str(v.get("examCode") or v.get("exam_code") or "101")
            var_questions = v.get("questions", [])
            q_seq = [q.get("id") for q in var_questions] if var_questions else q_ids
            ans_keys = v.get("answerKey") or v.get("answer_keys") or []
            
            db_variant = ExamVariantDB(
                id=var_id,
                exam_id=eid,
                exam_code=var_code,
                question_sequence=q_seq,
                options_permutation=[{q.get("id"): [opt.get("id") for opt in q.get("options", [])]} for q in var_questions] if var_questions else [],
                answer_keys=ans_keys,
                created_at=datetime.now(timezone.utc).replace(tzinfo=None)
            )
            db.add(db_variant)

    # 3. Ghi log kiểm toán exam_audit_logs
    try:
        exam_audit = ExamAuditLogDB(
            id=f"exam-audit-{datetime.now(timezone.utc).replace(tzinfo=None).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:4]}",
            exam_id=eid,
            user_id=user_id,
            action="create",
            details={"title": payload.title, "exam_codes": payload.get_exam_codes(), "question_count": len(payload.get_question_ids())},
            performed_at=datetime.now(timezone.utc).replace(tzinfo=None)
        )
        db.add(exam_audit)
    except Exception as audit_err:
        logger.warning("[EXAM-SERVICE] Failed to record exam audit log: %s", audit_err)

    # 4. Ghi log hoạt động khảo thí vào DB system_activities
    try:
        act_id = f"act-{uuid.uuid4().hex[:8]}"
        db.add(SystemActivityDB(
            id=act_id,
            user_id=user_id,
            action_type="save_exam",
            title=f"Lưu đề thi kiểm duyệt: {title}",
            detail=f"{subject} - {len(q_ids)} câu hỏi - {len(codes)} mã đề ({export_fmt.upper()})",
            icon_name="CheckCircle2",
            badge_color="text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
            created_at=datetime.now(timezone.utc).replace(tzinfo=None)
        ))
    except Exception as act_err:
        logger.warning("[EXAM-SERVICE] Failed to record save_exam activity: %s", act_err)

    db.commit()
    db.refresh(new_exam)

    return {
        "status": "success",
        "message": "Đã lưu bài thi đã kiểm duyệt thành công vào CSDL exams.exams.",
        "exam": format_exam_response(new_exam),
        "savedAt": new_exam.created_at.isoformat()
    }


@app.get(
    "/exams",
    tags=["quanta_tool"],
    description="Lấy danh sách các gói đề thi đã lưu của giảng viên.",
)
@app.get("/api/v1/exams")
def list_exams(
    user_id: Optional[str] = Query(None, description="Lọc theo mã định danh giảng viên"),
    keyword: Optional[str] = Query(None, description="Tìm kiếm đề thi theo tiêu đề hoặc môn học"),
    limit: int = Query(20, ge=1, le=100),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    role = _assert_exam_staff_access(current_user, "xem danh sách đề thi Giảng viên")
    query = db.query(ExamDB)
    
    # Giảng viên chỉ xem đề thi của chính mình; Admin / Trưởng bộ môn có thể lọc theo user_id hoặc xem tất cả
    if role == "lecturer":
        auth_uid = current_user.get("user_id")
        if auth_uid and auth_uid != "usr-lec-001":
            target_user_id = auth_uid
        else:
            target_user_id = user_id or auth_uid
    elif role in ("head_of_department", "admin", "super_admin"):
        target_user_id = user_id
    else:
        target_user_id = current_user.get("user_id")

    if target_user_id:
        query = query.filter(ExamDB.user_id == target_user_id)
    ordered = query.order_by(desc(ExamDB.created_at))
    kw_clean = keyword.strip() if isinstance(keyword, str) else ""
    if kw_clean:
        def _fold(s: str) -> str:
            nfd = unicodedata.normalize("NFD", (s or "").lower())
            return "".join(c for c in nfd if unicodedata.category(c) != "Mn").replace("đ", "d")
        kw_f = _fold(kw_clean)
        all_rows = ordered.all()
        exams = [e for e in all_rows if kw_f in _fold(f"{e.title or ''} {e.subject or ''}")][:limit]
    else:
        exams = ordered.limit(limit).all()
    return [format_exam_response(e) for e in exams]


@app.get(
    "/exams/analytics",
    tags=["quanta_tool"],
    description="Xem thống kê tổng số câu hỏi, trạng thái duyệt, phân bố Bloom và số đề đã lưu.",
)
def get_analytics(db: Session = Depends(get_db)):
    total_q = db.query(QuestionDB).count()
    approved_q = db.query(QuestionDB).filter(QuestionDB.status == "approved").count()
    pending_q = db.query(QuestionDB).filter(QuestionDB.status == "pending").count()
    rejected_q = db.query(QuestionDB).filter(QuestionDB.status == "rejected").count()

    bloom_rows = db.query(
        QuestionDB.bloom_level, func.count(QuestionDB.id)
    ).group_by(QuestionDB.bloom_level).all()

    bloom_dist = {level: count for level, count in bloom_rows}
    total_exams = db.query(ExamDB).count()

    return {
        "totalQuestions": total_q,
        "approvedQuestions": approved_q,
        "pendingQuestions": pending_q,
        "rejectedQuestions": rejected_q,
        "bloomDistribution": {
            "nhanBiet": bloom_dist.get("Nhận biết", 0),
            "thongHieu": bloom_dist.get("Thông hiểu", 0),
            "vanDung": bloom_dist.get("Vận dụng", 0),
            "phanTich": bloom_dist.get("Phân tích", 0)
        },
        "totalExamsPackaged": total_exams
    }


def _strip_accents_exam(val: str) -> str:
    nfd = unicodedata.normalize("NFD", (val or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").replace("đ", "d").strip()


def _resolve_exam_owner_aliases(
    current_user: Dict[str, Any],
    x_user_email: Optional[str] = None,
    x_internal_gateway_secret: Optional[str] = None,
    x_forwarded_host: Optional[str] = None,
    owner_ids_csv: Optional[str] = None,
    explicit_user_id: Optional[str] = None,
) -> List[str]:
    aliases: List[str] = []
    trusted = _is_trusted_gateway(x_internal_gateway_secret)
    role = (current_user.get("role") or "").strip().lower()
    raw_cands: List[str] = [
        str(current_user.get("user_id") or "").strip(),
        str(explicit_user_id or "").strip(),
    ]
    uid0 = raw_cands[0]
    if uid0.endswith("__staff"):
        raw_cands.append(uid0[:-7])
    elif uid0 and not uid0.endswith("__stu"):
        raw_cands.append(f"{uid0}__staff")
    if uid0 in ("usr-lec-001", "usr-lec-001__staff"):
        raw_cands.extend(["usr-lec-001", "lec-001"])
    elif uid0 == "lec-001":
        raw_cands.append("usr-lec-001")

    if trusted and x_user_email and x_user_email.strip():
        raw_cands.append(x_user_email.strip().lower())
    else:
        cur_email = str(current_user.get("email") or "").strip().lower()
        if cur_email and not cur_email.endswith("@vnu.edu.vn"):
            raw_cands.append(cur_email)

    if trusted and owner_ids_csv and (not x_forwarded_host or role in ("admin", "super_admin", "head_of_department")):
        for item in owner_ids_csv.split(","):
            s = item.strip()
            if s:
                raw_cands.append(s)

    for c in raw_cands:
        if c and c not in aliases:
            aliases.append(c)
    return aliases


def _format_inspect_question_item(q: Any) -> Dict[str, Any]:
    if isinstance(q, dict):
        q_text = str(q.get("question") or q.get("question_text") or "")
        corr_id = str(q.get("correctAnswerId") or q.get("correct_answer_id") or "")
        bloom = str(q.get("bloomLevel") or q.get("bloom_level") or "Thông hiểu")
        return {
            **q,
            "question": q_text,
            "question_text": q_text,
            "correctAnswerId": corr_id,
            "correct_answer_id": corr_id,
            "bloomLevel": bloom,
            "bloom_level": bloom,
        }
    d = format_question_response(q)
    return {
        **d,
        "question_text": d.get("question", ""),
        "correct_answer_id": d.get("correctAnswerId", ""),
        "bloom_level": d.get("bloomLevel", "Thông hiểu"),
    }


@app.get("/exams/workspace/sync")
@app.get("/api/v1/exams/workspace/sync")
def get_workspace_sync(
    user_id: Optional[str] = Query(None),
    owner_ids: Optional[str] = Query(None),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Lấy trạng thái câu hỏi & cấu hình đề thi đang làm dở theo tài khoản để đồng bộ xuyên trình duyệt."""
    _assert_exam_staff_access(current_user, "đồng bộ không gian soạn đề Giảng viên")
    aliases = _resolve_exam_owner_aliases(
        current_user,
        x_user_email=x_user_email,
        x_internal_gateway_secret=x_internal_gateway_secret,
        x_forwarded_host=x_forwarded_host,
        owner_ids_csv=owner_ids,
        explicit_user_id=user_id,
    )
    if not aliases:
        return {"questions": [], "examMeta": None, "updatedAtMs": 0, "source": "empty"}

    lower_aliases = [a.lower() for a in aliases]
    sync_row = (
        db.query(UserWorkspaceSyncDB)
        .filter(func.lower(UserWorkspaceSyncDB.user_id).in_(lower_aliases))
        .order_by(desc(UserWorkspaceSyncDB.updated_at_ms))
        .first()
    )
    if sync_row:
        qs = sync_row.questions_json
        if isinstance(qs, str):
            try:
                qs = json.loads(qs or "[]")
            except Exception:
                qs = []
        meta = sync_row.exam_meta_json
        if isinstance(meta, str):
            try:
                meta = json.loads(meta or "null")
            except Exception:
                meta = None
        if isinstance(qs, list) and (len(qs) > 0 or (sync_row.updated_at_ms or 0) > 0):
            return {
                "questions": qs,
                "examMeta": meta,
                "updatedAtMs": int(sync_row.updated_at_ms or 0),
                "source": "workspace",
            }

    # Fallback: Nếu tài khoản chưa từng sync workspace nhưng đã có đề lưu trong ExamDB
    latest_exam = (
        db.query(ExamDB)
        .filter(func.lower(ExamDB.user_id).in_(lower_aliases))
        .order_by(desc(ExamDB.created_at))
        .first()
    )
    if latest_exam:
        snap = getattr(latest_exam, "questions_snapshot", None)
        if isinstance(snap, str):
            try:
                snap = json.loads(snap or "[]")
            except Exception:
                snap = []
        fallback_qs = snap if isinstance(snap, list) and len(snap) > 0 else []
        if not fallback_qs and latest_exam.selected_question_ids:
            q_ids = latest_exam.selected_question_ids
            q_rows = db.query(QuestionDB).filter(QuestionDB.id.in_(q_ids)).all()
            q_map = {q.id: format_question_response(q) for q in q_rows}
            fallback_qs = [q_map[qid] for qid in q_ids if qid in q_map]
        if fallback_qs:
            return {
                "questions": fallback_qs,
                "examMeta": {
                    "examTitle": latest_exam.title,
                    "subjectName": latest_exam.subject,
                    "facultyName": latest_exam.faculty,
                    "universityName": latest_exam.university,
                    "examDuration": latest_exam.duration_minutes,
                    "examCodeCount": len(latest_exam.exam_codes or []) or 4,
                },
                "updatedAtMs": int(latest_exam.created_at.timestamp() * 1000) if latest_exam.created_at else 1,
                "source": "saved_exam",
            }

    return {"questions": [], "examMeta": None, "updatedAtMs": 0, "source": "empty"}


@app.put("/exams/workspace/sync")
@app.put("/api/v1/exams/workspace/sync")
def upsert_workspace_sync(
    payload: WorkspaceSyncRequest,
    user_id: Optional[str] = Query(None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Lưu trạng thái câu hỏi & cấu hình đề thi đang làm dở của giảng viên lên DB để đồng bộ mọi trình duyệt."""
    _assert_exam_staff_access(current_user, "lưu đồng bộ không gian soạn đề Giảng viên")
    target_uid = (current_user.get("user_id") or user_id or "").strip()
    if not target_uid:
        raise HTTPException(status_code=400, detail="Thiếu mã người dùng để đồng bộ.")

    now_ms = int(datetime.now(timezone.utc).replace(tzinfo=None).timestamp() * 1000)
    incoming_ms = int(payload.clientUpdatedAt or now_ms)
    row = db.query(UserWorkspaceSyncDB).filter(UserWorkspaceSyncDB.user_id == target_uid).first()
    if row:
        if payload.questions is not None:
            row.questions_json = payload.questions
        if payload.examMeta is not None:
            row.exam_meta_json = payload.examMeta
        row.updated_at_ms = max(incoming_ms, int(row.updated_at_ms or 0) + 1) if payload.clientUpdatedAt is None else incoming_ms
        row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        row = UserWorkspaceSyncDB(
            user_id=target_uid,
            questions_json=payload.questions if payload.questions is not None else [],
            exam_meta_json=payload.examMeta,
            updated_at_ms=incoming_ms,
            updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        db.add(row)
    db.commit()
    return {
        "status": "ok",
        "updatedAtMs": int(row.updated_at_ms or 0),
        "questionCount": len(row.questions_json or []),
    }


@app.get("/exams/internal/inspect")
@app.get("/api/v1/exams/internal/inspect")
def internal_inspect_exam(
    exam_id: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    limit: int = Query(20, ge=1, le=500),
    fallback_latest: bool = Query(False),
    owner_ids: Optional[str] = Query(None),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """API nội bộ cho ai-service tra cứu chi tiết đề thi, câu hỏi và đáp án theo ID hoặc từ khóa."""
    if not _is_trusted_gateway(x_internal_gateway_secret):
        raise HTTPException(status_code=403, detail="Forbidden: Invalid internal gateway secret.")
    role = _assert_exam_staff_access(current_user, "xem chi tiết đề thi Giảng viên")
    if x_forwarded_host and role not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Forbidden: Internal exam inspect endpoint.")

    aliases = _resolve_exam_owner_aliases(
        current_user,
        x_user_email=x_user_email,
        x_internal_gateway_secret=x_internal_gateway_secret,
        x_forwarded_host=x_forwarded_host,
        owner_ids_csv=owner_ids,
    )
    lower_aliases = [a.lower() for a in aliases]

    base_q = db.query(ExamDB)
    if role == "lecturer" and lower_aliases:
        base_q = base_q.filter(func.lower(ExamDB.user_id).in_(lower_aliases))

    matched_exams: List[ExamDB] = []
    clean_eid = (exam_id or "").strip()
    clean_kw = (keyword or "").strip()
    if clean_eid:
        ex_one = base_q.filter(ExamDB.id == clean_eid).first()
        if ex_one:
            matched_exams = [ex_one]
    elif clean_kw:
        candidates = base_q.order_by(desc(ExamDB.created_at)).limit(80).all()
        kw_norm = _strip_accents_exam(clean_kw)
        kw_toks = [t for t in re.split(r"[^a-z0-9]+", kw_norm) if len(t) >= 2]
        scored: List[tuple] = []
        for idx, cand in enumerate(candidates):
            hay = _strip_accents_exam(f"{cand.title or ''} {cand.subject or ''}")
            if not hay:
                continue
            if kw_norm == hay:
                sc = 1.0
            elif kw_norm in hay:
                sc = 0.9
            elif kw_toks:
                hits = sum(1 for t in kw_toks if t in hay)
                cov = hits / len(kw_toks)
                sc = cov * 0.85 if (hits >= (1 if len(kw_toks) <= 1 else 2) and cov >= 0.55) else 0.0
            else:
                sc = 0.0
            if sc > 0.0:
                scored.append((-sc, idx, cand))
        scored.sort(key=lambda x: (x[0], x[1]))
        matched_exams = [x[2] for x in scored[:5]]
    elif fallback_latest:
        ex_latest = base_q.order_by(desc(ExamDB.created_at)).first()
        if ex_latest:
            matched_exams = [ex_latest]

    if not matched_exams:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi gói đề thi.")

    exam = matched_exams[0]
    res = format_exam_response(exam)
    variants = (
        db.query(ExamVariantDB)
        .filter(ExamVariantDB.exam_id == exam.id)
        .order_by(ExamVariantDB.exam_code.asc())
        .limit(6)
        .all()
    )
    variant_list = [
        {
            "id": v.id,
            "examCode": v.exam_code,
            "questionSequence": v.question_sequence if isinstance(v.question_sequence, list) else json.loads(v.question_sequence or "[]"),
            "answerKey": v.answer_keys if isinstance(v.answer_keys, list) else json.loads(v.answer_keys or "[]"),
        }
        for v in variants
    ]
    answer_keys = variant_list[0]["answerKey"][:limit] if variant_list else []
    variant_codes = [v["examCode"] for v in variant_list if v.get("examCode")]

    detailed_qs: List[Dict[str, Any]] = []
    q_ids = res.get("selectedQuestionIds", [])
    if q_ids:
        sub_ids = [str(qid) for qid in q_ids[:limit] if qid]
        if sub_ids:
            q_rows = db.query(QuestionDB).filter(QuestionDB.id.in_(sub_ids)).all()
            q_map = {q.id: _format_inspect_question_item(q) for q in q_rows}
            detailed_qs = [q_map[qid] for qid in sub_ids if qid in q_map]
    if not detailed_qs:
        snap = getattr(exam, "questions_snapshot", None)
        if isinstance(snap, str):
            try:
                snap = json.loads(snap or "[]")
            except Exception:
                snap = []
        if isinstance(snap, list):
            detailed_qs = [_format_inspect_question_item(q) for q in snap[:limit] if isinstance(q, dict)]

    exam_codes = res.get("examCodes") or variant_codes
    total_questions = len(q_ids) if q_ids else len(detailed_qs)

    return {
        "exam": {
            "id": exam.id,
            "userId": exam.user_id,
            "title": exam.title,
            "subject": exam.subject,
            "faculty": exam.faculty,
            "university": exam.university,
            "durationMinutes": exam.duration_minutes,
            "format": exam.format,
            "createdAt": res.get("createdAt"),
            "examCodes": exam_codes,
            "totalQuestions": total_questions,
        },
        "questions": detailed_qs,
        "answerKeys": answer_keys,
        "variants": variant_list,
        "otherMatches": [
            {"id": m.id, "title": m.title, "subject": m.subject}
            for m in matched_exams[1:]
        ],
    }


@app.get(
    "/exams/{exam_id}",
    tags=["quanta_tool"],
    description="Xem chi tiết gói đề thi gồm các mã đề biến thể, đáp án và câu hỏi.",
)
@app.get("/api/v1/exams/{exam_id}")
def get_exam(
    exam_id: str,
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = _assert_exam_staff_access(current_user, "xem chi tiết đề thi Giảng viên")
    exam = db.query(ExamDB).filter(ExamDB.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy bản ghi gói đề thi.")
    owner_aliases = _resolve_exam_owner_aliases(
        current_user,
        x_user_email=x_user_email,
        x_internal_gateway_secret=x_internal_gateway_secret,
        x_forwarded_host=x_forwarded_host,
    )
    lower_aliases = {a.lower() for a in owner_aliases}
    if role == "lecturer" and str(exam.user_id or "").strip().lower() not in lower_aliases:
        raise HTTPException(status_code=403, detail="Bạn không có quyền xem chi tiết đề thi của giảng viên khác.")
    res = format_exam_response(exam)
    # Trả về chi tiết các biến thể mã đề và câu hỏi kèm theo để Frontend tái tạo trực quan
    variants = db.query(ExamVariantDB).filter(ExamVariantDB.exam_id == exam_id).all()
    res["variants"] = [
        {
            "id": v.id,
            "examCode": v.exam_code,
            "questionSequence": v.question_sequence if isinstance(v.question_sequence, list) else json.loads(v.question_sequence or "[]"),
            "answerKey": v.answer_keys if isinstance(v.answer_keys, list) else json.loads(v.answer_keys or "[]")
        }
        for v in variants
    ]
    snap = getattr(exam, "questions_snapshot", None)
    if isinstance(snap, str):
        try:
            snap = json.loads(snap or "[]")
        except Exception:
            snap = []
    if isinstance(snap, list) and len(snap) > 0:
        res["questions"] = snap
    else:
        q_ids = res.get("selectedQuestionIds", [])
        if q_ids:
            q_rows = db.query(QuestionDB).filter(QuestionDB.id.in_(q_ids)).all()
            q_map = {q.id: format_question_response(q) for q in q_rows}
            res["questions"] = [q_map[qid] for qid in q_ids if qid in q_map]
        else:
            res["questions"] = []
    return res

@app.get("/exams/{exam_id}/download")
@app.get("/api/v1/exams/{exam_id}/download")
def download_saved_exam(
    exam_id: str,
    format: str = Query("zip", pattern="^(zip|pdf|docx|qti)$"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Tải lại bộ đề thi đã lưu trữ theo định dạng yêu cầu (zip, pdf, docx, qti)."""
    role = _assert_exam_staff_access(current_user, "tải đề thi Giảng viên")
    exam = db.query(ExamDB).filter(ExamDB.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài thi với ID tương ứng.")

    owner_aliases = _resolve_exam_owner_aliases(current_user)
    if role == "lecturer" and str(exam.user_id) not in owner_aliases:
        raise HTTPException(status_code=403, detail="Bạn không có quyền tải đề thi của giảng viên khác.")

    snap = getattr(exam, "questions_snapshot", None)
    if isinstance(snap, str):
        try:
            snap = json.loads(snap or "[]")
        except Exception:
            snap = []
    q_ids = exam.selected_question_ids or []
    questions = _resolve_questions(snap if isinstance(snap, list) and snap else None, q_ids, db)
    if not questions:
        raise HTTPException(status_code=400, detail="Không tìm thấy câu hỏi thuộc gói đề thi này.")

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    export_fmt = format.lower()
    exam_code = str(exam.exam_codes[0] if exam.exam_codes else "101")

    if export_fmt in ("moodle_xml", "moodlexml"):
        tf_mode = str((req.config or {}).get("trueFalseMode") or "cloze").lower()
        tf_mode = "split" if tf_mode == "split" else "cloze"
        if len(selected_variants) > 1 and merge_mode == "zip":
            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for variant in selected_variants:
                    v_code = str(variant["examCode"])
                    v_qs = variant["questions"]
                    xml_str = MoodleXMLExporter.export_moodle_xml(
                        title=f"{exam_title} - Mã đề {v_code}",
                        questions=v_qs,
                        exam_standard=exam_standard,
                        exam_language=exam_language,
                        include_explanation=include_explanation,
                        true_false_mode=tf_mode,
                        category_name=f"{subject_name} - MaDe {v_code}",
                    )
                    zf.writestr(f"UTH_Courses_Moodle_MaDe_{v_code}.xml", xml_str.encode("utf-8"))
            zip_buf.seek(0)
            return Response(
                content=zip_buf.getvalue(),
                media_type="application/zip",
                headers={"Content-Disposition": f'attachment; filename="UTH_Courses_Moodle_{code_label}_{timestamp}.zip"'},
            )
        xml_str = MoodleXMLExporter.export_moodle_xml(
            title=f"{exam_title} - Mã đề {selected_variants[0]['examCode']}",
            questions=selected_variants[0]["questions"],
            exam_standard=exam_standard,
            exam_language=exam_language,
            include_explanation=include_explanation,
            true_false_mode=tf_mode,
            category_name=subject_name or exam_title,
        )
        return Response(
            content=xml_str.encode("utf-8"),
            media_type="application/xml; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="UTH_Courses_Moodle_{code_label}_{timestamp}.xml"'},
        )

    if export_fmt in ("zip", "bundle"):
        zip_bytes = ExamBundleExporter.generate_exam_bundle_zip(
            exam_title=exam.title,
            subject=exam.subject,
            questions=questions,
            university=exam.university or "ĐẠI HỌC QUỐC GIA",
            faculty=exam.faculty or "Khoa Kinh tế & Quản trị",
            duration_minutes=exam.duration_minutes or 60,
            exam_code_count=len(exam.exam_codes) if exam.exam_codes else 4,
            base_exam_code=int(exam_code) if exam_code.isdigit() else 101,
            include_answer_key=True,
            include_explanation=True,
            include_omr_sheet=True,
            include_qti=_is_qti_export_enabled(),
        )
        filename = f"Bo_De_Thi_{exam_id}_{timestamp}.zip"
        return Response(content=zip_bytes, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    elif export_fmt == "pdf":
        pdf_bytes = PDFExamExporter.generate_pdf(
            exam_title=exam.title,
            subject=exam.subject,
            exam_code=exam_code,
            questions=questions,
            university=exam.university or "ĐẠI HỌC QUỐC GIA",
            faculty=exam.faculty or "Khoa Kinh tế & Quản trị",
            duration_minutes=exam.duration_minutes or 60,
            include_answer_key=True,
            include_explanation=False,
            include_omr_sheet=True
        )
        filename = f"De_Thi_{exam_code}_{timestamp}.pdf"
        return Response(content=pdf_bytes, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    elif export_fmt == "qti":
        if not _is_qti_export_enabled():
            raise HTTPException(
                status_code=403,
                detail="Phân hệ Xuất QTI LMS hiện đang tạm đóng bởi Quản trị viên."
            )
        zip_bytes = QTIExporter.export_qti21_package_zip(title=exam.title, questions=questions)
        filename = f"Goi_LMS_QTI_2.1_{exam_code}_{timestamp}.zip"
        return Response(content=zip_bytes, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    else:
        docx_bytes = WordExamExporter.generate_docx(
            exam_title=exam.title,
            subject=exam.subject,
            exam_code=exam_code,
            questions=questions,
            university=exam.university or "ĐẠI HỌC QUỐC GIA",
            faculty=exam.faculty or "Khoa Kinh tế & Quản trị",
            duration_minutes=exam.duration_minutes or 60,
            include_answer_key=True,
            include_explanation=False,
            include_omr_sheet=True
        )
        filename = f"De_Thi_{exam_code}_{timestamp}.docx"
        return Response(content=docx_bytes, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@app.delete(
    "/exams/{exam_id}",
    tags=["quanta_tool"],
    description="Xóa một gói đề thi đã lưu của giảng viên.",
)
@app.delete("/api/v1/exams/{exam_id}")
def delete_saved_exam(
    exam_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Xóa bản ghi gói đề thi với kiểm soát phân quyền (RBAC)."""
    role = _assert_exam_staff_access(current_user, "xóa đề thi Giảng viên")
    exam = db.query(ExamDB).filter(ExamDB.id == exam_id).first()
    if not exam:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài thi cần xóa.")

    owner_aliases = _resolve_exam_owner_aliases(current_user)
    if role == "lecturer" and str(exam.user_id) not in owner_aliases:
        raise HTTPException(status_code=403, detail="Bạn không có quyền xóa đề thi của giảng viên khác.")

    # Đợt C3: Ghi nhật ký xóa sang bảng độc lập `SystemActivityDB` (tránh lỗi FK CASCADE trên `exam_audit_logs.exam_id`)
    db.add(SystemActivityDB(
        id=f"act-del-{uuid.uuid4().hex[:8]}",
        user_id=str(current_user["user_id"]),
        action_type="delete_exam",
        title=f"Xóa gói đề thi: {exam.title or exam_id}",
        detail=f"{exam.subject or 'Đề thi'} (ID: {exam_id})",
        icon_name="Trash2",
        badge_color="text-rose-400 bg-rose-500/10 border-rose-500/20",
        created_at=datetime.now(timezone.utc).replace(tzinfo=None),
    ))
    db.delete(exam)
    db.commit()
    return {"status": "success", "message": f"Đã xóa thành công bài thi {exam_id}."}


# [SCRUM-58] ANALYTICS & BLOOM TAXONOMY ENDPOINTS
@app.get(
    "/analytics/bloom",
    tags=["quanta_tool"],
    description="Thống kê phân bổ câu hỏi theo 4 mức nhận thức Bloom và khuyến nghị sư phạm.",
)
@app.get("/questions/statistics/bloom")
def get_bloom_taxonomy_analytics(
    status: Optional[str] = Query(None, description="Trạng thái câu hỏi: approved, pending, rejected, hoặc all"),
    document_id: Optional[str] = Query(None, description="Mã tài liệu giáo trình lọc"),
    chapter: Optional[str] = Query(None, description="Tên chương lọc"),
    db: Session = Depends(get_db)
):
    """
    [SCRUM-58] Hoàn thiện endpoint thống kê phân bổ tỷ lệ nhận thức Bloom.
    Trả về số lượng, tỷ lệ %, độ lệch so với chuẩn sư phạm 40-30-20-10, 
    chỉ số cân bằng cơ bản/nâng cao và khuyến nghị sư phạm AI.
    """
    stats = calculate_bloom_taxonomy_stats(
        db=db,
        status=status,
        document_id=document_id,
        chapter=chapter
    )
    return stats


@app.get(
    "/analytics/dashboard",
    tags=["quanta_tool"],
    description="Lấy số liệu tổng quan bảng điều khiển giảng viên (giáo trình, câu hỏi, đề thi, Bloom, RAG quota).",
)
def get_dashboard_analytics(request: Request, db: Session = Depends(get_db)):
    """Trả về số liệu thống kê toàn hệ thống cho DashboardScreen đồng bộ với Bloom Statistics"""
    try:
        total_questions = db.query(QuestionDB).count()
        approved_count = db.query(QuestionDB).filter(QuestionDB.status == "approved").count()
        pending_count = db.query(QuestionDB).filter(QuestionDB.status == "pending").count()
        total_exams = db.query(ExamDB).count()

        bloom_stats = calculate_bloom_taxonomy_stats(db=db, status="approved")

        activities = db.query(SystemActivityDB).order_by(desc(SystemActivityDB.created_at)).limit(5).all()
        recent_acts = [
            {
                "id": a.id,
                "action": a.title,
                "detail": a.detail,
                "time": a.created_at.strftime("%H:%M - %d/%m") if a.created_at else "Hôm nay",
                "icon": a.icon_name or "FileText",
                "color": a.badge_color or "text-indigo-400 bg-indigo-500/10 border-indigo-500/20"
            }
            for a in activities
        ]

        total_textbooks = 0
        try:
            doc_service_url = os.getenv("DOCUMENT_SERVICE_URL", "http://127.0.0.1:8002")
            if "document-service" in doc_service_url and not os.path.exists("/.dockerenv"):
                doc_service_url = "http://127.0.0.1:8002"
            fwd_headers: Dict[str, str] = {}
            for hdr in ("authorization", "x-user-id", "x-user-email", "x-user-role", "x-internal-gateway-secret"):
                val = request.headers.get(hdr)
                if val:
                    fwd_headers[hdr] = val
            with httpx.Client(timeout=3.0) as client:
                res = client.get(f"{doc_service_url}/documents", headers=fwd_headers)
                if res.status_code == 200:
                    doc_payload = res.json()
                    if isinstance(doc_payload, list):
                        total_textbooks = len(doc_payload)
                    elif isinstance(doc_payload, dict) and isinstance(doc_payload.get("documents"), list):
                        total_textbooks = len(doc_payload["documents"])
        except Exception as doc_err:
            logger.warning("[EXAM-SERVICE] Failed to fetch textbook count for stats: %s", doc_err)

        used_rag_tokens, max_rag_tokens, total_chunks_count = 0, 200000, 0
        try:
            import sys as _sys
            _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
            if _repo_root not in _sys.path:
                _sys.path.insert(0, _repo_root)
            from shared.db_compat import is_postgres_active, open_db_connection
            if is_postgres_active(DATABASE_URL):
                c_rag = open_db_connection(search_path="rag,documents,public", database_url=DATABASE_URL, readonly=True, timeout=2.0)
                if c_rag:
                    try:
                        r_q = c_rag.execute("SELECT COALESCE(SUM(used_tokens), 0), COALESCE(SUM(max_tokens), 0) FROM rag.usage_quotas").fetchone()
                        if r_q:
                            used_rag_tokens = int(r_q[0] or 0)
                            if int(r_q[1] or 0) > 0:
                                max_rag_tokens = int(r_q[1])
                        r_c = c_rag.execute("SELECT COUNT(*) FROM documents.document_chunks").fetchone()
                        if r_c:
                            total_chunks_count = int(r_c[0] or 0)
                    finally:
                        c_rag.close()
        except Exception as rag_err:
            logger.warning("[EXAM-SERVICE] Failed to fetch RAG stats: %s", rag_err)

        return {
            "totalTextbooks": total_textbooks,
            "totalApprovedQuestions": approved_count,
            "totalExamsPackaged": total_exams,
            "pendingReviewCount": pending_count,
            "bloomDistribution": {
                "nhanBiet": bloom_stats["distribution"]["nhanBiet"],
                "thongHieu": bloom_stats["distribution"]["thongHieu"],
                "vanDung": bloom_stats["distribution"]["vanDung"],
                "phanTich": bloom_stats["distribution"]["phanTich"],
            },
            "bloomSummary": bloom_stats["summary"],
            "pedagogicalRecommendation": bloom_stats["pedagogicalRecommendation"],
            "ragQuota": {
                "usedTokens": used_rag_tokens,
                "maxTokens": max_rag_tokens,
                "totalChunks": total_chunks_count
            },
            "recentActivities": recent_acts
        }
    except Exception as e:
        return {
            "totalTextbooks": 0,
            "totalApprovedQuestions": 0,
            "totalExamsPackaged": 0,
            "pendingReviewCount": 0,
            "bloomDistribution": {
                "nhanBiet": {"count": 0, "percentage": 0},
                "thongHieu": {"count": 0, "percentage": 0},
                "vanDung": {"count": 0, "percentage": 0},
                "phanTich": {"count": 0, "percentage": 0}
            },
            "recentActivities": []
        }


@app.get(
    "/activities",
    response_model=List[ActivityResponse],
    tags=["quanta_tool"],
    description="Lấy 20 hoạt động khảo thí/biên soạn đề gần đây nhất trên hệ thống.",
)
def list_activities(db: Session = Depends(get_db)):
    acts = db.query(SystemActivityDB).order_by(desc(SystemActivityDB.created_at)).limit(20).all()
    res = []
    for a in acts:
        res.append(ActivityResponse(
            id=a.id,
            action=a.title,
            detail=a.detail,
            time=a.created_at.strftime("%H:%M %d/%m") if a.created_at else "Hôm nay",
            icon=a.icon_name or "FileText",
            color=a.badge_color or "text-indigo-400 bg-indigo-500/10 border-indigo-500/20"
        ))
    return res


@app.get(
    "/subjects",
    response_model=List[SubjectResponse],
    tags=["quanta_tool"],
    description="Lấy danh mục môn học hỗ trợ quản lý ngân hàng câu hỏi và đề thi.",
)
def list_subjects(db: Session = Depends(get_db)):
    subjects = db.query(SubjectDB).all()
    return subjects
