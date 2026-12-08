# -*- coding: utf-8 -*-
"""
Vietnamese Lexical & Script Scorer (Tầng 0 & Tầng 1 của Bộ Lọc Font 4 Tầng).

- Tầng 0 (Language & Script Gate): Tự động nhận diện tài liệu ngoại ngữ
  (Tiếng Anh, Pháp, Đức, CJK, Toán/Code thuần) để BYPASS 100%, không bao giờ
  làm biến dạng từ vựng nước ngoài hay công thức khoa học.
- Tầng 1 (Vietnamese Phonology Validator): Kiểm tra âm vị âm tiết tiếng Việt
  (thanh điệu, tổ hợp vần hợp lệ, ký tự TCVN3/VNI còn sót) ở tốc độ <2ms/trang
  để phát hiện chính xác PDF bị lệch bảng ToUnicode CMap (như HH2-1.pdf).
"""

import re
import unicodedata
from typing import Any, Dict, List, Tuple

# Khoảng ký tự TCVN3 / VNI hay lọt vào text Unicode khi font cũ bị lỗi bóc tách
_MOJIBAKE_CHAR_SET = set("×¬¸Õ¶µ¹»¼½¾ÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÖØÙÚÛÜÝÞß\ufffd")

# Tổ hợp thanh điệu tiếng Việt (combining marks trong NFD)
_COMBINING_TONE_MARKS = {
    "\u0300",  # huyền
    "\u0301",  # sắc
    "\u0303",  # ngã
    "\u0309",  # hỏi
    "\u0323",  # nặng
}

# Nguyên âm mang mũ/móc đặc trưng của tiếng Việt (không tồn tại trong tiếng Anh chuẩn)
_VN_SPECIFIC_LETTERS = set("ăâêôơưđĂÂÊÔƠƯĐ" + "".join(
    ch for ch in (
        "àáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩị"
        "òóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ"
    )
))

# Từ điển phụ âm đầu hợp lệ trong tiếng Việt
_VALID_ONSETS = {
    "", "b", "c", "ch", "d", "đ", "g", "gh", "gi", "h", "k", "kh",
    "l", "m", "n", "ng", "ngh", "nh", "p", "ph", "qu", "r", "s",
    "t", "th", "tr", "v", "x",
}

# Danh sách đầy đủ các vần (không dấu thanh) hợp lệ trong tiếng Việt hiện đại
_VALID_RHYMES = {
    "a", "ac", "ach", "ai", "am", "an", "ang", "anh", "ao", "ap", "at", "au", "ay",
    "ă", "ăc", "ăm", "ăn", "ăng", "ăp", "ăt",
    "â", "âc", "âm", "ân", "âng", "âp", "ât", "âu", "ây",
    "e", "ec", "em", "en", "eng", "eo", "ep", "et",
    "ê", "êch", "êm", "ên", "ênh", "êp", "êt", "êu",
    "i", "ia", "ich", "iêc", "iêm", "iên", "iêng", "iêp", "iêt", "iêu", "im", "in", "inh", "ip", "it", "iu",
    "o", "oa", "oac", "oach", "oai", "oam", "oan", "oang", "oanh", "oao", "oap", "oat", "oay",
    "oă", "oăc", "oăm", "oăn", "oăng", "oăp", "oăt",
    "oc", "oe", "oen", "oeo", "oet", "oi", "om", "on", "ong", "ooc", "oong", "op", "ot",
    "ô", "ôc", "ôi", "ôm", "ôn", "ông", "ôp", "ôt",
    "ơ", "ơi", "ơm", "ơn", "ơp", "ơt",
    "u", "ua", "uâc", "uân", "uâng", "uât", "uây", "uc",
    "uê", "uêch", "uên", "uênh", "uêt", "ui", "um", "un", "ung",
    "uôc", "uôi", "uôm", "uôn", "uông", "uôt",
    "uơ", "uơi", "uơn", "up", "ut",
    "uy", "uya", "uych", "uyên", "uyêt", "uyn", "uynh", "uyp", "uyt", "uyu",
    "ư", "ưa", "ưc", "ưi", "ưm", "ưn", "ưng",
    "ươc", "ươi", "ươm", "ươn", "ương", "ươp", "ươt", "ươu", "ưt", "ưu",
    "y", "yêc", "yêm", "yên", "yêng", "yêt", "yêu",
    # Trường hợp đặc biệt của "gi" + vần (gì, giêng, giết, giỏ, giữa...) & "qu" + a/e/ê/i/o/y
    "êc", "iêng", "iên", "iêt",
}

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]")
_WORD_TOKEN_RE = re.compile(r"[A-Za-zÀ-ỹ\u1ea0-\u1ef9®×¬¸Õ¶µ¹»¼½¾ÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÖØÙÚÛÜÝÞß\ufffd]+")


