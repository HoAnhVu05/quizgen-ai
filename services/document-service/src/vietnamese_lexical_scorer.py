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

# Khoảng ký tự TCVN3 / PUA hay lọt vào text Unicode khi font cũ bị lỗi bóc tách
# KHÔNG đưa nguyên âm hoa tiếng Việt hợp lệ (È É Ê Ì Í Ò Ó Ô Õ Ù Ú Ý) vào đây để tránh báo động giả!
_MOJIBAKE_CHAR_SET = set("×¬¸¶µ¹»¼½¾ÆÇÐÑØÞß\ufffd\u25a0\u25a1\u25ac\u25ad\u25ae\u25af\u01a2\u01a3")
# Toán tử nhân (×, ×j) và đơn vị SI vi mô (µm, µg, µmol...) không phải lỗi font TCVN3
_SAFE_MATH_TIMES_OR_SI_RE = re.compile(
    r"^(?:×+|[A-Z0-9]*×[0-9ijkmnxyzA-Z]?|µ(?:m|g|l|L|s|A|V|F|W|Hz|mol|N|Pa|J|C|T|k)?|σµ)$"
)
_TCVN3_TIMES_OR_MU_WORD_RE = re.compile(r"(?:[a-zà-ỹ]×|×[a-zà-ỹ]|µ[bcdfghjknpqrtvwxz])", re.IGNORECASE)
_NON_TIMES_MOJIBAKE_SET = _MOJIBAKE_CHAR_SET - {"×", "µ"}


def _has_mojibake_char(word: str) -> bool:
    if not word or _SAFE_MATH_TIMES_OR_SI_RE.match(word):
        return False
    low = word.lower()
    if any(ch in _NON_TIMES_MOJIBAKE_SET for ch in low):
        return True
    if ("×" in word or "µ" in word) and _TCVN3_TIMES_OR_MU_WORD_RE.search(word):
        return True
    return False
