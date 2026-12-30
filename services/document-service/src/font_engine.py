import re
import sys
import unicodedata
from pathlib import Path

try:
    from .font_engine_tables import (
        BROKEN_CMAP_WORD_MAP,
        LIGATURES_TRANSLATE_TABLE,
        PDF_LIGATURES,
        SYMBOL_FONT_MAP,
        SYMBOL_MATRIX_EXTENDERS_RE,
        SYMBOL_TRANSLATE_TABLE,
        TCVN3_MAP,
        VIQR_MAP,
        VNI_MARKERS,
        VNI_WINDOWS_MAP,
    )
except ImportError:
    _here = str(Path(__file__).resolve().parent)
    if _here not in sys.path:
        sys.path.insert(0, _here)
    from font_engine_tables import (
        BROKEN_CMAP_WORD_MAP,
        LIGATURES_TRANSLATE_TABLE,
        PDF_LIGATURES,
        SYMBOL_FONT_MAP,
        SYMBOL_MATRIX_EXTENDERS_RE,
        SYMBOL_TRANSLATE_TABLE,
        TCVN3_MAP,
        VIQR_MAP,
        VNI_MARKERS,
        VNI_WINDOWS_MAP,
    )


class UniversalFontEngine:
    PDF_LIGATURES = PDF_LIGATURES
    SYMBOL_FONT_MAP = SYMBOL_FONT_MAP
    _SYMBOL_MATRIX_EXTENDERS_RE = SYMBOL_MATRIX_EXTENDERS_RE
    _SYMBOL_TRANSLATE_TABLE = SYMBOL_TRANSLATE_TABLE
    _LIGATURES_TRANSLATE_TABLE = LIGATURES_TRANSLATE_TABLE
    TCVN3_MAP = TCVN3_MAP
    VNI_WINDOWS_MAP = VNI_WINDOWS_MAP
    VIQR_MAP = VIQR_MAP

    @classmethod
    def clean_symbol_font_chars(cls, text: str) -> str:
        """Quy đổi ký tự PUA của font Symbol / MT Extra / Wingdings về ký hiệu toán & liệt kê chuẩn (C-speed)."""
        if not text:
            return ""
        if all(ord(c) < 0xF020 for c in text):
            return text
        text = text.translate(cls._SYMBOL_TRANSLATE_TABLE)
        if any('\uf8e5' <= c <= '\uf8fe' for c in text):
            text = cls._SYMBOL_MATRIX_EXTENDERS_RE.sub('', text)
        if any('\uf020' <= c <= '\uf0ff' for c in text):
            text = re.sub(r'[\uf020-\uf0ff]', '•', text)
        return text

    @classmethod
    def clean_pdf_ligatures(cls, text: str) -> str:
        if not text:
            return ""
        if all(ord(c) < 0xA0 for c in text):
            return text
        text = text.translate(cls._LIGATURES_TRANSLATE_TABLE)
        return cls.clean_symbol_font_chars(text)

    _UNICODE_VI_RE = re.compile(
        r'[\u0102\u0103\u0110\u0111\u0128\u0129\u0168\u0169\u01a0\u01a1\u01af\u01b0\u1ea0-\u1ef9]'
    )
    _LATIN1_VI_RE = re.compile(r'[ÀÁÂÈÉÊÌÍÒÓÔÕÙÚÝàáâèéêìíòóôõùúý]')
    _TCVN3_STRONG_CHAR_RE = re.compile(
        r'[¸»Æª«¡¢£¤¥¦øþÑØÞÜÖÇËÎÏåæëîïñû]'
        r'|(?:[a-z][ÕÓÔÒÈÉÊÌÍÝ])'
        r'|(?:[a-zA-Z\xa1-\xfe®§][®§¶·¹¨»¾¼½©¬÷\xad\xb5\u03bc])'
        r'|(?:[®§¶·¹¨»¾¼½©¬÷\xad\xb5\u03bc][a-zA-Z\xa1-\xfe®§])'
    )
    _TCVN3_MIXED_HYPHEN_CHECK_RE = re.compile(r'[®§¸¶·¹¨»¾¼½Æ©ª«¬¡¢£¤¥¦ø÷þßÐÑØÞÜÕÖÇËÎÏåæëîïñû]')
    _UNIT_WORD_RE = re.compile(r'^(?:μ|µ)?(?:s|g|A|V|F|l|L|m[23]?|kg|cm|mm|nm|km)$')

    @classmethod
    def _is_valid_vn_syllable(cls, token: str) -> bool:
        try:
            try:
                from .vietnamese_lexical_scorer import is_valid_vietnamese_syllable
            except ImportError:
                from vietnamese_lexical_scorer import is_valid_vietnamese_syllable
            return is_valid_vietnamese_syllable(token)
        except Exception:
            return False

    @classmethod
    def _is_unicode_vi_word(cls, token: str) -> bool:
        if not token:
            return False
        if cls._UNICODE_VI_RE.search(token):
            return True
        if cls._LATIN1_VI_RE.search(token) and not cls._TCVN3_STRONG_CHAR_RE.search(token):
            return cls._is_valid_vn_syllable(token)
        return False

    @classmethod
    def _is_european_latin_word(cls, token: str) -> bool:
        """Nhận diện danh từ riêng/từ khoa học châu Âu (Schrödinger, Brønsted, Ångström, Möbius, Büchner...)."""
        if not token or len(token) < 5:
            return False
        if re.search(r'[®§¸¶·¹¨»¾¼½Æ©ª«¬¡¢£¤¥¦þÐÑØÞ×µ¬]', token):
            return False
        if re.fullmatch(r'[A-Za-zäöüÄÖÜßøØåÅéèêëíìîïóòôúùûñÑçÇ\-]+', token):
            return bool(re.search(r'[äöüÄÖÜßøØåÅ]', token))
        return False

    @classmethod
    def _has_strong_tcvn3_token(cls, token: str) -> bool:
        if not token or cls._UNIT_WORD_RE.match(token):
            return False
        if cls._UNICODE_VI_RE.search(token):
            return False
        if cls._is_european_latin_word(token):
            return False
        if ('-' in token or '\u2212' in token) and not cls._TCVN3_MIXED_HYPHEN_CHECK_RE.search(token):
            return bool(cls._TCVN3_STRONG_CHAR_RE.search(token))
        if cls._is_unicode_vi_word(token):
            return False
        return bool(cls._TCVN3_STRONG_CHAR_RE.search(token))

    @classmethod
    def _convert_tcvn3_token(cls, token: str, force_span: bool = False) -> str:
        if not token or cls._UNIT_WORD_RE.match(token):
            return token
        if not force_span and cls._is_unicode_vi_word(token):
            return token
        if re.match(r'^[-\xad\u2212\u0096](?:[A-Za-z0-9]+)$', token):
            tail = token[1:].lower()
            if tail not in ("a", "c", "i", "m", "n", "ng", "t", "u"):
                return token
        has_tcvn3_companion = bool(cls._TCVN3_MIXED_HYPHEN_CHECK_RE.search(token))
        if not has_tcvn3_companion and '\u2212' in token and re.fullmatch(r'[A-Za-z0-9\u2212^_{}().,·]+', token):
            return token
        if force_span or has_tcvn3_companion:
            token = re.sub(r'([a-zA-Z\xa1-\xfe®§])[-\xad\u0096]', r'\1ư', token)
            token = re.sub(r'[-\xad\u0096]([a-zA-Z\xa1-\xfe®§])', r'ư\1', token)
            if has_tcvn3_companion:
                token = re.sub(r'([a-zA-Z\xa1-\xfe®§])\u2212', r'\1ư', token)
                token = re.sub(r'\u2212([a-zA-Z\xa1-\xfe®§])', r'ư\1', token)
        letters_only = [c for c in token if c.isalpha()]
        is_all_caps = len(letters_only) >= 2 and all(c.isupper() or c in '¡¢£¤¥¦§' for c in letters_only)
        mapped = "".join(cls.TCVN3_MAP.get(ch, ch) for ch in token)
        if is_all_caps:
            mapped = mapped.upper()
        return mapped

    @classmethod
    def convert_tcvn3_span(cls, text: str) -> str:
        """Chuyển đổi bắt buộc 1 span PDF đã xác định chắc chắn dùng font .Vn* / TCVN3."""
        if not text:
            return ""
        text = text.replace("\u01a2", "Ư").replace("\u01a3", "ư")
        parts = re.split(r'(\s+|[,.;:!?()\[\]{}"\'/]+)', text)
        out = []
        for p in parts:
            if not p or re.match(r'^[\s,.;:!?()\[\]{}"\'/]+$', p):
                out.append(p)
            elif cls._UNICODE_VI_RE.search(p):
                out.append(p)
            else:
                out.append(cls._convert_tcvn3_token(p, force_span=True))
        return "".join(out)

    @classmethod
    def is_tcvn3(cls, text: str) -> bool:
        """Kiểm tra xem văn bản có chứa bất kỳ dòng/từ nào mang dấu hiệu TCVN3 / ABC không."""
        if not text:
            return False
        for line in text.splitlines():
            tokens = re.findall(r'[^\s,.;:!?()\[\]{}"\'/]+', line)
            if any(cls._has_strong_tcvn3_token(tok) for tok in tokens):
                return True
        return False

    @classmethod
    def convert_tcvn3(cls, text: str) -> str:
        """Chuyển đổi bảng mã TCVN3 (.VnTime, .VnArial) sang Unicode UTF-8 chuẩn."""
        if not text:
            return ""
        text = re.sub(r'(\d+)(\s*)μm\b', r'\1\2__MICRON_UNIT__', text)
        text = re.sub(r'\bμm\b', '__MICRON_UNIT__', text)

        out_lines = []
        for line in text.splitlines(keepends=True):
            parts = re.split(r'(\s+|[,.;:!?()\[\]{}"\'/]+)', line)
            if not any(cls._has_strong_tcvn3_token(p) for p in parts if p):
                out_lines.append(line)
                continue
            line_has_ext_unicode = any(bool(p and cls._UNICODE_VI_RE.search(p)) for p in parts)
            converted_parts = []
            for p in parts:
                if not p or re.match(r'^[\s,.;:!?()\[\]{}"\'/]+$', p):
                    converted_parts.append(p)
                elif cls._UNICODE_VI_RE.search(p):
                    converted_parts.append(p)
                elif line_has_ext_unicode and cls._is_unicode_vi_word(p):
                    converted_parts.append(p)
                elif not line_has_ext_unicode and (cls._has_strong_tcvn3_token(p) or any(ch in cls.TCVN3_MAP for ch in p)):
                    converted_parts.append(cls._convert_tcvn3_token(p, force_span=True))
                elif cls._has_strong_tcvn3_token(p) or (any(ch in cls.TCVN3_MAP for ch in p) and not cls._is_unicode_vi_word(p)):
                    converted_parts.append(cls._convert_tcvn3_token(p))
                else:
                    converted_parts.append(p)
            out_lines.append("".join(converted_parts))

        return "".join(out_lines).replace('__MICRON_UNIT__', 'μm')

    @classmethod
    def _is_vni_token(cls, tok: str) -> bool:
        """Nhận diện 1 token thực sự dùng mã VNI-Windows (tránh bắt nhầm TCVN3 'î', Unicode Việt & tên châu Âu)."""
        if not tok or cls._UNICODE_VI_RE.search(tok) or cls._is_valid_vn_syllable(tok):
            return False
        if tok in ("VÒ", "CHÒU", "DAÀM", "UOÁN", "CHUYEÅN", "CHUYEẢN"):
            return True
        if any(len(old) >= 2 and old in tok for old, _ in cls.VNI_WINDOWS_MAP):
            return True
        # Chỉ coi ö/ñ là VNI khi đi kèm mẫu nguyên âm tiếng Việt, tránh Schrödinger/Möbius/Ångström/Brønsted
        if re.search(r'[öÖ](?:[ùøûõïôÔơờớởỡợ])|(?:[aAeEoOuU])[ùøûõï]', tok):
            return True
        if any(ch in tok for ch in ('ñ', 'Ñ')) and re.search(r'[aAeEiIoOuUyY]', tok) and len(tok) <= 7:
            return re.fullmatch(r'[ñÑ][aAeEiIoOuUyY]+[bcdfghklmnpqrstvwxz]*', tok) is not None
        return False

    @classmethod
    def is_vni(cls, text: str) -> bool:
        """Kiểm tra văn bản có phải bảng mã VNI-Windows không (chấm theo từng token, bỏ qua công thức toán)."""
        if not text:
            return False
        prose = re.sub(r'\$\$[\s\S]+?\$\$|\$[^$\n]+?\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)', ' ', text)
        for tok in re.findall(r'[^\s,.;:!?()\[\]{}"\'/]+', prose):
            if cls._is_vni_token(tok):
                return True
        return False

    @classmethod
    def _replace_vni_isolated_i_marks(cls, text: str, include_tilde: bool = False) -> str:
        """Chỉ chuyển ò->ị / ó->ĩ trong token VNI hoặc từ không phải âm tiết Unicode Việt hợp lệ."""
        parts = re.split(r'(\s+|[,.;:!?()\[\]{}"\'/]+)', text)
        out = []
        for p in parts:
            if not p or re.match(r'^[\s,.;:!?()\[\]{}"\'/]+$', p):
                out.append(p)
            elif not any(ch in p for ch in ('ò', 'Ò', 'ó', 'Ó')) or cls._is_valid_vn_syllable(p):
                out.append(p)
            else:
                fixed = re.sub(r'(?<![oO])Ò', 'Ị', re.sub(r'(?<![oO])ò', 'ị', p))
                if include_tilde:
                    fixed = re.sub(r'(?<![oO])Ó', 'Ĩ', re.sub(r'(?<![oO])ó', 'ĩ', fixed))
                out.append(fixed)
        return "".join(out)

    @classmethod
    def _apply_vni_map_to_token(cls, tok: str, include_tilde: bool = False) -> str:
        tok = re.sub(r'\bVÒ\b', 'VỊ', tok)
        tok = re.sub(r'\bCHÒU\b', 'CHỊU', tok)
        tok = re.sub(r'\bDAÀM\b', 'DẦM', tok)
        tok = re.sub(r'\bUOÁN\b', 'UỐN', tok)
        tok = re.sub(r'\bCHUYEÅN\b|\bCHUYEẢN\b', 'CHUYỂN', tok)
        tok = cls._replace_vni_isolated_i_marks(tok, include_tilde=include_tilde)
        for old, new in cls.VNI_WINDOWS_MAP:
            if old in tok:
                tok = tok.replace(old, new)
        for old, new in (('Öơ', 'Ươ'), ('Öờ', 'Ườ'), ('Öớ', 'Ướ'), ('Öở', 'Ưở'), ('Öỡ', 'Ưỡ'), ('Öợ', 'Ượ'),
                         ('öơ', 'ươ'), ('öờ', 'ườ'), ('öớ', 'ướ'), ('öở', 'ưở'), ('öỡ', 'ưỡ'), ('öợ', 'ượ'),
                         ('ÖƠ', 'ƯƠ'), ('ÖỜ', 'ƯỜ'), ('ÖỚ', 'ƯỚ'), ('ÖỞ', 'ƯỞ'), ('ÖỠ', 'ƯỠ'), ('ÖỢ', 'ƯỢ')):
            if old in tok:
                tok = tok.replace(old, new)
        return tok.replace('ö', 'ư').replace('Ö', 'Ư').replace('ñ', 'đ').replace('Ñ', 'Đ')

    @classmethod
    def convert_vni(cls, text: str, is_vni_font_span: bool = False) -> str:
        """Chuyển đổi bảng mã VNI-Windows sang Unicode UTF-8 (toàn span nếu rõ font VNI, theo từng token nếu đoán)."""
        if not text:
            return ""
        if is_vni_font_span:
            return cls._apply_vni_map_to_token(text, include_tilde=True)
        parts = re.split(r'(\s+|[,.;:!?()\[\]{}"\'/]+)', text)
        return "".join(
            cls._apply_vni_map_to_token(p, include_tilde=False)
            if p and not re.match(r'^[\s,.;:!?()\[\]{}"\'/]+$', p) and cls._is_vni_token(p)
            else p
            for p in parts
        )

    @classmethod
    def is_viqr(cls, text: str) -> bool:
        """Kiểm tra văn bản có thực sự là bảng gõ thô VIQR hay không."""
        if not text:
            return False
        viqr_matches = re.findall(r'\b[A-Za-z]*(?:[aeo]\^[`\'?~.]|[ou]\+[`\'?~.]|a\([`\'?~.])[A-Za-z]*\b', text, re.IGNORECASE)
        return len(viqr_matches) >= 4

    @classmethod
    def convert_viqr(cls, text: str) -> str:
        """Chuyển đổi ký hiệu VIQR sang Unicode UTF-8 chuẩn."""
        if not text:
            return ""
        for old, new in cls.VIQR_MAP:
            if old in text:
                text = text.replace(old, new)
        return text

    @classmethod
    def repair_broken_cmap_vietnamese(cls, text: str) -> str:
        """Khôi phục văn bản tiếng Việt từ file PDF có bảng ToUnicode CMap bị lệch ký tự."""
        if not text:
            return ""
        sig = re.findall(
            r'\b(?:liờn|trờn|nờn|siờu|nguyờn|cỏc|tỏc|khỏc|nhỏnh|khụng|gõy|phõn|nhõn|hỳt|tớnh|tớch|hỡnh|trỡnh|bỡnh|đỡnh|chỡnh|phớa|kộo|nhúm|đú|chỳ)\b',
            text,
            re.IGNORECASE,
        )
        if len(sig) < 2:
            return text
        res = text
        res = re.sub(r'\b([bcdfghklmnpqrstvx]|ch|gh|kh|ng|nh|ph|qu|th|tr|gi)ỡ(nh|n|p|t)\b', r'\1ì\2', res)
        res = re.sub(r'\b([BCDFGHKLMNPQRSTVX]|CH|GH|KH|NG|NH|PH|QU|TH|TR|GI)Ỡ(NH|N|P|T)\b', r'\1Ì\2', res)
        res = re.sub(r'\btớch\b', 'tích', res)
        res = re.sub(r'\bTớch\b', 'Tích', res)
        res = re.sub(r'\bTỚCH\b', 'TÍCH', res)
        res = re.sub(r'(?<![ưƯ])ờ([ncmptu]|ng|nh|ch)\b', r'ê\1', res, flags=re.IGNORECASE)
        res = re.sub(r'(?<![ưƯ])Ờ([NCMPUT]|NG|NH|CH)\b', r'Ê\1', res)
        res = re.sub(r'ỳ([tcnmp]|ng|nh|ch|i)\b', r'ú\1', res)
        res = re.sub(r'Ỳ([TCNMP]|NG|NH|CH|I)\b', r'Ú\1', res)
        res = re.sub(r'ỏ([ctnmp]|ng|nh|ch|i|y)\b', r'á\1', res)
        res = re.sub(r'\bgiỏ\b', 'giá', res, flags=re.IGNORECASE)
        res = re.sub(r'(?<![rRvVmM])õ([nyum]|ng|nh)\b', r'â\1', res)
        res = re.sub(r'\b(kh|c|đ|th|n|m|s|l)ụ(ng|i)\b', r'\1ô\2', res, flags=re.IGNORECASE)
        res = re.sub(r'\bdựng\b', 'dùng', res)
        res = re.sub(r'\bngtử([a-zA-Zà-ỹ])', r'ngtử \1', res)
        for pat, rep in BROKEN_CMAP_WORD_MAP:
            res = re.sub(pat, rep, res)
        return res

    @classmethod
    def normalize_vietnamese_text(cls, text: str) -> str:
        """Quy trình chuẩn hóa toàn diện: bảo vệ toán LaTeX -> PDF Ligatures -> TCVN3 / VNI / VIQR -> broken CMap -> NFC."""
        if not text:
            return ""
        text = cls.clean_pdf_ligatures(text).replace("\u01a2", "Ư").replace("\u01a3", "ư")
        math_spans = []
        def _mask_math(m):
            math_spans.append(m.group(0))
            return f"__MATHSEG_{len(math_spans) - 1}__"
        text = re.sub(r'\$\$[\s\S]+?\$\$|\$[^$\n]+?\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)', _mask_math, text)
        if cls.is_vni(text) and cls.is_tcvn3(text):
            fixed_lines = [cls.convert_vni(ln) if cls.is_vni(ln) else (cls.convert_tcvn3(ln) if cls.is_tcvn3(ln) else ln)
                           for ln in text.splitlines(keepends=True)]
            text = "".join(fixed_lines)
        elif cls.is_vni(text):
            text = cls.convert_vni(text)
        elif cls.is_tcvn3(text):
            text = cls.convert_tcvn3(text)
        if cls.is_viqr(text):
            text = cls.convert_viqr(text)
        text = cls.repair_broken_cmap_vietnamese(text)
        text = re.sub(r'\bCh-ng\b', 'Chương', text)
        text = re.sub(r'\bCH-NG\b', 'CHƯƠNG', text)
        text = re.sub(r'(?<![0-9]),nh\s+s,ng\b', 'ánh sáng', text, flags=re.IGNORECASE)
        text = re.sub(r'(Chương\s+\d+)([A-ZÀ-Ỹ])', r'\1: \2', text)
        text = re.sub(r'\bCHUYẾN\s+V[ẽẼ]\s+DẰM\s+CHẼU\s+UỐN\b', 'CHUYỂN VỊ DẦM CHỊU UỐN', text)
        text = re.sub(r'\bCHẼU\b', 'CHỊU', text)
        for i, m_raw in enumerate(math_spans):
            text = text.replace(f"__MATHSEG_{i}__", m_raw)
        text = unicodedata.normalize("NFC", text)

        try:
            try:
                from .vietnamese_lexical_scorer import VietnameseLexicalScorer as _VLS
            except ImportError:
                from vietnamese_lexical_scorer import VietnameseLexicalScorer as _VLS
            _ev_norm = _VLS.assess_text(text)
            if not (_ev_norm.get("is_foreign_or_ascii") and _ev_norm.get("broken_tokens", 0) == 0):
                text = _VLS.merge_split_vietnamese_syllables(text)
                text = _VLS.split_glued_vietnamese_words(text)
                text = _VLS.repair_post_ocr_and_type3_vietnamese(text)
        except Exception:
            pass

        text = cls.sanitize_control_chars(text)
        text = re.sub(r"(\w+)-\s*\n\s*(\w+)", r"\1\2", text)
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()

    @staticmethod
    def sanitize_control_chars(text: str) -> str:
        """Làm sạch ký tự điều khiển C0/C1 trước khi chấm điểm từ vựng hoặc ghi PostgreSQL."""
        if not text:
            return ""
        cleaned = re.sub(r"(?m)^([ \t]*)\x88([ \t]+)", r"\1•\2", text)
        return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", cleaned)
