# -*- coding: utf-8 -*-
"""Operational diagnostics, quotas, embeddings, router, benchmark, and NSFW endpoints."""

from __future__ import annotations

import sys
import time
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..auth import _is_trusted_gateway, get_optional_user_id
from ..cache import cache
from ..database import get_db
from ..deps import _require_internal_service
from ..models import RetrievalLogDB, UsageQuotaDB, VectorIndexDB
from ..schemas import EmbedTextsRequest, NsfwScoreRequest, RouterPredictRequest

router = APIRouter()


def _main():
    pkg = __package__.rsplit(".", 1)[0]
    return sys.modules[f"{pkg}.main"]


@router.get("/benchmark/retrieval")
def benchmark_retrieval(
    query: str = "quy luật cung cầu và tính co giãn",
    chapters_count: int = Query(default=3, ge=1, le=20),
):
    store = _main().vector_store
    safe_count = max(1, min(int(chapters_count), 20))
    mock_chapters = [f"Chương {i}: Chuyên đề {i}" for i in range(1, safe_count + 1)]
    start = time.perf_counter()
    results = store.query_context(query_text=query, chapters=mock_chapters, top_k=5)
    total_ms = round((time.perf_counter() - start) * 1000, 2)
    perf = store.get_last_query_metrics()
    return {
        "status": "success",
        "query": query,
        "chaptersTested": mock_chapters,
        "totalMatches": len(results),
        "latencyMs": total_ms,
        "meetsSla200ms": total_ms < 200.0,
        "performanceBreakdown": perf,
        "slaTarget": "< 200ms",
    }


@router.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    try:
        vector_stats = _main().vector_store.get_collection_stats()
        latest_logs = db.query(RetrievalLogDB).order_by(RetrievalLogDB.created_at.desc()).limit(10).all()
        return {
            **vector_stats,
            "recentQueries": [
                {
                    "id": row.id,
                    "userId": row.user_id,
                    "documentId": row.document_id,
                    "topK": row.top_k,
                    "matchedChunksCount": row.matched_chunks_count,
                    "topRelevanceScore": float(row.top_relevance_score) if row.top_relevance_score is not None else None,
                    "latencyMs": row.latency_ms,
                    "createdAt": row.created_at.strftime("%d/%m/%Y, %H:%M:%S") if row.created_at else None,
                }
                for row in latest_logs
            ],
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Lỗi khi lấy thống kê vector store: {str(e)}",
        )


def _quota_status_and_warning(pct_used: float):
    status_label = "critical" if pct_used >= 100.0 else ("warning" if pct_used >= 80.0 else "optimal")
    warning_msg = None
    if pct_used >= 100.0:
        warning_msg = "Nguy cấp: Tài khoản đã vượt quá 100% hạn ngạch token RAG. Cần mở rộng gói tài nguyên."
    elif pct_used >= 80.0:
        warning_msg = "Cảnh báo: Tài khoản đã sử dụng trên 80% hạn ngạch token RAG. Vui lòng theo dõi dung lượng lưu trữ."
    return status_label, warning_msg


