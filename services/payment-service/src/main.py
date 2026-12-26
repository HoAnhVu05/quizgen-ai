import os
import re
import sys
import hmac
import time
import uuid
import asyncio
import random
import secrets
import sqlite3
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any
from fastapi import FastAPI, HTTPException, Query, Request, status, BackgroundTasks, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .email_sender import send_payment_success_email
from .auth import require_actor, require_admin_actor, assert_owner_or_admin, _is_admin_actor

logger = logging.getLogger("payment-service")


def _utc_now_naive() -> datetime:
    """Mốc thời gian UTC chuẩn hóa (naive) dùng thống nhất toàn payment-service."""
    return datetime.now(timezone.utc).replace(tzinfo=None)

# Ensure UTF-8 output on Windows
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

app = FastAPI(
    title="QuizGen AI - Payment & Subscription Service",
    description="Microservice Quản lý Gói cước, Sinh mã VietQR, Đối soát thanh toán & Tự động gửi Email Hóa đơn",
    version="1.0.0"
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
    """Chuyển đổi an toàn giá trị datetime (PostgreSQL aware/naive) hoặc ISO string sang naive UTC/local."""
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


# ─── CSDL PATHS & INITIALIZATION ─────────────────────────────────────────────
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
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Bảng danh mục gói cước
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS plans (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        code TEXT UNIQUE NOT NULL,
        price_vnd INTEGER NOT NULL DEFAULT 0,
        duration_days INTEGER NOT NULL DEFAULT 0,
        max_documents INTEGER NOT NULL DEFAULT 3,
        max_questions_month INTEGER NOT NULL DEFAULT 50,
        max_exams_month INTEGER NOT NULL DEFAULT 2,
        token_limit INTEGER NOT NULL DEFAULT 200000,
        allow_qti_export BOOLEAN DEFAULT 0,
        allow_full_bloom BOOLEAN DEFAULT 0,
        features_json TEXT,
        is_popular BOOLEAN DEFAULT 0,
        is_active BOOLEAN DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # Migration an toàn cho DB hiện có: bổ sung cột token_limit & hạn mức upload động theo từng gói
    cursor.execute("PRAGMA table_info(plans)")
    existing_plan_cols = {row[1] for row in cursor.fetchall()}
    added_token_col = False
    if "token_limit" not in existing_plan_cols:
        cursor.execute("ALTER TABLE plans ADD COLUMN token_limit INTEGER NOT NULL DEFAULT 200000")
        added_token_col = True
    for col_name, col_type in (
        ("max_upload_mb", "INTEGER"),
        ("upload_burst_2m", "INTEGER"),
        ("upload_hourly", "INTEGER"),
    ):
        if col_name not in existing_plan_cols:
            try:
                cursor.execute(f"ALTER TABLE plans ADD COLUMN {col_name} {col_type}")
            except Exception:
                pass

    # 2. Bảng gói đăng ký của người dùng
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS subscriptions (
        id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        plan_id TEXT NOT NULL,
        plan_code TEXT NOT NULL,
        status TEXT NOT NULL, -- 'active', 'expired', 'cancelled'
        starts_at TIMESTAMP NOT NULL,
        expires_at TIMESTAMP,
        auto_renew BOOLEAN DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 3. Bảng đơn hàng giao dịch
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS orders (
        id TEXT PRIMARY KEY,
        order_code TEXT UNIQUE NOT NULL,
        user_id TEXT NOT NULL,
        user_email TEXT NOT NULL,
        user_name TEXT NOT NULL,
        plan_id TEXT NOT NULL,
        plan_code TEXT NOT NULL,
        plan_name TEXT NOT NULL,
        amount_vnd INTEGER NOT NULL,
        payment_method TEXT NOT NULL,
        status TEXT NOT NULL, -- 'PENDING', 'COMPLETED', 'FAILED', 'EXPIRED'
        qr_url TEXT,
        transfer_content TEXT NOT NULL,
        bank_name TEXT NOT NULL,
        bank_account TEXT NOT NULL,
        bank_account_name TEXT NOT NULL,
        paid_at TIMESTAMP,
        bank_reference TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        expires_at TIMESTAMP NOT NULL,
        payos_order_code INTEGER
    );
    """)

    cursor.execute("PRAGMA table_info(orders)")
    existing_order_cols = {row[1] for row in cursor.fetchall()}
    if "payos_order_code" not in existing_order_cols:
        cursor.execute("ALTER TABLE orders ADD COLUMN payos_order_code INTEGER")
    if "cancel_reason" not in existing_order_cols:
        cursor.execute("ALTER TABLE orders ADD COLUMN cancel_reason TEXT")
    if "voucher_code" not in existing_order_cols:
        cursor.execute("ALTER TABLE orders ADD COLUMN voucher_code TEXT")
    if "discount_percent" not in existing_order_cols:
        cursor.execute("ALTER TABLE orders ADD COLUMN discount_percent INTEGER DEFAULT 0")
    if "original_amount_vnd" not in existing_order_cols:
        cursor.execute("ALTER TABLE orders ADD COLUMN original_amount_vnd INTEGER")

    cursor.execute("""
    CREATE TABLE IF NOT EXISTS vouchers (
        id TEXT PRIMARY KEY,
        code TEXT UNIQUE NOT NULL,
        discount_percent INTEGER NOT NULL,
        max_uses INTEGER DEFAULT 50,
        used_count INTEGER DEFAULT 0,
        expires_at TEXT,
        is_active INTEGER DEFAULT 1,
        description TEXT,
        created_at TEXT
    );
    """)

    # 4. Bảng hạn mức sử dụng người dùng
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS user_quotas (
        user_id TEXT PRIMARY KEY,
        plan_code TEXT NOT NULL DEFAULT 'FREE',
        documents_used INTEGER DEFAULT 0,
        questions_used_month INTEGER DEFAULT 0,
        exams_used_month INTEGER DEFAULT 0,
        quota_reset_date DATE NOT NULL,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 5. [SCRUM-99] Bảng nhật ký khóa Idempotency cho Webhook thanh toán
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS webhook_idempotency_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        idempotency_key TEXT UNIQUE NOT NULL,
        order_code TEXT,
        source TEXT,
        status TEXT,
        response_payload TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # Seed Default Plans nếu chưa có
    cursor.execute("SELECT COUNT(*) FROM plans")
    if cursor.fetchone()[0] == 0:
        default_plans = [
            (
                "plan_free", "Gói Trải Nghiệm", "FREE", 0, 0,
                3, 50, 2, 200000, False, False,
                json.dumps([
                    "Tối đa 3 giáo trình lưu trữ (≤ 15MB/file)",
                    "Sinh 50 câu hỏi AI/tháng (Mức Bloom 1 & 2)",
                    "Xuất 2 đề thi Word/PDF mỗi tháng",
                    "Hỗ trợ đảo tối đa 2 mã đề thi hoán vị"
                ], ensure_ascii=False),
                False, True
            ),
            (
                "plan_pro_monthly", "Gói PRO Giảng Viên (Tháng)", "PRO_MONTH", 2000, 30,
                999999, 1000, 999999, 2000000, True, True,
                json.dumps([
                    "Không giới hạn số lượng giáo trình tải lên (≤ 50MB/file)",
                    "Sinh 1.000 câu hỏi trắc nghiệm AI mỗi tháng",
                    "Đầy đủ 4 cấp độ tư duy Bloom (Nhận biết → Phân tích)",
                    "Xuất bản chuẩn LMS Canvas / Moodle (QTI 2.1 & XML)",
                    "Đảo tối đa 8 mã đề và in ấn trực tiếp tờ đề A4",
                    "Ưu tiên xử lý và hỗ trợ kỹ thuật 24/7"
                ], ensure_ascii=False),
                True, True
            ),
            (
                "plan_pro_yearly", "Gói PRO Giảng Viên (1 Năm)", "PRO_YEAR", 5000, 365,
                999999, 1000, 999999, 3000000, True, True,
                json.dumps([
                    "Toàn bộ quyền lợi của Gói PRO Giảng Viên",
                    "Tiết kiệm chi phí ưu đãi chỉ 5.000đ trọn gói cả năm",
                    "Thời hạn sử dụng trọn vẹn 365 ngày",
                    "Tặng kèm bộ mẫu thể thức đề thi chuẩn các trường Đại học"
                ], ensure_ascii=False),
                False, True
            ),
            (
                "plan_enterprise", "Gói Khoa & Bộ Môn", "ENTERPRISE", 4990000, 365,
                999999, 999999, 999999, 15000000, True, True,
                json.dumps([
                    "Dành cho Trưởng bộ môn & Ban Chủ nhiệm Khoa",
                    "Chia sẻ ngân hàng câu hỏi dùng chung cho toàn Bộ môn",
                    "Không giới hạn giáo trình, câu hỏi và lượt xuất đề thi",
                    "Phân tích ma trận độ phủ đề thi khảo thí cấp trường",
                    "Hợp đồng, hóa đơn đỏ VAT và đào tạo chuyển giao trực tiếp"
                ], ensure_ascii=False),
                False, True
            )
        ]
        cursor.executemany("""
        INSERT INTO plans (id, name, code, price_vnd, duration_days, max_documents, max_questions_month, max_exams_month, token_limit, allow_qti_export, allow_full_bloom, features_json, is_popular, is_active)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, default_plans)

    # Đảm bảo giá cước được cập nhật chuẩn xác: 1 tháng = 2.000đ, 1 năm = 5.000đ
    cursor.execute("UPDATE plans SET price_vnd = 2000 WHERE code = 'PRO_MONTH'")
    cursor.execute("UPDATE plans SET price_vnd = 5000 WHERE code = 'PRO_YEAR'")

    # Đồng bộ định mức token mặc định cho các gói chuẩn nếu mới migrate cột token_limit, đang <= 0 hoặc kẹt ở mặc định cũ 50000
    default_tokens = {"FREE": 200000, "PRO_MONTH": 2000000, "PRO_YEAR": 3000000, "ENTERPRISE": 15000000}
    has_explicit_admin_limits = False
    admin_db_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "admin-service", "data", "admin.db"))
    try:
        adm_c = open_db_connection(admin_db_path, search_path="admin,public", database_url=DATABASE_URL, readonly=True, timeout=2.0)
        if adm_c:
            adm_row = adm_c.execute("SELECT value FROM admin_configs WHERE key = 'tier_token_limits'").fetchone()
            adm_c.close()
            if adm_row and adm_row[0]:
                parsed_adm = json.loads(adm_row[0])
                if isinstance(parsed_adm, dict):
                    has_explicit_admin_limits = True
                    for k, v in parsed_adm.items():
                        if isinstance(v, (int, float)) and v >= 0:
                            default_tokens[str(k).upper()] = int(v)
    except Exception:
        pass
    if added_token_col:
        for pcode, tok in default_tokens.items():
            cursor.execute("UPDATE plans SET token_limit = ? WHERE UPPER(code) = ?", (tok, pcode))
    else:
        for pcode, tok in default_tokens.items():
            if not has_explicit_admin_limits:
                cursor.execute(
                    "UPDATE plans SET token_limit = ? WHERE UPPER(code) = ? AND (token_limit IS NULL OR token_limit <= 0 OR token_limit = 50000)",
                    (tok, pcode),
                )
            else:
                cursor.execute(
                    "UPDATE plans SET token_limit = ? WHERE UPPER(code) = ? AND (token_limit IS NULL OR token_limit <= 0)",
                    (tok, pcode),
                )

    conn.commit()
    conn.close()
    print("[PAYMENT-SERVICE] Database initialized successfully (TPBank VietQR ready).")

