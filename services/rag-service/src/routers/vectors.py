# -*- coding: utf-8 -*-
"""Vector indexing, hybrid query, chunk lookup, deletion, and prune endpoints."""

from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import text as _sa_text
from sqlalchemy.orm import Session

from ..auth import get_optional_user_id, get_optional_user_info
from ..cache import cache
from ..database import get_db
from ..deps import (
    _BLOCKED_DOC_STATUSES,
    _get_primary_vector_index,
    _require_internal_service,
    _resolve_document_service_url,
)
from ..models import RetrievalLogDB, UsageQuotaDB, VectorIndexDB
from ..schemas import IndexChunksRequest, PruneExceptRequest, QueryContextRequest

router = APIRouter()


def _main():
    pkg = __package__.rsplit(".", 1)[0]
    return sys.modules[f"{pkg}.main"]


def _verify_document_chunk_access(
    document_id: str,
    request: Request,
    user_info: Optional[Dict[str, Any]],
    db: Session,
) -> None:
    """Xác thực quyền đọc & trạng thái kiểm duyệt (chặn bypass tài liệu cách ly/riêng tư)."""
    is_dev = os.getenv("ENVIRONMENT", "development").lower() in ("development", "dev", "local")
    actor_id = str((user_info or {}).get("user_id") or (user_info or {}).get("id") or "").strip() or None
    actor_role = str((user_info or {}).get("role") or "").strip().lower()
    is_staff = actor_role in ("admin", "head_of_department", "staff")

    if not is_dev and not actor_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Yêu cầu xác thực để truy xuất đoạn trích tài liệu.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    fwd_headers: Dict[str, str] = {}
    for hdr in ("authorization", "x-user-id", "x-user-role", "x-user-email", "x-internal-gateway-secret"):
        val = request.headers.get(hdr)
        if val:
            fwd_headers[hdr] = val

    doc_svc_url = _resolve_document_service_url()
    try:
        with httpx.Client(timeout=2.5) as client:
            res = client.get(f"{doc_svc_url}/documents/{document_id}", headers=fwd_headers)
        if res.status_code == 403:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Bạn không có quyền truy cập giáo trình riêng tư của giảng viên khác.",
            )
        if res.status_code == 404:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Không tìm thấy tài liệu có mã {document_id}.",
            )
        if res.status_code == 200:
            doc_meta = res.json() or {}
            doc_status = str(doc_meta.get("status") or "").strip().lower()
            if doc_status in _BLOCKED_DOC_STATUSES:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Tài liệu chưa qua kiểm duyệt hoặc chưa hoàn tất xác nhận OCR.",
                )
            is_shared = bool(doc_meta.get("isShared") or doc_meta.get("is_shared")) or (
                str(doc_meta.get("sharingScope") or doc_meta.get("sharing_scope") or "private").strip().lower() != "private"
            )
            doc_owner = str(doc_meta.get("userId") or doc_meta.get("user_id") or "").strip()
            if not is_shared and not is_staff and doc_owner and actor_id and actor_id != doc_owner:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Bạn không có quyền truy cập giáo trình riêng tư của giảng viên khác.",
                )
            return
    except HTTPException:
        raise
    except httpx.RequestError:
        pass

    index_row = _get_primary_vector_index(db, document_id, deduplicate=False)
    if index_row:
        idx_status = str(index_row.status or "").strip().lower()
        if idx_status in _BLOCKED_DOC_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tài liệu chưa qua kiểm duyệt hoặc chưa hoàn tất xác nhận OCR.",
            )
        if index_row.user_id and not is_staff:
            if not actor_id or actor_id != index_row.user_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Bạn không có quyền truy cập đoạn trích của tài liệu này.",
                )
    elif not is_dev:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Không thể xác minh quyền truy cập tài liệu.",
        )


def _build_query_cache_target(req: QueryContextRequest, top_k: int) -> str:
    chapters_key = ",".join(sorted(c.strip() for c in (req.chapters or []) if c and c.strip()))
    chapter_key = (req.chapter or "").strip()
    return (
        f"q={req.query.strip().lower()}|k={top_k}|ch={chapter_key}|chs={chapters_key}"
        f"|mmr={int(req.should_use_mmr())}|lam={req.get_lambda_param():.3f}|exp={int(req.should_expand_context())}"
    )


