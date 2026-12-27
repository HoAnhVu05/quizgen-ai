# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Shared Executor Helpers (`executors/common.py`):
- Docker-safe service URLs (`DOCUMENT_SERVICE_URL`, `EXAM_SERVICE_URL`, `RAG_SERVICE_URL`,
  `SUPPORT_SERVICE_URL`, `PAYMENT_SERVICE_URL`, `AUTH_SERVICE_URL`).
- `shared/db_compat.py` query helpers + verified user profile lookup (`AUTH_DB`).
- Feature flags maintenance check, and normalized `{ok, id, items, url, error}` builders.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import unicodedata
from datetime import date, datetime
from decimal import Decimal
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID

import httpx

logger = logging.getLogger(__name__)

_THIS_FILE = Path(__file__).resolve()
AI_SERVICE_DIR = _THIS_FILE.parents[3] if len(_THIS_FILE.parents) > 3 else _THIS_FILE.parent
SERVICES_ROOT = AI_SERVICE_DIR.parent if AI_SERVICE_DIR.parent.exists() else Path("/app")

DOCS_DB = str(SERVICES_ROOT / "document-service" / "data" / "documents.db")
EXAM_DB = str(SERVICES_ROOT / "exam-service" / "data" / "exam.db")
AUTH_DB = str(SERVICES_ROOT / "auth-service" / "data" / "auth.db")
PAYMENT_DB = str(SERVICES_ROOT / "payment-service" / "data" / "payment.db")
SUPPORT_DB = str(SERVICES_ROOT / "support-service" / "data" / "support.db")
ADMIN_DB = str(SERVICES_ROOT / "admin-service" / "data" / "admin.db")
RAG_DB = str(SERVICES_ROOT / "rag-service" / "data" / "rag.db")
AI_DB = str(AI_SERVICE_DIR / "data" / "ai.db")

QGROUPS_PATH = str(SERVICES_ROOT / "document-service" / "data" / "qgroups.json")
FRIEND_REQUESTS_PATH = str(SERVICES_ROOT / "document-service" / "data" / "friend_requests.json")
QGROUP_INVITATIONS_PATH = str(SERVICES_ROOT / "document-service" / "data" / "qgroup_invitations.json")
FORUM_POSTS_PATH = str(SERVICES_ROOT / "document-service" / "data" / "forum_posts.json")

_DEFAULT_SEARCH_PATH = "auth,documents,exams,ai,rag,payments,support,admin,social,public"



from .common_http import (
    admin_service_url,
    auth_service_url,
    build_internal_headers,
    document_service_url,
    ensure_shared_on_path,
    exam_service_url,
    http_delete_json,
    http_get_json,
    http_get_json_sync,
    http_json_with_status,
    http_patch_json,
    http_post_json,
    http_put_json,
    payment_service_url,
    rag_service_url,
    service_url,
    student_service_url,
    support_service_url,
    sync_auth_preferences,
)
from .common_text import (
    _GENERIC_TITLE_FILLERS,
    _clean_alpha_tokens,
    _matches_acronym_in,
    _serialize_sql_value,
    db_query,
    escape_like,
    extract_search_query,
    has_backing_store,
    match_text_query,
    match_text_score,
    parse_bool_arg,
    parse_bounded_int,
    read_social_store_sync,
    strip_accents,
    tokenize,
)


def _runtime_store_module():
    try:
        from .. import shared_runtime_store as _srs
        return _srs
    except (ImportError, ValueError):
        try:
            from src.quanta_v3 import shared_runtime_store as _srs
            return _srs
        except ImportError:
            try:
                from quanta_v3 import shared_runtime_store as _srs
                return _srs
            except ImportError:
                return None


def _dev_fallback_module():
    try:
        from .. import dev_db_fallback as _dbf
        return _dbf
    except (ImportError, ValueError):
        try:
            from src.quanta_v3 import dev_db_fallback as _dbf
            return _dbf
        except ImportError:
            from quanta_v3 import dev_db_fallback as _dbf
            return _dbf


