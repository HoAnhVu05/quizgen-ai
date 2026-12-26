import asyncio
import os
import re
import sys
import time
import threading
import uuid
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any

from fastapi import FastAPI, Depends, HTTPException, Query, Header, Request, status, UploadFile, File, Form
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy import or_, desc, func

from .database import engine, Base, get_db, SessionLocal
from .models import (
    SupportFAQCategory,
    SupportFAQArticle,
    SupportTicket,
    SupportTicketMessage,
    SupportAttachment,
    SupportFeedback,
    utc_now
)
from .schemas import (
    TicketCreateRequest,
    AccountUnlockTicketRequest,
    TicketMessageCreateRequest,
    TicketStatusUpdateRequest,
    FeedbackCreateRequest,
    FeedbackResponse,
    TicketResponse,
    TicketDetailResponse,
    MessageResponse,
    AttachmentResponse,
    FAQCategoryResponse,
    FAQArticleResponse,
    FAQArticleCreateRequest,
    FAQVoteRequest,
    AutoSuggestRequest,
    AutoSuggestResponse,
    SuggestedArticle,
    SupportMetricsResponse
)
from .seed import seed_default_knowledge_base

# Thư mục lưu trữ tệp đính kèm học thuật & ảnh chụp lỗi
ATTACHMENTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "support_attachments"))
os.makedirs(ATTACHMENTS_DIR, exist_ok=True)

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

def _is_trusted_gateway_secret(secret_val: Optional[str]) -> bool:
    expected = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if not expected:
        return os.getenv("ENVIRONMENT", "development").strip().lower() not in ("production", "prod")
    if not secret_val:
        return False
    import hmac
    return hmac.compare_digest(secret_val.strip(), expected)


def _decode_support_jwt(raw_token: str) -> Optional[Dict[str, str]]:
    import base64
    import hashlib
    import hmac
    import json
    tok = (raw_token or "").strip()
    if not tok or tok.startswith("mock-jwt-"):
        return None
    secret = os.getenv("SECRET_KEY", "quizgen-super-secret-academic-key-2026")
    try:
        parts = tok.split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        hdr = json.loads(base64.urlsafe_b64decode(header_b64 + "=" * (-len(header_b64) % 4)).decode("utf-8"))
        if str(hdr.get("alg") or "").upper() != "HS256":
            return None
        expected = hmac.new(secret.encode("utf-8"), f"{header_b64}.{payload_b64}".encode("utf-8"), hashlib.sha256).digest()
        actual = base64.urlsafe_b64decode(sig_b64 + "=" * (-len(sig_b64) % 4))
        if not hmac.compare_digest(expected, actual):
            return None
        payload = json.loads(base64.urlsafe_b64decode(payload_b64 + "=" * (-len(payload_b64) % 4)).decode("utf-8"))
        exp = payload.get("exp")
        if exp is not None and int(time.time()) > int(exp):
            return None
        uid = str(payload.get("account_id") or payload.get("id") or payload.get("user_id") or payload.get("sub") or "").strip()
        email = str(payload.get("email") or (payload.get("sub") if "@" in str(payload.get("sub") or "") else "") or "").strip().lower()
        role = str(payload.get("role") or "LECTURER").strip().upper()
        if email == "quizgen.ai.team@gmail.com" or role in ("ADMIN", "SUPER_ADMIN"):
            role = "ADMIN"
        tier = str(payload.get("plan_tier") or "FREE").strip().upper()
        if uid or email:
            return {"user_id": uid, "email": email, "role": role, "tier": tier}
    except Exception:
        return None
    return None


