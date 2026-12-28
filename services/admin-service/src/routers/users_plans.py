# -*- coding: utf-8 -*-
"""Admin user grant-plan and bulk-grant-plan routes."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import get_current_admin
from ..database import get_db
from ..models import AdminAuditLogDB
from ..shared import (
    AUTH_DB_PATH,
    BulkGrantPlanRequest,
    GrantPlanRequest,
    ROOT_ADMIN_EMAIL,
    get_auth_connection,
    get_payment_connection,
    is_postgres_active,
)
from .users_helpers import _ensure_user_columns, _normalize_granted_plan_tier

router = APIRouter()

@router.post("/users/{user_id}/grant-plan")
def grant_user_plan_endpoint(user_id: str, req: GrantPlanRequest, db: Session = Depends(get_db)):
    """Cấp gói dịch vụ và tùy biến Quota đặc quyền cho người dùng, đồng bộ trực tiếp sang auth.db và payment.db"""
    clean_actor = (req.actor_email or "").strip().lower() or ROOT_ADMIN_EMAIL

    # Chuẩn hóa mã gói cước (giữ nguyên gói tùy biến như ULTRA, TEAM, v.v.)
    norm_tier = _normalize_granted_plan_tier(req.plan_tier)

    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
    now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")

    expires_at_str = None
    if norm_tier != "FREE" and req.duration_days > 0:
        exp_date = now_dt + timedelta(days=req.duration_days)
        expires_at_str = exp_date.strftime("%Y-%m-%d %H:%M:%S")

    # Nếu hạ về FREE, reset quota về mặc định gói trải nghiệm nếu chưa truyền custom
    custom_quota_exams = req.custom_quota_exams if norm_tier != "FREE" else (req.custom_quota_exams if req.custom_quota_exams is not None else 2)
    custom_quota_storage_mb = req.custom_quota_storage_mb if norm_tier != "FREE" else (req.custom_quota_storage_mb if req.custom_quota_storage_mb is not None else 100)

    from shared.db_compat import resolve_canonical_account_ids, strip_scoped_user_suffix
    base_target_uid = strip_scoped_user_suffix(user_id)

    with get_auth_connection() as conn:
        user = conn.execute(
            "SELECT id, email, role, plan_tier FROM users WHERE id = ? OR id = ? LIMIT 1",
            (user_id, base_target_uid),
        ).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Không tìm thấy người dùng.")

        canonical_uid = str(user["id"]).strip()
        user_email = user["email"].strip().lower()

        # Đảm bảo schema có đủ các cột (an toàn transaction)
        _ensure_user_columns(conn)

        conn.execute(
            """UPDATE users 
               SET plan_tier = ?, plan_expires_at = ?, custom_quota_exams = ?, custom_quota_storage_mb = ?, updated_at = ?
               WHERE id = ?""",
            (norm_tier, expires_at_str, custom_quota_exams, custom_quota_storage_mb, now_str, canonical_uid)
        )
        conn.commit()

    _, all_target_uids, _ = resolve_canonical_account_ids(
        canonical_uid,
        email=user_email,
        auth_db_path=AUTH_DB_PATH,
    )
    sync_uids = [u for u in all_target_uids if u] or [canonical_uid]

    # [ĐỒNG BỘ ĐẶC QUYỀN SANG payment.db] - Đảm bảo User thực sự sở hữu Subscription và Quotas trên cả base ID & scoped ID
    try:
        p_conn = get_payment_connection()
        if p_conn:
            p_cur = p_conn.cursor()
            ph_sync = ",".join("?" for _ in sync_uids)
            # 1. Hủy mọi subscription đang active trước đó của user (gồm cả __staff / __stu nếu có)
            p_cur.execute(
                f"UPDATE subscriptions SET status = 'cancelled' WHERE user_id IN ({ph_sync}) AND status = 'active'",
                tuple(sync_uids),
            )

            if norm_tier != "FREE":
                # Lấy thông tin plan tương ứng trong payment.db
                p_cur.execute("SELECT id, name FROM plans WHERE code = ? LIMIT 1", (norm_tier,))
                plan_row = p_cur.fetchone()
                if plan_row:
                    plan_id = plan_row["id"]
                else:
                    plan_id = "plan_pro_monthly" if norm_tier == "PRO_MONTH" else "plan_pro_yearly" if norm_tier == "PRO_YEAR" else "plan_enterprise"

                sub_id = f"sub_admin_{uuid.uuid4().hex[:12]}"
                p_cur.execute(
                    """INSERT INTO subscriptions (id, user_id, plan_id, plan_code, status, starts_at, expires_at, created_at, updated_at)
                       VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?)""",
                    (sub_id, canonical_uid, plan_id, norm_tier, now_str, expires_at_str, now_str, now_str)
                )

                # Upsert user_quotas
                p_cur.execute("SELECT user_id FROM user_quotas WHERE user_id = ?", (canonical_uid,))
                q_row = p_cur.fetchone()
                reset_date = (now_dt + timedelta(days=30)).strftime("%Y-%m-%d")
                if q_row:
                    p_cur.execute(
                        f"UPDATE user_quotas SET plan_code = ?, updated_at = ? WHERE user_id IN ({ph_sync})",
                        (norm_tier, now_str, *sync_uids),
                    )
                else:
                    p_cur.execute(
                        """INSERT INTO user_quotas (user_id, plan_code, documents_used, questions_used_month, exams_used_month, quota_reset_date, updated_at)
                           VALUES (?, ?, 0, 0, 0, ?, ?)""",
                        (canonical_uid, norm_tier, reset_date, now_str)
                    )
            else:
                # Trả về FREE trong user_quotas trên mọi ID liên kết
                p_cur.execute(
                    f"UPDATE user_quotas SET plan_code = 'FREE', updated_at = ? WHERE user_id IN ({ph_sync})",
                    (now_str, *sync_uids),
                )

            p_conn.commit()
            p_conn.close()
            print(f"[ADMIN-SERVICE] Đồng bộ đặc quyền thành công gói {norm_tier} sang payment.db cho {user_email}")
    except Exception as e:
        print(f"[ADMIN-SERVICE - WARNING] Lỗi đồng bộ sang payment.db: {e}")

    dur_text = f"{req.duration_days} ngày" if req.duration_days > 0 else "Vĩnh viễn"
    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_GRANT_PLAN",
        detail=f"Cấp gói '{norm_tier}' (Thời hạn: {dur_text}, Đề thi: {req.custom_quota_exams}, RAG: {req.custom_quota_storage_mb}MB) cho {user_email}. Lý do: {req.reason or 'N/A'}",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã cấp thành công gói {norm_tier} cho {user_email}.",
        "userId": user_id,
        "planTier": norm_tier,
        "planExpiresAt": expires_at_str,
        "customQuotaExams": req.custom_quota_exams,
        "customQuotaStorageMb": req.custom_quota_storage_mb
    }

@router.post("/users/bulk-grant-plan")
@router.post("/admin/users/bulk-grant-plan")
def bulk_grant_plan_endpoint(req: BulkGrantPlanRequest, db: Session = Depends(get_db)):
    """Cấp gói dịch vụ và hạn mức hàng loạt cho danh sách người dùng"""
    if not req.user_ids:
        raise HTTPException(status_code=400, detail="Danh sách người dùng không được để trống.")
    
    clean_actor = (req.actor_email or "").strip().lower() or ROOT_ADMIN_EMAIL
    norm_tier = _normalize_granted_plan_tier(req.plan_tier)

    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
    now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
    expires_at_str = None
    if norm_tier != "FREE" and req.duration_days > 0:
        expires_at_str = (now_dt + timedelta(days=req.duration_days)).strftime("%Y-%m-%d %H:%M:%S")

    custom_quota_exams = req.custom_quota_exams if norm_tier != "FREE" else (req.custom_quota_exams if req.custom_quota_exams is not None else 2)
    custom_quota_storage_mb = req.custom_quota_storage_mb if norm_tier != "FREE" else (req.custom_quota_storage_mb if req.custom_quota_storage_mb is not None else 100)

    updated_emails = []
    with get_auth_connection() as conn:
        for uid in req.user_ids:
            user = conn.execute("SELECT id, email, status FROM users WHERE id = ?", (uid,)).fetchone()
            if not user or user["status"] == "deleted":
                continue
            u_email = user["email"].strip().lower()
            conn.execute(
                """UPDATE users 
                   SET plan_tier = ?, plan_expires_at = ?, custom_quota_exams = ?, custom_quota_storage_mb = ?, updated_at = ?
                   WHERE id = ?""",
                (norm_tier, expires_at_str, custom_quota_exams, custom_quota_storage_mb, now_str, uid)
            )
            updated_emails.append(u_email)
        conn.commit()

    from shared.db_compat import resolve_canonical_account_ids, strip_scoped_user_suffix

    # Đồng bộ sang payment.db
    try:
        p_conn = get_payment_connection()
        if p_conn:
            p_cur = p_conn.cursor()
            for uid in req.user_ids:
                canon_uid, all_uids, _ = resolve_canonical_account_ids(
                    strip_scoped_user_suffix(uid),
                    auth_db_path=AUTH_DB_PATH,
                )
                target_uid = canon_uid or strip_scoped_user_suffix(uid) or uid
                sync_uids = [u for u in all_uids if u] or [target_uid]
                ph_sync = ",".join("?" for _ in sync_uids)
                p_cur.execute(
                    f"UPDATE subscriptions SET status = 'cancelled' WHERE user_id IN ({ph_sync}) AND status = 'active'",
                    tuple(sync_uids),
                )
                if norm_tier != "FREE":
                    p_cur.execute("SELECT id FROM plans WHERE code = ? LIMIT 1", (norm_tier,))
                    p_row = p_cur.fetchone()
                    p_id = p_row["id"] if p_row else ("plan_pro_monthly" if norm_tier == "PRO_MONTH" else "plan_pro_yearly" if norm_tier == "PRO_YEAR" else "plan_enterprise")
                    sub_id = f"sub_bulk_{uuid.uuid4().hex[:12]}"
                    p_cur.execute(
                        """INSERT INTO subscriptions (id, user_id, plan_id, plan_code, status, starts_at, expires_at, created_at, updated_at)
                           VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?)""",
                        (sub_id, target_uid, p_id, norm_tier, now_str, expires_at_str, now_str, now_str)
                    )
                    reset_date = (now_dt + timedelta(days=30)).strftime("%Y-%m-%d")
                    p_cur.execute("SELECT user_id FROM user_quotas WHERE user_id = ?", (target_uid,))
                    if p_cur.fetchone():
                        p_cur.execute(
                            f"UPDATE user_quotas SET plan_code = ?, updated_at = ? WHERE user_id IN ({ph_sync})",
                            (norm_tier, now_str, *sync_uids),
                        )
                    else:
                        p_cur.execute(
                            """INSERT INTO user_quotas (user_id, plan_code, documents_used, questions_used_month, exams_used_month, quota_reset_date, updated_at)
                               VALUES (?, ?, 0, 0, 0, ?, ?)""",
                            (target_uid, norm_tier, reset_date, now_str)
                        )
                else:
                    p_cur.execute(
                        f"UPDATE user_quotas SET plan_code = 'FREE', updated_at = ? WHERE user_id IN ({ph_sync})",
                        (now_str, *sync_uids),
                    )
            p_conn.commit()
            p_conn.close()
    except Exception as e:
        print(f"[ADMIN-SERVICE - WARNING] Lỗi đồng bộ bulk plan sang payment.db: {e}")

    dur_text = f"{req.duration_days} ngày" if req.duration_days > 0 else "Vĩnh viễn"
    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_BULK_GRANT_PLAN",
        detail=f"Cấp gói hàng loạt '{norm_tier}' ({dur_text}) cho {len(updated_emails)} tài khoản: {', '.join(updated_emails[:5])}{'...' if len(updated_emails) > 5 else ''}. Lý do: {req.reason or 'N/A'}",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã cấp thành công gói {norm_tier} cho {len(updated_emails)} tài khoản.",
        "updatedCount": len(updated_emails),
        "planTier": norm_tier,
        "planExpiresAt": expires_at_str
    }
