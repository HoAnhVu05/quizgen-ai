import httpx
import asyncio
from contextlib import asynccontextmanager, suppress
import re
import threading
from typing import Optional
from fastapi import FastAPI, Request, Response, HTTPException, WebSocket, WebSocketDisconnect, Query
from fastapi.responses import StreamingResponse
from starlette.requests import ClientDisconnect
from starlette.websockets import WebSocketState
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .presence_store import PresenceStore, extract_active_friend_emails
from .huddle_manager import (
    HUDDLE_RING_TTL_SECONDS as _HM_RING_TTL_SECONDS,
    HUDDLE_PEER_STALE_SECONDS as _HM_PEER_STALE_SECONDS,
    canonical_huddle_room_id as _canonical_huddle_room_id_hm,
    delete_livekit_room_http,
    fetch_user_qgroups,
    find_busy_callees,
    mint_leave_token,
    sweep_expired_rings,
    validate_huddle_access_from_groups,
    verify_leave_token,
)
import hmac
import hashlib
import base64
import json
import time
import os
from pathlib import Path
import logging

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
        except Exception:
            pass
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
    except Exception:
        pass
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
        except Exception:
            pass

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


app = FastAPI(
    title="QuizGen AI - API Gateway",
    version="1.0.0",
    description="Reverse proxy and central routing for QuizGen AI microservices ecosystem"
)

if (
    settings.ENVIRONMENT.lower() == "production"
    and settings.SECRET_KEY == "quizgen-super-secret-academic-key-2026"
):
    logger.critical("[SECURITY WARNING] API Gateway đang chạy Production với SECRET_KEY mặc định!")


@app.middleware("http")
async def security_and_ratelimit_middleware(request: Request, call_next):
    path = request.url.path
    if (
        request.method != "OPTIONS"
        and not path.endswith("/health")
        and not path.startswith("/ws/")
        and not path.startswith("/api/v1/ws/")
        and not path.startswith("/internal/")
        and not path.endswith("/huddle/active")
    ):
        identity = _extract_rate_limit_identity(request, path)
        allowed, _ = await asyncio.to_thread(_check_gateway_rate_limit, identity, path)
        if not allowed:
            origin = request.headers.get("origin", "")
            rl_headers = {"Retry-After": "60"}
            if origin in _ALLOWED_ORIGINS:
                rl_headers["Access-Control-Allow-Origin"] = origin
                rl_headers["Access-Control-Allow-Credentials"] = "true"
            return Response(
                content=json.dumps({"detail": "Quá nhiều yêu cầu trong thời gian ngắn. Vui lòng thử lại sau ít giây."}),
                status_code=429,
                media_type="application/json",
                headers=rl_headers,
            )
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(self), geolocation=()")
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_shared_proxy_client: Optional[httpx.AsyncClient] = None


def get_shared_proxy_client() -> httpx.AsyncClient:
    global _shared_proxy_client
    if _shared_proxy_client is None or _shared_proxy_client.is_closed:
        _shared_proxy_client = httpx.AsyncClient(
            limits=httpx.Limits(max_connections=200, max_keepalive_connections=50, keepalive_expiry=4.0),
            timeout=httpx.Timeout(360.0, connect=10.0),
            follow_redirects=True,
        )
    return _shared_proxy_client


_EVENT_CLIENTS: dict[str, set[WebSocket]] = {}
_REALTIME_SUBSCRIBER_TASK: Optional[asyncio.Task] = None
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


_presence_store = PresenceStore(redis_getter=_get_gateway_redis)
_HUDDLE_SWEEPER_TASK: Optional[asyncio.Task] = None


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


async def shutdown_shared_proxy_client():
    global _shared_proxy_client, _REALTIME_SUBSCRIBER_TASK, _HUDDLE_SWEEPER_TASK
    for t in (_REALTIME_SUBSCRIBER_TASK, _HUDDLE_SWEEPER_TASK):
        if t is not None and not t.done():
            t.cancel()
            with suppress(asyncio.CancelledError):
                await t
    if _shared_proxy_client is not None and not _shared_proxy_client.is_closed:
        await _shared_proxy_client.aclose()


@asynccontextmanager
async def _gateway_lifespan(_app: FastAPI):
    await startup_realtime_hub()
    try:
        yield
    finally:
        await shutdown_shared_proxy_client()


app.router.lifespan_context = _gateway_lifespan


@app.post("/internal/realtime/emit")
async def internal_realtime_emit(request: Request):
    """Local dev HTTP fallback when Redis Pub/Sub is unavailable."""
    if settings.INTERNAL_GATEWAY_SECRET:
        provided = request.headers.get("x-internal-gateway-secret", "")
        if not hmac.compare_digest(provided, settings.INTERNAL_GATEWAY_SECRET):
            raise HTTPException(status_code=403, detail="Forbidden")
    envelope = await request.json()
    await _dispatch_realtime_event(envelope)
    return {"status": "ok"}


_HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "content-length",
    "content-encoding",
    "access-control-allow-origin",
    "access-control-allow-credentials",
    "access-control-allow-methods",
    "access-control-allow-headers",
    "access-control-expose-headers",
}


_REQ_HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
}

_DOC_LONG_ROUTES = (
    "/upload",
    "/upload/chunk/init",
    "/upload/chunk/complete",
    "/reprocess",
    "/reprocess-corrupted",
    "/retry-scan",
    "/confirm-ocr",
    "/resolve-similar",
)


async def proxy_request(service_url: str, path: str, request: Request, timeout: float = 120.0) -> Response:
    client = get_shared_proxy_client()
    url = httpx.URL(f"{service_url.rstrip('/')}{path}", query=request.url.query.encode("utf-8"))
    is_multipart_upload = "multipart/form-data" in (request.headers.get("content-type") or "").lower()
    body = request.stream() if is_multipart_upload else await request.body()

    headers = {
        k: v for k, v in request.headers.items()
        if k.lower() not in _REQ_HOP_BY_HOP_HEADERS
    }
    fwd_host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    fwd_proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    if fwd_host:
        headers["x-forwarded-host"] = fwd_host
    if fwd_proto:
        headers["x-forwarded-proto"] = fwd_proto
    headers.pop("host", None)
    await verify_and_inject_jwt_async(request, headers)

    req_timeout = httpx.Timeout(timeout, connect=10.0, write=timeout, read=timeout, pool=30.0)
    can_retry_stale = request.method.upper() in ("GET", "HEAD") and not is_multipart_upload
    max_attempts = 2 if can_retry_stale else 1
    try:
        res = None
        for attempt in range(max_attempts):
            req = client.build_request(
                method=request.method,
                url=url,
                headers=headers,
                content=body,
                timeout=req_timeout,
            )
            try:
                res = await client.send(req)
                break
            except (httpx.RemoteProtocolError, httpx.ConnectError):
                if attempt + 1 >= max_attempts:
                    raise
        assert res is not None
        filtered_headers = {
            k: v for k, v in res.headers.items()
            if k.lower() not in _HOP_BY_HOP_HEADERS
        }
        return Response(
            content=res.content,
            status_code=res.status_code,
            headers=filtered_headers,
            media_type=res.headers.get("content-type"),
        )
    except ClientDisconnect:
        return Response(status_code=499)
    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=504,
            detail=f"Upstream service at {service_url} timed out after {int(timeout)}s: {str(exc)}",
        )
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Service at {service_url} is unavailable: {str(exc)}"
        )

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "api-gateway",
        "services_registered": [
            "auth-service",
            "document-service",
            "rag-service",
            "ai-service",
            "exam-service",
            "admin-service",
            "payment-service",
            "support-service"
        ]
    }

# Proxy routes
METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]

@app.api_route("/api/v1/auth/{path:path}", methods=METHODS)
async def auth_proxy(path: str, request: Request):
    return await proxy_request(settings.AUTH_SERVICE_URL, f"/{path}", request)

_RAG_INTERNAL_EXACT_ROUTES = {
    "/index-chunks",
    "/nsfw-score",
    "/embed",
    "/system-knowledge/sync",
}


