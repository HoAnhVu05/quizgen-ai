"""
Token Quota Enforcement & Real Usage Accounting for AI Service.
HTTP-first across auth-service, payment-service, admin-service, rag-service,
plus local ai.db LLM usage, with isolated dev/test fallback (`dev_db_fallback.py`).
"""

from concurrent.futures import ThreadPoolExecutor
import os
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


def _v3_common():
    try:
        from .quanta_v3.executors import common as _c
        return _c
    except ImportError:
        try:
            from src.quanta_v3.executors import common as _c
            return _c
        except ImportError:
            from quanta_v3.executors import common as _c
            return _c


def _v3_fallback():
    try:
        from .quanta_v3 import dev_db_fallback as _dbf
        return _dbf
    except ImportError:
        try:
            from src.quanta_v3 import dev_db_fallback as _dbf
            return _dbf
        except ImportError:
            from quanta_v3 import dev_db_fallback as _dbf
            return _dbf


def resolve_canonical_user(
    user_id: Optional[str] = None,
    x_user_id: Optional[str] = None,
    x_user_email: Optional[str] = None,
) -> Tuple[str, Optional[Dict[str, Any]]]:
    """Chuẩn hóa user_id thực tế (HTTP-first `auth-service /internal/users/resolve`, fallback `AUTH_DB` nếu bật)."""
    candidates: List[str] = []
    for cand in (user_id, x_user_id, x_user_email):
        c = (cand or "").strip()
        if c and c not in candidates:
            candidates.append(c)

    non_guest = [c for c in candidates if c != "guest-copilot"]
    if non_guest:
        c = _v3_common()
        dbf = _v3_fallback()
        q_uid = (user_id or x_user_id or "").strip()
        if q_uid == "guest-copilot":
            q_uid = ""
        q_email = (x_user_email or "").strip().lower()
        params: Dict[str, Any] = {}
        if q_uid:
            params["user_id"] = q_uid
        if q_email:
            params["email"] = q_email
        if not params:
            params["identifier"] = non_guest[0]
        headers = c.build_internal_headers(q_uid, q_email, "", None)
        remote, status_code = c.http_get_json_sync(
            f"{c.auth_service_url()}/internal/users/resolve",
            headers=headers,
            params=params,
            timeout=1.2,
        )
        if status_code == 200 and isinstance(remote, dict):
            if remote.get("exists") and isinstance(remote.get("user"), dict):
                u = remote["user"]
                norm = {
                    "id": str(u.get("id") or ""),
                    "email": str(u.get("email") or "").strip().lower(),
                    "full_name": u.get("full_name") or u.get("fullName") or "",
                    "role": u.get("role") or "lecturer",
                    "plan_tier": u.get("plan_tier") or u.get("planTier") or "FREE",
                    "plan_expires_at": u.get("plan_expires_at") or u.get("planExpiresAt"),
                    "owner_ids": list(u.get("owner_ids") or []),
                }
                return norm["id"] or (user_id or x_user_id or x_user_email or "").strip(), norm
            return (user_id or x_user_id or x_user_email or "").strip(), None
        if status_code == 404:
            return (user_id or x_user_id or x_user_email or "").strip(), None
        if (status_code == 0 or status_code >= 500) and dbf.is_cross_db_fallback_allowed():
            row = dbf.fallback_resolve_auth_user(non_guest)
            if row:
                return str(row["id"]), row

    fallback = (user_id or x_user_id or x_user_email or "").strip()
    return fallback, None


def _fetch_payment_quota_meta(
    c: Any,
    dbf: Any,
    canonical_uid: str,
    email: str,
    lookup_keys: List[str],
    base_plan_code: str,
) -> Dict[str, Any]:
    plan_code = base_plan_code
    plan_name = TIER_LABELS.get(plan_code, plan_code)
    tier_limits = dict(DEFAULT_TIER_TOKEN_LIMITS)
    headers = c.build_internal_headers(canonical_uid, email, "", None)
    headers["X-Service-Caller"] = "ai-service"

    plans_data, plans_status = c.http_get_json_sync(
        f"{c.payment_service_url()}/plans",
        headers=headers,
        timeout=1.2,
    )
    if plans_status == 200 and isinstance(plans_data, dict):
        for pd in (plans_data.get("plans") or []):
            if not isinstance(pd, dict):
                continue
            pcode = _normalize_tier(pd.get("code"))
            if pd.get("token_limit") is not None and int(pd["token_limit"]) >= 0:
                tier_limits[pcode] = int(pd["token_limit"])
            if pcode == plan_code and pd.get("name"):
                plan_name = str(pd["name"])

    sub_data, sub_status = c.http_get_json_sync(
        f"{c.payment_service_url()}/subscription/my",
        headers=headers,
        params={"user_id": canonical_uid, "email": email},
        timeout=1.2,
    )
    if sub_status == 200 and isinstance(sub_data, dict):
        eff_code = sub_data.get("effective_plan_code") or (
            "FREE" if str(sub_data.get("status") or "").lower() == "expired" else sub_data.get("plan_code")
        )
        plan_code = _normalize_tier(eff_code or plan_code)
        plan_name = str(sub_data.get("plan_name") or TIER_LABELS.get(plan_code, plan_code))
        if plan_code == "FREE" and str(sub_data.get("status") or "").lower() == "expired":
            plan_name = TIER_LABELS.get("FREE", "FREE")
        eff_tok = sub_data.get("effective_token_limit")
        if eff_tok is None:
            eff_tok = sub_data.get("token_limit")
        if eff_tok is not None and int(eff_tok) >= 0:
            tier_limits[plan_code] = int(eff_tok)
        return {"plan_code": plan_code, "plan_name": plan_name, "tier_limits": tier_limits}

    if (sub_status == 0 or sub_status >= 500) and dbf.is_cross_db_fallback_allowed():
        fb = dbf.fallback_payment_subscription_and_limits(lookup_keys, base_plan_code=plan_code)
        if fb:
            plan_code = _normalize_tier(fb.get("plan_code") or plan_code)
            plan_name = str(fb.get("plan_name") or TIER_LABELS.get(plan_code, plan_code))
            for k, v in (fb.get("tier_limits") or {}).items():
                tier_limits[_normalize_tier(k)] = int(v)
    return {"plan_code": plan_code, "plan_name": plan_name, "tier_limits": tier_limits}


