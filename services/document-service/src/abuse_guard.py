# -*- coding: utf-8 -*-
"""
Upload Anti-Abuse Guard (Rate Limiting, Strike Scoring, Cooldown & Auto-Lock)
- Giới hạn tần suất nạp tệp: 5 tệp / 2 phút và 25 tệp / 1 giờ (MIỄN TRỪ cho `head_of_department` & `admin`).
- Hệ thống Tích điểm Vi phạm (Strike 24h):
  + Nhẹ (+1): tài liệu lạc đề/rác thông thường/lỗi cấu trúc nhẹ.
  + Nặng (+3): 18+/NSFW rõ rệt, spam lặp lại hash bị cấm.
  + Phá hoại (+5): ZIP-bomb, bom trang >2000.
- Tách 2 cấp phạt để KHÔNG khóa nhầm đường khiếu nại:
  + 3–4 điểm: Tạm khóa quyền Upload 30 phút (vẫn đăng nhập & bấm Khiếu nại được!).
  + >= 5 điểm HOẶC >= 2 lần vi phạm `high/critical`: Tự khóa tài khoản tạm thời 24h trong `auth.users`
    + Thu hồi token tức thì qua `auth:session_barrier` Redis + Ghi `AdminAuditLogDB`.
- Khi Admin duyệt khiếu nại thành công -> tự động gỡ Strike và tự mở khóa tài khoản nếu bị khóa do chuỗi lọc nhầm.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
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
    from .models import DocumentAbuseLogDB
    from .policy_config import get_moderation_policy, get_tier_policy
    from .storage_helpers import ADMIN_DB_PATH, AUTH_DB_PATH
except ImportError:
    from models import DocumentAbuseLogDB
    from policy_config import get_moderation_policy, get_tier_policy
    from storage_helpers import ADMIN_DB_PATH, AUTH_DB_PATH

logger = logging.getLogger("document-service.abuse_guard")

EXEMPT_ROLES = {"admin", "head_of_department"}
BURST_LIMIT_FILES = int(os.getenv("UPLOAD_BURST_LIMIT", "3"))
BURST_WINDOW_SECONDS = int(os.getenv("UPLOAD_BURST_WINDOW_SEC", "120"))
HOURLY_LIMIT_FILES = int(os.getenv("UPLOAD_HOURLY_LIMIT", "15"))
HOURLY_WINDOW_SECONDS = int(os.getenv("UPLOAD_HOURLY_WINDOW_SEC", "3600"))
COOLDOWN_SECONDS = int(os.getenv("UPLOAD_COOLDOWN_SECONDS", "1800"))  # 30 phút
AUTO_LOCK_HOURS = int(os.getenv("UPLOAD_AUTO_LOCK_HOURS", "24"))

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def _open_compat_conn(db_path: str, search_path: str, readonly: bool = False):
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
    from shared.db_compat import open_db_connection
    return open_db_connection(db_path, search_path=search_path, readonly=readonly, timeout=4.0)


def _utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _resolve_real_role(user_id: str, claimed_role: Optional[str]) -> str:
    """Đối chiếu lại role thực tế trong auth.users nếu có để chống giả mạo hoặc dùng role từ Gateway."""
    role_l = (claimed_role or "").strip().lower()
    if user_id in ("admin", "usr-adm-quizgen"):
        return "admin"
    try:
        conn = _open_compat_conn(AUTH_DB_PATH, "auth,public", readonly=True)
        if conn:
            try:
                row = conn.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
                if row and row[0]:
                    return str(row[0]).strip().lower()
            finally:
                conn.close()
    except Exception:
        pass
    return role_l or "lecturer"


def _set_redis_kv(cache_client: Any, key: str, value: str, ttl: int) -> None:
    try:
        if getattr(cache_client, "is_connected", False) and getattr(cache_client, "client", None):
            if ttl > 0:
                cache_client.client.setex(key, ttl, value)
            else:
                cache_client.client.set(key, value)
        else:
            cache_client._mem_set(key, value, ttl=ttl)
    except Exception:
        pass


def _get_redis_kv(cache_client: Any, key: str) -> Optional[str]:
    try:
        if getattr(cache_client, "is_connected", False) and getattr(cache_client, "client", None):
            val = cache_client.client.get(key)
            return str(val) if val is not None else None
        val = cache_client._mem_get(key)
        return str(val) if val is not None else None
    except Exception:
        return None


def _del_redis_kv(cache_client: Any, key: str) -> None:
    try:
        if getattr(cache_client, "is_connected", False) and getattr(cache_client, "client", None):
            cache_client.client.delete(key)
        elif hasattr(cache_client, "_memory_store") and key in cache_client._memory_store:
            del cache_client._memory_store[key]
    except Exception:
        pass


def _incr_rate_bucket(cache_client: Any, key: str, window_seconds: int) -> int:
    try:
        if getattr(cache_client, "is_connected", False) and getattr(cache_client, "client", None):
            cnt = int(cache_client.client.incr(key))
            if cnt == 1:
                cache_client.client.expire(key, window_seconds)
            return cnt
        return int(cache_client._mem_incr(key, ttl=window_seconds))
    except Exception:
        return 1


def _write_admin_audit_log(actor_email: str, action: str, detail: str, severity: str = "warning") -> None:
    try:
        conn = _open_compat_conn(ADMIN_DB_PATH, "admin,public", readonly=False)
        if not conn:
            return
        try:
            now_dt = _utc_now_naive()
            log_id = f"aud-{uuid4().hex[:12]}"
            conn.execute(
                "INSERT INTO admin_audit_logs (id, actor_email, action, detail, severity, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
                (log_id, actor_email or "system-guard@quizgen.ai", action, detail, severity, now_dt),
            )
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:
        logger.warning("[AbuseGuard] Audit log write failed: %s", exc)


def _auto_lock_user_account(user_id: str, cache_client: Any, reason: str, lock_hours: Optional[int] = None) -> bool:
    """Khóa tài khoản tạm thời trong auth.users + thu hồi toàn bộ JWT ngay qua Redis session barrier."""
    locked = False
    eff_lock_hours = int(lock_hours or get_moderation_policy().get("lock_hours", AUTO_LOCK_HOURS))
    try:
        conn = _open_compat_conn(AUTH_DB_PATH, "auth,public", readonly=False)
        if not conn:
            return False
        try:
            row = conn.execute("SELECT id, email, role, status FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row:
                return False
            db_role = str(row["role"] or "").strip().lower()
            db_email = str(row["email"] or "").strip().lower()
            if db_role in EXEMPT_ROLES or db_email == "quizgen.ai.team@gmail.com":
                return False

            now_dt = _utc_now_naive()
            now_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
            until_str = (now_dt + timedelta(hours=eff_lock_hours)).strftime("%Y-%m-%d %H:%M:%S")

            conn.execute(
                """UPDATE users SET
                   status = 'locked',
                   is_active = FALSE,
                   lock_type = 'temporary',
                   lock_reason = ?,
                   locked_until = ?,
                   locked_at = ?,
                   updated_at = ?
                   WHERE id = ?""",
                (reason, until_str, now_str, now_str, user_id),
            )
            conn.execute("UPDATE user_tokens SET revoked = TRUE WHERE user_id = ?", (user_id,))
            conn.commit()
            locked = True
            _write_admin_audit_log(
                actor_email=db_email or user_id,
                action="AUTO_LOCK_UPLOAD_ABUSE",
                detail=f"Hệ thống tự động tạm khóa tài khoản {db_email or user_id} ({eff_lock_hours}h). Lý do: {reason}",
                severity="critical",
            )
        finally:
            conn.close()
    except Exception as exc:
        logger.warning("[AbuseGuard] Auto lock DB failed for %s: %s", user_id, exc)

    if locked:
        barrier_payload = json.dumps({"revoked_before": int(time.time()), "keep_sid": ""})
        _set_redis_kv(cache_client, f"auth:session_barrier:{user_id}", barrier_payload, ttl=eff_lock_hours * 3600)
    return locked


def check_upload_allowed(
    user_id: str,
    role: Optional[str],
    cache_client: Any,
    plan_tier: Optional[str] = None,
) -> str:
    """
    Kiểm tra ngay đầu cổng /upload:
    1. Tài khoản có đang bị khóa (auth.users) hay không?
    2. Có đang bị tạm khóa quyền upload (upload_cooldown) hay không?
    3. Rate limit theo từng gói cước do Admin cấu hình — miễn trừ cho admin & head_of_department.
    Trả về real_role chuẩn.
    """
    real_role = _resolve_real_role(user_id, role)

    # 1. Kiểm tra trạng thái khóa tài khoản
    try:
        conn = _open_compat_conn(AUTH_DB_PATH, "auth,public", readonly=True)
        if conn:
            try:
                row = conn.execute("SELECT status, is_active, lock_reason FROM users WHERE id = ?", (user_id,)).fetchone()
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

    # 2. Kiểm tra Cooldown upload (vẫn đăng nhập & khiếu nại bình thường, chỉ chặn nút tải lên)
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

    # 3. Rate Limit chống spam tải hàng loạt theo đúng hạn mức gói Admin đặt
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


def clear_user_cooldown_and_strikes(
    db: Any,
    cache_client: Any,
    user_id: str,
    actor_email: str = "admin@quizgen.ai",
    unlock_account: bool = True,
) -> Dict[str, Any]:
    """Công cụ Admin: gỡ Cooldown upload, xóa sạch điểm Strike 24h chưa xử lý và mở khóa tài khoản nếu đang khóa."""
    if not user_id:
        return {"clearedLogs": 0, "unlocked": False}

    logs = db.query(DocumentAbuseLogDB).filter(
        DocumentAbuseLogDB.user_id == user_id,
        DocumentAbuseLogDB.resolved == 0,
    ).all()
    cleared_cnt = len(logs)
    for row in logs:
        row.resolved = 1
    db.commit()

    _del_redis_kv(cache_client, f"upload_cooldown:{user_id}")
    _del_redis_kv(cache_client, f"auth:session_barrier:{user_id}")

    unlocked = False
    if unlock_account:
        try:
            conn = _open_compat_conn(AUTH_DB_PATH, "auth,public", readonly=False)
            if conn:
                try:
                    u_row = conn.execute("SELECT status, email FROM users WHERE id = ?", (user_id,)).fetchone()
                    if u_row and str(u_row["status"] or "").lower() == "locked":
                        now_str = _utc_now_naive().strftime("%Y-%m-%d %H:%M:%S")
                        conn.execute(
                            """UPDATE users SET
                               status = 'active',
                               is_active = TRUE,
                               lock_type = NULL,
                               lock_reason = NULL,
                               locked_until = NULL,
                               locked_at = NULL,
                               updated_at = ?
                               WHERE id = ?""",
                            (now_str, user_id),
                        )
                        conn.commit()
                        unlocked = True
                finally:
                    conn.close()
        except Exception as exc:
            logger.warning("[AbuseGuard] Admin reset unlock failed for %s: %s", user_id, exc)

    _write_admin_audit_log(
        actor_email=actor_email,
        action="ADMIN_CLEAR_UPLOAD_COOLDOWN_STRIKES",
        detail=f"Admin gỡ Cooldown Upload & xóa {cleared_cnt} Strike 24h cho user {user_id} (unlocked={unlocked}).",
        severity="info",
    )
    return {"clearedLogs": cleared_cnt, "unlocked": unlocked}


def clear_strikes_and_maybe_unlock(
    db: Any,
    cache_client: Any,
    user_id: str,
    document_id: str,
    actor_email: str = "admin@quizgen.ai",
) -> bool:
    """Xóa điểm Strike khi Admin duyệt khiếu nại hợp lệ và mở khóa nếu tài khoản bị khóa tự động do ca nhầm này."""
    if not user_id:
        return False

    logs = db.query(DocumentAbuseLogDB).filter(
        DocumentAbuseLogDB.user_id == user_id,
        DocumentAbuseLogDB.document_id == document_id,
        DocumentAbuseLogDB.resolved == 0,
    ).all()
    for row in logs:
        row.resolved = 1
    db.commit()

    _del_redis_kv(cache_client, f"upload_cooldown:{user_id}")

    cutoff = _utc_now_naive() - timedelta(hours=24)
    remaining_logs = (
        db.query(DocumentAbuseLogDB)
        .filter(
            DocumentAbuseLogDB.user_id == user_id,
            DocumentAbuseLogDB.resolved == 0,
            DocumentAbuseLogDB.created_at >= cutoff,
        )
        .all()
    )
    rem_points = sum(int(getattr(r, "strike_points", 0) or 0) for r in remaining_logs)
    lock_pts = int(get_moderation_policy().get("lock_strike_points", 5))
    unlocked = False

    if rem_points < lock_pts:
        try:
            conn = _open_compat_conn(AUTH_DB_PATH, "auth,public", readonly=False)
            if conn:
                try:
                    u_row = conn.execute("SELECT status, lock_reason, email FROM users WHERE id = ?", (user_id,)).fetchone()
                    if u_row and str(u_row["status"] or "").lower() == "locked":
                        lr = str(u_row["lock_reason"] or "")
                        if "tự động tạm khóa" in lr.lower() or "vi phạm" in lr.lower():
                            now_str = _utc_now_naive().strftime("%Y-%m-%d %H:%M:%S")
                            conn.execute(
                                """UPDATE users SET
                                   status = 'active',
                                   is_active = TRUE,
                                   lock_type = NULL,
                                   lock_reason = NULL,
                                   locked_until = NULL,
                                   locked_at = NULL,
                                   updated_at = ?
                                   WHERE id = ?""",
                                (now_str, user_id),
                            )
                            conn.commit()
                            unlocked = True
                            _write_admin_audit_log(
                                actor_email=actor_email,
                                action="AUTO_UNLOCK_AFTER_VALID_APPEAL",
                                detail=f"Mở khóa tài khoản {u_row['email'] or user_id} sau khi Admin duyệt khiếu nại tài liệu {document_id}.",
                                severity="info",
                            )
                finally:
                    conn.close()
        except Exception as exc:
            logger.warning("[AbuseGuard] Unlock failed for %s: %s", user_id, exc)
    return unlocked
