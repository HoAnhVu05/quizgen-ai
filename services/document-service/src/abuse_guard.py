# -*- coding: utf-8 -*-
"""
Upload Anti-Abuse Guard (Rate Limiting, Strike Scoring, Cooldown & Auto-Lock).
"""

from __future__ import annotations

import json
import logging
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

try:
    from fastapi import HTTPException, status
except ImportError:  # pragma: no cover
    class HTTPException(Exception):
        def __init__(self, status_code: int = 400, detail: str = ""):
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

    class _StatusStub:
        HTTP_403_FORBIDDEN = 403
        HTTP_429_TOO_MANY_REQUESTS = 429

    status = _StatusStub()

try:
    from .abuse_guard_store import (
        AUTO_LOCK_HOURS,
        BURST_LIMIT_FILES,
        BURST_WINDOW_SECONDS,
        COOLDOWN_SECONDS,
        EXEMPT_ROLES,
        HOURLY_LIMIT_FILES,
        HOURLY_WINDOW_SECONDS,
        _auto_lock_user_account,
        _del_redis_kv,
        _get_redis_kv,
        _incr_rate_bucket,
        _open_compat_conn,
        _resolve_real_role,
        _set_redis_kv,
        _utc_now_naive,
        _write_admin_audit_log,
        bind_facade as _bind_store_facade,
        clear_strikes_and_maybe_unlock,
        clear_user_cooldown_and_strikes,
    )
    from .models import DocumentAbuseLogDB
    from .policy_config import get_moderation_policy, get_tier_policy
    from .storage_helpers import ADMIN_DB_PATH, AUTH_DB_PATH
except ImportError:
    _here = str(Path(__file__).resolve().parent)
    if _here not in sys.path:
        sys.path.insert(0, _here)
    from abuse_guard_store import (
        AUTO_LOCK_HOURS,
        BURST_LIMIT_FILES,
        BURST_WINDOW_SECONDS,
        COOLDOWN_SECONDS,
        EXEMPT_ROLES,
        HOURLY_LIMIT_FILES,
        HOURLY_WINDOW_SECONDS,
        _auto_lock_user_account,
        _del_redis_kv,
        _get_redis_kv,
        _incr_rate_bucket,
        _open_compat_conn,
        _resolve_real_role,
        _set_redis_kv,
        _utc_now_naive,
        _write_admin_audit_log,
        bind_facade as _bind_store_facade,
        clear_strikes_and_maybe_unlock,
        clear_user_cooldown_and_strikes,
    )
    from models import DocumentAbuseLogDB
    from policy_config import get_moderation_policy, get_tier_policy
    from storage_helpers import ADMIN_DB_PATH, AUTH_DB_PATH

logger = logging.getLogger("document-service.abuse_guard")
_bind_store_facade(sys.modules[__name__])