def fetch_system_master_config_sync(timeout: float = 1.2) -> Dict[str, Any]:
    """Lấy `system_master_config` theo thứ tự: Cache (Redis/RAM) -> HTTP `/system-config` -> Dev DB fallback (nếu bật)."""
    cache_key = "quanta:v3:system_master_config"
    srs = _runtime_store_module()
    if srs is not None:
        try:
            cached = srs.get_cached_json(cache_key)
            if isinstance(cached, dict):
                return cached
        except Exception:
            pass

    data, status_code = http_get_json_sync(
        f"{admin_service_url()}/system-config",
        headers=build_internal_headers(),
        timeout=timeout,
    )
    if status_code == 200 and isinstance(data, dict):
        cfg = data.get("config") if isinstance(data.get("config"), dict) else data
        if isinstance(cfg, dict):
            if srs is not None:
                try:
                    srs.set_cached_json(cache_key, cfg, ttl_seconds=20.0)
                except Exception:
                    pass
            return cfg

    if status_code == 0 or status_code >= 500:
        dbf = _dev_fallback_module()
        if dbf.is_cross_db_fallback_allowed():
            cfg = dbf.fallback_read_system_master_config(db_query_fn=db_query)
            if isinstance(cfg, dict) and cfg:
                if srs is not None:
                    try:
                        srs.set_cached_json(cache_key, cfg, ttl_seconds=10.0)
                    except Exception:
                        pass
                return cfg
    return {}


get_system_operational_config_sync = fetch_system_master_config_sync


def resolve_verified_user_profile(
    effective_user_id: str,
    user_email: str,
    context: Dict[str, Any],
) -> Dict[str, Any]:
    """Lấy thông tin user xác thực HTTP-first (`auth-service /internal/users/resolve`), fallback `AUTH_DB` nếu được phép."""
    profile: Dict[str, Any] = {
        "user_id": effective_user_id or "",
        "owner_ids": [],
        "email": (context.get("verifiedUserEmail") or user_email or "").strip().lower(),
        "role": str(context.get("verifiedUserRole") or context.get("userRole") or context.get("role") or "").strip().lower(),
        "university": str(context.get("universityName") or "").strip(),
        "faculty": str(context.get("facultyName") or "").strip(),
    }
    raw_ids = [
        x for x in (context.get("verifiedUserId"), effective_user_id, profile["email"])
        if x and str(x).strip()
    ]
    seen_ids: List[str] = []
    for x in raw_ids:
        sx = str(x).strip()
        if sx not in seen_ids:
            seen_ids.append(sx)

    non_guest = [c for c in seen_ids if c != "guest-copilot"]
    if non_guest:
        q_uid = str(context.get("verifiedUserId") or effective_user_id or "").strip()
        if q_uid == "guest-copilot":
            q_uid = ""
        q_email = profile["email"]
        params: Dict[str, Any] = {}
        if q_uid:
            params["user_id"] = q_uid
        if q_email:
            params["email"] = q_email
        if not params and non_guest:
            params["identifier"] = non_guest[0]
        headers = build_internal_headers(q_uid, q_email, profile["role"], context)
        remote, status_code = http_get_json_sync(
            f"{auth_service_url()}/internal/users/resolve",
            headers=headers,
            params=params,
            timeout=1.2,
        )
        if status_code == 200 and isinstance(remote, dict):
            if remote.get("exists") and isinstance(remote.get("user"), dict):
                r = remote["user"]
                if r.get("id"):
                    rid = str(r["id"]).strip()
                    profile["user_id"] = rid
                    if rid not in seen_ids:
                        seen_ids.insert(0, rid)
                for oid in (r.get("owner_ids") or []):
                    soid = str(oid or "").strip()
                    if soid and soid not in seen_ids:
                        seen_ids.append(soid)
                if r.get("email"):
                    profile["email"] = str(r["email"]).strip().lower()
                if r.get("role"):
                    profile["role"] = str(r["role"]).strip().lower()
                if r.get("university") and not profile["university"]:
                    profile["university"] = str(r["university"]).strip()
                if (r.get("faculty") or r.get("department")) and not profile["faculty"]:
                    profile["faculty"] = str(r.get("faculty") or r.get("department")).strip()
            profile["owner_ids"] = seen_ids
            return profile
        if status_code == 404:
            profile["owner_ids"] = seen_ids
            return profile

        dbf = _dev_fallback_module()
        if (status_code == 0 or status_code >= 500) and dbf.is_cross_db_fallback_allowed():
            r = dbf.fallback_resolve_auth_user(
                non_guest,
                db_query_fn=db_query,
                has_store_fn=has_backing_store,
            )
            if r:
                if r.get("id"):
                    rid = str(r["id"]).strip()
                    profile["user_id"] = rid
                    if rid not in seen_ids:
                        seen_ids.insert(0, rid)
                if r.get("email"):
                    profile["email"] = str(r["email"]).strip().lower()
                if r.get("role"):
                    profile["role"] = str(r["role"]).strip().lower()
                if r.get("university") and not profile["university"]:
                    profile["university"] = str(r["university"]).strip()
                if (r.get("faculty") or r.get("department")) and not profile["faculty"]:
                    profile["faculty"] = str(r.get("faculty") or r.get("department")).strip()
    if not profile["role"]:
        auth_hdr = str(context.get("authorization") or context.get("_authHeader") or "").strip()
        if auth_hdr:
            raw_tok = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else auth_hdr
            try:
                from ...auth import decode_jwt_token
                tok_payload = decode_jwt_token(raw_tok)
                tok_role = str(tok_payload.get("role") or "").strip().lower()
                if tok_role:
                    profile["role"] = tok_role
                if not profile["user_id"]:
                    tok_uid = str(tok_payload.get("id") or tok_payload.get("user_id") or tok_payload.get("sub") or "").strip()
                    if tok_uid:
                        profile["user_id"] = tok_uid
                        if tok_uid not in seen_ids:
                            seen_ids.insert(0, tok_uid)
                if not profile["email"]:
                    tok_em = str(tok_payload.get("email") or "").strip().lower()
                    if tok_em and "@" in tok_em:
                        profile["email"] = tok_em
                        if tok_em not in seen_ids:
                            seen_ids.append(tok_em)
            except Exception as exc:
                logger.debug(f"[QUANTA] JWT fallback decode skipped: {exc}")
    profile["owner_ids"] = seen_ids
    return profile


