# -*- coding: utf-8 -*-
"""Shared in-memory huddle room state, active-map builder, and LiveKit token minting."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
import time
from typing import Optional

from starlette.websockets import WebSocketState

from .config import settings
from .huddle_manager import (
    HUDDLE_PEER_STALE_SECONDS as _HM_PEER_STALE_SECONDS,
    HUDDLE_RING_TTL_SECONDS as _HM_RING_TTL_SECONDS,
    canonical_huddle_room_id as _canonical_huddle_room_id_hm,
)

# ── WebRTC Signaling & Active State Machine for Huddle Audio Call ────────────────
# room_id -> { peer_id: { "ws": WebSocket, "name": str, "email": str, "joined_at": float, "last_seen": float } }
huddle_rooms: dict = {}
huddle_room_meta: dict = {}
HUDDLE_RING_TTL_SECONDS = _HM_RING_TTL_SECONDS
HUDDLE_PEER_STALE_SECONDS = _HM_PEER_STALE_SECONDS


def _sanitize_huddle_id(raw_id: str) -> str:
    return re.sub(r"[^a-z0-9_]", "_", str(raw_id or "").strip().lower())


def _canonical_huddle_room_id(
    raw_room_id: str,
    is_direct: bool = False,
    caller_email: str = "",
    partner_email: str = "",
    members: Optional[list] = None,
) -> str:
    if is_direct:
        emails = {
            str(e).strip().lower()
            for e in [caller_email, partner_email, *(members or [])]
            if e and "@" in str(e)
        }
        if len(emails) >= 2:
            sanitized = sorted(_sanitize_huddle_id(e) for e in emails)
            return f"dm_{'_'.join(sanitized)}"
    clean = _sanitize_huddle_id(raw_room_id)
    return clean or "huddle_room"


def _extract_huddle_targets(meta: Optional[dict], peers: Optional[dict] = None) -> Optional[list[str]]:
    targets = set()
    if meta:
        for m in meta.get("members") or []:
            val = str(m).strip().lower()
            if val:
                targets.add(val)
        for key in ("callerEmail", "directPartnerEmail"):
            val = str(meta.get(key) or "").strip().lower()
            if val:
                targets.add(val)
    if peers:
        for info in peers.values():
            val = str(info.get("email") or "").strip().lower()
            if val:
                targets.add(val)
    return list(targets) if targets else None


def _prune_stale_huddle_state(now: Optional[float] = None) -> None:
    now = now or time.time()
    for room_id, peers in list(huddle_rooms.items()):
        for s_id, info in list(peers.items()):
            ws_obj = info.get("ws")
            ws_state = getattr(ws_obj, "client_state", None)
            last_seen = float(info.get("last_seen") or info.get("joined_at") or now)
            is_dead = (
                (ws_state is not None and ws_state != WebSocketState.CONNECTED)
                or (now - last_seen > HUDDLE_PEER_STALE_SECONDS)
            )
            if is_dead:
                peers.pop(s_id, None)
        if not peers:
            huddle_rooms.pop(room_id, None)
            huddle_room_meta.pop(room_id, None)


def _build_active_huddle_rooms_map() -> dict:
    active = {}
    now = time.time()
    _prune_stale_huddle_state(now)
    for room_id, peers in list(huddle_rooms.items()):
        if not peers:
            continue
        peer_list = [
            {
                "peerId": s_id,
                "email": info.get("email", s_id),
                "name": info["name"],
                "joinedAt": info.get("joined_at", now),
            }
            for s_id, info in peers.items()
        ]
        meta = huddle_room_meta.get(room_id, {})
        started_at = float(meta.get("startedAt") or now)
        has_been_answered = bool(meta.get("hasBeenAnswered")) or len(peers) >= 2
        is_declined = bool(meta.get("declined"))
        is_ringing = (
            (not has_been_answered)
            and (not is_declined)
            and (now - started_at < HUDDLE_RING_TTL_SECONDS)
            and (len(peers) >= 1)
        )
        state = "active" if has_been_answered else ("ringing" if is_ringing else "waiting")
        active[room_id] = {
            "roomId": room_id,
            "callId": meta.get("callId") or f"{room_id}_{int(started_at)}",
            "state": state,
            "count": len(peers),
            "peers": peer_list,
            "callerName": meta.get("callerName") or (peer_list[0]["name"] if peer_list else "Đồng nghiệp"),
            "callerEmail": meta.get("callerEmail") or (peer_list[0].get("email", "") if peer_list else ""),
            "groupName": meta.get("groupName") or "",
            "groupId": meta.get("groupId") or room_id,
            "isDirect": meta.get("isDirect", room_id.startswith("dm_")),
            "directPartnerEmail": meta.get("directPartnerEmail", ""),
            "members": meta.get("members", []),
            "declinedBy": list(meta.get("declinedBy") or []),
            "startedAt": started_at,
            "isRinging": is_ringing,
        }
    return {"status": "success", "rooms": active}


def _b64url_no_pad(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _mint_livekit_token(room_id: str, identity: str, name: str) -> str:
    now = int(time.time())
    header = _b64url_no_pad(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload = _b64url_no_pad(
        json.dumps(
            {
                "exp": now + 14400,
                "nbf": now - 5,
                "iss": settings.LIVEKIT_API_KEY,
                "sub": identity,
                "jti": identity,
                "name": name,
                "video": {
                    "room": room_id,
                    "roomJoin": True,
                    "canPublish": True,
                    "canSubscribe": True,
                    "canPublishData": True,
                },
            },
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = hmac.new(settings.LIVEKIT_API_SECRET.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url_no_pad(sig)}"
