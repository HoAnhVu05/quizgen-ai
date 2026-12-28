# -*- coding: utf-8 -*-
"""Vietnamese phonology tables, regex constants & pure syllable validators."""

import re
import unicodedata
from typing import List, Tuple

_MOJIBAKE_CHAR_SET = set("×¬¸¶µ¹»¼½¾ÆÇÐÑØÞß\ufffd\u25a0\u25a1\u25ac\u25ad\u25ae\u25af\u01a2\u01a3")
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


_PUA_CHAR_RE = re.compile(r"[\u0080-\u009f\ue000-\uefff\uf100-\uf8df\u25a0\u25a1\u25ac\u25ad\u25ae\u25af\ufffd]")
_SPLIT_RHYME_FRAGMENTS_BASE = {
    "ên", "êt", "êc", "ơng", "in",
    "iên", "iêng", "iêc", "iêm", "iêp", "iêt",
    "ươc", "ươn", "ương", "ươp", "ươt",
    "uôc", "uôn", "uông", "uôt",
}
_SPLIT_RHYME_WORD_RE = re.compile(r"^[eêơiuư](?:[nctgmp]|ng|nh|ch)?$", re.IGNORECASE)
_CYRILLIC_RE = re.compile(r"[\u0400-\u04ff]")
_GERMAN_WORD_RE = re.compile(r"^[a-zäöü]*ß[a-zäöü]*$|[äöüÄÖÜ]")
_FRENCH_ACCENT_ONLY_RE = re.compile(r"^[a-zàâçéèêëîïôùûüÿœæ]+$", re.IGNORECASE)

_COMBINING_TONE_MARKS = {"\u0300", "\u0301", "\u0303", "\u0309", "\u0323"}

_VN_SPECIFIC_LETTERS = set("ăâêôơưđĂÂÊÔƠƯĐ" + "".join(
    ch for ch in (
        "àáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩị"
        "òóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ"
    )
))

_VALID_ONSETS = {
    "", "b", "c", "ch", "d", "đ", "g", "gh", "gi", "h", "k", "kh",
    "l", "m", "n", "ng", "ngh", "nh", "p", "ph", "qu", "r", "s",
    "t", "th", "tr", "v", "x",
}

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
_UPPER_ACCENT_CHARS = (
    "ÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝĂĐĨŨƠƯ"
    "ẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲỴỶỸ"
)
_LOWER_ANY_CHARS = "a-zàáâãèéêìíòóôõùúýăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ"
_MIXED_CASE_ACCENT_RE = re.compile(rf"[{_LOWER_ANY_CHARS}][{_UPPER_ACCENT_CHARS}]")


def _strip_tone_only(word: str) -> Tuple[str, int, bool]:
    """Phân tách NFD để đếm số dấu thanh và giữ nguyên mũ/móc chữ cái."""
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
    if _MIXED_CASE_ACCENT_RE.search(word):
        return False
    if word[0].isupper() and any(c.islower() for c in word) and any(c.isupper() for c in word[1:]):
        return False
    base, tone_count, has_alien = _strip_tone_only(word)
    if not base or has_alien or tone_count > 1:
        return False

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
        return onset == "gi"
    if rhyme in _VALID_RHYMES:
        return True
    if onset == "gi" and ("i" + rhyme) in _VALID_RHYMES:
        return True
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
