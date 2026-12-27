# -*- coding: utf-8 -*-
"""Subscription lookup endpoint for payment-service."""

from __future__ import annotations

import sys
import uuid
from datetime import timedelta
from typing import Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from ..auth import _is_admin_actor, require_actor
from ..payment_helpers import (
    _count_actual_user_documents,
    _default_upload_limits_for_plan,
    _enrich_plan_upload_fields,
    _resolve_plan_token_limit,
)

router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


def _fetch_active_subscription(cursor, lookup_uids):
    ph = ",".join("?" for _ in lookup_uids)
    cursor.execute(
        f"""
        SELECT s.*,
               COALESCE(p.name, s.plan_code) AS plan_name,
               COALESCE(p.price_vnd, 0) AS plan_price_vnd,
               COALESCE(p.max_documents, 999999) AS max_documents,
               COALESCE(p.max_questions_month, 1000) AS max_questions_month,
               COALESCE(p.max_exams_month, 999999) AS max_exams_month,
               p.token_limit AS token_limit,
               p.max_upload_mb AS max_upload_mb,
               p.upload_burst_2m AS upload_burst_2m,
               p.upload_hourly AS upload_hourly,
               COALESCE(p.allow_qti_export, TRUE) AS allow_qti_export,
               COALESCE(p.allow_full_bloom, TRUE) AS allow_full_bloom
        FROM subscriptions s
        LEFT JOIN plans p ON s.plan_id = p.id OR UPPER(s.plan_code) = UPPER(p.code)
        WHERE s.user_id IN ({ph}) AND s.status = 'active'
        ORDER BY s.created_at DESC LIMIT 1
        """,
        tuple(lookup_uids),
    )
    return cursor.fetchone()


