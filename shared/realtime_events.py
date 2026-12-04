"""
Shared Redis Pub/Sub Realtime Event Publisher (Slack/Discord-style Gateway Event Hub).
Used by microservices (e.g. document-service) to push instant state-change events
to api-gateway, which fans them out over persistent /ws/events WebSockets.
"""

from __future__ import annotations

import json
import logging
import os
import time
import urllib.request
from typing import Any, Iterable, Optional

logger = logging.getLogger("realtime-events")

REALTIME_CHANNEL = "quizgen:realtime:events"

_SYNC_REDIS_CLIENT = None
_SYNC_REDIS_RETRY_AT = 0.0


def _get_sync_redis():
    global _SYNC_REDIS_CLIENT, _SYNC_REDIS_RETRY_AT
    now = time.time()
    if _SYNC_REDIS_CLIENT is not None:
        return _SYNC_REDIS_CLIENT
    if now < _SYNC_REDIS_RETRY_AT:
        return None
    try:
        import redis

        redis_url = os.getenv("REDIS_URL") or (
            f"redis://{os.getenv('REDIS_HOST', '127.0.0.1')}:{os.getenv('REDIS_PORT', '6379')}/0"
        )
        client = redis.from_url(
            redis_url,
            decode_responses=True,
            socket_timeout=0.35,
            socket_connect_timeout=0.35,
        )
        client.ping()
        _SYNC_REDIS_CLIENT = client
        return client
    except Exception:
        _SYNC_REDIS_CLIENT = None
        _SYNC_REDIS_RETRY_AT = now + 30.0
        return None


def _normalize_targets(target_emails: Optional[Iterable[str]]) -> Optional[list[str]]:
    if target_emails is None:
        return None
    cleaned = sorted(
        {
            str(email).strip().lower()
            for email in target_emails
            if email and str(email).strip() and str(email).strip().lower() != "system"
        }
    )
    return cleaned if cleaned else None


def publish_realtime_event(
    event_type: str,
    payload: Optional[dict[str, Any]] = None,
    target_emails: Optional[Iterable[str]] = None,
    actor_email: Optional[str] = None,
) -> bool:
    """Publish a lightweight realtime event to Redis Pub/Sub (non-blocking best-effort)."""
    envelope = {
        "type": event_type,
        "payload": payload or {},
        "targets": _normalize_targets(target_emails),
        "actor": (actor_email or "").strip().lower() or None,
        "ts": int(time.time() * 1000),
    }
    raw_msg = json.dumps(envelope, ensure_ascii=False)

    r_client = _get_sync_redis()
    if r_client is not None:
        try:
            r_client.publish(REALTIME_CHANNEL, raw_msg)
            return True
        except Exception as exc:
            global _SYNC_REDIS_CLIENT, _SYNC_REDIS_RETRY_AT
            _SYNC_REDIS_CLIENT = None
            _SYNC_REDIS_RETRY_AT = time.time() + 15.0
            logger.debug(f"[REALTIME] Redis publish fallback due to: {exc}")

    # Local dev fallback (when Redis is not running locally): notify local API Gateway
    gw_url = (os.getenv("API_GATEWAY_URL") or "http://127.0.0.1:8000").rstrip("/")
    secret = os.getenv("INTERNAL_GATEWAY_SECRET", "")
    try:
        headers = {"Content-Type": "application/json"}
        if secret:
            headers["x-internal-gateway-secret"] = secret
        req = urllib.request.Request(
            f"{gw_url}/internal/realtime/emit",
            data=raw_msg.encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=0.4):
            return True
    except Exception:
        return False
