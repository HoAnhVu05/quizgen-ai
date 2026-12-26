import hmac
import os
import time
import threading
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Dict, List, Literal, Optional, Any
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import RetrievalLogDB, VectorIndexDB, UsageQuotaDB
from .vector_store import RAGVectorStore
from .system_knowledge import SystemKnowledgeStore
from .nsfw_scorer import nsfw_scorer
from .quanta_router_engine import quanta_router_engine
from .cache import cache
from .auth import get_current_user_id, get_optional_user_id, get_optional_user_info, _is_trusted_gateway

try:
    from dotenv import load_dotenv
    load_dotenv()
    root_env = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../.env"))
    if os.path.exists(root_env):
        load_dotenv(root_env)
except Exception:
    pass

app = FastAPI(
    title="QuizGen AI - RAG Vector Service",
    description="Microservice lưu trữ Vector ChromaDB, tính toán Embeddings, Hybrid Retrieval và đối soát minh chứng Zero-Hallucination",
    version="1.0.0"
)

PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", "./data/chroma")
COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "textbook_chunks")
DEFAULT_TOP_K = int(os.getenv("RAG_DEFAULT_TOP_K", "5"))
MAX_TOP_K = int(os.getenv("RAG_MAX_TOP_K", "20"))

vector_store = RAGVectorStore(persist_dir=PERSIST_DIR, collection_name=COLLECTION_NAME)
system_knowledge_store = SystemKnowledgeStore(rag_store=vector_store)

# [SCRUM-99] Bộ điều phối hàng đợi chống nghẽn CPU & bảo vệ nhiệt (Green AI Concurrency Limiter)
# Giới hạn tối đa 2 tác vụ lập chỉ mục vector tính toán song song để máy chủ hoạt động êm ái, mát mẻ
MAX_CONCURRENT_INDEXING = int(os.getenv("MAX_CONCURRENT_INDEXING", "2"))
indexing_semaphore = threading.Semaphore(MAX_CONCURRENT_INDEXING)


def startup_db():
    """Tự động khởi tạo schema và bảng cơ sở dữ liệu cho rag-service + đồng bộ tri thức toàn hệ thống."""
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as e:
        print(f"[RAG-SERVICE] DB Startup Warning: {e}")

    def _bg_sync_system_knowledge():
        try:
            system_knowledge_store.sync_from_sources(force=False)
        except Exception as sync_err:
            print(f"[RAG-SERVICE] System Knowledge auto-sync warning: {sync_err}")

    threading.Thread(target=_bg_sync_system_knowledge, daemon=True).start()


@asynccontextmanager
async def _rag_lifespan(_app: FastAPI):
    startup_db()
    yield


app.router.lifespan_context = _rag_lifespan


class IndexChunksRequest(BaseModel):
    document_id: Optional[str] = None
    documentId: Optional[str] = None
    chunks: List[Dict[str, Any]]
    replace_existing: bool = False
    replaceExisting: Optional[bool] = None
    silent_reindex: bool = False
    silentReindex: Optional[bool] = None
    chunk_offset: int = 0
    chunkOffset: Optional[int] = None

    def get_document_id(self) -> str:
        doc_id = (self.document_id or self.documentId or "").strip()
        if not doc_id:
            raise ValueError("document_id hoặc documentId không được để trống")
        return doc_id

    def should_replace(self) -> bool:
        if self.replaceExisting is not None:
            return self.replaceExisting
        return self.replace_existing

    def is_silent(self) -> bool:
        if self.silentReindex is not None:
            return self.silentReindex
        return bool(self.silent_reindex)

    def get_chunk_offset(self) -> int:
        raw = self.chunkOffset if self.chunkOffset is not None else self.chunk_offset
        return max(0, int(raw or 0))


class PruneExceptRequest(BaseModel):
    keep_ids: Optional[List[str]] = None
    keepIds: Optional[List[str]] = None


class NsfwScoreImageItem(BaseModel):
    id: str
    w: int = Field(..., ge=1, le=2048)
    h: int = Field(..., ge=1, le=2048)
    rgb_b64_zlib: Optional[str] = None
    rgbB64Zlib: Optional[str] = None


class NsfwScoreRequest(BaseModel):
    images: List[NsfwScoreImageItem] = Field(..., min_length=1, max_length=64)


