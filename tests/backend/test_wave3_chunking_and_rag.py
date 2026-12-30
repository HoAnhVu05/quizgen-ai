# -*- coding: utf-8 -*-
"""Wave 3 regression tests: chunker ALL-CAPS VN regex, boundary lookup, overlap label, 2-phase indexing, RAG scoring/expand/cache."""

from __future__ import annotations

import importlib
import sys
import types
import unicodedata
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parents[2]
DOC_SRC = REPO_ROOT / "services" / "document-service" / "src"
RAG_SRC = REPO_ROOT / "services" / "rag-service" / "src"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _load_pkg(pkg_name: str, src_dir: Path):
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)
    pkg = types.ModuleType(pkg_name)
    pkg.__path__ = [str(src_dir)]
    sys.modules[pkg_name] = pkg
    return pkg


def _cleanup_pkg(pkg_name: str):
    for k in list(sys.modules.keys()):
        if k == pkg_name or k.startswith(f"{pkg_name}."):
            sys.modules.pop(k, None)


class TestWave3ChunkingAndRag(unittest.TestCase):
    def test_all_caps_vietnamese_chapters_and_boundary_lookup(self):
        pkg_name = "doc_w3_chunk_test"
        _load_pkg(pkg_name, DOC_SRC)
        try:
            cmod = importlib.import_module(f"{pkg_name}.chunker")
            self.assertTrue(cmod.TextChunker.FORMAL_CHAPTER_REGEX.search("CHƯƠNG 1 TỔNG QUAN HỆ THỐNG"))
            self.assertTrue(cmod.TextChunker.FORMAL_CHAPTER_REGEX.search("BÀI 2: CẤU TRÚC DỮ LIỆU"))
            self.assertTrue(cmod.TextChunker.FORMAL_CHAPTER_REGEX.search("PHẦN I CƠ SỞ LÝ THUYẾT"))
            self.assertTrue(cmod.TextChunker.FORMAL_CHAPTER_REGEX.search("CHAPTER 3: ALGORITHMS"))

            # Multi-page document where a separator \n\n boundary must never jump to the last page (page 3)
            p1_body = "CHƯƠNG 1: GIỚI THIỆU\n" + ("Đây là đoạn văn học thuật số một để kiểm tra ranh giới trang. " * 26)
            p2_body = "CHƯƠNG 2: PHÂN TÍCH\n" + ("Nội dung của chương hai nằm trên trang thứ hai của giáo trình. " * 26)
            p3_body = "CHƯƠNG 3: KẾT LUẬN\n" + ("Kết luận tổng hợp của chương ba trên trang cuối cùng sách. " * 26)
            pages = [
                {"page_number": 1, "text": p1_body, "images": []},
                {"page_number": 2, "text": p2_body, "images": []},
                {"page_number": 3, "text": p3_body, "images": []},
            ]
            chunks, chapters = cmod.TextChunker.chunk_by_semantic_blocks(pages, "tb-w3", max_chunk_chars=1500, min_chunk_chars=150, overlap=200)
            self.assertGreaterEqual(len(chapters), 3)
            self.assertEqual(chunks[0]["page_number"], 1)
            self.assertIn("CHƯƠNG 1", chunks[0]["chapter"].upper())
            # Second chunk (starting in page 2 even with overlap rewind) must NOT jump to page 3 or stay mislabeled as page 1
            ch2_chunks = [c for c in chunks if "CHƯƠNG 2" in c["chapter"].upper()]
            self.assertTrue(len(ch2_chunks) >= 1)
            self.assertTrue(all(c["page_number"] == 2 for c in ch2_chunks))
        finally:
            _cleanup_pkg(pkg_name)

    def test_short_tail_merged_instead_of_dropped(self):
        pkg_name = "doc_w3_tail_test"
        _load_pkg(pkg_name, DOC_SRC)
        try:
            cmod = importlib.import_module(f"{pkg_name}.chunker")
            pages = [{
                "page_number": 1,
                "text": "CHƯƠNG 1: TOÁN\n" + ("Nội dung chính dài đầy đủ để tạo chunk đầu tiên. " * 32) + "\nKết luận ngắn cuối chương.",
                "images": [],
            }]
            chunks, _ = cmod.TextChunker.chunk_by_semantic_blocks(pages, "tb-tail", max_chunk_chars=1500, min_chunk_chars=150, overlap=100)
            self.assertIn("Kết luận ngắn cuối chương.", "\n".join(c["text"] for c in chunks))
        finally:
            _cleanup_pkg(pkg_name)

    def test_pipeline_uses_two_phase_indexing_and_doc_name(self):
        src = (DOC_SRC / "pipeline_stage_index.py").read_text(encoding="utf-8")
        self.assertIn('"replace_existing": False', src)
        self.assertIn('/prune-except', src)
        self.assertIn('"document_name": filename', src)

        reproc_src = (DOC_SRC / "doc_reprocess_sync.py").read_text(encoding="utf-8")
        self.assertIn('"replace_existing": False', reproc_src)
        self.assertIn('/prune-except', reproc_src)

    def test_rag_lexical_scorer_nfc_and_acronym_boundary(self):
        pkg_name = "rag_w3_lex_test"
        _load_pkg(pkg_name, RAG_SRC)
        try:
            sc = importlib.import_module(f"{pkg_name}.vector_store_scoring").LexicalScorer
            q_nfd = unicodedata.normalize("NFD", "AI học máy")
            doc_nfc_no_ai = unicodedata.normalize("NFC", "Đây là tài liệu bài giảng về học máy.")
            doc_nfc_with_ai = unicodedata.normalize("NFC", "Đây là tài liệu về AI và học máy.")
            score_no_ai = sc.compute_lexical_score(q_nfd, doc_nfc_no_ai)
            score_with_ai = sc.compute_lexical_score(q_nfd, doc_nfc_with_ai)
            # "AI" must NOT falsely match inside "tài"/"bài"
            self.assertGreater(score_with_ai, score_no_ai)
            # Display math must not shatter into empty inline matches
            extracted = sc.extract_acronyms_and_formulas("Tính $$a^2+b^2=c^2$$ và $x+1$")
            self.assertTrue(any("$$a^2+b^2=c^2$$" in x for x in extracted))
            self.assertTrue(any("$x+1$" in x for x in extracted))
        finally:
            _cleanup_pkg(pkg_name)

    def test_rag_expand_context_uses_prev_tail_and_lru_cache_cap(self):
        pkg_name = "rag_w3_exp_test"
        _load_pkg(pkg_name, RAG_SRC)
        try:
            qmod = importlib.import_module(f"{pkg_name}.vector_store_query")
            cmod = importlib.import_module(f"{pkg_name}.cache")

            class _DummyStore(qmod._RAGVectorStoreQueryMixin):
                def __init__(self):
                    import threading
                    self._chroma_lock = threading.RLock()
                    self.collection = MagicMock()
                    self.collection.get.return_value = {
                        "ids": ["c1", "c2", "c3"],
                        "documents": [
                            "HEAD_SENTINEL_" + ("x" * 260) + "TAIL_SENTINEL",
                            "CURRENT_BODY " + ("y" * 60) + "SHARED_OVERLAP_TEXT_BLOCK_1234567890",
                            "SHARED_OVERLAP_TEXT_BLOCK_1234567890 NEXT_UNIQUE_CONTENT",
                        ],
                        "metadatas": [
                            {"document_id": "tb-1", "page_number": 1, "chunk_index": 0},
                            {"document_id": "tb-1", "page_number": 2, "chunk_index": 1},
                            {"document_id": "tb-1", "page_number": 2, "chunk_index": 2},
                        ],
                    }

            st = _DummyStore()
            out = st._expand_chunk_contexts("tb-1", [{"chunkId": "c2", "pageNumber": 2, "text": st.collection.get.return_value["documents"][1], "metadata": {"document_id": "tb-1", "page_number": 2}}])
            exp = out[0]["expandedText"]
            self.assertIn("TAIL_SENTINEL", exp)
            self.assertNotIn("HEAD_SENTINEL", exp)
            self.assertIn("NEXT_UNIQUE_CONTENT", exp)

            # LRU memory cache cap + clear_document_cache must preserve task:upload:progress
            rc = cmod.RedisCacheClient()
            rc.is_connected = False
            rc.client = None
            with patch.object(cmod, "_MAX_MEM_CACHE_ENTRIES", 5):
                for i in range(10):
                    rc._mem_set(f"k-{i}", f"v-{i}", ttl=60)
                self.assertLessEqual(len(rc._memory_store), 5)
            rc._mem_set("task:upload:progress:tb-1", {"progress": 88}, ttl=60)
            rc._mem_set("rag:query:tb-1:abc", {"contexts": []}, ttl=60)
            rc.clear_document_cache("tb-1")
            self.assertIsNotNone(rc._mem_get("task:upload:progress:tb-1"))
            self.assertIsNone(rc._mem_get("rag:query:tb-1:abc"))
        finally:
            _cleanup_pkg(pkg_name)

    def test_doc_media_internal_any_token_keeps_vietnamese_tokens(self):
        src = (DOC_SRC / "routers" / "doc_media_internal.py").read_text(encoding="utf-8")
        self.assertIn("orig_toks", src)
        self.assertIn("set(orig_toks + q_tokens)", src)


if __name__ == "__main__":
    unittest.main()