init_db()

# ─── PYDANTIC SCHEMAS ────────────────────────────────────────────────────────
class OrderCreateRequest(BaseModel):
    plan_id: str
    user_id: str
    user_email: str
    user_name: str
    payment_method: Optional[str] = "VIETQR"
    voucher_code: Optional[str] = None


class VoucherValidateRequest(BaseModel):
    code: str
    plan_id: Optional[str] = None

class RejectOrderRequest(BaseModel):
    reason: Optional[str] = "Admin từ chối / Hủy đơn hàng"

class PlanCreateRequest(BaseModel):
    code: str
    name: str
    price_vnd: int = 0
    duration_days: int = 30
    max_documents: int = 10
    max_questions_month: int = 500
    max_exams_month: int = 50
    token_limit: int = 200000
    max_upload_mb: Optional[int] = None
    upload_burst_2m: Optional[int] = None
    upload_hourly: Optional[int] = None
    allow_qti_export: bool = True
    allow_full_bloom: bool = True
    features: Optional[List[str]] = None
    is_popular: bool = False
    is_active: bool = True

class PlanUpdateRequest(BaseModel):
    name: Optional[str] = None
    price_vnd: Optional[int] = None
    duration_days: Optional[int] = None
    max_documents: Optional[int] = None
    max_questions_month: Optional[int] = None
    max_exams_month: Optional[int] = None
    token_limit: Optional[int] = None
    max_upload_mb: Optional[int] = None
    upload_burst_2m: Optional[int] = None
    upload_hourly: Optional[int] = None
    allow_qti_export: Optional[bool] = None
    allow_full_bloom: Optional[bool] = None
    features: Optional[List[str]] = None
    is_popular: Optional[bool] = None
    is_active: Optional[bool] = None


def _default_upload_limits_for_plan(code: str, price_vnd: int = 0) -> tuple[int, int, int]:
    """Hạn mức upload mặc định khi gói động mới tạo chưa thiết lập riêng (không giáng gói trả phí về FREE)."""
    c = (code or "FREE").strip().upper()
    if c == "FREE":
        return (15, 2, 8)
    if c == "ENTERPRISE" or int(price_vnd or 0) >= 500000:
        return (80, 5, 30)
    return (50, 3, 15)


def _enrich_plan_upload_fields(p: Dict[str, Any]) -> Dict[str, Any]:
    def_mb, def_burst, def_hourly = _default_upload_limits_for_plan(
        str(p.get("code") or "FREE"),
        int(p.get("price_vnd") or 0),
    )
    mb = p.get("max_upload_mb")
    b2 = p.get("upload_burst_2m")
    hr = p.get("upload_hourly")
    p["max_upload_mb"] = max(1, min(100, int(mb))) if mb is not None and int(mb) > 0 else def_mb
    p["upload_burst_2m"] = max(1, min(50, int(b2))) if b2 is not None and int(b2) > 0 else def_burst
    p["upload_hourly"] = max(1, min(500, int(hr))) if hr is not None and int(hr) > 0 else def_hourly
    return p

# ─── BANK & PAYOS GATEWAY CONFIGURATION ─────────────────────────────────────
BANK_ID = os.getenv("VIETQR_BANK_ID", "970422") # MB Bank VietQR PRO
BANK_NAME = os.getenv("VIETQR_BANK_NAME", "MB Bank (Ngân hàng Quân Đội)")
BANK_ACCOUNT_NO = os.getenv("VIETQR_ACCOUNT_NO", "06020501360812")
BANK_ACCOUNT_NAME = os.getenv("VIETQR_ACCOUNT_NAME", "HO ANH VU")
SEPAY_API_TOKEN = os.getenv("SEPAY_API_TOKEN", "")

# PayOS Open Banking Integration (ONLY read from environment — never hardcode secrets)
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
            checksum_key=PAYOS_CHECKSUM_KEY
        )
        print("[PAYMENT-SERVICE] PayOS Gateway ready with MB Bank VietQR PRO (HO ANH VU - 06020501360812)!")
    except Exception as err:
        print(f"[PAYMENT-SERVICE] Warning: Không thể khởi tạo PayOS: {err}")

# ─── API ENDPOINTS ───────────────────────────────────────────────────────────

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "payment-service",
        "port": 8007,
        "databaseConnected": True,
        "timestamp": _utc_now_naive().isoformat()
    }

@app.get(
    "/plans",
    tags=["quanta_tool"],
    description="Lấy danh sách các gói nâng cấp tài khoản và hạn mức tài nguyên đang mở bán.",
)
def get_plans(include_all: bool = False):
    """Lấy danh mục toàn bộ các gói cước đang mở bán (hoặc tất cả nếu include_all=True)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    if include_all:
        cursor.execute("SELECT * FROM plans ORDER BY price_vnd ASC")
    else:
        cursor.execute("SELECT * FROM plans WHERE is_active = TRUE ORDER BY price_vnd ASC")
    rows = cursor.fetchall()
    conn.close()
    
    plans = []
    for r in rows:
        p = dict(r)
        p["features"] = json.loads(p["features_json"]) if p.get("features_json") else []
        _enrich_plan_upload_fields(p)
        plans.append(p)
    return {"plans": plans}

@app.post("/plans")
def create_plan(payload: PlanCreateRequest, _admin: Dict[str, str] = Depends(require_admin_actor)):
    """Tạo gói cước mới trong danh mục bảng giá (Dành cho Admin)."""
    clean_code = re.sub(r"[^A-Z0-9_]", "_", (payload.code or "").strip().upper()).strip("_")
    clean_name = (payload.name or "").strip()
    if not clean_code or len(clean_code) < 2:
        raise HTTPException(status_code=400, detail="Mã gói không hợp lệ (tối thiểu 2 ký tự chữ/số).")
    if not clean_name:
        raise HTTPException(status_code=400, detail="Tên hiển thị gói cước không được để trống.")
    if payload.price_vnd < 0 or payload.duration_days < 0:
        raise HTTPException(status_code=400, detail="Đơn giá và chu kỳ ngày phải lớn hơn hoặc bằng 0.")

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM plans WHERE UPPER(code) = ?", (clean_code,))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=400, detail=f"Mã gói '{clean_code}' đã tồn tại trong hệ thống.")

    plan_id = f"plan_{clean_code.lower()}_{uuid.uuid4().hex[:6]}"
    features_list = [f.strip() for f in (payload.features or []) if f and f.strip()]
    tok_limit = max(0, int(payload.token_limit if payload.token_limit is not None else 200000))
    def_mb, def_burst, def_hourly = _default_upload_limits_for_plan(clean_code, int(payload.price_vnd or 0))
    eff_mb = max(1, min(100, int(payload.max_upload_mb))) if payload.max_upload_mb is not None else def_mb
    eff_burst = max(1, min(50, int(payload.upload_burst_2m))) if payload.upload_burst_2m is not None else def_burst
    eff_hourly = max(1, min(500, int(payload.upload_hourly))) if payload.upload_hourly is not None else def_hourly
    cursor.execute(
        """
        INSERT INTO plans (
            id, name, code, price_vnd, duration_days,
            max_documents, max_questions_month, max_exams_month, token_limit,
            max_upload_mb, upload_burst_2m, upload_hourly,
            allow_qti_export, allow_full_bloom, features_json,
            is_popular, is_active
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            plan_id,
            clean_name,
            clean_code,
            int(payload.price_vnd),
            int(payload.duration_days),
            int(payload.max_documents),
            int(payload.max_questions_month),
            int(payload.max_exams_month),
            tok_limit,
            eff_mb,
            eff_burst,
            eff_hourly,
            bool(payload.allow_qti_export),
            bool(payload.allow_full_bloom),
            json.dumps(features_list, ensure_ascii=False),
            bool(payload.is_popular),
            bool(payload.is_active),
        ),
    )
    conn.commit()
    cursor.execute("SELECT * FROM plans WHERE id = ?", (plan_id,))
    created = dict(cursor.fetchone())
    conn.close()
    created["features"] = json.loads(created["features_json"]) if created.get("features_json") else []
    _enrich_plan_upload_fields(created)
    return {"status": "created", "message": f"Đã tạo gói cước {clean_name} ({clean_code}) thành công!", "plan": created}