def get_current_user_context(
    authorization: Optional[str] = Header(None),
    token: Optional[str] = Query(None),
    x_user_id: Optional[str] = Header(None),
    x_user_email: Optional[str] = Header(None),
    x_user_role: Optional[str] = Header("LECTURER"),
    x_user_tier: Optional[str] = Header("FREE"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
) -> Dict[str, str]:
    """Xác thực caller qua Bearer JWT (hoặc ?token= cho <img>) hoặc trusted Gateway headers (chặn usr-guest-001)."""
    raw_jwt = ""
    if authorization:
        s = authorization.strip()
        raw_jwt = s[7:].strip() if s.lower().startswith("bearer ") else s
    elif token:
        raw_jwt = token.strip()

    if raw_jwt:
        decoded = _decode_support_jwt(raw_jwt)
        if not decoded:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token xác thực không hợp lệ hoặc đã hết hạn.",
            )
        return decoded

    trusted = _is_trusted_gateway_secret(x_internal_gateway_secret)
    uid = (x_user_id or "").strip()
    email = (x_user_email or "").strip()
    if trusted and (uid or email):
        role = (x_user_role or "LECTURER").strip().upper()
        if email.lower() == "quizgen.ai.team@gmail.com" or role in ("ADMIN", "SUPER_ADMIN"):
            role = "ADMIN"
        tier = (x_user_tier or "FREE").strip().upper()
        return {"user_id": uid, "email": email, "role": role, "tier": tier}

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Yêu cầu xác thực tài khoản để truy cập trung tâm hỗ trợ.",
    )

def is_overdue(dt: Optional[datetime], cur_now: datetime) -> bool:
    """So sánh an toàn giữa 2 datetime bất kể naive hay timezone-aware"""
    if not dt:
        return False
    dt_cmp = dt.replace(tzinfo=None) if getattr(dt, "tzinfo", None) else dt
    now_cmp = cur_now.replace(tzinfo=None) if getattr(cur_now, "tzinfo", None) else cur_now
    return now_cmp > dt_cmp

def calculate_sla_deadlines(tier: str, created_at: datetime):
    """Tính toán thời hạn SLA phản hồi và giải quyết dựa trên hạng gói cước"""
    tier = tier.upper()
    created_naive = created_at.replace(tzinfo=None) if getattr(created_at, "tzinfo", None) else created_at
    if tier == "ENTERPRISE":
        first_response = created_naive + timedelta(hours=1)
        resolution = created_naive + timedelta(hours=4)
    elif tier.startswith("PRO"):
        first_response = created_naive + timedelta(hours=4)
        resolution = created_naive + timedelta(hours=12)
    else: # FREE
        first_response = created_naive + timedelta(hours=24)
        resolution = created_naive + timedelta(hours=48)
    return first_response, resolution

def generate_ticket_code() -> str:
    """Sinh mã ticket dạng TK-2026-XXXXX"""
    rand_num = secrets.randbelow(90000) + 10000
    return f"TK-2026-{rand_num}"


# --- HEALTH CHECK ---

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
            "support-analytics"
        ]
    }


_UNLOCK_RL_LOCK = threading.Lock()
_UNLOCK_RL_BUCKETS: Dict[str, List[float]] = {}
_AUTH_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "auth-service", "data", "auth.db"))
_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def _check_unlock_rate_limit(key: str, limit: int = 3, window_sec: int = 900) -> bool:
    now_ts = time.time()
    with _UNLOCK_RL_LOCK:
        stamps = [t for t in _UNLOCK_RL_BUCKETS.get(key, []) if (now_ts - t) < window_sec]
        if len(stamps) >= limit:
            _UNLOCK_RL_BUCKETS[key] = stamps
            return False
        stamps.append(now_ts)
        _UNLOCK_RL_BUCKETS[key] = stamps
        if len(_UNLOCK_RL_BUCKETS) > 2000:
            _UNLOCK_RL_BUCKETS.clear()
        return True


def _lookup_locked_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
    from shared.db_compat import open_db_connection

    conn = open_db_connection(_AUTH_DB_PATH, search_path="auth,public", readonly=True, timeout=4.0)
    if not conn:
        return None
    try:
        row = conn.execute(
            "SELECT id, email, full_name, role, plan_tier, status, is_active, lock_reason, locked_until FROM users WHERE LOWER(email) = LOWER(?)",
            (email.strip(),),
        ).fetchone()
        if not row:
            return None
        return {
            "id": str(row["id"]),
            "email": str(row["email"] or email.strip()),
            "name": str(row["full_name"] or email.split("@")[0]),
            "role": str(row["role"] or "LECTURER").upper(),
            "tier": str(row["plan_tier"] or "FREE").upper(),
            "status": str(row["status"] or "active").lower(),
            "is_active": bool(row["is_active"]),
            "lock_reason": row["lock_reason"] or "",
            "locked_until": str(row["locked_until"] or ""),
        }
    finally:
        conn.close()