@router.get("/quotas")
def get_user_quota(
    user_id: Optional[str] = Depends(get_optional_user_id),
    user_ids: Optional[str] = Query(None, description="Danh sách user_id nội bộ phân tách bởi dấu phẩy"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    db: Session = Depends(get_db),
):
    is_internal_caller = _is_trusted_gateway(x_internal_gateway_secret) and (
        not x_forwarded_host or (x_user_role or "").strip().lower() in ("admin", "super_admin")
    )
    if user_ids and is_internal_caller:
        clean_ids = list(dict.fromkeys(x.strip() for x in user_ids.split(",") if x and x.strip()))[:20]
        if clean_ids:
            quotas = db.query(UsageQuotaDB).filter(UsageQuotaDB.user_id.in_(clean_ids)).all()
            used_tokens = sum(int(q.used_tokens or 0) for q in quotas)
            max_tokens = max((int(q.max_tokens or 0) for q in quotas), default=1000000) or 1000000
            total_chunks = sum(int(q.total_embeddings_count or 0) for q in quotas)
            if total_chunks == 0 and not quotas:
                user_indexes = db.query(VectorIndexDB).filter(VectorIndexDB.user_id.in_(clean_ids)).all()
                total_chunks = sum(int(idx.total_vectors or 0) for idx in user_indexes)
            pct_used = round((used_tokens / max_tokens) * 100, 1) if max_tokens > 0 else 0.0
            status_label, warning_msg = _quota_status_and_warning(pct_used)
            return {
                "userId": clean_ids[0],
                "userIds": clean_ids,
                "maxTokens": max_tokens,
                "usedTokens": used_tokens,
                "totalChunks": total_chunks,
                "remainingTokens": max(0, max_tokens - used_tokens),
                "percentageUsed": pct_used,
                "quotaStatus": status_label,
                "warningMessage": warning_msg,
                "isOverQuota": pct_used >= 100.0,
            }

    target_user = user_id or "lec-001"
    quota = db.query(UsageQuotaDB).filter(UsageQuotaDB.user_id == target_user).first()
    if not quota:
        user_indexes = db.query(VectorIndexDB).filter(VectorIndexDB.user_id == target_user).all()
        actual_chunks = sum(idx.total_vectors for idx in user_indexes)
        return {
            "userId": target_user,
            "userIds": [target_user],
            "maxTokens": 1000000,
            "usedTokens": 0,
            "totalChunks": actual_chunks,
            "remainingTokens": 1000000,
            "percentageUsed": 0.0,
            "quotaStatus": "optimal",
            "warningMessage": None,
            "isOverQuota": False,
        }

    pct_used = round((quota.used_tokens / quota.max_tokens) * 100, 1) if quota.max_tokens > 0 else 0.0
    status_label, warning_msg = _quota_status_and_warning(pct_used)
    return {
        "userId": quota.user_id,
        "userIds": [quota.user_id],
        "maxTokens": quota.max_tokens,
        "usedTokens": quota.used_tokens,
        "totalChunks": quota.total_embeddings_count,
        "remainingTokens": max(0, quota.max_tokens - quota.used_tokens),
        "percentageUsed": pct_used,
        "quotaStatus": status_label,
        "warningMessage": warning_msg,
        "isOverQuota": pct_used >= 100.0,
    }


@router.get("/operational/diagnostics")
def get_operational_diagnostics():
    m = _main()
    stats = m.vector_store.get_collection_stats()
    metrics = m.vector_store.get_last_global_query_metrics()
    return {
        "service": "rag-service",
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        "vectorStore": {
            "collectionName": m.COLLECTION_NAME,
            "persistDir": m.PERSIST_DIR,
            "totalChunks": stats.get("total_chunks", 0),
            "totalDocuments": stats.get("total_documents", 0),
            "topChaptersCount": len(stats.get("top_chapters", [])),
        },
        "embeddingEngine": {
            "modelName": m.vector_store.embedding_model_name,
            "persistentSessionActive": m.vector_store._embedding_model is not None,
            "queryCacheSize": len(m.vector_store._query_cache),
            "maxCacheSize": m.vector_store._max_cache_size,
            "hybridSearchActive": True,
        },
        "recentPerformance": metrics,
        "systemKnowledge": m.system_knowledge_store.get_stats(),
        "redisCache": {
            "connected": cache.is_connected,
            "mode": "redis" if cache.is_connected else "in-memory-fallback",
        },
    }


@router.post("/embed", dependencies=[Depends(_require_internal_service)])
def embed_texts_endpoint(req: EmbedTextsRequest):
    store = _main().vector_store
    start_t = time.perf_counter()
    clean_texts = [str(t or "").strip() for t in req.texts if str(t or "").strip()]
    if not clean_texts:
        raise HTTPException(status_code=400, detail="texts không được để trống")
    if req.mode == "query" and len(clean_texts) == 1:
        embeddings = store.embed_query(clean_texts[0])
    else:
        embeddings = store.embed_texts(clean_texts, mode=req.mode)
    latency_ms = round((time.perf_counter() - start_t) * 1000, 2)
    return {
        "status": "success",
        "model": store.embedding_model_name,
        "dimension": len(embeddings[0]) if embeddings else 384,
        "count": len(embeddings),
        "latencyMs": latency_ms,
        "embeddings": embeddings,
    }


@router.get("/router/stats", dependencies=[Depends(_require_internal_service)])
def get_router_stats():
    return {"status": "success", **_main().quanta_router_engine.get_stats()}


@router.post("/router/predict", dependencies=[Depends(_require_internal_service)])
def predict_quanta_router(req: RouterPredictRequest):
    scr = req.current_screen if req.current_screen is not None else (req.currentScreen or "dashboard")
    has_att = bool(req.has_attachments if req.has_attachments is not None else req.hasAttachments)
    return _main().quanta_router_engine.predict_route(
        query=req.query,
        current_screen=scr,
        history=req.history,
        has_attachments=has_att,
    )


@router.post("/nsfw-score", dependencies=[Depends(_require_internal_service)])
def score_nsfw_images(req: NsfwScoreRequest):
    start_t = time.perf_counter()
    items = [it.model_dump() for it in req.images]
    res = _main().nsfw_scorer.score_batch(items)
    res["latencyMs"] = round((time.perf_counter() - start_t) * 1000, 2)
    return res
