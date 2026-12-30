# -*- coding: utf-8 -*-
"""Analytics, audit logs, activities, and subjects endpoints."""

from __future__ import annotations

import logging
import os
import sys
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import DATABASE_URL, get_db
from ..exam_bloom import calculate_bloom_taxonomy_stats
from ..exam_formatters import (
    _assert_exam_staff_access,
    _resolve_exam_owner_aliases,
    format_audit_log_response,
)
from ..models import (
    ActivityResponse,
    ExamDB,
    QuestionAuditLogDB,
    QuestionDB,
    SubjectDB,
    SubjectResponse,
    SystemActivityDB,
)

logger = logging.getLogger("exam-service")
router = APIRouter()


@router.get(
    "/exams/analytics",
    tags=["quanta_tool"],
    description="Xem thống kê tổng số câu hỏi, trạng thái duyệt, phân bố Bloom và số đề đã lưu.",
)
def get_analytics(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = _assert_exam_staff_access(current_user, "xem thống kê đề thi")
    q_base = db.query(QuestionDB)
    e_base = db.query(ExamDB)
    if role == "lecturer":
        aliases = _resolve_exam_owner_aliases(current_user)
        q_base = q_base.filter(QuestionDB.created_by.in_(aliases))
        e_base = e_base.filter(ExamDB.user_id.in_(aliases))

    total_q = q_base.count()
    approved_q = q_base.filter(QuestionDB.status == "approved").count()
    pending_q = q_base.filter(QuestionDB.status == "pending").count()
    rejected_q = q_base.filter(QuestionDB.status == "rejected").count()

    bloom_q = db.query(QuestionDB.bloom_level, func.count(QuestionDB.id))
    if role == "lecturer":
        bloom_q = bloom_q.filter(QuestionDB.created_by.in_(aliases))
    bloom_rows = bloom_q.group_by(QuestionDB.bloom_level).all()

    bloom_dist = {level: count for level, count in bloom_rows}
    total_exams = e_base.count()

    return {
        "totalQuestions": total_q,
        "approvedQuestions": approved_q,
        "pendingQuestions": pending_q,
        "rejectedQuestions": rejected_q,
        "bloomDistribution": {
            "nhanBiet": bloom_dist.get("Nhận biết", 0),
            "thongHieu": bloom_dist.get("Thông hiểu", 0),
            "vanDung": bloom_dist.get("Vận dụng", 0),
            "phanTich": bloom_dist.get("Phân tích", 0),
        },
        "totalExamsPackaged": total_exams,
    }


@router.get(
    "/questions/{question_id}/audit-logs",
    tags=["quanta_tool"],
    description="Lấy lịch sử chỉnh sửa và vết khảo thí của một câu hỏi.",
)
def get_question_audit_logs(
    question_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """[SCRUM-58] Lấy toàn bộ lịch sử chỉnh sửa và vết khảo thí của một câu hỏi cụ thể"""
    role = _assert_exam_staff_access(current_user, "xem lịch sử câu hỏi")
    q = db.query(QuestionDB).filter(QuestionDB.id == question_id).first()
    if not q:
        raise HTTPException(status_code=404, detail="Không tìm thấy câu hỏi.")
    if role == "lecturer" and q.created_by:
        lower_aliases = {a.lower() for a in _resolve_exam_owner_aliases(current_user)}
        if str(q.created_by).strip().lower() not in lower_aliases:
            raise HTTPException(status_code=403, detail="Bạn không có quyền xem vết khảo thí câu hỏi của giảng viên khác.")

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
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """[SCRUM-58] Truy vấn danh sách vết khảo thí có phân trang và bộ lọc theo quyền sở hữu"""
    role = _assert_exam_staff_access(current_user, "xem danh sách vết khảo thí")
    safe_limit = max(1, min(int(limit), 200))
    safe_offset = max(0, int(offset))
    query = db.query(QuestionAuditLogDB)
    if role == "lecturer":
        aliases = _resolve_exam_owner_aliases(current_user)
        own_qids = db.query(QuestionDB.id).filter(QuestionDB.created_by.in_(aliases))
        query = query.filter(QuestionAuditLogDB.question_id.in_(own_qids))
    elif lecturer_id:
        query = query.filter(QuestionAuditLogDB.lecturer_id == lecturer_id)
    if question_id:
        query = query.filter(QuestionAuditLogDB.question_id == question_id)
    if action:
        query = query.filter(QuestionAuditLogDB.action == action)

    total = query.count()
    logs = query.order_by(QuestionAuditLogDB.performed_at.desc()).offset(safe_offset).limit(safe_limit).all()
    return {
        "total": total,
        "limit": safe_limit,
        "offset": safe_offset,
        "items": [format_audit_log_response(l) for l in logs],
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
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """[SCRUM-58] Thống kê phân bổ tỷ lệ nhận thức Bloom theo phạm vi quyền truy cập."""
    role = _assert_exam_staff_access(current_user, "xem thống kê Bloom")
    owner_aliases = _resolve_exam_owner_aliases(current_user) if role == "lecturer" else None
    return calculate_bloom_taxonomy_stats(
        db=db,
        status=status,
        document_id=document_id,
        chapter=chapter,
        owner_aliases=owner_aliases,
    )


@router.get(
    "/analytics/dashboard",
    tags=["quanta_tool"],
    description="Lấy số liệu tổng quan bảng điều khiển giảng viên (giáo trình, câu hỏi, đề thi, Bloom, RAG quota).",
)
def get_dashboard_analytics(
    request: Request,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Trả về số liệu thống kê cho DashboardScreen đồng bộ với Bloom Statistics và phạm vi người dùng."""
    role = _assert_exam_staff_access(current_user, "xem thống kê bảng điều khiển")
    owner_aliases = _resolve_exam_owner_aliases(current_user) if role == "lecturer" else None
    try:
        q_base = db.query(QuestionDB)
        e_base = db.query(ExamDB)
        a_base = db.query(SystemActivityDB)
        if owner_aliases:
            q_base = q_base.filter(QuestionDB.created_by.in_(owner_aliases))
            e_base = e_base.filter(ExamDB.user_id.in_(owner_aliases))
            a_base = a_base.filter(SystemActivityDB.user_id.in_(owner_aliases))

        approved_count = q_base.filter(QuestionDB.status == "approved").count()
        pending_count = q_base.filter(QuestionDB.status == "pending").count()
        total_exams = e_base.count()
        bloom_stats = calculate_bloom_taxonomy_stats(db=db, status="approved", owner_aliases=owner_aliases)

        activities = a_base.order_by(desc(SystemActivityDB.created_at)).limit(5).all()
        recent_acts = [
            {
                "id": a.id,
                "action": a.title,
                "detail": a.detail,
                "time": a.created_at.strftime("%H:%M - %d/%m") if a.created_at else "Hôm nay",
                "icon": a.icon_name or "FileText",
                "color": a.badge_color or "text-indigo-400 bg-indigo-500/10 border-indigo-500/20",
            }
            for a in activities
        ]

        total_textbooks = 0
        try:
            doc_service_url = os.getenv("DOCUMENT_SERVICE_URL", "http://127.0.0.1:8002")
            if "document-service" in doc_service_url and not os.path.exists("/.dockerenv"):
                doc_service_url = "http://127.0.0.1:8002"
            fwd_headers = {
                hdr: val
                for hdr in ("authorization", "x-user-id", "x-user-email", "x-user-role", "x-internal-gateway-secret")
                if (val := request.headers.get(hdr))
            }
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
            repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
            if repo_root not in sys.path:
                sys.path.insert(0, repo_root)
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
                "totalChunks": total_chunks_count,
            },
            "recentActivities": recent_acts,
        }
    except Exception:
        logger.exception("[EXAM-SERVICE] Dashboard analytics error")
        return {
            "totalTextbooks": 0,
            "totalApprovedQuestions": 0,
            "totalExamsPackaged": 0,
            "pendingReviewCount": 0,
            "bloomDistribution": {
                "nhanBiet": {"count": 0, "percentage": 0},
                "thongHieu": {"count": 0, "percentage": 0},
                "vanDung": {"count": 0, "percentage": 0},
                "phanTich": {"count": 0, "percentage": 0},
            },
            "recentActivities": [],
        }


@router.get(
    "/activities",
    response_model=List[ActivityResponse],
    tags=["quanta_tool"],
    description="Lấy 20 hoạt động khảo thí/biên soạn đề gần đây nhất trên hệ thống.",
)
def list_activities(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    role = _assert_exam_staff_access(current_user, "xem nhật ký hoạt động khảo thí")
    q = db.query(SystemActivityDB)
    if role == "lecturer":
        q = q.filter(SystemActivityDB.user_id.in_(_resolve_exam_owner_aliases(current_user)))
    acts = q.order_by(desc(SystemActivityDB.created_at)).limit(20).all()
    return [
        ActivityResponse(
            id=a.id,
            action=a.title,
            detail=a.detail,
            time=a.created_at.strftime("%H:%M %d/%m") if a.created_at else "Hôm nay",
            icon=a.icon_name or "FileText",
            color=a.badge_color or "text-indigo-400 bg-indigo-500/10 border-indigo-500/20",
        )
        for a in acts
    ]


@router.get(
    "/subjects",
    response_model=List[SubjectResponse],
    tags=["quanta_tool"],
    description="Lấy danh mục môn học hỗ trợ quản lý ngân hàng câu hỏi và đề thi.",
)
def list_subjects(db: Session = Depends(get_db)):
    return db.query(SubjectDB).all()
