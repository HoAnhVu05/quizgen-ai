# -*- coding: utf-8 -*-
"""Hybrid search, MMR rerank & context expansion mixin for RAGVectorStore."""

from __future__ import annotations

import logging
import math
import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional

from .cache import cache
from .vector_store_scoring import LexicalScorer, _CHROMA_IO_LOCK, _EMPTY_CHROMA_QUERY

logger = logging.getLogger("quizgen.rag.vector_store")


class _RAGVectorStoreQueryMixin:
    def _format_raw_results(self, results: Dict[str, Any], query_text: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Chuyển đổi kết quả thô của ChromaDB sang định dạng chuẩn và tính Hybrid Relevance Score:
        - Dense Score (Cosine Similarity): S_dense = 1 - distance
        - Lexical Score (Token & Acronym/Formula overlap): S_lex
        - Hybrid Score = 0.70 * S_dense + 0.30 * S_lex
        """
        formatted = []
        ids = results.get("ids", []) if results else []
        documents = results.get("documents", []) if results else []
        metadatas = results.get("metadatas", []) if results else []
        distances = results.get("distances", []) if results else []

        if ids and len(ids[0]) > 0:
            for idx in range(len(ids[0])):
                raw_dist = distances[0][idx] if distances and distances[0] and len(distances[0]) > idx else None
                distance = float(raw_dist) if raw_dist is not None else 0.1
                dense_similarity = max(0.0, 1.0 - distance)
                chunk_text = (documents[0][idx] or "") if documents and documents[0] and len(documents[0]) > idx else ""

                if query_text:
                    lexical_score = LexicalScorer.compute_lexical_score(query_text, chunk_text)
                    hybrid_score = (0.70 * dense_similarity) + (0.30 * lexical_score)
                else:
                    lexical_score = 0.0
                    hybrid_score = dense_similarity

                relevance_score = round(hybrid_score * 100, 2)
                metadata = (metadatas[0][idx] or {}) if metadatas and metadatas[0] and len(metadatas[0]) > idx else {}

                page_num = metadata.get("page_number", 1)
                chap_name = metadata.get("chapter", "Không rõ chương")
                doc_uuid = metadata.get("document_id") or ""
                doc_title = metadata.get("document_name") or "Giáo trình"
                excerpt = chunk_text[:280] + ("..." if len(chunk_text) > 280 else "")

                formatted.append({
                    "chunkId": ids[0][idx],
                    "chunk_id": ids[0][idx],
                    "documentId": doc_uuid,
                    "document_id": doc_uuid,
                    "documentName": doc_title,
                    "pageNumber": page_num,
                    "page_number": page_num,
                    "chapter": chap_name,
                    "textSnippet": chunk_text,
                    "text": chunk_text,
                    "highlightExcerpt": excerpt,
                    "citationRef": f"Trang {page_num} ({chap_name})",
                    "relevanceScore": relevance_score,
                    "relevance_score": relevance_score,
                    "denseScore": round(dense_similarity * 100, 2),
                    "lexicalScore": round(lexical_score * 100, 2),
                    "distance": round(distance, 4),
                    "metadata": metadata
                })

        # Sắp xếp theo relevanceScore giảm dần
        formatted.sort(key=lambda x: x["relevanceScore"], reverse=True)
        return formatted

    @staticmethod
    def _compute_jaccard_similarity(text_a: str, text_b: str) -> float:
        """Tính hệ số tương đồng Jaccard giữa hai chuỗi văn bản dựa trên tập từ vựng (token sets)"""
        tokens_a = set(LexicalScorer.tokenize(text_a))
        tokens_b = set(LexicalScorer.tokenize(text_b))
        if not tokens_a or not tokens_b:
            return 0.0
        intersection = tokens_a.intersection(tokens_b)
        union = tokens_a.union(tokens_b)
        return len(intersection) / len(union) if union else 0.0

    def apply_mmr_rerank(
        self,
        candidates: List[Dict[str, Any]],
        top_k: int,
        lambda_param: float = 0.75
    ) -> List[Dict[str, Any]]:
        """
        Maximal Marginal Relevance (MMR) Diversity Re-ranking:
        Tối ưu hóa độ đa dạng và giảm thiểu sự trùng lặp (semantic redundancy).
        MMR Score = lambda * Sim(Candidate, Query) - (1 - lambda) * Max(Sim(Candidate, Selected))
        """
        if not candidates or top_k <= 0:
            return []
        if len(candidates) <= top_k:
            return candidates

        selected: List[Dict[str, Any]] = []
        remaining = list(candidates)

        first_choice = remaining.pop(0)
        first_choice["mmrScore"] = first_choice.get("relevanceScore", 100.0)
        selected.append(first_choice)

        while len(selected) < top_k and remaining:
            best_score = -float("inf")
            best_idx = -1

            for idx, cand in enumerate(remaining):
                sim1 = (cand.get("relevanceScore", 0.0)) / 100.0
                cand_text = cand.get("textSnippet") or cand.get("text") or ""

                max_sim2 = 0.0
                for sel in selected:
                    sel_text = sel.get("textSnippet") or sel.get("text") or ""
                    sim = self._compute_jaccard_similarity(cand_text, sel_text)
                    if sim > max_sim2:
                        max_sim2 = sim

                mmr_val = (lambda_param * sim1) - ((1.0 - lambda_param) * max_sim2)
                if mmr_val > best_score:
                    best_score = mmr_val
                    best_idx = idx

            if best_idx >= 0:
                chosen = remaining.pop(best_idx)
                chosen["mmrScore"] = round(best_score * 100, 2)
                selected.append(chosen)
            else:
                break

        return selected

    def _expand_chunk_contexts(self, document_id: Optional[str], chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Context Window Expansion: Mở rộng cửa sổ ngữ cảnh cho từng chunk kết quả
        bằng cách tìm kiếm các đoạn trích lân cận trong cùng tài liệu để LLM nhận diện trọn vẹn ngữ cảnh.
        """
        if not chunks:
            return chunks

        for item in chunks:
            cid = item.get("chunkId") or item.get("chunk_id")
            meta = item.get("metadata", {})
            doc_id = document_id or meta.get("document_id")
            page_num = meta.get("page_number", item.get("pageNumber", 1))
            current_text = item.get("textSnippet") or item.get("text") or ""

            expanded_parts = []
            if doc_id:
                try:
                    p_int = int(page_num or 1)
                    with self._chroma_lock:
                        nearby = self.collection.get(
                            where={"$and": [{"document_id": doc_id}, {"page_number": {"$in": [max(1, p_int - 1), p_int, p_int + 1]}}]},
                            include=["documents", "metadatas"]
                        )
                    n_ids = nearby.get("ids", [])
                    n_docs = nearby.get("documents", [])
                    n_metas = nearby.get("metadatas", [])
                    if n_ids and cid in n_ids:
                        paired = sorted(
                            zip(n_ids, n_docs, n_metas),
                            key=lambda x: (
                                int((x[2] or {}).get("chunk_index", 0) or 0) if isinstance(x[2], dict) else 0,
                                int((x[2] or {}).get("page_number", 1) or 1) if isinstance(x[2], dict) else 1,
                                x[0],
                            )
                        )
                        s_ids = [p[0] for p in paired]
                        s_docs = [p[1] for p in paired]
                        cur_pos = s_ids.index(cid)
                        prev_text = (s_docs[cur_pos - 1] or "").strip() if cur_pos > 0 else ""
                        next_text = (s_docs[cur_pos + 1] or "").strip() if cur_pos + 1 < len(s_docs) else ""

                        if prev_text and prev_text != current_text:
                            expanded_parts.append(f"[Đoạn trước]: ...{prev_text[-200:]}")
                        expanded_parts.append(current_text)
                        if next_text and next_text != current_text:
                            # Trim leading overlap shared with the tail of current_text
                            nt_slice = next_text
                            cur_tail = current_text[-220:]
                            for ov_len in range(min(200, len(cur_tail), len(next_text)), 29, -10):
                                if cur_tail.endswith(next_text[:ov_len]):
                                    nt_slice = next_text[ov_len:].lstrip()
                                    break
                            if nt_slice:
                                expanded_parts.append(f"[Đoạn sau]: {nt_slice[:200]}...")
                except Exception as e:
                    logger.debug(f"[RAGVectorStore] Could not expand context for chunk {cid}: {e}")

            if expanded_parts:
                item["expandedText"] = "\n\n".join(expanded_parts)
            else:
                item["expandedText"] = current_text
            item["contextExpanded"] = True

        return chunks

    def _safe_collection_count(self) -> int:
        try:
            with self._chroma_lock:
                return int(self.collection.count() or 0)
        except Exception:
            return 0

    def _safe_collection_query(
        self,
        query_embeddings: List[List[float]],
        n_results: int,
        where_filter: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Thread-safe ChromaDB query guarded against empty/small collections & NotEnoughElementsException."""
        with self._chroma_lock:
            total_count = int(self.collection.count() or 0)
            if total_count <= 0:
                return dict(_EMPTY_CHROMA_QUERY)
            safe_k = max(1, min(int(n_results), total_count))
            try:
                return self.collection.query(
                    query_embeddings=query_embeddings,
                    n_results=safe_k,
                    where=where_filter,
                )
            except Exception as query_err:
                if where_filter is not None:
                    try:
                        matched = self.collection.get(where=where_filter, include=[])
                        matched_count = len((matched or {}).get("ids") or [])
                        if matched_count <= 0:
                            return dict(_EMPTY_CHROMA_QUERY)
                        retry_k = max(1, min(safe_k, matched_count))
                        return self.collection.query(
                            query_embeddings=query_embeddings,
                            n_results=retry_k,
                            where=where_filter,
                        )
                    except Exception as retry_err:
                        logger.warning("[RAGVectorStore] Filtered query fallback failed: %s", retry_err)
                        return dict(_EMPTY_CHROMA_QUERY)
                logger.warning("[RAGVectorStore] Query fallback triggered (n_results=%s, total=%s): %s", safe_k, total_count, query_err)
                return dict(_EMPTY_CHROMA_QUERY)

    def _record_query_metrics(self, metrics: Dict[str, Any]) -> None:
        self._last_metrics_tls.metrics = metrics
        self._last_global_metrics = metrics

    @staticmethod
    def _build_document_where(
        document_id: Optional[str] = None,
        document_ids: Optional[List[str]] = None,
    ) -> Optional[Dict[str, Any]]:
        if document_id:
            return {"document_id": document_id}
        cleaned = sorted({str(d).strip() for d in (document_ids or []) if str(d or "").strip()})
        if len(cleaned) == 1:
            return {"document_id": cleaned[0]}
        if len(cleaned) > 1:
            return {"document_id": {"$in": cleaned}}
        return None

    def _query_single_chapter(
        self,
        query_embeddings: List[List[float]],
        chapter: str,
        document_id: Optional[str],
        top_k: int,
        query_text: Optional[str] = None,
        document_ids: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Truy vấn Top-K vector của một chương cụ thể (phục vụ chạy song song trong worker thread)"""
        conds: List[Dict[str, Any]] = [{"chapter": chapter}]
        doc_filter = self._build_document_where(document_id=document_id, document_ids=document_ids)
        if doc_filter:
            conds.append(doc_filter)

        where_filter = conds[0] if len(conds) == 1 else {"$and": conds}

        try:
            fetch_k = max(top_k * 2, 6)
            results = self._safe_collection_query(
                query_embeddings=query_embeddings,
                n_results=fetch_k,
                where_filter=where_filter,
            )
            candidates = self._format_raw_results(results, query_text=query_text)
            return candidates[:top_k]
        except Exception as e:
            logger.warning(f"[RAGVectorStore] Error in chapter query for '{chapter}': {e}")
            return []

