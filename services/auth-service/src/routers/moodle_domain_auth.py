# -*- coding: utf-8 -*-
"""Multi-institution Moodle/Courses email domain auto-detection & authentication."""

from __future__ import annotations

import json
import logging
import os
import secrets
import uuid
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, HTTPException, status
from sqlalchemy.orm import Session

from ..auth_security import hash_password
from ..models import UserDB

logger = logging.getLogger("auth-service.moodle_domain_auth")
router = APIRouter()

_DEFAULT_SERVICE = "quizgen_bridge"
_ADMIN_ROLES = {"admin", "super_admin", "superadmin"}


def _normalize_base_url(raw_url: str) -> str:
    clean = str(raw_url or "").strip().rstrip("/")
    if not clean:
        return ""
    parsed = urlparse(clean)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return ""
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path.rstrip('/')}"


def load_moodle_institutions() -> List[Dict[str, str]]:
    """Load linked Moodle/Courses institutions from env.

    Reads ``MOODLE_INSTITUTION_DOMAINS_JSON`` first, falling back to
    ``UTH_MOODLE_BASE_URL`` mapped to ``ut.edu.vn`` (UTH Courses).
    """
    raw_json = (os.getenv("MOODLE_INSTITUTION_DOMAINS_JSON") or "").strip()
    institutions: List[Dict[str, str]] = []
    if raw_json:
        try:
            parsed = json.loads(raw_json)
            items = []
            if isinstance(parsed, list):
                items = parsed
            elif isinstance(parsed, dict):
                items = [{"domain": k, **(v if isinstance(v, dict) else {"moodleUrl": v})} for k, v in parsed.items()]
            for item in items:
                if not isinstance(item, dict):
                    continue
                domain = str(item.get("domain") or "").strip().lower().lstrip("@")
                moodle_url = _normalize_base_url(str(item.get("moodleUrl") or item.get("url") or ""))
                name = str(item.get("name") or domain).strip() or domain
                service = str(item.get("service") or _DEFAULT_SERVICE).strip() or _DEFAULT_SERVICE
                if domain and moodle_url:
                    institutions.append(
                        {"domain": domain, "name": name, "moodleUrl": moodle_url, "service": service}
                    )
        except Exception as err:
            logger.warning("Invalid MOODLE_INSTITUTION_DOMAINS_JSON: %s", err)

    uth_url = _normalize_base_url(os.getenv("UTH_MOODLE_BASE_URL") or "")
    if uth_url and not any(inst["domain"] == "ut.edu.vn" for inst in institutions):
        institutions.append(
            {"domain": "ut.edu.vn", "name": "UTH Courses", "moodleUrl": uth_url, "service": _DEFAULT_SERVICE}
        )
    return institutions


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
    try:
        with httpx.Client(follow_redirects=False, timeout=timeout) as client:
            for candidate in username_candidates:
                if not candidate:
                    continue
                resp = client.post(
                    endpoint,
                    headers=req_headers,
                    data={"username": candidate, "password": password, "service": service},
                )
                if 300 <= resp.status_code < 400 or resp.status_code >= 400:
                    continue
                data = resp.json()
                token = str(data.get("token") or "").strip() if isinstance(data, dict) else ""
                if token:
                    return token, candidate
    except Exception as err:
        logger.debug("Moodle token exchange failed for %s: %s", moodle_url, type(err).__name__)
    return None


def _fetch_moodle_user_info(moodle_url: str, ws_token: str, timeout: float) -> Optional[Dict[str, Any]]:
    target_base, host_header = _rewrite_local_docker_url(moodle_url)
    req_headers = {"Host": host_header} if host_header else {}
    endpoint = f"{target_base}/webservice/rest/server.php"
    try:
        with httpx.Client(follow_redirects=False, timeout=timeout) as client:
            resp = client.post(
                endpoint,
                headers=req_headers,
                data={
                    "wstoken": ws_token,
                    "wsfunction": "local_quizgen_bridge_get_user_info",
                    "moodlewsrestformat": "json",
                },
            )
            if 300 <= resp.status_code < 400 or resp.status_code >= 400:
                return None
            data = resp.json()
            if isinstance(data, dict) and not data.get("exception"):
                return data
    except Exception as err:
        logger.debug("Moodle get_user_info failed for %s: %s", moodle_url, type(err).__name__)
    return None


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
    return {"user": user, "moodle_session": _build_moodle_session(inst, ws_token, matched_username)}
