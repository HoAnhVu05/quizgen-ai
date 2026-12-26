# -*- coding: utf-8 -*-
"""
SimHash 64-bit & Shingle Fingerprint (v2: Containment + Jaccard + SimHash):
- SHA-256 chỉ bắt trùng tuyệt đối 100% byte.
- Định dạng shingle v2 lưu `{"v": 2, "total": N, "hashes": [...]}` (tương thích ngược với list v1 cũ),
  dùng ngưỡng cắt chung `M = min(max(S_A), max(S_B))` để ước lượng chính xác không thiên lệch cả:
  * **Containment (%)**: bắt trúng tài liệu 2/3/4 trang được thêm 1 trang mới.
  * **Jaccard (%)**: đo độ giống toàn cục.
  * **SimHash 64-bit (%)**: chống lách bằng thay đổi nhỏ / đổi định dạng DOCX -> PDF.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from typing import Any, Dict, List, Optional, Set, Tuple

_PUNCT_SPACE_RE = re.compile(r"[^\w\u00C0-\u024F\u1E00-\u1EFF\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF\u0400-\u04FF]+")
_WS_RE = re.compile(r"\s+")

MIN_FINGERPRINT_CHARS = 150
MIN_SHINGLE_COUNT = 8
DEFAULT_MAX_SHINGLES = 512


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
        return [" ".join(words[i:i + 4]) for i in range(len(words) - 3)]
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
    if len(norm) < MIN_FINGERPRINT_CHARS:
        return ""
    tokens = _extract_shingle_tokens(norm)
    if len(tokens) < MIN_SHINGLE_COUNT:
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


def compute_shingle_digest(text: str, max_shingles: int = DEFAULT_MAX_SHINGLES) -> str:
    """
    Rút mẫu Bottom-K (mặc định 512 hash 48-bit nhỏ nhất) ở định dạng v2 có lưu `total`
    để đo chính xác Containment & Jaccard không thiên lệch khi một tài liệu dài hơn tài liệu kia.
    """
    norm = normalize_text_for_fingerprint(text)
    if len(norm) < MIN_FINGERPRINT_CHARS:
        return ""
    tokens = _extract_shingle_tokens(norm)
    if len(tokens) < MIN_SHINGLE_COUNT:
        return ""
    all_unique = sorted({_hash64(t) & 0xFFFFFFFFFFFF for t in tokens})
    if len(all_unique) < MIN_SHINGLE_COUNT:
        return ""
    cap = max(MIN_SHINGLE_COUNT, int(max_shingles or DEFAULT_MAX_SHINGLES))
    return json.dumps({"v": 2, "total": len(all_unique), "hashes": all_unique[:cap]})


def build_text_fingerprint(text: str) -> Dict[str, str]:
    norm = normalize_text_for_fingerprint(text)
    if len(norm) < MIN_FINGERPRINT_CHARS:
        return {"simhash": "", "shingles": ""}
    return {
        "simhash": compute_simhash64(text),
        "shingles": compute_shingle_digest(text),
    }


def _parse_shingle_payload(raw_json: str) -> Tuple[Set[int], int, bool]:
    """Trả `(hashes, total_unique, is_capped)`; tương thích ngược cả v1 (list) lẫn v2 (dict)."""
    if not raw_json:
        return set(), 0, False
    try:
        parsed = json.loads(raw_json)
    except Exception:
        return set(), 0, False
    if isinstance(parsed, dict) and isinstance(parsed.get("hashes"), list):
        hashes = {int(x) for x in parsed["hashes"] if isinstance(x, (int, float))}
        total = int(parsed.get("total") or len(hashes))
        is_capped = total > len(hashes)
        return hashes, total, is_capped
    if isinstance(parsed, list):
        hashes = {int(x) for x in parsed if isinstance(x, (int, float))}
        # v1 dùng cap 128 phần tử; nếu đúng >= 128 coi như đã bị cắt mẫu
        is_capped = len(hashes) >= 128
        return hashes, len(hashes), is_capped
    return set(), 0, False


def simhash_similarity_pct(hex_a: str, hex_b: str) -> float:
    if not hex_a or not hex_b or len(hex_a) != 16 or len(hex_b) != 16:
        return 0.0
    try:
        xor_val = int(hex_a, 16) ^ int(hex_b, 16)
    except ValueError:
        return 0.0
    dist = bin(xor_val).count("1")
    return round(100.0 * (64 - dist) / 64.0, 2)


def compute_shingle_metrics(json_a: str, json_b: str) -> Tuple[float, float]:
    """
    Trả `(containment_pct, jaccard_pct)` bằng ngưỡng cắt chung `M = min(max(S_A), max(S_B))`
    khi ít nhất một bên đã bị cắt Bottom-K, hoặc tính chính xác trên toàn bộ tập nếu cả hai chưa bị cắt.
    """
    set_a, _total_a, cap_a = _parse_shingle_payload(json_a)
    set_b, _total_b, cap_b = _parse_shingle_payload(json_b)
    if len(set_a) < MIN_SHINGLE_COUNT or len(set_b) < MIN_SHINGLE_COUNT:
        return 0.0, 0.0

    if not cap_a and not cap_b:
        eff_a, eff_b = set_a, set_b
    else:
        max_a = max(set_a)
        max_b = max(set_b)
        if cap_a and cap_b:
            cutoff = min(max_a, max_b)
        elif cap_a:
            cutoff = max_a
        else:
            cutoff = max_b
        eff_a = {h for h in set_a if h <= cutoff}
        eff_b = {h for h in set_b if h <= cutoff}

    if min(len(eff_a), len(eff_b)) < MIN_SHINGLE_COUNT:
        return 0.0, 0.0

    inter = len(eff_a & eff_b)
    union = len(eff_a | eff_b)
    containment = round(100.0 * inter / max(1, min(len(eff_a), len(eff_b))), 2)
    jaccard = round(100.0 * inter / max(1, union), 2)
    return containment, jaccard


def shingle_overlap_pct(json_a: str, json_b: str) -> float:
    """Giữ tương thích ngược: trả Containment (%) giữa 2 tập shingle."""
    containment, _jaccard = compute_shingle_metrics(json_a, json_b)
    return containment


def compare_text_fingerprints(
    fp_a: Dict[str, Any],
    fp_b: Dict[str, Any],
    *,
    simhash_threshold_pct: float = 85.0,
    shingle_threshold_pct: float = 75.0,
    containment_threshold_pct: float = 70.0,
) -> Dict[str, Any]:
    """So khớp đầy đủ 3 chỉ số (`containment_pct`, `jaccard_pct`, `simhash_pct`) và điểm hiệu dụng."""
    sim_pct = simhash_similarity_pct(str(fp_a.get("simhash") or ""), str(fp_b.get("simhash") or ""))
    cont_pct, jacc_pct = compute_shingle_metrics(str(fp_a.get("shingles") or ""), str(fp_b.get("shingles") or ""))
    eff_pct = round(max(cont_pct, jacc_pct, sim_pct), 2)
    matched = (
        cont_pct >= float(containment_threshold_pct)
        or jacc_pct >= float(shingle_threshold_pct)
        or (sim_pct >= float(simhash_threshold_pct) and cont_pct >= 55.0)
    )
    return {
        "matched": matched,
        "containment_pct": cont_pct,
        "jaccard_pct": jacc_pct,
        "simhash_pct": sim_pct,
        "effective_similarity_pct": eff_pct,
    }


def is_similar_text(
    fp_a: Dict[str, Any],
    fp_b: Dict[str, Any],
    simhash_threshold_pct: float = 85.0,
    shingle_threshold_pct: float = 75.0,
    containment_threshold_pct: Optional[float] = None,
) -> Tuple[bool, float]:
    """Giữ tương thích ngược `(is_match, effective_similarity_pct)` gọi qua `compare_text_fingerprints`."""
    eff_cont = float(containment_threshold_pct) if containment_threshold_pct is not None else float(shingle_threshold_pct)
    res = compare_text_fingerprints(
        fp_a,
        fp_b,
        simhash_threshold_pct=simhash_threshold_pct,
        shingle_threshold_pct=shingle_threshold_pct,
        containment_threshold_pct=eff_cont,
    )
    return bool(res["matched"]), float(res["effective_similarity_pct"])
