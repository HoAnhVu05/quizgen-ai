# -*- coding: utf-8 -*-
"""Huddle call discovery, ringing, and dismissal routes."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from typing import Optional

from fastapi import APIRouter, HTTPException, Request, Response

from ..config import settings
from ..huddle_manager import (
    delete_livekit_room_http,
    fetch_user_qgroups,
    find_busy_callees,
    validate_huddle_access_from_groups,
)
from ..huddle_state import (
    HUDDLE_RING_TTL_SECONDS,
    _build_active_huddle_rooms_map,
    _canonical_huddle_room_id,
    _extract_huddle_targets,
    _prune_stale_huddle_state,
    _sanitize_huddle_id,
    huddle_room_meta,
    huddle_rooms,
)
from ..jwt_ratelimit import _require_gw_jwt_user
from ..realtime_hub import _dispatch_realtime_event, _schedule_realtime_event

router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.get("/api/v1/huddle/active")
@router.get("/huddle/active")
def get_active_huddle_rooms(request: Request = None):
    if request is not None:
        caller = _require_gw_jwt_user(request)
        all_rooms = _build_active_huddle_rooms_map()["rooms"]
        if caller["is_admin"]:
            return {"status": "success", "rooms": all_rooms}
        em = caller["email"]
        filtered = {}
        for rid, info in all_rooms.items():
            members_lc = {str(m).strip().lower() for m in (info.get("members") or []) if m}
            peer_ems = {str(p.get("email") or "").strip().lower() for p in (info.get("peers") or []) if p}
            if (
                em in members_lc
                or em in peer_ems
                or em == str(info.get("callerEmail") or "").strip().lower()
                or em == str(info.get("directPartnerEmail") or "").strip().lower()
            ):
                filtered[rid] = info
        return {"status": "success", "rooms": filtered}
    return _build_active_huddle_rooms_map()


@router.post("/api/v1/huddle/ring")
@router.post("/huddle/ring")
async def register_huddle_ring(request: Request):
    caller = _require_gw_jwt_user(request)
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Payload JSON không hợp lệ.")
    caller_email = caller["email"]
    partner_email = str(data.get("directPartnerEmail", "")).strip().lower()
    members = [str(m).strip().lower() for m in data.get("members", []) if m]
    is_direct = bool(data.get("isDirect", str(data.get("roomId", "")).startswith("dm_")))
    room_id = _canonical_huddle_room_id(
        data.get("roomId", ""),
        is_direct=is_direct,
        caller_email=caller_email,
        partner_email=partner_email,
        members=members,
    )
    if not room_id:
        raise HTTPException(status_code=400, detail="Missing roomId")

    groups = await fetch_user_qgroups(
        settings.DOCUMENT_SERVICE_URL,
        caller_email=caller_email,
        auth_header=request.headers.get("authorization"),
        internal_secret=settings.INTERNAL_GATEWAY_SECRET or "",
        client=_main().get_shared_proxy_client(),
    )
    verified_members = validate_huddle_access_from_groups(
        groups,
        room_id=room_id,
        caller_email=caller_email,
        is_direct=is_direct,
        partner_email=partner_email,
        is_admin=caller["is_admin"],
    )
    if is_direct:
        callees = [m for m in verified_members if m != caller_email]
        busy = find_busy_callees(callees, room_id, huddle_rooms, huddle_room_meta)
        if busy:
            return Response(
                content=json.dumps({
                    "status": "busy",
                    "busyEmails": busy,
                    "message": "Người nhận hiện đang ở trong một cuộc gọi Huddle khác.",
                }, ensure_ascii=False),
                status_code=409,
                media_type="application/json",
            )

    try:
        existing_peers = huddle_rooms.get(room_id, {})
        existing_meta = huddle_room_meta.get(room_id, {})
        now = time.time()
        # Do not overwrite/re-ring an already-established active call when another peer joins via Header
        if (
            len(existing_peers) >= 1
            and existing_meta
            and not existing_meta.get("isSkeleton")
            and not existing_meta.get("declined")
        ):
            started_at = float(existing_meta.get("startedAt") or now)
            is_still_live = bool(existing_meta.get("hasBeenAnswered")) or (now - started_at < HUDDLE_RING_TTL_SECONDS)
            if is_still_live and (len(existing_peers) >= 2 or (caller_email and caller_email != existing_meta.get("callerEmail"))):
                if caller_email and caller_email != existing_meta.get("callerEmail"):
                    existing_meta["hasBeenAnswered"] = True
                    await _dispatch_realtime_event(
                        {
                            "type": "huddle.updated",
                            "payload": {
                                "roomId": room_id,
                                "callId": existing_meta.get("callId"),
                                "action": "answered",
                                "rooms": _build_active_huddle_rooms_map()["rooms"],
                            },
                            "targets": _extract_huddle_targets(existing_meta, existing_peers),
                            "ts": int(now * 1000),
                        }
                    )
                return {"status": "success", "roomId": room_id, "callId": existing_meta.get("callId")}

        call_id = (
            existing_meta.get("callId")
            if existing_meta.get("isSkeleton") and existing_meta.get("callId")
            else f"{room_id}_{int(now * 1000)}"
        )
        huddle_room_meta[room_id] = {
            "callId": call_id,
            "isSkeleton": False,
            "callerName": str(data.get("callerName", "Đồng nghiệp")).strip(),
            "callerEmail": caller_email,
            "groupName": str(data.get("groupName", "")).strip(),
            "groupId": str(data.get("groupId", data.get("roomId", room_id))).strip(),
            "isDirect": is_direct,
            "directPartnerEmail": partner_email,
            "members": list(dict.fromkeys([*verified_members, caller_email])),
            "startedAt": now,
            "hasBeenAnswered": len(existing_peers) >= 2,
            "declined": False,
            "declinedBy": [],
        }
        ring_targets = _extract_huddle_targets(huddle_room_meta[room_id], existing_peers)
        rooms_snapshot = _build_active_huddle_rooms_map()["rooms"]
        # Ensure ring event always includes the initiating room even if WS connects a few ms later
        if room_id not in rooms_snapshot and caller_email:
            m = huddle_room_meta[room_id]
            rooms_snapshot[room_id] = {
                "roomId": room_id,
                "callId": call_id,
                "state": "ringing",
                "count": 1,
                "peers": [{"peerId": caller_email, "email": caller_email, "name": m["callerName"], "joinedAt": now}],
                "callerName": m["callerName"],
                "callerEmail": caller_email,
                "groupName": m["groupName"],
                "groupId": m["groupId"],
                "isDirect": is_direct,
                "directPartnerEmail": partner_email,
                "members": m["members"],
                "declinedBy": [],
                "startedAt": now,
                "isRinging": True,
            }
        await _dispatch_realtime_event(
            {
                "type": "huddle.updated",
                "payload": {
                    "roomId": room_id,
                    "callId": call_id,
                    "action": "ring",
                    "rooms": rooms_snapshot,
                },
                "targets": ring_targets,
                "actor": caller_email or None,
                "ts": int(now * 1000),
            }
        )
        return {"status": "success", "roomId": room_id, "callId": call_id}
    except HTTPException:
        raise
    except Exception as e:
        return {"status": "error", "message": str(e)}


async def _handle_huddle_dismiss_payload(data: dict, fallback_room_id: str = "") -> dict:
    is_direct = bool(data.get("isDirect", False))
    room_id = _canonical_huddle_room_id(
        data.get("roomId") or fallback_room_id,
        is_direct=is_direct,
        caller_email=str(data.get("callerEmail", "")),
        partner_email=str(data.get("directPartnerEmail", "")),
        members=data.get("members"),
    )
    client_id = str(data.get("clientId") or "").strip().lower()
    actor_email = str(data.get("email") or "").strip().lower()
    action = str(data.get("action") or "dismiss").strip().lower()

    meta = huddle_room_meta.get(room_id)
    active_peers = huddle_rooms.get(room_id, {})
    targets = _extract_huddle_targets(meta, active_peers)

    if action == "decline":
        if meta is not None:
            declined_list = list(meta.get("declinedBy") or [])
            if actor_email and actor_email not in declined_list:
                declined_list.append(actor_email)
            meta["declinedBy"] = declined_list
            if meta.get("isDirect") and not meta.get("hasBeenAnswered") and len(active_peers) <= 1:
                meta["declined"] = True
                # Notify caller immediately via signaling WS if waiting in room
                for s_id, info in list(active_peers.items()):
                    try:
                        await info["ws"].send_json({
                            "type": "call_declined",
                            "roomId": room_id,
                            "fromEmail": actor_email,
                        })
                    except Exception:
                        pass
        _schedule_realtime_event(
            {
                "type": "huddle.updated",
                "payload": {
                    "roomId": room_id,
                    "action": "declined",
                    "declinedBy": actor_email,
                    "rooms": get_active_huddle_rooms()["rooms"],
                },
                "targets": targets,
                "actor": actor_email or None,
                "ts": int(time.time() * 1000),
            }
        )
        return {"status": "success", "action": "declined"}

    # Cancel / Leave cleanup: remove leaving peer immediately from huddle_rooms and clear meta if empty
    removed_any_peer = False
    if isinstance(active_peers, dict):
        to_remove = []
        for pid, pinfo in list(active_peers.items()):
            p_email = str((pinfo or {}).get("email") or "").strip().lower()
            if (client_id and pid == client_id) or (actor_email and p_email and p_email == actor_email and room_id.startswith("dm_")):
                to_remove.append(pid)
        for pid in to_remove:
            popped_peer = active_peers.pop(pid, None)
            removed_any_peer = True
            try:
                if popped_peer and popped_peer.get("ws"):
                    await popped_peer["ws"].close()
            except Exception:
                pass
        if len(active_peers) == 0:
            huddle_rooms.pop(room_id, None)

    remaining_peers = huddle_rooms.get(room_id, {})
    if len(remaining_peers) == 0:
        popped_meta = huddle_room_meta.pop(room_id, meta)
        targets = _extract_huddle_targets(popped_meta, active_peers) or targets
        if meta is not None or removed_any_peer:
            _schedule_realtime_event(
                {
                    "type": "huddle.updated",
                    "payload": {
                        "roomId": room_id,
                        "action": "ended",
                        "rooms": get_active_huddle_rooms()["rooms"],
                    },
                    "targets": targets,
                    "actor": actor_email or None,
                    "ts": int(time.time() * 1000),
                }
            )
    elif removed_any_peer:
        had_answered = bool((meta or {}).get("hasBeenAnswered"))
        for rem_info in list(remaining_peers.values()):
            try:
                await rem_info["ws"].send_json({
                    "type": "peer_left",
                    "peerId": client_id,
                    "email": actor_email,
                    "callEnded": bool(had_answered and room_id.startswith("dm_") and len(remaining_peers) <= 1),
                })
            except Exception:
                pass
        _schedule_realtime_event(
            {
                "type": "huddle.updated",
                "payload": {
                    "roomId": room_id,
                    "action": "peer_left",
                    "rooms": get_active_huddle_rooms()["rooms"],
                },
                "targets": targets,
                "actor": actor_email or None,
                "ts": int(time.time() * 1000),
            }
        )
    return {"status": "success", "ended": len(remaining_peers) == 0}


@router.post("/api/v1/huddle/dismiss")
@router.post("/huddle/dismiss")
async def dismiss_huddle_ring(request: Request):
    caller = _require_gw_jwt_user(request)
    try:
        data = await request.json()
    except Exception:
        data = {}
    data["email"] = caller["email"]
    return await _handle_huddle_dismiss_payload(data)
