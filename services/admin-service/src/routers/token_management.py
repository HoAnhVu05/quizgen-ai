import hmac
import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AdminAuditLogDB, AdminConfigDB
from ..shared import (
    clear_analytics_cache,
    get_ai_connection,
    get_auth_connection,
    get_payment_connection,
    get_rag_connection,
)
from shared.db_compat import open_db_connection, is_postgres_active

router = APIRouter(prefix="/tokens", tags=["Token Management"])
internal_router = APIRouter(tags=["Token Internal"])

ADMIN_DB_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "data", "admin.db")
)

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


def _get_admin_sqlite():
    conn = open_db_connection(ADMIN_DB_PATH, search_path="admin,public")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS user_token_overrides (
            user_id TEXT PRIMARY KEY,
            custom_limit BIGINT,
            bonus_tokens BIGINT DEFAULT 0,
            reset_offset_tokens BIGINT DEFAULT 0,
            note TEXT,
            updated_by TEXT,
            updated_at TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS token_adjustment_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT,
            user_email TEXT,
            action TEXT,
            delta_tokens BIGINT DEFAULT 0,
            note TEXT,
            actor_email TEXT,
            created_at TEXT
        )
        """
    )
    conn.commit()
    return conn


def _normalize_tier(raw: Optional[str]) -> str:
    t = (raw or "FREE").strip().upper()
    if t in ("PRO", "STANDARD"):
        return "PRO_MONTH"
    return t or "FREE"


def _load_plans_map() -> Dict[str, Dict[str, Any]]:
    plans_map: Dict[str, Dict[str, Any]] = {}
    p_conn = get_payment_connection()
    if not p_conn:
        return plans_map
    try:
        with p_conn:
            for r in p_conn.execute("SELECT * FROM plans").fetchall():
                d = dict(r)
                code = _normalize_tier(d.get("code"))
                tok = d.get("token_limit")
                tok_limit = int(tok) if tok is not None and int(tok) >= 0 else DEFAULT_TIER_TOKEN_LIMITS.get(code, 200_000)
                plans_map[code] = {
                    "code": code,
                    "name": d.get("name") or TIER_LABELS.get(code, code),
                    "priceVnd": int(d.get("price_vnd") or 0),
                    "durationDays": int(d.get("duration_days") or 0),
                    "maxDocuments": int(d.get("max_documents") or 0),
                    "maxQuestionsMonth": int(d.get("max_questions_month") or 0),
                    "maxExamsMonth": int(d.get("max_exams_month") or 0),
                    "tokenLimit": tok_limit,
                }
    except Exception:
        pass
    return plans_map


def _load_tier_policies(db: Session, plans_map: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, int]:
    """Liên kết trực tiếp định mức Token từng gói từ bảng plans (payment.db)."""
    policies = dict(DEFAULT_TIER_TOKEN_LIMITS)
    pm = plans_map if plans_map is not None else _load_plans_map()
    for code, meta in pm.items():
        if "tokenLimit" in meta:
            policies[code] = int(meta["tokenLimit"])
    return policies


def _load_active_subscriptions_map() -> Dict[str, Dict[str, Any]]:
    subs: Dict[str, Dict[str, Any]] = {}
    p_conn = get_payment_connection()
    if not p_conn:
        return subs
    try:
        with p_conn:
            rows = p_conn.execute(
                """
                SELECT s.user_id, s.plan_code, s.status, s.starts_at, s.expires_at, p.name as plan_name
                FROM subscriptions s
                LEFT JOIN plans p ON s.plan_id = p.id OR s.plan_code = p.code
                WHERE s.status = 'active'
                ORDER BY s.created_at DESC
                """
            ).fetchall()
            for r in rows:
                uid = r["user_id"]
                if uid and uid not in subs:
                    subs[uid] = {
                        "planCode": _normalize_tier(r["plan_code"]),
                        "planName": r["plan_name"] or TIER_LABELS.get(_normalize_tier(r["plan_code"]), "Gói Trải Nghiệm"),
                        "startsAt": r["starts_at"],
                        "expiresAt": r["expires_at"],
                    }
    except Exception:
        pass
    return subs


def _build_user_alias_map() -> Dict[str, str]:
    alias: Dict[str, str] = {"lec-001": "usr-lec-001"}
    try:
        with get_auth_connection() as a_conn:
            for r in a_conn.execute("SELECT id, email FROM users").fetchall():
                uid = str(r["id"] or "").strip()
                email = str(r["email"] or "").strip().lower()
                if uid:
                    alias[uid] = uid
                if email and uid:
                    alias[email] = uid
    except Exception:
        pass
    return alias


def _canonical_uid(raw_uid: Any, alias: Dict[str, str]) -> str:
    s = str(raw_uid or "").strip()
    if not s:
        return "unknown"
    return alias.get(s) or alias.get(s.lower()) or s


def _load_rag_usage_map() -> Dict[str, Dict[str, int]]:
    rag_map: Dict[str, Dict[str, int]] = {}
    alias = _build_user_alias_map()
    r_conn = get_rag_connection()
    if not r_conn:
        return rag_map
    try:
        with r_conn:
            for r in r_conn.execute(
                "SELECT user_id, COALESCE(SUM(used_tokens), 0) AS used_t, COALESCE(SUM(total_embeddings_count), 0) AS emb_c FROM usage_quotas GROUP BY user_id"
            ).fetchall():
                uid = _canonical_uid(r["user_id"], alias)
                bucket = rag_map.setdefault(uid, {"ragTokens": 0, "embeddingsCount": 0, "retrievalsCount": 0})
                bucket["ragTokens"] += int(r["used_t"] or 0)
                bucket["embeddingsCount"] += int(r["emb_c"] or 0)
            for r in r_conn.execute(
                "SELECT user_id, COUNT(*) AS ret_c FROM retrieval_logs GROUP BY user_id"
            ).fetchall():
                uid = _canonical_uid(r["user_id"], alias)
                bucket = rag_map.setdefault(uid, {"ragTokens": 0, "embeddingsCount": 0, "retrievalsCount": 0})
                bucket["retrievalsCount"] += int(r["ret_c"] or 0)
    except Exception:
        pass
    return rag_map


def _load_ai_usage_map() -> Dict[str, Dict[str, int]]:
    ai_map: Dict[str, Dict[str, int]] = {}
    alias = _build_user_alias_map()
    ai_conn = get_ai_connection()
    if not ai_conn:
        return ai_map

    def _ensure(uid: str) -> Dict[str, int]:
        return ai_map.setdefault(
            uid,
            {
                "aiJobsCount": 0,
                "llmPromptTokens": 0,
                "llmCompletionTokens": 0,
                "questionsGenerated": 0,
                "copilotMessagesCount": 0,
            },
        )

    try:
        with ai_conn:
            for r in ai_conn.execute(
                """
                SELECT user_id,
                       COUNT(*) AS jobs_c,
                       COALESCE(SUM(COALESCE(prompt_tokens, 0)), 0) AS p_tok,
                       COALESCE(SUM(COALESCE(completion_tokens, 0)), 0) AS c_tok,
                       COALESCE(SUM(total_generated), 0) AS q_gen
                FROM generation_jobs
                GROUP BY user_id
                """
            ).fetchall():
                b = _ensure(_canonical_uid(r["user_id"], alias))
                b["aiJobsCount"] += int(r["jobs_c"] or 0)
                b["llmPromptTokens"] += int(r["p_tok"] or 0)
                b["llmCompletionTokens"] += int(r["c_tok"] or 0)
                b["questionsGenerated"] += int(r["q_gen"] or 0)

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
                for r in ai_conn.execute(
                    """
                    SELECT user_id,
                           COALESCE(SUM(prompt_tokens), 0) AS p_tok,
                           COALESCE(SUM(completion_tokens), 0) AS c_tok
                    FROM ai_token_usage_logs
                    WHERE operation != 'generate'
                    GROUP BY user_id
                    """
                ).fetchall():
                    uid = _canonical_uid(r["user_id"], alias)
                    b = _ensure(uid)
                    b["llmPromptTokens"] += int(r["p_tok"] or 0)
                    b["llmCompletionTokens"] += int(r["c_tok"] or 0)

            for r in ai_conn.execute(
                "SELECT user_id, COUNT(*) AS msg_c FROM copilot_messages GROUP BY user_id"
            ).fetchall():
                uid = _canonical_uid(r["user_id"], alias)
                b = _ensure(uid)
                b["copilotMessagesCount"] += int(r["msg_c"] or 0)
    except Exception:
        pass
    return ai_map


def _load_overrides_map() -> Dict[str, Dict[str, Any]]:
    ov_map: Dict[str, Dict[str, Any]] = {}
    with _get_admin_sqlite() as conn:
        for r in conn.execute("SELECT * FROM user_token_overrides").fetchall():
            ov_map[str(r["user_id"])] = {
                "customLimit": r["custom_limit"],
                "bonusTokens": int(r["bonus_tokens"] or 0),
                "resetOffsetTokens": int(r["reset_offset_tokens"] or 0),
                "note": r["note"] or "",
                "updatedBy": r["updated_by"] or "",
                "updatedAt": r["updated_at"] or "",
            }
    return ov_map


def _build_user_token_record(
    user_row: Dict[str, Any],
    tier_policies: Dict[str, int],
    plans_map: Dict[str, Dict[str, Any]],
    subs_map: Dict[str, Dict[str, Any]],
    rag_map: Dict[str, Dict[str, int]],
    ai_map: Dict[str, Dict[str, int]],
    ov_map: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    uid = str(user_row["id"])
    email = str(user_row.get("email") or "")
    sub = subs_map.get(uid)
    plan_code = sub["planCode"] if sub else _normalize_tier(user_row.get("plan_tier"))
    plan_meta = plans_map.get(plan_code, {})
    plan_name = (
        (sub["planName"] if sub else None)
        or plan_meta.get("name")
        or TIER_LABELS.get(plan_code, "Gói Trải Nghiệm (FREE)")
    )

    rag_info = rag_map.get(uid, {})
    ai_info = ai_map.get(uid, {})
    ov = ov_map.get(uid, {})

    rag_tokens = int(rag_info.get("ragTokens", 0))
    embeddings_count = int(rag_info.get("embeddingsCount", 0))
    retrievals_count = int(rag_info.get("retrievalsCount", 0))
    llm_prompt = int(ai_info.get("llmPromptTokens", 0))
    llm_completion = int(ai_info.get("llmCompletionTokens", 0))
    llm_total = llm_prompt + llm_completion
    ai_jobs_count = int(ai_info.get("aiJobsCount", 0))
    questions_generated = int(ai_info.get("questionsGenerated", 0))
    copilot_msgs = int(ai_info.get("copilotMessagesCount", 0))

    raw_total_used = rag_tokens + llm_total
    reset_offset = int(ov.get("resetOffsetTokens", 0))
    effective_used = max(0, raw_total_used - reset_offset)

    tier_default_limit = int(tier_policies.get(plan_code, DEFAULT_TIER_TOKEN_LIMITS["FREE"]))
    custom_limit = ov.get("customLimit")
    bonus_tokens = int(ov.get("bonusTokens", 0))
    base_limit = int(custom_limit) if custom_limit is not None else tier_default_limit
    effective_limit = max(0, base_limit + bonus_tokens)
    remaining = max(0, effective_limit - effective_used)
    usage_pct = round((effective_used / effective_limit) * 100.0, 1) if effective_limit > 0 else 0.0

    return {
        "userId": uid,
        "email": email,
        "fullName": user_row.get("full_name") or email.split("@")[0],
        "role": user_row.get("role") or "lecturer",
        "department": user_row.get("department") or "",
        "planCode": plan_code,
        "planName": plan_name,
        "planExpiresAt": (sub["expiresAt"] if sub else None) or user_row.get("plan_expires_at"),
        "planMeta": plan_meta,
        "tierDefaultLimit": tier_default_limit,
        "customLimit": custom_limit,
        "bonusTokens": bonus_tokens,
        "effectiveLimit": effective_limit,
        "ragTokensUsed": rag_tokens,
        "embeddingsCount": embeddings_count,
        "retrievalsCount": retrievals_count,
        "llmPromptTokens": llm_prompt,
        "llmCompletionTokens": llm_completion,
        "llmTokensUsed": llm_total,
        "aiJobsCount": ai_jobs_count,
        "questionsGenerated": questions_generated,
        "copilotMessagesCount": copilot_msgs,
        "rawTotalTokensUsed": raw_total_used,
        "resetOffsetTokens": reset_offset,
        "effectiveTokensUsed": effective_used,
        "remainingTokens": remaining,
        "usagePercent": usage_pct,
        "isOverQuota": effective_limit > 0 and effective_used >= effective_limit,
        "overrideNote": ov.get("note", ""),
        "overrideUpdatedBy": ov.get("updatedBy", ""),
        "overrideUpdatedAt": ov.get("updatedAt", ""),
    }


@router.get("/system-overview")
def get_system_token_overview(db: Session = Depends(get_db)):
    """Thống kê quản lý Token toàn hệ thống 100% từ dữ liệu thực tế (auth.db, payment.db, rag.db, ai.db, admin.db)."""
    tier_policies = _load_tier_policies(db)
    plans_map = _load_plans_map()
    subs_map = _load_active_subscriptions_map()
    rag_map = _load_rag_usage_map()
    ai_map = _load_ai_usage_map()
    ov_map = _load_overrides_map()

    auth_users: List[Dict[str, Any]] = []
    try:
        with get_auth_connection() as a_conn:
            for r in a_conn.execute(
                "SELECT id, email, full_name, role, department, plan_tier, plan_expires_at FROM users"
            ).fetchall():
                auth_users.append(dict(r))
    except Exception:
        pass

    records = [
        _build_user_token_record(u, tier_policies, plans_map, subs_map, rag_map, ai_map, ov_map)
        for u in auth_users
    ]
    known_ids = {r["userId"] for r in records}

    # Include any external/service user_ids present in rag.db or ai.db for true system totals
    orphan_rag_tokens = sum(
        int(v.get("ragTokens", 0)) for uid, v in rag_map.items() if uid not in known_ids
    )
    orphan_llm_tokens = sum(
        int(v.get("llmPromptTokens", 0)) + int(v.get("llmCompletionTokens", 0))
        for uid, v in ai_map.items()
        if uid not in known_ids
    )
    total_rag_tokens = sum(r["ragTokensUsed"] for r in records) + orphan_rag_tokens
    total_llm_tokens = sum(r["llmTokensUsed"] for r in records) + orphan_llm_tokens
    total_system_tokens_used = total_rag_tokens + total_llm_tokens
    total_effective_used = sum(r["effectiveTokensUsed"] for r in records)
    total_allocated_quota = sum(r["effectiveLimit"] for r in records)
    over_quota_users = sum(1 for r in records if r["isOverQuota"])
    total_ai_jobs = sum(int(v.get("aiJobsCount", 0)) for v in ai_map.values())
    total_embeddings = sum(int(v.get("embeddingsCount", 0)) for v in rag_map.values())
    total_copilot_messages = sum(int(v.get("copilotMessagesCount", 0)) for v in ai_map.values())

    by_tier_map: Dict[str, Dict[str, Any]] = {
        code: {
            "tierCode": code,
            "tierName": plans_map.get(code, {}).get("name") or TIER_LABELS.get(code, code),
            "userCount": 0,
            "tokensUsed": 0,
            "totalQuota": 0,
            "tierDefaultLimit": tier_policies[code],
        }
        for code in tier_policies
    }
    for r in records:
        bucket = by_tier_map.setdefault(
            r["planCode"],
            {
                "tierCode": r["planCode"],
                "tierName": r["planName"],
                "userCount": 0,
                "tokensUsed": 0,
                "totalQuota": 0,
                "tierDefaultLimit": tier_policies.get(r["planCode"], DEFAULT_TIER_TOKEN_LIMITS["FREE"]),
            },
        )
        bucket["userCount"] += 1
        bucket["tokensUsed"] += r["effectiveTokensUsed"]
        bucket["totalQuota"] += r["effectiveLimit"]

    # Real model breakdown from ai.db -> generation_jobs
    by_model: List[Dict[str, Any]] = []
    ai_conn = get_ai_connection()
    if ai_conn:
        try:
            with ai_conn:
                for r in ai_conn.execute(
                    """
                    SELECT COALESCE(model_version, 'unknown') AS model,
                           COUNT(*) AS jobs_c,
                           COALESCE(SUM(total_generated), 0) AS q_gen,
                           COALESCE(SUM(COALESCE(prompt_tokens, 0) + COALESCE(completion_tokens, 0)), 0) AS tok_used
                    FROM generation_jobs
                    GROUP BY model_version
                    ORDER BY jobs_c DESC
                    """
                ).fetchall():
                    by_model.append(
                        {
                            "model": r["model"],
                            "jobsCount": int(r["jobs_c"] or 0),
                            "questionsGenerated": int(r["q_gen"] or 0),
                            "tokensUsed": int(r["tok_used"] or 0),
                        }
                    )
        except Exception:
            pass

    # Real daily activity trend from ai.db (generation_jobs) + rag.db (retrieval_logs)
    daily_map: Dict[str, Dict[str, Any]] = {}
    if ai_conn:
        try:
            with ai_conn:
                for r in ai_conn.execute(
                    """
                    SELECT substr(CAST(created_at AS TEXT), 1, 10) AS d,
                           COUNT(*) AS jobs_c,
                           COALESCE(SUM(total_generated), 0) AS q_gen
                    FROM generation_jobs
                    WHERE created_at IS NOT NULL
                    GROUP BY substr(CAST(created_at AS TEXT), 1, 10)
                    ORDER BY d ASC
                    """
                ).fetchall():
                    d = str(r["d"])
                    daily_map.setdefault(d, {"date": d, "jobs": 0, "retrievals": 0, "questionsGenerated": 0})
                    daily_map[d]["jobs"] = int(r["jobs_c"] or 0)
                    daily_map[d]["questionsGenerated"] = int(r["q_gen"] or 0)
        except Exception:
            pass
    r_conn = get_rag_connection()
    if r_conn:
        try:
            with r_conn:
                for r in r_conn.execute(
                    """
                    SELECT substr(CAST(created_at AS TEXT), 1, 10) AS d, COUNT(*) AS ret_c
                    FROM retrieval_logs
                    WHERE created_at IS NOT NULL
                    GROUP BY substr(CAST(created_at AS TEXT), 1, 10)
                    ORDER BY d ASC
                    """
                ).fetchall():
                    d = str(r["d"])
                    daily_map.setdefault(d, {"date": d, "jobs": 0, "retrievals": 0, "questionsGenerated": 0})
                    daily_map[d]["retrievals"] = int(r["ret_c"] or 0)
        except Exception:
            pass

    recent_adjustments: List[Dict[str, Any]] = []
    with _get_admin_sqlite() as conn:
        for r in conn.execute(
            "SELECT * FROM token_adjustment_logs ORDER BY id DESC LIMIT 15"
        ).fetchall():
            recent_adjustments.append(dict(r))

    top_users = sorted(
        records,
        key=lambda x: (x["effectiveTokensUsed"], x["aiJobsCount"]),
        reverse=True,
    )

    return {
        "summary": {
            "totalSystemTokensUsed": total_system_tokens_used,
            "totalEffectiveTokensUsed": total_effective_used,
            "totalRagTokens": total_rag_tokens,
            "totalLlmTokens": total_llm_tokens,
            "totalAllocatedQuota": total_allocated_quota,
            "systemUsagePercent": round((total_effective_used / total_allocated_quota) * 100.0, 1)
            if total_allocated_quota > 0
            else 0.0,
            "totalUsersTracked": len(records),
            "overQuotaUsers": over_quota_users,
            "totalAiJobs": total_ai_jobs,
            "totalEmbeddings": total_embeddings,
            "totalCopilotMessages": total_copilot_messages,
        },
        "tierPolicies": tier_policies,
        "byTier": list(by_tier_map.values()),
        "byModel": by_model,
        "dailyActivity": [daily_map[k] for k in sorted(daily_map.keys())][-14:],
        "topUsers": top_users,
        "recentAdjustments": recent_adjustments,
        "generatedAt": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
    }


@router.get("/users/{user_identifier}")
def get_user_token_details(user_identifier: str, db: Session = Depends(get_db)):
    """Chi tiết quản lý Token thực tế của từng người dùng xét theo gói cước đang sử dụng."""
    user_row = None
    with get_auth_connection() as a_conn:
        r = a_conn.execute(
            "SELECT id, email, full_name, role, department, plan_tier, plan_expires_at FROM users WHERE id = ? OR email = ? LIMIT 1",
            (user_identifier, user_identifier),
        ).fetchone()
        if r:
            user_row = dict(r)
    if not user_row:
        raise HTTPException(status_code=404, detail="Không tìm thấy người dùng để tra cứu token.")

    tier_policies = _load_tier_policies(db)
    plans_map = _load_plans_map()
    subs_map = _load_active_subscriptions_map()
    rag_map = _load_rag_usage_map()
    ai_map = _load_ai_usage_map()
    ov_map = _load_overrides_map()

    record = _build_user_token_record(user_row, tier_policies, plans_map, subs_map, rag_map, ai_map, ov_map)
    uid = record["userId"]

    recent_jobs: List[Dict[str, Any]] = []
    ai_conn = get_ai_connection()
    if ai_conn:
        try:
            with ai_conn:
                for r in ai_conn.execute(
                    """
                    SELECT id, model_version, status, total_requested, total_generated,
                           prompt_tokens, completion_tokens, created_at
                    FROM generation_jobs
                    WHERE user_id = ?
                    ORDER BY created_at DESC
                    LIMIT 12
                    """,
                    (uid,),
                ).fetchall():
                    recent_jobs.append(dict(r))
        except Exception:
            pass

    recent_retrievals: List[Dict[str, Any]] = []
    r_conn = get_rag_connection()
    if r_conn:
        try:
            with r_conn:
                for r in r_conn.execute(
                    """
                    SELECT id, query_text, matched_chunks_count, latency_ms, created_at
                    FROM retrieval_logs
                    WHERE user_id = ?
                    ORDER BY created_at DESC
                    LIMIT 10
                    """,
                    (uid,),
                ).fetchall():
                    recent_retrievals.append(dict(r))
        except Exception:
            pass

    adjustment_history: List[Dict[str, Any]] = []
    with _get_admin_sqlite() as conn:
        for r in conn.execute(
            "SELECT * FROM token_adjustment_logs WHERE user_id = ? ORDER BY id DESC LIMIT 15",
            (uid,),
        ).fetchall():
            adjustment_history.append(dict(r))

    return {
        "tokenProfile": record,
        "tierPolicies": tier_policies,
        "recentJobs": recent_jobs,
        "recentRetrievals": recent_retrievals,
        "adjustmentHistory": adjustment_history,
    }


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
    detail = get_user_token_details(user_identifier, db)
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

    updated = get_user_token_details(uid, db)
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
