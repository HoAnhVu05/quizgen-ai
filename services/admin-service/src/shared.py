import os
import sys
import time
import threading
from typing import Optional, Dict, Any, List
from pydantic import BaseModel
from sqlalchemy import select

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from shared.db_compat import open_db_connection, is_postgres_active  # noqa: E402
from .database import engine, Base, SessionLocal, DATABASE_URL  # noqa: E402
from .models import AdminAuditLogDB, AdminConfigDB, AdminCopilotMessageDB  # noqa: E402

Base.metadata.create_all(bind=engine)

# Đường dẫn CSDL thực tế của các vi dịch vụ
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
AUTH_DB_PATH = os.path.join(BASE_DIR, "auth-service", "data", "auth.db")
DOC_DB_PATH = os.path.join(BASE_DIR, "document-service", "data", "documents.db")
EXAM_DB_PATH = os.path.join(BASE_DIR, "exam-service", "data", "exam.db")
PAYMENT_DB_PATH = os.path.join(BASE_DIR, "payment-service", "data", "payment.db")
AI_DB_PATH = os.path.join(BASE_DIR, "ai-service", "data", "ai.db")
RAG_DB_PATH = os.path.join(BASE_DIR, "rag-service", "data", "rag.db")
SUPPORT_DB_PATH = os.path.join(BASE_DIR, "support-service", "data", "support.db")

# [SCRUM-99] In-memory TTL Caching Layer cho các tác vụ phân tích nặng
_ANALYTICS_CACHE: Dict[str, Dict[str, Any]] = {}
_CACHE_LOCK = threading.Lock()
ANALYTICS_CACHE_TTL = 30  # 30 giây TTL

def get_from_analytics_cache(key: str) -> Optional[Any]:
    with _CACHE_LOCK:
        if key in _ANALYTICS_CACHE:
            entry = _ANALYTICS_CACHE[key]
            if time.time() - entry["timestamp"] < ANALYTICS_CACHE_TTL:
                return entry["data"]
            del _ANALYTICS_CACHE[key]
    return None

def set_to_analytics_cache(key: str, data: Any):
    with _CACHE_LOCK:
        _ANALYTICS_CACHE[key] = {
            "timestamp": time.time(),
            "data": data
        }

def clear_analytics_cache() -> int:
    with _CACHE_LOCK:
        cleared = len(_ANALYTICS_CACHE)
        _ANALYTICS_CACHE.clear()
        return cleared

def get_auth_connection():
    return open_db_connection(AUTH_DB_PATH, search_path="auth,admin,public", database_url=DATABASE_URL)

def get_doc_connection():
    return open_db_connection(DOC_DB_PATH, search_path="documents,social,auth,public", database_url=DATABASE_URL, readonly=True)

def get_exam_connection():
    return open_db_connection(EXAM_DB_PATH, search_path="exams,public", database_url=DATABASE_URL, readonly=True)

def get_payment_connection():
    return open_db_connection(PAYMENT_DB_PATH, search_path="payments,auth,public", database_url=DATABASE_URL, readonly=True)

def get_ai_connection():
    return open_db_connection(AI_DB_PATH, search_path="ai,public", database_url=DATABASE_URL, readonly=True)

def get_rag_connection():
    return open_db_connection(RAG_DB_PATH, search_path="rag,public", database_url=DATABASE_URL, readonly=True)

def get_support_connection():
    return open_db_connection(SUPPORT_DB_PATH, search_path="support,public", database_url=DATABASE_URL, readonly=True)

ROOT_ADMIN_EMAIL = "quizgen.ai.team@gmail.com"