def _fetch_admin_overrides(c: Any, dbf: Any, lookup_keys: List[str]) -> Tuple[Optional[int], int, int]:
    headers = c.build_internal_headers()
    data, status_code = c.http_get_json_sync(
        f"{c.admin_service_url()}/internal/tokens/overrides",
        headers=headers,
        params={"user_ids": ",".join(lookup_keys)},
        timeout=1.2,
    )
    if status_code == 200 and isinstance(data, dict):
        if data.get("found"):
            cl = data.get("customLimit") if "customLimit" in data else data.get("custom_limit")
            bt = data.get("bonusTokens") if "bonusTokens" in data else data.get("bonus_tokens")
            ro = data.get("resetOffsetTokens") if "resetOffsetTokens" in data else data.get("reset_offset_tokens")
            return (int(cl) if cl is not None else None), int(bt or 0), int(ro or 0)
        return None, 0, 0
    if (status_code == 0 or status_code >= 500) and dbf.is_cross_db_fallback_allowed():
        ov = dbf.fallback_token_overrides(lookup_keys)
        if ov.get("found"):
            return ov.get("customLimit"), int(ov.get("bonusTokens") or 0), int(ov.get("resetOffsetTokens") or 0)
    return None, 0, 0


def _fetch_rag_tokens(c: Any, dbf: Any, canonical_uid: str, email: str, lookup_keys: List[str]) -> int:
    headers = c.build_internal_headers(canonical_uid, email, "", None)
    headers["X-Service-Caller"] = "ai-service"
    data, status_code = c.http_get_json_sync(
        f"{c.rag_service_url()}/quotas",
        headers=headers,
        params={"user_ids": ",".join(lookup_keys)},
        timeout=1.2,
    )
    if status_code == 200 and isinstance(data, dict):
        return int(data.get("usedTokens") or 0)
    if (status_code == 0 or status_code >= 500) and dbf.is_cross_db_fallback_allowed():
        return int(dbf.fallback_rag_used_tokens(lookup_keys) or 0)
    return 0


def get_user_token_quota_status(
    user_id_or_email: str,
    x_user_email: Optional[str] = None,
) -> Dict[str, Any]:
    """Tính toán trạng thái hạn mức Token thực tế của user (HTTP-first + local ai.db)."""
    canonical_uid, user_row = resolve_canonical_user(user_id_or_email, None, x_user_email)
    role = str((user_row or {}).get("role") or "lecturer").strip().lower()
    email = str((user_row or {}).get("email") or x_user_email or "").strip().lower()

    extra_owners = list((user_row or {}).get("owner_ids") or [])
    lookup_keys = list(dict.fromkeys(
        k for k in [canonical_uid, (user_id_or_email or "").strip(), email, *extra_owners] if k
    ))
    if canonical_uid == "usr-lec-001" and "lec-001" not in lookup_keys:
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

    c = _v3_common()
    dbf = _v3_fallback()
    base_plan_code = _normalize_tier((user_row or {}).get("plan_tier"))

    # 1-3. Gọi song song HTTP-first tới payment-service, admin-service, rag-service
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_pay = pool.submit(_fetch_payment_quota_meta, c, dbf, canonical_uid, email, lookup_keys, base_plan_code)
        f_adm = pool.submit(_fetch_admin_overrides, c, dbf, lookup_keys)
        f_rag = pool.submit(_fetch_rag_tokens, c, dbf, canonical_uid, email, lookup_keys)
        pay_meta = f_pay.result()
        custom_limit, bonus_tokens, reset_offset = f_adm.result()
        rag_tokens = f_rag.result()

    plan_code = pay_meta["plan_code"]
    plan_name = pay_meta["plan_name"]
    tier_limits = pay_meta["tier_limits"]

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
