# -*- coding: utf-8 -*-
"""Shared auth, permission, plan-tier, and physical path helpers for document-service."""

from __future__ import annotations

import logging
import os
import sqlite3
import sys
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException, status

from .models import DocumentDB
from .policy_config import get_tier_policy
from .storage_helpers import AUTH_DB_PATH, PAYMENT_DB_PATH, STORAGE_DIR

logger = logging.getLogger("document-service")


def _main():
    return sys.modules[f"{__package__}.main"]


def _require_admin(user_info: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    role = ((user_info or {}).get("role") or "").strip().lower()
    uid = (user_info or {}).get("user_id") or (user_info or {}).get("id") or ""
    if role != "admin" and uid not in ("admin", "usr-adm-quizgen"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ quản trị viên mới có quyền thực hiện thao tác này.",
        )
    return user_info or {}


def _rag_internal_headers(user_id: Optional[str] = None) -> Dict[str, str]:
    headers: Dict[str, str] = {}
    secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if secret:
        headers["X-Internal-Gateway-Secret"] = secret
    if user_id:
        headers["X-User-Id"] = str(user_id)
    return headers



def get_user_plan_tier(user_id: str, email: Optional[str] = None) -> str:
    """Thẩm định gói cước thực tế của người dùng (hỗ trợ cả scoped_user_id dạng __staff / __stu): PRO_MONTH, PRO_YEAR, ENTERPRISE hoặc FREE."""
    import sys as _sys
    _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    if _repo_root not in _sys.path:
        _sys.path.insert(0, _repo_root)
    from shared.db_compat import open_db_connection, resolve_canonical_account_ids

    canonical_uid, candidate_uids, user_row = resolve_canonical_account_ids(
        user_id,
        email=email,
        auth_db_path=str(AUTH_DB_PATH),
    )
    lookup_uids = [u for u in candidate_uids if u] or ([user_id] if user_id else [])
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)

    # 1. Kiểm tra subscription đang active trong payments (khớp cả base user_id lẫn scoped_user_id)
    try:
        conn = open_db_connection(PAYMENT_DB_PATH, search_path="payments,public", readonly=True, timeout=3.0)
        if conn:
            row = None
            try:
                if lookup_uids:
                    cursor = conn.cursor()
                    ph = ",".join("?" for _ in lookup_uids)
                    cursor.execute(
                        f"""
                        SELECT plan_code, status, expires_at FROM subscriptions
                        WHERE user_id IN ({ph}) AND status = 'active'
                        ORDER BY created_at DESC LIMIT 1
                        """,
                        tuple(lookup_uids),
                    )
                    row = cursor.fetchone()
            finally:
                conn.close()
            if row:
                exp = row["expires_at"]
                not_expired = True
                if exp:
                    try:
                        exp_time = exp if isinstance(exp, datetime) else datetime.fromisoformat(str(exp).replace("Z", "").replace("+00:00", ""))
                        if now_naive > exp_time.replace(tzinfo=None):
                            not_expired = False
                    except (ValueError, TypeError) as exc:
                        logger.debug("Invalid subscription expires_at '%s': %s", exp, exc)
                if not_expired:
                    code = (row["plan_code"] or "").strip().upper()
                    if code in ["PRO", "STANDARD"]:
                        return "PRO_MONTH"
                    if code:
                        return code
    except Exception as exc:
        logger.warning("Subscription tier lookup failed for %s: %s", user_id, exc)

    # 2. Kiểm tra plan_tier trong bảng auth.users theo canonical_uid
    try:
        row = user_row
        if row is None and canonical_uid:
            conn = open_db_connection(AUTH_DB_PATH, search_path="auth,public", readonly=True, timeout=3.0)
            if conn:
                try:
                    cursor = conn.cursor()
                    cursor.execute("SELECT email, role, plan_tier, plan_expires_at FROM users WHERE id = ?", (canonical_uid,))
                    fetched = cursor.fetchone()
                    if fetched:
                        row = dict(fetched)
                finally:
                    conn.close()
        if row:
            u_email = (row.get("email") or "").strip().lower()
            raw_tier = (row.get("plan_tier") or "").strip().upper()
            if raw_tier in ["PRO", "STANDARD"]:
                raw_tier = "PRO_MONTH"

            if raw_tier == "FREE":
                return "FREE"

            if u_email == "quizgen.ai.team@gmail.com" and not raw_tier:
                return "PRO_YEAR"

            exp = row.get("plan_expires_at")
            if exp:
                try:
                    exp_time = exp if isinstance(exp, datetime) else datetime.fromisoformat(str(exp).replace("Z", "").replace("+00:00", ""))
                    if now_naive > exp_time.replace(tzinfo=None):
                        return "FREE"
                except (ValueError, TypeError) as exc:
                    logger.debug("Invalid plan_expires_at '%s': %s", exp, exc)
            if raw_tier:
                try:
                    p_conn = open_db_connection(PAYMENT_DB_PATH, search_path="payments,public", readonly=True, timeout=2.0)
                    if p_conn:
                        try:
                            p_row = p_conn.execute(
                                "SELECT code FROM plans WHERE UPPER(code) = ? LIMIT 1",
                                (raw_tier,),
                            ).fetchone()
                            if p_row and p_row[0]:
                                return str(p_row[0]).strip().upper()
                        finally:
                            p_conn.close()
                except Exception as exc:
                    logger.debug("Plan code validation lookup skipped for %s: %s", raw_tier, exc)
                return raw_tier
    except Exception as exc:
        logger.warning("Auth user plan_tier lookup failed for %s: %s", user_id, exc)

    return "FREE"




