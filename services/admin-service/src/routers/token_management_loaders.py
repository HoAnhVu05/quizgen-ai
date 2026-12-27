# -*- coding: utf-8 -*-
"""DB loaders & token usage aggregation helpers for admin token management."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..models import AdminConfigDB
from ..shared import (
    get_ai_connection,
    get_auth_connection,
    get_payment_connection,
    get_rag_connection,
)
from shared.db_compat import is_postgres_active, open_db_connection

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
    import sys as _sys
    _facade = _sys.modules.get(f"{__package__}.token_management")
    _db_path = getattr(_facade, "ADMIN_DB_PATH", ADMIN_DB_PATH) if _facade is not None else ADMIN_DB_PATH
    conn = open_db_connection(_db_path, search_path="admin,public")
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

