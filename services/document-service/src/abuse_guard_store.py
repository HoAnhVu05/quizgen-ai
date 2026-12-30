# -*- coding: utf-8 -*-
"""DB, Redis, audit-log, auto-lock & admin unlock helpers for upload abuse guard."""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
from uuid import uuid4

try:
    from .models import DocumentAbuseLogDB
    from .policy_config import get_moderation_policy
    from .storage_helpers import ADMIN_DB_PATH, AUTH_DB_PATH
except ImportError:
    from models import DocumentAbuseLogDB
    from policy_config import get_moderation_policy
    from storage_helpers import ADMIN_DB_PATH, AUTH_DB_PATH

logger = logging.getLogger("document-service.abuse_guard")

EXEMPT_ROLES = {"admin", "head_of_department"}
BURST_LIMIT_FILES = int(os.getenv("UPLOAD_BURST_LIMIT", "3"))
BURST_WINDOW_SECONDS = int(os.getenv("UPLOAD_BURST_WINDOW_SEC", "120"))
HOURLY_LIMIT_FILES = int(os.getenv("UPLOAD_HOURLY_LIMIT", "15"))
HOURLY_WINDOW_SECONDS = int(os.getenv("UPLOAD_HOURLY_WINDOW_SEC", "3600"))
COOLDOWN_SECONDS = int(os.getenv("UPLOAD_COOLDOWN_SECONDS", "1800"))
AUTO_LOCK_HOURS = int(os.getenv("UPLOAD_AUTO_LOCK_HOURS", "24"))

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
_FACADE_MODULE: Any = None


def bind_facade(mod: Any) -> None:
    global _FACADE_MODULE
    _FACADE_MODULE = mod


def _fac(name: str, default: Any = None) -> Any:
    if _FACADE_MODULE is not None and hasattr(_FACADE_MODULE, name):
        return getattr(_FACADE_MODULE, name)
    return default


def _open_compat_conn(db_path: str, search_path: str, readonly: bool = False):
    if _REPO_ROOT not in sys.path:
        sys.path.insert(0, _REPO_ROOT)
    from shared.db_compat import open_db_connection
    return open_db_connection(db_path, search_path=search_path, readonly=readonly, timeout=4.0)


def _utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _canonical_uid(uid: str) -> str:
    raw = str(uid or "").strip()
    if not raw:
        return ""
    try:
        from shared.db_compat import strip_scoped_user_suffix
        return strip_scoped_user_suffix(raw)
    except Exception:
        import re as _re
        return _re.sub(r"__(?:staff|stu|student)$", "", raw)


def _candidate_uids(uid: str) -> list[str]:
    raw = str(uid or "").strip()
    canon = _canonical_uid(raw)
    return list(dict.fromkeys([c for c in (canon, raw) if c]))


def _resolve_real_role(user_id: str, claimed_role: Optional[str]) -> str:
    """Đối chiếu lại role thực tế trong auth.users nếu có để chống giả mạo hoặc dùng role từ Gateway."""
    role_l = (claimed_role or "").strip().lower()
    canon_uid = _canonical_uid(user_id)
    if canon_uid in ("admin", "usr-adm-quizgen"):
        return "admin"
    try:
        conn = _open_compat_conn(_fac("AUTH_DB_PATH", AUTH_DB_PATH), "auth,public", readonly=True)
        if conn:
            try:
                row = conn.execute("SELECT role FROM users WHERE id = ?", (canon_uid,)).fetchone()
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
        conn = _open_compat_conn(_fac("ADMIN_DB_PATH", ADMIN_DB_PATH), "admin,public", readonly=False)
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
    canon_uid = _canonical_uid(user_id)
    try:
        conn = _open_compat_conn(_fac("AUTH_DB_PATH", AUTH_DB_PATH), "auth,public", readonly=False)
        if not conn:
            return False
        try:
            row = conn.execute("SELECT id, email, role, status FROM users WHERE id = ?", (canon_uid,)).fetchone()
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
                (reason, until_str, now_str, now_str, canon_uid),
            )
            conn.execute("UPDATE user_tokens SET revoked = TRUE WHERE user_id = ?", (canon_uid,))
            conn.commit()
            locked = True
            _write_admin_audit_log(
                actor_email=db_email or canon_uid,
                action="AUTO_LOCK_UPLOAD_ABUSE",
                detail=f"Hệ thống tự động tạm khóa tài khoản {db_email or canon_uid} ({eff_lock_hours}h). Lý do: {reason}",
                severity="critical",
            )
        finally:
            conn.close()
    except Exception as exc:
        logger.warning("[AbuseGuard] Auto lock DB failed for %s: %s", canon_uid, exc)

    if locked:
        barrier_payload = json.dumps({"revoked_before": int(time.time()), "keep_sid": ""})
        for cand_uid in _candidate_uids(user_id):
            _set_redis_kv(cache_client, f"auth:session_barrier:{cand_uid}", barrier_payload, ttl=eff_lock_hours * 3600)
    return locked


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

    canon_uid = _canonical_uid(user_id)
    for cand_uid in _candidate_uids(user_id):
        _del_redis_kv(cache_client, f"upload_cooldown:{cand_uid}")
        _del_redis_kv(cache_client, f"auth:session_barrier:{cand_uid}")

    unlocked = False
    if unlock_account:
        try:
            conn = _open_compat_conn(_fac("AUTH_DB_PATH", AUTH_DB_PATH), "auth,public", readonly=False)
            if conn:
                try:
                    u_row = conn.execute("SELECT status, email FROM users WHERE id = ?", (canon_uid,)).fetchone()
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
                            (now_str, canon_uid),
                        )
                        conn.commit()
                        unlocked = True
                finally:
                    conn.close()
        except Exception as exc:
            logger.warning("[AbuseGuard] Admin reset unlock failed for %s: %s", canon_uid, exc)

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

    canon_uid = _canonical_uid(user_id)
    for cand_uid in _candidate_uids(user_id):
        _del_redis_kv(cache_client, f"upload_cooldown:{cand_uid}")

    cutoff = _utc_now_naive() - timedelta(hours=24)
    remaining_logs = (
        db.query(DocumentAbuseLogDB)
        .filter(
            DocumentAbuseLogDB.user_id.in_(_candidate_uids(user_id)),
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
            conn = _open_compat_conn(_fac("AUTH_DB_PATH", AUTH_DB_PATH), "auth,public", readonly=False)
            if conn:
                try:
                    u_row = conn.execute("SELECT status, lock_reason, email FROM users WHERE id = ?", (canon_uid,)).fetchone()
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
                                (now_str, canon_uid),
                            )
                            conn.commit()
                            unlocked = True
                            for cand_uid in _candidate_uids(user_id):
                                _del_redis_kv(cache_client, f"auth:session_barrier:{cand_uid}")
                            _write_admin_audit_log(
                                actor_email=actor_email,
                                action="AUTO_UNLOCK_AFTER_VALID_APPEAL",
                                detail=f"Mở khóa tài khoản {u_row['email'] or canon_uid} sau khi Admin duyệt khiếu nại tài liệu {document_id}.",
                                severity="info",
                            )
                finally:
                    conn.close()
        except Exception as exc:
            logger.warning("[AbuseGuard] Unlock failed for %s: %s", canon_uid, exc)
    return unlocked
