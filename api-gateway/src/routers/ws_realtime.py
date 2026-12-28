# -*- coding: utf-8 -*-
"""WebSocket routes for realtime events and huddle WebRTC signaling."""

from __future__ import annotations

import asyncio
import json
import logging
import sys
import time
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from ..config import settings
from ..huddle_manager import (
    delete_livekit_room_http,
    fetch_user_qgroups,
    validate_huddle_access_from_groups,
)
from ..huddle_state import (
    HUDDLE_PEER_STALE_SECONDS,
    _build_active_huddle_rooms_map,
    _canonical_huddle_room_id,
    _extract_huddle_targets,
    _prune_stale_huddle_state,
    _sanitize_huddle_id,
    huddle_room_meta,
    huddle_rooms,
)
from ..jwt_ratelimit import _decode_jwt_payload, _is_session_revoked_sync
from ..realtime_hub import _EVENT_CLIENTS, _schedule_realtime_event
from .huddle_calls import get_active_huddle_rooms
from .presence import _presence_store

router = APIRouter()
logger = logging.getLogger("api-gateway.ws_realtime")


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.websocket("/ws/events")
@router.websocket("/api/v1/ws/events")
async def realtime_events_socket(
    websocket: WebSocket,
    email: Optional[str] = Query(None),
    token: Optional[str] = Query(None),
):
    """Persistent Slack/Discord-style event socket per logged-in user."""
    jwt_payload = _decode_jwt_payload(token)
    resolved_email = ""
    if jwt_payload and jwt_payload.get("email"):
        resolved_email = str(jwt_payload["email"]).strip().lower()
    elif email and (settings.ALLOW_MOCK_AUTH or not token):
        resolved_email = str(email).strip().lower()

    if not resolved_email:
        await websocket.close(code=4401)
        return

    if jwt_payload and await asyncio.to_thread(_is_session_revoked_sync, jwt_payload):
        await websocket.close(code=4401)
        return

    websocket.state.sid = str((jwt_payload or {}).get("sid") or "")
    websocket.state.iat = int((jwt_payload or {}).get("iat") or 0)

    await websocket.accept()
    _EVENT_CLIENTS.setdefault(resolved_email, set()).add(websocket)
    await _presence_store.set_online_async(resolved_email)
    try:
        await websocket.send_text(
            json.dumps(
                {
                    "type": "connected",
                    "email": resolved_email,
                    "rooms": _build_active_huddle_rooms_map()["rooms"],
                    "ts": int(time.time() * 1000),
                },
                ensure_ascii=False,
            )
        )
        while True:
            try:
                raw_in = await asyncio.wait_for(websocket.receive_text(), timeout=25.0)
                if raw_in:
                    try:
                        parsed = json.loads(raw_in)
                        if isinstance(parsed, dict) and parsed.get("type") == "ping":
                            await _presence_store.set_online_async(resolved_email)
                            await websocket.send_text(json.dumps({"type": "pong", "ts": int(time.time() * 1000)}))
                    except (ValueError, TypeError) as exc:
                        logger.debug("Ignored malformed ws/events payload for %s: %s", resolved_email, exc)
            except asyncio.TimeoutError:
                await websocket.send_text(json.dumps({"type": "ping", "ts": int(time.time() * 1000)}))
    except (WebSocketDisconnect, RuntimeError) as exc:
        logger.debug("Events socket closed for %s: %s", resolved_email, exc)
    except Exception as exc:
        logger.warning("Events socket error for %s: %s", resolved_email, exc)
    finally:
        bucket = _EVENT_CLIENTS.get(resolved_email)
        if bucket and websocket in bucket:
            bucket.discard(websocket)
            if not bucket:
                _EVENT_CLIENTS.pop(resolved_email, None)
                await _presence_store.set_offline_async(resolved_email)