class QueryContextRequest(BaseModel):
    query: str
    document_id: Optional[str] = None
    documentId: Optional[str] = None
    document_ids: Optional[List[str]] = None
    documentIds: Optional[List[str]] = None
    chapter: Optional[str] = None
    chapters: Optional[List[str]] = None
    top_k: Optional[int] = Field(default=None, ge=1, le=50)
    topK: Optional[int] = Field(default=None, ge=1, le=50)
    use_mmr: Optional[bool] = True
    useMmr: Optional[bool] = None
    lambda_param: Optional[float] = 0.75
    lambdaParam: Optional[float] = None
    expand_context: Optional[bool] = False
    expandContext: Optional[bool] = None

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("query không được để trống")
        return value

    def get_document_id(self) -> Optional[str]:
        doc_id = self.document_id or self.documentId
        return doc_id.strip() if doc_id else None

    def get_document_ids(self) -> Optional[List[str]]:
        raw = self.document_ids if self.document_ids is not None else self.documentIds
        if not raw:
            return None
        cleaned = sorted({str(x).strip() for x in raw if str(x or "").strip()})
        return cleaned or None

    def get_top_k(self) -> int:
        val = self.topK if self.topK is not None else self.top_k
        if val is None:
            return max(1, DEFAULT_TOP_K)
        return max(1, min(50, int(val)))

    def should_use_mmr(self) -> bool:
        if self.useMmr is not None:
            return self.useMmr
        if self.use_mmr is not None:
            return self.use_mmr
        return True

    def should_expand_context(self) -> bool:
        if self.expandContext is not None:
            return self.expandContext
        if self.expand_context is not None:
            return self.expand_context
        return False

    def get_lambda_param(self) -> float:
        if self.lambdaParam is not None:
            return self.lambdaParam
        if self.lambda_param is not None:
            return self.lambda_param
        return 0.75


@app.get("/health")
def health():
    """Kiểm tra sức khỏe ChromaDB và số lượng vector hiện có"""
    stats = vector_store.get_collection_stats()
    return {
        "status": "healthy",
        "service": "rag-service",
        "collection": COLLECTION_NAME,
        "persistDir": PERSIST_DIR,
        "totalChunks": stats["total_chunks"],
        "totalDocuments": stats["total_documents"],
        "stats": stats
    }


def _require_internal_service(
    request: Request,
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
) -> None:
    """Bảo vệ các endpoint nội bộ của RAG Service trước truy cập trái phép ở Production."""
    expected_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    provided_secret = (request.headers.get("x-internal-gateway-secret") or "").strip()

    if expected_secret and provided_secret:
        if hmac.compare_digest(provided_secret.encode("utf-8"), expected_secret.encode("utf-8")):
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="X-Internal-Gateway-Secret không hợp lệ.",
        )

    role = str((user_info or {}).get("role") or "").strip().lower()
    if role in ("admin", "staff", "internal"):
        return

    env = os.getenv("ENVIRONMENT", "development").strip().lower()
    if env in ("development", "dev", "local") or not expected_secret:
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Endpoint nội bộ của RAG Service yêu cầu xác thực nội bộ hoặc quyền quản trị.",
    )


_require_internal_or_staff = _require_internal_service


def _get_primary_vector_index(
    db: Session,
    document_id: str,
    deduplicate: bool = False,
) -> Optional[VectorIndexDB]:
    """Lấy bản ghi chỉ mục chính theo `document_id` (tự dọn các dòng trùng cũ khi cần)."""
    rows = list(
        db.execute(
            select(VectorIndexDB)
            .where(VectorIndexDB.document_id == document_id)
            .order_by(VectorIndexDB.indexed_at.desc().nullslast())
        )
        .scalars()
        .all()
    )
    if not rows:
        return None
    if deduplicate and len(rows) > 1:
        for stale in rows[1:]:
            db.delete(stale)
    return rows[0]