@app.delete("/plans/{plan_id}")
def delete_plan(plan_id: str, force: bool = False, _admin: Dict[str, str] = Depends(require_admin_actor)):
    """Xóa gói cước khỏi danh mục bảng giá (Dành cho Admin)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM plans WHERE id = ? OR code = ?", (plan_id, plan_id))
    plan = cursor.fetchone()
    if not plan:
        conn.close()
        raise HTTPException(status_code=404, detail="Không tìm thấy gói cước cần xóa.")

    actual_id = plan["id"]
    plan_code = (plan["code"] or "").upper()
    if plan_code == "FREE":
        conn.close()
        raise HTTPException(status_code=400, detail="Không thể xóa gói FREE mặc định của hệ thống.")

    cursor.execute(
        "SELECT COUNT(*) AS cnt FROM subscriptions WHERE (plan_id = ? OR UPPER(plan_code) = ?) AND status = 'active'",
        (actual_id, plan_code),
    )
    active_subs = int(cursor.fetchone()["cnt"] or 0)
    if active_subs > 0 and not force:
        conn.close()
        raise HTTPException(
            status_code=400,
            detail=f"Gói '{plan['name']}' đang có {active_subs} thuê bao hoạt động. Hãy tắt mở bán hoặc chuyển người dùng sang gói khác trước khi xóa.",
        )

    cursor.execute("DELETE FROM plans WHERE id = ?", (actual_id,))
    conn.commit()
    conn.close()
    return {
        "status": "deleted",
        "plan_id": actual_id,
        "code": plan_code,
        "message": f"Đã xóa gói cước {plan['name']} ({plan_code}) thành công!",
    }

@app.put("/plans/{plan_id}")
@app.post("/plans/{plan_id}")
def update_plan(plan_id: str, payload: PlanUpdateRequest, _admin: Dict[str, str] = Depends(require_admin_actor)):
    """Cập nhật cấu hình hoặc đơn giá gói cước (Dành cho Admin)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM plans WHERE id = ? OR code = ?", (plan_id, plan_id))
    plan = cursor.fetchone()
    if not plan:
        conn.close()
        raise HTTPException(status_code=404, detail="Không tìm thấy gói cước.")
    
    actual_id = plan["id"]
    updates = []
    values = []
    
    if payload.name is not None:
        updates.append("name = ?")
        values.append(payload.name)
    if payload.price_vnd is not None:
        updates.append("price_vnd = ?")
        values.append(payload.price_vnd)
    if payload.duration_days is not None:
        updates.append("duration_days = ?")
        values.append(payload.duration_days)
    if payload.max_documents is not None:
        updates.append("max_documents = ?")
        values.append(payload.max_documents)
    if payload.max_questions_month is not None:
        updates.append("max_questions_month = ?")
        values.append(payload.max_questions_month)
    if payload.max_exams_month is not None:
        updates.append("max_exams_month = ?")
        values.append(payload.max_exams_month)
    if payload.token_limit is not None:
        updates.append("token_limit = ?")
        values.append(max(0, int(payload.token_limit)))
    clamped_mb: Optional[int] = None
    if payload.max_upload_mb is not None:
        clamped_mb = max(1, min(100, int(payload.max_upload_mb)))
        updates.append("max_upload_mb = ?")
        values.append(clamped_mb)
    if payload.upload_burst_2m is not None:
        updates.append("upload_burst_2m = ?")
        values.append(max(1, min(50, int(payload.upload_burst_2m))))
    if payload.upload_hourly is not None:
        updates.append("upload_hourly = ?")
        values.append(max(1, min(500, int(payload.upload_hourly))))
    if payload.allow_qti_export is not None:
        updates.append("allow_qti_export = ?")
        values.append(bool(payload.allow_qti_export))
    if payload.allow_full_bloom is not None:
        updates.append("allow_full_bloom = ?")
        values.append(bool(payload.allow_full_bloom))
    if payload.features is not None:
        updates.append("features_json = ?")
        values.append(json.dumps(payload.features, ensure_ascii=False))
    elif clamped_mb is not None and plan["features_json"]:
        try:
            existing_feats = json.loads(plan["features_json"])
            if isinstance(existing_feats, list):
                updated_feats = [
                    re.sub(r"≤\s*\d+\s*MB", f"≤ {clamped_mb}MB", str(item), flags=re.IGNORECASE)
                    if isinstance(item, str)
                    else item
                    for item in existing_feats
                ]
                if updated_feats != existing_feats:
                    updates.append("features_json = ?")
                    values.append(json.dumps(updated_feats, ensure_ascii=False))
        except Exception as exc:
            logger.warning("[PAYMENT-SERVICE] Invalid plan features_json: %s", exc)
    if payload.is_popular is not None:
        updates.append("is_popular = ?")
        values.append(bool(payload.is_popular))
    if payload.is_active is not None:
        updates.append("is_active = ?")
        values.append(bool(payload.is_active))
        
    if updates:
        values.append(actual_id)
        sql = f"UPDATE plans SET {', '.join(updates)} WHERE id = ?"
        cursor.execute(sql, values)
        conn.commit()
        
    cursor.execute("SELECT * FROM plans WHERE id = ?", (actual_id,))
    updated_row = cursor.fetchone()
    conn.close()
    
    res = dict(updated_row)
    res["features"] = json.loads(res["features_json"]) if res.get("features_json") else []
    _enrich_plan_upload_fields(res)
    print(f"[PAYMENT-SERVICE] Đã cập nhật gói cước {actual_id}: {res['name']} - {res['price_vnd']:,}đ")
    return {"message": "Cập nhật gói cước thành công", "plan": res}

@app.get("/admin/overview")
def get_payment_admin_overview(_admin: Dict[str, str] = Depends(require_admin_actor)):
    """Tổng quan doanh thu, thống kê đơn hàng và danh sách gói cước cho Admin Portal kèm tự động quét hết hạn."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 0. Tự động cập nhật các đơn PENDING đã quá thời gian 15 phút sang EXPIRED (UTC chuẩn)
    now_str = _utc_now_naive().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("""
        UPDATE orders 
        SET status = 'EXPIRED' 
        WHERE status = 'PENDING' AND expires_at IS NOT NULL AND expires_at < ?
    """, (now_str,))
    conn.commit()

    # 1. Doanh thu (loại trừ các đơn Admin duyệt thủ công chưa thu tiền thật)
    cursor.execute("SELECT COALESCE(SUM(CASE WHEN COALESCE(bank_reference, '') NOT LIKE 'ADMIN_%' THEN amount_vnd ELSE 0 END), 0) FROM orders WHERE status = 'COMPLETED'")
    total_revenue = cursor.fetchone()[0]
    
    # 2. Thống kê đơn hàng
    cursor.execute("SELECT COUNT(*) FROM orders")
    total_orders = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'COMPLETED'")
    completed_orders = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'PENDING'")
    pending_orders = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'EXPIRED'")
    expired_orders = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'CANCELLED'")
    cancelled_orders = cursor.fetchone()[0]
    
    # 3. Thuê bao đang hoạt động
    cursor.execute("SELECT COUNT(DISTINCT user_id) FROM subscriptions WHERE status = 'active'")
    active_subscribers = cursor.fetchone()[0]
    
    # 4. Toàn bộ gói cước kèm số lượng đăng ký
    cursor.execute("""
    SELECT p.*, COUNT(s.id) as subscriber_count 
    FROM plans p
    LEFT JOIN subscriptions s ON p.id = s.plan_id AND s.status = 'active'
    GROUP BY p.id
    ORDER BY p.price_vnd ASC
    """)
    plan_rows = cursor.fetchall()
    plans = []
    for r in plan_rows:
        p = dict(r)
        p["features"] = json.loads(p["features_json"]) if p.get("features_json") else []
        _enrich_plan_upload_fields(p)
        plans.append(p)
        
    # 5. Đơn hàng gần đây
    cursor.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT 100")
    recent_order_rows = cursor.fetchall()
    recent_orders = [dict(r) for r in recent_order_rows]
    
    conn.close()
    
    return {
        "kpis": {
            "totalRevenueVnd": total_revenue,
            "totalOrders": total_orders,
            "completedOrders": completed_orders,
            "pendingOrders": pending_orders,
            "expiredOrders": expired_orders,
            "cancelledOrders": cancelled_orders,
            "activeSubscribers": active_subscribers,
        },
        "plans": plans,
        "orders": recent_orders
    }

@app.post("/admin/orders/{order_id}/approve")
def admin_approve_order(order_id: str, _admin: Dict[str, str] = Depends(require_admin_actor)):
    """Admin duyệt đơn hàng thủ công và kích hoạt ngay lập tức."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE id = ? OR order_code = ?", (order_id, order_id))
    order = cursor.fetchone()
    conn.close()
    
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
        
    o = dict(order)
    if o["status"] == "COMPLETED":
        return {"status": "COMPLETED", "message": "Đơn hàng này đã được kích hoạt trước đó."}
        
    _activate_subscription(o, bank_ref="ADMIN_MANUAL_APPROVE")
    return {
        "status": "COMPLETED",
        "message": f"Admin đã duyệt thành công đơn hàng #{o['order_code']}. Gói {o['plan_name']} đã được kích hoạt!",
        "order_code": o["order_code"],
        "plan_code": o["plan_code"]
    }

@app.post("/admin/orders/{order_id}/reject")
def admin_reject_order(order_id: str, payload: Optional[RejectOrderRequest] = None, _admin: Dict[str, str] = Depends(require_admin_actor)):
    """Admin từ chối duyệt hoặc hủy đơn hàng PENDING."""
    reason = (payload.reason if payload and payload.reason else "Admin từ chối / Hủy đơn hàng").strip()
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE id = ? OR order_code = ?", (order_id, order_id))
    order = cursor.fetchone()
    
    if not order:
        conn.close()
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
        
    o = dict(order)
    if o["status"] == "COMPLETED":
        conn.close()
        raise HTTPException(status_code=400, detail="Không thể hủy đơn hàng đã hoàn tất thanh toán.")
        
    cursor.execute("""
        UPDATE orders 
        SET status = 'CANCELLED', cancel_reason = ?, expires_at = CURRENT_TIMESTAMP 
        WHERE id = ? OR order_code = ?
    """, (reason, order_id, order_id))
    
    # Hủy subscription tạm nếu có
    cursor.execute("""
        UPDATE subscriptions 
        SET status = 'cancelled' 
        WHERE user_id = ? AND status = 'pending'
    """, (o["user_id"],))
    
    conn.commit()
    conn.close()
    
    return {
        "status": "CANCELLED",
        "message": f"Đã từ chối / hủy đơn hàng #{o['order_code']}.",
        "order_code": o["order_code"],
        "cancel_reason": reason
    }

def _count_actual_user_documents(candidate_uids: List[str]) -> Optional[int]:
    """Đếm số lượng giáo trình thực tế của người dùng trên toàn bộ các định danh liên kết (base + __staff/__stu)."""
    uids = [u for u in candidate_uids if u]
    if not uids:
        return None
    doc_conn = open_db_connection(
        DOCUMENT_DB_PATH,
        search_path="documents,public",
        database_url=DATABASE_URL,
        readonly=True,
        timeout=2.5,
    )
    if not doc_conn:
        return None
    try:
        cur = doc_conn.cursor()
        ph = ",".join("?" for _ in uids)
        cur.execute(
            f"""
            SELECT COUNT(*) FROM documents
            WHERE user_id IN ({ph})
              AND COALESCE(status, '') NOT IN ('error', 'cancelled', 'awaiting_ocr_confirm', 'quarantined', 'rejected_final')
            """,
            tuple(uids),
        )
        row = cur.fetchone()
        return int(row[0]) if row and row[0] is not None else 0
    except Exception:
        return None
    finally:
        doc_conn.close()


_DEFAULT_PLAN_TOKEN_LIMITS: Dict[str, int] = {
    "FREE": 200_000,
    "PRO_MONTH": 2_000_000,
    "PRO_YEAR": 3_000_000,
    "ENTERPRISE": 15_000_000,
}