@router.websocket("/ws/huddle/{room_id}")
async def huddle_signaling(
    websocket: WebSocket,
    room_id: str,
    email: Optional[str] = Query(None),
    name: str = Query("Giảng viên"),
    client_id: str = Query(None),
    token: Optional[str] = Query(None),
):
    jwt_payload = _decode_jwt_payload(token)
    if not jwt_payload or _is_session_revoked_sync(jwt_payload):
        await websocket.close(code=4401)
        return
    clean_email = str(jwt_payload.get("email") or "").strip().lower()
    if not clean_email and jwt_payload.get("sub") and "@" in str(jwt_payload.get("sub")):
        clean_email = str(jwt_payload.get("sub")).strip().lower()
    if not clean_email:
        await websocket.close(code=4401)
        return
    role = str(jwt_payload.get("role") or "lecturer").strip().lower()
    is_admin = role in ("admin", "super_admin")
    clean_room = _canonical_huddle_room_id(room_id)
    try:
        groups = await fetch_user_qgroups(
            settings.DOCUMENT_SERVICE_URL,
            caller_email=clean_email,
            auth_header=token,
            internal_secret=settings.INTERNAL_GATEWAY_SECRET or "",
            client=_main().get_shared_proxy_client(),
        )
        validate_huddle_access_from_groups(
            groups,
            room_id=clean_room,
            caller_email=clean_email,
            is_direct=clean_room.startswith("dm_"),
            is_admin=is_admin,
        )
    except HTTPException:
        await websocket.close(code=4403)
        return

    await websocket.accept()
    clean_name = str(name).strip()
    now = time.time()
    session_id = str(client_id).strip().lower() if client_id else f"{clean_email}_{int(now*1000)%1000000}"

    if clean_room not in huddle_rooms:
        huddle_rooms[clean_room] = {}
        if clean_room not in huddle_room_meta:
            huddle_room_meta[clean_room] = {
                "callId": f"{clean_room}_{int(now * 1000)}",
                "isSkeleton": True,
                "callerName": clean_name,
                "callerEmail": clean_email,
                "isDirect": clean_room.startswith("dm_"),
                "members": [clean_email],
                "startedAt": now,
                "hasBeenAnswered": False,
                "declined": False,
                "declinedBy": [],
            }

    # 1. Quét dọn các kết nối ma (ghost sessions do rớt mạng, đổi WiFi/4G hoặc tải lại trang)
    stale_sessions = []
    for s_id, info in list(huddle_rooms[clean_room].items()):
        if s_id == session_id:
            stale_sessions.append(s_id)
            continue
        if clean_room.startswith("dm_") and info.get("email") == clean_email:
            stale_sessions.append(s_id)
            continue
        try:
            ws_state = getattr(info["ws"], "client_state", None)
            last_seen = float(info.get("last_seen") or info.get("joined_at") or now)
            if (ws_state and ws_state != WebSocketState.CONNECTED) or (now - last_seen > HUDDLE_PEER_STALE_SECONDS):
                stale_sessions.append(s_id)
        except Exception:
            stale_sessions.append(s_id)

    for dead_id in stale_sessions:
        if clean_room in huddle_rooms and dead_id in huddle_rooms[clean_room]:
            dead_email = huddle_rooms[clean_room][dead_id].get("email", "")
            try:
                await huddle_rooms[clean_room][dead_id]["ws"].close()
            except (WebSocketDisconnect, RuntimeError, OSError) as exc:
                logger.debug("Failed closing stale huddle socket %s: %s", dead_id, exc)
            del huddle_rooms[clean_room][dead_id]
            if dead_id != session_id:
                for rem_id, rem_info in list(huddle_rooms[clean_room].items()):
                    try:
                        await rem_info["ws"].send_json({
                            "type": "peer_left",
                            "peerId": dead_id,
                            "email": dead_email,
                        })
                    except (WebSocketDisconnect, RuntimeError, OSError) as exc:
                        logger.debug("Failed notifying peer_left to %s: %s", rem_id, exc)

    huddle_rooms[clean_room][session_id] = {
        "ws": websocket,
        "name": clean_name,
        "email": clean_email,
        "joined_at": now,
        "last_seen": now,
    }

    was_answered = False
    meta = huddle_room_meta.get(clean_room)
    if meta is not None:
        meta_members = list(meta.get("members") or [])
        if clean_email and clean_email not in meta_members:
            meta_members.append(clean_email)
            meta["members"] = meta_members
        if len(huddle_rooms[clean_room]) >= 2:
            meta["hasBeenAnswered"] = True
            meta["declined"] = False
            was_answered = True

    existing_peers = [
        {"peerId": s_id, "email": info["email"], "name": info["name"]}
        for s_id, info in huddle_rooms[clean_room].items()
        if s_id != session_id
    ]
    await websocket.send_json({
        "type": "room_state",
        "roomId": clean_room,
        "peers": existing_peers,
    })

    for s_id, info in list(huddle_rooms[clean_room].items()):
        if s_id != session_id:
            try:
                await info["ws"].send_json({
                    "type": "peer_joined",
                    "peerId": session_id,
                    "email": clean_email,
                    "name": clean_name,
                })
            except (WebSocketDisconnect, RuntimeError, OSError) as exc:
                logger.debug("Failed notifying peer_joined to %s: %s", s_id, exc)

    join_targets = _extract_huddle_targets(huddle_room_meta.get(clean_room), huddle_rooms.get(clean_room))
    _schedule_realtime_event(
        {
            "type": "huddle.updated",
            "payload": {
                "roomId": clean_room,
                "action": "answered" if was_answered else "peer_joined",
                "rooms": get_active_huddle_rooms()["rooms"],
            },
            "targets": join_targets,
            "ts": int(time.time() * 1000),
        }
    )

    missed_heartbeats = 0
    try:
        while True:
            try:
                data = await asyncio.wait_for(websocket.receive_json(), timeout=15.0)
                missed_heartbeats = 0
                if clean_room in huddle_rooms and session_id in huddle_rooms[clean_room]:
                    huddle_rooms[clean_room][session_id]["last_seen"] = time.time()
            except asyncio.TimeoutError:
                missed_heartbeats += 1
                if missed_heartbeats >= 2:
                    break
                try:
                    await websocket.send_json({"type": "ping", "ts": int(time.time() * 1000)})
                except Exception:
                    break
                continue

            msg_type = data.get("type")
            if msg_type in ("ping", "pong"):
                if msg_type == "ping":
                    await websocket.send_json({"type": "pong", "ts": int(time.time() * 1000)})
                continue
            target_peer = str(data.get("target") or "").strip().lower()

            data["from"] = session_id
            data["fromEmail"] = clean_email
            data["fromName"] = clean_name

            if target_peer and target_peer in huddle_rooms.get(clean_room, {}):
                target_ws = huddle_rooms[clean_room][target_peer]["ws"]
                try:
                    await target_ws.send_json(data)
                except (WebSocketDisconnect, RuntimeError, OSError) as exc:
                    logger.debug("Failed relaying huddle message to %s: %s", target_peer, exc)
            elif msg_type in ("speaking", "mute_state", "broadcast", "audio_chunk", "audio_relay", "voice_data", "huddle_ring", "huddle_reject"):
                dead_peers = []
                for s_id, info in list(huddle_rooms.get(clean_room, {}).items()):
                    if s_id != session_id:
                        try:
                            await info["ws"].send_json(data)
                        except Exception:
                            dead_peers.append(s_id)

                for dead_id in dead_peers:
                    if clean_room in huddle_rooms and dead_id in huddle_rooms[clean_room]:
                        dead_email = huddle_rooms[clean_room][dead_id].get("email", "")
                        del huddle_rooms[clean_room][dead_id]
                        for rem_id, rem_info in list(huddle_rooms[clean_room].items()):
                            try:
                                await rem_info["ws"].send_json({
                                    "type": "peer_left",
                                    "peerId": dead_id,
                                    "email": dead_email,
                                })
                            except (WebSocketDisconnect, RuntimeError, OSError) as exc:
                                logger.debug("Failed sending dead peer notice to %s: %s", rem_id, exc)
    except (WebSocketDisconnect, RuntimeError) as exc:
        logger.debug("Huddle socket disconnected room=%s peer=%s: %s", clean_room, session_id, exc)
    except Exception as exc:
        logger.warning("Huddle socket error room=%s peer=%s: %s", clean_room, session_id, exc)
    finally:
        snapshot_meta = huddle_room_meta.get(clean_room)
        snapshot_peers = dict(huddle_rooms.get(clean_room, {}))
        leave_targets = _extract_huddle_targets(snapshot_meta, snapshot_peers)
        room_ended = False
        had_answered = bool((snapshot_meta or {}).get("hasBeenAnswered"))

        if clean_room in huddle_rooms and session_id in huddle_rooms[clean_room]:
            del huddle_rooms[clean_room][session_id]
            if len(huddle_rooms[clean_room]) == 0:
                del huddle_rooms[clean_room]
                huddle_room_meta.pop(clean_room, None)
                room_ended = True
                asyncio.create_task(delete_livekit_room_http(
                    settings.LIVEKIT_URL or "",
                    settings.LIVEKIT_API_KEY or "",
                    settings.LIVEKIT_API_SECRET or "",
                    clean_room,
                ))

        if clean_room in huddle_rooms:
            for s_id, info in list(huddle_rooms[clean_room].items()):
                try:
                    await info["ws"].send_json({
                        "type": "peer_left",
                        "peerId": session_id,
                        "email": clean_email,
                        "callEnded": bool(had_answered and clean_room.startswith("dm_") and len(huddle_rooms[clean_room]) <= 1),
                    })
                except (WebSocketDisconnect, RuntimeError, OSError) as exc:
                    logger.debug("Failed notifying peer_left on exit to %s: %s", s_id, exc)
        _schedule_realtime_event(
            {
                "type": "huddle.updated",
                "payload": {
                    "roomId": clean_room,
                    "action": "ended" if room_ended else "peer_left",
                    "rooms": get_active_huddle_rooms()["rooms"],
                },
                "targets": leave_targets,
                "ts": int(time.time() * 1000),
            }
        )