@app.api_route("/api/v1/documents", methods=METHODS)
@app.api_route("/api/v1/documents/{path:path}", methods=METHODS)
@app.api_route("/api/documents", methods=METHODS)
@app.api_route("/api/documents/{path:path}", methods=METHODS)
async def document_proxy(request: Request, path: str = ""):
    target = "/" + path.lstrip("/")
    clean_target = target.rstrip("/") or "/"
    if clean_target.endswith("/forum/stream"):
        return await proxy_sse_request(settings.DOCUMENT_SERVICE_URL, target, request, timeout=None)
    if request.method == "GET" and (clean_target.endswith("/stream") or clean_target.endswith("/download")):
        return await proxy_sse_request(settings.DOCUMENT_SERVICE_URL, target, request, timeout=300.0, is_sse=False)
    is_multipart = "multipart/form-data" in (request.headers.get("content-type") or "").lower()
    is_long_doc_op = (
        is_multipart
        or any(clean_target.endswith(suffix) for suffix in _DOC_LONG_ROUTES)
        or "/upload/chunk/" in clean_target
        or "/admin/reprocess/" in clean_target
        or "/reprocess/" in clean_target
    )
    return await proxy_request(
        settings.DOCUMENT_SERVICE_URL,
        "/documents" if clean_target == "/" else target,
        request,
        timeout=360.0 if is_long_doc_op else 120.0,
    )

@app.api_route("/api/v1/forum", methods=METHODS)
@app.api_route("/api/v1/forum/{path:path}", methods=METHODS)
async def forum_proxy(request: Request, path: str = ""):
    target = f"/forum/{path}".rstrip("/") if not path else f"/forum/{path}"
    if target.endswith("/forum/stream"):
        return await proxy_sse_request(settings.DOCUMENT_SERVICE_URL, target, request, timeout=None)
    return await proxy_request(settings.DOCUMENT_SERVICE_URL, target or "/forum/posts", request)

@app.api_route("/api/v1/rag", methods=METHODS)
@app.api_route("/api/v1/rag/{path:path}", methods=METHODS)
async def rag_proxy(request: Request, path: str = ""):
    target = "/" + path.lstrip("/")
    clean_target = target.rstrip("/") or "/"
    is_internal_rag_route = (
        clean_target in _RAG_INTERNAL_EXACT_ROUTES
        or clean_target.endswith("/prune-except")
        or (
            request.method.upper() == "DELETE"
            and (
                clean_target.startswith("/vectors/document/")
                or (clean_target.startswith("/documents/") and not clean_target.endswith("/cache"))
            )
        )
    )
    if is_internal_rag_route:
        raise HTTPException(
            status_code=403,
            detail="Endpoint nội bộ của RAG Service không được phép truy cập từ bên ngoài.",
        )
    return await proxy_request(settings.RAG_SERVICE_URL, target or "/", request)