@router.get(
    "/subscription/my",
    tags=["quanta_tool"],
    description="Kiểm tra gói cước hiện tại và hạn mức tài nguyên của giảng viên.",
)
def get_my_subscription(
    user_id: str = Query(...),
    email: Optional[str] = Query(None),
    actor: Dict[str, str] = Depends(require_actor),
):
    m = _main()
    if isinstance(actor, dict) and not _is_admin_actor(actor):
        act_uid = str(actor.get("user_id") or "").strip()
        act_email = str(actor.get("email") or "").strip().lower()
        req_email = (email or "").strip().lower()
        if act_uid and user_id and act_uid.replace("__staff", "").replace("__stu", "") != user_id.replace("__staff", "").replace("__stu", ""):
            if not (act_email and req_email and act_email == req_email):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Bạn không có quyền xem gói cước của tài khoản khác.",
                )
    canonical_uid, candidate_uids, a_user = m.resolve_canonical_account_ids(
        user_id, email=email, auth_db_path=m.AUTH_DB_PATH, database_url=m.DATABASE_URL
    )
    lookup_uids = [u for u in candidate_uids if u] or [user_id]
    target_uid = canonical_uid or user_id
    now_naive = m._utc_now_naive()
    ph = ",".join("?" for _ in lookup_uids)

    conn = m.get_db_connection()
    cursor = conn.cursor()
    sub_row = _fetch_active_subscription(cursor, lookup_uids)

    try:
        if a_user and not sub_row:
            auth_email = (a_user.get("email") or "").strip().lower()
            raw_tier = (a_user.get("plan_tier") or "").strip().upper()
            if raw_tier in ["PRO", "STANDARD"]:
                raw_tier = "PRO_MONTH"
            if auth_email == "quizgen.ai.team@gmail.com" and not raw_tier:
                raw_tier = "PRO_YEAR"
            if raw_tier and raw_tier != "FREE":
                plan_exp = a_user.get("plan_expires_at")
                not_expired = True
                if plan_exp:
                    exp_time = m._parse_dt_naive(plan_exp)
                    if exp_time and now_naive > exp_time:
                        not_expired = False
                if not_expired:
                    cursor.execute("SELECT * FROM plans WHERE UPPER(code) = ? LIMIT 1", (raw_tier,))
                    p_match = cursor.fetchone()
                    p_id = p_match["id"] if p_match else (
                        "plan_pro_monthly" if raw_tier == "PRO_MONTH"
                        else "plan_pro_yearly" if raw_tier == "PRO_YEAR"
                        else "plan_enterprise" if raw_tier == "ENTERPRISE"
                        else f"plan_{raw_tier.lower()}"
                    )
                    auto_sub_id = f"sub_auto_sync_{uuid.uuid4().hex[:10]}"
                    now_str = now_naive.strftime("%Y-%m-%d %H:%M:%S")
                    cursor.execute(
                        "INSERT INTO subscriptions (id, user_id, plan_id, plan_code, status, starts_at, expires_at) VALUES (?, ?, ?, ?, 'active', ?, ?)",
                        (auto_sub_id, target_uid, p_id, raw_tier, now_str, plan_exp),
                    )
                    conn.commit()
                    sub_row = _fetch_active_subscription(cursor, lookup_uids)
    except Exception as e:
        print(f"[PAYMENT-SERVICE] Fallback auth sync warning: {e}")

    cursor.execute(f"SELECT * FROM user_quotas WHERE user_id IN ({ph}) LIMIT 1", tuple(lookup_uids))
    quota_row = cursor.fetchone()
    if not quota_row:
        reset_date = (now_naive + timedelta(days=30)).strftime("%Y-%m-%d")
        cursor.execute(
            "INSERT INTO user_quotas (user_id, plan_code, documents_used, questions_used_month, exams_used_month, quota_reset_date) VALUES (?, 'FREE', 0, 0, 0, ?)",
            (target_uid, reset_date),
        )
        conn.commit()
        cursor.execute("SELECT * FROM user_quotas WHERE user_id = ?", (target_uid,))
        quota_row = cursor.fetchone()

    actual_docs_used = _count_actual_user_documents(lookup_uids)
    docs_used_val = actual_docs_used if actual_docs_used is not None else int(quota_row["documents_used"] or 0)

    cursor.execute("SELECT * FROM plans WHERE code = 'FREE' LIMIT 1")
    free_plan = cursor.fetchone()
    fp_dict = dict(free_plan) if free_plan else {"code": "FREE", "price_vnd": 0}
    free_token_limit = _resolve_plan_token_limit(fp_dict.get("token_limit"), "FREE")

    if not sub_row:
        conn.close()
        _enrich_plan_upload_fields(fp_dict)
        return {
            "user_id": user_id,
            "canonical_user_id": target_uid,
            "plan_code": "FREE",
            "plan_name": free_plan["name"] if free_plan else "Gói Trải Nghiệm Miễn Phí",
            "status": "active",
            "is_free": True,
            "starts_at": None,
            "expires_at": None,
            "token_limit": free_token_limit,
            "effective_plan_code": "FREE",
            "effective_token_limit": free_token_limit,
            "quotas": {
                "max_documents": free_plan["max_documents"] if free_plan else 3,
                "documents_used": docs_used_val,
                "max_questions_month": free_plan["max_questions_month"] if free_plan else 50,
                "questions_used_month": quota_row["questions_used_month"],
                "max_exams_month": free_plan["max_exams_month"] if free_plan else 2,
                "exams_used_month": quota_row["exams_used_month"],
                "token_limit": free_token_limit,
                "max_upload_mb": fp_dict["max_upload_mb"],
                "upload_burst_2m": fp_dict["upload_burst_2m"],
                "upload_hourly": fp_dict["upload_hourly"],
                "allow_qti_export": bool(free_plan["allow_qti_export"]) if free_plan else False,
                "allow_full_bloom": bool(free_plan["allow_full_bloom"]) if free_plan else False,
            },
        }

    sub_data = dict(sub_row)
    free_plan_eff = None
    is_expired = False
    if sub_data.get("expires_at"):
        exp_time = m._parse_dt_naive(sub_data["expires_at"])
        if exp_time and now_naive > exp_time:
            is_expired = True
            cursor.execute("SELECT * FROM plans WHERE code = 'FREE' LIMIT 1")
            free_plan_eff = cursor.fetchone()
    conn.close()

    if is_expired:
        fp_d = dict(free_plan_eff) if free_plan_eff else {"code": "FREE", "price_vnd": 0}
        _enrich_plan_upload_fields(fp_d)
        return {
            "user_id": user_id,
            "canonical_user_id": target_uid,
            "subscription_id": sub_data["id"],
            "plan_id": fp_d.get("id") or sub_data["plan_id"],
            "plan_code": sub_data["plan_code"],
            "plan_name": sub_data["plan_name"],
            "status": "expired",
            "is_free": True,
            "starts_at": sub_data["starts_at"],
            "expires_at": sub_data["expires_at"],
            "token_limit": free_token_limit,
            "effective_plan_code": "FREE",
            "effective_token_limit": free_token_limit,
            "quotas": {
                "max_documents": int(fp_d.get("max_documents") if fp_d.get("max_documents") is not None else 5),
                "documents_used": docs_used_val,
                "max_questions_month": int(fp_d.get("max_questions_month") if fp_d.get("max_questions_month") is not None else 50),
                "questions_used_month": quota_row["questions_used_month"],
                "max_exams_month": int(fp_d.get("max_exams_month") if fp_d.get("max_exams_month") is not None else 2),
                "exams_used_month": quota_row["exams_used_month"],
                "token_limit": free_token_limit,
                "max_upload_mb": fp_d["max_upload_mb"],
                "upload_burst_2m": fp_d["upload_burst_2m"],
                "upload_hourly": fp_d["upload_hourly"],
                "allow_qti_export": bool(fp_d.get("allow_qti_export", False)),
                "allow_full_bloom": bool(fp_d.get("allow_full_bloom", False)),
            },
        }

    def_mb, def_burst, def_hourly = _default_upload_limits_for_plan(
        str(sub_data.get("plan_code") or "FREE"),
        int(sub_data.get("plan_price_vnd") or 0),
    )
    eff_mb = max(1, min(100, int(sub_data["max_upload_mb"]))) if sub_data.get("max_upload_mb") else def_mb
    eff_burst = max(1, min(50, int(sub_data["upload_burst_2m"]))) if sub_data.get("upload_burst_2m") else def_burst
    eff_hourly = max(1, min(500, int(sub_data["upload_hourly"]))) if sub_data.get("upload_hourly") else def_hourly
    plan_token_limit = _resolve_plan_token_limit(sub_data.get("token_limit"), sub_data.get("plan_code"))
    return {
        "user_id": user_id,
        "canonical_user_id": target_uid,
        "subscription_id": sub_data["id"],
        "plan_id": sub_data["plan_id"],
        "plan_code": sub_data["plan_code"],
        "plan_name": sub_data["plan_name"],
        "status": sub_data["status"],
        "is_free": sub_data["plan_code"] == "FREE",
        "starts_at": sub_data["starts_at"],
        "expires_at": sub_data["expires_at"],
        "token_limit": plan_token_limit,
        "effective_plan_code": sub_data["plan_code"],
        "effective_token_limit": plan_token_limit,
        "quotas": {
            "max_documents": sub_data["max_documents"],
            "documents_used": docs_used_val,
            "max_questions_month": sub_data["max_questions_month"],
            "questions_used_month": quota_row["questions_used_month"],
            "max_exams_month": sub_data["max_exams_month"],
            "exams_used_month": quota_row["exams_used_month"],
            "token_limit": plan_token_limit,
            "max_upload_mb": eff_mb,
            "upload_burst_2m": eff_burst,
            "upload_hourly": eff_hourly,
            "allow_qti_export": bool(sub_data["allow_qti_export"]),
            "allow_full_bloom": bool(sub_data["allow_full_bloom"]),
        },
    }