# Chỉ coi vùng PUA chữ gãy (U+E000..U+EFFF) và cuối BMP ngoài Symbol/MT Extra là vỡ CMap;
# Tách riêng dải Symbol/Equation (U+F020..U+F0FF, U+F8E0..U+F8FF) để ánh xạ thành + - = ± • thay vì ép OCR.
_PUA_CHAR_RE = re.compile(r"[\u0080-\u009f\ue000-\uefff\uf100-\uf8df\u25a0\u25a1\u25ac\u25ad\u25ae\u25af\ufffd]")
# Vần bị PDF tách khoảng trắng không thể đứng làm một âm tiết/từ độc lập trong tiếng Việt chuẩn
_SPLIT_RHYME_FRAGMENTS_BASE = {
    "ên", "êt", "êc", "ơng", "in",
    "iên", "iêng", "iêc", "iêm", "iêp", "iêt",
    "ươc", "ươn", "ương", "ươp", "ươt",
    "uôc", "uôn", "uông", "uôt",
}
_SPLIT_RHYME_WORD_RE = re.compile(
    r"^[eêơiuư](?:[nctgmp]|ng|nh|ch)?$", re.IGNORECASE
)
_CYRILLIC_RE = re.compile(r"[\u0400-\u04ff]")
_GERMAN_WORD_RE = re.compile(r"^[a-zäöü]*ß[a-zäöü]*$|[äöüÄÖÜ]")
_FRENCH_ACCENT_ONLY_RE = re.compile(r"^[a-zàâçéèêëîïôùûüÿœæ]+$", re.IGNORECASE)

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
_PINYIN_EXCLUSIVE_CHAR_RE = re.compile(r"[āēīōūǖĀĒĪŌŪǕǎěǐǒǔǚǍĚǏǑǓǙǘǜǗǛüÜ]")
_PINYIN_SYLLABLE_RE = re.compile(
    r"^(?:[bpmfdtnlgkhjqxrzcsyw]|zh|ch|sh)?[aāáǎàeēéěèiīíǐìoōóǒòuūúǔùüǖǘǚǜ]{1,3}(?:n|ng|r)?$",
    re.IGNORECASE,
)
_VN_EXCLUSIVE_PINYIN_GUARD_RE = re.compile(
    r"[ăâêôơưđạảãấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]",
    re.IGNORECASE,
)
_IPA_RE = re.compile(r"[əɪʊɛɔæʌɑɜɒʃʒθðŋ]")
_SCIENCE_LOANWORDS = {
    "hyđrô", "hiđrô", "electrôn", "prôtôn", "nơtrôn", "ête", "brôm", "crôm",
    "klô", "amôniac", "silic", "pôlime", "isô", "xiclô", "pêrôxit",
    "lôgic", "lôgíc", "ôtô", "ơclit", "môngtétxkiơ",
    "wđ", "fđh", "gpư", "smôi", "shệ", "scô", "qhê", "ngtử", "ptử", "đc",
}
_SCIENCE_SYMBOL_RE = re.compile(r"^(?:[QFWPSE][a-zà-ỹđ]{1,4}|[A-Z][đư][a-z0-9]{0,2})$")
_WORD_TOKEN_RE = re.compile(r"[A-Za-zÀ-ỹ\u0100-\u0101\u0112-\u0113\u012a-\u012b\u014c-\u014d\u016a-\u016b\u01cd-\u01dc\u01a2\u01a3\u1ea0-\u1ef9\u0400-\u04ffäöüÄÖÜßçÇœŒ\u0080-\u009f\ue000-\uf8ff®§×¬¸Õ¶µ¹»¼½¾ÆÇÈÉÊËÌÍÎÏÐÑÒÓÔÖØÙÚÛÜÝÞß\ufffd\u25a0\u25a1\u25ac\u25ad\u25ae\u25af]+")
_VN_START_VOWELS = set("aăâeêioôơuưy")
# CHÚ Ý: Khối U+1EA0..U+1EF9 xen kẽ Hoa-Thường từng cặp (Ạ=1EA0, ạ=1EA1...), KHÔNG được viết dải [Ạ-Ỹ]!
_UPPER_ACCENT_CHARS = (
    "ÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝĂĐĨŨƠƯ"
    "ẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲỴỶỸ"
)
_LOWER_ANY_CHARS = "a-zàáâãèéêìíòóôõùúýăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ"
_MIXED_CASE_ACCENT_RE = re.compile(rf"[{_LOWER_ANY_CHARS}][{_UPPER_ACCENT_CHARS}]")


def _strip_tone_only(word: str) -> Tuple[str, int, bool]:
    """
    Phân tách NFD để đếm số dấu thanh (huyền/sắc/hỏi/ngã/nặng)
    và giữ nguyên mũ/móc chữ cái (ă, â, ê, ô, ơ, ư, đ).
    Trả về: (chữ không dấu thanh NFC, số lượng dấu thanh, có chứa ký tự ngoài bảng Việt chuẩn).
    """
    lower = word.lower()
    if _has_mojibake_char(word) or _PUA_CHAR_RE.search(lower):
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
    if not word or len(word) > 12:
        return False
    if word.lower() in _SCIENCE_LOANWORDS or _SCIENCE_SYMBOL_RE.match(word):
        return True
    if len(word) > 9:
        return False
    # Chặn trường hợp viết hoa-thường lẫn lộn đặc trưng của TCVN3 / lệch CMap (tÕ, TrÇn, hÊt, TRèNH, NểI)
    if _MIXED_CASE_ACCENT_RE.search(word):
        return False
    if word[0].isupper() and any(c.islower() for c in word) and any(c.isupper() for c in word[1:]):
        return False
    base, tone_count, has_alien = _strip_tone_only(word)
    if not base or has_alien or tone_count > 1:
        return False

    # Tách onset dài nhất trước (hỗ trợ cả âm tiết bắt đầu bằng nguyên âm: ở, ứng, yếu, ảnh, ít, ý...)
    onset = ""
    if base.startswith("ngh"):
        onset = "ngh"
    elif base.startswith(("ch", "gh", "gi", "kh", "ng", "nh", "ph", "qu", "th", "tr")):
        onset = base[:2]
    elif base[0] in _VN_START_VOWELS:
        onset = ""
    elif base[0] in _VALID_ONSETS:
        onset = base[0]
    else:
        return False

    rhyme = base[len(onset):]
    if not rhyme:
        # "gi" (gì) là phụ âm+âm hợp nhất; nguyên âm đơn phải có ít nhất 1 ký tự trong base
        return onset == "gi"
    if rhyme in _VALID_RHYMES:
        return True
    # Xử lý từ "gi" khi gộp "i": VD "giữ" -> onset="gi", rhyme="ư"; "giá" -> onset="gi", rhyme="a";
    # "giêng" -> onset="gi", rhyme="êng" hoặc onset="g", rhyme="iêng"
    if onset == "gi" and ("i" + rhyme) in _VALID_RHYMES:
        return True
    # "quốc" -> onset="qu", rhyme="ôc" (đã gộp u vào qu)
    if onset == "qu" and ("u" + rhyme) in _VALID_RHYMES:
        return True
    return False


