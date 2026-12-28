# -*- coding: utf-8 -*-
"""Internal realtime emit and friends-only Redis presence routes."""

from __future__ import annotations

import hmac
import sys
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request

from ..config import settings
from ..huddle_manager import fetch_user_qgroups
from ..jwt_ratelimit import _get_gateway_redis, _require_gw_jwt_user
from ..presence_store import PresenceStore, extract_active_friend_emails
from ..realtime_hub import _dispatch_realtime_event

router = APIRouter()
_presence_store = PresenceStore(redis_getter=_get_gateway_redis)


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
    groups = await fetch_user_qgroups(
        settings.DOCUMENT_SERVICE_URL,
        caller_email=caller["email"],
        auth_header=request.headers.get("authorization"),
        internal_secret=settings.INTERNAL_GATEWAY_SECRET or "",
        client=_main().get_shared_proxy_client(),
    )
    active_friends = extract_active_friend_emails(groups, caller["email"])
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
