"""
Token Quota Enforcement & Real Usage Accounting for AI Service.
Reads live overrides/bonuses/resets from admin.db, plan subscriptions from payment.db,
users from auth.db, RAG usage from rag.db, and LLM usage from ai.db.
"""

import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import AITokenUsageLogDB

_SERVICES_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
AUTH_DB_PATH = os.path.join(_SERVICES_ROOT, "auth-service", "data", "auth.db")
PAYMENT_DB_PATH = os.path.join(_SERVICES_ROOT, "payment-service", "data", "payment.db")
RAG_DB_PATH = os.path.join(_SERVICES_ROOT, "rag-service", "data", "rag.db")
AI_DB_PATH = os.path.join(_SERVICES_ROOT, "ai-service", "data", "ai.db")
ADMIN_DB_PATH = os.path.join(_SERVICES_ROOT, "admin-service", "data", "admin.db")

DEFAULT_TIER_TOKEN_LIMITS: Dict[str, int] = {
    "FREE": 200_000,
    "PRO_MONTH": 2_000_000,
    "PRO_YEAR": 3_000_000,
    "ENTERPRISE": 15_000_000,
}

TIER_LABELS: Dict[str, str] = {
    "FREE": "Gói Trải Nghiệm (FREE)",
    "PRO_MONTH": "Gói PRO Giảng Viên (Tháng)",
    "PRO_YEAR": "Gói PRO Giảng Viên (1 Năm)",
    "ENTERPRISE": "Gói Khoa & Bộ Môn (ENTERPRISE)",
}


def _open_ro(path: str):
    import sys as _sys
    _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    if _repo_root not in _sys.path:
        _sys.path.insert(0, _repo_root)
    from shared.db_compat import open_db_connection

    return open_db_connection(
        path,
        search_path="ai,auth,payments,rag,admin,public",
        readonly=True,
        timeout=3.0,
    )


def _normalize_tier(raw: Optional[str]) -> str:
    t = (raw or "FREE").strip().upper()
    if t in ("PRO", "STANDARD"):
        return "PRO_MONTH"
    return t or "FREE"