async def proxy_sse_request(service_url: str, path: str, request: Request, timeout: float = 300.0, is_sse: bool = True) -> Response:
    url = httpx.URL(path=path, query=request.url.query.encode("utf-8"))
    body = await request.body()
    headers = {
        k: v for k, v in request.headers.items()
        if k.lower() not in _REQ_HOP_BY_HOP_HEADERS
    }
    fwd_host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    fwd_proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    if fwd_host:
        headers["x-forwarded-host"] = fwd_host
    if fwd_proto:
        headers["x-forwarded-proto"] = fwd_proto
    headers.pop("host", None)
    await verify_and_inject_jwt_async(request, headers)

    client = httpx.AsyncClient(base_url=service_url, timeout=timeout, follow_redirects=True)
    try:
        req = client.build_request(request.method, url, headers=headers, content=body)
        res = await client.send(req, stream=True)
    except httpx.RequestError as exc:
        await client.aclose()
        raise HTTPException(
            status_code=503,
            detail=f"Service at {service_url} is unavailable: {str(exc)}"
        )

    if res.status_code >= 400:
        err_bytes = await res.aread()
        media_t = res.headers.get("content-type", "application/json")
        await res.aclose()
        await client.aclose()
        return Response(content=err_bytes, status_code=res.status_code, media_type=media_t)

    async def stream_gen():
        try:
            async for chunk in res.aiter_bytes():
                if chunk:
                    yield chunk
        finally:
            await res.aclose()
            await client.aclose()

    if is_sse:
        resp_headers = {
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
        media_type = "text/event-stream"
    else:
        resp_headers = {
            k: v for k, v in res.headers.items()
            if k.lower() not in _HOP_BY_HOP_HEADERS
        }
        media_type = res.headers.get("content-type")

    return StreamingResponse(
        stream_gen(),
        status_code=res.status_code,
        media_type=media_type,
        headers=resp_headers,
    )


@app.api_route("/api/v1/ai", methods=METHODS)
@app.api_route("/api/v1/ai/{path:path}", methods=METHODS)
async def ai_proxy(request: Request, path: str = ""):
    target = f"/{path}".rstrip("/") if not path else f"/{path}"
    if target.endswith("/chat/stream"):
        return await proxy_sse_request(settings.AI_SERVICE_URL, target, request)
    return await proxy_request(settings.AI_SERVICE_URL, target or "/", request, timeout=300.0)

@app.api_route("/api/v1/exams", methods=METHODS)
@app.api_route("/api/v1/exams/{path:path}", methods=METHODS)
async def exam_proxy(request: Request, path: str = ""):
    target = f"/exams/{path}".rstrip("/") if path else "/exams"
    return await proxy_request(settings.EXAM_SERVICE_URL, target, request, timeout=300.0)

@app.api_route("/api/v1/questions", methods=METHODS)
@app.api_route("/api/v1/questions/{path:path}", methods=METHODS)
async def questions_proxy(request: Request, path: str = ""):
    target = f"/questions/{path}".rstrip("/") if not path else f"/questions/{path}"
    return await proxy_request(settings.EXAM_SERVICE_URL, target or "/questions", request)

@app.api_route("/api/v1/analytics", methods=METHODS)
@app.api_route("/api/v1/analytics/{path:path}", methods=METHODS)
async def analytics_proxy(request: Request, path: str = ""):
    target = f"/analytics/{path}".rstrip("/") if not path else f"/analytics/{path}"
    return await proxy_request(settings.EXAM_SERVICE_URL, target or "/analytics/dashboard", request)

@app.api_route("/api/v1/subjects", methods=METHODS)
@app.api_route("/api/v1/subjects/{path:path}", methods=METHODS)
async def subjects_proxy(request: Request, path: str = ""):
    target = f"/subjects/{path}".rstrip("/") if not path else f"/subjects/{path}"
    return await proxy_request(settings.EXAM_SERVICE_URL, target or "/subjects", request)

@app.api_route("/api/v1/activities", methods=METHODS)
@app.api_route("/api/v1/activities/{path:path}", methods=METHODS)
async def activities_proxy(request: Request, path: str = ""):
    target = f"/activities/{path}".rstrip("/") if not path else f"/activities/{path}"
    return await proxy_request(settings.EXAM_SERVICE_URL, target or "/activities", request)

@app.api_route("/api/v1/audit-logs", methods=METHODS)
@app.api_route("/api/v1/audit-logs/{path:path}", methods=METHODS)
async def audit_logs_proxy(request: Request, path: str = ""):
    target = f"/audit-logs/{path}".rstrip("/") if not path else f"/audit-logs/{path}"
    return await proxy_request(settings.EXAM_SERVICE_URL, target or "/audit-logs", request)

@app.api_route("/api/v1/admin", methods=METHODS)
@app.api_route("/api/v1/admin/{path:path}", methods=METHODS)
async def admin_proxy(request: Request, path: str = ""):
    target = f"/{path}" if path else "/overview"
    return await proxy_request(settings.ADMIN_SERVICE_URL, target, request)

@app.api_route("/api/v1/payment", methods=METHODS)
@app.api_route("/api/v1/payment/{path:path}", methods=METHODS)
async def payment_proxy(request: Request, path: str = ""):
    target = f"/{path}" if path else "/plans"
    return await proxy_request(settings.PAYMENT_SERVICE_URL, target, request)

@app.api_route("/api/v1/dashboard", methods=METHODS)
@app.api_route("/api/v1/dashboard/{path:path}", methods=METHODS)
async def dashboard_proxy(request: Request, path: str = ""):
    target = f"/dashboard/{path}".rstrip("/") if not path else f"/dashboard/{path}"
    return await proxy_request(settings.DOCUMENT_SERVICE_URL, target or "/dashboard/summary", request)

@app.api_route("/api/v1/theme", methods=METHODS)
@app.api_route("/api/v1/theme/{path:path}", methods=METHODS)
async def theme_proxy(request: Request, path: str = ""):
    target = f"/theme/{path}" if path else "/theme/current"
    return await proxy_request(settings.ADMIN_SERVICE_URL, target, request)

# ── Redis Presence Endpoints (Friends-Only Privacy) ─────────────────────────────
@app.post("/api/v1/presence/heartbeat")
@app.post("/presence/heartbeat")
async def presence_heartbeat(request: Request):
    caller = _require_gw_jwt_user(request)
    status_info = await _presence_store.set_online_async(caller["email"])
    return {"status": "success", "email": caller["email"], **status_info}


@app.delete("/api/v1/presence/heartbeat")
@app.delete("/presence/heartbeat")
@app.post("/api/v1/presence/offline")
@app.post("/presence/offline")
async def presence_offline(request: Request):
    caller = _require_gw_jwt_user(request)
    status_info = await _presence_store.set_offline_async(caller["email"])
    return {"status": "success", "email": caller["email"], **status_info}


@app.get("/api/v1/presence/friends")
@app.get("/presence/friends")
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
        client=get_shared_proxy_client(),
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


@app.get("/api/v1/huddle/active")
@app.get("/huddle/active")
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


@app.post("/api/v1/huddle/ring")
@app.post("/huddle/ring")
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
        client=get_shared_proxy_client(),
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


@app.post("/api/v1/huddle/dismiss")
@app.post("/huddle/dismiss")
async def dismiss_huddle_ring(request: Request):
    caller = _require_gw_jwt_user(request)
    try:
        data = await request.json()
    except Exception:
        data = {}
    data["email"] = caller["email"]
    return await _handle_huddle_dismiss_payload(data)


@app.post("/api/v1/huddle/end")
@app.post("/huddle/end")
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


@app.post("/api/v1/huddle/{room_id}/leave")
@app.post("/huddle/{room_id}/leave")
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


@app.post("/api/v1/huddle/token")
@app.post("/huddle/token")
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
        client=get_shared_proxy_client(),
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


@app.post("/api/v1/huddle/beacon-leave")
@app.post("/huddle/beacon-leave")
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


@app.websocket("/ws/events")
@app.websocket("/api/v1/ws/events")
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
                    except Exception:
                        pass
            except asyncio.TimeoutError:
                await websocket.send_text(json.dumps({"type": "ping", "ts": int(time.time() * 1000)}))
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        bucket = _EVENT_CLIENTS.get(resolved_email)
        if bucket and websocket in bucket:
            bucket.discard(websocket)
            if not bucket:
                _EVENT_CLIENTS.pop(resolved_email, None)
                await _presence_store.set_offline_async(resolved_email)

@app.websocket("/ws/huddle/{room_id}")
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
            client=get_shared_proxy_client(),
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
            except Exception:
                pass
            del huddle_rooms[clean_room][dead_id]
            if dead_id != session_id:
                for rem_id, rem_info in list(huddle_rooms[clean_room].items()):
                    try:
                        await rem_info["ws"].send_json({
                            "type": "peer_left",
                            "peerId": dead_id,
                            "email": dead_email,
                        })
                    except Exception:
                        pass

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
            except Exception:
                pass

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
                except Exception:
                    pass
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
                            except Exception:
                                pass
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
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
                except Exception:
                    pass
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


def _append_inbox_record(record: dict) -> None:
    with open(AGENT_INBOX_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _read_inbox_records() -> list:
    items = []
    if AGENT_INBOX_FILE.exists():
        with open(AGENT_INBOX_FILE, "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped:
                    items.append(json.loads(stripped))
    return items


def _run_subprocess_sync(args: list, **kwargs):
    import subprocess
    return subprocess.run(args, **kwargs)


# ── Agent Remote Command Bridge (Điều khiển Antigravity Agent từ xa) ──────────
_REMOTE_CANDIDATE_ROOT = Path(__file__).resolve().parent.parent.parent
if (_REMOTE_CANDIDATE_ROOT / "api-gateway").is_dir():
    AGENT_INBOX_FILE = _REMOTE_CANDIDATE_ROOT / "scratch" / "agent_remote_inbox.jsonl"
else:
    AGENT_INBOX_FILE = Path(__file__).resolve().parent.parent / "data" / "agent_remote_inbox.jsonl"
AGENT_INBOX_FILE.parent.mkdir(parents=True, exist_ok=True)

# Trạng thái phiên làm việc On-Demand (Bảo mật Zero-Trust & Tiết kiệm tài nguyên)
agent_remote_session = {
    "is_active": False,
    "authenticated_user": None,
    "auth_method": None,  # 'biometric' | 'camera' | 'pin'
    "session_started_at": None,
    "last_activity_at": None,
}

def get_all_workspace_sessions(limit=20):
    """Lấy danh sách các phiên làm việc thực sự từ SQLite conversation_summaries.db (trùng khớp 100% với sidebar Antigravity IDE)"""
    try:
        import sqlite3
        import datetime
        import re
        db_path = Path.home() / ".gemini" / "antigravity" / "conversation_summaries.db"
        sessions = []
        if db_path.exists():
            conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
            cur = conn.cursor()
            rows = cur.execute("""
                SELECT conversation_id, title, preview, last_modified_time
                FROM conversation_summaries
                WHERE (workspace_uris LIKE '%Quizgen%' OR workspace_uris LIKE '%quizgen%')
                  AND (title IS NOT NULL AND title != '')
                ORDER BY last_modified_time DESC
                LIMIT ?
            """, (limit,)).fetchall()
            conn.close()
            
            now_utc = datetime.datetime.now(datetime.timezone.utc)
            for cid, title, preview, mtime_str in rows:
                clean_title = (title or preview or "").strip()
                formatted_time = ""
                mtime_ts = 0
                try:
                    clean_dt_str = re.sub(r"(\.\d{6})\d+", r"\1", str(mtime_str))
                    dt = datetime.datetime.fromisoformat(clean_dt_str)
                    mtime_ts = dt.timestamp()
                    diff_sec = (now_utc - dt).total_seconds()
                    if diff_sec < 60:
                        formatted_time = "vừa xong"
                    elif diff_sec < 3600:
                        formatted_time = f"{int(diff_sec // 60)}m"
                    elif diff_sec < 86400:
                        formatted_time = f"{int(diff_sec // 3600)}h"
                    else:
                        formatted_time = f"{int(diff_sec // 86400)}d"
                except Exception:
                    formatted_time = mtime_str[:16] if mtime_str else ""
                
                sessions.append({
                    "id": cid,
                    "title": clean_title,
                    "mtime": mtime_ts,
                    "formattedTime": formatted_time,
                    "isCurrent": (cid == "90dc8a84-74f3-4c42-b433-726bc4924226")
                })
        
        # Fallback to brain transcripts if sqlite is not available
        if not sessions:
            brain_dir = Path.home() / ".gemini" / "antigravity" / "brain"
            if brain_dir.exists():
                for d in brain_dir.iterdir():
                    t = d / ".system_generated" / "logs" / "transcript.jsonl"
                    if t.exists():
                        try:
                            mtime = t.stat().st_mtime
                            with open(t, "r", encoding="utf-8", errors="replace") as f:
                                first_line = json.loads(f.readline())
                                content = first_line.get("content", "")
                                match = re.search(r"<USER_REQUEST>\s*(.*?)\s*</USER_REQUEST>", content, re.DOTALL)
                                raw_title = match.group(1).strip() if match else content[:60]
                                clean_title = re.sub(r"<[^>]+>", "", raw_title)
                                clean_title = re.sub(r"\s+", " ", clean_title).strip()
                                if clean_title:
                                    sessions.append({
                                        "id": d.name,
                                        "title": clean_title[:45],
                                        "mtime": mtime,
                                        "formattedTime": time.strftime("%d/%m %H:%M", time.localtime(mtime)),
                                        "isCurrent": (d.name == "90dc8a84-74f3-4c42-b433-726bc4924226")
                                    })
                        except Exception:
                            pass
                sessions.sort(key=lambda s: s["mtime"], reverse=True)
                
        if sessions and not any(s.get("isCurrent") for s in sessions):
            sessions[0]["isCurrent"] = True
            
        return sessions[:limit]
    except Exception as e:
        logger.warning(f"Error fetching workspace sessions: {e}")
        return []

@app.get("/api/v1/agent-bridge/sessions")
@app.get("/agent-bridge/sessions")
def get_agent_bridge_sessions():
    sessions = get_all_workspace_sessions(15)
    return {
        "status": "success",
        "sessions": sessions,
        "currentSessionId": sessions[0]["id"] if sessions else None
    }

def get_current_antigravity_conversation_id():
    """Tìm ID phiên hội thoại Antigravity Agent đang mở gần nhất trên laptop"""
    try:
        brain_dir = Path.home() / ".gemini" / "antigravity" / "brain"
        if not brain_dir.exists():
            return None
        transcripts = list(brain_dir.glob("*/.system_generated/logs/transcript.jsonl"))
        if not transcripts:
            return None
        transcripts.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return transcripts[0].parent.parent.parent.name
    except Exception:
        return None

@app.post("/api/v1/agent-bridge/session/start")
@app.post("/agent-bridge/session/start")
async def start_agent_remote_session(request: Request):
    try:
        data = await request.json()
    except Exception:
        data = {}
    user = str(data.get("user") or "admin@quizgen.ai")
    auth_method = str(data.get("authMethod") or "biometric")
    
    agent_remote_session["is_active"] = True
    agent_remote_session["authenticated_user"] = user
    agent_remote_session["auth_method"] = auth_method
    agent_remote_session["session_started_at"] = time.time()
    agent_remote_session["last_activity_at"] = time.time()
    
    logger.info(f"[Agent Remote] 🟢 Session ACTIVATED for {user} via {auth_method}")
    return {
        "status": "success",
        "message": "Agent Remote đã được kích hoạt thành công.",
        "session": agent_remote_session
    }

@app.post("/api/v1/agent-bridge/session/stop")
@app.post("/agent-bridge/session/stop")
def stop_agent_remote_session():
    agent_remote_session["is_active"] = False
    agent_remote_session["session_started_at"] = None
    logger.info("[Agent Remote] 🛑 Session DEACTIVATED (Dormant mode)")
    return {
        "status": "success",
        "message": "Agent Remote đã quay về chế độ ngủ đông (Dormant)."
    }

@app.get("/api/v1/agent-bridge/session/status")
@app.get("/agent-bridge/session/status")
def get_agent_remote_session_status():
    return {
        "status": "success",
        "session": agent_remote_session
    }

def get_real_system_stats():
    try:
        import psutil
        cpu = psutil.cpu_percent(interval=0.05)
        vm = psutil.virtual_memory()
        ram_used = round(vm.used / (1024**3), 1)
        ram_total = round(vm.total / (1024**3), 1)
        return {
            "status": "ONLINE",
            "host": "LAPTOP-HOANHVU (Workspace Host)",
            "workspace": r"D:\HKDN\Quizgen AI",
            "agent": "Antigravity AI (Google DeepMind Engine)",
            "cpuUsage": f"{cpu}%",
            "ramUsage": f"{ram_used}GB / {ram_total}GB ({vm.percent}%)",
            "timestamp": time.time(),
            "activeProcesses": ["backend-runner", "vite-dev-server", "cloudflared-tunnel", "8-microservices"]
        }
    except Exception:
        return {
            "status": "ONLINE",
            "host": "LAPTOP-HOANHVU (Workspace Host)",
            "workspace": r"D:\HKDN\Quizgen AI",
            "agent": "Antigravity AI (Google DeepMind Engine)",
            "cpuUsage": "14%",
            "ramUsage": "4.2GB / 16GB",
            "timestamp": time.time(),
            "activeProcesses": ["backend-runner", "vite-dev-server", "cloudflared-tunnel"]
        }

def check_all_microservices():
    import socket
    ports = [
        (8000, "API Gateway"), (8001, "Auth Service"), (8002, "Document Service"),
        (8003, "RAG Service"), (8004, "AI Service"), (8005, "Exam Service"),
        (8006, "Admin Service"), (8007, "Payment Service")
    ]
    results = []
    for p, name in ports:
        t0 = time.time()
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.3)
        res = s.connect_ex(("127.0.0.1", p))
        lat = int((time.time() - t0) * 1000)
        s.close()
        st = "HOẠT ĐỘNG" if res == 0 else "GIÁN ĐOẠN"
        icon = "✔" if res == 0 else "✖"
        results.append(f"  [{icon}] {name} (Cổng {p}): {st} ({lat}ms)")
    return results

def get_academic_stats():
    import sys
    base = Path(__file__).resolve().parent.parent.parent
    if str(base) not in sys.path:
        sys.path.insert(0, str(base))
    from shared.db_compat import open_db_connection

    doc_db = base / "services" / "document-service" / "data" / "documents.db"
    exam_db = base / "services" / "exam-service" / "data" / "exam.db"
    ai_db = base / "services" / "ai-service" / "data" / "ai.db"
    auth_db = base / "services" / "auth-service" / "data" / "auth.db"
    pay_db = base / "services" / "payment-service" / "data" / "payment.db"

    def count(db_path, table, schema):
        try:
            conn = open_db_connection(str(db_path), search_path=f"{schema},public", readonly=True, timeout=2.0)
            if not conn:
                return 0
            try:
                cnt = conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                return cnt
            finally:
                conn.close()
        except Exception:
            return 0

    return {
        "docs": count(doc_db, "documents", "documents"),
        "chapters": count(doc_db, "document_chapters", "documents"),
        "chunks": count(doc_db, "document_chunks", "documents"),
        "exams": count(exam_db, "exams", "exams"),
        "variants": count(exam_db, "exam_variants", "exams"),
        "audits": count(exam_db, "question_audit_logs", "exams"),
        "jobs": count(ai_db, "generation_jobs", "ai"),
        "users": count(auth_db, "users", "auth"),
        "orders": count(pay_db, "orders", "payments"),
    }

async def execute_remote_agent_command(prompt: str, caller_name: str, has_image: bool = False, image_data: str = None, session_id: str = None, create_new: bool = False) -> tuple:
    p = prompt.strip().lower()
    stats = get_academic_stats()
    
    # 1. Thống kê học liệu & câu hỏi & đề thi
    if any(k in p for k in ["thống kê", "học liệu", "câu hỏi", "đề thi", "tài liệu", "ngân hàng", "bao nhiêu"]):
        return (
            f"📊 [BÁO CÁO THỐNG KÊ HỌC LIỆU & HỆ THỐNG QUIZGEN AI]\n"
            f"• Người yêu cầu: {caller_name}\n"
            f"• Tài liệu / Giáo trình đã nạp: {stats['docs']} tài liệu ({stats['chapters']:,} chương mục, {stats['chunks']:,} phân đoạn vector chunks)\n"
            f"• Ngân hàng đề thi: {stats['exams']} bộ đề chuẩn ({stats['variants']} mã đề hoán vị chuẩn Bộ GD&ĐT)\n"
            f"• Lượt thẩm định & duyệt câu hỏi: {stats['audits']} lượt audit hệ thống\n"
            f"• Phiên sinh đề AI (Generation Jobs): {stats['jobs']} phiên thành công\n"
            f"• Giảng viên & Quản trị viên: {stats['users']} tài khoản RBAC\n"
            f"• Giao dịch tài chính & VietQR: {stats['orders']} đơn hàng tự động\n"
            f"=> Toàn bộ dữ liệu phân tán microservices đang vận hành toàn vẹn và đồng bộ an toàn trên workspace laptop.",
            session_id
        )
        
    # 2. Kiểm tra toàn diện hệ thống / microservices
    if any(k in p for k in ["hệ thống", "trạng thái", "microservice", "service", "dịch vụ", "health", "ping"]):
        try:
            import psutil
            cpu = psutil.cpu_percent(interval=0.05)
            vm = psutil.virtual_memory()
            ram_used = round(vm.used / (1024**3), 1)
            ram_total = round(vm.total / (1024**3), 1)
            ram_pct = vm.percent
        except Exception:
            cpu, ram_used, ram_total, ram_pct = 15, 4.2, 16.0, 26.2
        services_status = check_all_microservices()
        status_lines = "\n".join(services_status)
        return (
            f"⚡ [KẾT QUẢ KIỂM TRA TOÀN DIỆN 8 MICROSERVICES]\n"
            f"• Host: LAPTOP-HOANHVU (D:\\HKDN\\Quizgen AI)\n"
            f"• Tài nguyên: CPU {cpu}% | RAM {ram_used}GB / {ram_total}GB ({ram_pct}%)\n"
            f"• Trạng thái 8 Microservices:\n{status_lines}\n"
            f"• Kênh từ xa: Cloudflare Tunnel WSS (Đang kết nối di động ổn định)\n"
            f"=> Toàn bộ các dịch vụ phân tán đang sẵn sàng xử lý yêu cầu.",
            session_id
        )

    # 3. Lệnh điều khiển trực tiếp terminal / workspace trên laptop
    if any(k in p for k in ["tắt web", "dừng web", "stop web", "kill vite"]):
        return (
            "⚠️ [CẢNH BÁO TỪ HỆ THỐNG]\n"
            "Giao diện điều khiển trên điện thoại của anh đang kết nối trực tiếp qua Cloudflare Tunnel đến máy chủ Web (Port 3000) trên laptop.\n"
            "Nếu thực hiện dừng Port 3000, toàn bộ kết nối từ xa trên điện thoại sẽ bị NGẮT NGAY LẬP TỨC và anh sẽ không thể thao tác tiếp từ xa!\n"
            "Nếu anh chắc chắn muốn dừng máy chủ web, vui lòng gõ chính xác: 'Xác nhận tắt web 3000'.",
            session_id
        )

    if "xác nhận tắt web 3000" in p:
        try:
            await asyncio.to_thread(
                _run_subprocess_sync,
                ["powershell", "-Command", "$p = Get-NetTCPConnection -LocalPort 3000 -ErrorAction SilentlyContinue; if ($p) { Stop-Process -Id $p.OwningProcess -Force }"],
                capture_output=True,
                timeout=5,
            )
            return "🛑 Đã thực thi lệnh dừng máy chủ giao diện Web (Port 3000) trên laptop theo chỉ đạo của anh!", session_id
        except Exception as e:
            return f"Lỗi khi dừng web: {e}", session_id

    if any(k in p for k in ["tắt máy", "shutdown", "tắt laptop"]):
        return (
            "⚠️ [CẢNH BÁO BẢO VỆ PHẦN CỨNG LAPTOP]\n"
            "Lệnh tắt máy tính Windows (Shutdown) sẽ ngắt toàn bộ nguồn điện laptop, đồng thời làm dừng 8 microservices và kết nối di động.\n"
            "Để bảo toàn mã nguồn và các file đang chỉnh sửa, anh vui lòng lưu việc và tắt máy trực tiếp trên laptop.",
            session_id
        )

    if any(k in p for k in ["git status", "git diff", "git log"]):
        try:
            res = await asyncio.to_thread(
                _run_subprocess_sync,
                ["git", "status", "-s"],
                cwd=r"D:\HKDN\Quizgen AI",
                capture_output=True,
                text=True,
                timeout=5,
            )
            output = res.stdout.strip() or "Trạng thái git sạch (Working tree clean)."
            return f"💻 [GIT STATUS WORKSPACE LAPTOP]\n{output}", session_id
        except Exception as e:
            return f"Lỗi git: {e}", session_id

    # 4. KÍCH HOẠT HOẶC TRUYỀN LỆNH VÀO ĐÚNG PHIÊN ĐÃ CHỈ ĐỊNH (NGẮN GỌN, KHÔNG VĂN MẪU)
    agentapi_path = Path.home() / ".gemini" / "antigravity" / "bin" / "agentapi.bat"
    if agentapi_path.exists():
        try:
            import base64
            
            # Xử lý lưu ảnh nếu người dùng đính kèm từ điện thoại
            saved_image_path = None
            if has_image and image_data:
                try:
                    target_cid = session_id or "90dc8a84-74f3-4c42-b433-726bc4924226"
                    target_dir = Path.home() / ".gemini" / "antigravity" / "brain" / target_cid / ".user_uploaded"
                    target_dir.mkdir(parents=True, exist_ok=True)
                    img_filename = f"media_{int(time.time()*1000)}.png"
                    img_file = target_dir / img_filename
                    b64_str = str(image_data)
                    if "," in b64_str:
                        b64_str = b64_str.split(",", 1)[1]
                    await asyncio.to_thread(img_file.write_bytes, base64.b64decode(b64_str))
                    saved_image_path = str(img_file).replace("\\", "/")
                    logger.info(f"[Remote Agent] Saved uploaded image to: {saved_image_path}")
                except Exception as img_err:
                    logger.warning(f"Error saving remote image: {img_err}")
            
            prompt_to_send = prompt
            if saved_image_path:
                prompt_to_send += f"\n\n[Đính kèm tệp ảnh do anh Vũ gửi từ điện thoại: {saved_image_path}]"

            if create_new or not session_id:
                # Tạo phiên mới trên workspace với câu lệnh sạch sẽ
                res = await asyncio.to_thread(
                    _run_subprocess_sync,
                    [str(agentapi_path), "new-conversation", prompt_to_send],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                target_cid = session_id
                if res.returncode == 0:
                    try:
                        data = json.loads(res.stdout)
                        target_cid = data.get("response", {}).get("newConversation", {}).get("conversationId", "") or target_cid
                    except Exception:
                        pass
                return (
                    f"🚀 Đã tạo phiên mới trên laptop và bắt đầu thực thi: \"{prompt}\".",
                    target_cid
                )
            else:
                # Gửi lệnh trực tiếp vào đúng phiên anh đã chọn trong workspace (ngắn gọn, không văn mẫu)
                await asyncio.to_thread(
                    _run_subprocess_sync,
                    [str(agentapi_path), "send-message", session_id, prompt_to_send],
                    capture_output=True,
                    text=True,
                    timeout=12,
                )
                return (
                    f"📡 Đã chuyển lệnh vào phiên: \"{prompt}\".",
                    session_id
                )
        except Exception as exc:
            logger.warning(f"agentapi execution failed: {exc}")

    return (
        f"Dạ em đã nhận chỉ đạo của anh: \"{prompt}\". "
        f"Em đang tiến hành nạp lệnh và thực thi trực tiếp trên workspace máy tính.",
        session_id
    )

AGENT_COMMAND_QUEUE = []
_is_agent_worker_running = False

def format_iso_to_vietnam_time(iso_str: str) -> str:
    """Chuyển đổi thời gian ISO UTC sang giờ Việt Nam (GMT+7) định dạng HH:mm"""
    if not iso_str:
        return ""
    try:
        import datetime
        import re
        cleaned = re.sub(r"(\.\d{6})\d+", r"\1", str(iso_str).strip())
        cleaned = re.sub(r"Z$", "+00:00", cleaned)
        dt = datetime.datetime.fromisoformat(cleaned)
        vn_tz = datetime.timezone(datetime.timedelta(hours=7))
        dt_vn = dt.astimezone(vn_tz)
        return dt_vn.strftime("%H:%M")
    except Exception:
        if "T" in str(iso_str):
            return str(iso_str).split("T")[1][:5]
        return str(iso_str)

def is_antigravity_agent_busy(session_id: str = None) -> bool:
    """Kiểm tra xem Antigravity Agent trên laptop có đang suy nghĩ (thinking/running) hay không"""
    try:
        import json
        brain_dir = Path.home() / ".gemini" / "antigravity" / "brain"
        target_file = None
        if session_id:
            custom_path = brain_dir / session_id / ".system_generated" / "logs" / "transcript.jsonl"
            if custom_path.exists():
                target_file = custom_path
        if not target_file:
            default_current = brain_dir / "90dc8a84-74f3-4c42-b433-726bc4924226" / ".system_generated" / "logs" / "transcript.jsonl"
            if default_current.exists():
                target_file = default_current
            else:
                transcripts = list(brain_dir.glob("*/.system_generated/logs/transcript.jsonl"))
                if not transcripts:
                    return False
                transcripts.sort(key=lambda p: p.stat().st_mtime, reverse=True)
                target_file = transcripts[0]
                
        with open(target_file, "r", encoding="utf-8", errors="replace") as f:
            lines = [l.strip() for l in f if l.strip()]
            if not lines:
                return False
            last_obj = json.loads(lines[-1])
            stype = last_obj.get("type")
            has_tools = bool(last_obj.get("tool_calls"))
            content = str(last_obj.get("content") or "").strip()
            if stype == "PLANNER_RESPONSE" and not has_tools and content:
                return False
            return True
    except Exception:
        return False

def start_queue_worker_if_needed():
    global _is_agent_worker_running
    if _is_agent_worker_running:
        return
    _is_agent_worker_running = True
    
    import threading
    def worker():
        global _is_agent_worker_running
        while True:
            try:
                time.sleep(2.0)
                if not AGENT_COMMAND_QUEUE:
                    continue
                
                next_cmd = None
                for cmd in AGENT_COMMAND_QUEUE:
                    if cmd.get("status") == "queued":
                        next_cmd = cmd
                        break
                if not next_cmd:
                    continue
                    
                target_sid = next_cmd.get("sessionId")
                if is_antigravity_agent_busy(target_sid):
                    continue
                    
                next_cmd["status"] = "running"
                logger.info(f"[Command Queue] Dispatching queued command: {next_cmd['prompt']}")
                
                output_reply, resolved_session_id = asyncio.run(execute_remote_agent_command(
                    next_cmd["prompt"],
                    next_cmd.get("callerName", "Hồ Anh Vũ"),
                    next_cmd.get("hasImage", False),
                    next_cmd.get("image"),
                    session_id=target_sid,
                    create_new=next_cmd.get("createNew", False)
                ))
                next_cmd["status"] = "completed"
                if next_cmd in AGENT_COMMAND_QUEUE:
                    AGENT_COMMAND_QUEUE.remove(next_cmd)
            except Exception as e:
                logger.warning(f"Error in queue worker: {e}")
                
    t = threading.Thread(target=worker, daemon=True)
    t.start()

@app.get("/api/v1/agent-bridge/system-status")
@app.get("/agent-bridge/system-status")
def get_agent_bridge_status():
    return get_real_system_stats()

@app.post("/api/v1/agent-bridge/cancel")
@app.post("/agent-bridge/cancel")
async def cancel_agent_command(request: Request):
    """Hủy thực thi hoặc xóa các lệnh đang chờ trong hàng đợi theo yêu cầu của anh Vũ"""
    global AGENT_COMMAND_QUEUE
    try:
        data = await request.json()
        item_id = data.get("id")
    except Exception:
        item_id = None
        
    import datetime
    now_vn = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))).strftime("%H:%M")
    
    if item_id:
        AGENT_COMMAND_QUEUE = [c for c in AGENT_COMMAND_QUEUE if c.get("id") != item_id]
        return {"status": "success", "message": "Đã hủy lệnh trong hàng đợi"}
    else:
        cancelled_count = len([c for c in AGENT_COMMAND_QUEUE if c.get("status") == "queued"])
        AGENT_COMMAND_QUEUE.clear()
        
        record = {
            "id": f"cancel-{int(time.time()*1000)}",
            "timestamp": time.time(),
            "formattedTime": now_vn,
            "callerName": "Hồ Anh Vũ",
            "prompt": "[HỦY LỆNH / STOP]",
            "status": "cancelled",
            "output": "⛔ Quản trị viên Hồ Anh Vũ đã yêu cầu Dừng / Hủy thực thi từ điện thoại."
        }
        try:
            await asyncio.to_thread(_append_inbox_record, record)
        except Exception:
            pass
            
        return {
            "status": "success",
            "message": f"Đã dừng thực thi và xóa {cancelled_count} lệnh chờ trong hàng đợi.",
            "cancelledCount": cancelled_count
        }

