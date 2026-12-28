# -*- coding: utf-8 -*-
"""Ticket CRUD, account unlock requests, messages, unread count, status & feedback."""

from __future__ import annotations

from typing import Dict, List, Optional
from urllib.parse import quote as _url_quote

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import calculate_sla_deadlines, generate_ticket_code, get_current_user_context, is_overdue
from ..models import SupportFeedback, SupportTicket, SupportTicketMessage, utc_now
from ..schemas import (
    FeedbackCreateRequest,
    FeedbackResponse,
    MessageResponse,
    TicketCreateRequest,
    TicketDetailResponse,
    TicketMessageCreateRequest,
    TicketResponse,
    TicketStatusUpdateRequest,
)

router = APIRouter()


@router.post(
    "/tickets",
    response_model=TicketResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["quanta_tool"],
    description="Tạo phiếu hỗ trợ kỹ thuật mới cho giảng viên kèm tính toán SLA tự động.",
)
def create_ticket(
    payload: TicketCreateRequest,
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context),
):
    now = utc_now()
    user_tier = payload.user_tier.upper() if payload.user_tier else user["tier"]
    first_due, res_due = calculate_sla_deadlines(user_tier, now)
    ticket = SupportTicket(
        ticket_code=generate_ticket_code(),
        user_id=user["user_id"],
        user_email=user["email"],
        user_role=user["role"],
        user_tier=user_tier,
        category=payload.category.upper(),
        priority=payload.priority.upper() if payload.priority else "MEDIUM",
        status="OPEN",
        subject=payload.subject,
        description=payload.description,
        error_context_json=payload.error_context_json,
        sla_first_response_due=first_due,
        sla_resolution_due=res_due,
        created_at=now,
        updated_at=now,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    db.add(SupportTicketMessage(
        ticket_id=ticket.id,
        sender_id=user["user_id"],
        sender_name=user["email"].split("@")[0],
        sender_role="USER",
        message_body=payload.description,
        is_internal_note=False,
        created_at=now,
    ))
    db.commit()
    return ticket


@router.get(
    "/tickets",
    response_model=List[TicketResponse],
    tags=["quanta_tool"],
    description="Lấy danh sách phiếu hỗ trợ của giảng viên theo trạng thái, chuyên mục, độ ưu tiên hoặc từ khóa.",
)
def list_tickets(
    status_filter: Optional[str] = Query(None, alias="status"),
    category: Optional[str] = None,
    priority: Optional[str] = None,
    search: Optional[str] = None,
    my_tickets_only: Optional[bool] = Query(None, description="Chỉ lấy ticket của chính tôi"),
    limit: Optional[int] = Query(None, ge=1, le=200, description="Giới hạn số phiếu trả về"),
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context),
):
    query = db.query(SupportTicket)
    is_admin = user["role"] in ["ADMIN", "SUPER_ADMIN"] or user["email"].lower() == "quizgen.ai.team@gmail.com"
    if not is_admin:
        query = query.filter(or_(
            SupportTicket.user_id == user["user_id"],
            SupportTicket.user_email == user["email"],
            SupportTicket.user_email == user["email"].lower(),
        ))
    elif my_tickets_only is True:
        query = query.filter(SupportTicket.user_id == user["user_id"])
    if status_filter:
        query = query.filter(SupportTicket.status == status_filter.upper())
    if category:
        query = query.filter(SupportTicket.category == category.upper())
    if priority:
        query = query.filter(SupportTicket.priority == priority.upper())
    if search:
        search_fmt = f"%{search.strip()}%"
        query = query.filter(or_(
            SupportTicket.subject.ilike(search_fmt),
            SupportTicket.ticket_code.ilike(search_fmt),
            SupportTicket.description.ilike(search_fmt),
        ))
    now = utc_now()
    ordered_q = query.order_by(desc(SupportTicket.created_at))
    limit_val = limit if (isinstance(limit, int) and not isinstance(limit, bool)) else None
    tickets = (ordered_q.limit(limit_val) if limit_val is not None else ordered_q).all()
    for t in tickets:
        t.title = t.subject
        t.user_plan_tier = t.user_tier
        if t.status not in ["RESOLVED", "CLOSED", "CANCELLED"]:
            try:
                first_breached = not t.first_responded_at and is_overdue(t.sla_first_response_due, now)
                res_breached = is_overdue(t.sla_resolution_due, now)
                if first_breached or res_breached:
                    t.is_sla_breached = True
            except Exception:
                pass
    try:
        db.commit()
    except Exception:
        db.rollback()
    return tickets