def _strip_tone_only(word: str) -> Tuple[str, int, bool]:
    """
    Phân tách NFD để đếm số dấu thanh (huyền/sắc/hỏi/ngã/nặng)
    và giữ nguyên mũ/móc chữ cái (ă, â, ê, ô, ơ, ư, đ).
    Trả về: (chữ không dấu thanh NFC, số lượng dấu thanh, có chứa ký tự ngoài bảng Việt chuẩn).
    """
    lower = word.lower()
    if any(ch in _MOJIBAKE_CHAR_SET for ch in lower):
        return lower, 0, True

    nfd = unicodedata.normalize("NFD", lower)
    kept: List[str] = []
    tone_count = 0
    for ch in nfd:
        if ch in _COMBINING_TONE_MARKS:
            tone_count += 1
        else:
            kept.append(ch)
    base = unicodedata.normalize("NFC", "".join(kept))
    # Kiểm tra ký tự sau khi bỏ dấu thanh có nằm trong bảng chữ cái Việt/Latin hợp lệ không
    allowed_chars = set("abcdefghijklmnopqrstuvwxyzăâêôơưđ")
    has_alien = any(c not in allowed_chars for c in base)
    return base, tone_count, has_alien


def _is_valid_vietnamese_syllable(word: str) -> bool:
    """Kiểm tra 1 từ có phải âm tiết tiếng Việt hợp lệ hay không."""
    if not word or len(word) > 9:
        return False
    base, tone_count, has_alien = _strip_tone_only(word)
    if has_alien or tone_count > 1:
        return False

    # Tách onset dài nhất trước
    onset = ""
    if base.startswith("ngh"):
        onset = "ngh"
    elif base.startswith(("ch", "gh", "gi", "kh", "ng", "nh", "ph", "qu", "th", "tr")):
        onset = base[:2]
    elif base[0] in _VALID_ONSETS:
        onset = base[0]
    else:
        return False

    rhyme = base[len(onset):]
    if not rhyme:
        # "gi" đứng một mình hoặc chữ viết tắt? "gi" có âm "gì", "giữ" -> với "gì" base="gi" -> thực ra "gi" + "i" hợp nhất
        return onset == "gi"
    if rhyme in _VALID_RHYMES:
        return True
    # Xử lý từ "gi" khi gộp "i": VD "giữ" -> onset="gi", rhyme="ư"; "giá" -> onset="gi", rhyme="a";
    # nhưng "giêng" -> onset="gi", rhyme="êng" hoặc onset="g", rhyme="iêng"
    if onset == "gi" and ("i" + rhyme) in _VALID_RHYMES:
        return True
    # "quốc" -> onset="qu", rhyme="ôc" (đã gộp u vào qu)
    if onset == "qu" and ("u" + rhyme) in _VALID_RHYMES:
        return True
    return False


def _has_vietnamese_marker(word: str) -> bool:
    """Từ có chứa dấu thanh/mũ tiếng Việt hoặc ký tự vỡ CMap/TCVN3 khả nghi."""
    return any((ch in _VN_SPECIFIC_LETTERS or ch in _MOJIBAKE_CHAR_SET) for ch in word.lower())