@app.post("/index-chunks", status_code=status.HTTP_200_OK, dependencies=[Depends(_require_internal_service)])
def index_chunks(
    req: IndexChunksRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
    db: Session = Depends(get_db)
):
    """
    Tiếp nhận các chunks từ document-service và nạp vào ChromaDB:
    1. Kiểm tra và xử lý ngoại lệ Chunks rỗng (HTTP 422 Unprocessable Entity)
    2. Lấy user_id thật từ JWT token
    3. Upsert các vector vào collection
    4. Cập nhật bản ghi theo dõi trong bảng PostgreSQL rag.vector_indexes
    5. Cập nhật hạn mức sử dụng thực tế (Usage Quota) không sử dụng số liệu mock
    """
    try:
        doc_id = req.get_document_id()

        if not req.chunks:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Danh sách đoạn trích (chunks) gửi lên rỗng. Không có dữ liệu để lập chỉ mục vector."
            )

        valid_chunks = [c for c in req.chunks if (c.get("text") or c.get("text_snippet") or "").strip()]
        if not valid_chunks:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Tất cả các đoạn trích trong danh sách đều không có nội dung văn bản hợp lệ."
            )

        # Cập nhật thông báo xếp hàng điều phối AI (bỏ qua nếu là nâng cấp nền silent_reindex)
        silent_mode = req.is_silent()
        if not silent_mode:
            cache.set_upload_progress(
                doc_id,
                progress=70,
                status="embedding",
                stage="queued_for_rag"
            )

        # Chờ lượt trong hàng đợi điều phối (tối đa 15 phút)
        acquired = indexing_semaphore.acquire(timeout=900.0)
        if not acquired:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Hệ thống AI đang quá tải lượt tính toán vector, vui lòng thử lại sau ít phút."
            )

        try:
            if not silent_mode:
                cache.set_upload_progress(
                    doc_id,
                    progress=80,
                    status="embedding",
                    stage="indexing_vectors"
                )
            indexed_count = vector_store.add_chunks(
                document_id=doc_id,
                chunks=valid_chunks,
                replace_existing=req.should_replace(),
                silent_reindex=silent_mode,
                chunk_offset=req.get_chunk_offset(),
            )
        finally:
            indexing_semaphore.release()

        vector_count = vector_store.count_by_document_id(doc_id)
        
        from sqlalchemy import text as _sa_text
        safe_user_id: Optional[str] = None
        if user_id:
            try:
                with db.begin_nested():
                    if db.execute(_sa_text("SELECT 1 FROM auth.users WHERE id = :uid"), {"uid": user_id}).first():
                        safe_user_id = user_id
            except Exception:
                safe_user_id = None

        # Cập nhật hoặc tạo bản ghi trong bảng rag.vector_indexes kèm user_id hợp lệ
        index_row = _get_primary_vector_index(db, doc_id, deduplicate=True)
        prev_vectors = int(index_row.total_vectors or 0) if index_row else 0
        prev_user_id = index_row.user_id if index_row else None

        if not index_row:
            index_row = VectorIndexDB(
                id=f"idx-{uuid4().hex[:12]}",
                document_id=doc_id,
                user_id=safe_user_id,
                collection_name=COLLECTION_NAME,
                total_vectors=vector_count,
                embedding_model=vector_store.embedding_model_name,
                dimension=384,
                distance_metric="cosine",
                status="ready",
                indexed_at=datetime.now(timezone.utc).replace(tzinfo=None)
            )
            db.add(index_row)
        else:
            index_row.total_vectors = vector_count
            index_row.embedding_model = vector_store.embedding_model_name
            if safe_user_id:
                index_row.user_id = safe_user_id
            index_row.status = "ready"
            index_row.indexed_at = datetime.now(timezone.utc).replace(tzinfo=None)

        # Tính toán delta thực tế cho UsageQuotaDB (không cộng dồn trùng khi replace_existing / silent_reindex)
        estimated_tokens = sum(max(1, len((c.get("text") or c.get("text_snippet") or "").strip()) // 4) for c in valid_chunks)
        delta_vectors = vector_count - prev_vectors
        if silent_mode:
            tokens_delta = 0
        elif req.should_replace():
            tokens_delta = int(estimated_tokens * min(1.0, delta_vectors / max(1, indexed_count))) if delta_vectors > 0 else 0
        elif prev_vectors == 0:
            tokens_delta = estimated_tokens
        else:
            tokens_delta = int(estimated_tokens * min(1.0, delta_vectors / max(1, indexed_count))) if delta_vectors > 0 else 0

        effective_user = safe_user_id or prev_user_id
        if effective_user:
            quota = db.query(UsageQuotaDB).filter(UsageQuotaDB.user_id == effective_user).first()
            if not quota:
                quota = UsageQuotaDB(
                    id=f"quota-{uuid4().hex[:12]}",
                    user_id=effective_user,
                    max_tokens=1000000,
                    used_tokens=max(0, tokens_delta),
                    total_embeddings_count=max(0, vector_count),
                    updated_at=datetime.now(timezone.utc).replace(tzinfo=None)
                )
                db.add(quota)
            else:
                quota.used_tokens = max(0, int(quota.used_tokens or 0) + tokens_delta)
                quota.total_embeddings_count = max(0, int(quota.total_embeddings_count or 0) + delta_vectors)
                quota.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)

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
            "indexedTokens": estimated_tokens
        }
    except HTTPException:
        raise
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi khi index vectors vào ChromaDB: {str(e)}")