def _build_citation_cards(contexts: List[Dict[str, Any]], doc_id: Optional[str]) -> List[Dict[str, Any]]:
    return [
        {
            "chunkId": c.get("chunkId"),
            "documentId": c.get("documentId", doc_id or ""),
            "documentName": c.get("documentName", "Giáo trình"),
            "chapter": c.get("chapter", ""),
            "pageNumber": c.get("pageNumber", 1),
            "relevanceScore": c.get("relevanceScore", 0.0),
            "denseScore": c.get("denseScore", 0.0),
            "lexicalScore": c.get("lexicalScore", 0.0),
            "citationRef": c.get("citationRef") or f"Trang {c.get('pageNumber', 1)} ({c.get('chapter', '')})",
            "highlightExcerpt": c.get("highlightExcerpt") or (c.get("textSnippet", "")[:280] + ("..." if len(c.get("textSnippet", "")) > 280 else "")),
        }
        for c in contexts
    ]


@router.post("/index-chunks", status_code=status.HTTP_200_OK, dependencies=[Depends(_require_internal_service)])
def index_chunks(
    req: IndexChunksRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
    db: Session = Depends(get_db),
):
    m = _main()
    try:
        doc_id = req.get_document_id()
        if not req.chunks:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Danh sách đoạn trích (chunks) gửi lên rỗng. Không có dữ liệu để lập chỉ mục vector.",
            )
        valid_chunks = [c for c in req.chunks if (c.get("text") or c.get("text_snippet") or "").strip()]
        if not valid_chunks:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Tất cả các đoạn trích trong danh sách đều không có nội dung văn bản hợp lệ.",
            )
        silent_mode = req.is_silent()
        if not silent_mode:
            cache.set_upload_progress(doc_id, progress=70, status="embedding", stage="queued_for_rag")
        acquired = m.indexing_semaphore.acquire(timeout=900.0)
        if not acquired:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Hệ thống AI đang quá tải lượt tính toán vector, vui lòng thử lại sau ít phút.",
            )
        try:
            if not silent_mode:
                cache.set_upload_progress(doc_id, progress=80, status="embedding", stage="indexing_vectors")
            indexed_count = m.vector_store.add_chunks(
                document_id=doc_id,
                chunks=valid_chunks,
                replace_existing=req.should_replace(),
                silent_reindex=silent_mode,
                chunk_offset=req.get_chunk_offset(),
            )
        finally:
            m.indexing_semaphore.release()

        vector_count = m.vector_store.count_by_document_id(doc_id)
        safe_user_id: Optional[str] = None
        if user_id:
            try:
                with db.begin_nested():
                    if db.execute(_sa_text("SELECT 1 FROM auth.users WHERE id = :uid"), {"uid": user_id}).first():
                        safe_user_id = user_id
            except Exception:
                safe_user_id = None

        index_row = _get_primary_vector_index(db, doc_id, deduplicate=True)
        prev_vectors = int(index_row.total_vectors or 0) if index_row else 0
        prev_user_id = index_row.user_id if index_row else None
        now_dt = datetime.now(timezone.utc).replace(tzinfo=None)
        if not index_row:
            index_row = VectorIndexDB(
                id=f"idx-{uuid4().hex[:12]}",
                document_id=doc_id,
                user_id=safe_user_id,
                collection_name=m.COLLECTION_NAME,
                total_vectors=vector_count,
                embedding_model=m.vector_store.embedding_model_name,
                dimension=384,
                distance_metric="cosine",
                status="ready",
                indexed_at=now_dt,
            )
            db.add(index_row)
        else:
            index_row.total_vectors = vector_count
            index_row.embedding_model = m.vector_store.embedding_model_name
            if safe_user_id:
                index_row.user_id = safe_user_id
            index_row.status = "ready"
            index_row.indexed_at = now_dt

        estimated_tokens = sum(max(1, len((c.get("text") or c.get("text_snippet") or "").strip()) // 4) for c in valid_chunks)
        delta_vectors = vector_count - prev_vectors
        if silent_mode:
            tokens_delta = 0
        elif req.should_replace() or prev_vectors > 0:
            tokens_delta = int(estimated_tokens * min(1.0, delta_vectors / max(1, indexed_count))) if delta_vectors > 0 else 0
        else:
            tokens_delta = estimated_tokens

        effective_user = safe_user_id or prev_user_id
        if effective_user:
            quota = db.query(UsageQuotaDB).filter(UsageQuotaDB.user_id == effective_user).first()
            if not quota:
                db.add(UsageQuotaDB(
                    id=f"quota-{uuid4().hex[:12]}",
                    user_id=effective_user,
                    max_tokens=1000000,
                    used_tokens=max(0, tokens_delta),
                    total_embeddings_count=max(0, vector_count),
                    updated_at=now_dt,
                ))
            else:
                quota.used_tokens = max(0, int(quota.used_tokens or 0) + tokens_delta)
                quota.total_embeddings_count = max(0, int(quota.total_embeddings_count or 0) + delta_vectors)
                quota.updated_at = now_dt
        db.commit()
        return {
            "message": f"Đã lập chỉ mục thành công {indexed_count} đoạn trích cho tài liệu {doc_id}",
            "status": "success",
            "documentId": doc_id,
            "document_id": doc_id,
            "userId": user_id,
            "indexedChunks": indexed_count,
            "indexed_chunks": indexed_count,
            "totalVectors": vector_count,
            "total_vectors": vector_count,
            "indexedTokens": estimated_tokens,
        }
    except HTTPException:
        raise
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi khi index vectors vào ChromaDB: {str(e)}")


@router.post("/query-context")
def query_context(
    req: QueryContextRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
    db: Session = Depends(get_db),
):
    m = _main()
    start_time = time.perf_counter()
    top_k = max(1, min(req.get_top_k(), m.MAX_TOP_K))
    doc_id = req.get_document_id()
    if user_id:
        is_allowed, _remaining = cache.check_rate_limit(user_id=user_id, limit=60)
        if not is_allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Vượt quá giới hạn tần suất truy vấn RAG (Rate limit exceeded). Vui lòng thử lại sau.",
            )
    cache_target = _build_query_cache_target(req, top_k)
    if doc_id:
        cached_response = cache.get_cached_rag_response(doc_id, cache_target)
        if cached_response and isinstance(cached_response.get("contexts"), list):
            return {**cached_response, "latencyMs": 1, "latency_ms": 1.0, "meetsSla200ms": True, "cached": True, "userId": user_id}
    try:
        contexts = m.vector_store.query_context(
            query_text=req.query,
            document_id=doc_id,
            document_ids=req.get_document_ids(),
            chapter=req.chapter,
            chapters=req.chapters,
            top_k=top_k,
            use_mmr=req.should_use_mmr(),
            lambda_param=req.get_lambda_param(),
            expand_context=req.should_expand_context(),
        )
        perf_metrics = m.vector_store.get_last_query_metrics()
        exact_latency_ms = perf_metrics.get("totalLatencyMs", round((time.perf_counter() - start_time) * 1000, 2))
        latency_ms = int(exact_latency_ms)
        top_score = contexts[0].get("relevanceScore") if contexts else None
        try:
            db.add(RetrievalLogDB(
                id=f"rlog-{uuid4().hex[:12]}",
                user_id=user_id,
                query_text=req.query,
                document_id=doc_id,
                top_k=top_k,
                matched_chunks_count=len(contexts),
                top_relevance_score=top_score,
                latency_ms=latency_ms,
                created_at=datetime.now(timezone.utc).replace(tzinfo=None),
            ))
            db.commit()
        except Exception:
            db.rollback()
        response_payload = {
            "query": req.query,
            "totalMatches": len(contexts),
            "total_retrieved": len(contexts),
            "latencyMs": latency_ms,
            "latency_ms": exact_latency_ms,
            "meetsSla200ms": exact_latency_ms < 200.0,
            "mmrApplied": req.should_use_mmr(),
            "contextExpanded": req.should_expand_context(),
            "performance": perf_metrics,
            "contexts": contexts,
            "chunks": contexts,
            "citationCards": _build_citation_cards(contexts, doc_id),
            "cached": False,
            "userId": user_id,
        }
        if doc_id and contexts:
            cache.cache_rag_response(doc_id, cache_target, response_payload, ttl=21600)
        return response_payload
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi khi truy vấn RAG Vector Store: {str(e)}")


@router.get("/chunks/{chunk_id}")
def get_chunk(
    chunk_id: str,
    request: Request,
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    chunk = _main().vector_store.get_chunk_by_id(chunk_id)
    if not chunk:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy đoạn trích (chunk) với mã định danh '{chunk_id}' trong kho vector.",
        )
    doc_id = str(chunk.get("documentId") or "").strip()
    if doc_id:
        _verify_document_chunk_access(doc_id, request, user_info, db)
    return chunk


@router.delete("/vectors/document/{document_id}", dependencies=[Depends(_require_internal_service)])
@router.delete("/documents/{document_id}", dependencies=[Depends(_require_internal_service)])
def delete_document_vectors(document_id: str, db: Session = Depends(get_db)):
    try:
        deleted_count = _main().vector_store.delete_by_document_id(document_id)
        index_row = _get_primary_vector_index(db, document_id, deduplicate=True)
        if index_row:
            prev_vectors = int(index_row.total_vectors or 0)
            decrement_count = max(deleted_count, prev_vectors) if deleted_count > 0 else prev_vectors
            if index_row.user_id and decrement_count > 0:
                user_quota = db.query(UsageQuotaDB).filter(UsageQuotaDB.user_id == index_row.user_id).first()
                if user_quota:
                    user_quota.total_embeddings_count = max(0, int(user_quota.total_embeddings_count or 0) - decrement_count)
                    user_quota.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.delete(index_row)
            db.commit()
        return {
            "message": f"Đã xóa thành công {deleted_count} vectors và làm sạch toàn bộ cache của tài liệu {document_id}.",
            "status": "success",
            "documentId": document_id,
            "document_id": document_id,
            "deletedCount": deleted_count,
            "deleted_chunks_count": deleted_count,
            "cachePurged": True,
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi khi xóa vectors theo tài liệu: {str(e)}")


@router.post("/vectors/document/{document_id}/prune-except", dependencies=[Depends(_require_internal_service)])
@router.post("/documents/{document_id}/prune-except", dependencies=[Depends(_require_internal_service)])
def prune_stale_document_vectors(
    document_id: str,
    req: PruneExceptRequest,
    db: Session = Depends(get_db),
):
    m = _main()
    try:
        keep_ids = req.keep_ids if req.keep_ids is not None else (req.keepIds or [])
        deleted_count = m.vector_store.prune_except_chunk_ids(document_id=document_id, keep_chunk_ids=keep_ids)
        vector_count = m.vector_store.count_by_document_id(document_id)
        index_row = _get_primary_vector_index(db, document_id, deduplicate=True)
        if index_row:
            prev_vectors = int(index_row.total_vectors or 0)
            delta_vectors = vector_count - prev_vectors
            index_row.total_vectors = vector_count
            index_row.status = "ready"
            index_row.indexed_at = datetime.now(timezone.utc).replace(tzinfo=None)
            if index_row.user_id and delta_vectors != 0:
                user_quota = db.query(UsageQuotaDB).filter(UsageQuotaDB.user_id == index_row.user_id).first()
                if user_quota:
                    user_quota.total_embeddings_count = max(0, int(user_quota.total_embeddings_count or 0) + delta_vectors)
                    user_quota.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            db.commit()
        return {"status": "success", "documentId": document_id, "deletedStale": deleted_count, "totalVectors": vector_count}
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Lỗi khi dọn dẹp vectors cũ của tài liệu {document_id}: {str(e)}",
        )
