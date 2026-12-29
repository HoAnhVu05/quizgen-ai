# -*- coding: utf-8 -*-
"""Shared encrypted persistence helpers for per-user Moodle/Courses links."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from .db_compat import is_postgres_active, open_db_connection, strip_scoped_user_suffix
from .token_cipher import encrypt_secret_value

logger = logging.getLogger("shared.moodle_connection_store")

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_DEFAULT_EXAM_SQLITE = os.path.join(_REPO_ROOT, "services", "exam-service", "data", "exam.db")


def canonical_moodle_user_id(user_id: Optional[str]) -> str:
    """Normalize scoped IDs (__staff / __stu) to canonical account ID."""
    return strip_scoped_user_suffix(user_id)


def infer_institution_name(moodle_url: str, explicit_name: Optional[str] = None) -> str:
    """Resolve display name from explicit input or Moodle URL hostname."""
    clean_explicit = str(explicit_name or "").strip()
    if clean_explicit:
        return clean_explicit[:200]
    try:
        host = (urlparse(str(moodle_url or "").strip()).hostname or "").strip()
        if host:
            return host[:200]
    except Exception:
        pass
    return "Moodle / Courses"


def _format_iso_utc(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        return dt.isoformat()
    return str(value)


def serialize_moodle_connection_public(row_or_dict: Any) -> Dict[str, Any]:
    """Serialize non-secret connection metadata for client responses."""
    if isinstance(row_or_dict, dict):
        moodle_url = row_or_dict.get("moodle_url") or ""
        institution_name = row_or_dict.get("institution_name") or ""
        moodle_username = row_or_dict.get("moodle_username") or ""
        auth_method = row_or_dict.get("auth_method") or "credentials"
        updated_at = row_or_dict.get("updated_at")
    else:
        moodle_url = getattr(row_or_dict, "moodle_url", "") or ""
        institution_name = getattr(row_or_dict, "institution_name", "") or ""
        moodle_username = getattr(row_or_dict, "moodle_username", "") or ""
        auth_method = getattr(row_or_dict, "auth_method", "credentials") or "credentials"
        updated_at = getattr(row_or_dict, "updated_at", None)
    return {
        "connected": True,
        "moodleUrl": str(moodle_url),
        "institutionName": str(institution_name or infer_institution_name(str(moodle_url))),
        "username": str(moodle_username) if moodle_username else None,
        "authMethod": str(auth_method),
        "updatedAt": _format_iso_utc(updated_at),
    }


def _open_exams_conn(database_url: Optional[str] = None):
    use_pg = is_postgres_active(database_url)
    sqlite_path = None if use_pg else _DEFAULT_EXAM_SQLITE
    if not use_pg and (not sqlite_path or not os.path.exists(sqlite_path)):
        return None
    return open_db_connection(
        sqlite_path,
        search_path="exams,public",
        database_url=database_url,
        readonly=False,
        timeout=3.0,
    )


def save_moodle_connection_cross_service(
    *,
    user_id: str,
    moodle_url: str,
    ws_token: str,
    institution_name: Optional[str] = None,
    moodle_username: str = "",
    auth_method: str = "sso",
    database_url: Optional[str] = None,
) -> bool:
    """Best-effort encrypted upsert into exams.user_moodle_connections."""
    canonical_uid = canonical_moodle_user_id(user_id)
    clean_url = str(moodle_url or "").strip().rstrip("/")
    clean_token = str(ws_token or "").strip()
    if not canonical_uid or not clean_url or not clean_token:
        return False

    conn = None
    try:
        conn = _open_exams_conn(database_url=database_url)
        if conn is None:
            return False
        encrypted = encrypt_secret_value(clean_token, aad=canonical_uid)
        inst_name = infer_institution_name(clean_url, institution_name)
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(sep=" ")
        conn.execute(
            """INSERT INTO user_moodle_connections
               (user_id, moodle_url, institution_name, moodle_username, auth_method, ws_token_encrypted, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT (user_id) DO UPDATE SET
                 moodle_url = EXCLUDED.moodle_url,
                 institution_name = EXCLUDED.institution_name,
                 moodle_username = EXCLUDED.moodle_username,
                 auth_method = EXCLUDED.auth_method,
                 ws_token_encrypted = EXCLUDED.ws_token_encrypted,
                 updated_at = EXCLUDED.updated_at""",
            (
                canonical_uid,
                clean_url[:512],
                inst_name[:200],
                str(moodle_username or "").strip()[:150],
                str(auth_method or "sso").strip()[:30],
                encrypted,
                now_utc,
                now_utc,
            ),
        )
        conn.commit()
        return True
    except Exception as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        logger.debug("Cross-service Moodle connection save skipped: %s", type(exc).__name__)
        return False
    finally:
        if conn is not None:
            conn.close()


def delete_moodle_connection_cross_service(
    user_id: str,
    database_url: Optional[str] = None,
) -> bool:
    """Best-effort deletion of a user's encrypted Moodle connection."""
    canonical_uid = canonical_moodle_user_id(user_id)
    if not canonical_uid:
        return False

    conn = None
    try:
        conn = _open_exams_conn(database_url=database_url)
        if conn is None:
            return False
        conn.execute("DELETE FROM user_moodle_connections WHERE user_id = ?", (canonical_uid,))
        conn.commit()
        return True
    except Exception as exc:
        if conn is not None:
            try:
                conn.rollback()
            except Exception:
                pass
        logger.debug("Cross-service Moodle connection delete skipped: %s", type(exc).__name__)
        return False
    finally:
        if conn is not None:
            conn.close()