_BLOCKED_DOC_STATUSES = {"quarantined", "appealing", "rejected_final", "cancelled", "awaiting_ocr_confirm"}


def _resolve_document_service_url() -> str:
    raw = os.getenv("DOCUMENT_SERVICE_URL", "").strip()
    if raw:
        return raw.rstrip("/")
    if os.path.exists("/.dockerenv") or os.getenv("CHROMA_PERSIST_DIR", "").startswith("/app"):
        return "http://document-service:8002"
    return "http://127.0.0.1:8002"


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
            "highlightExcerpt": c.get("highlightExcerpt") or (c.get("textSnippet", "")[:280] + ("..." if len(c.get("textSnippet", "")) > 280 else ""))
        }
        for c in contexts
    ]


@app.post("/query-context")
def query_context(
    req: QueryContextRequest,
    user_id: Optional[str] = Depends(get_optional_user_id),
    db: Session = Depends(get_db)
):
    """
    Truy vấn tương đồng ngữ nghĩa hybrid phục vụ sinh câu hỏi hoặc đối soát:
    1. Kiểm tra Rate Limiting theo user_id nếu có
    2. Kiểm tra Redis RAG Cache (đầy đủ tham số & schema phản hồi chuẩn)
    3. Tìm kiếm Top-K vector kết hợp Dense Cosine + Lexical Overlap trong ChromaDB
    4. Ghi nhận log truy vấn và độ trễ vào PostgreSQL rag.retrieval_logs kèm user_id thật
    5. Trả về contexts kèm relevanceScore (%) và số trang
    """
    start_time = time.perf_counter()
    top_k = max(1, min(req.get_top_k(), MAX_TOP_K))
    doc_id = req.get_document_id()

    # 1. Kiểm tra rate limit theo user_id thật nếu có
    if user_id:
        is_allowed, remaining = cache.check_rate_limit(user_id=user_id, limit=60)
        if not is_allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Vượt quá giới hạn tần suất truy vấn RAG (Rate limit exceeded). Vui lòng thử lại sau."
            )

    # 2. Kiểm tra Redis RAG Cache (bao gồm use_mmr, lambda_param, expand_context, chapters)
    cache_target = _build_query_cache_target(req, top_k)
    if doc_id:
        cached_response = cache.get_cached_rag_response(doc_id, cache_target)
        if cached_response and isinstance(cached_response.get("contexts"), list):
            return {
                **cached_response,
                "latencyMs": 1,
                "latency_ms": 1.0,
                "meetsSla200ms": True,
                "cached": True,
                "userId": user_id,
            }

    try:
        contexts = vector_store.query_context(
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

        perf_metrics = vector_store.get_last_query_metrics()
        exact_latency_ms = perf_metrics.get("totalLatencyMs", round((time.perf_counter() - start_time) * 1000, 2))
        latency_ms = int(exact_latency_ms)
        top_score = contexts[0].get("relevanceScore") if contexts else None

        # Ghi nhật ký truy xuất vào CSDL kèm user_id thật
        try:
            log_row = RetrievalLogDB(
                id=f"rlog-{uuid4().hex[:12]}",
                user_id=user_id,
                query_text=req.query,
                document_id=doc_id,
                top_k=top_k,
                matched_chunks_count=len(contexts),
                top_relevance_score=top_score,
                latency_ms=latency_ms,
                created_at=datetime.now(timezone.utc).replace(tzinfo=None)
            )
            db.add(log_row)
            db.commit()
        except Exception:
            db.rollback()

        citation_cards = _build_citation_cards(contexts, doc_id)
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
            "citationCards": citation_cards,
            "cached": False,
            "userId": user_id,
        }

        if doc_id and contexts:
            cache.cache_rag_response(doc_id, cache_target, response_payload, ttl=21600)

        return response_payload
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi khi truy vấn RAG Vector Store: {str(e)}")


