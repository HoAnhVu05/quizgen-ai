# -*- coding: utf-8 -*-
"""Internal realtime emit and friends-only Redis presence routes."""

from __future__ import annotations

import asyncio
import hmac
import logging
import sys
from typing import Optional, Set

from fastapi import APIRouter, HTTPException, Query, Request
import httpx

from ..config import settings
from ..huddle_manager import fetch_user_qgroups
from ..jwt_ratelimit import _get_gateway_redis, _require_gw_jwt_user
from ..presence_store import PresenceStore, extract_active_friend_emails
from ..realtime_hub import _dispatch_realtime_event

logger = logging.getLogger("api-gateway.presence")
router = APIRouter()
_presence_store = PresenceStore(redis_getter=_get_gateway_redis)


async def _fetch_student_social_friends(
    student_service_url: str,
    *,
    auth_header: Optional[str] = None,
    internal_secret: str = "",
    client: Optional[httpx.AsyncClient] = None,
) -> Set[str]:
    """Fetch active 1-1 friend emails from student-service (best-effort, 3s timeout)."""
    if not student_service_url:
        return set()
    url = f"{student_service_url.rstrip('/')}/student/social/overview"
    headers = {}
    if auth_header:
        headers["Authorization"] = auth_header
    if internal_secret:
        headers["X-Internal-Gateway-Secret"] = internal_secret
    try:
        if client is not None:
            resp = await client.get(url, headers=headers, timeout=3.0)
        else:
            async with httpx.AsyncClient(timeout=3.0) as tmp_client:
                resp = await tmp_client.get(url, headers=headers)
        if resp.status_code != 200:
            return set()
        data = resp.json() if resp.content else {}
        contacts = data.get("contacts") if isinstance(data, dict) else []
        out: Set[str] = set()
        for c in (contacts or []):
            if not isinstance(c, dict) or c.get("isUnfriended"):
                continue
            em = str(c.get("partnerEmail") or "").strip().lower()
            if em and "@" in em:
                out.add(em)
        return out
    except Exception as exc:
        logger.debug("student-service presence lookup failed: %s", type(exc).__name__)
        return set()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.post("/internal/realtime/emit")
async def internal_realtime_emit(request: Request):
    """Local dev HTTP fallback when Redis Pub/Sub is unavailable."""
    if settings.INTERNAL_GATEWAY_SECRET:
        provided = request.headers.get("x-internal-gateway-secret", "")
        if not hmac.compare_digest(provided, settings.INTERNAL_GATEWAY_SECRET):
            raise HTTPException(status_code=403, detail="Forbidden")
    envelope = await request.json()
    await _dispatch_realtime_event(envelope)
    return {"status": "ok"}



# ── Redis Presence Endpoints (Friends-Only Privacy) ─────────────────────────────
@router.post("/api/v1/presence/heartbeat")
@router.post("/presence/heartbeat")
async def presence_heartbeat(request: Request):
    caller = _require_gw_jwt_user(request)
    status_info = await _presence_store.set_online_async(caller["email"])
    return {"status": "success", "email": caller["email"], **status_info}


@router.delete("/api/v1/presence/heartbeat")
@router.delete("/presence/heartbeat")
@router.post("/api/v1/presence/offline")
@router.post("/presence/offline")
async def presence_offline(request: Request):
    caller = _require_gw_jwt_user(request)
    status_info = await _presence_store.set_offline_async(caller["email"])
    return {"status": "success", "email": caller["email"], **status_info}


@router.get("/api/v1/presence/friends")
@router.get("/presence/friends")
async def get_friends_presence(
    request: Request,
    emails: Optional[str] = Query(None, description="Comma-separated friend emails to query"),
):
    caller = _require_gw_jwt_user(request)
    auth_header = request.headers.get("authorization")
    internal_secret = settings.INTERNAL_GATEWAY_SECRET or ""
    client = _main().get_shared_proxy_client()
    res_groups, res_student = await asyncio.gather(
        fetch_user_qgroups(
            settings.DOCUMENT_SERVICE_URL,
            caller_email=caller["email"],
            auth_header=auth_header,
            internal_secret=internal_secret,
            client=client,
        ),
        _fetch_student_social_friends(
            settings.STUDENT_SERVICE_URL,
            auth_header=auth_header,
            internal_secret=internal_secret,
            client=client,
        ),
        return_exceptions=True,
    )
    groups = res_groups if isinstance(res_groups, list) else []
    student_friends = res_student if isinstance(res_student, set) else set()
    active_friends = set(extract_active_friend_emails(groups, caller["email"])) | student_friends
    requested = (
        [e.strip().lower() for e in emails.split(",") if e.strip()]
        if emails
        else None
    )
    presence_map = await _presence_store.get_friends_presence_async(
        caller["email"],
        active_friends,
        requested_emails=requested,
    )
    return {"status": "success", "presence": presence_map}
