# -*- coding: utf-8 -*-
"""Realtime WebSocket event hub, Redis subscriber, and huddle ring sweeper."""

from __future__ import annotations

import asyncio
import json
import logging
from contextlib import suppress
from typing import Optional

from fastapi import WebSocket
from starlette.websockets import WebSocketState

from .config import settings
from .huddle_manager import delete_livekit_room_http, sweep_expired_rings
from .huddle_state import (
    HUDDLE_RING_TTL_SECONDS,
    _build_active_huddle_rooms_map,
    _extract_huddle_targets,
    _prune_stale_huddle_state,
    huddle_room_meta,
    huddle_rooms,
)

logger = logging.getLogger("api-gateway")

_EVENT_CLIENTS: dict[str, set[WebSocket]] = {}
_REALTIME_SUBSCRIBER_TASK: Optional[asyncio.Task] = None
_HUDDLE_SWEEPER_TASK: Optional[asyncio.Task] = None
_REALTIME_BACKGROUND_TASKS: set[asyncio.Task] = set()


def _schedule_realtime_event(envelope: dict) -> None:
    """Schedule a realtime event dispatch task and retain a strong reference until completion."""
    task = asyncio.create_task(_dispatch_realtime_event(envelope))
    _REALTIME_BACKGROUND_TASKS.add(task)
    task.add_done_callback(_REALTIME_BACKGROUND_TASKS.discard)


async def _dispatch_realtime_event(envelope: dict) -> None:
    """Fan out realtime events over persistent /ws/events connections (Slack/Discord style)."""
    if not isinstance(envelope, dict):
        return
    targets = envelope.get("targets")
    raw_msg = json.dumps(envelope, ensure_ascii=False)

    if targets and isinstance(targets, list):
        target_keys = {str(t).strip().lower() for t in targets if t}
        candidate_emails = [k for k in target_keys if k in _EVENT_CLIENTS]
    else:
        candidate_emails = list(_EVENT_CLIENTS.keys())

    evt_type = str(envelope.get("type") or "")
    evt_payload = envelope.get("payload") if isinstance(envelope.get("payload"), dict) else {}
    keep_sid = str(evt_payload.get("keepSid") or "") if evt_type == "session.revoked" else ""
    revoked_before = int(evt_payload.get("revokedBefore") or 0) if evt_type == "session.revoked" else 0

    for email_key in candidate_emails:
        sockets = list(_EVENT_CLIENTS.get(email_key, ()))
        for ws in sockets:
            if evt_type == "session.revoked":
                ws_sid = str(getattr(ws.state, "sid", "") or "")
                ws_iat = int(getattr(ws.state, "iat", 0) or 0)
                if ws_sid and keep_sid and ws_sid == keep_sid:
                    continue
                if revoked_before > 0 and ws_iat > revoked_before:
                    continue
            try:
                await ws.send_text(raw_msg)
                if evt_type == "session.revoked":
                    try:
                        await ws.close(code=4401)
                    except Exception:
                        pass
                    bucket = _EVENT_CLIENTS.get(email_key)
                    if bucket and ws in bucket:
                        bucket.discard(ws)
                        if not bucket:
                            _EVENT_CLIENTS.pop(email_key, None)
            except Exception:
                bucket = _EVENT_CLIENTS.get(email_key)
                if bucket and ws in bucket:
                    bucket.discard(ws)
                    if not bucket:
                        _EVENT_CLIENTS.pop(email_key, None)


async def _realtime_redis_subscriber() -> None:
    """Subscribe to Redis Pub/Sub realtime channel and forward events to WebSocket clients."""
    try:
        import redis.asyncio as aioredis
    except Exception as exc:
        logger.warning(f"[REALTIME] redis.asyncio unavailable: {exc}")
        return

    redis_url = settings.REDIS_URL or f"redis://{settings.REDIS_HOST}:{settings.REDIS_PORT}/0"
    backoff = 1.0
    while True:
        client = None
        pubsub = None
        try:
            client = aioredis.from_url(redis_url, decode_responses=True)
            pubsub = client.pubsub()
            await pubsub.subscribe("quizgen:realtime:events")
            logger.info("[REALTIME] Subscribed to Redis Pub/Sub channel quizgen:realtime:events")
            backoff = 1.0
            async for message in pubsub.listen():
                if not message or message.get("type") != "message":
                    continue
                data_str = message.get("data")
                if not data_str:
                    continue
                try:
                    envelope = json.loads(data_str)
                    await _dispatch_realtime_event(envelope)
                except Exception as exc:
                    logger.debug(f"[REALTIME] Invalid event payload: {exc}")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug(f"[REALTIME] Redis Pub/Sub reconnecting in {backoff}s: {exc}")
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2.0, 15.0)
        finally:
            try:
                if pubsub is not None:
                    await pubsub.aclose()
            except Exception:
                pass
            try:
                if client is not None:
                    await client.aclose()
            except Exception:
                pass


async def _huddle_ring_sweeper_loop() -> None:
    while True:
        try:
            await asyncio.sleep(5.0)
            await sweep_expired_rings(
                huddle_rooms,
                huddle_room_meta,
                extract_targets=_extract_huddle_targets,
                get_active_rooms=_build_active_huddle_rooms_map,
                dispatch_event=_dispatch_realtime_event,
                prune_stale=_prune_stale_huddle_state,
                delete_livekit_room=lambda rid: delete_livekit_room_http(
                    settings.LIVEKIT_URL or "",
                    settings.LIVEKIT_API_KEY or "",
                    settings.LIVEKIT_API_SECRET or "",
                    rid,
                ),
                ring_ttl_seconds=HUDDLE_RING_TTL_SECONDS,
            )
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.debug("Huddle sweeper error: %s", exc)


async def startup_realtime_hub():
    global _REALTIME_SUBSCRIBER_TASK, _HUDDLE_SWEEPER_TASK
    if _REALTIME_SUBSCRIBER_TASK is None or _REALTIME_SUBSCRIBER_TASK.done():
        _REALTIME_SUBSCRIBER_TASK = asyncio.create_task(_realtime_redis_subscriber())
    if _HUDDLE_SWEEPER_TASK is None or _HUDDLE_SWEEPER_TASK.done():
        _HUDDLE_SWEEPER_TASK = asyncio.create_task(_huddle_ring_sweeper_loop())


async def shutdown_realtime_hub() -> None:
    global _REALTIME_SUBSCRIBER_TASK, _HUDDLE_SWEEPER_TASK
    for t in (_REALTIME_SUBSCRIBER_TASK, _HUDDLE_SWEEPER_TASK):
        if t is not None and not t.done():
            t.cancel()
            with suppress(asyncio.CancelledError):
                await t
    _REALTIME_SUBSCRIBER_TASK = None
    _HUDDLE_SWEEPER_TASK = None