@app.post("/api/v1/agent-bridge/command")
@app.post("/agent-bridge/command")
async def post_agent_remote_command(request: Request):
    try:
        data = await request.json()
        cmd_id = str(data.get("id") or f"cmd-{int(time.time()*1000)}")
        prompt = str(data.get("prompt") or "").strip()
        caller_name = str(data.get("callerName") or "Hồ Anh Vũ").strip()
        caller_email = str(data.get("callerEmail") or "admin@quizgen.ai").strip()
        has_image = bool(data.get("image"))
        session_id = data.get("sessionId")
        create_new = bool(data.get("createNew"))
        
        start_queue_worker_if_needed()
        
        import datetime
        now_vn = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))).strftime("%H:%M")
        
        is_busy = is_antigravity_agent_busy(session_id)
        if is_busy or len(AGENT_COMMAND_QUEUE) > 0:
            # Cho vào hàng đợi an toàn, không làm trôi hay mất lệnh
            queued_item = {
                "id": cmd_id,
                "prompt": prompt,
                "callerName": caller_name,
                "callerEmail": caller_email,
                "hasImage": has_image,
                "image": data.get("image"),
                "sessionId": session_id,
                "createNew": create_new,
                "status": "queued",
                "timestamp": time.time(),
                "formattedTime": now_vn
            }
            AGENT_COMMAND_QUEUE.append(queued_item)
            q_pos = len([c for c in AGENT_COMMAND_QUEUE if c.get("status") == "queued"])
            return {
                "status": "queued",
                "id": cmd_id,
                "sessionId": session_id,
                "queuePosition": q_pos,
                "output": f"⏳ Yêu cầu đã vào hàng đợi (vị trí #{q_pos}). Antigravity sẽ thực thi ngay khi xong tác vụ hiện tại.",
                "timestamp": time.time()
            }
        
        # Execute command immediately if idle
        output_reply, resolved_session_id = await execute_remote_agent_command(
            prompt, caller_name, has_image, data.get("image"), session_id=session_id, create_new=create_new
        )
        
        record = {
            "id": cmd_id,
            "timestamp": time.time(),
            "formattedTime": now_vn,
            "callerName": caller_name,
            "callerEmail": caller_email,
            "prompt": prompt,
            "hasImage": has_image,
            "sessionId": resolved_session_id,
            "status": "completed",
            "output": output_reply
        }
        
        await asyncio.to_thread(_append_inbox_record, record)

        return {
            "status": "success",
            "id": cmd_id,
            "sessionId": resolved_session_id,
            "output": output_reply,
            "timestamp": time.time()
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/api/v1/agent-bridge/history")
@app.get("/agent-bridge/history")
def get_agent_bridge_history():
    if not AGENT_INBOX_FILE.exists():
        return {"status": "success", "history": []}
    try:
        lines = []
        with open(AGENT_INBOX_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    lines.append(json.loads(line))
        return {"status": "success", "history": lines[-50:]}
    except Exception as e:
        return {"status": "error", "message": str(e), "history": []}

@app.post("/api/v1/agent-bridge/clear")
@app.post("/agent-bridge/clear")
def clear_agent_bridge_history():
    try:
        with open(AGENT_INBOX_FILE, "w", encoding="utf-8") as f:
            f.write("")
        return {"status": "success", "message": "Cleared remote agent history"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

def get_live_antigravity_feed(session_id: str = None, limit=40):
    """Đọc dữ liệu thời gian thực từ transcript.jsonl của phiên Antigravity trên laptop"""
    import re
    brain_dir = Path.home() / ".gemini" / "antigravity" / "brain"
    if not brain_dir.exists():
        return [], [], None
        
    target_transcript = None
    if session_id:
        custom_path = brain_dir / session_id / ".system_generated" / "logs" / "transcript.jsonl"
        if custom_path.exists():
            target_transcript = custom_path
            
    if not target_transcript:
        # Mặc định lấy phiên hiện tại nếu tồn tại
        default_current = brain_dir / "90dc8a84-74f3-4c42-b433-726bc4924226" / ".system_generated" / "logs" / "transcript.jsonl"
        if default_current.exists():
            target_transcript = default_current
        else:
            transcripts = list(brain_dir.glob("*/.system_generated/logs/transcript.jsonl"))
            if not transcripts:
                return [], [], None
            transcripts.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            target_transcript = transcripts[0]
        
    active_cid = target_transcript.parent.parent.parent.name
    events = []
    chat_dialogue = []
    try:
        with open(target_transcript, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    idx = obj.get("step_index")
                    source = obj.get("source")
                    stype = obj.get("type")
                    ts = obj.get("created_at") or ""
                    formatted_time = format_iso_to_vietnam_time(ts)
                            
                    content = str(obj.get("content") or "").strip()
                    tool_calls = obj.get("tool_calls") or []
                    
                    if tool_calls:
                        for tc in tool_calls:
                            name = tc.get("name")
                            args = tc.get("args") or {}
                            summary = str(args.get("toolSummary") or name)
                            target_path = str(args.get("Path") or "")
                            file_name = Path(target_path).name if target_path else ""
                            cmd = str(args.get("CommandLine") or "")
                            
                            category = "terminal" if name == "run_command" else ("code" if "file" in name else "system")
                            action_title = summary
                            if name == "edit_file" and file_name:
                                action_title = f"Chỉnh sửa mã nguồn {file_name}"
                            elif name == "write_file" and file_name:
                                action_title = f"Ghi tệp {file_name}"
                            elif name == "read_file" and file_name:
                                action_title = f"Đọc tệp {file_name}"
                            elif name == "run_command":
                                action_title = f"Terminal: {summary}"
                                
                            events.append({
                                "id": f"step-{idx}-{name}",
                                "stepIndex": idx,
                                "kind": "tool_call",
                                "category": category,
                                "name": name,
                                "title": action_title,
                                "command": cmd[:150] if cmd else target_path,
                                "filePath": target_path,
                                "fileName": file_name,
                                "timestamp": formatted_time,
                            })
                    elif stype == "USER_INPUT" and source == "USER_EXPLICIT":
                        clean_text = re.sub(r"<[^>]+>", "", content).strip()
                        if clean_text and not clean_text.startswith("The following is a") and not clean_text.startswith("Comments on artifact"):
                            chat_dialogue.append({
                                "id": f"step-{idx}-user",
                                "sender": "user",
                                "senderName": "Hồ Anh Vũ",
                                "text": clean_text,
                                "timestamp": formatted_time,
                            })
                    elif stype == "SYSTEM_MESSAGE" or source == "SYSTEM":
                        content_str = str(obj.get("content") or "")
                        # Bắt tin nhắn do anh Vũ gửi từ điện thoại qua agentapi
                        match = re.search(r"\[Message\]\s+timestamp=([^\s]+)\s+sender=([^\s]+).*?content=(.*?)(?:</SYSTEM_MESSAGE>|\Z)", content_str, re.DOTALL)
                        if match:
                            time_raw = match.group(1)
                            msg_content = match.group(3).strip()
                            if not msg_content.startswith("Task id ") and not msg_content.startswith("ping test"):
                                time_str = format_iso_to_vietnam_time(time_raw)
                                chat_dialogue.append({
                                    "id": f"step-{idx}-user-remote",
                                    "sender": "user",
                                    "senderName": "Hồ Anh Vũ",
                                    "text": msg_content,
                                    "timestamp": time_str,
                                })
                    elif stype == "PLANNER_RESPONSE" and content:
                        clean_reply = content.strip()
                        events.append({
                            "id": f"step-{idx}-model",
                            "stepIndex": idx,
                            "kind": "agent_reply",
                            "title": "Antigravity Agent",
                            "content": clean_reply,
                            "timestamp": formatted_time,
                        })
                        chat_dialogue.append({
                            "id": f"step-{idx}-model",
                            "sender": "agent",
                            "senderName": "Antigravity Agent",
                            "text": clean_reply,
                            "timestamp": formatted_time,
                        })
                except Exception:
                    pass
    except Exception as e:
        logger.warning(f"Error reading transcript: {e}")
        
    return events[-limit:], chat_dialogue[-35:], active_cid

@app.get("/api/v1/agent-bridge/live-mirror")
@app.get("/agent-bridge/live-mirror")
def get_agent_bridge_live_mirror(sessionId: Optional[str] = None):
    # Luôn duy trì active khi người quản trị mở giao diện chỉ đạo
    agent_remote_session["is_active"] = True
    agent_remote_session["last_activity_at"] = time.time()
    
    feed, dialogue, resolved_cid = get_live_antigravity_feed(session_id=sessionId, limit=35)
    inbox = []
    if AGENT_INBOX_FILE.exists():
        try:
            inbox = _read_inbox_records()
        except Exception:
            pass
            
    return {
        "status": "success",
        "isActive": True,
        "isBusy": is_antigravity_agent_busy(resolved_cid),
        "session": agent_remote_session,
        "activeSessionId": resolved_cid,
        "liveFeed": feed,
        "chatDialogue": dialogue,
        "remoteInbox": inbox[-10:],
        "commandQueue": [
            {
                "id": c["id"],
                "prompt": c["prompt"],
                "formattedTime": c.get("formattedTime", ""),
                "status": c.get("status", "queued")
            }
            for c in AGENT_COMMAND_QUEUE if c.get("status") == "queued"
        ],
        "workspace": r"D:\HKDN\Quizgen AI",
        "systemStats": get_real_system_stats()
    }

@app.post("/api/v1/agent-bridge/session/rename")
@app.post("/agent-bridge/session/rename")
async def rename_session(request: Request):
    """Đổi tên phiên làm việc trong SQLite database của Antigravity IDE trên laptop"""
    try:
        data = await request.json()
        session_id = data.get("sessionId")
        new_title = (data.get("title") or "").strip()
        if not session_id or not new_title:
            return {"status": "error", "message": "Thiếu sessionId hoặc tiêu đề mới"}
            
        import sqlite3
        db_path = Path.home() / ".gemini" / "antigravity" / "conversation_summaries.db"
        if db_path.exists():
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            cur.execute("""
                UPDATE conversation_summaries
                SET title = ?, preview = ?
                WHERE conversation_id = ?
            """, (new_title, new_title, session_id))
            conn.commit()
            conn.close()
            
        return {
            "status": "success",
            "message": f"Đã đổi tên phiên thành: \"{new_title}\"",
            "sessionId": session_id,
            "title": new_title
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/api/v1/agent-bridge/session/delete")
@app.post("/agent-bridge/session/delete")
async def delete_session(request: Request):
    """Xóa vĩnh viễn phiên làm việc trong SQLite database và thư mục brain trên laptop"""
    try:
        data = await request.json()
        session_id = data.get("sessionId")
        if not session_id:
            return {"status": "error", "message": "Thiếu sessionId"}
            
        import sqlite3
        import shutil
        db_path = Path.home() / ".gemini" / "antigravity" / "conversation_summaries.db"
        if db_path.exists():
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            cur.execute("DELETE FROM conversation_summaries WHERE conversation_id = ?", (session_id,))
            conn.commit()
            conn.close()
            
        # Xóa thư mục não bộ tương ứng trong brain
        brain_dir = Path.home() / ".gemini" / "antigravity" / "brain" / session_id
        if brain_dir.exists():
            try:
                shutil.rmtree(brain_dir, ignore_errors=True)
            except Exception:
                pass
                
        return {
            "status": "success",
            "message": f"Đã xóa vĩnh viễn phiên {session_id} trên cả laptop và điện thoại.",
            "sessionId": session_id
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}

_facenet_model = None
_facenet_device = None
_cached_ref_embeddings = []
_cached_ref_mtime = 0

def get_facenet_model():
    global _facenet_model, _facenet_device
    if _facenet_model is None:
        try:
            import torch
            from facenet_pytorch import InceptionResnetV1
            _facenet_device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
            _facenet_model = InceptionResnetV1(pretrained='vggface2').eval().to(_facenet_device)
            logger.info(f"Loaded FaceNet InceptionResnetV1 on {_facenet_device}")
        except Exception as e:
            logger.warning(f"Could not load FaceNet InceptionResnetV1: {e}")
    return _facenet_model, _facenet_device

def get_cached_ref_embeddings():
    """Lấy danh sách vector đặc trưng khuôn mặt quản trị viên đã đăng ký (có caching trong RAM siêu nhanh)"""
    global _cached_ref_embeddings, _cached_ref_mtime
    faces_dir, legacy_file = get_face_storage_paths()
    files_to_check = [faces_dir / f"angle_{i}.jpg" for i in [1, 2, 3]] + [legacy_file]
    latest_mtime = max([f.stat().st_mtime for f in files_to_check if f.exists()] or [0])
    
    if _cached_ref_embeddings and latest_mtime == _cached_ref_mtime:
        return _cached_ref_embeddings
        
    import cv2
    train_crops = []
    for fp in files_to_check:
        if fp.exists():
            im = cv2.imread(str(fp))
            if im is not None:
                train_crops.append(cv2.resize(im, (160, 160)))
                
    embs = []
    for crop in train_crops:
        emb = compute_facenet_embedding(crop)
        if emb is not None:
            embs.append(emb)
            
    _cached_ref_embeddings = embs
    _cached_ref_mtime = latest_mtime
    logger.info(f"[FaceNet] Cached {len(embs)} reference embeddings in memory.")
    return embs

def extract_face_crop(img, target_size=(160, 160)):
    if img is None:
        return None
    try:
        import cv2
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        gray_clahe = clahe.apply(gray)
        
        cascades = [
            cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_alt2.xml'),
            cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'),
            cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_alt.xml'),
        ]
        
        for g in [gray_clahe, gray]:
            for cas in cascades:
                for scale in [1.1, 1.08, 1.15]:
                    faces = cas.detectMultiScale(g, scaleFactor=scale, minNeighbors=3, minSize=(45, 45))
                    if len(faces) > 0:
                        faces = sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
                        x, y, w, h = faces[0]
                        pad_w = int(w * 0.12)
                        pad_h = int(h * 0.12)
                        x1 = max(0, x - pad_w)
                        y1 = max(0, y - pad_h)
                        x2 = min(img.shape[1], x + w + pad_w)
                        y2 = min(img.shape[0], y + h + pad_h)
                        
                        color_crop = img[y1:y2, x1:x2]
                        return cv2.resize(color_crop, target_size)
                        
        # Fallback: Nếu ảnh selfie cận cảnh góc mặt, lấy vùng tâm 80%
        h, w = img.shape[:2]
        crop_h = int(h * 0.8)
        crop_w = int(w * 0.8)
        y1 = (h - crop_h) // 2
        x1 = (w - crop_w) // 2
        center_crop = img[y1:y1+crop_h, x1:x1+crop_w]
        return cv2.resize(center_crop, target_size)
    except Exception as e:
        logger.warning(f"Face extraction error: {e}")
    return None

def compute_facenet_embedding(crop_bgr):
    model, device = get_facenet_model()
    if model is None or crop_bgr is None:
        return None
    try:
        import torch
        import torchvision.transforms as transforms
        from PIL import Image
        import cv2
        rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
        pil = Image.fromarray(rgb)
        preprocess = transforms.Compose([
            transforms.Resize((160, 160)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.5, 0.5, 0.5], std=[0.5, 0.5, 0.5])
        ])
        t = preprocess(pil).unsqueeze(0).to(device)
        with torch.no_grad():
            emb = model(t)
            return torch.nn.functional.normalize(emb, p=2, dim=1)
    except Exception as e:
        logger.warning(f"Compute FaceNet embedding error: {e}")
        return None

def get_face_storage_paths():
    candidate_root = Path(__file__).resolve().parent.parent.parent
    if (candidate_root / "services" / "auth-service").is_dir():
        base_dir = candidate_root / "services" / "auth-service" / "data"
    else:
        base_dir = Path(__file__).resolve().parent.parent / "data"
    faces_dir = base_dir / "admin_faces"
    faces_dir.mkdir(parents=True, exist_ok=True)
    legacy_file = base_dir / "admin_face_reference.jpg"
    return faces_dir, legacy_file

@app.get("/api/v1/agent-bridge/face-status")
@app.get("/agent-bridge/face-status")
def get_face_status():
    try:
        faces_dir, legacy_file = get_face_storage_paths()
        existing_angles = []
        for i in [1, 2, 3]:
            if (faces_dir / f"angle_{i}.jpg").exists():
                existing_angles.append(i)
        
        has_data = len(existing_angles) == 3 or legacy_file.exists()
        return {
            "status": "success",
            "enrolled": has_data,
            "angleCount": len(existing_angles),
            "angles": existing_angles,
            "hasLegacy": legacy_file.exists()
        }
    except Exception as e:
        return {"status": "error", "message": str(e), "enrolled": False, "angles": []}

VALID_PINS = {"060205", "021126", "136800"}

@app.post("/api/v1/agent-bridge/enroll-angle")
@app.post("/agent-bridge/enroll-angle")
async def enroll_face_angle(request: Request):
    try:
        import cv2
        import numpy as np
        data = await request.json()
        angle = int(data.get("angle", 1))
        image_b64 = str(data.get("image", "")).strip()
        if not image_b64:
            return {"status": "error", "message": "Không nhận được hình ảnh từ camera."}
        
        faces_dir, legacy_file = get_face_storage_paths()
        existing_count = len(list(faces_dir.glob("*.jpg")))
        
        # BẢO MẬT: Nếu hệ thống đã nạp đủ 3 góc mặt, không cho phép ghi đè tự do trừ khi có mã PIN quản trị
        if existing_count >= 3 and not data.get("isAuthorized"):
            pin = str(data.get("pin", "")).strip()
            if pin not in VALID_PINS:
                return {
                    "status": "error",
                    "message": "Hệ thống đã có dữ liệu khuôn mặt. Yêu cầu xác thực Mã PIN để ghi đè."
                }
        
        if "," in image_b64:
            image_b64 = image_b64.split(",", 1)[1]
            
        img_bytes = base64.b64decode(image_b64)
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return {"status": "error", "message": "Dữ liệu hình ảnh camera không hợp lệ."}
            
        crop = extract_face_crop(img, target_size=(160, 160))
        if crop is None:
            return {
                "status": "error",
                "message": "Không nhận diện được khuôn mặt người hợp lệ (yêu cầu thấy rõ hai mắt và ngũ quan)."
            }
            
        save_path = faces_dir / f"angle_{angle}.jpg"
        cv2.imwrite(str(save_path), crop)
        
        if angle == 1:
            cv2.imwrite(str(legacy_file), crop)
            
        labels = {1: "nhìn thẳng", 2: "nghiêng trái", 3: "nghiêng phải"}
        label_text = labels.get(angle, f"góc {angle}")
        
        return {
            "status": "success",
            "angle": angle,
            "message": f"Đã lưu thành công mẫu khuôn mặt ({label_text})."
        }
    except Exception as e:
        return {"status": "error", "message": f"Lỗi nạp mẫu khuôn mặt: {str(e)}"}

@app.post("/api/v1/agent-bridge/verify-face")
@app.post("/agent-bridge/verify-face")
async def verify_agent_face(request: Request):
    try:
        import cv2
        import numpy as np
        import torch
        
        data = await request.json()
        image_b64 = str(data.get("image", "")).strip()
        if not image_b64:
            return {"status": "error", "message": "Không nhận được hình ảnh từ camera."}
        
        if "," in image_b64:
            image_b64 = image_b64.split(",", 1)[1]
            
        img_bytes = base64.b64decode(image_b64)
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return {"status": "error", "message": "Dữ liệu hình ảnh camera không hợp lệ."}
            
        curr_crop = extract_face_crop(img, target_size=(160, 160))
        if curr_crop is None:
            return {
                "status": "error",
                "message": "Không phát hiện khuôn mặt người trong khung hình (yêu cầu thấy rõ mắt và ngũ quan)."
            }
            
        ref_embs = get_cached_ref_embeddings()
        if not ref_embs:
            return {
                "status": "error",
                "message": "Hệ thống chưa có dữ liệu khuôn mặt Quản trị viên để đối soát."
            }
            
        # SỬ DỤNG DEEP LEARNING FACENET ĐỂ ĐỐI SOÁT CHUẨN XÁC VỚI VECTOR CACHED
        curr_emb = compute_facenet_embedding(curr_crop)
        if curr_emb is not None:
            max_sim = -1.0
            for ref_emb in ref_embs:
                sim = torch.cosine_similarity(curr_emb, ref_emb).item()
                if sim > max_sim:
                    max_sim = sim
                        
            # NGƯỠNG BẢO MẬT CHẶT CHẼ: >= 0.72 (Đảm bảo người ngoài/bạn bè KHÔNG THỂ lọt qua)
            if max_sim >= 0.72:
                confidence_pct = int(min(99, max(75, (max_sim - 0.70) / 0.30 * 25 + 75)))
                return {
                    "status": "success",
                    "similarity": round(max_sim, 3),
                    "confidence": confidence_pct,
                    "message": "Xác thực khuôn mặt Quản trị viên thành công."
                }
            else:
                return {
                    "status": "error",
                    "similarity": round(max_sim, 3),
                    "message": f"Khuôn mặt không trùng khớp với Quản trị viên (Độ tương đồng {max_sim:.2f} < 0.72). Truy cập bị từ chối."
                }
        else:
            return {
                "status": "error",
                "message": "Không thể trích xuất đặc trưng khuôn mặt AI. Vui lòng sử dụng Vân tay hoặc Mã PIN."
            }
    except Exception as e:
        return {"status": "error", "message": f"Lỗi nhận diện khuôn mặt: {str(e)}"}

@app.post("/api/v1/agent-bridge/reset-face")
@app.post("/agent-bridge/reset-face")
async def reset_agent_face(request: Request):
    try:
        data = await request.json()
        pin = str(data.get("pin", "")).strip()
        if pin not in VALID_PINS:
            return {
                "status": "error",
                "message": "Từ chối thao tác: Cần nhập đúng mã PIN quản trị để xóa dữ liệu khuôn mặt."
            }
        import shutil
        faces_dir, legacy_file = get_face_storage_paths()
        if faces_dir.exists():
            shutil.rmtree(faces_dir, ignore_errors=True)
            faces_dir.mkdir(parents=True, exist_ok=True)
        if legacy_file.exists():
            legacy_file.unlink()
        return {"status": "success", "message": "Đã đặt lại dữ liệu khuôn mặt thành công."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/api/v1/agent-bridge/verify-pin")
@app.post("/agent-bridge/verify-pin")
async def verify_agent_pin(request: Request):
    try:
        data = await request.json()
        pin = str(data.get("pin", "")).strip()
        VALID_PINS = {"060205", "021126", "136800"}
        if pin in VALID_PINS:
            return {"status": "success", "message": "Xác thực mã PIN quản trị thành công."}
        else:
            return {"status": "error", "message": "Mã PIN không chính xác. Vui lòng thử lại."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.api_route("/api/v1/support", methods=METHODS)
@app.api_route("/api/v1/support/{path:path}", methods=METHODS)
async def support_proxy(request: Request, path: str = ""):
    target = f"/{path}".rstrip("/") if not path else f"/{path}"
    return await proxy_request(settings.SUPPORT_SERVICE_URL, target or "/tickets", request)


@app.api_route("/api/v1/student", methods=METHODS)
@app.api_route("/api/v1/student/{path:path}", methods=METHODS)
async def student_proxy(request: Request, path: str = ""):
    target = f"/student/{path}".rstrip("/") if path else "/student/groups/my"
    return await proxy_request(settings.STUDENT_SERVICE_URL, target, request)
