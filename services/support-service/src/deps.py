# -*- coding: utf-8 -*-
"""Shared auth, SLA, ownership, and storage helpers for support-service."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timedelta
from typing import Dict, Optional

from fastapi import Header, HTTPException, Query, status

from .models import SupportTicket

ATTACHMENTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data", "support_attachments"))
os.makedirs(ATTACHMENTS_DIR, exist_ok=True)


def _is_trusted_gateway_secret(secret_val: Optional[str]) -> bool:
    expected = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if not expected:
        return os.getenv("ENVIRONMENT", "development").strip().lower() not in ("production", "prod")
    if not secret_val:
        return False
    return hmac.compare_digest(secret_val.strip(), expected)


def _decode_support_jwt(raw_token: str) -> Optional[Dict[str, str]]:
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
    """Xác thực caller qua Bearer JWT (hoặc ?token= cho <img>) hoặc trusted Gateway headers."""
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
    """So sánh an toàn giữa 2 datetime bất kể naive hay timezone-aware."""
    if not dt:
        return False
    dt_cmp = dt.replace(tzinfo=None) if getattr(dt, "tzinfo", None) else dt
    now_cmp = cur_now.replace(tzinfo=None) if getattr(cur_now, "tzinfo", None) else cur_now
    return now_cmp > dt_cmp


def calculate_sla_deadlines(tier: str, created_at: datetime):
    """Tính toán thời hạn SLA phản hồi và giải quyết dựa trên hạng gói cước."""
    tier = tier.upper()
    created_naive = created_at.replace(tzinfo=None) if getattr(created_at, "tzinfo", None) else created_at
    if tier == "ENTERPRISE":
        first_response = created_naive + timedelta(hours=1)
        resolution = created_naive + timedelta(hours=4)
    elif tier.startswith("PRO"):
        first_response = created_naive + timedelta(hours=4)
        resolution = created_naive + timedelta(hours=12)
    else:
        first_response = created_naive + timedelta(hours=24)
        resolution = created_naive + timedelta(hours=48)
    return first_response, resolution


def generate_ticket_code() -> str:
    """Sinh mã ticket dạng TK-2026-XXXXX."""
    rand_num = secrets.randbelow(90000) + 10000
    return f"TK-2026-{rand_num}"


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
