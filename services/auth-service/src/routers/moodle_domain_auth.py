# -*- coding: utf-8 -*-
"""Multi-institution Moodle/Courses email domain auto-detection & authentication."""

from __future__ import annotations

import json
import logging
import os
import secrets
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, status
from sqlalchemy.orm import Session

from ..auth_security import hash_password
from ..models import UserDB

_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

logger = logging.getLogger("auth-service.moodle_domain_auth")
router = APIRouter()

_DEFAULT_SERVICE = "quizgen_bridge"
_ADMIN_ROLES = {"admin", "super_admin", "superadmin"}
_MOODLE_CONFIG_KEY = "moodle_linked_institutions"
_CACHE_TTL_SECONDS = 15.0
_CACHE_LOCK = threading.Lock()
_CACHE_DATA: Optional[List[Dict[str, str]]] = None
_CACHE_EXPIRES_AT = 0.0


def _normalize_base_url(raw_url: str) -> str:
    clean = str(raw_url or "").strip().rstrip("/")
    if not clean:
        return ""
    parsed = urlparse(clean)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path.rstrip('/')}"


def clear_moodle_institutions_cache() -> None:
    """Clear in-memory TTL cache for linked Moodle institutions."""
    global _CACHE_DATA, _CACHE_EXPIRES_AT
    with _CACHE_LOCK:
        _CACHE_DATA = None
        _CACHE_EXPIRES_AT = 0.0


def _parse_institution_list(raw_items: Any, *, filter_enabled: bool = True) -> List[Dict[str, str]]:
    items: List[Any] = []
    if isinstance(raw_items, list):
        items = raw_items
    elif isinstance(raw_items, dict):
        items = [{"domain": k, **(v if isinstance(v, dict) else {"moodleUrl": v})} for k, v in raw_items.items()]
    out: List[Dict[str, str]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        if filter_enabled and item.get("enabled") is False:
            continue
        domain = str(item.get("domain") or "").strip().lower().lstrip("@")
        moodle_url = _normalize_base_url(str(item.get("moodleUrl") or item.get("url") or ""))
        name = str(item.get("name") or domain).strip() or domain
        service = str(item.get("service") or _DEFAULT_SERVICE).strip() or _DEFAULT_SERVICE
        if domain and moodle_url:
            out.append({"domain": domain, "name": name, "moodleUrl": moodle_url, "service": service})
    return out


def _read_institutions_from_admin_db() -> Optional[List[Dict[str, str]]]:
    conn = None
    try:
        from shared.db_compat import open_db_connection

        admin_sqlite = os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "..", "admin-service", "data", "admin.db")
        )
        conn = open_db_connection(admin_sqlite, search_path="admin,public", readonly=True, timeout=2.0)
        if not conn:
            return None
        row = conn.execute("SELECT value FROM admin_configs WHERE key = ? LIMIT 1", (_MOODLE_CONFIG_KEY,)).fetchone()
        if not row or not row[0]:
            return None
        parsed = json.loads(str(row[0]))
        if isinstance(parsed, list):
            return _parse_institution_list(parsed, filter_enabled=True)
    except Exception as err:
        logger.debug("Admin DB moodle_linked_institutions fallback to env: %s", type(err).__name__)
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception as close_err:
                logger.debug("Failed closing admin DB conn: %s", type(close_err).__name__)
    return None


def _load_institutions_from_env() -> List[Dict[str, str]]:
    raw_json = (os.getenv("MOODLE_INSTITUTION_DOMAINS_JSON") or "").strip()
    institutions: List[Dict[str, str]] = []
    if raw_json:
        try:
            institutions = _parse_institution_list(json.loads(raw_json), filter_enabled=True)
        except Exception as err:
            logger.warning("Invalid MOODLE_INSTITUTION_DOMAINS_JSON: %s", err)

    uth_url = _normalize_base_url(os.getenv("UTH_MOODLE_BASE_URL") or "")
    if uth_url and not any(inst["domain"] == "ut.edu.vn" for inst in institutions):
        institutions.append(
            {"domain": "ut.edu.vn", "name": "UTH Courses", "moodleUrl": uth_url, "service": _DEFAULT_SERVICE}
        )
    return institutions


