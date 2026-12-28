# -*- coding: utf-8 -*-
"""
Vietnamese Lexical & Script Scorer (Tầng 0 & Tầng 1 của Bộ Lọc Font 4 Tầng).
"""

import re
import sys
import unicodedata
from pathlib import Path
from typing import Any, Dict, List, Tuple

try:
    from .vietnamese_lexical_rules import (
        _CJK_RE,
        _COMBINING_TONE_MARKS,
        _CYRILLIC_RE,
        _FRENCH_ACCENT_ONLY_RE,
        _GERMAN_WORD_RE,
        _IPA_RE,
        _LOWER_ANY_CHARS,
        _MIXED_CASE_ACCENT_RE,
        _MOJIBAKE_CHAR_SET,
        _NON_TIMES_MOJIBAKE_SET,
        _PINYIN_EXCLUSIVE_CHAR_RE,
        _PINYIN_SYLLABLE_RE,
        _PUA_CHAR_RE,
        _SAFE_MATH_TIMES_OR_SI_RE,
        _SCIENCE_LOANWORDS,
        _SCIENCE_SYMBOL_RE,
        _SPLIT_RHYME_FRAGMENTS_BASE,
        _SPLIT_RHYME_WORD_RE,
        _TCVN3_TIMES_OR_MU_WORD_RE,
        _UPPER_ACCENT_CHARS,
        _VALID_ONSETS,
        _VALID_RHYMES,
        _VN_EXCLUSIVE_PINYIN_GUARD_RE,
        _VN_SPECIFIC_LETTERS,
        _VN_START_VOWELS,
        _WORD_TOKEN_RE,
        _has_mojibake_char,
        _has_vietnamese_marker,
        _is_valid_vietnamese_syllable,
        _strip_tone_only,
        is_valid_vietnamese_syllable,
    )
except ImportError:
    _here = str(Path(__file__).resolve().parent)
    if _here not in sys.path:
        sys.path.insert(0, _here)
    from vietnamese_lexical_rules import (
        _CJK_RE,
        _COMBINING_TONE_MARKS,
        _CYRILLIC_RE,
        _FRENCH_ACCENT_ONLY_RE,
        _GERMAN_WORD_RE,
        _IPA_RE,
        _LOWER_ANY_CHARS,
        _MIXED_CASE_ACCENT_RE,
        _MOJIBAKE_CHAR_SET,
        _NON_TIMES_MOJIBAKE_SET,
        _PINYIN_EXCLUSIVE_CHAR_RE,
        _PINYIN_SYLLABLE_RE,
        _PUA_CHAR_RE,
        _SAFE_MATH_TIMES_OR_SI_RE,
        _SCIENCE_LOANWORDS,
        _SCIENCE_SYMBOL_RE,
        _SPLIT_RHYME_FRAGMENTS_BASE,
        _SPLIT_RHYME_WORD_RE,
        _TCVN3_TIMES_OR_MU_WORD_RE,
        _UPPER_ACCENT_CHARS,
        _VALID_ONSETS,
        _VALID_RHYMES,
        _VN_EXCLUSIVE_PINYIN_GUARD_RE,
        _VN_SPECIFIC_LETTERS,
        _VN_START_VOWELS,
        _WORD_TOKEN_RE,
        _has_mojibake_char,
        _has_vietnamese_marker,
        _is_valid_vietnamese_syllable,
        _strip_tone_only,
        is_valid_vietnamese_syllable,
    )


def _empty_assessment(total_tokens: int = 0) -> Dict[str, Any]:
    return {
        "is_foreign_or_ascii": True,
        "total_tokens": total_tokens,
        "suspect_tokens": 0,
        "broken_tokens": 0,
        "corrupted_ratio": 0.0,
        "needs_ocr": False,
        "sample_broken": [],
    }


