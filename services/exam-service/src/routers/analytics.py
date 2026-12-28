# -*- coding: utf-8 -*-
"""Analytics, audit logs, activities, and subjects endpoints."""

from __future__ import annotations

import io
import json
import logging
import os
import random
import re
import sqlite3
import sys
import unicodedata
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from ..auth import _is_trusted_gateway, get_current_user, get_current_user_id, get_optional_user_id
from ..database import DATABASE_URL, get_db
from ..exam_bloom import BLOOM_LEVEL_STANDARDS, calculate_bloom_taxonomy_stats
from ..exam_formatters import (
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
from ..exporters.bundle_exporter import ExamBundleExporter
from ..exporters.pdf_exporter import PDFExamExporter
from ..exporters.qti_exporter import QTIExporter
from ..exporters.word_exporter import WordExamExporter
from ..models import (
    ActivityResponse,
    BatchApproveRequest,
    BloomLevelStat,
    BloomTaxonomyResponse,
    CreateExamRecordRequest,
    ExamAuditLogDB,
    ExamDB,
    ExamVariantDB,
    ExportBundleRequest,
    ExportDocxRequest,
    ExportOmrRequest,
    ExportPdfRequest,
    ExportQtiRequest,
    GenerateVariantsRequest,
    LearningOutcomeDB,
    OptionSchema,
    QuestionAuditLogDB,
    QuestionAuditLogResponse,
    QuestionCreateSchema,
    QuestionDB,
    QuestionReviewRequest,
    QuestionStatusUpdate,
    QuestionUpdateSchema,
    SCHEMA_NAME,
    SubjectDB,
    SubjectResponse,
    SystemActivityDB,
    UnifiedExportRequest,
    UserWorkspaceSyncDB,
    WorkspaceSyncRequest,
)
from ..shuffler import ExamShuffler

logger = logging.getLogger("exam-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]



@router.get(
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

@router.get(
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


@router.get(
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

@router.get(
    "/analytics/bloom",
    tags=["quanta_tool"],
    description="Thống kê phân bổ câu hỏi theo 4 mức nhận thức Bloom và khuyến nghị sư phạm.",
)
@router.get("/questions/statistics/bloom")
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


@router.get(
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


@router.get(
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


@router.get(
    "/subjects",
    response_model=List[SubjectResponse],
    tags=["quanta_tool"],
    description="Lấy danh mục môn học hỗ trợ quản lý ngân hàng câu hỏi và đề thi.",
)
def list_subjects(db: Session = Depends(get_db)):
    subjects = db.query(SubjectDB).all()
    return subjects