def check_upload_allowed(
    user_id: str,
    role: Optional[str],
    cache_client: Any,
    plan_tier: Optional[str] = None,
) -> str:
    """Kiểm tra khóa tài khoản, cooldown upload và rate limit theo gói cước ngay đầu cổng /upload."""
    real_role = _resolve_real_role(user_id, role)

    try:
        from .abuse_guard_store import _canonical_uid
        canon_uid = _canonical_uid(user_id)
        conn = _open_compat_conn(AUTH_DB_PATH, "auth,public", readonly=True)
        if conn:
            try:
                row = conn.execute("SELECT status, is_active, lock_reason FROM users WHERE id = ?", (canon_uid,)).fetchone()
                if row:
                    u_status = str(row["status"] or "active").strip().lower()
                    if u_status == "locked" or row["is_active"] in (0, False):
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail=row["lock_reason"] or "Tài khoản đang bị khóa do vi phạm quy chuẩn tải tài liệu.",
                        )
            finally:
                conn.close()
    except HTTPException:
        raise
    except Exception:
        pass

    if real_role in EXEMPT_ROLES:
        return real_role

    cd_raw = _get_redis_kv(cache_client, f"upload_cooldown:{user_id}")
    if cd_raw:
        try:
            cd_data = json.loads(cd_raw)
            until_ts = float(cd_data.get("until", 0))
            if until_ts > time.time():
                rem = int(max(1, until_ts - time.time()))
                mins = max(1, (rem + 59) // 60)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=f"Quyền tải tài liệu đang tạm khóa khoảng {mins} phút do vi phạm quy chuẩn liên tiếp. Bạn vẫn có thể bấm Khiếu nại ở file bị chặn nếu hệ thống lọc nhầm.",
                )
        except HTTPException:
            raise
        except Exception:
            pass

    tier_policy = get_tier_policy(plan_tier or "FREE", real_role)
    burst_limit = int(tier_policy.get("burst_2m") or BURST_LIMIT_FILES)
    hourly_limit = int(tier_policy.get("hourly") or HOURLY_LIMIT_FILES)

    burst_slot = int(time.time() // BURST_WINDOW_SECONDS)
    burst_cnt = _incr_rate_bucket(cache_client, f"ratelimit:upload_burst:{user_id}:{burst_slot}", BURST_WINDOW_SECONDS + 5)
    if burst_cnt > burst_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Bạn đang tải lên quá nhanh theo gói {plan_tier or 'FREE'} (tối đa {burst_limit} tệp mỗi {BURST_WINDOW_SECONDS // 60} phút). Vui lòng đợi ít phút trước khi tải tiếp.",
        )

    hour_slot = int(time.time() // HOURLY_WINDOW_SECONDS)
    hour_cnt = _incr_rate_bucket(cache_client, f"ratelimit:upload_hour:{user_id}:{hour_slot}", HOURLY_WINDOW_SECONDS + 10)
    if hour_cnt > hourly_limit:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Bạn đã chạm giới hạn {hourly_limit} tệp/giờ của gói {plan_tier or 'FREE'}. Vui lòng thử lại sau.",
        )

    return real_role


def get_user_upload_guard_status(db: Any, user_id: str, role: Optional[str], cache_client: Any) -> Dict[str, Any]:
    real_role = _resolve_real_role(user_id, role)
    cutoff = _utc_now_naive() - timedelta(hours=24)
    logs = (
        db.query(DocumentAbuseLogDB)
        .filter(
            DocumentAbuseLogDB.user_id == user_id,
            DocumentAbuseLogDB.resolved == 0,
            DocumentAbuseLogDB.created_at >= cutoff,
        )
        .all()
    )
    points = sum(int(getattr(l, "strike_points", 0) or 0) for l in logs)
    cd_raw = _get_redis_kv(cache_client, f"upload_cooldown:{user_id}")
    cooldown_sec = 0
    cooldown_until = None
    if cd_raw:
        try:
            cd_data = json.loads(cd_raw)
            until_ts = float(cd_data.get("until", 0))
            if until_ts > time.time():
                cooldown_sec = int(until_ts - time.time())
                cooldown_until = datetime.fromtimestamp(until_ts).strftime("%H:%M %d/%m")
        except Exception:
            pass

    mod_policy = get_moderation_policy()
    cd_pts = int(mod_policy.get("cooldown_strike_points", 3))
    lock_pts = int(mod_policy.get("lock_strike_points", 5))
    warning_level = "none"
    if cooldown_sec > 0 or points >= cd_pts:
        warning_level = "cooldown"
    elif points >= max(1, cd_pts - 1):
        warning_level = "warning"

    return {
        "strikePoints24h": points,
        "cooldownStrikePoints": cd_pts,
        "lockStrikePoints": lock_pts,
        "unresolvedViolations24h": len(logs),
        "warningLevel": warning_level,
        "isCooldownActive": cooldown_sec > 0 and real_role not in EXEMPT_ROLES,
        "cooldownRemainingSeconds": cooldown_sec if real_role not in EXEMPT_ROLES else 0,
        "cooldownUntil": cooldown_until,
        "exemptFromRateLimit": real_role in EXEMPT_ROLES,
    }


def get_users_cooldown_map(cache_client: Any, user_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    """Tra cứu trạng thái Cooldown Redis hiện hành theo danh sách user_id để hiển thị trên Admin Portal."""
    out: Dict[str, Dict[str, Any]] = {}
    now_ts = time.time()
    for uid in {str(u).strip() for u in (user_ids or []) if str(u).strip()}:
        cd_raw = _get_redis_kv(cache_client, f"upload_cooldown:{uid}")
        if not cd_raw:
            continue
        try:
            cd_data = json.loads(cd_raw)
            until_ts = float(cd_data.get("until", 0))
            if until_ts > now_ts:
                out[uid] = {
                    "isCooldownActive": True,
                    "cooldownRemainingSeconds": max(1, int(until_ts - now_ts)),
                    "cooldownUntil": datetime.fromtimestamp(until_ts).strftime("%H:%M %d/%m"),
                }
        except Exception:
            pass
    return out


def record_violation_and_enforce(
    db: Any,
    cache_client: Any,
    user_id: str,
    user_email: Optional[str],
    role: Optional[str],
    document_id: Optional[str],
    filename: str,
    violation_type: str,
    severity: str,
    detail: str,
) -> Dict[str, Any]:
    """Ghi nhận vi phạm, cộng điểm Strike 24h theo cấu hình Admin và trả thông điệp cảnh báo rõ ràng."""
    real_role = _resolve_real_role(user_id, role)
    mod_policy = get_moderation_policy()
    pts_low = int(mod_policy.get("strike_points_low", 1) or 1)
    pts_high = int(mod_policy.get("strike_points_high", 3) or 3)
    pts_critical = int(mod_policy.get("strike_points_critical", 5) or 5)
    pts = pts_critical if severity == "critical" else (pts_high if severity == "high" else pts_low)

    log_row = DocumentAbuseLogDB(
        id=f"ab-{uuid4().hex[:12]}",
        user_id=user_id,
        user_email=user_email or None,
        document_id=document_id,
        filename=(filename or "")[:250],
        violation_type=violation_type,
        severity=severity,
        strike_points=pts,
        action_taken="quarantined",
        detail=detail[:800],
        resolved=0,
    )
    db.add(log_row)
    db.commit()

    cutoff = _utc_now_naive() - timedelta(hours=24)
    recent_logs = (
        db.query(DocumentAbuseLogDB)
        .filter(
            DocumentAbuseLogDB.user_id == user_id,
            DocumentAbuseLogDB.resolved == 0,
            DocumentAbuseLogDB.created_at >= cutoff,
        )
        .all()
    )
    total_points = sum(int(getattr(r, "strike_points", 0) or 0) for r in recent_logs)
    cd_pts = int(mod_policy.get("cooldown_strike_points", 3))
    cd_mins = int(mod_policy.get("cooldown_minutes", 30))
    lock_pts = int(mod_policy.get("lock_strike_points", 5))
    lock_hrs = int(mod_policy.get("lock_hours", 24))

    if real_role in EXEMPT_ROLES:
        return {
            "action": "logged_exempt",
            "points24h": total_points,
            "lockStrikePoints": lock_pts,
            "locked": False,
            "warningMessage": f"Cảnh báo nội dung (+{pts} điểm, tổng 24h: {total_points}/{lock_pts} — tài khoản quản trị/trưởng bộ môn được miễn khóa).",
        }

    if total_points >= lock_pts or severity == "critical":
        reason = f"Hệ thống tự động tạm khóa {lock_hrs} giờ do tích lũy {total_points}/{lock_pts} điểm vi phạm ({violation_type})."
        was_locked = _auto_lock_user_account(user_id, cache_client, reason, lock_hours=lock_hrs)
        if was_locked:
            log_row.action_taken = "account_locked"
            db.commit()
            return {
                "action": "account_locked",
                "points24h": total_points,
                "lockStrikePoints": lock_pts,
                "locked": True,
                "warningMessage": f"Tài khoản đã bị tạm khóa {lock_hrs} giờ (vi phạm {total_points}/{lock_pts} điểm). Bạn có thể gửi yêu cầu hỗ trợ mở khóa tại màn hình đăng nhập.",
            }

    if total_points >= cd_pts:
        cd_secs = cd_mins * 60
        until_ts = time.time() + cd_secs
        _set_redis_kv(
            cache_client,
            f"upload_cooldown:{user_id}",
            json.dumps({"until": until_ts, "reason": detail[:200]}),
            ttl=cd_secs,
        )
        log_row.action_taken = "upload_cooldown"
        db.commit()
        _write_admin_audit_log(
            actor_email=user_email or user_id,
            action="UPLOAD_COOLDOWN_TRIGGERED",
            detail=f"Tạm khóa quyền tải lên {cd_mins} phút đối với {user_email or user_id} (Strike 24h: {total_points}/{lock_pts}).",
            severity="warning",
        )
        return {
            "action": "upload_cooldown",
            "points24h": total_points,
            "lockStrikePoints": lock_pts,
            "locked": False,
            "warningMessage": f"Cảnh báo mức nặng (+{pts} điểm, tổng 24h: {total_points}/{lock_pts}): Tạm khóa tải lên {cd_mins} phút. Lưu ý: chạm {lock_pts} điểm sẽ tạm khóa tài khoản {lock_hrs} giờ!",
        }

    return {
        "action": "quarantined",
        "points24h": total_points,
        "lockStrikePoints": lock_pts,
        "locked": False,
        "warningMessage": f"Cảnh báo vi phạm (+{pts} điểm, tổng 24h: {total_points}/{lock_pts}). Nếu tiếp tục đạt {cd_pts} điểm sẽ tạm dừng quyền tải {cd_mins} phút.",
    }