# --- TICKET MANAGEMENT ENDPOINTS ---

@app.post("/tickets/account-unlock-request", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
def create_account_unlock_ticket(
    payload: AccountUnlockTicketRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Cho phép người dùng bị khóa gửi phiếu hỗ trợ mở khóa ngay từ màn hình đăng nhập (có giới hạn tần suất)."""
    clean_email = (payload.email or "").strip().lower()
    if "@" not in clean_email or len(clean_email) < 5:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Địa chỉ email không hợp lệ.")

    client_ip = request.client.host if request.client else "unknown"
    if not _check_unlock_rate_limit(f"ip:{client_ip}", limit=5, window_sec=900) or not _check_unlock_rate_limit(f"email:{clean_email}", limit=3, window_sec=900):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Bạn vừa gửi yêu cầu mở khóa quá nhiều lần. Vui lòng đợi ít phút trước khi gửi lại.",
        )

    locked_user = _lookup_locked_user_by_email(clean_email)
    if not locked_user or (locked_user["status"] != "locked" and locked_user["is_active"]):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tài khoản này không ở trạng thái bị khóa hoặc chưa đăng ký trên hệ thống.",
        )

    now = utc_now()
    cutoff = now - timedelta(hours=6)
    existing_open = (
        db.query(SupportTicket)
        .filter(
            SupportTicket.user_id == locked_user["id"],
            SupportTicket.category == "ACCOUNT_UNLOCK",
            SupportTicket.status.in_(["OPEN", "IN_PROGRESS", "WAITING_USER"]),
            SupportTicket.created_at >= cutoff,
        )
        .order_by(desc(SupportTicket.created_at))
        .first()
    )
    if existing_open:
        follow_msg = SupportTicketMessage(
            ticket_id=existing_open.id,
            sender_id=locked_user["id"],
            sender_name=locked_user["name"],
            sender_role="USER",
            message_body=f"[Bổ sung giải trình mở khóa]\n{payload.reason.strip()}",
            is_internal_note=False,
            created_at=now,
        )
        existing_open.updated_at = now
        db.add(follow_msg)
        db.commit()
        db.refresh(existing_open)
        return existing_open

    tier_norm = "ENTERPRISE" if "ENTERPRISE" in locked_user["tier"] else ("PRO" if "PRO" in locked_user["tier"] else "FREE")
    first_due, res_due = calculate_sla_deadlines(tier_norm, now)
    subj = (payload.subject or "").strip() or f"Yêu cầu xem xét mở khóa tài khoản ({clean_email})"
    desc_text = (
        f"Email tài khoản: {clean_email}\n"
        f"Lý do khóa hiện tại: {locked_user['lock_reason'] or 'Không rõ'}\n"
        f"Mở khóa dự kiến: {locked_user['locked_until'] or 'Chờ Admin duyệt'}\n\n"
        f"Giải trình từ người dùng:\n{payload.reason.strip()}"
    )

    ticket = SupportTicket(
        ticket_code=generate_ticket_code(),
        user_id=locked_user["id"],
        user_email=clean_email,
        user_role=locked_user["role"],
        user_tier=tier_norm,
        category="ACCOUNT_UNLOCK",
        priority="HIGH",
        status="OPEN",
        subject=subj[:255],
        description=desc_text,
        error_context_json=payload.error_context_json,
        sla_first_response_due=first_due,
        sla_resolution_due=res_due,
        created_at=now,
        updated_at=now,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    first_message = SupportTicketMessage(
        ticket_id=ticket.id,
        sender_id=locked_user["id"],
        sender_name=locked_user["name"],
        sender_role="USER",
        message_body=desc_text,
        is_internal_note=False,
        created_at=now,
    )
    db.add(first_message)
    db.commit()
    return ticket


@app.post(
    "/tickets",
    response_model=TicketResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["quanta_tool"],
    description="Tạo phiếu hỗ trợ kỹ thuật mới cho giảng viên kèm tính toán SLA tự động.",
)
def create_ticket(
    payload: TicketCreateRequest,
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context)
):
    """Khởi tạo một ticket hỗ trợ mới kèm tính toán SLA tự động"""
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
        updated_at=now
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)

    # Tự động tạo tin nhắn đầu tiên từ mô tả của người dùng
    first_message = SupportTicketMessage(
        ticket_id=ticket.id,
        sender_id=user["user_id"],
        sender_name=user["email"].split("@")[0],
        sender_role="USER",
        message_body=payload.description,
        is_internal_note=False,
        created_at=now
    )
    db.add(first_message)
    db.commit()

    return ticket

@app.get(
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
    user: Dict[str, str] = Depends(get_current_user_context)
):
    """Lấy danh sách tickets có hỗ trợ tìm kiếm và lọc đa tiêu chí"""
    query = db.query(SupportTicket)

    is_admin = user["role"] in ["ADMIN", "SUPER_ADMIN"] or user["email"].lower() == "quizgen.ai.team@gmail.com"
    if not is_admin:
        # Giảng viên chỉ xem ticket của chính mình (khớp user_id HOẶC user_email)
        query = query.filter(
            or_(
                SupportTicket.user_id == user["user_id"],
                SupportTicket.user_email == user["email"],
                SupportTicket.user_email == user["email"].lower()
            )
        )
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
        query = query.filter(
            or_(
                SupportTicket.subject.ilike(search_fmt),
                SupportTicket.ticket_code.ilike(search_fmt),
                SupportTicket.description.ilike(search_fmt)
            )
        )

    # Kiểm tra SLA breach trong lúc truy vấn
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

@app.get(
    "/tickets/{ticket_id}",
    response_model=TicketDetailResponse,
    tags=["quanta_tool"],
    description="Xem chi tiết phiếu hỗ trợ cùng toàn bộ hội thoại và đánh giá.",
)
def get_ticket_detail(
    ticket_id: str,
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context)
):
    """Lấy chi tiết một ticket kèm toàn bộ luồng hội thoại và feedback"""
    ticket = db.query(SupportTicket).filter(
        or_(SupportTicket.id == ticket_id, SupportTicket.ticket_code == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Không tìm thấy ticket yêu cầu.")

    is_admin = user["role"] in ["ADMIN", "SUPER_ADMIN"] or user["email"].lower() == "quizgen.ai.team@gmail.com"
    if not is_admin and ticket.user_id != user["user_id"] and ticket.user_email.lower() != user["email"].lower():
        raise HTTPException(status_code=403, detail="Bạn không có quyền xem ticket này.")

    # Lọc bỏ tin nhắn nội bộ nếu người xem là user thông thường
    visible_messages = []
    for msg in ticket.messages:
        if msg.is_internal_note and not is_admin:
            continue
        visible_messages.append(msg)

    # Tạo response thủ công để gắn danh sách tin nhắn đã lọc
    from urllib.parse import quote as _url_quote
    res = TicketDetailResponse.model_validate(ticket)
    parsed_messages = []
    for m in visible_messages:
        m_res = MessageResponse.model_validate(m)
        for att in m_res.attachments or []:
            att.file_url = f"/api/v1/support/attachments/{_url_quote(att.file_name, safe='')}"
        parsed_messages.append(m_res)
    res.messages = parsed_messages

    # Gắn URL cho các tệp đính kèm cấp ticket
    for att in res.attachments:
        att.file_url = f"/api/v1/support/attachments/{_url_quote(att.file_name, safe='')}"

    res.title = ticket.subject
    res.user_plan_tier = ticket.user_tier
    return res

@app.post(
    "/tickets/{ticket_id}/messages",
    response_model=MessageResponse,
    tags=["quanta_tool"],
    description="Gửi tin nhắn phản hồi mới vào phiếu hỗ trợ hiện tại.",
)
def add_ticket_message(
    ticket_id: str,
    payload: TicketMessageCreateRequest,
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context)
):
    """Gửi phản hồi mới vào luồng đối thoại của ticket"""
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
        created_at=now
    )
    db.add(msg)

    # Mọi phản hồi public từ Admin trên phiếu mở đều chuyển WAITING_USER; User phản hồi trên WAITING_USER/RESOLVED -> IN_PROGRESS
    if is_admin and not is_internal:
        if not ticket.first_responded_at:
            ticket.first_responded_at = now
        if ticket.status in ("OPEN", "IN_PROGRESS", "WAITING_USER"):
            ticket.status = "WAITING_USER"
    elif not is_admin:
        if ticket.status in ("WAITING_USER", "RESOLVED"):
            ticket.status = "IN_PROGRESS"

    ticket.updated_at = now
    db.commit()
    db.refresh(msg)
    msg.content = msg.message_body
    return msg

def _write_bytes_sync(path: str, data: bytes) -> None:
    with open(path, "wb") as f:
        f.write(data)


def _sanitize_upload_filename(raw_name: str) -> str:
    """Chuẩn hóa tên tệp tải lên về ký tự ASCII an toàn để URL ảnh không bị lỗi khoảng trắng / ký tự đặc biệt."""
    import unicodedata
    base = os.path.basename(raw_name or "attachment").strip()
    stem, ext = os.path.splitext(base)
    norm_stem = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii")
    clean_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", norm_stem).strip("._-") or "attachment"
    clean_ext = re.sub(r"[^A-Za-z0-9.]+", "", ext.lower())[:12]
    return f"{clean_stem[:80]}{clean_ext}"


_MAX_ATTACHMENT_BYTES = 10 * 1024 * 1024  # 10 MB
_ALLOWED_ATTACHMENT_EXTS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".txt", ".zip", ".mp3", ".wav", ".ogg", ".m4a", ".webm",
}
_BLOCKED_ATTACHMENT_MIMES = {
    "text/html", "application/xhtml+xml", "image/svg+xml",
    "application/javascript", "text/javascript", "application/x-msdownload", "application/x-sh",
}


def _is_ticket_owner_or_admin(ticket: SupportTicket, user: Dict[str, str]) -> bool:
    is_admin = user["role"] in ["ADMIN", "SUPER_ADMIN"] or user["email"].lower() == "quizgen.ai.team@gmail.com"
    if is_admin:
        return True
    uid = (user.get("user_id") or "").strip()
    email = (user.get("email") or "").strip().lower()
    if uid and ticket.user_id and ticket.user_id == uid:
        return True
    if email and ticket.user_email and ticket.user_email.lower() == email:
        return True
    return False


@app.post("/tickets/{ticket_id}/attachments", response_model=List[AttachmentResponse])
async def upload_ticket_attachments(
    ticket_id: str,
    files: List[UploadFile] = File(...),
    message_id: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context)
):
    """Tải lên một hoặc nhiều tệp đính kèm (kiểm tra quyền sở hữu, giới hạn 10MB, allowlist loại file)."""
    from urllib.parse import quote as _url_quote
    ticket = db.query(SupportTicket).filter(
        or_(SupportTicket.id == ticket_id, SupportTicket.ticket_code == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket không tồn tại.")
    if not _is_ticket_owner_or_admin(ticket, user):
        raise HTTPException(status_code=403, detail="Bạn không có quyền tải tệp đính kèm lên phiếu hỗ trợ này.")
    if ticket.status in ("CLOSED", "CANCELLED"):
        raise HTTPException(status_code=400, detail="Ticket đã đóng, không thể tải thêm tệp đính kèm.")

    saved_attachments = []
    now = utc_now()
    for file in files:
        safe_name = _sanitize_upload_filename(file.filename or "attachment")
        ext = os.path.splitext(safe_name)[1].lower()
        mime = (file.content_type or "application/octet-stream").strip().lower()
        if ext not in _ALLOWED_ATTACHMENT_EXTS or mime in _BLOCKED_ATTACHMENT_MIMES:
            raise HTTPException(
                status_code=400,
                detail=f"Định dạng tệp '{ext or mime}' không được phép tải lên.",
            )

        chunks: List[bytes] = []
        total_read = 0
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            total_read += len(chunk)
            if total_read > _MAX_ATTACHMENT_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail="Dung lượng tệp đính kèm vượt quá giới hạn 10 MB.",
                )
            chunks.append(chunk)
        content = b"".join(chunks)

        unique_file_name = f"{int(datetime.now(timezone.utc).timestamp()*1000)}_{uuid.uuid4().hex[:6]}_{safe_name}"
        target_path = os.path.join(ATTACHMENTS_DIR, unique_file_name)
        await asyncio.to_thread(_write_bytes_sync, target_path, content)

        att = SupportAttachment(
            ticket_id=ticket.id,
            message_id=message_id,
            file_name=unique_file_name,
            file_size_bytes=total_read,
            mime_type=mime,
            file_path=target_path,
            created_at=now
        )
        db.add(att)
        db.flush()

        att_res = AttachmentResponse.model_validate(att)
        att_res.file_url = f"/api/v1/support/attachments/{_url_quote(unique_file_name, safe='')}"
        saved_attachments.append(att_res)

    ticket.updated_at = now
    db.commit()
    return saved_attachments

@app.get("/attachments/{file_name}")
def get_attachment_file(
    file_name: str,
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context),
):
    """Tải hoặc xem trực tiếp tệp đính kèm (bắt buộc xác thực & đúng chủ phiếu hoặc Admin)."""
    import mimetypes
    from urllib.parse import unquote as _url_unquote
    decoded_name = _url_unquote(file_name or "").strip()
    if (
        not decoded_name
        or "/" in decoded_name
        or "\\" in decoded_name
        or ".." in decoded_name
        or any(ord(ch) < 32 for ch in decoded_name)
    ):
        raise HTTPException(status_code=400, detail="Tên tệp đính kèm không hợp lệ.")
    safe_name = os.path.basename(decoded_name)
    if not safe_name or safe_name in {".", ".."}:
        raise HTTPException(status_code=400, detail="Tên tệp đính kèm không hợp lệ.")

    att_row = db.query(SupportAttachment).filter(SupportAttachment.file_name == safe_name).first()
    if att_row:
        ticket = db.query(SupportTicket).filter(SupportTicket.id == att_row.ticket_id).first()
        if ticket and not _is_ticket_owner_or_admin(ticket, user):
            raise HTTPException(status_code=403, detail="Bạn không có quyền truy cập tệp đính kèm của phiếu khác.")
    elif not (user["role"] in ["ADMIN", "SUPER_ADMIN"] or user["email"].lower() == "quizgen.ai.team@gmail.com"):
        raise HTTPException(status_code=403, detail="Bạn không có quyền truy cập tệp đính kèm này.")

    base_dir = os.path.realpath(ATTACHMENTS_DIR)
    if not os.path.isdir(base_dir):
        raise HTTPException(status_code=404, detail="Tệp đính kèm không tồn tại.")
    existing_files = {
        entry: entry
        for entry in os.listdir(base_dir)
        if os.path.isfile(os.path.join(base_dir, entry))
    }
    matched_entry = existing_files.get(safe_name)
    if not matched_entry:
        raise HTTPException(status_code=404, detail="Tệp đính kèm không tồn tại.")
    target_path = os.path.realpath(os.path.join(base_dir, matched_entry))
    mime_type, _ = mimetypes.guess_type(target_path)
    ext = os.path.splitext(safe_name)[1].lower()
    disp = "attachment" if ext in {".html", ".htm", ".svg", ".xhtml", ".xml", ".js", ".mjs"} else "inline"
    return FileResponse(
        target_path,
        media_type=mime_type or "application/octet-stream",
        content_disposition_type=disp,
        headers={"X-Content-Type-Options": "nosniff"}
    )

@app.get(
    "/unread-count",
    tags=["quanta_tool"],
    description="Đếm số lượng phiếu hỗ trợ có phản hồi mới hoặc đang chờ xử lý.",
)
def get_unread_count(
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context)
):
    """Lấy số lượng ticket có phản hồi mới hoặc cần hỗ trợ để hiển thị Badge"""
    is_admin = user["role"] in ["ADMIN", "SUPER_ADMIN"] or user["email"].lower() == "quizgen.ai.team@gmail.com"
    if is_admin:
        count = db.query(SupportTicket).filter(
            SupportTicket.status.in_(["OPEN", "IN_PROGRESS"])
        ).count()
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

@app.patch(
    "/tickets/{ticket_id}/status",
    response_model=TicketResponse,
    tags=["quanta_tool"],
    description="Cập nhật trạng thái phiếu hỗ trợ (ví dụ đóng hoặc mở lại ticket).",
)
def update_ticket_status(
    ticket_id: str,
    payload: TicketStatusUpdateRequest,
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context)
):
    """Cập nhật trạng thái ticket (Giải quyết, Đóng, Mở lại)"""
    ticket = db.query(SupportTicket).filter(
        or_(SupportTicket.id == ticket_id, SupportTicket.ticket_code == ticket_id)
    ).first()
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket không tồn tại.")

    is_admin = user["role"] in ["ADMIN", "SUPER_ADMIN"] or user["email"].lower() == "quizgen.ai.team@gmail.com"
    new_status = payload.status.upper()
    now = utc_now()

    # User thông thường chỉ được phép đóng hoặc mở lại ticket của chính mình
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

    # Thêm thông báo hệ thống nếu có ghi chú
    if payload.note:
        sys_msg = SupportTicketMessage(
            ticket_id=ticket.id,
            sender_id="system",
            sender_name="Hệ thống",
            sender_role="SYSTEM_BOT",
            message_body=f"Trạng thái ticket đã được cập nhật thành {new_status}. Ghi chú: {payload.note}",
            is_internal_note=False,
            created_at=now
        )
        db.add(sys_msg)

    db.commit()
    db.refresh(ticket)
    return ticket

@app.post(
    "/tickets/{ticket_id}/feedback",
    response_model=FeedbackResponse,
    tags=["quanta_tool"],
    description="Gửi đánh giá CSAT (1-5 sao) sau khi xử lý phiếu hỗ trợ.",
)
def submit_ticket_feedback(
    ticket_id: str,
    payload: FeedbackCreateRequest,
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context)
):
    """Khảo sát mức độ hài lòng khách hàng CSAT sau khi xử lý sự cố"""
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
        resolved_efficiently=payload.resolved_efficiently
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return fb


# --- FAQ KNOWLEDGE BASE ENDPOINTS ---

@app.get(
    "/faq/categories",
    response_model=List[FAQCategoryResponse],
    tags=["quanta_tool"],
    description="Lấy danh mục chủ đề cẩm nang hướng dẫn sử dụng QuizGen AI.",
)
def get_faq_categories(db: Session = Depends(get_db)):
    """Lấy danh mục các chủ đề cẩm nang học thuật"""
    cats = db.query(SupportFAQCategory).filter(SupportFAQCategory.is_active == True).order_by(SupportFAQCategory.display_order).all()
    results = []
    for c in cats:
        count = len(c.articles)
        res = FAQCategoryResponse.model_validate(c)
        res.articles_count = count
        results.append(res)
    return results

@app.get(
    "/faq/articles",
    response_model=List[FAQArticleResponse],
    tags=["quanta_tool"],
    description="Tìm kiếm bài viết cẩm nang hướng dẫn theo chuyên mục hoặc từ khóa.",
)
def list_faq_articles(
    category_id: Optional[str] = None,
    category_slug: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Tìm kiếm toàn văn bài viết cẩm nang theo từ khóa hoặc chuyên mục"""
    query = db.query(SupportFAQArticle).filter(SupportFAQArticle.is_published == True)

    if category_id:
        query = query.filter(SupportFAQArticle.category_id == category_id)
    elif category_slug:
        cat = db.query(SupportFAQCategory).filter(SupportFAQCategory.slug == category_slug).first()
        if cat:
            query = query.filter(SupportFAQArticle.category_id == cat.id)

    if search:
        search_fmt = f"%{search.strip()}%"
        query = query.filter(
            or_(
                SupportFAQArticle.title.ilike(search_fmt),
                SupportFAQArticle.content_markdown.ilike(search_fmt),
                SupportFAQArticle.tags.ilike(search_fmt)
            )
        )

    return query.order_by(desc(SupportFAQArticle.helpful_count)).all()

@app.get(
    "/faq/articles/{article_slug}",
    response_model=FAQArticleResponse,
    tags=["quanta_tool"],
    description="Đọc nội dung chi tiết một bài viết cẩm nang hướng dẫn.",
)
def get_faq_article_detail(article_slug: str, db: Session = Depends(get_db)):
    """Đọc toàn văn một bài viết cẩm nang (tự động tăng view_count)"""
    article = db.query(SupportFAQArticle).filter(
        or_(SupportFAQArticle.slug == article_slug, SupportFAQArticle.id == article_slug)
    ).first()
    if not article:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết cẩm nang.")

    article.view_count += 1
    db.commit()
    db.refresh(article)
    return article

@app.post(
    "/faq/articles/{article_id}/vote",
    tags=["quanta_tool"],
    description="Đánh giá bài viết cẩm nang hữu ích hay chưa hữu ích.",
)
def vote_faq_article(article_id: str, payload: FAQVoteRequest, db: Session = Depends(get_db)):
    """Đánh giá bài viết cẩm nang hữu ích hoặc chưa hữu ích"""
    article = db.query(SupportFAQArticle).filter(SupportFAQArticle.id == article_id).first()
    if not article:
        raise HTTPException(status_code=404, detail="Bài viết không tồn tại.")

    if payload.helpful:
        article.helpful_count += 1
    else:
        article.unhelpful_count += 1

    db.commit()
    return {
        "status": "success",
        "helpful_count": article.helpful_count,
        "unhelpful_count": article.unhelpful_count
    }


# --- AI AUTO-SUGGEST COPILOT ENDPOINT ---

@app.post(
    "/ai/auto-suggest",
    response_model=AutoSuggestResponse,
    tags=["quanta_tool"],
    description="Phân tích mô tả sự cố và gợi ý nhanh mẹo xử lý cùng bài viết FAQ phù hợp.",
)
def auto_suggest_solution(payload: AutoSuggestRequest, db: Session = Depends(get_db)):
    """Trợ lý AI phân tích lỗi người dùng nhập và đề xuất ngay bài viết FAQ giải pháp phù hợp"""
    text_to_search = f"{payload.subject} {payload.description}".lower()
    
    # Tìm kiếm các bài viết liên quan nhất
    articles = db.query(SupportFAQArticle).filter(SupportFAQArticle.is_published == True).all()
    suggested = []
    quick_tip = None

    # Quy tắc nhận dạng mẹo tức thì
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
        # Tính điểm liên quan đơn giản dựa trên từ khóa
        title_lower = art.title.lower()
        tags = (art.tags or "").lower()
        
        words = [w for w in text_to_search.split() if len(w) > 3]
        for w in words:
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
                relevance_score=min(round(score, 2), 0.99)
            ))

    suggested.sort(key=lambda x: x.relevance_score, reverse=True)
    top_suggestions = suggested[:3]

    return AutoSuggestResponse(
        has_solution=len(top_suggestions) > 0 or quick_tip is not None,
        quick_tip=quick_tip,
        suggested_articles=top_suggestions,
        confidence_score=top_suggestions[0].relevance_score if top_suggestions else (0.85 if quick_tip else 0.0)
    )


