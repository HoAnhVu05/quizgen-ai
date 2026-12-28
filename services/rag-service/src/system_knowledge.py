# -*- coding: utf-8 -*-
"""
QuizGen AI — Full-System Closed-World Knowledge RAG (`system_knowledge_chunks`).

Tự động lập chỉ mục 2 nguồn tri thức chính chủ của toàn hệ thống trên ChromaDB (`rag-service`),
tách biệt hoàn toàn khỏi collection giáo trình (`textbook_chunks`).
"""

from __future__ import annotations

import json
import logging
import os
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from .system_knowledge_builders import (
        _VIET_SYNONYM_MAP,
        _expand_query_terms,
        _infer_doc_screen,
        _resolve_repo_paths,
        _split_markdown_sections,
        _strip_accents,
        build_docs_chunks,
        build_element_chunks,
        build_zone_passports,
        compute_sources_fingerprint,
    )
except ImportError:
    _here = str(Path(__file__).resolve().parent)
    if _here not in sys.path:
        sys.path.insert(0, _here)
    from system_knowledge_builders import (
        _VIET_SYNONYM_MAP,
        _expand_query_terms,
        _infer_doc_screen,
        _resolve_repo_paths,
        _split_markdown_sections,
        _strip_accents,
        build_docs_chunks,
        build_element_chunks,
        build_zone_passports,
        compute_sources_fingerprint,
    )

logger = logging.getLogger("quizgen.rag.system_knowledge")

SYSTEM_COLLECTION_NAME = os.getenv("RAG_SYSTEM_COLLECTION", "system_knowledge_chunks")
_STATE_FILE_DEFAULT = os.getenv("SYSTEM_KNOWLEDGE_STATE_FILE", "./data/system_knowledge_state.json")


