# -*- coding: utf-8 -*-
"""Quanta Observatory admin monitoring, trace/episode export, gate, and engine-info routes."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..auth import require_admin_actor
from ..database import get_db
from ..quanta_observatory import (
    backfill_traces_from_history,
    freeze_trace_to_gate,
    get_evolution_history,
    get_observatory_overview,
    get_release_gate_report,
    list_observatory_traces,
    resolve_trace,
    upsert_evolution_release,
)
from ..quanta_observatory_episodes import (
    build_traces_export_payload,
    export_observatory_episodes_jsonl,
    list_observatory_episodes,
    set_episode_status,
    sync_jsonl_episodes_to_db,
)

logger = logging.getLogger("ai-service")
router = APIRouter()


@router.get("/observatory/overview")
@router.get("/ai/observatory/overview")
def observatory_overview_endpoint(
    days: int = Query(default=14, ge=1, le=90),
    include_backfill: bool = Query(default=False),
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    return {"status": "success", **get_observatory_overview(db, days=days, include_backfill=include_backfill)}


@router.get("/observatory/traces")
@router.get("/ai/observatory/traces")
def observatory_traces_endpoint(
    verdict: Optional[str] = Query(default=None),
    domain: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    user_email: Optional[str] = Query(default=None),
    days: Optional[int] = Query(default=None, ge=1, le=365),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    feedback: Optional[str] = Query(default=None),
    fail_category: Optional[str] = Query(default=None),
    incident_only: Optional[bool] = Query(default=None),
    limit: int = Query(default=40, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    return {
        "status": "success",
        **list_observatory_traces(
            db,
            verdict=verdict,
            domain=domain,
            status=status_filter,
            search=search,
            user_email=user_email,
            days=days,
            date_from=date_from,
            date_to=date_to,
            feedback=feedback,
            fail_category=fail_category,
            incident_only=incident_only,
            limit=limit,
            offset=offset,
        ),
    }


@router.get("/observatory/traces/export")
@router.get("/ai/observatory/traces/export")
def observatory_traces_export_endpoint(
    format: str = Query(default="jsonl"),
    verdict: Optional[str] = Query(default=None),
    domain: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    search: Optional[str] = Query(default=None),
    user_email: Optional[str] = Query(default=None),
    days: Optional[int] = Query(default=None, ge=1, le=365),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
    feedback: Optional[str] = Query(default=None),
    fail_category: Optional[str] = Query(default=None),
    incident_only: Optional[bool] = Query(default=None),
    limit: int = Query(default=1000, ge=1, le=1000),
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    trace_res = list_observatory_traces(
        db,
        verdict=verdict,
        domain=domain,
        status=status_filter,
        search=search,
        user_email=user_email,
        days=days,
        date_from=date_from,
        date_to=date_to,
        feedback=feedback,
        fail_category=fail_category,
        incident_only=incident_only,
        limit=limit,
        offset=0,
        max_limit=1000,
    )
    body, media_type, ext = build_traces_export_payload(
        trace_res,
        fmt=format,
        filters={
            "verdict": verdict,
            "domain": domain,
            "status": status_filter,
            "search": search,
            "user_email": user_email,
            "days": days,
            "date_from": date_from,
            "date_to": date_to,
            "feedback": feedback,
            "fail_category": fail_category,
            "incident_only": incident_only,
        },
    )
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return Response(
        content=body,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="quanta_traces_{stamp}.{ext}"'},
    )


@router.get("/observatory/episodes")
@router.get("/ai/observatory/episodes")
def observatory_episodes_endpoint(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    domain: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=40, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    return {
        "status": "success",
        **list_observatory_episodes(db, status=status_filter, domain=domain, search=search, limit=limit, offset=offset),
    }


@router.get("/observatory/episodes/export")
@router.get("/ai/observatory/episodes/export")
def observatory_episodes_export_endpoint(
    status_filter: Optional[str] = Query(default="ACTIVE", alias="status"),
    domain: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    body = export_observatory_episodes_jsonl(db, status=status_filter, domain=domain, search=search)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return Response(
        content=body,
        media_type="application/x-ndjson; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="quanta_episodes_{stamp}.jsonl"'},
    )


@router.post("/observatory/episodes/{episode_id}/revoke")
@router.post("/ai/observatory/episodes/{episode_id}/revoke")
def observatory_episode_revoke_endpoint(
    episode_id: str,
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    try:
        return {"status": "success", "episode": set_episode_status(db, episode_id, "REVOKED")}
    except KeyError as ke:
        raise HTTPException(status_code=404, detail=str(ke))


@router.post("/observatory/episodes/{episode_id}/restore")
@router.post("/ai/observatory/episodes/{episode_id}/restore")
def observatory_episode_restore_endpoint(
    episode_id: str,
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    try:
        return {"status": "success", "episode": set_episode_status(db, episode_id, "ACTIVE")}
    except KeyError as ke:
        raise HTTPException(status_code=404, detail=str(ke))


@router.post("/observatory/traces/{trace_id}/freeze")
@router.post("/ai/observatory/traces/{trace_id}/freeze")
def observatory_freeze_trace_endpoint(
    trace_id: str,
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    try:
        return {"status": "success", **freeze_trace_to_gate(db, trace_id)}
    except KeyError as ke:
        raise HTTPException(status_code=404, detail=str(ke))


@router.post("/observatory/traces/{trace_id}/resolve")
@router.post("/ai/observatory/traces/{trace_id}/resolve")
def observatory_resolve_trace_endpoint(
    trace_id: str,
    req: Optional[Dict[str, Any]] = None,
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    body = req or {}
    try:
        updated = resolve_trace(
            db,
            trace_id=trace_id,
            resolution_status=str(body.get("resolutionStatus") or "FIXED"),
            fixed_version=str(body.get("fixedVersion") or ""),
        )
        return {"status": "success", "trace": updated}
    except KeyError as ke:
        raise HTTPException(status_code=404, detail=str(ke))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.get("/observatory/gate")
@router.get("/ai/observatory/gate")
def observatory_gate_endpoint(
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    return {"status": "success", "gate": get_release_gate_report(db)}


@router.get("/observatory/evolution")
@router.get("/ai/observatory/evolution")
def observatory_evolution_list_endpoint(
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    return {"status": "success", "releases": get_evolution_history(db)}


@router.post("/observatory/evolution")
@router.post("/ai/observatory/evolution")
def observatory_evolution_upsert_endpoint(
    req: Dict[str, Any],
    _admin_id: str = Depends(require_admin_actor),
    db: Session = Depends(get_db),
):
    try:
        rel = upsert_evolution_release(db, req)
        return {"status": "success", "release": rel}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@router.get("/quanta/engine-info")
@router.get("/ai/quanta/engine-info")
def quanta_engine_info_endpoint():
    """Trả về thông tin Quanta v3.0 Engine và danh sách công cụ khả dụng."""
    from ..quanta_v3 import QUANTA_VERSION, V3_TOOLS

    return {
        "engine": "v3",
        "version": QUANTA_VERSION,
        "composableToolsCount": len(V3_TOOLS),
        "flowTemplates": [],
    }
