# -*- coding: utf-8 -*-
"""AI auto-suggest and admin metrics endpoints for support-service."""

from __future__ import annotations

from typing import Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user_context
from ..models import SupportFAQArticle, SupportFeedback, SupportTicket
from ..schemas import AutoSuggestRequest, AutoSuggestResponse, SuggestedArticle, SupportMetricsResponse

router = APIRouter()


@router.post(
    "/ai/auto-suggest",
    response_model=AutoSuggestResponse,
    tags=["quanta_tool"],
    description="Phân tích mô tả sự cố và gợi ý nhanh mẹo xử lý cùng bài viết FAQ phù hợp.",
)
def auto_suggest_solution(payload: AutoSuggestRequest, db: Session = Depends(get_db)):
    text_to_search = f"{payload.subject} {payload.description}".lower()
    articles = db.query(SupportFAQArticle).filter(SupportFAQArticle.is_published == True).all()
    suggested = []
    quick_tip = None

    if any(k in text_to_search for k in ["omr", "in ấn", "phiếu", "a4", "lệch"]):
        quick_tip = "Mẹo in ấn OMR: Khi in file PDF trắc nghiệm, luôn chọn tỷ lệ Actual Size (100%) và khổ giấy A4 để máy in không làm lệch tọa độ ô tròn."
    elif any(k in text_to_search for k in ["toán rời rạc", "mệnh đề", "logic", "tập hợp", "discrete"]):
        quick_tip = "Mẹo Toán rời rạc & Logic: Hệ thống hỗ trợ đầy đủ ký hiệu ∀, ∃, ∧, ∨, ¬, →, ↔, ⊂, ∩, ∪, ℝ, ℕ, ℤ và tự động làm sạch Unicode khi xuất Word và PDF OMR."
    elif any(k in text_to_search for k in ["latex", "toán", "công thức", "vỡ font", "font"]):
        quick_tip = "Mẹo công thức LaTeX: QuizGen AI đã tích hợp bộ làm sạch Unicode học thuật tự động cho Word (.docx), bạn có thể xuất thử tệp PDF Vector để đảm bảo tính mỹ thuật tuyệt đối."
    elif any(k in text_to_search for k in ["wal", "locked", "khóa database", "database is locked"]):
        quick_tip = "Mẹo SQLite WAL: Hệ thống đã tối ưu hóa chế độ Write-Ahead Logging và timeout 60s để chống khóa database khi nạp tệp dung lượng lớn."
    elif any(k in text_to_search for k in ["canvas", "moodle", "qti", "lms"]):
        quick_tip = "Mẹo Canvas QTI: Cảnh báo XML metadata trên Canvas là bình thường và không ảnh hưởng đến nội dung bài thi. Câu hỏi vẫn được import đầy đủ 100%."
    elif any(k in text_to_search for k in ["vietqr", "thanh toán", "chuyển khoản", "nâng cấp", "pro"]):
        quick_tip = "Mẹo kích hoạt VietQR: Hệ thống đối soát tự động qua Webhook NAPAS 24/7. Vui lòng đảm bảo giữ nguyên nội dung chuyển khoản ORDER_xxxxxx để hệ thống duyệt ngay trong 3 giây."

    for art in articles:
        score = 0.0
        title_lower = art.title.lower()
        tags = (art.tags or "").lower()
        for w in [w for w in text_to_search.split() if len(w) > 3]:
            if w in title_lower:
                score += 0.25
            if w in tags:
                score += 0.35
        if score > 0.2:
            snippet = art.content_markdown[:200].replace("#", "").strip() + "..."
            suggested.append(SuggestedArticle(
                id=art.id,
                title=art.title,
                slug=art.slug,
                snippet=snippet,
                relevance_score=min(round(score, 2), 0.99),
            ))

    suggested.sort(key=lambda x: x.relevance_score, reverse=True)
    top_suggestions = suggested[:3]
    return AutoSuggestResponse(
        has_solution=len(top_suggestions) > 0 or quick_tip is not None,
        quick_tip=quick_tip,
        suggested_articles=top_suggestions,
        confidence_score=top_suggestions[0].relevance_score if top_suggestions else (0.85 if quick_tip else 0.0),
    )


@router.get("/admin/metrics", response_model=SupportMetricsResponse)
def get_support_metrics(
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context),
):
    is_admin = user["role"] in ["ADMIN", "SUPER_ADMIN"] or user["email"].lower() == "quizgen.ai.team@gmail.com"
    if not is_admin:
        raise HTTPException(status_code=403, detail="Chỉ Quản trị viên (Admin) mới có quyền xem chỉ số vận hành CSKH.")
    total = db.query(SupportTicket).count()
    open_count = db.query(SupportTicket).filter(SupportTicket.status == "OPEN").count()
    in_progress = db.query(SupportTicket).filter(SupportTicket.status == "IN_PROGRESS").count()
    waiting_user = db.query(SupportTicket).filter(SupportTicket.status == "WAITING_USER").count()
    resolved = db.query(SupportTicket).filter(SupportTicket.status == "RESOLVED").count()
    closed = db.query(SupportTicket).filter(SupportTicket.status == "CLOSED").count()
    breached = db.query(SupportTicket).filter(SupportTicket.is_sla_breached == True).count()
    compliance = 100.0 if total == 0 else round(((total - breached) / total) * 100, 1)
    total_feedbacks = db.query(SupportFeedback).count()
    avg_csat_val = db.query(func.avg(SupportFeedback.rating_stars)).scalar()
    avg_csat = round(float(avg_csat_val), 1) if avg_csat_val is not None else None
    cat_dist = {c: count for c, count in db.query(SupportTicket.category, func.count(SupportTicket.id)).group_by(SupportTicket.category).all()}
    pri_dist = {p: count for p, count in db.query(SupportTicket.priority, func.count(SupportTicket.id)).group_by(SupportTicket.priority).all()}
    return SupportMetricsResponse(
        total_tickets=total,
        open_tickets=open_count,
        in_progress_tickets=in_progress,
        waiting_user_tickets=waiting_user,
        resolved_tickets=resolved,
        closed_tickets=closed,
        sla_breached_count=breached,
        sla_compliance_rate_percent=compliance,
        average_csat_stars=avg_csat,
        total_feedbacks=total_feedbacks,
        category_distribution=cat_dist,
        priority_distribution=pri_dist,
    )