class VietnameseLexicalScorer:
    """Bộ chấm điểm chất lượng tiếng Việt & cổng bypass tài liệu ngoại ngữ."""

    @staticmethod
    def assess_text(text: str) -> Dict[str, Any]:
        """
        Đánh giá chất lượng văn bản đầu vào.
        Trả về dict gồm:
          - is_foreign_or_ascii: True nếu văn bản thuần ngoại ngữ/ASCII/CJK/Toán -> BYPASS 100%
          - total_tokens: Tổng số từ chữ cái
          - suspect_tokens: Số từ có dấu/ký tự tiếng Việt hoặc ký tự vỡ font
          - broken_tokens: Số từ có dấu vi phạm luật âm tiết tiếng Việt
          - corrupted_ratio: Tỷ lệ từ lỗi trên tổng các từ mang dấu tiếng Việt (0.0 .. 1.0)
          - needs_ocr: True nếu PDF có văn bản bị lệch CMap nặng cần Vision OCR
          - sample_broken: Tối đa 8 từ lỗi mẫu để log chẩn đoán
        """
        if not text or not text.strip():
            return {
                "is_foreign_or_ascii": True,
                "total_tokens": 0,
                "suspect_tokens": 0,
                "broken_tokens": 0,
                "corrupted_ratio": 0.0,
                "needs_ocr": False,
                "sample_broken": [],
            }

        tokens = _WORD_TOKEN_RE.findall(text)
        total_tokens = len(tokens)
        if total_tokens == 0:
            return {
                "is_foreign_or_ascii": True,
                "total_tokens": 0,
                "suspect_tokens": 0,
                "broken_tokens": 0,
                "corrupted_ratio": 0.0,
                "needs_ocr": False,
                "sample_broken": [],
            }

        cjk_chars = len(_CJK_RE.findall(text))
        vn_marked_tokens: List[str] = []
        broken_list: List[str] = []

        for tok in tokens:
            if not _has_vietnamese_marker(tok):
                continue
            vn_marked_tokens.append(tok)
            if not _is_valid_vietnamese_syllable(tok):
                broken_list.append(tok)

        suspect_count = len(vn_marked_tokens)
        broken_count = len(broken_list)

        # Tầng 0: Cổng ngoại ngữ (tiếng Anh, Pháp, CJK, Toán/Code)
        # Nếu gần như không có dấu tiếng Việt / ký tự vỡ TCVN3, hoặc văn bản CJK chiếm đa số -> BYPASS
        if cjk_chars > max(15, total_tokens // 2) and broken_count < 3:
            return {
                "is_foreign_or_ascii": True,
                "total_tokens": total_tokens,
                "suspect_tokens": suspect_count,
                "broken_tokens": 0,
                "corrupted_ratio": 0.0,
                "needs_ocr": False,
                "sample_broken": [],
            }

        if suspect_count < 3 or (suspect_count / max(1, total_tokens) < 0.03 and broken_count < 3):
            return {
                "is_foreign_or_ascii": True,
                "total_tokens": total_tokens,
                "suspect_tokens": suspect_count,
                "broken_tokens": broken_count,
                "corrupted_ratio": 0.0,
                "needs_ocr": False,
                "sample_broken": [],
            }

        # Bảo vệ thêm cho văn bản tiếng Pháp/Đức/Tây Ban Nha (không có ă, ơ, ư, đ, dấu hỏi/nặng và không chứa ký tự vỡ TCVN3)
        nfd_joined = unicodedata.normalize("NFD", "".join(vn_marked_tokens).lower())
        has_distinctive_vn_or_mojibake = any(
            ch in nfd_joined for ch in "\u0306\u031b\u0309\u0323đ"
        ) or any(ch in _MOJIBAKE_CHAR_SET for ch in nfd_joined)
        if not has_distinctive_vn_or_mojibake:
            # Văn bản ngoại ngữ thuần (tiếng Pháp 'résumé', tiếng Tây Ban Nha, tiếng Đức...) -> bypass 100%
            return {
                "is_foreign_or_ascii": True,
                "total_tokens": total_tokens,
                "suspect_tokens": suspect_count,
                "broken_tokens": 0,
                "corrupted_ratio": 0.0,
                "needs_ocr": False,
                "sample_broken": [],
            }

        corrupted_ratio = broken_count / max(1, suspect_count)
        needs_ocr = (broken_count >= 4 and corrupted_ratio > 0.12) or (broken_count >= 12 and corrupted_ratio > 0.08)

        return {
            "is_foreign_or_ascii": False,
            "total_tokens": total_tokens,
            "suspect_tokens": suspect_count,
            "broken_tokens": broken_count,
            "corrupted_ratio": round(corrupted_ratio, 4),
            "needs_ocr": needs_ocr,
            "sample_broken": broken_list[:8],
        }

    @staticmethod
    def _best_syllable_split(tok: str, depth: int = 0) -> str:
        """Tách các âm tiết tiếng Việt bị dính khoảng trắng khi bóc tách PDF (vd: độvõng -> độ võng)."""
        n = len(tok)
        if n < 3 or depth > 2 or _is_valid_vietnamese_syllable(tok):
            return tok

        # Ưu tiên tách đôi sao cho cả 2 nửa đều là âm tiết tiếng Việt hợp lệ
        best_pair = None
        best_score = -1
        for k in range(1, n):
            left = tok[:k]
            right = tok[k:]
            if _is_valid_vietnamese_syllable(left) and _is_valid_vietnamese_syllable(right):
                # Ưu tiên tránh cắt mảnh 1 ký tự nếu có phương án cân bằng hơn
                score = (2 if len(left) >= 2 else 0) + (2 if len(right) >= 2 else 0)
                if score > best_score:
                    best_score = score
                    best_pair = f"{left} {right}"
        if best_pair:
            return best_pair

        # Trường hợp 3 âm tiết dính liền (vd: bêncạnhđó)
        if depth < 1 and n >= 7:
            for k in range(2, n - 3):
                left = tok[:k]
                right = tok[k:]
                if _is_valid_vietnamese_syllable(left):
                    rec_right = VietnameseLexicalScorer._best_syllable_split(right, depth + 1)
                    if " " in rec_right:
                        return f"{left} {rec_right}"
        return tok

    @staticmethod
    def split_glued_vietnamese_words(text: str) -> str:
        """
        Tách tất cả token tiếng Việt bị mất khoảng trắng giữa các âm tiết (độvõng, thứnhất, sốtích, nhờvào).
        Chỉ tác động lên token mang dấu tiếng Việt không hợp lệ đơn âm và không chứa ký tự mojibake.
        """
        if not text:
            return ""

        def _repl(match: re.Match) -> str:
            tok = match.group(0)
            if (
                len(tok) < 4
                or len(tok) > 22
                or not _has_vietnamese_marker(tok)
                or any(ch in _MOJIBAKE_CHAR_SET for ch in tok)
                or _is_valid_vietnamese_syllable(tok)
            ):
                return tok
            return VietnameseLexicalScorer._best_syllable_split(tok)

        return _WORD_TOKEN_RE.sub(_repl, text)