def load_moodle_institutions() -> List[Dict[str, str]]:
    """Load linked Moodle/Courses institutions from admin_configs (15s TTL cache), falling back to env."""
    global _CACHE_DATA, _CACHE_EXPIRES_AT
    now = time.monotonic()
    with _CACHE_LOCK:
        if _CACHE_DATA is not None and now < _CACHE_EXPIRES_AT:
            return list(_CACHE_DATA)

    from_db = _read_institutions_from_admin_db()
    resolved = from_db if from_db is not None else _load_institutions_from_env()
    with _CACHE_LOCK:
        _CACHE_DATA = list(resolved)
        _CACHE_EXPIRES_AT = time.monotonic() + _CACHE_TTL_SECONDS
    return resolved


def find_institution_by_email(email: str) -> Optional[Dict[str, str]]:
    clean = str(email or "").strip().lower()
    if "@" not in clean:
        return None
    domain = clean.rsplit("@", 1)[1].strip()
    for inst in load_moodle_institutions():
        if inst["domain"] == domain:
            return inst
    return None


@router.get("/moodle-institutions")
@router.get("/auth/moodle-institutions")
def get_moodle_institutions():
    """Public list of linked Moodle/Courses institutions (no secrets/service internals)."""
    return {
        "institutions": [
            {"domain": inst["domain"], "name": inst["name"], "moodleUrl": inst["moodleUrl"]}
            for inst in load_moodle_institutions()
        ]
    }


def _rewrite_local_docker_url(normalized_url: str) -> tuple[str, Optional[str]]:
    parsed = urlparse(normalized_url)
    host = (parsed.hostname or "").lower()
    if os.path.exists("/.dockerenv") and host in ("localhost", "127.0.0.1"):
        internal = (os.getenv("MOODLE_INTERNAL_URL") or "").strip().rstrip("/")
        if internal:
            return internal, parsed.netloc
        return f"http://quizgen-moodle-app:8080{parsed.path.rstrip('/')}", parsed.netloc
    return normalized_url, None


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _post_form_json(
    endpoint: str,
    payload: Dict[str, str],
    headers: Dict[str, str],
    timeout: float,
) -> Optional[Any]:
    """POST form-encoded data using stdlib urllib (no redirects, never logs secrets)."""
    req_headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "User-Agent": "QuizGenAI-Bridge/1.0",
        "Accept": "application/json",
        **headers,
    }
    body = urllib.parse.urlencode(payload).encode("utf-8")
    req = urllib.request.Request(endpoint, data=body, headers=req_headers, method="POST")
    opener = urllib.request.build_opener(
        _NoRedirectHandler(),
        urllib.request.HTTPSHandler(context=ssl.create_default_context()),
    )
    try:
        with opener.open(req, timeout=timeout) as resp:
            status_code = getattr(resp, "status", 200)
            if not (200 <= status_code < 300):
                return None
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError, OSError) as err:
        logger.debug("Moodle HTTP request failed for %s: %s", endpoint, type(err).__name__)
        return None


def _exchange_moodle_token(
    moodle_url: str,
    username_candidates: List[str],
    password: str,
    service: str,
    timeout: float,
) -> Optional[tuple[str, str]]:
    """Exchange credentials for a Moodle WS token (never logs/stores password)."""
    target_base, host_header = _rewrite_local_docker_url(moodle_url)
    req_headers = {"Host": host_header} if host_header else {}
    endpoint = f"{target_base}/login/token.php"
    for candidate in username_candidates:
        if not candidate:
            continue
        data = _post_form_json(
            endpoint,
            {"username": candidate, "password": password, "service": service},
            req_headers,
            timeout,
        )
        token = str(data.get("token") or "").strip() if isinstance(data, dict) else ""
        if token:
            return token, candidate
    return None


def _fetch_moodle_user_info(moodle_url: str, ws_token: str, timeout: float) -> Optional[Dict[str, Any]]:
    target_base, host_header = _rewrite_local_docker_url(moodle_url)
    req_headers = {"Host": host_header} if host_header else {}
    endpoint = f"{target_base}/webservice/rest/server.php"
    data = _post_form_json(
        endpoint,
        {
            "wstoken": ws_token,
            "wsfunction": "local_quizgen_bridge_get_user_info",
            "moodlewsrestformat": "json",
        },
        req_headers,
        timeout,
    )
    if isinstance(data, dict) and not data.get("exception"):
        return data
    return None