def _resolve_plan_token_limit(raw_limit: Any, plan_code: Optional[str]) -> int:
    code_up = (plan_code or "FREE").strip().upper()
    if code_up in ("PRO", "STANDARD"):
        code_up = "PRO_MONTH"
    if raw_limit is not None:
        try:
            val = int(raw_limit)
            if val >= 0:
                return val
        except (TypeError, ValueError):
            pass
    return _DEFAULT_PLAN_TOKEN_LIMITS.get(code_up, 200_000)


@app.get(
    "/subscription/my",
    tags=["quanta_tool"],
    description="Kiểm tra gói cước hiện tại và hạn mức tài nguyên của giảng viên.",
)
def get_my_subscription(
    user_id: str = Query(...),
    email: Optional[str] = Query(None),
    actor: Dict[str, str] = Depends(require_actor),
):
    """Lấy thông tin gói cước và hạn mức tài nguyên của người dùng (hỗ trợ cả scoped_user_id __staff / __stu)."""
    if isinstance(actor, dict) and not _is_admin_actor(actor):
        # Cho phép nếu chính chủ hoặc tra cứu qua canonical IDs
        act_uid = str(actor.get("user_id") or "").strip()
        act_email = str(actor.get("email") or "").strip().lower()
        req_email = (email or "").strip().lower()
        if act_uid and user_id and act_uid.replace("__staff", "").replace("__stu", "") != user_id.replace("__staff", "").replace("__stu", ""):
            if not (act_email and req_email and act_email == req_email):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Bạn không có quyền xem gói cước của tài khoản khác.",
                )
    canonical_uid, candidate_uids, a_user = resolve_canonical_account_ids(
        user_id,
        email=email,
        auth_db_path=AUTH_DB_PATH,
        database_url=DATABASE_URL,
    )
    lookup_uids = [u for u in candidate_uids if u] or [user_id]
    target_uid = canonical_uid or user_id
    now_naive = _utc_now_naive()

    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Tìm subscription active trên mọi ID liên kết của tài khoản (LEFT JOIN cả id lẫn code)
    ph = ",".join("?" for _ in lookup_uids)
    cursor.execute(
        f"""
        SELECT s.*,
               COALESCE(p.name, s.plan_code) AS plan_name,
               COALESCE(p.price_vnd, 0) AS plan_price_vnd,
               COALESCE(p.max_documents, 999999) AS max_documents,
               COALESCE(p.max_questions_month, 1000) AS max_questions_month,
               COALESCE(p.max_exams_month, 999999) AS max_exams_month,
               p.token_limit AS token_limit,
               p.max_upload_mb AS max_upload_mb,
               p.upload_burst_2m AS upload_burst_2m,
               p.upload_hourly AS upload_hourly,
               COALESCE(p.allow_qti_export, TRUE) AS allow_qti_export,
               COALESCE(p.allow_full_bloom, TRUE) AS allow_full_bloom
        FROM subscriptions s
        LEFT JOIN plans p ON s.plan_id = p.id OR UPPER(s.plan_code) = UPPER(p.code)
        WHERE s.user_id IN ({ph}) AND s.status = 'active'
        ORDER BY s.created_at DESC LIMIT 1
        """,
        tuple(lookup_uids),
    )
    sub_row = cursor.fetchone()

    # 1.1 Tự động đồng bộ từ auth.users -> subscriptions nếu Admin đã cấp gói trong auth nhưng chưa có dòng subscription
    try:
        if a_user and not sub_row:
            auth_email = (a_user.get("email") or "").strip().lower()
            raw_tier = (a_user.get("plan_tier") or "").strip().upper()
            if raw_tier in ["PRO", "STANDARD"]:
                raw_tier = "PRO_MONTH"
            if auth_email == "quizgen.ai.team@gmail.com" and not raw_tier:
                raw_tier = "PRO_YEAR"

            if raw_tier and raw_tier != "FREE":
                plan_exp = a_user.get("plan_expires_at")
                not_expired = True
                if plan_exp:
                    exp_time = _parse_dt_naive(plan_exp)
                    if exp_time and now_naive > exp_time:
                        not_expired = False

                if not_expired:
                    cursor.execute("SELECT * FROM plans WHERE UPPER(code) = ? LIMIT 1", (raw_tier,))
                    p_match = cursor.fetchone()
                    p_id = p_match["id"] if p_match else (
                        "plan_pro_monthly" if raw_tier == "PRO_MONTH"
                        else "plan_pro_yearly" if raw_tier == "PRO_YEAR"
                        else "plan_enterprise" if raw_tier == "ENTERPRISE"
                        else f"plan_{raw_tier.lower()}"
                    )
                    auto_sub_id = f"sub_auto_sync_{uuid.uuid4().hex[:10]}"
                    now_str = now_naive.strftime("%Y-%m-%d %H:%M:%S")
                    cursor.execute(
                        """INSERT INTO subscriptions (id, user_id, plan_id, plan_code, status, starts_at, expires_at)
                           VALUES (?, ?, ?, ?, 'active', ?, ?)""",
                        (auto_sub_id, target_uid, p_id, raw_tier, now_str, plan_exp),
                    )
                    conn.commit()

                    cursor.execute(
                        f"""
                        SELECT s.*,
                               COALESCE(p.name, s.plan_code) AS plan_name,
                               COALESCE(p.price_vnd, 0) AS plan_price_vnd,
                               COALESCE(p.max_documents, 999999) AS max_documents,
                               COALESCE(p.max_questions_month, 1000) AS max_questions_month,
                               COALESCE(p.max_exams_month, 999999) AS max_exams_month,
                               p.token_limit AS token_limit,
                               p.max_upload_mb AS max_upload_mb,
                               p.upload_burst_2m AS upload_burst_2m,
                               p.upload_hourly AS upload_hourly,
                               COALESCE(p.allow_qti_export, TRUE) AS allow_qti_export,
                               COALESCE(p.allow_full_bloom, TRUE) AS allow_full_bloom
                        FROM subscriptions s
                        LEFT JOIN plans p ON s.plan_id = p.id OR UPPER(s.plan_code) = UPPER(p.code)
                        WHERE s.user_id IN ({ph}) AND s.status = 'active'
                        ORDER BY s.created_at DESC LIMIT 1
                        """,
                        tuple(lookup_uids),
                    )
                    sub_row = cursor.fetchone()
    except Exception as e:
        print(f"[PAYMENT-SERVICE] Fallback auth sync warning: {e}")

    # 2. Lấy hoặc tạo user_quota theo target_uid
    cursor.execute(f"SELECT * FROM user_quotas WHERE user_id IN ({ph}) LIMIT 1", tuple(lookup_uids))
    quota_row = cursor.fetchone()
    if not quota_row:
        reset_date = (now_naive + timedelta(days=30)).strftime("%Y-%m-%d")
        cursor.execute(
            """
            INSERT INTO user_quotas (user_id, plan_code, documents_used, questions_used_month, exams_used_month, quota_reset_date)
            VALUES (?, 'FREE', 0, 0, 0, ?)
            """,
            (target_uid, reset_date),
        )
        conn.commit()
        cursor.execute("SELECT * FROM user_quotas WHERE user_id = ?", (target_uid,))
        quota_row = cursor.fetchone()

    actual_docs_used = _count_actual_user_documents(lookup_uids)
    docs_used_val = actual_docs_used if actual_docs_used is not None else int(quota_row["documents_used"] or 0)

    cursor.execute("SELECT * FROM plans WHERE code = 'FREE' LIMIT 1")
    free_plan = cursor.fetchone()
    fp_dict = dict(free_plan) if free_plan else {"code": "FREE", "price_vnd": 0}
    free_token_limit = _resolve_plan_token_limit(fp_dict.get("token_limit"), "FREE")

    # Nếu chưa có gói mua nào, trả về gói FREE mặc định
    if not sub_row:
        conn.close()
        _enrich_plan_upload_fields(fp_dict)
        return {
            "user_id": user_id,
            "canonical_user_id": target_uid,
            "plan_code": "FREE",
            "plan_name": free_plan["name"] if free_plan else "Gói Trải Nghiệm Miễn Phí",
            "status": "active",
            "is_free": True,
            "starts_at": None,
            "expires_at": None,
            "token_limit": free_token_limit,
            "effective_plan_code": "FREE",
            "effective_token_limit": free_token_limit,
            "quotas": {
                "max_documents": free_plan["max_documents"] if free_plan else 3,
                "documents_used": docs_used_val,
                "max_questions_month": free_plan["max_questions_month"] if free_plan else 50,
                "questions_used_month": quota_row["questions_used_month"],
                "max_exams_month": free_plan["max_exams_month"] if free_plan else 2,
                "exams_used_month": quota_row["exams_used_month"],
                "token_limit": free_token_limit,
                "max_upload_mb": fp_dict["max_upload_mb"],
                "upload_burst_2m": fp_dict["upload_burst_2m"],
                "upload_hourly": fp_dict["upload_hourly"],
                "allow_qti_export": bool(free_plan["allow_qti_export"]) if free_plan else False,
                "allow_full_bloom": bool(free_plan["allow_full_bloom"]) if free_plan else False
            }
        }

    sub_data = dict(sub_row)
    # Nếu gói đã hết hạn, lấy cấu hình gói FREE để trả hạn mức thực tế chuẩn
    free_plan_eff = None
    if sub_data.get("expires_at"):
        _exp_chk = _parse_dt_naive(sub_data["expires_at"])
        if _exp_chk and now_naive > _exp_chk:
            cursor.execute("SELECT * FROM plans WHERE code = 'FREE' LIMIT 1")
            free_plan_eff = cursor.fetchone()
    conn.close()

    # Kiểm tra hết hạn nếu có expires_at
    is_expired = False
    if sub_data.get("expires_at"):
        exp_time = _parse_dt_naive(sub_data["expires_at"])
        if exp_time and now_naive > exp_time:
            is_expired = True

    if is_expired:
        fp_d = dict(free_plan_eff) if free_plan_eff else {"code": "FREE", "price_vnd": 0}
        _enrich_plan_upload_fields(fp_d)
        return {
            "user_id": user_id,
            "canonical_user_id": target_uid,
            "subscription_id": sub_data["id"],
            "plan_id": fp_d.get("id") or sub_data["plan_id"],
            "plan_code": sub_data["plan_code"],
            "plan_name": sub_data["plan_name"],
            "status": "expired",
            "is_free": True,
            "starts_at": sub_data["starts_at"],
            "expires_at": sub_data["expires_at"],
            "token_limit": free_token_limit,
            "effective_plan_code": "FREE",
            "effective_token_limit": free_token_limit,
            "quotas": {
                "max_documents": int(fp_d.get("max_documents") if fp_d.get("max_documents") is not None else 5),
                "documents_used": docs_used_val,
                "max_questions_month": int(fp_d.get("max_questions_month") if fp_d.get("max_questions_month") is not None else 50),
                "questions_used_month": quota_row["questions_used_month"],
                "max_exams_month": int(fp_d.get("max_exams_month") if fp_d.get("max_exams_month") is not None else 2),
                "exams_used_month": quota_row["exams_used_month"],
                "token_limit": free_token_limit,
                "max_upload_mb": fp_d["max_upload_mb"],
                "upload_burst_2m": fp_d["upload_burst_2m"],
                "upload_hourly": fp_d["upload_hourly"],
                "allow_qti_export": bool(fp_d.get("allow_qti_export", False)),
                "allow_full_bloom": bool(fp_d.get("allow_full_bloom", False)),
            },
        }

    def_mb, def_burst, def_hourly = _default_upload_limits_for_plan(
        str(sub_data.get("plan_code") or "FREE"),
        int(sub_data.get("plan_price_vnd") or 0),
    )
    eff_mb = max(1, min(100, int(sub_data["max_upload_mb"]))) if sub_data.get("max_upload_mb") else def_mb
    eff_burst = max(1, min(50, int(sub_data["upload_burst_2m"]))) if sub_data.get("upload_burst_2m") else def_burst
    eff_hourly = max(1, min(500, int(sub_data["upload_hourly"]))) if sub_data.get("upload_hourly") else def_hourly
    plan_token_limit = _resolve_plan_token_limit(sub_data.get("token_limit"), sub_data.get("plan_code"))

    return {
        "user_id": user_id,
        "canonical_user_id": target_uid,
        "subscription_id": sub_data["id"],
        "plan_id": sub_data["plan_id"],
        "plan_code": sub_data["plan_code"],
        "plan_name": sub_data["plan_name"],
        "status": "expired" if is_expired else sub_data["status"],
        "is_free": sub_data["plan_code"] == "FREE",
        "starts_at": sub_data["starts_at"],
        "expires_at": sub_data["expires_at"],
        "token_limit": plan_token_limit,
        "effective_plan_code": "FREE" if is_expired else sub_data["plan_code"],
        "effective_token_limit": free_token_limit if is_expired else plan_token_limit,
        "quotas": {
            "max_documents": sub_data["max_documents"],
            "documents_used": docs_used_val,
            "max_questions_month": sub_data["max_questions_month"],
            "questions_used_month": quota_row["questions_used_month"],
            "max_exams_month": sub_data["max_exams_month"],
            "exams_used_month": quota_row["exams_used_month"],
            "token_limit": plan_token_limit,
            "max_upload_mb": eff_mb,
            "upload_burst_2m": eff_burst,
            "upload_hourly": eff_hourly,
            "allow_qti_export": bool(sub_data["allow_qti_export"]),
            "allow_full_bloom": bool(sub_data["allow_full_bloom"])
        }
    }

