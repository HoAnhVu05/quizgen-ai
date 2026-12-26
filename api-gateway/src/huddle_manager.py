"""Zero-trust LiveKit Huddle access checks, busy detection, ring timeout sweeper & leave tokens."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import re
import time
from typing import Any, Callable, Coroutine, Dict, Iterable, List, Optional, Tuple

from fastapi import HTTPException
import httpx

logger = logging.getLogger("api-gateway.huddle")

HUDDLE_RING_TTL_SECONDS = 45.0
HUDDLE_PEER_STALE_SECONDS = 32.0
LEAVE_TOKEN_TTL_SECONDS = 24 * 3600


def sanitize_huddle_id(raw_id: str) -> str:
    return re.sub(r"[^a-z0-9_]", "_", str(raw_id or "").strip().lower())


def canonical_huddle_room_id(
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
            sanitized = sorted(sanitize_huddle_id(e) for e in emails)
            return f"dm_{'_'.join(sanitized)}"
    clean = sanitize_huddle_id(raw_room_id)
    return clean or "huddle_room"


def _b64url_no_pad(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def mint_leave_token(room_id: str, client_id: str, email: str, secret: str) -> str:
    exp = int(time.time()) + LEAVE_TOKEN_TTL_SECONDS
    payload = f"{room_id}|{client_id}|{email.strip().lower()}|{exp}"
    sig = hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).digest()
    return f"{exp}.{_b64url_no_pad(sig)}"


def verify_leave_token(token: str, room_id: str, client_id: str, email: str, secret: str) -> bool:
    if not token or "." not in token or not secret:
        return False
    exp_str, sig_b64 = token.split(".", 1)
    try:
        exp = int(exp_str)
    except ValueError:
        return False
    if int(time.time()) > exp:
        return False
    payload = f"{room_id}|{client_id}|{email.strip().lower()}|{exp}"
    expected_sig = _b64url_no_pad(
        hmac.new(secret.encode("utf-8"), payload.encode("utf-8"), hashlib.sha256).digest()
    )
    return hmac.compare_digest(sig_b64, expected_sig)


def find_busy_callees(
    callee_emails: Iterable[str],
    exclude_room_id: str,
    huddle_rooms: Dict[str, Dict[str, Any]],
    huddle_room_meta: Dict[str, Dict[str, Any]],
    now: Optional[float] = None,
) -> List[str]:
    """Return emails already participating in another live Huddle room."""
    now = now or time.time()
    wanted = {str(e).strip().lower() for e in callee_emails if str(e).strip()}
    if not wanted:
        return []
    busy: List[str] = []
    for rid, peers in list(huddle_rooms.items()):
        if rid == exclude_room_id or not peers:
            continue
        meta = huddle_room_meta.get(rid) or {}
        if meta.get("declined"):
            continue
        started_at = float(meta.get("startedAt") or now)
        is_live = bool(meta.get("hasBeenAnswered")) or len(peers) >= 2 or (now - started_at < HUDDLE_RING_TTL_SECONDS)
        if not is_live:
            continue
        for info in peers.values():
            em = str((info or {}).get("email") or "").strip().lower()
            if em and em in wanted and em not in busy:
                busy.append(em)
    return busy


def _is_direct_group(g: Dict[str, Any]) -> bool:
    gid = str(g.get("id") or "").strip().lower()
    if gid.startswith("qg-") or gid.startswith("sgrp-") or bool(g.get("isStudyChannel")):
        return False
    return bool(g.get("isDirect") or g.get("type") == "direct" or gid.startswith("dm-"))


def _group_members(g: Dict[str, Any]) -> set[str]:
    out = set()
    for candidate in [g.get("ownerEmail"), g.get("directPartnerEmail"), *(g.get("members") or [])]:
        em = str(candidate or "").strip().lower()
        if em and em != "system":
            out.add(em)
    return out


def validate_huddle_access_from_groups(
    groups: List[Dict[str, Any]],
    *,
    room_id: str,
    caller_email: str,
    is_direct: bool,
    partner_email: str = "",
    is_admin: bool = False,
) -> List[str]:
    """
    Validate that caller belongs to the target room and (for DM) is NOT unfriended.
    Raises HTTPException(403) when unauthorized or unfriended. Returns verified member emails.
    """
    clean_caller = str(caller_email or "").strip().lower()
    clean_partner = str(partner_email or "").strip().lower()
    clean_room = sanitize_huddle_id(room_id)
    effective_direct = is_direct or clean_room.startswith("dm_")

    if effective_direct:
        matched_dm = None
        for g in groups:
            if not isinstance(g, dict) or not _is_direct_group(g):
                continue
            mems = _group_members(g)
            dm_pair_id = canonical_huddle_room_id("", is_direct=True, members=list(mems))
            if clean_partner and {clean_caller, clean_partner}.issubset(mems):
                matched_dm = g
                break
            if clean_room and (dm_pair_id == clean_room or sanitize_huddle_id(g.get("id", "")) == clean_room):
                matched_dm = g
                break
        if matched_dm is None:
            if is_admin:
                return [e for e in (clean_caller, clean_partner) if e]
            raise HTTPException(
                status_code=403,
                detail="Bạn không có quyền gọi Huddle vào hội thoại 1-1 này.",
            )
        mems = _group_members(matched_dm)
        if not is_admin and clean_caller not in mems:
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của hội thoại này.")
        if bool(matched_dm.get("isUnfriended")):
            raise HTTPException(
                status_code=403,
                detail="Hai bạn hiện chưa kết bạn — cần kết bạn lại để gọi Huddle.",
            )
        return sorted(mems)

    # Non-DM group room
    for g in groups:
        if not isinstance(g, dict) or _is_direct_group(g):
            continue
        gid_sanitized = sanitize_huddle_id(str(g.get("id") or ""))
        code_sanitized = sanitize_huddle_id(str(g.get("code") or ""))
        if clean_room in (gid_sanitized, code_sanitized):
            mems = _group_members(g)
            if not is_admin and clean_caller not in mems:
                raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
            return sorted(mems)

    if is_admin:
        return [clean_caller]
    raise HTTPException(
        status_code=403,
        detail="Không tìm thấy nhóm hợp lệ hoặc bạn không có quyền gọi Huddle vào phòng này.",
    )


async def fetch_user_qgroups(
    doc_service_url: str,
    *,
    caller_email: str,
    auth_header: Optional[str] = None,
    internal_secret: str = "",
    client: Optional[httpx.AsyncClient] = None,
) -> List[Dict[str, Any]]:
    url = f"{doc_service_url.rstrip('/')}/qgroups"
    headers: Dict[str, str] = {"X-User-Email": caller_email}
    if auth_header:
        headers["Authorization"] = auth_header if auth_header.lower().startswith("bearer ") else f"Bearer {auth_header}"
    if internal_secret:
        headers["X-Internal-Gateway-Secret"] = internal_secret

    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=5.0)
    try:
        resp = await http_client.get(url, params={"include_messages": "false"}, headers=headers)
        if resp.status_code in (401, 403):
            raise HTTPException(status_code=resp.status_code, detail="Không thể xác thực quyền truy cập nhóm.")
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else []
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Failed to fetch qgroups for %s: %s", caller_email, exc)
        raise HTTPException(status_code=503, detail="Dịch vụ Q-Group tạm thời không khả dụng.")
    finally:
        if owns_client:
            await http_client.aclose()


async def delete_livekit_room_http(
    livekit_url: str,
    api_key: str,
    api_secret: str,
    room_id: str,
) -> bool:
    """Best-effort LiveKit Twirp DeleteRoom cleanup when the last peer leaves or ring expires."""
    lk_url = (livekit_url or "").strip()
    if not (lk_url and api_key and api_secret and room_id):
        return False
    http_base = lk_url.replace("wss://", "https://").replace("ws://", "http://").rstrip("/")
    now = int(time.time())
    header = _b64url_no_pad(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    payload = _b64url_no_pad(
        json.dumps(
            {
                "exp": now + 60,
                "nbf": now - 5,
                "iss": api_key,
                "sub": "gateway-sweeper",
                "video": {"roomCreate": True, "roomAdmin": True, "room": room_id},
            },
            separators=(",", ":"),
        ).encode("utf-8")
    )
    sig = hmac.new(api_secret.encode("utf-8"), f"{header}.{payload}".encode("ascii"), hashlib.sha256).digest()
    token = f"{header}.{payload}.{_b64url_no_pad(sig)}"
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.post(
                f"{http_base}/twirp/livekit.RoomService/DeleteRoom",
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={"room": room_id},
            )
            return resp.status_code < 300
    except Exception as exc:
        logger.debug("LiveKit DeleteRoom skipped for %s: %s", room_id, exc)
        return False


async def sweep_expired_rings(
    huddle_rooms: Dict[str, Dict[str, Any]],
    huddle_room_meta: Dict[str, Dict[str, Any]],
    *,
    extract_targets: Callable[[Optional[dict], Optional[dict]], Optional[List[str]]],
    get_active_rooms: Callable[[], Dict[str, Any]],
    dispatch_event: Callable[[dict], Coroutine[Any, Any, None]],
    prune_stale: Callable[[Optional[float]], None],
    delete_livekit_room: Optional[Callable[[str], Coroutine[Any, Any, bool]]] = None,
    ring_ttl_seconds: float = HUDDLE_RING_TTL_SECONDS,
    now: Optional[float] = None,
) -> List[str]:
    """Expire unanswered rings older than ring_ttl_seconds, emitting callMissed and cleaning ghosts."""
    now = now or time.time()
    prune_stale(now)
    expired_room_ids: List[str] = []

    for room_id, meta in list(huddle_room_meta.items()):
        if not isinstance(meta, dict):
            continue
        peers = huddle_rooms.get(room_id) or {}
        if meta.get("hasBeenAnswered") or meta.get("declined") or len(peers) >= 2:
            continue
        started_at = float(meta.get("startedAt") or now)
        if now - started_at < ring_ttl_seconds:
            continue
        expired_room_ids.append(room_id)
        targets = extract_targets(meta, peers)
        call_id = meta.get("callId")
        caller_email = meta.get("callerEmail")

        for peer_info in list(peers.values()):
            ws = (peer_info or {}).get("ws")
            if ws is not None:
                try:
                    await ws.send_json({"type": "call_missed", "roomId": room_id, "callId": call_id})
                    await ws.close()
                except Exception as exc:
                    logger.debug("Sweep close peer ws skipped: %s", exc)

        huddle_rooms.pop(room_id, None)
        huddle_room_meta.pop(room_id, None)

        if delete_livekit_room is not None:
            try:
                await delete_livekit_room(room_id)
            except Exception as exc:
                logger.debug("Sweep DeleteRoom skipped: %s", exc)

        await dispatch_event(
            {
                "type": "huddle.callMissed",
                "payload": {
                    "roomId": room_id,
                    "callId": call_id,
                    "callerEmail": caller_email,
                    "callerName": meta.get("callerName") or "",
                    "groupName": meta.get("groupName") or "",
                    "isDirect": bool(meta.get("isDirect")),
                    "reason": "timeout",
                },
                "targets": targets,
                "actor": caller_email or None,
                "ts": int(now * 1000),
            }
        )
        await dispatch_event(
            {
                "type": "huddle.updated",
                "payload": {
                    "roomId": room_id,
                    "callId": call_id,
                    "action": "callMissed",
                    "rooms": get_active_rooms()["rooms"],
                },
                "targets": targets,
                "actor": caller_email or None,
                "ts": int(now * 1000),
            }
        )
    return expired_room_ids