SERVICES_CONFIG = [
    {"name": "API Gateway", "port": 8000, "role": "Cổng định tuyến tập trung & Reverse Proxy", "technology": "FastAPI, Uvicorn"},
    {"name": "Auth Service", "port": 8001, "role": "Xác thực đa vai trò, Bcrypt & JWT Access/Refresh", "technology": "FastAPI, PostgreSQL, Bcrypt"},
    {"name": "Document Service", "port": 8002, "role": "Trích xuất giáo trình PDF/DOCX & Lọc nhiễu Noise Filter", "technology": "PyMuPDF, python-docx"},
    {"name": "RAG Service", "port": 8003, "role": "Vector Search, MMR Diversity Re-rank & SLA Window", "technology": "E5 Đa ngữ INT8, PostgreSQL"},
    {"name": "AI Service", "port": 8004, "role": "Sinh câu hỏi ma trận Bloom, Prompt Engineering (Zero Mock)", "technology": "Google Gemini API"},
    {"name": "Exam Service", "port": 8005, "role": "Trộn 4 mã đề, Đóng gói xuất Word DOCX / PDF OMR", "technology": "FastAPI, python-docx, ReportLab"},
    {"name": "Admin Service", "port": 8006, "role": "Quản trị RBAC, Giám sát 10 Services & Khóa/Mở khóa tài khoản", "technology": "FastAPI, PostgreSQL, SQLAlchemy"},
    {"name": "Payment Service", "port": 8007, "role": "Quản lý Gói cước, Sinh mã VietQR MB Bank & Kích hoạt tự động", "technology": "FastAPI, PostgreSQL, PayOS SDK"},
    {"name": "Support Service", "port": 8008, "role": "Quản trị Ticket Hỗ trợ, SLA Tracking & Cẩm nang FAQ", "technology": "FastAPI, PostgreSQL"},
    {"name": "Student Service", "port": 8009, "role": "Quản lý Lớp học tập HS/SV, Thi thử SEB & Trợ lý AI Học tập", "technology": "FastAPI, PostgreSQL, Gemini"},
]

_SERVICE_ENV_MAP = {
    8000: ("API_GATEWAY_URL", "http://api-gateway:8000"),
    8001: ("AUTH_SERVICE_URL", "http://auth-service:8001"),
    8002: ("DOCUMENT_SERVICE_URL", "http://document-service:8002"),
    8003: ("RAG_SERVICE_URL", "http://rag-service:8003"),
    8004: ("AI_SERVICE_URL", "http://ai-service:8004"),
    8005: ("EXAM_SERVICE_URL", "http://exam-service:8005"),
    8006: ("ADMIN_SERVICE_URL", "http://admin-service:8006"),
    8007: ("PAYMENT_SERVICE_URL", "http://payment-service:8007"),
    8008: ("SUPPORT_SERVICE_URL", "http://support-service:8008"),
    8009: ("STUDENT_SERVICE_URL", "http://student-service:8009"),
}


def resolve_service_base_url(port: int) -> str:
    """Trả về URL nội bộ của microservice tương thích cả Docker Compose lẫn chạy local."""
    env_key, docker_default = _SERVICE_ENV_MAP.get(port, ("", f"http://127.0.0.1:{port}"))
    explicit = os.getenv(env_key, "").strip().rstrip("/") if env_key else ""
    if explicit:
        return explicit
    if os.path.exists("/.dockerenv"):
        return docker_default
    return f"http://127.0.0.1:{port}"

# ─── Pydantic Schemas ────────────────────────────────────────────────────────
class LockUserRequest(BaseModel):
    lock_type: str = "temporary"  # 'temporary' | 'permanent'
    lock_reason: str
    locked_until: Optional[str] = None  # ISO format string or datetime string

class UpdateUserRoleRequest(BaseModel):
    role: str  # 'admin' | 'head_of_department' | 'lecturer'
    actor_email: Optional[str] = None

class CreateUserRequest(BaseModel):
    email: str
    full_name: str
    academic_title: Optional[str] = "TS."
    university: Optional[str] = "Trường Đại học Giao thông Vận tải TP.HCM (UTH)"
    department: Optional[str] = "Khoa Công nghệ Thông tin"
    role: Optional[str] = "lecturer"
    password: Optional[str] = "Admin@123456"
    actor_email: Optional[str] = None

class UpdatePinRequest(BaseModel):
    current_pin: str
    new_pin: str

class VerifyPinRequest(BaseModel):
    pin: str

class CreateAuditLogRequest(BaseModel):
    actor_email: Optional[str] = None
    action: str
    detail: str
    severity: Optional[str] = "info"

class UpdateThemeRequest(BaseModel):
    theme_id: str
    actor_email: Optional[str] = None

class UpdateBrandingRequest(BaseModel):
    brand_logo_url: Optional[str] = None
    quanta_logo_url: Optional[str] = None
    quanta_logo_size: Optional[int] = None
    actor_email: Optional[str] = None

class UpdateShowcaseSlidesRequest(BaseModel):
    slides: Optional[List[Dict[str, Any]]] = None
    actor_email: Optional[str] = None

class GrantPlanRequest(BaseModel):
    plan_tier: str = "pro"  # 'free' | 'standard' | 'pro' | 'enterprise'
    duration_days: int = 30  # 0 means permanent
    custom_quota_exams: Optional[int] = 100
    custom_quota_storage_mb: Optional[int] = 2048
    reason: Optional[str] = "Admin cấp đặc quyền"
    actor_email: Optional[str] = None