def _validate_and_compute_voucher(conn, raw_code: str, base_amount: int) -> Dict[str, Any]:
    clean_code = (raw_code or "").strip().upper()
    if not clean_code:
        raise HTTPException(status_code=400, detail="Vui lòng nhập mã giảm giá.")
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM vouchers WHERE UPPER(code) = ?", (clean_code,))
    v_row = cursor.fetchone()
    if not v_row:
        raise HTTPException(status_code=404, detail=f"Mã giảm giá '{clean_code}' không tồn tại hoặc chưa được Admin phát hành.")
    v = dict(v_row)
    if int(v.get("is_active") if v.get("is_active") is not None else 1) != 1:
        raise HTTPException(status_code=400, detail=f"Mã giảm giá '{clean_code}' đã ngừng áp dụng.")
    exp_raw = str(v.get("expires_at") or "").strip()
    if exp_raw:
        exp_dt = _parse_dt_naive(exp_raw)
        if exp_dt is not None:
            if len(exp_raw) == 10:
                exp_dt = exp_dt.replace(hour=23, minute=59, second=59)
            now_utc_naive = datetime.now(timezone.utc).replace(tzinfo=None)
            if now_utc_naive > exp_dt:
                raise HTTPException(status_code=400, detail=f"Mã giảm giá '{clean_code}' đã hết hạn sử dụng.")
    max_uses = int(v.get("max_uses") or 0)
    used_count = int(v.get("used_count") or 0)
    if max_uses > 0 and used_count >= max_uses:
        raise HTTPException(status_code=400, detail=f"Mã giảm giá '{clean_code}' đã hết lượt sử dụng ({used_count}/{max_uses}).")

    pct = max(0, min(100, int(v.get("discount_percent") or 0)))
    discount_amt = (int(base_amount) * pct) // 100
    final_amt = max(0, int(base_amount) - discount_amt)
    return {
        "code": v.get("code") or clean_code,
        "discount_percent": pct,
        "description": v.get("description") or "",
        "remaining_uses": max(0, max_uses - used_count) if max_uses > 0 else 999999,
        "original_amount_vnd": int(base_amount),
        "discount_amount_vnd": discount_amt,
        "final_amount_vnd": final_amt,
    }


@app.post(
    "/vouchers/validate",
    tags=["quanta_tool"],
    description="Kiểm tra tính hợp lệ của mã giảm giá và tính số tiền sau khi áp dụng.",
)
def validate_voucher_endpoint(payload: VoucherValidateRequest):
    """Kiểm tra mã giảm giá (voucher) do Admin phát hành và tính trước số tiền sau giảm."""
    conn = get_db_connection()
    try:
        base_amount = 0
        if payload.plan_id:
            cursor = conn.cursor()
            cursor.execute("SELECT price_vnd FROM plans WHERE id = ? AND is_active = TRUE", (payload.plan_id,))
            p_row = cursor.fetchone()
            if p_row:
                base_amount = int(p_row["price_vnd"] or 0)
        info = _validate_and_compute_voucher(conn, payload.code, base_amount)
        return {"status": "success", "valid": True, **info}
    finally:
        conn.close()


