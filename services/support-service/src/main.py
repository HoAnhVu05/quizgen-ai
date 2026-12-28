# -*- coding: utf-8 -*-
"""QuizGen AI - Support Service entrypoint (modularized)."""

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import Base, SessionLocal, engine, get_db
from .deps import (
    ATTACHMENTS_DIR,
    _decode_support_jwt,
    _is_ticket_owner_or_admin,
    _is_trusted_gateway_secret,
    calculate_sla_deadlines,
    generate_ticket_code,
    get_current_user_context,
    is_overdue,
)
from .models import (
    SupportAttachment,
    SupportFAQArticle,
    SupportFAQCategory,
    SupportFeedback,
    SupportTicket,
    SupportTicketMessage,
    utc_now,
)
from .routers import ai_admin as ai_admin_router
from .routers import attachments as attachments_router
from .routers import faq as faq_router
from .routers import tickets as tickets_router
from .routers import unlock as unlock_router
from .seed import seed_default_knowledge_base

# Đảm bảo bảng CSDL được tạo
Base.metadata.create_all(bind=engine)

# Nạp dữ liệu tri thức mẫu
try:
    with SessionLocal() as db_session:
        seed_default_knowledge_base(db_session)
except Exception as e:
    print(f"[SupportService] Seed error or already seeded: {e}")

app = FastAPI(
    title="QuizGen AI - Support Service",
    description="Microservice Quản trị Ticket Hỗ trợ, Trung tâm Tri thức FAQ, Trợ lý AI Hỗ trợ & Đo lường SLA",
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


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "support-service",
        "port": 8008,
        "version": "1.0.0",
        "capabilities": [
            "ticket-management",
            "sla-tracking",
            "faq-knowledge-base",
            "ai-auto-suggest",
            "csat-feedback",
            "support-analytics",
        ],
    }


app.include_router(unlock_router.router)
app.include_router(tickets_router.router)
app.include_router(attachments_router.router)
app.include_router(faq_router.router)
app.include_router(ai_admin_router.router)

# Backward-compatible re-exports & patchable globals
_AUTH_DB_PATH = unlock_router._AUTH_DB_PATH
_UNLOCK_RL_BUCKETS = unlock_router._UNLOCK_RL_BUCKETS
create_account_unlock_ticket = unlock_router.create_account_unlock_ticket
create_ticket = tickets_router.create_ticket
list_tickets = tickets_router.list_tickets
get_ticket_detail = tickets_router.get_ticket_detail
add_ticket_message = tickets_router.add_ticket_message
get_unread_count = tickets_router.get_unread_count
update_ticket_status = tickets_router.update_ticket_status
submit_ticket_feedback = tickets_router.submit_ticket_feedback
upload_ticket_attachments = attachments_router.upload_ticket_attachments
get_attachment_file = attachments_router.get_attachment_file
get_faq_categories = faq_router.get_faq_categories
list_faq_articles = faq_router.list_faq_articles
get_faq_article_detail = faq_router.get_faq_article_detail
vote_faq_article = faq_router.vote_faq_article
auto_suggest_solution = ai_admin_router.auto_suggest_solution
get_support_metrics = ai_admin_router.get_support_metrics