class BulkGrantPlanRequest(BaseModel):
    user_ids: List[str]
    plan_tier: str = "PRO_MONTH"
    duration_days: int = 30
    custom_quota_exams: Optional[int] = 100
    custom_quota_storage_mb: Optional[int] = 2048
    reason: Optional[str] = "Cấp gói hàng loạt cho Giảng viên"
    actor_email: Optional[str] = None

class BulkLockUsersRequest(BaseModel):
    user_ids: List[str]
    lock_type: str = "temporary"  # 'temporary' | 'permanent'
    lock_reason: str = "Tạm khóa hàng loạt bởi Quản trị viên"
    locked_until: Optional[str] = None
    actor_email: Optional[str] = None

class BulkUnlockUsersRequest(BaseModel):
    user_ids: List[str]
    actor_email: Optional[str] = None

class ImportUserItem(BaseModel):
    email: str
    full_name: str
    academic_title: Optional[str] = "TS."
    university: Optional[str] = "Trường Đại học Giao thông Vận tải TP.HCM (UTH)"
    department: Optional[str] = "Khoa Công nghệ Thông tin"
    role: Optional[str] = "lecturer"
    plan_tier: Optional[str] = "FREE"
    password: Optional[str] = None

class ImportUsersBatchRequest(BaseModel):
    users: List[ImportUserItem]
    default_password: Optional[str] = "Admin@123456"
    default_plan_tier: Optional[str] = "FREE"
    actor_email: Optional[str] = None

class AdminResetPasswordRequest(BaseModel):
    new_password: str
    revoke_other_sessions: bool = True
    actor_email: Optional[str] = None
    current_refresh_token: Optional[str] = None

# ─── Khởi tạo cấu hình mặc định (Seed Config) ───────────────────────────────
def init_admin_config():
    db = SessionLocal()
    try:
        pin_config = db.execute(select(AdminConfigDB).filter_by(key="admin_2fa_pin")).scalar_one_or_none()
        if not pin_config:
            db.add(AdminConfigDB(key="admin_2fa_pin", value="246810", description="Mã 2FA PIN Quản trị viên"))
            db.commit()

        theme_cfg = db.execute(select(AdminConfigDB).filter_by(key="system_active_theme")).scalar_one_or_none()
        if not theme_cfg:
            db.add(AdminConfigDB(key="system_active_theme", value="default", description="Chủ đề hệ thống toàn trường"))
            db.commit()

        has_logs = db.query(AdminAuditLogDB).count() > 0
        if not has_logs:
            db.add(AdminAuditLogDB(
                actor_email="quizgen.ai.team@gmail.com",
                action="ADMIN_SERVICE_STARTUP",
                detail="Khởi tạo vi dịch vụ Quản trị Hệ thống (Admin Service) với dữ liệu CSDL thực tế 100%.",
                severity="info",
                ip_address="127.0.0.1 (Local Mesh)"
            ))
            db.commit()
    finally:
        db.close()

init_admin_config()

def init_database_views():
    """Tạo hoặc đồng bộ Views phân tích dữ liệu phục vụ Admin Portal [SCRUM-94/SCRUM-96]"""
    try:
        e_conn = open_db_connection(EXAM_DB_PATH, search_path="exams,public", database_url=DATABASE_URL)
        if e_conn:
            with e_conn:
                view_prefix = "CREATE OR REPLACE VIEW" if is_postgres_active(DATABASE_URL) else "CREATE VIEW IF NOT EXISTS"
                e_conn.execute(f"""
                    {view_prefix} v_bloom_distribution_stats AS
                    SELECT 
                        document_id,
                        COUNT(id) AS total_questions,
                        COUNT(CASE WHEN bloom_level IN ('Nhận biết', 'REMEMBER') THEN 1 END) AS remember_count,
                        COUNT(CASE WHEN bloom_level IN ('Thông hiểu', 'UNDERSTAND') THEN 1 END) AS understand_count,
                        COUNT(CASE WHEN bloom_level IN ('Vận dụng', 'APPLY') THEN 1 END) AS apply_count,
                        COUNT(CASE WHEN bloom_level IN ('Phân tích', 'ANALYZE') THEN 1 END) AS analyze_count
                    FROM questions
                    GROUP BY document_id;
                """)
    except Exception as e:
        print(f"[ADMIN VIEWS] Warning creating exam views: {e}")

init_database_views()