@router.get(
    "/unread-count",
    tags=["quanta_tool"],
    description="Đếm số lượng phiếu hỗ trợ có phản hồi mới hoặc đang chờ xử lý.",
)
def get_unread_count(
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context),
):
    is_admin = user["role"] in ["ADMIN", "SUPER_ADMIN"] or user["email"].lower() == "quizgen.ai.team@gmail.com"
    if is_admin:
        count = db.query(SupportTicket).filter(SupportTicket.status.in_(["OPEN", "IN_PROGRESS"])).count()
    else:
        rated_ticket_ids = [r[0] for r in db.query(SupportFeedback.ticket_id).all() if r and r[0]]
        owner_filter = or_(
            SupportTicket.user_id == user["user_id"],
            func.lower(SupportTicket.user_email) == user["email"].strip().lower(),
        )
        waiting_cnt = db.query(SupportTicket).filter(owner_filter, SupportTicket.status == "WAITING_USER").count()
        resolved_q = db.query(SupportTicket).filter(owner_filter, SupportTicket.status == "RESOLVED")
        if rated_ticket_ids:
            resolved_q = resolved_q.filter(~SupportTicket.id.in_(rated_ticket_ids))
        count = waiting_cnt + resolved_q.count()
    return {"unread_count": count}


@router.get(
    "/tickets/{ticket_id}",
    response_model=TicketDetailResponse,
    tags=["quanta_tool"],
    description="Xem chi tiết phiếu hỗ trợ cùng toàn bộ hội thoại và đánh giá.",
)
def get_ticket_detail(
    ticket_id: str,
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context),
):
    ticket = db.query(SupportTicket).filter(
        or_(SupportTicket.id == ticket_id, SupportTicket.ticket_code == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Không tìm thấy ticket yêu cầu.")
    is_admin = user["role"] in ["ADMIN", "SUPER_ADMIN"] or user["email"].lower() == "quizgen.ai.team@gmail.com"
    if not is_admin and ticket.user_id != user["user_id"] and ticket.user_email.lower() != user["email"].lower():
        raise HTTPException(status_code=403, detail="Bạn không có quyền xem ticket này.")
    visible_messages = [msg for msg in ticket.messages if not (msg.is_internal_note and not is_admin)]
    res = TicketDetailResponse.model_validate(ticket)
    parsed_messages = []
    for m in visible_messages:
        m_res = MessageResponse.model_validate(m)
        for att in m_res.attachments or []:
            att.file_url = f"/api/v1/support/attachments/{_url_quote(att.file_name, safe='')}"
        parsed_messages.append(m_res)
    res.messages = parsed_messages
    for att in res.attachments:
        att.file_url = f"/api/v1/support/attachments/{_url_quote(att.file_name, safe='')}"
    res.title = ticket.subject
    res.user_plan_tier = ticket.user_tier
    return res


@router.post(
    "/tickets/{ticket_id}/messages",
    response_model=MessageResponse,
    tags=["quanta_tool"],
    description="Gửi tin nhắn phản hồi mới vào phiếu hỗ trợ hiện tại.",
)
def add_ticket_message(
    ticket_id: str,
    payload: TicketMessageCreateRequest,
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context),
):
    ticket = db.query(SupportTicket).filter(
        or_(SupportTicket.id == ticket_id, SupportTicket.ticket_code == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket không tồn tại.")
    is_admin = user["role"] in ["ADMIN", "SUPER_ADMIN"] or user["email"].lower() == "quizgen.ai.team@gmail.com"
    if not is_admin and ticket.user_id != user["user_id"] and ticket.user_email.lower() != user["email"].lower():
        raise HTTPException(status_code=403, detail="Không có quyền gửi tin nhắn vào ticket này.")
    if ticket.status in ["CLOSED", "CANCELLED"]:
        raise HTTPException(status_code=400, detail="Ticket đã đóng, không thể gửi thêm tin nhắn.")
    now = utc_now()
    sender_role = "SUPPORT_STAFF" if is_admin else "USER"
    is_internal = bool(payload.is_internal_note) and is_admin
    body_text = (payload.message_body or payload.content or getattr(payload, "message", None) or "").strip()
    if not body_text:
        raise HTTPException(status_code=422, detail="Nội dung phản hồi không được để trống.")
    msg = SupportTicketMessage(
        ticket_id=ticket.id,
        sender_id=user["user_id"],
        sender_name=user["email"].split("@")[0],
        sender_role=sender_role,
        message_body=body_text,
        is_internal_note=is_internal,
        created_at=now,
    )
    db.add(msg)
    if is_admin and not is_internal:
        if not ticket.first_responded_at:
            ticket.first_responded_at = now
        if ticket.status in ("OPEN", "IN_PROGRESS", "WAITING_USER"):
            ticket.status = "WAITING_USER"
    elif not is_admin and ticket.status in ("WAITING_USER", "RESOLVED"):
        ticket.status = "IN_PROGRESS"
    ticket.updated_at = now
    db.commit()
    db.refresh(msg)
    msg.content = msg.message_body
    return msg


@router.patch(
    "/tickets/{ticket_id}/status",
    response_model=TicketResponse,
    tags=["quanta_tool"],
    description="Cập nhật trạng thái phiếu hỗ trợ (ví dụ đóng hoặc mở lại ticket).",
)
def update_ticket_status(
    ticket_id: str,
    payload: TicketStatusUpdateRequest,
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context),
):
    ticket = db.query(SupportTicket).filter(
        or_(SupportTicket.id == ticket_id, SupportTicket.ticket_code == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket không tồn tại.")
    is_admin = user["role"] in ["ADMIN", "SUPER_ADMIN"] or user["email"].lower() == "quizgen.ai.team@gmail.com"
    new_status = payload.status.upper()
    now = utc_now()
    if not is_admin:
        if ticket.user_id != user["user_id"] and ticket.user_email.lower() != user["email"].lower():
            raise HTTPException(status_code=403, detail="Không có quyền cập nhật ticket này.")
        if new_status not in ["CLOSED", "RESOLVED", "OPEN"]:
            raise HTTPException(status_code=400, detail="Bạn chỉ có thể xác nhận giải quyết hoặc đóng ticket.")
    ticket.status = new_status
    if payload.assigned_admin_id and is_admin:
        ticket.assigned_admin_id = payload.assigned_admin_id
    if new_status == "RESOLVED":
        ticket.resolved_at = now
    elif new_status == "CLOSED":
        ticket.closed_at = now
    ticket.updated_at = now
    if payload.note:
        db.add(SupportTicketMessage(
            ticket_id=ticket.id,
            sender_id="system",
            sender_name="Hệ thống",
            sender_role="SYSTEM_BOT",
            message_body=f"Trạng thái ticket đã được cập nhật thành {new_status}. Ghi chú: {payload.note}",
            is_internal_note=False,
            created_at=now,
        ))
    db.commit()
    db.refresh(ticket)
    return ticket


@router.post(
    "/tickets/{ticket_id}/feedback",
    response_model=FeedbackResponse,
    tags=["quanta_tool"],
    description="Gửi đánh giá CSAT (1-5 sao) sau khi xử lý phiếu hỗ trợ.",
)
def submit_ticket_feedback(
    ticket_id: str,
    payload: FeedbackCreateRequest,
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context),
):
    ticket = db.query(SupportTicket).filter(
        or_(SupportTicket.id == ticket_id, SupportTicket.ticket_code == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket không tồn tại.")
    if ticket.user_id != user["user_id"] and ticket.user_email.lower() != user["email"].lower():
        raise HTTPException(status_code=403, detail="Chỉ người tạo ticket mới có quyền đánh giá.")
    existing_fb = db.query(SupportFeedback).filter(SupportFeedback.ticket_id == ticket.id).first()
    if existing_fb:
        existing_fb.rating_stars = payload.rating_stars
        existing_fb.feedback_text = payload.feedback_text
        existing_fb.resolved_efficiently = payload.resolved_efficiently
        db.commit()
        db.refresh(existing_fb)
        return existing_fb
    fb = SupportFeedback(
        ticket_id=ticket.id,
        user_id=user["user_id"],
        rating_stars=payload.rating_stars,
        feedback_text=payload.feedback_text,
        resolved_efficiently=payload.resolved_efficiently,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return fb
