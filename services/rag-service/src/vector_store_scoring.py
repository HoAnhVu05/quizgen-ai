# -*- coding: utf-8 -*-
"""Lexical scoring and ChromaDB shared lock constants for RAGVectorStore."""

from __future__ import annotations

import re
import threading
from typing import Any, Dict, List

# Shared re-entrant lock protecting all ChromaDB PersistentClient/collection SQLite & HNSW I/O
_CHROMA_IO_LOCK = threading.RLock()
CHROMA_IO_LOCK = _CHROMA_IO_LOCK

_EMPTY_CHROMA_QUERY: Dict[str, Any] = {
    "ids": [[]],
    "documents": [[]],
    "metadatas": [[]],
    "distances": [[]],
}


class LexicalScorer:
    """
    Bộ chấm điểm trùng khớp từ vựng học thuật (Academic Lexical & BM25-style Scorer):
    - Nhận diện từ vựng cốt lõi tiếng Việt và thuật ngữ chuyên ngành.
    - Phát hiện và ưu tiên từ viết tắt in hoa (PED, GDP, CPI, VC, TR...).
    - Bảo toàn và nhận diện công thức toán học dạng LaTeX ($...$).
    - Thưởng điểm cho so khớp cụm từ chính xác (Exact phrase bonus).
    """

    @classmethod
    def tokenize(cls, text: str) -> List[str]:
        cleaned = re.sub(r"[^\w\s\$\%\-\+\/\=\_]", " ", text.lower())
        return [w.strip() for w in cleaned.split() if len(w.strip()) > 1]

    @classmethod
    def extract_acronyms_and_formulas(cls, text: str) -> List[str]:
        acronyms = re.findall(r"\b[A-Z]{2,}\b", text)
        formulas = re.findall(r"\$[^\$]+\$", text)
        # [SCRUM-99] Nhận diện đa dạng công thức LaTeX và từ khóa toán học
        latex_blocks = re.findall(r"\$\$.*?\$\$|\\\[.*?\\\]|\\\(.*?\\\)", text, re.DOTALL)
        math_keywords = re.findall(r"\\[a-zA-Z]+", text)
        return [a.lower() for a in acronyms] + [f.lower() for f in formulas] + [b.lower() for b in latex_blocks] + [k.lower() for k in math_keywords]

    @classmethod
    def compute_lexical_score(cls, query: str, document_text: str) -> float:
        q_tokens = cls.tokenize(query)
        if not q_tokens:
            return 0.0

        doc_lower = document_text.lower()
        doc_tokens = set(cls.tokenize(doc_lower))

        # 1. Tỷ lệ trùng khớp từ vựng cơ bản
        matched_tokens = [t for t in q_tokens if t in doc_tokens]
        base_overlap = len(matched_tokens) / len(q_tokens)

        # 2. Thưởng cụm từ chính xác (Exact phrase match bonus)
        phrase_bonus = 0.0
        cleaned_query = query.strip().lower()
        if len(cleaned_query) > 5 and cleaned_query in doc_lower:
            phrase_bonus = 0.25

        # 3. Ưu tiên thuật ngữ viết tắt và ký hiệu công thức
        specials = cls.extract_acronyms_and_formulas(query)
        special_bonus = 0.0
        if specials:
            matched_specials = [s for s in specials if s in doc_lower]
            special_bonus = 0.25 * (len(matched_specials) / len(specials))

        raw_score = (0.5 * base_overlap) + phrase_bonus + special_bonus
        return min(1.0, max(0.0, raw_score))

