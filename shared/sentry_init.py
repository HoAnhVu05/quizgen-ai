# -*- coding: utf-8 -*-
"""Optional Sentry initializer for QuizGen AI backend services."""

from __future__ import annotations

import logging
import os
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

_SENSITIVE_KEYS = frozenset({
    "authorization",
    "cookie",
    "set-cookie",
    "x-api-key",
    "x-internal-gateway-secret",
    "x-webhook-secret",
    "password",
    "passwd",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "id_token",
})


def _scrub_mapping(mapping: Any) -> Any:
    if not isinstance(mapping, dict):
        return mapping
    cleaned: Dict[str, Any] = {}
    for key, val in mapping.items():
        if str(key).lower() in _SENSITIVE_KEYS:
            cleaned[key] = "[Filtered]"
        elif isinstance(val, dict):
            cleaned[key] = _scrub_mapping(val)
        else:
            cleaned[key] = val
    return cleaned


def _before_send(event: Dict[str, Any], _hint: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Strip sensitive headers, tokens, cookies, and user PII before sending to Sentry."""
    req = event.get("request")
    if isinstance(req, dict):
        if "headers" in req:
            req["headers"] = _scrub_mapping(req["headers"])
        if "cookies" in req:
            req["cookies"] = "[Filtered]"
        if "data" in req and isinstance(req["data"], dict):
            req["data"] = _scrub_mapping(req["data"])
    if isinstance(event.get("extra"), dict):
        event["extra"] = _scrub_mapping(event["extra"])
    user = event.get("user")
    if isinstance(user, dict):
        for pii_field in ("email", "ip_address", "username"):
            user.pop(pii_field, None)
    return event


def init_sentry(
    service_name: str,
    environment: Optional[str] = None,
    release: Optional[str] = None,
) -> bool:
    """Initialize sentry_sdk when SENTRY_DSN is set and SDK is installed."""
    dsn = (os.getenv("SENTRY_DSN") or "").strip()
    if not dsn:
        return False
    try:
        import sentry_sdk  # type: ignore[import-not-found]
    except ImportError:
        logger.info("SENTRY_DSN configured for %s but sentry-sdk is not installed; skipping.", service_name)
        return False

    sentry_sdk.init(
        dsn=dsn,
        environment=(environment or os.getenv("ENVIRONMENT") or "production").strip(),
        release=(release or os.getenv("SENTRY_RELEASE") or os.getenv("IMAGE_TAG") or None),
        send_default_pii=False,
        traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE") or "0.0"),
        before_send=_before_send,
    )
    sentry_sdk.set_tag("service", service_name)
    logger.info("Sentry initialized for %s.", service_name)
    return True