class VietnameseLexicalScorer:
    """Bộ chấm điểm chất lượng tiếng Việt & cổng bypass tài liệu ngoại ngữ."""

    @staticmethod
    def assess_text(text: str) -> Dict[str, Any]:
        """Đánh giá chất lượng văn bản đầu vào (is_foreign_or_ascii, broken_tokens, needs_ocr...)."""
        if not text or not text.strip():
            return _empty_assessment(0)

        tokens = _WORD_TOKEN_RE.findall(text)
        total_tokens = len(tokens)
        if total_tokens == 0:
            return _empty_assessment(0)

        cjk_chars = len(_CJK_RE.findall(text))
        cyrillic_chars = len(_CYRILLIC_RE.findall(text))
        ipa_chars = len(_IPA_RE.findall(text))
        has_pinyin_context = cjk_chars >= 5 or bool(_PINYIN_EXCLUSIVE_CHAR_RE.search(text))
        pinyin_tokens = 0
        has_german_umlauts = bool(re.search(r"[äöüÄÖÜ]", text))
        has_french_markers = bool(re.search(r"[çÇœŒëïÿ]", text))
        vn_marked_tokens: List[str] = []
        broken_list: List[str] = []

        if ipa_chars >= 6 and ipa_chars >= max(6, total_tokens // 15):
            return _empty_assessment(total_tokens)

        for tok in tokens:
            if _CYRILLIC_RE.search(tok):
                continue
            if "ß" in tok and not any(ch in tok for ch in "®§¸¶µ¹»¼½¾ÆÇÐÑØÞ\ufffd\u25a1"):
                low_t = tok.lower()
                if has_german_umlauts or (len(low_t) >= 4 and re.fullmatch(r"[a-zäöüß]+", low_t) and low_t.find("ß") >= 2):
                    continue
            if has_german_umlauts and re.fullmatch(r"[a-zäöüß]+", tok.lower()) and any(ch in tok.lower() for ch in "äöüß"):
                continue
            if has_french_markers and _FRENCH_ACCENT_ONLY_RE.match(tok) and not any(ch in tok.lower() for ch in "ăâêôơưđảãạ"):
                continue
            if (
                has_pinyin_context
                and not _VN_EXCLUSIVE_PINYIN_GUARD_RE.search(tok)
                and not any(ch in _MOJIBAKE_CHAR_SET for ch in tok.lower())
                and not _PUA_CHAR_RE.search(tok)
                and (_PINYIN_EXCLUSIVE_CHAR_RE.search(tok) or _PINYIN_SYLLABLE_RE.match(tok))
            ):
                pinyin_tokens += 1
                continue
            if not _has_vietnamese_marker(tok):
                continue
            if (
                tok.isupper()
                and 2 <= len(tok) <= 7
                and not any(ch in _MOJIBAKE_CHAR_SET for ch in tok.lower())
                and not any(ch in "ÈÉÊÌÍÒÓÔÕÙÚÝ" for ch in tok)
            ):
                if not any(ch in "ĂÂÊÔƠƯÀÁẢÃẠẰẮẲẴẶẦẤẨẪẬÈÉẺẼẸỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌỒỐỔỖỘỜỚỞỠỢÙÚỦŨỤỪỨỬỮỰỲÝỶỸỴ" and sum(1 for c in tok if c in "AEIOUYÀÁẢÃẠÂẦẤẨẪẬĂẰẮẲẴẶÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ") >= 1 and len(tok) >= 4 for ch in tok):
                    continue
            vn_marked_tokens.append(tok)
            if not _is_valid_vietnamese_syllable(tok) or VietnameseLexicalScorer.is_non_standalone_split_fragment(tok):
                if (
                    not VietnameseLexicalScorer.is_non_standalone_split_fragment(tok)
                    and tok.isupper()
                    and len(tok) <= 7
                    and not any(ch in _MOJIBAKE_CHAR_SET for ch in tok.lower())
                    and not re.search(r'[A-Z][ễểềệệ]', tok)
                ):
                    if sum(1 for c in tok.lower() if c in "aăâeêioôơuưyàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ") <= 1:
                        vn_marked_tokens.pop()
                        continue
                broken_list.append(tok)

        suspect_count = len(vn_marked_tokens)
        broken_count = len(broken_list)

        if (cjk_chars > max(15, total_tokens // 2) or (has_pinyin_context and pinyin_tokens >= max(4, total_tokens // 3)) or cyrillic_chars > max(15, total_tokens // 2)) and broken_count < 3:
            res = _empty_assessment(total_tokens)
            res["suspect_tokens"] = suspect_count
            return res

        hard_glyph_broken = sum(
            1
            for tok in broken_list
            if _has_mojibake_char(tok) or _PUA_CHAR_RE.search(tok) or _MIXED_CASE_ACCENT_RE.search(tok)
        )
        if (suspect_count < 3 and hard_glyph_broken < 2) or (suspect_count / max(1, total_tokens) < 0.04 and broken_count < 12 and hard_glyph_broken < 2):
            if total_tokens >= 35 and suspect_count < 3:
                _en_fr_de_stop = {
                    "the", "and", "of", "in", "to", "is", "for", "with", "that", "this", "from", "are",
                    "was", "not", "by", "on", "at", "as", "or", "an", "be", "can", "will", "have", "has",
                    "chapter", "figure", "table", "section", "example", "exercise", "problem", "solution",
                    "le", "la", "de", "et", "des", "les", "un", "une", "du", "est",
                    "der", "die", "das", "und", "ist", "zu", "von", "mit",
                }
                foreign_stop_hits = sum(1 for t in tokens if t.lower() in _en_fr_de_stop)
                code_sym_hits = len(re.findall(r"[={};\[\]<>\\]", text))
                weird_ascii = [
                    t for t in tokens
                    if len(t) >= 3
                    and not t.isupper()
                    and re.fullmatch(r"[A-Za-z]+", t)
                    and (
                        not re.search(r"[aeiouyAEIOUY]", t)
                        or bool(re.search(r"[qQ][^uU]", t))
                        or (len(t) <= 7 and bool(re.search(r"[bcdfghjklmnpqrstvwxzBCDFGHJKLMNPQRSTVWXZ]{4,}", t)))
                    )
                ]
                weird_ratio = len(weird_ascii) / max(1, total_tokens)
                if foreign_stop_hits == 0 and code_sym_hits < total_tokens * 0.25 and len(weird_ascii) >= 7 and weird_ratio >= 0.18:
                    return {
                        "is_foreign_or_ascii": False,
                        "total_tokens": total_tokens,
                        "suspect_tokens": suspect_count,
                        "broken_tokens": len(weird_ascii),
                        "corrupted_ratio": round(min(1.0, weird_ratio), 4),
                        "needs_ocr": True,
                        "sample_broken": weird_ascii[:8],
                    }
            res = _empty_assessment(total_tokens)
            res["suspect_tokens"] = suspect_count
            return res

        valid_vn_count = suspect_count - broken_count
        if total_tokens >= 80 and (suspect_count / max(1, total_tokens) < 0.08) and valid_vn_count < 4 and broken_count < 15:
            res = _empty_assessment(total_tokens)
            res["suspect_tokens"] = suspect_count
            return res

        nfd_joined = unicodedata.normalize("NFD", "".join(vn_marked_tokens).lower())
        has_distinctive_vn_or_mojibake = (
            any(ch in nfd_joined for ch in "\u0306\u031b\u0309\u0323đ")
            or any(_has_mojibake_char(t) for t in vn_marked_tokens)
            or bool(_PUA_CHAR_RE.search(nfd_joined))
            or any(_MIXED_CASE_ACCENT_RE.search(t) for t in vn_marked_tokens)
        )
        if not has_distinctive_vn_or_mojibake:
            res = _empty_assessment(total_tokens)
            res["suspect_tokens"] = suspect_count
            return res

        _strict_tcvn3_mojibake = set("®§¬¸¶¹»¼½¾ÆÇÐÑØÞß\ufffd\u25a0\u25a1\u25ac\u25ad\u25ae\u25af\u01a2\u01a3")
        _eu_stop = {
            "the", "and", "of", "in", "to", "is", "for", "with", "that", "this",
            "from", "are", "was", "by", "on", "as", "an", "be", "can", "or",
            "le", "la", "de", "et", "der", "die", "das", "und", "ist",
        }
        has_non_math_mojibake = (
            any(ch in _strict_tcvn3_mojibake for ch in nfd_joined)
            or bool(_PUA_CHAR_RE.search(nfd_joined))
            or any(_MIXED_CASE_ACCENT_RE.search(t) for t in vn_marked_tokens)
        )
        if not has_non_math_mojibake and valid_vn_count == 0 and any(ch in nfd_joined for ch in ("×", "µ")):
            eu_hits = sum(1 for tok in tokens if tok.lower() in _eu_stop)
            if eu_hits >= 3 and not any(ch in nfd_joined for ch in "\u0306\u031b\u0309\u0323đ"):
                return _empty_assessment(total_tokens)

        corrupted_ratio = broken_count / max(1, suspect_count)
        needs_ocr = (
            (hard_glyph_broken >= 2 and total_tokens >= 12)
            or (broken_count >= 3 and corrupted_ratio > 0.08)
            or (broken_count >= 10 and corrupted_ratio > 0.05)
        )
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
        """Tách các âm tiết tiếng Việt bị dính khoảng trắng khi bóc tách PDF."""
        n = len(tok)
        if n < 3 or depth > 2 or _is_valid_vietnamese_syllable(tok):
            return tok

        best_pair = None
        best_score = -1
        for k in range(1, n):
            left = tok[:k]
            right = tok[k:]
            if _is_valid_vietnamese_syllable(left) and _is_valid_vietnamese_syllable(right):
                score = (2 if len(left) >= 2 else 0) + (2 if len(right) >= 2 else 0)
                if score > best_score:
                    best_score = score
                    best_pair = f"{left} {right}"
        if best_pair:
            return best_pair

        if depth < 2 and n >= 5:
            for k in range(2, n - 2):
                left = tok[:k]
                right = tok[k:]
                if _is_valid_vietnamese_syllable(left):
                    rec_right = VietnameseLexicalScorer._best_syllable_split(right, depth + 1)
                    if " " in rec_right:
                        return f"{left} {rec_right}"
        return tok

    @staticmethod
    def split_glued_vietnamese_words(text: str) -> str:
        """Tách tất cả token tiếng Việt bị mất khoảng trắng giữa các âm tiết."""
        if not text:
            return ""

        def _repl(match: re.Match) -> str:
            tok = match.group(0)
            if (
                len(tok) < 4
                or len(tok) > 22
                or not _has_vietnamese_marker(tok)
                or _has_mojibake_char(tok)
                or _is_valid_vietnamese_syllable(tok)
            ):
                return tok
            return VietnameseLexicalScorer._best_syllable_split(tok)

        return _WORD_TOKEN_RE.sub(_repl, text)

    _POST_OCR_BIGRAMS: Tuple[Tuple[re.Pattern, str], ...] = (
        (re.compile(r"\b([Ss])è\s+(phức|thực|hữu\s+tỷ|nguyên|tự\s+nhiên)\b"), r"\1ố \2"),
        (re.compile(r"\b([Ss]ố)\s+phứ\b"), r"\1 phức"),
        (re.compile(r"\b([Ss]ố)\s+thù\b"), r"\1 thực"),
        (re.compile(r"\b([Dd]ãy|[Hh]àm|[Cc]hỉ|[Hh]ệ)\s+sè\b"), r"\1 số"),
        (re.compile(r"\b([Cc]ông)\s+thứ\b"), r"\1 thức"),
        (re.compile(r"\b([Đđ]a)\s+thứ\b"), r"\1 thức"),
        (re.compile(r"\b([Gg]iới\s+hạn)\s+ña\b"), r"\1 của"),
        (re.compile(r"\b([Pp]hương)\s+trinh\b"), r"\1 trình"),
        (re.compile(r"\b([Tt]rình)\s+độ\b"), r"\1 độ"),
        (re.compile(r"\b([Hh]ội)\s+tụ\b"), r"\1 tụ"),
        (re.compile(r"\b([Bb]ị)\s+hặn\b"), r"\1 chặn"),
        (re.compile(r"\b([Nn]gược|[Kk]hác|[Tt]hực|[Pp]hức)\s+ña\b"), r"\1 của"),
        (re.compile(r"\b(ph|tr|ch|ngh|nh|kh|ng|th|đ|Đ|c|d|h|l|m|n|s|t|v|x|PH|TR)u([ơờớởỡợƠỜỚỞỠỢ])(c|i|m|n|ng|p|t|C|I|M|N|NG|P|T)\b"), r"\1ư\2\3"),
    )

    @staticmethod
    def repair_post_ocr_and_type3_vietnamese(text: str) -> str:
        """Vá hậu kỳ các cặp từ tiếng Việt bị rớt glyph cuối hoặc rớt dấu nhẹ sau OCR/Type3."""
        if not text:
            return ""
        res = text.replace("\u01a2", "Ư").replace("\u01a3", "ư")
        res = re.sub(r"\bÐ([aăâeêioôơuưyàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ])", r"Đ\1", res)
        for pat, rep in VietnameseLexicalScorer._POST_OCR_BIGRAMS:
            res = pat.sub(rep, res)
        return res

    @staticmethod
    def is_non_standalone_split_fragment(word: str) -> bool:
        """Nhận diện mảnh vần bị tách khoảng trắng giữa âm tiết."""
        w = (word or "").strip()
        if not w or len(w) > 6:
            return False
        low = unicodedata.normalize("NFC", w.lower())
        if not _has_vietnamese_marker(low):
            return False
        if low in ("in", "ên", "ơn", "ước", "uống", "yên", "yêu"):
            return False
        base, tone_count, has_alien = _strip_tone_only(low)
        if has_alien or not base:
            return False
        if base == "in" and tone_count == 0:
            return False
        if base in _SPLIT_RHYME_FRAGMENTS_BASE:
            return tone_count >= 1 or any(ch in low for ch in "êơưôăâ")
        return False

    @staticmethod
    def merge_split_vietnamese_syllables(text: str) -> str:
        """Ghép lại các âm tiết tiếng Việt bị tách đôi do kerning span trong PDF cũ."""
        if not text:
            return ""

        _PAIR_RE = re.compile(
            r"\b([A-Za-zÀ-ỹđĐ]{1,5})[ \t]+([eêơiuưàáảãạềếểễệìíỉĩịờớởỡợùúủũụừứửữự][a-zà-ỹ]{1,4})\b"
        )

        def _repl(m: re.Match) -> str:
            left = m.group(1)
            right = m.group(2)
            if not VietnameseLexicalScorer.is_non_standalone_split_fragment(right):
                return m.group(0)
            merged = left + right.lower()
            if _is_valid_vietnamese_syllable(merged):
                return left + right.lower() if left.islower() or (left[0].isupper() and left[1:].islower()) else (left + right)
            return m.group(0)

        out = text
        for _ in range(2):
            nxt = _PAIR_RE.sub(_repl, out)
            if nxt == out:
                break
            out = nxt
        return out
