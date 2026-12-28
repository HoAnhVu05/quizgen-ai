# -*- coding: utf-8 -*-
"""Mutation & internal override routes for admin token management."""

from __future__ import annotations

import hmac
import json
import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AdminAuditLogDB, AdminConfigDB
from ..shared import clear_analytics_cache, get_auth_connection
from .token_management_loaders import (
    DEFAULT_TIER_TOKEN_LIMITS,
    TIER_LABELS,
    _build_user_alias_map,
    _canonical_uid,
    _get_admin_sqlite,
    _load_overrides_map,
    _load_tier_policies,
    _normalize_tier,
)

router = APIRouter(tags=["Token Management"])
internal_router = APIRouter(tags=["Token Internal"])

class UserTokenAdjustRequest(BaseModel):
    action: str  # 'topup' | 'deduct' | 'set_limit' | 'reset_cycle' | 'clear_override'
    amount: Optional[int] = 0
    note: Optional[str] = ""
    actor_email: Optional[str] = "admin@quizgen.ai"


@router.post("/users/{user_identifier}/adjust")
def adjust_user_tokens(
    user_identifier: str,
    payload: UserTokenAdjustRequest,
    db: Session = Depends(get_db),
):
    """Cấp thêm token, đặt hạn mức riêng, trừ thưởng hoặc đặt lại chu kỳ sử dụng cho người dùng."""
    detail = sys.modules[f"{__package__}.token_management"].get_user_token_details(user_identifier, db)
    profile = detail["tokenProfile"]
    uid = profile["userId"]
    email = profile["email"]
    now_iso = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")

    action = (payload.action or "").strip().lower()
    amount = int(payload.amount or 0)
    note = (payload.note or "").strip()
    actor = (payload.actor_email or "admin@quizgen.ai").strip()

    custom_limit = profile["customLimit"]
    bonus_tokens = int(profile["bonusTokens"])
    reset_offset = int(profile["resetOffsetTokens"])
    delta_logged = 0

    if action == "topup":
        if amount <= 0:
            raise HTTPException(status_code=400, detail="Số lượng token cấp thêm phải lớn hơn 0.")
        bonus_tokens += amount
        delta_logged = amount
        audit_msg = f"Cấp thêm +{amount:,} token thưởng cho {email} (Gói {profile['planCode']})."
    elif action == "deduct":
        if amount <= 0:
            raise HTTPException(status_code=400, detail="Số lượng token thu hồi phải lớn hơn 0.")
        bonus_tokens = max(0, bonus_tokens - amount)
        delta_logged = -amount
        audit_msg = f"Thu hồi -{amount:,} token thưởng của {email}."
    elif action == "set_limit":
        if amount < 0:
            raise HTTPException(status_code=400, detail="Hạn mức token tùy chỉnh không được âm.")
        custom_limit = amount
        delta_logged = amount
        audit_msg = f"Đặt hạn mức token riêng = {amount:,} cho {email} (Gói {profile['planCode']})."
    elif action == "reset_cycle":
        reset_offset = int(profile["rawTotalTokensUsed"])
        delta_logged = -int(profile["effectiveTokensUsed"])
        audit_msg = f"Đặt lại chu kỳ tiêu thụ token về 0 cho {email}."
    elif action == "clear_override":
        custom_limit = None
        bonus_tokens = 0
        delta_logged = 0
        audit_msg = f"Khôi phục hạn mức token mặc định theo gói {profile['planCode']} cho {email}."
    else:
        raise HTTPException(status_code=400, detail=f"Hành động không hợp lệ: {action}")

    with _get_admin_sqlite() as conn:
        conn.execute(
            """
            INSERT INTO user_token_overrides (user_id, custom_limit, bonus_tokens, reset_offset_tokens, note, updated_by, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                custom_limit = excluded.custom_limit,
                bonus_tokens = excluded.bonus_tokens,
                reset_offset_tokens = excluded.reset_offset_tokens,
                note = excluded.note,
                updated_by = excluded.updated_by,
                updated_at = excluded.updated_at
            """,
            (uid, custom_limit, bonus_tokens, reset_offset, note, actor, now_iso),
        )
        conn.execute(
            """
            INSERT INTO token_adjustment_logs (user_id, user_email, action, delta_tokens, note, actor_email, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (uid, email, action, delta_logged, note or audit_msg, actor, now_iso),
        )
        conn.commit()

    db.add(
        AdminAuditLogDB(
            actor_email=actor,
            action=f"TOKEN_{action.upper()}",
            detail=f"{audit_msg} {f'Ghi chú: {note}' if note else ''}".strip(),
            severity="info",
            ip_address="127.0.0.1",
        )
    )
    db.commit()
    clear_analytics_cache()

    updated = sys.modules[f"{__package__}.token_management"].get_user_token_details(uid, db)
    updated["message"] = audit_msg
    return updated


class TierTokenPolicyRequest(BaseModel):
    policies: Dict[str, int]
    actor_email: Optional[str] = "admin@quizgen.ai"


@router.put("/tier-policies")
def update_tier_token_policies(payload: TierTokenPolicyRequest, db: Session = Depends(get_db)):
    """Cập nhật hạn mức Token mặc định theo từng gói cước (FREE, PRO_MONTH, PRO_YEAR, ENTERPRISE)."""
    current = _load_tier_policies(db)
    for k in DEFAULT_TIER_TOKEN_LIMITS:
        if k in payload.policies:
            val = int(payload.policies[k])
            if val < 0:
                raise HTTPException(status_code=400, detail=f"Hạn mức gói {k} không hợp lệ.")
            current[k] = val

    now_iso = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")
    actor = (payload.actor_email or "admin@quizgen.ai").strip()
    row = db.query(AdminConfigDB).filter_by(key="tier_token_limits").first()
    if row:
        row.value = json.dumps(current)
        row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    else:
        db.add(
            AdminConfigDB(
                key="tier_token_limits",
                value=json.dumps(current),
                description="Hạn mức Token AI mặc định theo gói cước",
            )
        )

    db.add(
        AdminAuditLogDB(
            actor_email=actor,
            action="UPDATE_TIER_TOKEN_POLICIES",
            detail=f"Cập nhật định mức token theo gói: {json.dumps(current)}",
            severity="info",
            ip_address="127.0.0.1",
        )
    )
    db.commit()

    with _get_admin_sqlite() as conn:
        conn.execute(
            """
            INSERT INTO token_adjustment_logs (user_id, user_email, action, delta_tokens, note, actor_email, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("SYSTEM", "system@quizgen.ai", "update_tier_policy", 0, json.dumps(current), actor, now_iso),
        )
        conn.commit()

    clear_analytics_cache()
    return {"message": "Đã lưu định mức Token mặc định theo gói cước!", "tierPolicies": current}


def _require_internal_token_reader(
    x_internal_gateway_secret: Optional[str] = None,
    x_forwarded_host: Optional[str] = None,
    x_user_role: Optional[str] = None,
) -> None:
    expected = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if expected:
        if not isinstance(x_internal_gateway_secret, str) or not x_internal_gateway_secret.strip():
            raise HTTPException(status_code=403, detail="Forbidden: Missing internal gateway secret.")
        if not hmac.compare_digest(x_internal_gateway_secret.strip(), expected):
            raise HTTPException(status_code=403, detail="Forbidden: Invalid internal gateway secret.")
    # Chặn caller ngoài qua API Gateway (có X-Forwarded-Host) trừ khi mang quyền admin thực thụ
    if x_forwarded_host and (x_user_role or "").strip().lower() not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Forbidden: Internal token override endpoint.")


@internal_router.get("/internal/tokens/overrides")
def get_internal_user_token_override(
    user_ids: str = Query(..., description="Danh sách user_id/email phân tách bởi dấu phẩy"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
):
    """API nội bộ cho ai-service đọc override hạn mức token của 1 user (không đọc chéo DB)."""
    _require_internal_token_reader(x_internal_gateway_secret, x_forwarded_host, x_user_role)
    clean_ids = list(dict.fromkeys(x.strip() for x in (user_ids or "").split(",") if x and x.strip()))[:20]
    if not clean_ids:
        return {
            "found": False,
            "userId": "",
            "customLimit": None,
            "bonusTokens": 0,
            "resetOffsetTokens": 0,
            "note": "",
        }
    lower_ids = [x.lower() for x in clean_ids]
    ph = ",".join("?" for _ in lower_ids)
    conn = _get_admin_sqlite()
    try:
        row = conn.execute(
            f"SELECT user_id, custom_limit, bonus_tokens, reset_offset_tokens, note "
            f"FROM user_token_overrides WHERE LOWER(user_id) IN ({ph}) LIMIT 1",
            tuple(lower_ids),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return {
            "found": False,
            "userId": clean_ids[0],
            "customLimit": None,
            "bonusTokens": 0,
            "resetOffsetTokens": 0,
            "note": "",
        }
    return {
        "found": True,
        "userId": str(row["user_id"]),
        "customLimit": int(row["custom_limit"]) if row["custom_limit"] is not None else None,
        "bonusTokens": int(row["bonus_tokens"] or 0),
        "resetOffsetTokens": int(row["reset_offset_tokens"] or 0),
        "note": str(row["note"] or ""),
    }