def _expand_owner_alias_keys(*values: Optional[str]) -> set[str]:
    keys: set[str] = set()
    for raw in values:
        clean = str(raw or "").strip().lower()
        if not clean or clean == "guest-copilot":
            continue
        keys.add(clean)
        if "__" in clean:
            base = clean.split("__", 1)[0].strip()
            if base and base != "guest-copilot":
                keys.add(base)
    return keys


def can_access_document(doc_row: Dict[str, Any], effective_user_id: str, user_email: str) -> bool:
    if bool(doc_row.get("is_shared") if "is_shared" in doc_row else doc_row.get("isShared")):
        return True
    owner_keys = _expand_owner_alias_keys(effective_user_id, user_email)
    row_keys = _expand_owner_alias_keys(str(doc_row.get("user_id") or doc_row.get("userId") or ""))
    return bool(row_keys and (row_keys & owner_keys))


def norm_result(
    ok: bool,
    *,
    item_id: Optional[str] = None,
    items: Optional[List[Any]] = None,
    url: Optional[str] = None,
    error: Optional[str] = None,
    action: Optional[Dict[str, Any]] = None,
    actions: Optional[List[Dict[str, Any]]] = None,
    rag_sources: Optional[List[Dict[str, Any]]] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "ok": bool(ok),
        "id": item_id or "",
        "items": items if isinstance(items, list) else [],
        "url": url or "",
        "error": error or "",
    }
    if action is not None:
        out["action"] = action
    if actions is not None:
        out["actions"] = actions
    if rag_sources:
        out["rag_sources"] = rag_sources
    if extra:
        out.update(extra)
    return out


def get_system_feature_flags(context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    ctx = context or {}
    ui_snap = ctx.get("uiSnapshot") if isinstance(ctx.get("uiSnapshot"), dict) else {}
    snap_global = ui_snap.get("global") if isinstance(ui_snap.get("global"), dict) else {}
    if isinstance(snap_global.get("featureFlags"), dict):
        return snap_global["featureFlags"]
    cfg = fetch_system_master_config_sync(timeout=1.2)
    flags = cfg.get("feature_flags") if isinstance(cfg, dict) else None
    return flags if isinstance(flags, dict) else {}


def get_token_quota_summary(uid: str, email: str) -> Optional[Dict[str, Any]]:
    """Lấy thống kê Lượt Token Cá Nhân thực tế từ `token_quota.py` để đồng bộ với UI Bảng giá / Quota."""
    try:
        try:
            from ...token_quota import get_user_token_quota_status
        except (ImportError, ValueError):
            from src.token_quota import get_user_token_quota_status
        q_raw = get_user_token_quota_status(uid or email, email or None)
        if not isinstance(q_raw, dict):
            return None
        return {
            "planCode": q_raw.get("planCode"),
            "planName": q_raw.get("planName"),
            "effectiveUsed": int(q_raw.get("effectiveUsed") or 0),
            "effectiveLimit": int(q_raw.get("effectiveLimit") or 0),
            "remainingTokens": int(q_raw.get("remainingTokens") or 0),
            "usagePercent": float(q_raw.get("usagePercent") or 0.0),
            "isOverQuota": bool(q_raw.get("isOverQuota")),
            "ragTokensUsed": int(q_raw.get("ragTokensUsed") or 0),
            "llmTokensUsed": int(q_raw.get("llmTokensUsed") or 0),
        }
    except Exception:
        return None
