# -*- coding: utf-8 -*-
"""Lexical scoring and ChromaDB shared lock constants for RAGVectorStore."""

from __future__ import annotations

import re
import threading
import unicodedata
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
    - Chuẩn hóa Unicode NFC (tránh vỡ dấu tiếng Việt NFD).
    - Khớp ranh giới từ cho từ viết tắt (ví dụ "AI" không khớp nhầm "tài"/"bài").
    - Bảo toàn và nhận diện công thức toán học dạng LaTeX ($...$, $$...$$).
    - Thưởng điểm cho so khớp cụm từ chính xác (Exact phrase bonus).
    """

    @staticmethod
    def _nfc_lower(text: str) -> str:
        return unicodedata.normalize("NFC", str(text or "")).lower()

    @classmethod
    def tokenize(cls, text: str) -> List[str]:
        norm = cls._nfc_lower(text)
        cleaned = re.sub(r"[^\w\s\$\%\-\+\/\=\_]", " ", norm)
        return [w.strip() for w in cleaned.split() if len(w.strip()) > 1]

    @classmethod
    def extract_acronyms_and_formulas(cls, text: str) -> List[str]:
        norm = unicodedata.normalize("NFC", str(text or ""))
        acronyms = re.findall(r"(?<![\w])[A-Z]{2,}(?![\w])", norm)
        display_blocks = re.findall(r"\$\$.*?\$\$|\\\[.*?\\\]|\\\(.*?\\\)", norm, re.DOTALL)
        stripped_for_inline = re.sub(r"\$\$.*?\$\$", " ", norm, flags=re.DOTALL)
        inline_formulas = re.findall(r"(?<!\$)\$[^$\n]+\$(?!\$)", stripped_for_inline)
        math_keywords = re.findall(r"\\[a-zA-Z]+", norm)
        return (
            [a.lower() for a in acronyms]
            + [f.lower() for f in inline_formulas]
            + [b.lower() for b in display_blocks]
            + [k.lower() for k in math_keywords]
        )

    @classmethod
    def compute_lexical_score(cls, query: str, document_text: str) -> float:
        q_tokens = cls.tokenize(query)
        if not q_tokens:
            return 0.0

        doc_lower = cls._nfc_lower(document_text)
        doc_tokens = set(cls.tokenize(doc_lower))

        # 1. Tỷ lệ trùng khớp từ vựng cơ bản
        matched_tokens = [t for t in q_tokens if t in doc_tokens]
        base_overlap = len(matched_tokens) / len(q_tokens)

        # 2. Thưởng cụm từ chính xác (Exact phrase match bonus)
        phrase_bonus = 0.0
        cleaned_query = cls._nfc_lower(query).strip()
        if len(cleaned_query) > 5 and cleaned_query in doc_lower:
            phrase_bonus = 0.25

        # 3. Ưu tiên thuật ngữ viết tắt (khớp ranh giới từ) và ký hiệu công thức
        specials = cls.extract_acronyms_and_formulas(query)
        special_bonus = 0.0
        if specials:
            matched_specials = []
            for s in specials:
                if s.isalpha() and s.isascii():
                    if re.search(rf"(?<![\w]){re.escape(s)}(?![\w])", doc_lower):
                        matched_specials.append(s)
                elif s in doc_lower:
                    matched_specials.append(s)
            special_bonus = 0.25 * (len(matched_specials) / len(specials))

        raw_score = (0.5 * base_overlap) + phrase_bonus + special_bonus
        return min(1.0, max(0.0, raw_score))