def _get_system_max_upload_mb() -> Optional[int]:
    try:
        return int(get_tier_policy("PRO_MONTH").get("max_mb", 50))
    except Exception:
        return None




def _extract_caller_identity(
    user_info: Optional[Dict[str, Any]],
    fallback_user_id: Optional[str] = None,
) -> tuple:
    uid = str(
        ((user_info or {}).get("user_id") or (user_info or {}).get("id") or fallback_user_id or "")
    ).strip()
    role = str((user_info or {}).get("role") or "").strip().lower()
    email = str((user_info or {}).get("email") or "").strip().lower()
    return uid, role, email


def _is_doc_owner_or_staff(
    doc: DocumentDB,
    user_info: Optional[Dict[str, Any]],
    fallback_user_id: Optional[str] = None,
) -> tuple:
    uid, role, email = _extract_caller_identity(user_info, fallback_user_id)
    is_staff = role in ("admin", "super_admin", "head_of_department") or uid in ("admin", "usr-adm-quizgen")
    doc_uid = str(doc.user_id or "").strip()
    base_uid = uid[:-7] if uid.endswith("__staff") else uid
    base_doc_uid = doc_uid[:-7] if doc_uid.endswith("__staff") else doc_uid
    dev_aliases = {"lec-001", "usr-lec-001", "usr-lec-003", "usr-lec-005"}
    is_owner = bool(
        uid
        and doc_uid
        and (
            doc_uid == uid
            or (not uid.endswith("__stu") and not doc_uid.endswith("__stu") and base_uid and base_uid == base_doc_uid)
            or (email and doc_uid.lower() == email)
            or ({doc_uid, uid}.issubset(dev_aliases))
        )
    )
    return uid, is_staff, is_owner


def _assert_doc_write_permission(
    doc: DocumentDB,
    user_info: Optional[Dict[str, Any]],
    fallback_user_id: Optional[str] = None,
    action_label: str = "thao tác trên",
) -> str:
    uid, is_staff, is_owner = _is_doc_owner_or_staff(doc, user_info, fallback_user_id)
    if is_staff or is_owner:
        return uid or str(doc.user_id or "system")
    is_dev_env = os.getenv("ENVIRONMENT", "development").lower() in ("development", "dev", "local")
    if not uid and is_dev_env and (not doc.user_id or doc.user_id in ("lec-001", "usr-lec-001", "usr-lec-003", "usr-lec-005", "admin")):
        return "lec-001"
    if not uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập để thực hiện thao tác này.",
        )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Bạn không có quyền {action_label} tài liệu của giảng viên khác.",
    )


def _assert_doc_read_permission(
    doc: DocumentDB,
    user_info: Optional[Dict[str, Any]],
    require_auth_for_private_in_prod: bool = False,
) -> None:
    doc_scope = str(getattr(doc, "sharing_scope", "private") or "private").strip().lower()
    doc_status = str(getattr(doc, "status", "ready") or "ready").strip().lower()
    is_shared_doc = bool(getattr(doc, "is_shared", 0)) and doc_scope != "private" and doc_status == "ready"
    uid, is_staff, is_owner = _is_doc_owner_or_staff(doc, user_info)
    if is_staff or is_owner or is_shared_doc:
        return
    if uid:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bạn không có quyền truy cập giáo trình riêng tư của giảng viên khác.",
        )
    is_dev_env = os.getenv("ENVIRONMENT", "development").lower() in ("development", "dev", "local")
    if require_auth_for_private_in_prod and not is_dev_env:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Yêu cầu xác thực để tải tài liệu riêng tư.",
        )




def _resolve_document_physical_path(doc: DocumentDB) -> Optional[str]:
    """Xác định đường dẫn tệp gốc trên storage (hỗ trợ chuẩn hóa cả đường dẫn Windows cũ lẫn STORAGE_DIR)."""
    main_mod = sys.modules.get(f"{__package__}.main") if __package__ else None
    storage_dir = getattr(main_mod, "STORAGE_DIR", None) or STORAGE_DIR
    raw_path = str(getattr(doc, "file_path", "") or "").strip()
    if raw_path:
        norm_path = raw_path.replace("\\", "/")
        if os.path.exists(raw_path):
            return raw_path
        if os.path.exists(norm_path):
            return norm_path
        base_name = os.path.basename(norm_path)
        if base_name and base_name not in (".", ".."):
            alt_path = storage_dir / base_name
            if alt_path.exists():
                return str(alt_path)
    doc_id = str(getattr(doc, "id", "") or "").strip()
    if doc_id and os.path.basename(doc_id) == doc_id:
        matched = sorted(p for p in storage_dir.glob(f"{doc_id}_*") if p.is_file())
        if matched:
            return str(matched[0])
    return None
