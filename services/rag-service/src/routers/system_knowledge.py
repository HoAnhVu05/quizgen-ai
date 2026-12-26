# -*- coding: utf-8 -*-
"""System knowledge collection endpoints for rag-service."""

from __future__ import annotations

import sys
import time
from typing import Optional

from fastapi import APIRouter, Depends

from ..deps import _require_internal_service
from ..schemas import QuerySystemKnowledgeRequest, SyncSystemKnowledgeRequest

router = APIRouter()


def _main():
    pkg = __package__.rsplit(".", 1)[0]
    return sys.modules[f"{pkg}.main"]


@router.get("/system-knowledge/stats")
def get_system_knowledge_stats():
    """Thống kê collection tri thức toàn hệ thống (`system_knowledge_chunks`)."""
    return {"status": "success", **_main().system_knowledge_store.get_stats()}


@router.post("/system-knowledge/sync", dependencies=[Depends(_require_internal_service)])
def sync_system_knowledge(req: Optional[SyncSystemKnowledgeRequest] = None):
    """Đồng bộ lại toàn bộ Zone Passports + `docs/` vào collection `system_knowledge_chunks`."""
    force = req.force if req is not None else True
    return _main().system_knowledge_store.sync_from_sources(force=force)


@router.post("/system-knowledge/query")
def query_system_knowledge(req: QuerySystemKnowledgeRequest):
    """Truy vấn tri thức toàn hệ thống (Closed-World Zone Passports + Product/SOP Docs)."""
    store = _main().system_knowledge_store
    start_t = time.perf_counter()
    k = min(30, max(1, req.topK or req.top_k or 5))
    contexts = store.query_knowledge(
        query_text=req.query,
        top_k=k,
        screen=req.screen,
        doc_type=req.doc_type,
    )
    latency_ms = round((time.perf_counter() - start_t) * 1000, 2)
    return {
        "status": "success",
        "query": req.query,
        "collection": store.collection_name,
        "totalRetrieved": len(contexts),
        "total_retrieved": len(contexts),
        "latencyMs": latency_ms,
        "contexts": contexts,
    }
