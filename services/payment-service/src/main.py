# -*- coding: utf-8 -*-
"""QuizGen AI - Payment & Subscription Service entrypoint (modularized)."""

import logging
import os
import sys
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .auth import _is_admin_actor, assert_owner_or_admin, require_actor, require_admin_actor
from .db_init import _init_db_impl
from .email_sender import send_payment_success_email
from .order_activation import _activate_subscription, _process_payment_webhook_sync
from .payment_helpers import (
    _DEFAULT_PLAN_TOKEN_LIMITS,
    _count_actual_user_documents,
    _default_upload_limits_for_plan,
    _enrich_plan_upload_fields,
    _resolve_plan_token_limit,
    _validate_and_compute_voucher,
    check_auto_detect_bank_transfer,
)
from .routers import admin as admin_router
from .routers import orders as orders_router
from .routers import plans as plans_router
from .routers import subscription as subscription_router
from .routers import webhooks as webhooks_router
from .schemas import (
    OrderCreateRequest,
    PlanCreateRequest,
    PlanUpdateRequest,
    RejectOrderRequest,
    VoucherValidateRequest,
)

logger = logging.getLogger("payment-service")


def _utc_now_naive() -> datetime:
    """Mốc thời gian UTC chuẩn hóa (naive) dùng thống nhất toàn payment-service."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


sys.stdout.reconfigure(encoding="utf-8", errors="replace")

app = FastAPI(
    title="QuizGen AI - Payment & Subscription Service",
    description="Microservice Quản lý Gói cước, Sinh mã VietQR, Đối soát thanh toán & Tự động gửi Email Hóa đơn",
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

FRONTEND_URL = os.getenv("FRONTEND_URL", "https://quizgenai.hoanhvu.id.vn").rstrip("/")


def _parse_dt_naive(val: Any) -> Optional[datetime]:
    if not val:
        return None
    if isinstance(val, datetime):
        return val.replace(tzinfo=None)
    s = str(val).strip()
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except Exception:
        try:
            return datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S")
        except Exception:
            return None


BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)
PAYMENT_DB_PATH = os.path.join(DATA_DIR, "payment.db")

AUTH_SERVICE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "auth-service", "data"))
AUTH_DB_PATH = os.path.join(AUTH_SERVICE_DIR, "auth.db")
DOCUMENT_SERVICE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "document-service", "data"))
DOCUMENT_DB_PATH = os.path.join(DOCUMENT_SERVICE_DIR, "documents.db")

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
from shared.db_compat import open_db_connection, resolve_canonical_account_ids  # noqa: E402
from .database import DATABASE_URL  # noqa: E402


def get_db_connection():
    return open_db_connection(
        PAYMENT_DB_PATH,
        search_path="payments,auth,admin,public",
        database_url=DATABASE_URL,
        timeout=5.0,
    )


def init_db():
    return _init_db_impl(sys.modules[__name__])


init_db()

# ─── BANK & PAYOS GATEWAY CONFIGURATION ─────────────────────────────────────
BANK_ID = os.getenv("VIETQR_BANK_ID", "970422")
BANK_NAME = os.getenv("VIETQR_BANK_NAME", "MB Bank (Ngân hàng Quân Đội)")
BANK_ACCOUNT_NO = os.getenv("VIETQR_ACCOUNT_NO", "06020501360812")
BANK_ACCOUNT_NAME = os.getenv("VIETQR_ACCOUNT_NAME", "HO ANH VU")
SEPAY_API_TOKEN = os.getenv("SEPAY_API_TOKEN", "")

PAYOS_CLIENT_ID = os.getenv("PAYOS_CLIENT_ID", "").strip()
PAYOS_API_KEY = os.getenv("PAYOS_API_KEY", "").strip()
PAYOS_CHECKSUM_KEY = os.getenv("PAYOS_CHECKSUM_KEY", "").strip()

payos_client = None
if PAYOS_CLIENT_ID and PAYOS_API_KEY and PAYOS_CHECKSUM_KEY:
    try:
        from payos import PayOS
        payos_client = PayOS(
            client_id=PAYOS_CLIENT_ID,
            api_key=PAYOS_API_KEY,
            checksum_key=PAYOS_CHECKSUM_KEY,
        )
        print("[PAYMENT-SERVICE] PayOS Gateway ready with MB Bank VietQR PRO (HO ANH VU - 06020501360812)!")
    except Exception as err:
        print(f"[PAYMENT-SERVICE] Warning: Không thể khởi tạo PayOS: {err}")


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "payment-service",
        "port": 8007,
        "databaseConnected": True,
        "timestamp": _utc_now_naive().isoformat(),
    }


app.include_router(plans_router.router)
app.include_router(subscription_router.router)
app.include_router(orders_router.router)
app.include_router(webhooks_router.router)
app.include_router(admin_router.router)

# Backward-compatible re-exports
get_plans = plans_router.get_plans
create_plan = plans_router.create_plan
delete_plan = plans_router.delete_plan
update_plan = plans_router.update_plan
validate_voucher_endpoint = plans_router.validate_voucher_endpoint
get_my_subscription = subscription_router.get_my_subscription
create_order = orders_router.create_order
get_order_history = orders_router.get_order_history
get_order_status = orders_router.get_order_status
trigger_auto_detect = orders_router.trigger_auto_detect
confirm_order = orders_router.confirm_order
payment_webhook = webhooks_router.payment_webhook
get_payment_admin_overview = admin_router.get_payment_admin_overview
admin_approve_order = admin_router.admin_approve_order
admin_reject_order = admin_router.admin_reject_order
get_revenue_breakdown = admin_router.get_revenue_breakdown