def is_valid_vietnamese_syllable(word: str) -> bool:
    """Public helper kiểm tra âm tiết tiếng Việt hợp lệ cho FontEngine & Parser."""
    return _is_valid_vietnamese_syllable(word)


def _has_vietnamese_marker(word: str) -> bool:
    """Từ có chứa dấu thanh/mũ tiếng Việt hoặc ký tự vỡ CMap/TCVN3/PUA khả nghi."""
    return (
        any((ch in _VN_SPECIFIC_LETTERS) for ch in word.lower())
        or _has_mojibake_char(word)
        or bool(_MIXED_CASE_ACCENT_RE.search(word))
        or bool(_PUA_CHAR_RE.search(word))
    )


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
        cyrillic_chars = len(_CYRILLIC_RE.findall(text))
        ipa_chars = len(_IPA_RE.findall(text))
        has_pinyin_context = cjk_chars >= 5 or bool(_PINYIN_EXCLUSIVE_CHAR_RE.search(text))
        pinyin_tokens = 0
        has_german_umlauts = bool(re.search(r"[äöüÄÖÜ]", text))
        has_french_markers = bool(re.search(r"[çÇœŒëïÿ]", text))
        vn_marked_tokens: List[str] = []
        broken_list: List[str] = []

        if ipa_chars >= 6 and ipa_chars >= max(6, total_tokens // 15):
            return {
                "is_foreign_or_ascii": True,
                "total_tokens": total_tokens,
                "suspect_tokens": 0,
                "broken_tokens": 0,
                "corrupted_ratio": 0.0,
                "needs_ocr": False,
                "sample_broken": [],
            }

        for tok in tokens:
            # Bỏ qua chữ Nga Cyrillic để không bắt lỗi giả ở sách tiếng Nga / song ngữ Nga-Việt
            if _CYRILLIC_RE.search(tok):
                continue
            # Bảo vệ chữ Đức (ä, ö, ü, ß) trong ngữ cảnh Đức / song ngữ Đức-Việt (tránh nhầm ß với TCVN3)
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
            # Bỏ qua từ viết tắt in hoa học thuật (HĐQT, TMĐT, BGDĐT, VNĐ, ĐH, QĐ...) không chứa ký tự mojibake
            if (
                tok.isupper()
                and 2 <= len(tok) <= 7
                and not any(ch in _MOJIBAKE_CHAR_SET for ch in tok.lower())
                and not any(ch in "ÈÉÊÌÍÒÓÔÕÙÚÝ" for ch in tok)
            ):
                # Chấp nhận viết tắt chỉ gồm phụ âm / nguyên âm hoa ngắn (nhưng vẫn kiểm tra từ đầy đủ như THễNG, CễNG)
                if not any(ch in "ĂÂÊÔƠƯÀÁẢÃẠẰẮẲẴẶẦẤẨẪẬÈÉẺẼẸỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌỒỐỔỖỘỜỚỞỠỢÙÚỦŨỤỪỨỬỮỰỲÝỶỸỴ" and sum(1 for c in tok if c in "AEIOUYÀÁẢÃẠÂẦẤẨẪẬĂẰẮẲẴẶÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ") >= 1 and len(tok) >= 4 for ch in tok):
                    continue
            vn_marked_tokens.append(tok)
            if not _is_valid_vietnamese_syllable(tok) or VietnameseLexicalScorer.is_non_standalone_split_fragment(tok):
                # Với viết tắt 100% chữ hoa hợp lệ kiểu HĐQT, TMĐT, KPCĐ, VNĐ (gồm toàn phụ âm ghép + tối đa 1 chữ Đ/Ư/Ơ ở giữa viết tắt): không tính là lỗi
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

        # Tầng 0: Cổng ngoại ngữ (tiếng Anh, Pháp, Đức, Nga, CJK, Toán/Code)
        # Nếu gần như không có dấu tiếng Việt / ký tự vỡ TCVN3, hoặc văn bản CJK / Cyrillic chiếm đa số -> BYPASS
        if (cjk_chars > max(15, total_tokens // 2) or (has_pinyin_context and pinyin_tokens >= max(4, total_tokens // 3)) or cyrillic_chars > max(15, total_tokens // 2)) and broken_count < 3:
            return {
                "is_foreign_or_ascii": True,
                "total_tokens": total_tokens,
                "suspect_tokens": suspect_count,
                "broken_tokens": 0,
                "corrupted_ratio": 0.0,
                "needs_ocr": False,
                "sample_broken": [],
            }

        hard_glyph_broken = sum(
            1
            for tok in broken_list
            if _has_mojibake_char(tok)
            or _PUA_CHAR_RE.search(tok)
            or _MIXED_CASE_ACCENT_RE.search(tok)
        )
        if (suspect_count < 3 and hard_glyph_broken < 2) or (suspect_count / max(1, total_tokens) < 0.04 and broken_count < 12 and hard_glyph_broken < 2):
            # Bảo vệ chống PDF lỗi bảng CMap biến tiếng Việt thành chuỗi ASCII vô nghĩa giả (0 stopword ngoại ngữ, nhiều từ không nguyên âm hoặc 'q' lệch chuẩn)
            if total_tokens >= 35 and suspect_count < 3:
                _en_fr_de_stop = {
                    "the", "and", "of", "in", "to", "is", "for", "with", "that", "this", "from", "are",
                    "was", "not", "by", "on", "at", "as", "or", "an", "be", "can", "will", "have", "has",
                    "chapter", "figure", "table", "section", "example", "exercise", "problem", "solution",
                    "le", "la", "de", "et", "des", "les", "un", "une", "du", "est",
                    "der", "die", "das", "und", "ist", "zu", "von", "mit",
                }
                low_tokens = [t.lower() for t in tokens]
                foreign_stop_hits = sum(1 for lt in low_tokens if lt in _en_fr_de_stop)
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
            return {
                "is_foreign_or_ascii": True,
                "total_tokens": total_tokens,
                "suspect_tokens": suspect_count,
                "broken_tokens": 0,
                "corrupted_ratio": 0.0,
                "needs_ocr": False,
                "sample_broken": [],
            }

        # Nếu tài liệu chủ yếu là ngoại ngữ (>92% từ không dấu) nhưng có lác đác tên riêng/ligature và hầu như không có âm tiết Việt hợp lệ -> bypass
        valid_vn_count = suspect_count - broken_count
        if total_tokens >= 80 and (suspect_count / max(1, total_tokens) < 0.08) and valid_vn_count < 4 and broken_count < 15:
            return {
                "is_foreign_or_ascii": True,
                "total_tokens": total_tokens,
                "suspect_tokens": suspect_count,
                "broken_tokens": 0,
                "corrupted_ratio": 0.0,
                "needs_ocr": False,
                "sample_broken": [],
            }

        # Bảo vệ thêm cho văn bản tiếng Pháp/Đức/Tây Ban Nha (không có ă, ơ, ư, đ, dấu hỏi/nặng và không chứa ký tự vỡ TCVN3)
        nfd_joined = unicodedata.normalize("NFD", "".join(vn_marked_tokens).lower())
        has_distinctive_vn_or_mojibake = (
            any(ch in nfd_joined for ch in "\u0306\u031b\u0309\u0323đ")
            or any(_has_mojibake_char(t) for t in vn_marked_tokens)
            or bool(_PUA_CHAR_RE.search(nfd_joined))
            or any(_MIXED_CASE_ACCENT_RE.search(t) for t in vn_marked_tokens)
        )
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

        # Nếu tất cả token lạ chỉ chứa ký hiệu toán/Hy Lạp `×` hoặc `µ` trên trang ngoại ngữ thuần (0 chữ Việt, có từ tiếng Anh/Âu) -> BYPASS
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
                return {
                    "is_foreign_or_ascii": True,
                    "total_tokens": total_tokens,
                    "suspect_tokens": 0,
                    "broken_tokens": 0,
                    "corrupted_ratio": 0.0,
                    "needs_ocr": False,
                    "sample_broken": [],
                }

        hard_glyph_broken = sum(
            1
            for tok in broken_list
            if _has_mojibake_char(tok)
            or _PUA_CHAR_RE.search(tok)
            or _MIXED_CASE_ACCENT_RE.search(tok)
        )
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

        # Trường hợp 3-4 âm tiết dính liền (vd: bộxửlý, bêncạnhđó, dụvềhệthống)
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
        # Sửa lỗi thiếu dấu móc ơ->ư trong vần ươ có âm cuối (truờng -> trường, phuơng -> phương, ĐUỜNG -> ĐƯỜNG)
        (re.compile(r"\b(ph|tr|ch|ngh|nh|kh|ng|th|đ|Đ|c|d|h|l|m|n|s|t|v|x|PH|TR)u([ơờớởỡợƠỜỚỞỠỢ])(c|i|m|n|ng|p|t|C|I|M|N|NG|P|T)\b"), r"\1ư\2\3"),
    )

    @staticmethod
    def repair_post_ocr_and_type3_vietnamese(text: str) -> str:
        """
        Vá hậu kỳ các cặp từ tiếng Việt bị rớt glyph cuối (c/b) hoặc rớt dấu nhẹ sau OCR/Type3.
        Chỉ kích hoạt trên ngữ cảnh cặp từ tiếng Việt học thuật chắc chắn, giữ nguyên văn bản ngoại ngữ.
        """
        if not text:
            return ""
        res = text.replace("\u01a2", "Ư").replace("\u01a3", "ư")
        res = re.sub(r"\bÐ([aăâeêioôơuưyàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ])", r"Đ\1", res)
        for pat, rep in VietnameseLexicalScorer._POST_OCR_BIGRAMS:
            res = pat.sub(rep, res)
        return res

    @staticmethod
    def is_non_standalone_split_fragment(word: str) -> bool:
        """Nhận diện mảnh vần bị tách khoảng trắng giữa âm tiết (vd: 'ển', 'ết', 'ến', 'ơng', 'ĩn')."""
        w = (word or "").strip()
        if not w or len(w) > 6:
            return False
        low = unicodedata.normalize("NFC", w.lower())
        if not _has_vietnamese_marker(low):
            return False
        # Chỉ xét từ bắt đầu bằng nguyên âm mang dấu mũ/thanh (trừ từ đứng độc lập thật như 'in', 'ên')
        if low in ("in", "ên", "ơn", "ước", "uống", "yên", "yêu"):
            return False
        base, tone_count, has_alien = _strip_tone_only(low)
        if has_alien or not base:
            return False
        if base == "in" and tone_count == 0:
            return False
        if base in _SPLIT_RHYME_FRAGMENTS_BASE:
            # Với 'ên'/'êt'/'êc'/'ơng', yêu cầu có mũ/móc hoặc dấu thanh để tránh bắt nhầm ASCII
            return tone_count >= 1 or any(ch in low for ch in "êơưôăâ")
        return False

    @staticmethod
    def merge_split_vietnamese_syllables(text: str) -> str:
        """
        Ghép lại các âm tiết tiếng Việt bị tách đôi do kerning span trong PDF cũ
        (vd: 'khi ển' -> 'khiển', 'thi ết' -> 'thiết', 'Thi ết' -> 'Thiết', 'tuy ến' -> 'tuyến', 'chư ơng' -> 'chương').
        Bảo toàn tuyệt đối các cụm 2 từ hợp lệ như 'khi ổn', 'thi ít', 'tôi yêu'.
        """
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