class SystemKnowledgeStore:
    """Kho vector tri thức toàn hệ thống dùng chung ONNX Embedding với `RAGVectorStore`."""

    def __init__(self, rag_store: Any, collection_name: str = SYSTEM_COLLECTION_NAME):
        self.rag_store = rag_store
        self.collection_name = collection_name
        self._sync_lock = threading.Lock()
        chroma_lock = getattr(rag_store, "_chroma_lock", None)
        if chroma_lock is None:
            try:
                from .vector_store import CHROMA_IO_LOCK
                chroma_lock = CHROMA_IO_LOCK
            except ImportError:
                chroma_lock = threading.RLock()
        self._chroma_lock = chroma_lock

        with self._chroma_lock:
            self.collection = self.rag_store.client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        self._last_state: Dict[str, Any] = self._load_state()

    def _load_state(self) -> Dict[str, Any]:
        try:
            p = Path(_STATE_FILE_DEFAULT)
            if p.is_file():
                return json.loads(p.read_text(encoding="utf-8")) or {}
        except Exception:
            pass
        return {}

    def _save_state(self, state: Dict[str, Any]) -> None:
        self._last_state = state
        try:
            p = Path(_STATE_FILE_DEFAULT)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def sync_from_sources(
        self,
        force: bool = False,
        ui_map_path: Optional[Path] = None,
        docs_dir: Optional[Path] = None,
        readme_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """Đồng bộ toàn bộ Zone Passports + `docs/` vào `system_knowledge_chunks`."""
        with self._sync_lock:
            resolved = _resolve_repo_paths()
            ui_map = ui_map_path or resolved["ui_map"]
            d_dir = docs_dir or resolved["docs_dir"]
            r_file = readme_path or resolved["readme"]

            embedding_model = str(getattr(self.rag_store, "embedding_model_name", "unknown"))
            fp = compute_sources_fingerprint(
                {"ui_map": ui_map, "docs_dir": d_dir, "readme": r_file},
                embedding_model=embedding_model,
            )
            try:
                with self._chroma_lock:
                    existing_count = self.collection.count()
            except Exception:
                existing_count = 0

            if (not force) and existing_count > 0 and self._last_state.get("fingerprint") == fp:
                return {
                    "status": "up_to_date",
                    "collection": self.collection_name,
                    "totalChunks": existing_count,
                    "fingerprint": fp,
                    **self._last_state,
                }

            chunks: List[Dict[str, Any]] = []
            zone_count = 0
            elem_count = 0
            doc_count = 0

            if ui_map and ui_map.is_file():
                z_chunks = build_zone_passports(ui_map)
                chunks.extend(z_chunks)
                zone_count = len(z_chunks)
                e_chunks = build_element_chunks(ui_map)
                chunks.extend(e_chunks)
                elem_count = len(e_chunks)

            doc_chunks = build_docs_chunks(d_dir, r_file)
            chunks.extend(doc_chunks)
            doc_count = len(doc_chunks)

            if not chunks:
                return {
                    "status": "no_sources_found",
                    "collection": self.collection_name,
                    "totalChunks": existing_count,
                }

            batch_size = 64
            for i in range(0, len(chunks), batch_size):
                sl = chunks[i:i + batch_size]
                ids = [c["id"] for c in sl]
                docs = [c["text"] for c in sl]
                metas = [c["metadata"] for c in sl]
                if hasattr(self.rag_store, "embed_texts") and getattr(self.rag_store, "_embedding_model", None) is not None:
                    with self.rag_store._embedding_lock:
                        embs = self.rag_store.embed_texts(docs, mode="passage")
                    with self._chroma_lock:
                        self.collection.upsert(ids=ids, documents=docs, embeddings=embs, metadatas=metas)
                elif getattr(self.rag_store, "_embedding_model", None) is not None:
                    with self.rag_store._embedding_lock:
                        embs = self.rag_store._embedding_model(docs)
                    with self._chroma_lock:
                        self.collection.upsert(ids=ids, documents=docs, embeddings=embs, metadatas=metas)
                else:
                    with self._chroma_lock:
                        self.collection.upsert(ids=ids, documents=docs, metadatas=metas)

            new_id_set = {c["id"] for c in chunks}
            try:
                with self._chroma_lock:
                    old = self.collection.get(include=[])
                    old_ids = old.get("ids") or []
                    stale_ids = [oid for oid in old_ids if oid not in new_id_set]
                    if stale_ids:
                        for i in range(0, len(stale_ids), 256):
                            self.collection.delete(ids=stale_ids[i:i + 256])
            except Exception as del_err:
                logger.warning("[SystemKnowledgeStore] Prune stale IDs warning: %s", del_err)

            source_files = sorted({str(c["metadata"].get("source_file") or "") for c in chunks if c["metadata"].get("source_file")})
            state = {
                "status": "synced",
                "collection": self.collection_name,
                "totalChunks": len(chunks),
                "zonePassportChunks": zone_count,
                "uiElementChunks": elem_count,
                "productDocChunks": doc_count,
                "sourceFilesCount": len(source_files),
                "embeddingModel": embedding_model,
                "fingerprint": fp,
                "lastSyncAt": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
            }
            self._save_state(state)
            logger.info(
                "[SystemKnowledgeStore] Synced %s chunks (%s zone passports, %s UI elements, %s doc chunks, model=%s).",
                len(chunks),
                zone_count,
                elem_count,
                doc_count,
                embedding_model,
            )
            return state

    def query_knowledge(
        self,
        query_text: str,
        top_k: int = 5,
        screen: Optional[str] = None,
        doc_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Hybrid Search trên `system_knowledge_chunks` (Dense Cosine + Accent-Free Lexical + Synonym Boost)."""
        clean_q = (query_text or "").strip()
        if not clean_q or top_k < 1:
            return []

        try:
            with self._chroma_lock:
                total = self.collection.count()
        except Exception:
            total = 0
        if total == 0:
            self.sync_from_sources(force=False)
            try:
                with self._chroma_lock:
                    total = self.collection.count()
            except Exception:
                total = 0
        if total <= 0:
            return []

        req_doc_type = (doc_type or "").strip()
        if req_doc_type:
            where_filter: Optional[Dict[str, Any]] = {"doc_type": req_doc_type}
        else:
            where_filter = {"doc_type": {"$in": ["zone_passport", "product_doc"]}}

        desired_k = max(top_k * 5, 45) if req_doc_type == "ui_element" else max(top_k * 4, 24)
        q_embs = self.rag_store.embed_query(clean_q)
        raw: Dict[str, Any] = {}
        try:
            with self._chroma_lock:
                cur_total = int(self.collection.count() or 0)
                if cur_total <= 0:
                    return []
                fetch_k = max(1, min(cur_total, desired_k))
                try:
                    raw = self.collection.query(
                        query_embeddings=q_embs,
                        n_results=fetch_k,
                        where=where_filter,
                        include=["documents", "metadatas", "distances"],
                    )
                except Exception:
                    matched = self.collection.get(where=where_filter, include=[])
                    matched_count = len((matched or {}).get("ids") or [])
                    if matched_count <= 0:
                        return []
                    raw = self.collection.query(
                        query_embeddings=q_embs,
                        n_results=max(1, min(fetch_k, matched_count)),
                        where=where_filter,
                        include=["documents", "metadatas", "distances"],
                    )
        except Exception as q_err:
            logger.warning("[SystemKnowledgeStore] Query warning: %s", q_err)
            return []

        ids = (raw.get("ids") or [[]])[0] or []
        docs = (raw.get("documents") or [[]])[0] or []
        metas = (raw.get("metadatas") or [[]])[0] or []
        dists = (raw.get("distances") or [[]])[0] or []

        q_terms = _expand_query_terms(clean_q)
        q_norm = _strip_accents(clean_q)
        scr_filter = (screen or "").strip().lower()

        scored: List[Dict[str, Any]] = []
        for idx, cid in enumerate(ids):
            text = (docs[idx] or "") if idx < len(docs) else ""
            meta = (metas[idx] or {}) if idx < len(metas) else {}
            raw_dist = dists[idx] if idx < len(dists) else None
            dist = float(raw_dist) if raw_dist is not None else 0.35
            dense_sim = max(0.0, 1.0 - dist)

            text_norm = _strip_accents(f"{meta.get('zone', '')} {meta.get('element_id', '')} {meta.get('heading', '')} {text}")
            if q_terms:
                hit_count = sum(1 for t in q_terms if t in text_norm)
                lex_score = min(1.0, (hit_count / len(q_terms)) + (0.25 if q_norm and q_norm in text_norm else 0.0))
            else:
                lex_score = 0.0

            screen_bonus = 0.08 if scr_filter and str(meta.get("screen") or "").lower() == scr_filter else 0.0
            if meta.get("doc_type") == "ui_element":
                hybrid = min(1.0, (0.65 * dense_sim) + (0.35 * lex_score) + screen_bonus)
            else:
                zone_bonus = 0.04 if meta.get("doc_type") == "zone_passport" and hit_count_gt0(q_terms, text_norm) else 0.0
                hybrid = min(1.0, (0.62 * dense_sim) + (0.38 * lex_score) + screen_bonus + zone_bonus)

            item: Dict[str, Any] = {
                "chunkId": cid,
                "docType": meta.get("doc_type", "product_doc"),
                "screen": meta.get("screen", ""),
                "zone": meta.get("zone", ""),
                "sourceFile": meta.get("source_file", ""),
                "heading": meta.get("heading", ""),
                "relevanceScore": round(hybrid * 100, 2),
                "denseScore": round(dense_sim * 100, 2),
                "lexicalScore": round(lex_score * 100, 2),
                "text": text,
            }
            if meta.get("element_id"):
                item["elementId"] = meta.get("element_id", "")
                item["elementType"] = meta.get("element_type", "")
                item["parentZone"] = meta.get("parent_zone", "")
                item["openTriggerId"] = meta.get("open_trigger_id", "")
                item["inputMode"] = meta.get("input_mode", "")
            scored.append(item)

        scored.sort(key=lambda x: x["relevanceScore"], reverse=True)
        return scored[:top_k]

    def get_stats(self) -> Dict[str, Any]:
        try:
            with self._chroma_lock:
                count = self.collection.count()
        except Exception:
            count = 0
        return {
            "collection": self.collection_name,
            "totalChunks": count,
            "zonePassportChunks": self._last_state.get("zonePassportChunks", 0),
            "uiElementChunks": self._last_state.get("uiElementChunks", 0),
            "productDocChunks": self._last_state.get("productDocChunks", 0),
            "sourceFilesCount": self._last_state.get("sourceFilesCount", 0),
            "embeddingModel": self._last_state.get("embeddingModel", getattr(self.rag_store, "embedding_model_name", "unknown")),
            "fingerprint": self._last_state.get("fingerprint", ""),
            "lastSyncAt": self._last_state.get("lastSyncAt"),
        }


def hit_count_gt0(terms: List[str], haystack: str) -> bool:
    return any(t in haystack for t in terms)


__all__ = [
    "SYSTEM_COLLECTION_NAME",
    "SystemKnowledgeStore",
    "_VIET_SYNONYM_MAP",
    "_expand_query_terms",
    "_infer_doc_screen",
    "_resolve_repo_paths",
    "_split_markdown_sections",
    "_strip_accents",
    "build_docs_chunks",
    "build_element_chunks",
    "build_zone_passports",
    "compute_sources_fingerprint",
    "hit_count_gt0",
]