@app.get("/documents/{document_id}/chunks")
def get_document_chunks(
    document_id: str,
    request: Request,
    limit: int = 20,
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Lấy danh sách các chunk đã lập chỉ mục của một tài liệu (có kiểm tra quyền & kiểm duyệt)."""
    _verify_document_chunk_access(document_id, request, user_info, db)
    try:
        if not isinstance(limit, int) or limit < 1:
            limit = 20
        chunks = vector_store.get_chunks_by_document(document_id=document_id, limit=limit)
        if not chunks:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Không tìm thấy đoạn trích nào cho tài liệu '{document_id}' trong kho vector ChromaDB."
            )
        return {
            "documentId": document_id,
            "document_id": document_id,
            "totalChunks": len(chunks),
            "total_retrieved": len(chunks),
            "chunks": chunks,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi khi lấy chunks của tài liệu {document_id}: {str(e)}")


@app.get("/chunks/{chunk_id}")
def get_chunk(
    chunk_id: str,
    request: Request,
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """
    Lấy chi tiết văn bản chunk theo ID làm minh chứng cho Review Workspace.
    Nếu không tìm thấy chunk, trả về mã lỗi 404 Not Found theo chuẩn HTTP, tuyệt đối không trả dữ liệu mock mẫu.
    """
    chunk = vector_store.get_chunk_by_id(chunk_id)
    if not chunk:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Không tìm thấy đoạn trích (chunk) với mã định danh '{chunk_id}' trong kho vector."
        )
    doc_id = str(chunk.get("documentId") or "").strip()
    if doc_id:
        _verify_document_chunk_access(doc_id, request, user_info, db)
    return chunk


@app.delete("/vectors/document/{document_id}", dependencies=[Depends(_require_internal_service)])
@app.delete("/documents/{document_id}", dependencies=[Depends(_require_internal_service)])
def delete_document_vectors(document_id: str, db: Session = Depends(get_db)):
    """Xóa sạch toàn bộ vectors của tài liệu khỏi ChromaDB khi giảng viên xóa giáo trình"""
    try:
        deleted_count = vector_store.delete_by_document_id(document_id)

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
            "cachePurged": True
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi khi xóa vectors theo tài liệu: {str(e)}")


@app.delete("/documents/{document_id}/cache")
def clear_document_cache(document_id: str):
    """Làm sạch toàn bộ cache (Redis & in-memory) của một tài liệu cụ thể"""
    try:
        cleared = cache.clear_document_cache(document_id)
        return {
            "status": "success",
            "documentId": document_id,
            "clearedKeys": cleared,
            "message": f"Đã làm sạch {cleared} khóa cache của tài liệu {document_id}."
        }
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi khi làm sạch cache: {str(e)}")


@app.get("/benchmark/retrieval")
def benchmark_retrieval(
    query: str = "quy luật cung cầu và tính co giãn",
    chapters_count: int = Query(default=3, ge=1, le=20),
):
    """
    Đo đạc và đánh giá thời gian phản hồi truy xuất vector:
    Kiểm thử truy vấn top-k đa chương đồng thời kết hợp Hybrid Search và kiểm tra SLA < 200ms
    """
    safe_count = max(1, min(int(chapters_count), 20))
    mock_chapters = [f"Chương {i}: Chuyên đề {i}" for i in range(1, safe_count + 1)]
    start = time.perf_counter()
    results = vector_store.query_context(
        query_text=query,
        chapters=mock_chapters,
        top_k=5
    )
    total_ms = round((time.perf_counter() - start) * 1000, 2)
    perf = vector_store.get_last_query_metrics()
    return {
        "status": "success",
        "query": query,
        "chaptersTested": mock_chapters,
        "totalMatches": len(results),
        "latencyMs": total_ms,
        "meetsSla200ms": total_ms < 200.0,
        "performanceBreakdown": perf,
        "slaTarget": "< 200ms"
    }


@app.get("/stats")
def get_stats(db: Session = Depends(get_db)):
    """Lấy số liệu thống kê vector store và nhật ký các truy vấn gần đây"""
    try:
        vector_stats = vector_store.get_collection_stats()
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
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Lỗi khi lấy thống kê vector store: {str(e)}")


@app.get("/quotas")
def get_user_quota(
    user_id: Optional[str] = Depends(get_optional_user_id),
    user_ids: Optional[str] = Query(None, description="Danh sách user_id nội bộ phân tách bởi dấu phẩy"),
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    db: Session = Depends(get_db),
):
    """Tra cứu hạn ngạch RAG và lượng token đã sử dụng thực tế (100% Real Data, Zero Mock) kèm cảnh báo ngưỡng sử dụng"""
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
            status_label = "critical" if pct_used >= 100.0 else ("warning" if pct_used >= 80.0 else "optimal")
            warning_msg = None
            if pct_used >= 100.0:
                warning_msg = "Nguy cấp: Tài khoản đã vượt quá 100% hạn ngạch token RAG. Cần mở rộng gói tài nguyên."
            elif pct_used >= 80.0:
                warning_msg = "Cảnh báo: Tài khoản đã sử dụng trên 80% hạn ngạch token RAG. Vui lòng theo dõi dung lượng lưu trữ."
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
        # Tra cứu số lượng vector thực tế đã nạp từ trước của user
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
            "isOverQuota": False
        }

    pct_used = round((quota.used_tokens / quota.max_tokens) * 100, 1) if quota.max_tokens > 0 else 0.0
    status_label = "critical" if pct_used >= 100.0 else ("warning" if pct_used >= 80.0 else "optimal")
    warning_msg = None
    if pct_used >= 100.0:
        warning_msg = "Nguy cấp: Tài khoản đã vượt quá 100% hạn ngạch token RAG. Cần mở rộng gói tài nguyên."
    elif pct_used >= 80.0:
        warning_msg = "Cảnh báo: Tài khoản đã sử dụng trên 80% hạn ngạch token RAG. Vui lòng theo dõi dung lượng lưu trữ."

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
        "isOverQuota": pct_used >= 100.0
    }


@app.get("/operational/diagnostics")
def get_operational_diagnostics():
    """Kiểm tra toàn diện trạng thái vận hành của RAG Service"""
    stats = vector_store.get_collection_stats()
    metrics = vector_store.get_last_global_query_metrics()
    return {
        "service": "rag-service",
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        "vectorStore": {
            "collectionName": COLLECTION_NAME,
            "persistDir": PERSIST_DIR,
            "totalChunks": stats.get("total_chunks", 0),
            "totalDocuments": stats.get("total_documents", 0),
            "topChaptersCount": len(stats.get("top_chapters", []))
        },
        "embeddingEngine": {
            "modelName": vector_store.embedding_model_name,
            "persistentSessionActive": vector_store._embedding_model is not None,
            "queryCacheSize": len(vector_store._query_cache),
            "maxCacheSize": vector_store._max_cache_size,
            "hybridSearchActive": True
        },
        "recentPerformance": metrics,
        "systemKnowledge": system_knowledge_store.get_stats(),
        "redisCache": {
            "connected": cache.is_connected,
            "mode": "redis" if cache.is_connected else "in-memory-fallback"
        }
    }


class SyncSystemKnowledgeRequest(BaseModel):
    force: bool = True


class QuerySystemKnowledgeRequest(BaseModel):
    query: str
    top_k: int = Field(default=5, ge=1, le=30)
    topK: Optional[int] = None
    screen: Optional[str] = None
    doc_type: Optional[str] = None

    @field_validator("query")
    @classmethod
    def validate_sys_query(cls, value: str) -> str:
        clean = (value or "").strip()
        if not clean:
            raise ValueError("query không được để trống")
        return clean


@app.get("/system-knowledge/stats")
def get_system_knowledge_stats():
    """Thống kê collection tri thức toàn hệ thống (`system_knowledge_chunks`)."""
    return {"status": "success", **system_knowledge_store.get_stats()}


@app.post("/system-knowledge/sync", dependencies=[Depends(_require_internal_service)])
def sync_system_knowledge(req: Optional[SyncSystemKnowledgeRequest] = None):
    """Đồng bộ lại toàn bộ Zone Passports + `docs/` vào collection `system_knowledge_chunks`."""
    force = req.force if req is not None else True
    result = system_knowledge_store.sync_from_sources(force=force)
    return result


class EmbedTextsRequest(BaseModel):
    texts: List[str] = Field(..., min_length=1, max_length=128)
    mode: Literal["query", "passage"] = "query"


@app.post("/embed", dependencies=[Depends(_require_internal_service)])
def embed_texts_endpoint(req: EmbedTextsRequest):
    """Nhúng batch văn bản dùng chung ONNX session duy nhất của `rag-service` (cho Intent Router / microservices nội bộ)."""
    start_t = time.perf_counter()
    clean_texts = [str(t or "").strip() for t in req.texts if str(t or "").strip()]
    if not clean_texts:
        raise HTTPException(status_code=400, detail="texts không được để trống")

    if req.mode == "query" and len(clean_texts) == 1:
        embeddings = vector_store.embed_query(clean_texts[0])
    else:
        embeddings = vector_store.embed_texts(clean_texts, mode=req.mode)

    latency_ms = round((time.perf_counter() - start_t) * 1000, 2)
    return {
        "status": "success",
        "model": vector_store.embedding_model_name,
        "dimension": len(embeddings[0]) if embeddings else 384,
        "count": len(embeddings),
        "latencyMs": latency_ms,
        "embeddings": embeddings,
    }


class RouterPredictRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    currentScreen: Optional[str] = "dashboard"
    current_screen: Optional[str] = None
    history: Optional[List[Dict[str, Any]]] = None
    hasAttachments: bool = False
    has_attachments: Optional[bool] = None


@app.get("/router/stats", dependencies=[Depends(_require_internal_service)])
def get_router_stats():
    """Trạng thái model ONNX Router tách biệt hoàn toàn với embedding RAG giáo trình."""
    return {"status": "success", **quanta_router_engine.get_stats()}


@app.post("/router/predict", dependencies=[Depends(_require_internal_service)])
def predict_quanta_router(req: RouterPredictRequest):
    """Phân loại 3 lớp Mode + 7 Domains + 23 Tools bằng ONNX INT8 Router (<15ms CPU)."""
    scr = req.current_screen if req.current_screen is not None else (req.currentScreen or "dashboard")
    has_att = bool(req.has_attachments if req.has_attachments is not None else req.hasAttachments)
    return quanta_router_engine.predict_route(
        query=req.query,
        current_screen=scr,
        history=req.history,
        has_attachments=has_att,
    )


@app.post("/system-knowledge/query")
def query_system_knowledge(req: QuerySystemKnowledgeRequest):
    """Truy vấn tri thức toàn hệ thống (Closed-World Zone Passports + Product/SOP Docs)."""
    start_t = time.perf_counter()
    k = min(30, max(1, req.topK or req.top_k or 5))
    contexts = system_knowledge_store.query_knowledge(
        query_text=req.query,
        top_k=k,
        screen=req.screen,
        doc_type=req.doc_type,
    )
    latency_ms = round((time.perf_counter() - start_t) * 1000, 2)
    return {
        "status": "success",
        "query": req.query,
        "collection": system_knowledge_store.collection_name,
        "totalRetrieved": len(contexts),
        "total_retrieved": len(contexts),
        "latencyMs": latency_ms,
        "contexts": contexts,
    }


@app.post("/vectors/document/{document_id}/prune-except", dependencies=[Depends(_require_internal_service)])
@app.post("/documents/{document_id}/prune-except", dependencies=[Depends(_require_internal_service)])
def prune_stale_document_vectors(
    document_id: str,
    req: PruneExceptRequest,
    db: Session = Depends(get_db),
):
    """Xóa các vector phiên bản cũ của document_id sau khi upsert xong toàn bộ vector phiên bản mới."""
    try:
        keep_ids = req.keep_ids if req.keep_ids is not None else (req.keepIds or [])
        deleted_count = vector_store.prune_except_chunk_ids(document_id=document_id, keep_chunk_ids=keep_ids)
        vector_count = vector_store.count_by_document_id(document_id)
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
        return {
            "status": "success",
            "documentId": document_id,
            "deletedStale": deleted_count,
            "totalVectors": vector_count,
        }
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Lỗi khi dọn dẹp vectors cũ của tài liệu {document_id}: {str(e)}",
        )


@app.post("/nsfw-score", dependencies=[Depends(_require_internal_service)])
def score_nsfw_images(req: NsfwScoreRequest):
    """Chấm điểm nguy cơ ảnh nhạy cảm 18+ dùng chung ONNX Runtime của rag-service (0 token)."""
    start_t = time.perf_counter()
    items = [it.model_dump() for it in req.images]
    res = nsfw_scorer.score_batch(items)
    res["latencyMs"] = round((time.perf_counter() - start_t) * 1000, 2)
    return res
