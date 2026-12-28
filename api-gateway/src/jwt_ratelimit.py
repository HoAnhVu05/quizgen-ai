# -*- coding: utf-8 -*-
"""JWT verification, session revocation, Redis rate limiting, and CORS config for API Gateway."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
import threading
import time
from typing import Optional

from fastapi import HTTPException, Request

from .config import settings

logger = logging.getLogger("api-gateway")

def _is_session_revoked_sync(payload: dict) -> bool:
    """Check synchronous Redis session barrier for a decoded JWT payload."""
    uid = payload.get("id") or payload.get("user_id") or payload.get("sub")
    account_uid = payload.get("account_id")
    candidate_uids = [c for c in (account_uid, uid) if c]
    if not candidate_uids:
        return False
    redis_client = _get_gateway_redis()
    if not redis_client:
        return False
    token_sid = str(payload.get("sid") or "")
    token_iat = int(payload.get("iat") or 0)
    for cand_uid in dict.fromkeys(candidate_uids):
        try:
            raw_barrier = redis_client.get(f"auth:session_barrier:{cand_uid}")
            if not raw_barrier:
                continue
            barrier = json.loads(raw_barrier)
            revoked_before = int(barrier.get("revoked_before") or 0)
            keep_sid = str(barrier.get("keep_sid") or "")
            if (
                revoked_before > 0
                and not (token_sid and keep_sid and token_sid == keep_sid)
                and token_iat <= revoked_before
            ):
                return True
        except Exception as exc:
            logger.warning("Redis session barrier check failed for %s: %s", cand_uid, exc)
    return False


def _prepare_jwt_headers_sync(request: Request, headers: dict) -> Optional[dict]:
    """Strip spoofed identity headers, handle mock auth, and decode valid JWT payload."""
    # Xóa bỏ mọi header định danh / internal secret do client tự gửi để chống giả mạo (Header Spoofing)
    for k in list(headers.keys()):
        if k.lower() in (
            "x-user-id",
            "x-user-email",
            "x-user-role",
            "x-user-tier",
            "x-internal-gateway-secret",
        ):
            headers.pop(k, None)

    if settings.INTERNAL_GATEWAY_SECRET:
        headers["x-internal-gateway-secret"] = settings.INTERNAL_GATEWAY_SECRET

    auth_header = request.headers.get("authorization")
    if not auth_header:
        return None

    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
    else:
        token = auth_header.strip()

    if not token:
        return None

    if token.startswith("mock-jwt-"):
        if not settings.ALLOW_MOCK_AUTH:
            logger.warning("[SECURITY] Rejected mock-jwt-* token because ALLOW_MOCK_AUTH is disabled.")
            raise HTTPException(
                status_code=401,
                detail="Mock token bị vô hiệu hóa ở môi trường Production.",
            )
        client_uid = request.headers.get("x-user-id") or request.headers.get("X-User-Id")
        client_email = request.headers.get("x-user-email") or request.headers.get("X-User-Email")
        client_role = request.headers.get("x-user-role") or request.headers.get("X-User-Role")
        if client_uid:
            headers["x-user-id"] = client_uid.strip()
        if client_email:
            headers["x-user-email"] = client_email.strip().lower()
        if client_role:
            headers["x-user-role"] = client_role.strip()
        return None

    try:
        parts = token.split(".")
        if len(parts) == 3:
            header_b64, payload_b64, sig_b64 = parts
            msg = f"{header_b64}.{payload_b64}".encode("utf-8")
            expected_sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).digest()
            sig_pad = "=" * (-len(sig_b64) % 4)
            actual_sig = base64.urlsafe_b64decode(sig_b64 + sig_pad)

            if hmac.compare_digest(expected_sig, actual_sig):
                payload_pad = "=" * (-len(payload_b64) % 4)
                payload = json.loads(base64.urlsafe_b64decode(payload_b64 + payload_pad).decode("utf-8"))
                exp = payload.get("exp")
                if exp is None or time.time() <= exp:
                    return payload
    except (ValueError, TypeError, KeyError, UnicodeDecodeError) as exc:
        logger.debug("Invalid JWT format/payload in gateway: %s", exc)
    return None


def _inject_jwt_claims(headers: dict, payload: dict) -> None:
    uid = payload.get("id") or payload.get("user_id") or payload.get("sub")
    if uid:
        headers["x-user-id"] = str(uid)
    if "email" in payload:
        headers["x-user-email"] = str(payload["email"])
    if "role" in payload:
        headers["x-user-role"] = str(payload["role"])


def verify_and_inject_jwt(request: Request, headers: dict) -> None:
    """
    Xác thực JWT token từ header Authorization (Bearer <token>)
    và tự động đính kèm thông tin định danh (x-user-id, x-user-role, x-user-email)
    chuyển tiếp tới các microservices nội bộ.
    """
    payload = _prepare_jwt_headers_sync(request, headers)
    if not payload:
        return
    if not request.url.path.endswith("/auth/refresh") and _is_session_revoked_sync(payload):
        raise HTTPException(
            status_code=401,
            detail="SESSION_REVOKED: Phiên đăng nhập trên thiết bị này đã bị đăng xuất từ xa. Vui lòng đăng nhập lại.",
        )
    _inject_jwt_claims(headers, payload)


async def verify_and_inject_jwt_async(request: Request, headers: dict) -> None:
    """Async JWT verification offloading Redis session barrier lookups to a thread."""
    payload = _prepare_jwt_headers_sync(request, headers)
    if not payload:
        return
    if not request.url.path.endswith("/auth/refresh"):
        revoked = await asyncio.to_thread(_is_session_revoked_sync, payload)
        if revoked:
            raise HTTPException(
                status_code=401,
                detail="SESSION_REVOKED: Phiên đăng nhập trên thiết bị này đã bị đăng xuất từ xa. Vui lòng đăng nhập lại.",
            )
    _inject_jwt_claims(headers, payload)


_ALLOWED_ORIGINS = [
    o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()
] or ["https://quizgenai.hoanhvu.id.vn", "http://localhost:3000", "http://127.0.0.1:3000"]

_GATEWAY_REDIS_CLIENT = None
_GATEWAY_REDIS_LOCK = threading.Lock()
_LOCAL_RATE_BUCKETS: dict = {}
_LOCAL_RATE_LOCK = threading.Lock()


def _get_gateway_redis():
    global _GATEWAY_REDIS_CLIENT
    if _GATEWAY_REDIS_CLIENT is not None:
        return _GATEWAY_REDIS_CLIENT or None
    with _GATEWAY_REDIS_LOCK:
        if _GATEWAY_REDIS_CLIENT is not None:
            return _GATEWAY_REDIS_CLIENT or None
        try:
            import redis
            redis_url = settings.REDIS_URL or f"redis://{settings.REDIS_HOST}:{settings.REDIS_PORT}/0"
            client = redis.from_url(redis_url, decode_responses=True, socket_timeout=0.5, socket_connect_timeout=0.5)
            client.ping()
            _GATEWAY_REDIS_CLIENT = client
            return client
        except Exception:
            _GATEWAY_REDIS_CLIENT = False
            return None


def _extract_client_ip(request: Request) -> str:
    cf_ip = request.headers.get("cf-connecting-ip")
    if cf_ip:
        return cf_ip.strip()
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _decode_jwt_payload(token: Optional[str]) -> Optional[dict]:
    if not token:
        return None
    raw = token[7:].strip() if token.lower().startswith("bearer ") else token.strip()
    if not raw or raw.startswith("mock-jwt-"):
        return None
    try:
        parts = raw.split(".")
        if len(parts) != 3:
            return None
        header_b64, payload_b64, sig_b64 = parts
        msg = f"{header_b64}.{payload_b64}".encode("utf-8")
        expected_sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).digest()
        sig_pad = "=" * (-len(sig_b64) % 4)
        actual_sig = base64.urlsafe_b64decode(sig_b64 + sig_pad)
        if not hmac.compare_digest(expected_sig, actual_sig):
            return None
        payload_pad = "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64 + payload_pad).decode("utf-8"))
        exp = payload.get("exp")
        if exp is not None and time.time() > exp:
            return None
        return payload
    except Exception:
        return None


def _extract_rate_limit_identity(request: Request, path: str) -> str:
    if "/auth/login" in path or "/auth/register" in path or "/auth/forgot-password" in path or "/auth/reset-password" in path:
        return f"ip:{_extract_client_ip(request)}"
    payload = _decode_jwt_payload(request.headers.get("authorization"))
    if payload:
        uid = payload.get("email") or payload.get("id") or payload.get("user_id") or payload.get("sub")
        if uid:
            return f"user:{str(uid).strip().lower()}"
    return f"ip:{_extract_client_ip(request)}"


def _check_gateway_rate_limit(identity: str, path: str) -> tuple[bool, int]:
    """Rate limiter qua Redis (fallback in-memory) chống brute-force & spam API."""
    if not settings.RATE_LIMIT_ENABLED:
        return True, 0
    if "/auth/login" in path or "/auth/register" in path or "/auth/forgot-password" in path or "/auth/reset-password" in path:
        bucket, limit, window = "auth_strict", 40, 60
    elif "/ai/" in path:
        bucket, limit, window = "ai_burst", 120, 60
    else:
        bucket, limit, window = "api_general", 1200, 60

    slot = int(time.time() // window)
    key = f"gw_rl:{bucket}:{identity}:{slot}"

    r_client = _get_gateway_redis()
    if r_client:
        try:
            count = int(r_client.incr(key))
            if count == 1:
                r_client.expire(key, window + 2)
            return count <= limit, max(0, limit - count)
        except Exception as exc:
            logger.warning("Gateway Redis rate-limit fallback to memory: %s", exc)

    now = time.time()
    with _LOCAL_RATE_LOCK:
        entry = _LOCAL_RATE_BUCKETS.get(key)
        if not entry or entry[1] < now:
            _LOCAL_RATE_BUCKETS[key] = [1, now + window]
            if len(_LOCAL_RATE_BUCKETS) > 5000:
                _LOCAL_RATE_BUCKETS.clear()
            return True, limit - 1
        entry[0] += 1
        return entry[0] <= limit, max(0, limit - entry[0])

def _require_gw_jwt_user(request: Request) -> dict:
    auth_header = request.headers.get("authorization")
    jwt_payload = _decode_jwt_payload(auth_header)
    if not jwt_payload:
        raise HTTPException(status_code=401, detail="Yêu cầu đăng nhập hợp lệ.")
    if _is_session_revoked_sync(jwt_payload):
        raise HTTPException(status_code=401, detail="Phiên đăng nhập đã hết hiệu lực.")
    email = str(jwt_payload.get("email") or "").strip().lower()
    if not email and jwt_payload.get("sub") and "@" in str(jwt_payload.get("sub")):
        email = str(jwt_payload.get("sub")).strip().lower()
    if not email:
        raise HTTPException(status_code=401, detail="Phiên đăng nhập thiếu thông tin email.")
    role = str(jwt_payload.get("role") or "lecturer").strip().lower()
    return {"email": email, "role": role, "is_admin": role in ("admin", "super_admin"), "payload": jwt_payload}