def estimate_tokens_from_text(text: str, min_if_nonempty: int = 1) -> int:
    clean = (text or "").strip()
    if not clean:
        return 0
    return max(min_if_nonempty, len(clean) // 4)


def resolve_canonical_user(
    user_id: Optional[str] = None,
    x_user_id: Optional[str] = None,
    x_user_email: Optional[str] = None,
) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Chuẩn hóa user_id thực tế khớp auth.users (ưu tiên JWT user_id -> email -> header)."""
    candidates: List[str] = []
    for cand in (user_id, x_user_id, x_user_email):
        c = (cand or "").strip()
        if c and c not in candidates:
            candidates.append(c)

    conn = _open_ro(AUTH_DB_PATH)
    if conn:
        try:
            with conn:
                for c in candidates:
                    row = conn.execute(
                        "SELECT id, email, full_name, role, plan_tier FROM users WHERE id = ? OR lower(email) = lower(?) LIMIT 1",
                        (c, c),
                    ).fetchone()
                    if row:
                        d = dict(row)
                        return str(d["id"]), d
        except Exception:
            pass
        finally:
            conn.close()

    fallback = (user_id or x_user_id or x_user_email or "").strip()
    return fallback, None


def get_user_token_quota_status(
    user_id_or_email: str,
    x_user_email: Optional[str] = None,
) -> Dict[str, Any]:
    """Tính toán trạng thái hạn mức Token thực tế của user tại thời điểm gọi."""
    canonical_uid, user_row = resolve_canonical_user(user_id_or_email, None, x_user_email)
    role = str((user_row or {}).get("role") or "lecturer").strip().lower()
    email = str((user_row or {}).get("email") or x_user_email or "").strip().lower()

    lookup_keys = [k for k in {canonical_uid, (user_id_or_email or "").strip(), email} if k]
    if canonical_uid == "usr-lec-001":
        lookup_keys.append("lec-001")

    if not lookup_keys:
        free_lim = int(DEFAULT_TIER_TOKEN_LIMITS["FREE"])
        return {
            "userId": "",
            "email": "",
            "role": "lecturer",
            "planCode": "FREE",
            "planName": TIER_LABELS["FREE"],
            "tierDefaultLimit": free_lim,
            "customLimit": None,
            "bonusTokens": 0,
            "resetOffsetTokens": 0,
            "ragTokensUsed": 0,
            "llmTokensUsed": 0,
            "rawTotalTokensUsed": 0,
            "effectiveUsed": 0,
            "effectiveLimit": free_lim,
            "remainingTokens": free_lim,
            "usagePercent": 0.0,
            "isOverQuota": False,
        }

    # 1. Plan tier + token_limit trực tiếp từ bảng plans & subscriptions (payment.db) -> fallback users.plan_tier
    plan_code = _normalize_tier((user_row or {}).get("plan_tier"))
    plan_name = TIER_LABELS.get(plan_code, plan_code)
    tier_limits = dict(DEFAULT_TIER_TOKEN_LIMITS)
    p_conn = _open_ro(PAYMENT_DB_PATH)
    if p_conn:
        try:
            with p_conn:
                for pr in p_conn.execute("SELECT * FROM plans").fetchall():
                    pd = dict(pr)
                    pcode = _normalize_tier(pd.get("code"))
                    if pd.get("token_limit") is not None and int(pd["token_limit"]) >= 0:
                        tier_limits[pcode] = int(pd["token_limit"])
                    if pcode == plan_code and pd.get("name"):
                        plan_name = str(pd["name"])

                ph = ",".join("?" for _ in lookup_keys)
                sub = p_conn.execute(
                    f"""
                    SELECT s.plan_code, p.name AS plan_name, p.token_limit AS plan_token_limit
                    FROM subscriptions s
                    LEFT JOIN plans p ON s.plan_id = p.id OR UPPER(s.plan_code) = UPPER(p.code)
                    WHERE s.user_id IN ({ph}) AND s.status = 'active'
                    ORDER BY s.created_at DESC LIMIT 1
                    """,
                    tuple(lookup_keys),
                ).fetchone()
                if sub:
                    plan_code = _normalize_tier(sub["plan_code"])
                    plan_name = sub["plan_name"] or TIER_LABELS.get(plan_code, plan_code)
                    if sub["plan_token_limit"] is not None and int(sub["plan_token_limit"]) >= 0:
                        tier_limits[plan_code] = int(sub["plan_token_limit"])
        except Exception:
            pass
        finally:
            p_conn.close()

    # 2. User overrides từ admin.db (custom_limit, bonus_tokens, reset_offset_tokens)
    custom_limit: Optional[int] = None
    bonus_tokens = 0
    reset_offset = 0
    adm_conn = _open_ro(ADMIN_DB_PATH)
    if adm_conn:
        try:
            with adm_conn:
                ph = ",".join("?" for _ in lookup_keys)
                ov = adm_conn.execute(
                    f"SELECT custom_limit, bonus_tokens, reset_offset_tokens FROM user_token_overrides WHERE user_id IN ({ph}) LIMIT 1",
                    tuple(lookup_keys),
                ).fetchone()
                if ov:
                    custom_limit = int(ov["custom_limit"]) if ov["custom_limit"] is not None else None
                    bonus_tokens = int(ov["bonus_tokens"] or 0)
                    reset_offset = int(ov["reset_offset_tokens"] or 0)
        except Exception:
            pass
        finally:
            adm_conn.close()

    # 3. RAG tokens từ rag.db
    rag_tokens = 0
    r_conn = _open_ro(RAG_DB_PATH)
    if r_conn:
        try:
            with r_conn:
                ph = ",".join("?" for _ in lookup_keys)
                row_r = r_conn.execute(
                    f"SELECT COALESCE(SUM(used_tokens), 0) AS u FROM usage_quotas WHERE user_id IN ({ph})",
                    tuple(lookup_keys),
                ).fetchone()
                rag_tokens = int((row_r["u"] if row_r else 0) or 0)
        except Exception:
            pass
        finally:
            r_conn.close()

    # 4. LLM tokens thực tế đã ghi nhận trong ai.db (generation_jobs + ai_token_usage_logs)
    llm_tokens = 0
    ai_conn = _open_ro(AI_DB_PATH)
    if ai_conn:
        try:
            with ai_conn:
                ph = ",".join("?" for _ in lookup_keys)
                row_g = ai_conn.execute(
                    f"""
                    SELECT COALESCE(SUM(COALESCE(prompt_tokens, 0) + COALESCE(completion_tokens, 0)), 0) AS tok
                    FROM generation_jobs
                    WHERE user_id IN ({ph})
                    """,
                    tuple(lookup_keys),
                ).fetchone()
                llm_tokens += int((row_g["tok"] if row_g else 0) or 0)

                from shared.db_compat import is_postgres_active
                has_log_tbl = (
                    ai_conn.execute(
                        "SELECT 1 FROM information_schema.tables WHERE table_name = 'ai_token_usage_logs'"
                    ).fetchone()
                    if is_postgres_active()
                    else ai_conn.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='ai_token_usage_logs'"
                    ).fetchone()
                )
                if has_log_tbl:
                    row_l = ai_conn.execute(
                        f"""
                        SELECT COALESCE(SUM(total_tokens), 0) AS tok
                        FROM ai_token_usage_logs
                        WHERE user_id IN ({ph}) AND operation != 'generate'
                        """,
                        tuple(lookup_keys),
                    ).fetchone()
                    llm_tokens += int((row_l["tok"] if row_l else 0) or 0)
        except Exception:
            pass
        finally:
            ai_conn.close()

    raw_used = rag_tokens + llm_tokens
    effective_used = max(0, raw_used - reset_offset)
    tier_default_limit = int(tier_limits.get(plan_code, DEFAULT_TIER_TOKEN_LIMITS["FREE"]))
    base_limit = int(custom_limit) if custom_limit is not None else tier_default_limit
    effective_limit = max(0, base_limit + bonus_tokens)
    is_unlimited = effective_limit >= 999_999_999
    remaining = max(0, effective_limit - effective_used)
    usage_pct = 0.0 if is_unlimited else (round((effective_used / effective_limit) * 100.0, 1) if effective_limit > 0 else 0.0)
    is_admin = role in ("admin", "super_admin")
    is_over_quota = (not is_admin) and (not is_unlimited) and (effective_limit > 0) and (effective_used >= effective_limit)

    return {
        "userId": canonical_uid,
        "email": email,
        "role": role,
        "planCode": plan_code,
        "planName": plan_name,
        "tierDefaultLimit": tier_default_limit,
        "customLimit": custom_limit,
        "bonusTokens": bonus_tokens,
        "resetOffsetTokens": reset_offset,
        "ragTokensUsed": rag_tokens,
        "llmTokensUsed": llm_tokens,
        "rawTotalTokensUsed": raw_used,
        "effectiveUsed": effective_used,
        "effectiveLimit": effective_limit,
        "remainingTokens": remaining,
        "usagePercent": usage_pct,
        "isOverQuota": is_over_quota,
    }


def enforce_token_quota(user_id_or_email: str, x_user_email: Optional[str] = None) -> Dict[str, Any]:
    """Chặn ngay lập tức mọi thao tác AI khi tài khoản đã chạm/vượt hạn mức Token gói."""
    status = get_user_token_quota_status(user_id_or_email, x_user_email)
    if status["isOverQuota"]:
        raise HTTPException(
            status_code=429,
            detail={
                "code": "TOKEN_QUOTA_EXCEEDED",
                "message": (
                    f"Tài khoản đã sử dụng hết {status['effectiveUsed']:,}/{status['effectiveLimit']:,} "
                    f"Token AI của {status['planName']}. Mọi tính năng AI (sinh đề, tái tạo câu hỏi, Quanta Copilot) đã tạm dừng."
                ),
                "tip": (
                    "Mẹo mở khóa ngay: Thầy/Cô có thể nâng cấp lên Gói PRO Giảng Viên hoặc Khoa & Bộ Môn "
                    "để mở rộng hạn mức từ 2.000.000 đến 15.000.000 Token AI mỗi chu kỳ, hoặc liên hệ Quản trị viên "
                    "để được cấp thêm Token thưởng / đặt lại chu kỳ sử dụng."
                ),
                "planCode": status["planCode"],
                "planName": status["planName"],
                "effectiveUsed": status["effectiveUsed"],
                "effectiveLimit": status["effectiveLimit"],
                "remainingTokens": 0,
            },
        )
    return status


def record_ai_token_usage(
    db: Session,
    user_id: str,
    operation: str,
    model_name: str,
    prompt_tokens: int,
    completion_tokens: int,
    reference_id: Optional[str] = None,
) -> None:
    p_tok = max(0, int(prompt_tokens or 0))
    c_tok = max(0, int(completion_tokens or 0))
    total = p_tok + c_tok
    if total <= 0:
        return
    try:
        entry = AITokenUsageLogDB(
            id=f"tok-{uuid4().hex[:12]}",
            user_id=user_id,
            operation=operation,
            model_name=model_name or "gemini-2.5-flash",
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            total_tokens=total,
            reference_id=reference_id,
            created_at=datetime.now(timezone.utc).replace(tzinfo=None),
        )
        db.add(entry)
        db.commit()
    except Exception as exc:
        db.rollback()
        print(f"[AI-SERVICE] Token log warning: {exc}")
