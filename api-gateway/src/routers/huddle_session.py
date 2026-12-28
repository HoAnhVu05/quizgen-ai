# -*- coding: utf-8 -*-
"""Huddle room end, leave, LiveKit token, and beacon-leave routes."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import time
from typing import Optional

from fastapi import APIRouter, HTTPException, Request

from ..config import settings
from ..huddle_manager import (
    delete_livekit_room_http,
    fetch_user_qgroups,
    mint_leave_token,
    validate_huddle_access_from_groups,
    verify_leave_token,
)
from ..huddle_state import (
    _build_active_huddle_rooms_map,
    _canonical_huddle_room_id,
    _extract_huddle_targets,
    _mint_livekit_token,
    _prune_stale_huddle_state,
    _sanitize_huddle_id,
    huddle_room_meta,
    huddle_rooms,
)
from ..jwt_ratelimit import _require_gw_jwt_user
from ..realtime_hub import _dispatch_realtime_event, _schedule_realtime_event
from .huddle_calls import _handle_huddle_dismiss_payload, get_active_huddle_rooms

logger = logging.getLogger("api-gateway")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.post("/api/v1/huddle/end")
@router.post("/huddle/end")
async def end_huddle_room(request: Request):
    caller = _require_gw_jwt_user(request)
    try:
        data = await request.json()
    except Exception:
        data = {}
    room_id = _canonical_huddle_room_id(
        str(data.get("roomId") or ""),
        is_direct=bool(data.get("isDirect", False)),
        caller_email=caller["email"],
        partner_email=str(data.get("directPartnerEmail") or ""),
        members=data.get("members"),
    )
    meta = huddle_room_meta.get(room_id)
    peers = huddle_rooms.get(room_id) or {}
    targets = _extract_huddle_targets(meta, peers)
    if meta or peers:
        allowed = {str(t).strip().lower() for t in (targets or [])}
        if not caller["is_admin"] and allowed and caller["email"] not in allowed:
            raise HTTPException(status_code=403, detail="Bạn không có quyền kết thúc cuộc gọi này.")
    for peer_info in list(peers.values()):
        ws = (peer_info or {}).get("ws")
        if ws is not None:
            try:
                await ws.send_json({"type": "call_ended", "roomId": room_id, "fromEmail": caller["email"]})
                await ws.close()
            except Exception as exc:
                logger.debug("End huddle close ws skipped: %s", exc)
    huddle_rooms.pop(room_id, None)
    huddle_room_meta.pop(room_id, None)
    await delete_livekit_room_http(
        settings.LIVEKIT_URL or "",
        settings.LIVEKIT_API_KEY or "",
        settings.LIVEKIT_API_SECRET or "",
        room_id,
    )
    if meta or peers:
        await _dispatch_realtime_event(
            {
                "type": "huddle.updated",
                "payload": {
                    "roomId": room_id,
                    "action": "ended",
                    "rooms": _build_active_huddle_rooms_map()["rooms"],
                },
                "targets": targets,
                "actor": caller["email"],
                "ts": int(time.time() * 1000),
            }
        )
    return {"status": "success", "ended": True, "roomId": room_id}


@router.post("/api/v1/huddle/{room_id}/leave")
@router.post("/huddle/{room_id}/leave")
async def leave_or_decline_huddle_room(room_id: str, request: Request):
    caller = _require_gw_jwt_user(request)
    try:
        data = await request.json()
    except Exception:
        data = {}
    data["email"] = caller["email"]
    if "action" not in data:
        data["action"] = "decline"
    return await _handle_huddle_dismiss_payload(data, fallback_room_id=room_id)




@router.post("/api/v1/huddle/token")
@router.post("/huddle/token")
async def issue_huddle_sfu_token(request: Request):
    """Cấp LiveKit SFU + TURN UDP token cho phiên gọi Huddle (Zero-Trust JWT + membership/friend check)."""
    caller = _require_gw_jwt_user(request)
    caller_email = caller["email"]
    try:
        data = await request.json()
    except Exception:
        data = {}

    is_direct = bool(data.get("isDirect", False))
    members = [str(m).strip().lower() for m in (data.get("members") or []) if m]
    partner_email = str(data.get("directPartnerEmail") or "").strip().lower()
    room_id = _canonical_huddle_room_id(
        str(data.get("roomId") or ""),
        is_direct=is_direct,
        caller_email=caller_email,
        partner_email=partner_email,
        members=members,
    )
    groups = await fetch_user_qgroups(
        settings.DOCUMENT_SERVICE_URL,
        caller_email=caller_email,
        auth_header=request.headers.get("authorization"),
        internal_secret=settings.INTERNAL_GATEWAY_SECRET or "",
        client=_main().get_shared_proxy_client(),
    )
    validate_huddle_access_from_groups(
        groups,
        room_id=room_id,
        caller_email=caller_email,
        is_direct=is_direct,
        partner_email=partner_email,
        is_admin=caller["is_admin"],
    )

    identity = str(data.get("clientId") or caller_email).strip().lower()
    display_name = str(data.get("name") or caller_email.split("@")[0]).strip()
    leave_secret = settings.SECRET_KEY or settings.INTERNAL_GATEWAY_SECRET or ""
    leave_token = mint_leave_token(room_id, identity, caller_email, leave_secret) if leave_secret else ""

    lk_url = (settings.LIVEKIT_URL or "").strip()
    lk_key = (settings.LIVEKIT_API_KEY or "").strip()
    lk_secret = (settings.LIVEKIT_API_SECRET or "").strip()
    if lk_url and lk_key and lk_secret:
        token = _mint_livekit_token(room_id, identity, display_name)
        return {
            "status": "success",
            "mode": "livekit",
            "url": lk_url,
            "token": token,
            "roomId": room_id,
            "identity": identity,
            "leaveToken": leave_token,
        }

    return {
        "status": "success",
        "mode": "mesh",
        "roomId": room_id,
        "identity": identity,
        "leaveToken": leave_token,
    }


@router.post("/api/v1/huddle/beacon-leave")
@router.post("/huddle/beacon-leave")
async def beacon_leave_huddle_room(request: Request):
    """Xử lý thoát phòng tức thời khi người dùng đóng tab / khóa màn hình (xác thực HMAC leaveToken)."""
    try:
        raw_body = await request.body()
        data = json.loads(raw_body.decode("utf-8")) if raw_body else {}
    except Exception:
        data = {}

    room_id = _canonical_huddle_room_id(str(data.get("roomId") or ""))
    client_id = str(data.get("clientId") or "").strip().lower()
    actor_email = str(data.get("email") or "").strip().lower()
    leave_token = str(data.get("leaveToken") or "").strip()
    leave_secret = settings.SECRET_KEY or settings.INTERNAL_GATEWAY_SECRET or ""
    if not room_id or not client_id:
        return {"status": "ignored"}
    if not verify_leave_token(leave_token, room_id, client_id, actor_email, leave_secret):
        raise HTTPException(status_code=401, detail="leaveToken không hợp lệ.")

    peers = huddle_rooms.get(room_id)
    meta = huddle_room_meta.get(room_id)
    targets = _extract_huddle_targets(meta, peers)
    removed_peer = False

    if peers and client_id in peers:
        removed_info = peers.pop(client_id, None)
        removed_peer = True
        try:
            if removed_info and removed_info.get("ws"):
                await removed_info["ws"].close()
        except Exception:
            pass

    room_ended = False
    if peers is not None and len(peers) == 0:
        huddle_rooms.pop(room_id, None)
        huddle_room_meta.pop(room_id, None)
        room_ended = True
    elif removed_peer and peers:
        had_answered = bool((meta or {}).get("hasBeenAnswered"))
        for rem_info in list(peers.values()):
            try:
                await rem_info["ws"].send_json({
                    "type": "peer_left",
                    "peerId": client_id,
                    "email": actor_email,
                    "callEnded": bool(had_answered and room_id.startswith("dm_") and len(peers) <= 1),
                })
            except Exception:
                pass

    if removed_peer or room_ended:
        _schedule_realtime_event(
            {
                "type": "huddle.updated",
                "payload": {
                    "roomId": room_id,
                    "action": "ended" if room_ended else "peer_left",
                    "rooms": get_active_huddle_rooms()["rooms"],
                },
                "targets": targets,
                "actor": actor_email or None,
                "ts": int(time.time() * 1000),
            }
        )
    return {"status": "success", "ended": room_ended}
