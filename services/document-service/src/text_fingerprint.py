# -*- coding: utf-8 -*-
"""
SimHash 64-bit & Shingle Fingerprint cho tài liệu văn bản:
- SHA-256 chỉ bắt trùng tuyệt đối 100% byte.
- SimHash 64-bit (>= 85%) + Shingle Overlap (>= 75%) giúp nhận biết:
  1) File vi phạm bị sửa lặt vặt đối phó up lại (chỉ phạt nặng nếu tái thẩm định ONNX/Gemini vẫn FAIL).
  2) Bản giáo trình cải tiến gần giống sách đã có để gợi ý nối vào Đời sách (Lineage).
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from typing import Any, Dict, List, Set, Tuple

_PUNCT_SPACE_RE = re.compile(r"[^\w\u00C0-\u024F\u1E00-\u1EFF\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF\u0400-\u04FF]+")
_WS_RE = re.compile(r"\s+")


def normalize_text_for_fingerprint(text: str) -> str:
    """Chuẩn hóa NFKC + chữ thường + bỏ dấu câu để so tương đồng ổn định khi đổi định dạng/khoảng trắng."""
    if not text:
        return ""
    norm = unicodedata.normalize("NFKC", text).lower()
    norm = _PUNCT_SPACE_RE.sub(" ", norm)
    return _WS_RE.sub(" ", norm).strip()


def _extract_shingle_tokens(norm_text: str) -> List[str]:
    if not norm_text or len(norm_text) < 40:
        return []
    words = norm_text.split(" ")
    if len(words) >= 12:
        # 4-word shingles cho ngôn ngữ tách từ bởi khoảng trắng
        shingles = [" ".join(words[i:i + 4]) for i in range(len(words) - 3)]
        return shingles
    # Fallback cho văn bản CJK không có khoảng trắng giữa các từ
    compact = norm_text.replace(" ", "")
    if len(compact) < 20:
        return []
    return [compact[i:i + 5] for i in range(0, len(compact) - 4, 2)]


def _hash64(token: str) -> int:
    digest = hashlib.blake2b(token.encode("utf-8", errors="ignore"), digest_size=8).digest()
    return int.from_bytes(digest, "big", signed=False)


def compute_simhash64(text: str) -> str:
    """Tính chuỗi hex 16 ký tự biểu diễn SimHash 64-bit; trả rỗng nếu văn bản quá ngắn."""
    norm = normalize_text_for_fingerprint(text)
    tokens = _extract_shingle_tokens(norm)
    if len(tokens) < 8:
        return ""

    bits = [0] * 64
    for tok in tokens:
        h = _hash64(tok)
        for b in range(64):
            if (h >> b) & 1:
                bits[b] += 1
            else:
                bits[b] -= 1

    out = 0
    for b in range(64):
        if bits[b] > 0:
            out |= (1 << b)
    return f"{out:016x}"


def compute_shingle_digest(text: str, max_shingles: int = 128) -> str:
    """Rút mẫu MinHash-like (tối đa 128 hash nhỏ nhất) để tính tỷ lệ % cụm từ trùng nhau thực tế."""
    norm = normalize_text_for_fingerprint(text)
    tokens = _extract_shingle_tokens(norm)
    if len(tokens) < 8:
        return ""
    unique_hashes = sorted({_hash64(t) & 0xFFFFFFFFFFFF for t in tokens})[:max_shingles]
    return json.dumps(unique_hashes)


def build_text_fingerprint(text: str) -> Dict[str, str]:
    return {
        "simhash": compute_simhash64(text),
        "shingles": compute_shingle_digest(text),
    }


def simhash_similarity_pct(hex_a: str, hex_b: str) -> float:
    if not hex_a or not hex_b or len(hex_a) != 16 or len(hex_b) != 16:
        return 0.0
    try:
        xor_val = int(hex_a, 16) ^ int(hex_b, 16)
    except ValueError:
        return 0.0
    dist = bin(xor_val).count("1")
    return round(100.0 * (64 - dist) / 64.0, 2)


def shingle_overlap_pct(json_a: str, json_b: str) -> float:
    if not json_a or not json_b:
        return 0.0
    try:
        arr_a = set(json.loads(json_a))
        arr_b = set(json.loads(json_b))
    except Exception:
        return 0.0
    if len(arr_a) < 8 or len(arr_b) < 8:
        return 0.0
    inter = len(arr_a & arr_b)
    denom = min(len(arr_a), len(arr_b))
    return round(100.0 * inter / max(1, denom), 2)


def is_similar_text(
    fp_a: Dict[str, Any],
    fp_b: Dict[str, Any],
    simhash_threshold_pct: float = 85.0,
    shingle_threshold_pct: float = 75.0,
) -> Tuple[bool, float]:
    """
    Trả về `(is_match, best_score_pct)` khi SimHash >= 85% HOẶC Shingle Overlap >= 75%.
    Kết hợp cả 2 tránh trùng ngẫu nhiên của SimHash trên tài liệu ngắn và đo chính xác % văn bản sửa đổi.
    """
    sim_pct = simhash_similarity_pct(str(fp_a.get("simhash") or ""), str(fp_b.get("simhash") or ""))
    sh_pct = shingle_overlap_pct(str(fp_a.get("shingles") or ""), str(fp_b.get("shingles") or ""))
    best_pct = max(sim_pct, sh_pct)
    matched = (sim_pct >= simhash_threshold_pct and sh_pct >= 55.0) or (sh_pct >= shingle_threshold_pct)
    return matched, round(best_pct, 2)