@app.post(
    "/orders/create",
    tags=["quanta_tool"],
    description="Khởi tạo đơn hàng nâng cấp gói cước và sinh mã thanh toán VietQR.",
)
def create_order(payload: OrderCreateRequest, actor: Dict[str, str] = Depends(require_actor)):
    """Khởi tạo đơn hàng nâng cấp (hỗ trợ mã giảm giá Admin) và sinh mã VietQR PRO qua PayOS."""
    if isinstance(actor, dict):
        assert_owner_or_admin(actor, owner_user_id=payload.user_id, owner_email=payload.user_email)
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM plans WHERE id = ? AND is_active = TRUE", (payload.plan_id,))
    plan = cursor.fetchone()
    if not plan:
        conn.close()
        raise HTTPException(status_code=404, detail="Gói cước không tồn tại hoặc đã ngừng cung cấp.")

    original_amount = int(plan["price_vnd"] or 0)
    amount = original_amount
    applied_voucher: Optional[str] = None
    discount_percent = 0

    if payload.voucher_code and payload.voucher_code.strip():
        try:
            v_info = _validate_and_compute_voucher(conn, payload.voucher_code, original_amount)
            # Chặn cùng 1 người dùng dùng lặp lại cùng 1 mã giảm giá trên nhiều đơn COMPLETED
            cursor.execute(
                """
                SELECT id FROM orders
                WHERE status = 'COMPLETED'
                  AND UPPER(COALESCE(voucher_code, '')) = UPPER(?)
                  AND (user_id = ? OR LOWER(user_email) = LOWER(?))
                LIMIT 1
                """,
                (str(v_info["code"]), payload.user_id, payload.user_email or ""),
            )
            if cursor.fetchone():
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Bạn đã sử dụng mã giảm giá '{v_info['code']}' cho một đơn hàng trước đó rồi.",
                )
        except Exception:
            conn.close()
            raise
        amount = int(v_info["final_amount_vnd"])
        applied_voucher = str(v_info["code"])
        discount_percent = int(v_info["discount_percent"])

    now_utc = _utc_now_naive()
    # Idempotency chống trùng đơn PENDING trong 5 phút gần nhất cùng gói/voucher/phương thức
    if amount > 0:
        five_min_ago = (now_utc - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
        now_utc_str = now_utc.strftime("%Y-%m-%d %H:%M:%S")
        cursor.execute(
            """
            SELECT * FROM orders
            WHERE user_id = ?
              AND plan_id = ?
              AND COALESCE(voucher_code, '') = ?
              AND payment_method = ?
              AND amount_vnd = ?
              AND status = 'PENDING'
              AND expires_at > ?
              AND created_at >= ?
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (
                payload.user_id,
                plan["id"],
                applied_voucher or "",
                payload.payment_method,
                amount,
                now_utc_str,
                five_min_ago,
            ),
        )
        existing_row = cursor.fetchone()
        if existing_row:
            ex_ord = dict(existing_row)
            conn.close()
            try:
                exp_dt = datetime.strptime(str(ex_ord.get("expires_at") or "")[:19], "%Y-%m-%d %H:%M:%S")
                rem_sec = max(30, int((exp_dt - now_utc).total_seconds()))
            except Exception:
                rem_sec = 900
            return {
                "order_id": ex_ord.get("id"),
                "order_code": ex_ord.get("order_code"),
                "plan_id": ex_ord.get("plan_id"),
                "plan_name": ex_ord.get("plan_name"),
                "plan_code": ex_ord.get("plan_code"),
                "amount_vnd": int(ex_ord.get("amount_vnd") or amount),
                "original_amount_vnd": int(ex_ord.get("original_amount_vnd") or original_amount),
                "discount_percent": int(ex_ord.get("discount_percent") or discount_percent),
                "voucher_code": ex_ord.get("voucher_code"),
                "status": "PENDING",
                "instant_activated": False,
                "reused_existing": True,
                "transfer_content": ex_ord.get("transfer_content"),
                "bank_info": {
                    "bank_name": ex_ord.get("bank_name") or BANK_NAME,
                    "account_no": ex_ord.get("bank_account") or BANK_ACCOUNT_NO,
                    "account_name": ex_ord.get("bank_account_name") or BANK_ACCOUNT_NAME,
                },
                "qr_url": ex_ord.get("qr_url") or "",
                "countdown_seconds": rem_sec,
                "expires_at": ex_ord.get("expires_at"),
            }

    order_id = f"ord_{uuid.uuid4().hex[:12]}"

    # Sinh mã đơn hàng số nguyên an toàn chống trùng khi nhiều đơn tạo cùng thời điểm
    unique_seed = secrets.randbelow(900_000_000) + 100_000_000
    payos_order_code = unique_seed
    order_code = f"QZ{str(unique_seed)[-6:]}"
    transfer_content = f"QUIZGEN {order_code}"

    expires_at = (now_utc + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")

    bank_name = BANK_NAME
    bank_account = BANK_ACCOUNT_NO
    bank_account_name = BANK_ACCOUNT_NAME

    if amount <= 0:
        qr_url = ""
        # Giữ chỗ voucher nguyên tử ngay khi đơn 0đ sắp kích hoạt tức thì
        voucher_already_claimed = False
        if applied_voucher:
            cursor.execute(
                """
                UPDATE vouchers
                SET used_count = COALESCE(used_count, 0) + 1
                WHERE UPPER(code) = UPPER(?)
                  AND is_active = TRUE
                  AND (COALESCE(max_uses, 0) <= 0 OR COALESCE(used_count, 0) < max_uses)
                """,
                (applied_voucher,),
            )
            if (cursor.rowcount or 0) != 1:
                conn.rollback()
                conn.close()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Mã giảm giá đã hết lượt sử dụng.",
                )
            voucher_already_claimed = True
        cursor.execute("""
        INSERT INTO orders (
            id, order_code, user_id, user_email, user_name, plan_id, plan_code, plan_name,
            amount_vnd, original_amount_vnd, discount_percent, voucher_code,
            payment_method, status, qr_url, transfer_content,
            bank_name, bank_account, bank_account_name, expires_at, payos_order_code
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?, ?, ?, ?, ?, ?, ?)
        """, (
            order_id, order_code, payload.user_id, payload.user_email, payload.user_name,
            plan["id"], plan["code"], plan["name"], 0, original_amount, discount_percent, applied_voucher,
            payload.payment_method, qr_url, transfer_content, bank_name, bank_account, bank_account_name, expires_at, payos_order_code
        ))
        conn.commit()
        cursor.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
        saved_order = dict(cursor.fetchone())
        conn.close()
        _activate_subscription(
            saved_order,
            bank_ref=f"VOUCHER_{applied_voucher}_100PCT",
            voucher_claimed=voucher_already_claimed,
        )
        return {
            "order_id": order_id,
            "order_code": order_code,
            "plan_id": plan["id"],
            "plan_name": plan["name"],
            "plan_code": plan["code"],
            "amount_vnd": 0,
            "original_amount_vnd": original_amount,
            "discount_percent": discount_percent,
            "voucher_code": applied_voucher,
            "status": "COMPLETED",
            "instant_activated": True,
            "transfer_content": transfer_content,
            "bank_info": {
                "bank_name": bank_name,
                "account_no": bank_account,
                "account_name": bank_account_name
            },
            "qr_url": qr_url,
            "countdown_seconds": 900,
            "expires_at": expires_at
        }

    qr_url = f"https://img.vietqr.io/image/{BANK_ID}-{BANK_ACCOUNT_NO}-compact2.png?amount={amount}&addInfo=QUIZGEN%20{order_code}&accountName={BANK_ACCOUNT_NAME.replace(' ', '%20')}"

    # Tích hợp PayOS VietQR PRO (kèm timeout bảo vệ chống treo kết nối)
    if payos_client:
        try:
            from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
            from payos.types import CreatePaymentLinkRequest
            payos_req = CreatePaymentLinkRequest(
                order_code=payos_order_code,
                amount=amount,
                description=transfer_content[:25],
                cancel_url=FRONTEND_URL,
                return_url=FRONTEND_URL
            )
            payos_timeout = float(os.getenv("PAYOS_TIMEOUT_SEC", "10.0") or 10.0)
            with ThreadPoolExecutor(max_workers=1) as _pool:
                fut = _pool.submit(payos_client.payment_requests.create, payos_req)
                try:
                    payos_res = fut.result(timeout=payos_timeout)
                except FuturesTimeoutError:
                    print(f"[PAYOS WARNING] Quá thời gian chờ PayOS ({payos_timeout}s) cho #{payos_order_code}. Chuyển sang VietQR chuẩn.")
                    payos_res = None
            if payos_res:
                bank_name = "MB Bank (Ngân hàng Quân Đội)"
                bank_account = payos_res.account_number or BANK_ACCOUNT_NO
                bank_account_name = payos_res.account_name or BANK_ACCOUNT_NAME
                bin_code = payos_res.bin or "970422"
                qr_url = f"https://img.vietqr.io/image/{bin_code}-{bank_account}-compact2.png?amount={amount}&addInfo={transfer_content.replace(' ', '%20')}&accountName={bank_account_name.replace(' ', '%20')}"
                print(f"[PAYOS] Đã sinh mã VietQR PRO PayOS #{payos_order_code} cho {bank_account_name} ({bank_account})")
        except Exception as err:
            print(f"[PAYOS WARNING] Lỗi tạo link PayOS: {err}. Chuyển sang VietQR chuẩn.")

    cursor.execute("""
    INSERT INTO orders (
        id, order_code, user_id, user_email, user_name, plan_id, plan_code, plan_name,
        amount_vnd, original_amount_vnd, discount_percent, voucher_code,
        payment_method, status, qr_url, transfer_content,
        bank_name, bank_account, bank_account_name, expires_at, payos_order_code
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?, ?, ?, ?, ?, ?, ?)
    """, (
        order_id, order_code, payload.user_id, payload.user_email, payload.user_name,
        plan["id"], plan["code"], plan["name"], amount, original_amount, discount_percent, applied_voucher,
        payload.payment_method, qr_url, transfer_content, bank_name, bank_account, bank_account_name, expires_at, payos_order_code
    ))
    conn.commit()
    conn.close()

    return {
        "order_id": order_id,
        "order_code": order_code,
        "plan_id": plan["id"],
        "plan_name": plan["name"],
        "plan_code": plan["code"],
        "amount_vnd": amount,
        "original_amount_vnd": original_amount,
        "discount_percent": discount_percent,
        "voucher_code": applied_voucher,
        "status": "PENDING",
        "instant_activated": False,
        "transfer_content": transfer_content,
        "bank_info": {
            "bank_name": bank_name,
            "account_no": bank_account,
            "account_name": bank_account_name
        },
        "qr_url": qr_url,
        "countdown_seconds": 900,
        "expires_at": expires_at
    }

def check_auto_detect_bank_transfer(order: dict) -> bool:
    """
    Tự động nhận diện giao dịch tiền về tài khoản MB Bank qua PayOS API hoặc SePay.
    """
    # 1. Tra cứu trực tiếp trạng thái thanh toán từ PayOS Open API
    if payos_client:
        try:
            payos_code = order.get("payos_order_code")
            if not payos_code:
                conn = get_db_connection()
                c = conn.cursor()
                c.execute("SELECT payos_order_code FROM orders WHERE id = ? OR order_code = ?", (order.get("id"), order.get("order_code")))
                r = c.fetchone()
                conn.close()
                if r and r["payos_order_code"]:
                    payos_code = r["payos_order_code"]
            
            if payos_code:
                info = payos_client.payment_requests.get(int(payos_code))
                if info and getattr(info, "status", "") == "PAID":
                    amt = getattr(info, "amount_paid", 0) or order["amount_vnd"]
                    print(f"[PAYOS AUTO-DETECT] Nhận diện thành công tiền về MB Bank #{order['order_code']} ({amt:,}đ). Tự động kích hoạt!")
                    _activate_subscription(order, bank_ref=f"PAYOS_{payos_code}")
                    return True
        except Exception as e:
            logger.warning("[PAYOS AUTO-DETECT] %s", e)

    # 2. Fallback qua SePay nếu có cấu hình
    token = os.getenv("SEPAY_API_TOKEN", "")
    if token:
        try:
            import httpx
            headers = {"Authorization": f"Bearer {token}"}
            resp = httpx.get("https://my.sepay.vn/userapi/transactions/list", headers=headers, params={"limit": 20}, timeout=4.0)
            if resp.status_code == 200:
                tx_list = resp.json().get("transactions", [])
                for tx in tx_list:
                    content = (str(tx.get("transaction_content", "")) + " " + str(tx.get("description", ""))).upper()
                    amt = int(tx.get("amount_in") or 0)
                    acc = str(tx.get("account_number") or "")
                    if order["order_code"] in content and amt >= order["amount_vnd"]:
                        print(f"[AUTO-DETECT] Nhận diện thành công tiền về #{order['order_code']} ({amt:,}đ). Tự động kích hoạt!")
                        _activate_subscription(order, bank_ref=str(tx.get("id") or "SEPAY_AUTO"))
                        return True
        except Exception as e:
            print(f"[AUTO-DETECT WARNING] Lỗi SePay API: {e}")
    return False

@app.get(
    "/orders/{order_id}/status",
    tags=["quanta_tool"],
    description="Kiểm tra trạng thái thanh toán của đơn hàng nâng cấp gói cước.",
)
def get_order_status(order_id: str, actor: Dict[str, str] = Depends(require_actor)):
    """Polling trạng thái đơn hàng (PENDING, COMPLETED, EXPIRED) kèm tự động nhận diện tiền về."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE id = ? OR order_code = ?", (order_id, order_id))
    order = cursor.fetchone()
    conn.close()
    
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
    
    o = dict(order)
    assert_owner_or_admin(actor, owner_user_id=o.get("user_id"), owner_email=o.get("user_email"))
    now_utc = _utc_now_naive()
    
    # Nếu đang PENDING, chạy tự động kiểm tra nhận diện tiền về
    if o["status"] == "PENDING":
        if check_auto_detect_bank_transfer(o):
            o["status"] = "COMPLETED"
            o["paid_at"] = now_utc.strftime("%Y-%m-%d %H:%M:%S")
        else:
            exp = _parse_dt_naive(o.get("expires_at"))
            if exp and now_utc > exp:
                conn = get_db_connection()
                conn.execute("UPDATE orders SET status = 'EXPIRED' WHERE id = ?", (o["id"],))
                conn.commit()
                conn.close()
                o["status"] = "EXPIRED"

    return {
        "order_id": o["id"],
        "order_code": o["order_code"],
        "status": o["status"],
        "amount_vnd": o["amount_vnd"],
        "plan_name": o["plan_name"],
        "paid_at": o["paid_at"]
    }

@app.post(
    "/orders/{order_id}/auto-detect",
    tags=["quanta_tool"],
    description="Kích hoạt quét đối soát biến động số dư ngân hàng cho đơn hàng nâng cấp gói cước.",
)
def trigger_auto_detect(order_id: str, actor: Dict[str, str] = Depends(require_actor)):
    """Kích hoạt quét đối soát tức thì từ app ngân hàng."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE id = ? OR order_code = ?", (order_id, order_id))
    order = cursor.fetchone()
    conn.close()
    
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
    
    o = dict(order)
    assert_owner_or_admin(actor, owner_user_id=o.get("user_id"), owner_email=o.get("user_email"))
    if o["status"] == "COMPLETED":
        return {"status": "COMPLETED", "message": "Đơn hàng đã hoàn tất trước đó."}
        
    detected = check_auto_detect_bank_transfer(o)
    if detected:
        return {"status": "COMPLETED", "message": f"Đã phát hiện biến động số dư {BANK_NAME} và kích hoạt gói thành công!"}
    
    # Tuyệt đối không kích hoạt nếu tài khoản chưa nhận được tiền thật
    raise HTTPException(
        status_code=400,
        detail=f"Hệ thống chưa ghi nhận biến động số dư cho mã #{o['order_code']} ({o['amount_vnd']:,}đ). Vui lòng chuyển khoản đúng nội dung '{o['transfer_content']}' và đợi 10-30 giây để ngân hàng ghi nhận."
    )

def _activate_subscription(order: dict, bank_ref: str = "QR_AUTO_PAY", voucher_claimed: bool = False):
    """Hàm nội bộ kích hoạt gói cước idempotent (UTC chuẩn, cộng dồn ngày còn lại) và gửi email hóa đơn."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    now_utc = _utc_now_naive()
    now_str = now_utc.strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("""
    UPDATE orders 
    SET status = 'COMPLETED', paid_at = ?, bank_reference = ?
    WHERE id = ? AND status != 'COMPLETED'
    """, (now_str, bank_ref, order["id"]))
    was_newly_completed = (cursor.rowcount or 0) > 0
    if not was_newly_completed:
        conn.commit()
        conn.close()
        return

    v_code = str(order.get("voucher_code") or "").strip().upper()
    if v_code and not voucher_claimed:
        cursor.execute("""
        UPDATE vouchers
        SET used_count = COALESCE(used_count, 0) + 1
        WHERE UPPER(code) = ?
          AND is_active = TRUE
          AND (COALESCE(max_uses, 0) <= 0 OR COALESCE(used_count, 0) < max_uses)
        """, (v_code,))
    
    # Lấy thông tin plan để tính ngày hết hạn (UTC + cộng dồn nếu gói cũ còn hạn)
    cursor.execute("SELECT * FROM plans WHERE id = ?", (order["plan_id"],))
    plan = cursor.fetchone()
    duration = int(plan["duration_days"]) if plan else 30
    
    canonical_order_uid, order_uids, _ = resolve_canonical_account_ids(
        order["user_id"],
        email=order.get("user_email"),
        auth_db_path=AUTH_DB_PATH,
        database_url=DATABASE_URL,
    )
    target_order_uid = canonical_order_uid or order["user_id"]
    all_order_uids = [u for u in order_uids if u] or [target_order_uid]
    ph_uids = ",".join("?" for _ in all_order_uids)

    cursor.execute(
        f"SELECT expires_at FROM subscriptions WHERE user_id IN ({ph_uids}) AND status = 'active' AND UPPER(plan_code) != 'FREE'",
        tuple(all_order_uids),
    )
    base_time = now_utc
    for exp_row in cursor.fetchall():
        exp_val = _parse_dt_naive(exp_row[0] if isinstance(exp_row, (tuple, list)) else exp_row["expires_at"])
        if exp_val and exp_val > base_time:
            base_time = exp_val
    new_expires_dt = base_time + timedelta(days=duration)
    expires_at = new_expires_dt.strftime("%Y-%m-%d %H:%M:%S")

    # Vô hiệu hóa gói cũ trên toàn bộ ID liên kết nếu có
    cursor.execute(
        f"UPDATE subscriptions SET status = 'cancelled' WHERE user_id IN ({ph_uids}) AND status = 'active'",
        tuple(all_order_uids),
    )

    # Tạo subscription mới gắn với canonical user_id
    sub_id = f"sub_{uuid.uuid4().hex[:12]}"
    cursor.execute("""
    INSERT INTO subscriptions (id, user_id, plan_id, plan_code, status, starts_at, expires_at)
    VALUES (?, ?, ?, ?, 'active', ?, ?)
    """, (sub_id, target_order_uid, order["plan_id"], order["plan_code"], now_str, expires_at))

    # Cập nhật user_quotas
    cursor.execute("""
    INSERT INTO user_quotas (user_id, plan_code, documents_used, questions_used_month, exams_used_month, quota_reset_date)
    VALUES (?, ?, 0, 0, 0, ?)
    ON CONFLICT(user_id) DO UPDATE SET 
        plan_code = excluded.plan_code,
        updated_at = CURRENT_TIMESTAMP
    """, (target_order_uid, order["plan_code"], (now_utc + timedelta(days=30)).strftime("%Y-%m-%d")))

    conn.commit()
    conn.close()

    # Cập nhật đồng bộ sang auth (users.plan_tier & plan_expires_at)
    try:
        auth_conn = open_db_connection(AUTH_DB_PATH, search_path="auth,public", database_url=DATABASE_URL, timeout=5.0)
        if auth_conn:
            cursor_auth = auth_conn.cursor()
            cursor_auth.execute("PRAGMA table_info(users)")
            cols = [c[1] for c in cursor_auth.fetchall()]
            if "plan_tier" not in cols:
                cursor_auth.execute("ALTER TABLE users ADD COLUMN plan_tier TEXT DEFAULT 'FREE'")
            if "plan_expires_at" in cols:
                cursor_auth.execute(
                    "UPDATE users SET plan_tier = ?, plan_expires_at = ? WHERE id = ? OR LOWER(email) = LOWER(?)",
                    (order["plan_code"], expires_at, target_order_uid, order["user_email"]),
                )
            else:
                cursor_auth.execute(
                    "UPDATE users SET plan_tier = ? WHERE id = ? OR LOWER(email) = LOWER(?)",
                    (order["plan_code"], target_order_uid, order["user_email"]),
                )
            auth_conn.commit()
            auth_conn.close()
            print(f"[PAYMENT-SERVICE] Đã cập nhật plan_tier = {order['plan_code']} cho user {order['user_email']}")
    except Exception as e:
        print(f"[PAYMENT-SERVICE - WARNING] Không thể đồng bộ sang auth DB: {str(e)}")

    # Gửi email hóa đơn tự động
    send_payment_success_email(
        to_email=order["user_email"],
        user_name=order["user_name"],
        order_code=order["order_code"],
        plan_name=order["plan_name"],
        amount_vnd=order["amount_vnd"],
        expires_at_str=now_utc.strftime("%d/%m/%Y") + " đến " + new_expires_dt.strftime("%d/%m/%Y"),
        payment_method="VietQR (Chuyển khoản 24/7)"
    )
    print(f"[PAYMENT-SERVICE] Kích hoạt thành công đơn hàng #{order['order_code']} cho {order['user_email']}.")

@app.post("/orders/{order_id}/confirm")
def confirm_order(order_id: str, background_tasks: BackgroundTasks, actor: Dict[str, str] = Depends(require_actor)):
    """Xác nhận đơn hàng thanh toán thành công (phục vụ đối soát hoặc nút xác nhận kiểm thử)."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM orders WHERE id = ? OR order_code = ?", (order_id, order_id))
    order = cursor.fetchone()
    conn.close()
    
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
    
    o = dict(order)
    assert_owner_or_admin(actor, owner_user_id=o.get("user_id"), owner_email=o.get("user_email"))
    if o["status"] == "COMPLETED":
        return {"message": "Đơn hàng đã được kích hoạt trước đó.", "status": "COMPLETED"}
        
    detected = check_auto_detect_bank_transfer(o)
    if detected:
        return {
            "message": f"Kích hoạt thành công gói {o['plan_name']}!",
            "order_code": o["order_code"],
            "status": "COMPLETED",
            "plan_code": o["plan_code"]
        }
    
    raise HTTPException(
        status_code=400,
        detail=f"Chưa nhận được giao dịch chuyển khoản cho đơn hàng #{o['order_code']} ({o['amount_vnd']:,}đ). Vui lòng hoàn tất chuyển khoản trên ứng dụng ngân hàng với đúng nội dung '{o['transfer_content']}'."
    )

def _process_payment_webhook_sync(data: Dict[str, Any], headers_lower: Dict[str, str]) -> Dict[str, Any]:
    """Xử lý đồng bộ webhook thanh toán (SQLite/PostgreSQL, PayOS/SePay, kích hoạt gói & gửi email)."""
    idem_key = headers_lower.get("x-idempotency-key") or str(data.get("referenceCode") or data.get("id") or "")
    if not idem_key and "data" in data and isinstance(data["data"], dict):
        idem_key = str(data["data"].get("reference") or data["data"].get("orderCode") or "")

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        if idem_key:
            cursor.execute("SELECT response_payload FROM webhook_idempotency_logs WHERE idempotency_key = ?", (idem_key,))
            cached_idem = cursor.fetchone()
            if cached_idem:
                try:
                    resp_json = json.loads(cached_idem[0])
                except Exception:
                    resp_json = {"status": "idempotent_duplicate"}
                return {
                    **resp_json,
                    "isIdempotentDuplicate": True,
                    "idempotencyKey": idem_key,
                    "message": "Giao dịch webhook đã được xử lý an toàn trước đó (Idempotency Protected)."
                }

        # A. Xử lý webhook PayOS (SDK v2 `webhooks.verify` kèm fallback v1 `verifyPaymentWebhookData`)
        if payos_client and "data" in data and isinstance(data["data"], dict) and "orderCode" in data["data"]:
            try:
                if hasattr(payos_client, "webhooks") and hasattr(payos_client.webhooks, "verify"):
                    verified_data = payos_client.webhooks.verify(data)
                else:
                    verified_data = payos_client.verifyPaymentWebhookData(data)
                order_code_num = getattr(verified_data, "order_code", None)
                if order_code_num is None:
                    order_code_num = getattr(verified_data, "orderCode", None)
                if order_code_num is None and isinstance(verified_data, dict):
                    order_code_num = verified_data.get("order_code") or verified_data.get("orderCode")
                wh_amount = getattr(verified_data, "amount", None)
                if wh_amount is None and isinstance(verified_data, dict):
                    wh_amount = verified_data.get("amount")
                wh_code = str(
                    getattr(verified_data, "code", None)
                    or (verified_data.get("code") if isinstance(verified_data, dict) else "00")
                    or "00"
                )
                if wh_code != "00":
                    return {"status": "ignored", "message": f"Webhook PayOS mã {wh_code} không phải giao dịch thành công."}
                cursor.execute("SELECT * FROM orders WHERE payos_order_code = ?", (order_code_num,))
                order = cursor.fetchone()
                if order:
                    o = dict(order)
                    expected_amount = int(o.get("amount_vnd") or 0)
                    if wh_amount is not None and int(wh_amount) < expected_amount:
                        raise HTTPException(status_code=400, detail="Số tiền PayOS webhook không khớp đơn hàng.")
                    if o["status"] != "COMPLETED":
                        _activate_subscription(o, bank_ref=f"PAYOS_WEBHOOK_{order_code_num}")
                        print(f"[PAYOS WEBHOOK] Kích hoạt thành công đơn hàng #{o['order_code']}!")

                    resp = {"status": "success", "message": f"Duyệt thành công PayOS đơn #{order_code_num}"}
                    if idem_key:
                        cursor.execute("""
                            INSERT INTO webhook_idempotency_logs (idempotency_key, order_code, source, status, response_payload)
                            VALUES (?, ?, ?, ?, ?)
                            ON CONFLICT(idempotency_key) DO NOTHING
                        """, (idem_key, o["order_code"], "payos", "COMPLETED", json.dumps(resp)))
                        conn.commit()
                    return resp
            except HTTPException:
                raise
            except Exception as err:
                print(f"[PAYOS WEBHOOK WARNING] Xác thực webhook PayOS lỗi: {err}")
                raise HTTPException(status_code=401, detail="Chữ ký PayOS Webhook không hợp lệ.")

        # B. Xử lý webhook SePay / Casso (Fail-closed khi chưa cấu hình secret ở Production)
        webhook_secret = os.getenv("PAYMENT_WEBHOOK_SECRET", "").strip()
        allow_unverified = os.getenv("ALLOW_UNVERIFIED_WEBHOOK", "false").lower() == "true"
        if not webhook_secret:
            if not allow_unverified:
                raise HTTPException(
                    status_code=503,
                    detail="PAYMENT_WEBHOOK_SECRET chưa được cấu hình. Từ chối kích hoạt webhook tự động.",
                )
        else:
            provided_secret = (
                headers_lower.get("x-webhook-secret")
                or headers_lower.get("authorization", "").replace("Apikey ", "").strip()
            )
            if not provided_secret or not hmac.compare_digest(provided_secret, webhook_secret):
                raise HTTPException(status_code=401, detail="Webhook secret không hợp lệ.")

        content = str(data.get("content") or data.get("description") or data.get("transfer_content") or "")
        amount = int(data.get("transferAmount") or data.get("amount") or 0)

        match = re.search(r"QUIZGEN\s*(QZ\d+)", content, re.IGNORECASE)
        if not match:
            return {"status": "ignored", "message": "Nội dung chuyển khoản không chứa mã QuizGen hợp lệ."}

        order_code = match.group(1).upper()
        cursor.execute("SELECT * FROM orders WHERE order_code = ?", (order_code,))
        order = cursor.fetchone()

        if not order:
            return {"status": "not_found", "message": f"Không tìm thấy đơn hàng {order_code}."}

        o = dict(order)
        if o["status"] == "COMPLETED":
            return {"status": "already_completed", "message": "Đơn hàng đã được duyệt trước đó."}

        expected_amount = int(o.get("amount_vnd") or 0)
        if amount <= 0 or amount < expected_amount:
            raise HTTPException(
                status_code=400,
                detail=f"Số tiền chuyển khoản ({amount}đ) không đủ để kích hoạt đơn hàng ({expected_amount}đ)."
            )

        _activate_subscription(o, bank_ref=str(data.get("referenceCode") or data.get("id") or "WEBHOOK_MATCH"))
        resp = {"status": "success", "message": f"Đã duyệt tự động đơn hàng {order_code}."}

        if idem_key:
            try:
                cursor.execute("""
                    INSERT INTO webhook_idempotency_logs (idempotency_key, order_code, source, status, response_payload)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(idempotency_key) DO NOTHING
                """, (idem_key, order_code, "sepay_casso", "COMPLETED", json.dumps(resp)))
                conn.commit()
            except Exception as idem_err:
                print(f"[PAYMENT-WEBHOOK WARNING] Không thể ghi idempotency log: {idem_err}")
        return resp
    finally:
        conn.close()


@app.post("/webhook")
async def payment_webhook(request: Request):
    """
    Webhook tiếp nhận biến động số dư từ cổng thanh toán (PayOS / SePay / Casso).
    [SCRUM-99] Tích hợp cơ chế bảo vệ Idempotency chống trùng lặp callback.
    Khớp nội dung chuyển khoản cú pháp QUIZGEN QZxxxxx để duyệt tự động.
    """
    raw_bytes = await request.body()
    try:
        data = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Payload must be a JSON object")
        print(f"[PAYMENT-WEBHOOK] Received callback: {data}")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    headers_lower = {k.lower(): v for k, v in request.headers.items()}
    return await asyncio.to_thread(_process_payment_webhook_sync, data, headers_lower)

@app.get("/admin/revenue-breakdown")
def get_revenue_breakdown(_admin: Dict[str, str] = Depends(require_admin_actor)):
    """[SCRUM-99] Báo cáo chi tiết cơ cấu doanh thu theo gói cước, chỉ số AOV và xu hướng giao dịch."""
    conn = get_db_connection()
    cursor = conn.cursor()
    now_str = _utc_now_naive().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("""
        UPDATE orders 
        SET status = 'EXPIRED' 
        WHERE status = 'PENDING' AND expires_at IS NOT NULL AND expires_at < ?
    """, (now_str,))
    conn.commit()
    
    cursor.execute("""
        SELECT
            COUNT(*),
            COALESCE(SUM(CASE WHEN COALESCE(bank_reference, '') NOT LIKE 'ADMIN_%' THEN amount_vnd ELSE 0 END), 0),
            COALESCE(SUM(CASE WHEN COALESCE(bank_reference, '') NOT LIKE 'ADMIN_%' THEN 1 ELSE 0 END), 0)
        FROM orders WHERE status = 'COMPLETED'
    """)
    comp_row = cursor.fetchone()
    total_completed = comp_row[0] if comp_row else 0
    total_revenue = comp_row[1] if comp_row else 0
    paid_completed = comp_row[2] if comp_row else 0
    
    cursor.execute("SELECT COUNT(*) FROM orders")
    _ = cursor.fetchone()
    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'EXPIRED'")
    total_expired = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'PENDING'")
    total_pending = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM orders WHERE status = 'CANCELLED'")
    total_cancelled = cursor.fetchone()[0]
    
    aov = round(total_revenue / paid_completed, 2) if paid_completed > 0 else 0
    
    cursor.execute("""
        SELECT plan_code, plan_name, COUNT(*) as order_count,
               COALESCE(SUM(CASE WHEN COALESCE(bank_reference, '') NOT LIKE 'ADMIN_%' THEN amount_vnd ELSE 0 END), 0) as subtotal
        FROM orders WHERE status = 'COMPLETED'
        GROUP BY plan_code, plan_name
    """)
    by_plan = [
        {"planCode": r[0], "planName": r[1], "orderCount": r[2], "subtotalVnd": r[3]}
        for r in cursor.fetchall()
    ]
    
    cursor.execute("""
        SELECT DATE(paid_at) as pay_date, COUNT(*),
               COALESCE(SUM(CASE WHEN COALESCE(bank_reference, '') NOT LIKE 'ADMIN_%' THEN amount_vnd ELSE 0 END), 0)
        FROM orders WHERE status = 'COMPLETED' AND paid_at IS NOT NULL
        GROUP BY DATE(paid_at) ORDER BY pay_date DESC LIMIT 7
    """)
    daily_trends = [
        {"date": r[0], "orders": r[1], "revenueVnd": r[2]}
        for r in cursor.fetchall()
    ]
    conn.close()
    
    return {
        "status": "success",
        "totalRevenueVnd": total_revenue,
        "totalCompletedOrders": total_completed,
        "totalExpiredOrders": total_expired,
        "totalPendingOrders": total_pending,
        "totalCancelledOrders": total_cancelled,
        "averageOrderValueVnd": aov,
        "byPlan": by_plan,
        "dailyTrends": daily_trends
    }

@app.get(
    "/orders/history",
    tags=["quanta_tool"],
    description="Lấy lịch sử đơn hàng và giao dịch thanh toán của người dùng.",
)
def get_order_history(
    user_id: Optional[str] = None,
    email: Optional[str] = None,
    status: Optional[str] = None,
    actor: Dict[str, str] = Depends(require_actor),
):
    """Lịch sử giao dịch thanh toán kèm tự động quét hết hạn (EXPIRED) và lọc trạng thái."""
    is_admin = _is_admin_actor(actor)
    if not is_admin:
        if user_id or email:
            assert_owner_or_admin(actor, owner_user_id=user_id, owner_email=email)
        else:
            user_id = actor.get("user_id") or None
            email = actor.get("email") or None
            if not user_id and not email:
                raise HTTPException(status_code=403, detail="Không xác định được tài khoản xem lịch sử đơn hàng.")

    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Tự động cập nhật các đơn PENDING đã quá 15 phút sang EXPIRED (UTC chuẩn)
    now_str = _utc_now_naive().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("""
        UPDATE orders 
        SET status = 'EXPIRED' 
        WHERE status = 'PENDING' AND expires_at IS NOT NULL AND expires_at < ?
    """, (now_str,))
    conn.commit()

    query = "SELECT * FROM orders WHERE 1=1"
    params = []
    clean_email = email.strip().lower() if email else None
    clean_uid = user_id.strip() if user_id else None

    # Bảo vệ quyền riêng tư: Nếu có user_id hoặc email thì lấy đủ đơn trên cả base ID lẫn scoped ID (__staff / __stu)
    if clean_uid or clean_email:
        _, cand_uids, _ = resolve_canonical_account_ids(
            clean_uid,
            email=clean_email,
            auth_db_path=AUTH_DB_PATH,
            database_url=DATABASE_URL,
        )
        valid_uids = [u for u in cand_uids if u]
        if valid_uids and clean_email:
            ph_u = ",".join("?" for _ in valid_uids)
            query += f" AND (user_id IN ({ph_u}) OR LOWER(user_email) = ?)"
            params.extend(valid_uids)
            params.append(clean_email)
        elif valid_uids:
            ph_u = ",".join("?" for _ in valid_uids)
            query += f" AND user_id IN ({ph_u})"
            params.extend(valid_uids)
        elif clean_email:
            query += " AND LOWER(user_email) = ?"
            params.append(clean_email)

    if status and status.upper() != "ALL":
        query += " AND status = ?"
        params.append(status.upper())
    query += " ORDER BY created_at DESC LIMIT 100"

    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return {"orders": [dict(r) for r in rows]}
