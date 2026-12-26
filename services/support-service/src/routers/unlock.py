# -*- coding: utf-8 -*-
"""Account unlock request endpoint & helpers for support-service."""

from __future__ import annotations

import os
import sys
import threading
import time
from datetime import timedelta
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import calculate_sla_deadlines, generate_ticket_code
from ..models import SupportTicket, SupportTicketMessage, utc_now
from ..schemas import AccountUnlockTicketRequest, TicketResponse

router = APIRouter()

_UNLOCK_RL_LOCK = threading.Lock()
_UNLOCK_RL_BUCKETS: Dict[str, list[float]] = {}
_AUTH_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "auth-service", "data", "auth.db"))
_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))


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


def _main():
    pkg = __package__.rsplit(".", 1)[0]
    return sys.modules[f"{pkg}.main"]


def _lookup_locked_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
    from shared.db_compat import open_db_connection

    auth_db_path = getattr(_main(), "_AUTH_DB_PATH", _AUTH_DB_PATH)
    conn = open_db_connection(auth_db_path, search_path="auth,public", readonly=True, timeout=4.0)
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


@router.post("/tickets/account-unlock-request", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
def create_account_unlock_ticket(
    payload: AccountUnlockTicketRequest,
    request: Request,
    db: Session = Depends(get_db),
):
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
        db.add(SupportTicketMessage(
            ticket_id=existing_open.id,
            sender_id=locked_user["id"],
            sender_name=locked_user["name"],
            sender_role="USER",
            message_body=f"[Bổ sung giải trình mở khóa]\n{payload.reason.strip()}",
            is_internal_note=False,
            created_at=now,
        ))
        existing_open.updated_at = now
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
    db.add(SupportTicketMessage(
        ticket_id=ticket.id,
        sender_id=locked_user["id"],
        sender_name=locked_user["name"],
        sender_role="USER",
        message_body=desc_text,
        is_internal_note=False,
        created_at=now,
    ))
    db.commit()
    return ticket
