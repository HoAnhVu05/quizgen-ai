# -*- coding: utf-8 -*-
"""Admin token management router (facade combining overview, actions & internal routes)."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger("admin-service.tokens")

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..shared import get_ai_connection, get_auth_connection, get_rag_connection
from .token_management_actions import (
    TierTokenPolicyRequest,
    UserTokenAdjustRequest,
    adjust_user_tokens,
    get_internal_user_token_override,
    internal_router,
    router as _actions_router,
    update_tier_token_policies,
)
from .token_management_loaders import (
    ADMIN_DB_PATH,
    DEFAULT_TIER_TOKEN_LIMITS,
    TIER_LABELS,
    _build_user_alias_map,
    _build_user_token_record,
    _canonical_uid,
    _get_admin_sqlite,
    _load_active_subscriptions_map,
    _load_ai_usage_map,
    _load_overrides_map,
    _load_plans_map,
    _load_rag_usage_map,
    _load_tier_policies,
    _normalize_tier,
)

router = APIRouter(prefix="/tokens", tags=["Token Management"])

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

    # Real model breakdown & daily trend from ai.db -> generation_jobs (single connection lifecycle)
    by_model: List[Dict[str, Any]] = []
    daily_map: Dict[str, Dict[str, Any]] = {}
    ai_conn = get_ai_connection()
    if ai_conn:
        with ai_conn:
            try:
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
            except Exception as err:
                logger.warning("Failed loading ai model breakdown: %s", err)
            try:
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
            except Exception as err:
                logger.warning("Failed loading ai daily trend: %s", err)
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


router.include_router(_actions_router)
