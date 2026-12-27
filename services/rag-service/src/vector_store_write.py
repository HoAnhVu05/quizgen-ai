# -*- coding: utf-8 -*-
"""Write/CRUD/snapshot methods mixin for RAGVectorStore."""

from __future__ import annotations

import gc
import logging
import re
import time
from typing import Any, Dict, List, Optional

from .cache import cache
from .vector_store_scoring import _CHROMA_IO_LOCK

logger = logging.getLogger("quizgen.rag.vector_store")


class _RAGVectorStoreWriteMixin:
    def _delete_ids_batched(self, ids: List[str], batch_size: int = 500) -> int:
        if not ids:
            return 0
        deleted = 0
        with self._chroma_lock:
            for start in range(0, len(ids), batch_size):
                sl = ids[start:start + batch_size]
                self.collection.delete(ids=sl)
                deleted += len(sl)
        return deleted

    def _snapshot_records(self, ids: List[str], batch_size: int = 500) -> List[Dict[str, Any]]:
        """Capture existing records prior to overwrite so partial batch failures can roll back safely."""
        snapshots: List[Dict[str, Any]] = []
        if not ids or len(ids) > 2500:
            return snapshots
        with self._chroma_lock:
            for start in range(0, len(ids), batch_size):
                sl = ids[start:start + batch_size]
                found = self.collection.get(ids=sl, include=["documents", "metadatas", "embeddings"])
                f_ids = list((found or {}).get("ids") or [])
                if not f_ids:
                    continue
                snapshots.append({
                    "ids": f_ids,
                    "documents": list((found or {}).get("documents") or []),
                    "metadatas": list((found or {}).get("metadatas") or []),
                    "embeddings": (found or {}).get("embeddings"),
                })
        return snapshots

    def _restore_snapshots(self, newly_added_ids: List[str], snapshots: List[Dict[str, Any]]) -> None:
        try:
            if newly_added_ids:
                self._delete_ids_batched(newly_added_ids)
            with self._chroma_lock:
                for snap in snapshots:
                    kwargs: Dict[str, Any] = {
                        "ids": snap["ids"],
                        "documents": snap["documents"],
                        "metadatas": snap["metadatas"],
                    }
                    embs = snap.get("embeddings")
                    if embs is not None and len(embs) == len(snap["ids"]):
                        kwargs["embeddings"] = embs
                    self.collection.upsert(**kwargs)
        except Exception as rb_err:
            logger.error("[RAGVectorStore] Rollback failed: %s", rb_err)

    def add_chunks(
        self,
        document_id: str,
        chunks: List[Dict[str, Any]],
        replace_existing: bool = False,
        silent_reindex: bool = False,
        chunk_offset: int = 0,
    ) -> int:
        """
        Nạp hoặc cập nhật (upsert) danh sách chunks vào ChromaDB.
        Nếu replace_existing = True, giữ nguyên vector cũ trong khi upsert lô mới và chỉ prune ID dư
        sau khi toàn bộ lô thành công (hoặc rollback nếu có lô thất bại).
        Nếu silent_reindex = True, không ghi đè cache tiến độ upload đang hiển thị cho user.
        """
        prepared = []
        for c in chunks:
            text = c.get("text") or c.get("text_snippet") or ""
            chunk_id = c.get("chunk_id") or c.get("id") or ""
            if not chunk_id or not text.strip():
                continue
            prepared.append({
                "chunk_id": chunk_id,
                "text": text.strip(),
                "page_number": int(c.get("page_number") or c.get("pageNumber") or 1),
                "chapter": c.get("chapter") or "Chương 1: Tổng quan"
            })

        if not prepared:
            return 0

        base_offset = max(0, int(chunk_offset or 0))
        new_id_set = {c["chunk_id"] for c in prepared}
        existing_ids: List[str] = []
        existing_id_set: set = set()
        snapshots: List[Dict[str, Any]] = []

        if replace_existing:
            with self._chroma_lock:
                found = self.collection.get(where={"document_id": document_id}, include=[])
                existing_ids = [str(cid) for cid in ((found or {}).get("ids") or []) if cid]
            existing_id_set = set(existing_ids)
            overlapping_ids = [eid for eid in existing_ids if eid in new_id_set]
            if overlapping_ids:
                snapshots = self._snapshot_records(overlapping_ids)

        batch_size = 48
        total_chunks = len(prepared)
        upserted_ids: List[str] = []

        try:
            for batch_num, i in enumerate(range(0, total_chunks, batch_size)):
                batch_slice = prepared[i:i + batch_size]
                b_ids = [c["chunk_id"] for c in batch_slice]
                b_docs = [c["text"] for c in batch_slice]
                b_metas = [
                    {
                        "document_id": document_id,
                        "page_number": c["page_number"],
                        "chapter": c["chapter"],
                        "chunk_index": base_offset + i + idx,
                        "embedding_model": self.embedding_model_name,
                    }
                    for idx, c in enumerate(batch_slice)
                ]
                if self._embedding_model is not None:
                    b_embeddings = self.embed_texts(b_docs, mode="passage")
                    with self._chroma_lock:
                        self.collection.upsert(
                            ids=b_ids,
                            documents=b_docs,
                            embeddings=b_embeddings,
                            metadatas=b_metas
                        )
                    del b_embeddings
                else:
                    with self._chroma_lock:
                        self.collection.upsert(
                            ids=b_ids,
                            documents=b_docs,
                            metadatas=b_metas
                        )
                upserted_ids.extend(b_ids)
                if batch_num % 4 == 3:
                    gc.collect()

                # Cập nhật vi tiến độ (Micro-Progress) liên tục trừ chế độ nâng cấp nền silent_reindex
                if not silent_reindex:
                    current_done = min(total_chunks, i + len(batch_slice))
                    progress_val = min(98, int(75 + (current_done / total_chunks) * 23))
                    try:
                        cache.set_upload_progress(
                            document_id,
                            progress=progress_val,
                            status="embedding",
                            stage=f"indexing_vectors_{current_done}_{total_chunks}"
                        )
                    except Exception:
                        pass
        except Exception:
            if replace_existing:
                newly_added = [cid for cid in upserted_ids if cid not in existing_id_set]
                self._restore_snapshots(newly_added, snapshots)
            raise

        if replace_existing and existing_ids:
            stale_ids = [eid for eid in existing_ids if eid not in new_id_set]
            if stale_ids:
                self._delete_ids_batched(stale_ids)

        cache.clear_document_cache(document_id)
        with self._embedding_lock:
            self._query_cache.clear()
        return len(prepared)

    def prune_except_chunk_ids(self, document_id: str, keep_chunk_ids: List[str]) -> int:
        """Xóa các vector cũ dư thừa của document_id sau khi upsert xong toàn bộ phiên bản mới (Zero-Downtime Swap)."""
        safe_doc_id = re.sub(r"[\r\n\x00-\x1f\x7f]+", "", str(document_id or ""))
        keep_set = {str(cid) for cid in (keep_chunk_ids or []) if str(cid)}
        deleted_count = 0
        try:
            with self._chroma_lock:
                found = self.collection.get(where={"document_id": document_id}, include=[])
                all_ids = found.get("ids", []) if found else []
                stale_ids = [str(cid) for cid in all_ids if str(cid) not in keep_set]
                if stale_ids:
                    deleted_count = self._delete_ids_batched(stale_ids)
        except Exception as e:
            logger.error("[RAGVectorStore] Error pruning vectors for %s: %s", safe_doc_id, e)
        try:
            cache.clear_document_cache(document_id)
        except Exception:
            pass
        with self._embedding_lock:
            self._query_cache.clear()
        return deleted_count

    def delete_by_document_id(self, document_id: str) -> int:
        """
        Xóa toàn bộ các vector của document_id khỏi ChromaDB và
        làm sạch triệt để bộ nhớ đệm cache (Redis & In-memory).
        """
        safe_doc_id = re.sub(r"[\r\n\x00-\x1f\x7f]+", "", str(document_id or ""))
        deleted_count = 0
        try:
            with self._chroma_lock:
                found = self.collection.get(where={"document_id": document_id}, include=[])
                ids = [str(cid) for cid in (found.get("ids", []) if found else [])]
                if ids:
                    deleted_count = self._delete_ids_batched(ids)
        except Exception as e:
            logger.error("[RAGVectorStore] Error deleting vectors for document %s: %s", safe_doc_id, e)

        try:
            cleared_cache_keys = cache.clear_document_cache(document_id)
            logger.info("[RAGVectorStore] Cleared %s cache keys for document %s", cleared_cache_keys, safe_doc_id)
        except Exception as e:
            logger.warning("[RAGVectorStore] Cache clearing warning for document %s: %s", safe_doc_id, e)

        with self._embedding_lock:
            self._query_cache.clear()

        return deleted_count

    def count_by_document_id(self, document_id: str) -> int:
        """Đếm số lượng vector thuộc về một tài liệu"""
        with self._chroma_lock:
            found = self.collection.get(where={"document_id": document_id}, include=[])
        ids = found.get("ids", []) if found else []
        return len(ids)

    def get_chunks_by_document(self, document_id: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Lấy danh sách các chunk của một tài liệu để phục vụ thanh tra RAG chunks"""
        if limit < 1:
            return []

        with self._chroma_lock:
            found = self.collection.get(
                where={"document_id": document_id},
                include=["documents", "metadatas"],
            )
        ids = found.get("ids", []) if found else []
        documents = found.get("documents", []) if found else []
        metadatas = found.get("metadatas", []) if found else []

        rows = []
        for idx, chunk_id in enumerate(ids):
            metadata = metadatas[idx] if idx < len(metadatas) else {}
            rows.append({
                "chunkId": chunk_id,
                "chunk_id": chunk_id,
                "pageNumber": metadata.get("page_number", 1),
                "page_number": metadata.get("page_number", 1),
                "chapter": metadata.get("chapter", "Không rõ chương"),
                "text": documents[idx] if idx < len(documents) else "",
                "textSnippet": documents[idx] if idx < len(documents) else "",
                "metadata": metadata,
            })
        rows.sort(key=lambda r: (int(r.get("page_number") or 1), int((r.get("metadata") or {}).get("chunk_index", 0) or 0), str(r.get("chunk_id") or "")))
        return rows[:limit]

    def get_chunk_by_id(self, chunk_id: str) -> Optional[Dict[str, Any]]:
        """Lấy chi tiết văn bản chunk theo ID làm minh chứng đối soát ở Review Workspace"""
        with self._chroma_lock:
            res = self.collection.get(ids=[chunk_id], include=["documents", "metadatas"])
        if res and res["ids"] and len(res["ids"]) > 0:
            meta = res["metadatas"][0] if res["metadatas"] else {}
            text = res["documents"][0] if res["documents"] else ""
            return {
                "id": chunk_id,
                "chunkId": chunk_id,
                "pageNumber": meta.get("page_number", 1),
                "chapter": meta.get("chapter", ""),
                "textSnippet": text,
                "text": text,
                "documentId": meta.get("document_id", ""),
                "relevanceScore": 98.0
            }
        return None