def _persist_moodle_link_safe(user: Optional[UserDB], inst: Dict[str, str], ws_token: str, username: str) -> None:
    if user is None or not ws_token:
        return
    try:
        from shared.moodle_connection_store import save_moodle_connection_cross_service

        save_moodle_connection_cross_service(
            user_id=user.id,
            moodle_url=inst["moodleUrl"],
            ws_token=ws_token,
            institution_name=inst["name"],
            moodle_username=username,
            auth_method="sso",
        )
    except Exception as exc:
        logger.debug("Skipped saving Moodle SSO link: %s", type(exc).__name__)


def _build_moodle_session(inst: Dict[str, str], ws_token: str, username: str) -> Dict[str, Any]:
    return {
        "moodleUrl": inst["moodleUrl"],
        "institutionName": inst["name"],
        "wsToken": ws_token,
        "username": username,
    }


def try_authenticate_moodle_domain(
    email: str,
    password: str,
    existing_user: Optional[UserDB],
    db: Session,
    *,
    local_password_verified: bool = False,
) -> Optional[Dict[str, Any]]:
    """Authenticate or enrich session via linked institutional Moodle.

    - Returns ``None`` immediately (0ms) for non-linked domains or admin accounts.
    - When ``local_password_verified`` is True, runs best-effort 2.5s token fetch.
    - Otherwise verifies credentials against Moodle, enforces email match and
      ``teachable_courses_count > 0`` (403 for students), and auto-provisions/updates
      the lecturer account with ``verification_status='approved'``.
    """
    normalized_email = str(email or "").strip().lower()
    inst = find_institution_by_email(normalized_email)
    if not inst:
        return None
    if existing_user and str(existing_user.role or "").strip().lower() in _ADMIN_ROLES:
        return None

    local_part = normalized_email.split("@", 1)[0]
    candidates = [local_part] if local_part == normalized_email else [local_part, normalized_email]
    timeout = 2.5 if local_password_verified else 10.0

    exchanged = _exchange_moodle_token(inst["moodleUrl"], candidates, password, inst["service"], timeout=timeout)
    if not exchanged:
        return {"user": existing_user, "moodle_session": None} if local_password_verified else None

    ws_token, matched_username = exchanged
    info = _fetch_moodle_user_info(inst["moodleUrl"], ws_token, timeout=timeout)
    if not info:
        return {"user": existing_user, "moodle_session": None} if local_password_verified else None

    moodle_email = str(info.get("email") or "").strip().lower()
    if moodle_email != normalized_email:
        logger.warning("Moodle email mismatch for domain=%s (rejected).", inst["domain"])
        return {"user": existing_user, "moodle_session": None} if local_password_verified else None

    if local_password_verified:
        _persist_moodle_link_safe(existing_user, inst, ws_token, matched_username)
        return {"user": existing_user, "moodle_session": _build_moodle_session(inst, ws_token, matched_username)}

    teachable_count = int(info.get("teachable_courses_count") or 0)
    if teachable_count <= 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tài khoản sinh viên không được phép đăng nhập cổng Giảng viên qua liên kết Moodle/Courses.",
        )

    fullname = str(info.get("fullname") or local_part).strip()[:100]
    department = str(info.get("department") or "").strip()[:150]
    institution_label = str(info.get("institution") or inst["name"]).strip()[:150] or inst["name"]

    user = existing_user
    if user is None:
        user = UserDB(
            id=f"usr-mdl-{uuid.uuid4().hex[:10]}",
            email=normalized_email,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            full_name=fullname,
            role="lecturer",
            department=department or "Khoa chuyên môn",
            university=institution_label,
            verification_status="approved",
            is_active=True,
            status="active",
        )
        db.add(user)
    else:
        if fullname and not user.full_name:
            user.full_name = fullname
        if department and not user.department:
            user.department = department
        if getattr(user, "verification_status", None) != "approved":
            user.verification_status = "approved"
        if getattr(user, "role", None) in (None, "", "student"):
            user.role = "lecturer"
    db.commit()
    db.refresh(user)
    _persist_moodle_link_safe(user, inst, ws_token, matched_username)
    return {"user": user, "moodle_session": _build_moodle_session(inst, ws_token, matched_username)}