# --- ADMIN METRICS & ANALYTICS ---

@app.get("/admin/metrics", response_model=SupportMetricsResponse)
def get_support_metrics(
    db: Session = Depends(get_db),
    user: Dict[str, str] = Depends(get_current_user_context)
):
    """Báo cáo chỉ số vận hành CSKH và đo lường SLA thời gian thực (chỉ Admin)"""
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

    # Tính tỷ lệ tuân thủ SLA
    compliance = 100.0 if total == 0 else round(((total - breached) / total) * 100, 1)

    # Tính điểm CSAT trung bình từ dữ liệu thực tế
    total_feedbacks = db.query(SupportFeedback).count()
    avg_csat_val = db.query(func.avg(SupportFeedback.rating_stars)).scalar()
    avg_csat = round(float(avg_csat_val), 1) if avg_csat_val is not None else None

    # Phân bổ theo phân hệ
    cats = db.query(SupportTicket.category, func.count(SupportTicket.id)).group_by(SupportTicket.category).all()
    cat_dist = {c: count for c, count in cats}

    # Phân bổ theo mức độ ưu tiên
    priorities = db.query(SupportTicket.priority, func.count(SupportTicket.id)).group_by(SupportTicket.priority).all()
    pri_dist = {p: count for p, count in priorities}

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
        priority_distribution=pri_dist
    )
