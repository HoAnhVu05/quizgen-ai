# -*- coding: utf-8 -*-
"""QuizGen AI - API Gateway entrypoint (modularized)."""

import asyncio
import json
import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import ClientDisconnect

from .config import settings
from .huddle_state import (
    HUDDLE_PEER_STALE_SECONDS,
    HUDDLE_RING_TTL_SECONDS,
    _build_active_huddle_rooms_map,
    _canonical_huddle_room_id,
    _extract_huddle_targets,
    _mint_livekit_token,
    _prune_stale_huddle_state,
    _sanitize_huddle_id,
    huddle_room_meta,
    huddle_rooms,
)
from .jwt_ratelimit import (
    _ALLOWED_ORIGINS,
    _check_gateway_rate_limit,
    _decode_jwt_payload,
    _extract_client_ip,
    _extract_rate_limit_identity,
    _get_gateway_redis,
    _inject_jwt_claims,
    _is_session_revoked_sync,
    _prepare_jwt_headers_sync,
    _require_gw_jwt_user,
    verify_and_inject_jwt,
    verify_and_inject_jwt_async,
)
from .realtime_hub import (
    _EVENT_CLIENTS,
    _dispatch_realtime_event,
    _schedule_realtime_event,
    shutdown_realtime_hub,
    startup_realtime_hub,
)

logger = logging.getLogger("api-gateway")

for _cand in (Path(__file__).resolve().parent.parent, Path(__file__).resolve().parent.parent.parent):
    if (_cand / "shared").is_dir() and str(_cand) not in sys.path:
        sys.path.insert(0, str(_cand))
        break
from shared.sentry_init import init_sentry  # noqa: E402

init_sentry(
    "api-gateway",
    environment=settings.ENVIRONMENT,
    release=os.getenv("SENTRY_RELEASE") or os.getenv("IMAGE_TAG") or None,
)

app = FastAPI(
    title="QuizGen AI - API Gateway",
    version="1.0.0",
    description="Reverse proxy and central routing for QuizGen AI microservices ecosystem",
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
    expose_headers=["Content-Disposition"],
    max_age=3600,
)

_shared_proxy_client: Optional[httpx.AsyncClient] = None


def get_shared_proxy_client() -> httpx.AsyncClient:
    global _shared_proxy_client
    if _shared_proxy_client is None or _shared_proxy_client.is_closed:
        _shared_proxy_client = httpx.AsyncClient(
            limits=httpx.Limits(max_connections=200, max_keepalive_connections=50, keepalive_expiry=15.0),
            timeout=httpx.Timeout(360.0, connect=10.0),
            follow_redirects=True,
        )
    return _shared_proxy_client


async def shutdown_shared_proxy_client():
    global _shared_proxy_client
    await shutdown_realtime_hub()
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
    "/upload/r2/complete",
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


from .routers import (  # noqa: E402
    agent_bridge as agent_bridge_router,
    agent_face as agent_face_router,
    huddle_calls as huddle_calls_router,
    huddle_session as huddle_session_router,
    presence as presence_router,
    proxy_routes as proxy_routes_router,
    ws_realtime as ws_realtime_router,
)

# Register routers in exact original route order
proxy_sse_request = proxy_routes_router.proxy_sse_request
app.include_router(presence_router.router)
app.include_router(proxy_routes_router.router)
app.include_router(huddle_calls_router.router)
app.include_router(huddle_session_router.router)
app.include_router(ws_realtime_router.router)
app.include_router(agent_bridge_router.router)
app.include_router(agent_face_router.router)
app.include_router(proxy_routes_router.tail_router)

# Backward-compatible re-exports
_presence_store = presence_router._presence_store
internal_realtime_emit = presence_router.internal_realtime_emit
get_active_huddle_rooms = huddle_calls_router.get_active_huddle_rooms
_handle_huddle_dismiss_payload = huddle_calls_router._handle_huddle_dismiss_payload
huddle_signaling = ws_realtime_router.huddle_signaling
