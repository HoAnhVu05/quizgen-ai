# -*- coding: utf-8 -*-
"""Shared Pydantic request schemas for rag-service."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

DEFAULT_TOP_K = int(os.getenv("RAG_DEFAULT_TOP_K", "5"))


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


class EmbedTextsRequest(BaseModel):
    texts: List[str] = Field(..., min_length=1, max_length=128)
    mode: Literal["query", "passage"] = "query"


class RouterPredictRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    currentScreen: Optional[str] = "dashboard"
    current_screen: Optional[str] = None
    history: Optional[List[Dict[str, Any]]] = None
    hasAttachments: bool = False
    has_attachments: Optional[bool] = None
