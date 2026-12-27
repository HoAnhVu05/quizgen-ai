# -*- coding: utf-8 -*-
"""SSE streaming and downstream microservice HTTP proxy routes."""

from __future__ import annotations

import sys

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse

from ..config import settings

router = APIRouter()
tail_router = APIRouter()
METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


async def proxy_sse_request(service_url: str, path: str, request: Request, timeout: float = 300.0, is_sse: bool = True) -> Response:
    url = httpx.URL(path=path, query=request.url.query.encode("utf-8"))
    body = await request.body()
    headers = {
        k: v for k, v in request.headers.items()
        if k.lower() not in _main()._REQ_main()._HOP_BY_HOP_HEADERS
    }
    fwd_host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    fwd_proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    if fwd_host:
        headers["x-forwarded-host"] = fwd_host
    if fwd_proto:
        headers["x-forwarded-proto"] = fwd_proto
    headers.pop("host", None)
    await _main().verify_and_inject_jwt_async(request, headers)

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
            if k.lower() not in _main()._HOP_BY_HOP_HEADERS
        }
        media_type = res.headers.get("content-type")

    return StreamingResponse(
        stream_gen(),
        status_code=res.status_code,
        media_type=media_type,
        headers=resp_headers,
    )


@router.api_route("/api/v1/ai", methods=METHODS)
@router.api_route("/api/v1/ai/{path:path}", methods=METHODS)
async def ai_proxy(request: Request, path: str = ""):
    target = f"/{path}".rstrip("/") if not path else f"/{path}"
    if target.endswith("/chat/stream"):
        return await proxy_sse_request(settings.AI_SERVICE_URL, target, request)
    return await _main().proxy_request(settings.AI_SERVICE_URL, target or "/", request, timeout=300.0)

@router.api_route("/api/v1/exams", methods=METHODS)
@router.api_route("/api/v1/exams/{path:path}", methods=METHODS)
async def exam_proxy(request: Request, path: str = ""):
    target = f"/exams/{path}".rstrip("/") if path else "/exams"
    return await _main().proxy_request(settings.EXAM_SERVICE_URL, target, request, timeout=300.0)

@router.api_route("/api/v1/questions", methods=METHODS)
@router.api_route("/api/v1/questions/{path:path}", methods=METHODS)
async def questions_proxy(request: Request, path: str = ""):
    target = f"/questions/{path}".rstrip("/") if not path else f"/questions/{path}"
    return await _main().proxy_request(settings.EXAM_SERVICE_URL, target or "/questions", request)

@router.api_route("/api/v1/analytics", methods=METHODS)
@router.api_route("/api/v1/analytics/{path:path}", methods=METHODS)
async def analytics_proxy(request: Request, path: str = ""):
    target = f"/analytics/{path}".rstrip("/") if not path else f"/analytics/{path}"
    return await _main().proxy_request(settings.EXAM_SERVICE_URL, target or "/analytics/dashboard", request)

@router.api_route("/api/v1/subjects", methods=METHODS)
@router.api_route("/api/v1/subjects/{path:path}", methods=METHODS)
async def subjects_proxy(request: Request, path: str = ""):
    target = f"/subjects/{path}".rstrip("/") if not path else f"/subjects/{path}"
    return await _main().proxy_request(settings.EXAM_SERVICE_URL, target or "/subjects", request)

@router.api_route("/api/v1/activities", methods=METHODS)
@router.api_route("/api/v1/activities/{path:path}", methods=METHODS)
async def activities_proxy(request: Request, path: str = ""):
    target = f"/activities/{path}".rstrip("/") if not path else f"/activities/{path}"
    return await _main().proxy_request(settings.EXAM_SERVICE_URL, target or "/activities", request)

@router.api_route("/api/v1/audit-logs", methods=METHODS)
@router.api_route("/api/v1/audit-logs/{path:path}", methods=METHODS)
async def audit_logs_proxy(request: Request, path: str = ""):
    target = f"/audit-logs/{path}".rstrip("/") if not path else f"/audit-logs/{path}"
    return await _main().proxy_request(settings.EXAM_SERVICE_URL, target or "/audit-logs", request)

@router.api_route("/api/v1/admin", methods=METHODS)
@router.api_route("/api/v1/admin/{path:path}", methods=METHODS)
async def admin_proxy(request: Request, path: str = ""):
    target = f"/{path}" if path else "/overview"
    return await _main().proxy_request(settings.ADMIN_SERVICE_URL, target, request)

@router.api_route("/api/v1/payment", methods=METHODS)
@router.api_route("/api/v1/payment/{path:path}", methods=METHODS)
async def payment_proxy(request: Request, path: str = ""):
    target = f"/{path}" if path else "/plans"
    return await _main().proxy_request(settings.PAYMENT_SERVICE_URL, target, request)

@router.api_route("/api/v1/dashboard", methods=METHODS)
@router.api_route("/api/v1/dashboard/{path:path}", methods=METHODS)
async def dashboard_proxy(request: Request, path: str = ""):
    target = f"/dashboard/{path}".rstrip("/") if not path else f"/dashboard/{path}"
    return await _main().proxy_request(settings.DOCUMENT_SERVICE_URL, target or "/dashboard/summary", request)

@router.api_route("/api/v1/theme", methods=METHODS)
@router.api_route("/api/v1/theme/{path:path}", methods=METHODS)
async def theme_proxy(request: Request, path: str = ""):
    target = f"/theme/{path}" if path else "/theme/current"
    return await _main().proxy_request(settings.ADMIN_SERVICE_URL, target, request)



@tail_router.api_route("/api/v1/support", methods=METHODS)
@tail_router.api_route("/api/v1/support/{path:path}", methods=METHODS)
async def support_proxy(request: Request, path: str = ""):
    target = f"/{path}".rstrip("/") if not path else f"/{path}"
    return await _main().proxy_request(settings.SUPPORT_SERVICE_URL, target or "/tickets", request)


@tail_router.api_route("/api/v1/student", methods=METHODS)
@tail_router.api_route("/api/v1/student/{path:path}", methods=METHODS)
async def student_proxy(request: Request, path: str = ""):
    target = f"/student/{path}".rstrip("/") if path else "/student/groups/my"
    return await _main().proxy_request(settings.STUDENT_SERVICE_URL, target, request)
