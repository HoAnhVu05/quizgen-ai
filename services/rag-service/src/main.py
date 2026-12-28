# -*- coding: utf-8 -*-
"""QuizGen AI - RAG Vector Service entrypoint (modularized)."""

import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .auth import _is_trusted_gateway, get_current_user_id, get_optional_user_id, get_optional_user_info
from .cache import cache
from .database import Base, engine, get_db
from .deps import (
    _BLOCKED_DOC_STATUSES,
    _get_primary_vector_index,
    _require_internal_or_staff,
    _require_internal_service,
    _resolve_document_service_url,
)
from .nsfw_scorer import nsfw_scorer
from .quanta_router_engine import quanta_router_engine
from .routers import documents as documents_router
from .routers import ops as ops_router
from .routers import system_knowledge as system_knowledge_router
from .routers import vectors as vectors_router
from .schemas import (
    EmbedTextsRequest,
    IndexChunksRequest,
    NsfwScoreImageItem,
    NsfwScoreRequest,
    PruneExceptRequest,
    QueryContextRequest,
    QuerySystemKnowledgeRequest,
    RouterPredictRequest,
    SyncSystemKnowledgeRequest,
)
from .system_knowledge import SystemKnowledgeStore
from .vector_store import RAGVectorStore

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
    version="1.0.0",
)

PERSIST_DIR = os.getenv("CHROMA_PERSIST_DIR", "./data/chroma")
COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "textbook_chunks")
DEFAULT_TOP_K = int(os.getenv("RAG_DEFAULT_TOP_K", "5"))
MAX_TOP_K = int(os.getenv("RAG_MAX_TOP_K", "20"))

vector_store = RAGVectorStore(persist_dir=PERSIST_DIR, collection_name=COLLECTION_NAME)
system_knowledge_store = SystemKnowledgeStore(rag_store=vector_store)

# [SCRUM-99] Green AI Concurrency Limiter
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
        "stats": stats,
    }


app.include_router(vectors_router.router)
app.include_router(documents_router.router)
app.include_router(system_knowledge_router.router)
app.include_router(ops_router.router)

# Backward-compatible re-exports
_verify_document_chunk_access = vectors_router._verify_document_chunk_access
_build_query_cache_target = vectors_router._build_query_cache_target
_build_citation_cards = vectors_router._build_citation_cards
index_chunks = vectors_router.index_chunks
query_context = vectors_router.query_context
get_document_chunks = documents_router.get_document_chunks
get_chunk = vectors_router.get_chunk
delete_document_vectors = vectors_router.delete_document_vectors
clear_document_cache = documents_router.clear_document_cache
prune_stale_document_vectors = vectors_router.prune_stale_document_vectors
benchmark_retrieval = ops_router.benchmark_retrieval
get_stats = ops_router.get_stats
get_user_quota = ops_router.get_user_quota
get_operational_diagnostics = ops_router.get_operational_diagnostics
get_system_knowledge_stats = system_knowledge_router.get_system_knowledge_stats
sync_system_knowledge = system_knowledge_router.sync_system_knowledge
query_system_knowledge = system_knowledge_router.query_system_knowledge
embed_texts_endpoint = ops_router.embed_texts_endpoint
get_router_stats = ops_router.get_router_stats
predict_quanta_router = ops_router.predict_quanta_router
score_nsfw_images = ops_router.score_nsfw_images
