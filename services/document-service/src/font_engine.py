import re
import unicodedata

class UniversalFontEngine:
    PDF_LIGATURES = {
        '\ufb00': 'ff',
        '\ufb01': 'fi',
        '\ufb02': 'fl',
        '\ufb03': 'ffi',
        '\ufb04': 'ffl',
        '\ufb05': 'ft',
        '\ufb06': 'st',
        '\u200b': '',
        '\ufeff': '',
        '\u00a0': ' ',
        '\u2018': "'",
        '\u2019': "'",
        '\u201c': '"',
        '\u201d': '"',
    }

    # Bảng ánh xạ đầy đủ Symbol / MT Extra / Wingdings (U+F020..U+F0FF) sang Unicode chuẩn
    SYMBOL_FONT_MAP = {
        '\uf020': ' ', '\uf021': '!', '\uf022': '∀', '\uf023': '#', '\uf024': '∃',
        '\uf025': '%', '\uf026': '&', '\uf027': '∋', '\uf028': '(', '\uf029': ')',
        '\uf02a': '*', '\uf02b': '+', '\uf02c': ',', '\uf02d': '-', '\uf02e': '.', '\uf02f': '/',
        '\uf030': '0', '\uf031': '1', '\uf032': '2', '\uf033': '3', '\uf034': '4',
        '\uf035': '5', '\uf036': '6', '\uf037': '7', '\uf038': '8', '\uf039': '9',
        '\uf03a': ':', '\uf03b': ';', '\uf03c': '<', '\uf03d': '=', '\uf03e': '>', '\uf03f': '?',
        '\uf040': '≅',
        '\uf041': 'Α', '\uf042': 'Β', '\uf043': 'Χ', '\uf044': 'Δ', '\uf045': 'Ε',
        '\uf046': 'Φ', '\uf047': 'Γ', '\uf048': 'Η', '\uf049': 'Ι', '\uf04a': 'ϑ',
        '\uf04b': 'Κ', '\uf04c': 'Λ', '\uf04d': 'Μ', '\uf04e': 'Ν', '\uf04f': 'Ο',
        '\uf050': 'Π', '\uf051': 'Θ', '\uf052': 'Ρ', '\uf053': 'Σ', '\uf054': 'Τ',
        '\uf055': 'Υ', '\uf056': 'ς', '\uf057': 'Ω', '\uf058': 'Ξ', '\uf059': 'Ψ', '\uf05a': 'Ζ',
        '\uf05b': '[', '\uf05c': '∴', '\uf05d': ']', '\uf05e': '⊥', '\uf05f': '_', '\uf060': '‾',
        '\uf061': 'α', '\uf062': 'β', '\uf063': 'χ', '\uf064': 'δ', '\uf065': 'ε',
        '\uf066': 'φ', '\uf067': 'γ', '\uf068': 'η', '\uf069': 'ι', '\uf06a': 'ϕ',
        '\uf06b': 'κ', '\uf06c': 'λ', '\uf06d': 'μ', '\uf06e': 'ν', '\uf06f': 'ο',
        '\uf070': 'π', '\uf071': '•', '\uf072': 'ρ', '\uf073': 'σ', '\uf074': 'τ',
        '\uf075': 'υ', '\uf076': 'ϖ', '\uf077': 'ω', '\uf078': 'ξ', '\uf079': 'ψ', '\uf07a': 'ζ',
        '\uf07b': '{', '\uf07c': '|', '\uf07d': '}', '\uf07e': '~',
        '\uf095': '•', '\uf096': '–', '\uf097': '•', '\uf098': '•', '\uf09e': '•', '\uf09f': '•',
        '\uf0a0': ' ', '\uf0a1': 'ϒ', '\uf0a2': '′', '\uf0a3': '≤', '\uf0a4': '/',
        '\uf0a5': '∞', '\uf0a6': 'ƒ', '\uf0a7': '•', '\uf0a8': '•', '\uf0a9': '♥', '\uf0aa': '♠',
        '\uf0ab': '↔', '\uf0ac': '←', '\uf0ad': '↑', '\uf0ae': '→', '\uf0af': '↓',
        '\uf0b0': '°', '\uf0b1': '±', '\uf0b2': '″', '\uf0b3': '≥', '\uf0b4': '×',
        '\uf0b5': '∝', '\uf0b6': '∂', '\uf0b7': '•', '\uf0b8': '÷', '\uf0b9': '≠',
        '\uf0ba': '≡', '\uf0bb': '≈', '\uf0bc': '…', '\uf0bd': '|', '\uf0be': '—', '\uf0bf': '↵',
        '\uf0c0': 'ℵ', '\uf0c1': 'ℑ', '\uf0c2': 'ℜ', '\uf0c3': '℘', '\uf0c4': '⊗',
        '\uf0c5': '⊕', '\uf0c6': '∅', '\uf0c7': '∩', '\uf0c8': '∪', '\uf0c9': '⊃',
        '\uf0ca': '⊇', '\uf0cb': '⊄', '\uf0cc': '⊂', '\uf0cd': '⊆', '\uf0ce': '∈', '\uf0cf': '∉',
        '\uf0d0': '∠', '\uf0d1': '∇', '\uf0d2': '®', '\uf0d3': '©', '\uf0d4': '™',
        '\uf0d5': '∏', '\uf0d6': '√', '\uf0d7': '·', '\uf0d8': '•', '\uf0d9': '∧',
        '\uf0da': '∨', '\uf0db': '⇔', '\uf0dc': '⇐', '\uf0dd': '⇑', '\uf0de': '⇒', '\uf0df': '⇓',
        '\uf0e0': '→', '\uf0e1': '⟨', '\uf0e2': '®', '\uf0e3': '©', '\uf0e4': '™',
        '\uf0e5': '∑', '\uf0e6': '(', '\uf0e7': '|', '\uf0e8': '(', '\uf0e9': '⌈',
        '\uf0ea': '|', '\uf0eb': '⌊', '\uf0ec': '{', '\uf0ed': '{', '\uf0ee': '}', '\uf0ef': '|',
        '\uf0f0': ' ', '\uf0f1': '⟩', '\uf0f2': '∫', '\uf0f3': '∫', '\uf0f4': '|', '\uf0f5': '∫',
        '\uf0f6': ')', '\uf0f7': '|', '\uf0f8': ')', '\uf0f9': '⌉', '\uf0fa': '|', '\uf0fb': '⌋',
        '\uf0fc': '✓', '\uf0fd': '}', '\uf0fe': '}', '\uf0ff': ' ',
    }
    _SYMBOL_MATRIX_EXTENDERS_RE = re.compile(r'[\uf8e5-\uf8fe]')
    _SYMBOL_TRANSLATE_TABLE = str.maketrans(SYMBOL_FONT_MAP)
    _LIGATURES_TRANSLATE_TABLE = str.maketrans({
        '\ufb00': 'ff',
        '\ufb01': 'fi',
        '\ufb02': 'fl',
        '\ufb03': 'ffi',
        '\ufb04': 'ffl',
        '\ufb05': 'ft',
        '\ufb06': 'st',
        '\u200b': '',
        '\ufeff': '',
        '\u00a0': ' ',
        '\u2018': "'",
        '\u2019': "'",
        '\u201c': '"',
        '\u201d': '"',
    })

    @classmethod
    def clean_symbol_font_chars(cls, text: str) -> str:
        """Quy đổi ký tự PUA của font Symbol / MT Extra / Wingdings về ký hiệu toán & liệt kê chuẩn (C-speed)."""
        if not text:
            return ""
        # Bỏ qua ngay nếu không có ký tự nào trong vùng PUA Symbol/MT Extra
        if all(ord(c) < 0xF020 for c in text):
            return text
        text = text.translate(cls._SYMBOL_TRANSLATE_TABLE)
        if any('\uf8e5' <= c <= '\uf8fe' for c in text):
            text = cls._SYMBOL_MATRIX_EXTENDERS_RE.sub('', text)
        if any('\uf020' <= c <= '\uf0ff' for c in text):
            text = re.sub(r'[\uf020-\uf0ff]', '•', text)
        return text

    TCVN3_MAP = {
        # Lowercase
        '\xb8': 'á',   # ¸
        '\xb5': 'à',   # µ (micro sign)
        '\u03bc': 'à', # μ (greek mu in words)
        '\xb6': 'ả',   # ¶
        '\xb7': 'ã',   # ·
        '\xb9': 'ạ',   # ¹
        '\xa8': 'ă',   # ¨
        '\xbb': 'ằ',   # »
        '\xbe': 'ắ',   # ¾
        '\xbc': 'ẳ',   # ¼
        '\xbd': 'ẵ',   # ½
        '\xc6': 'ặ',   # Æ
        '\xa9': 'â',   # ©
        '\xc7': 'ầ',   # Ç
        '\xca': 'ấ',   # Ê
        '\xc8': 'ẩ',   # È
        '\xc9': 'ẫ',   # É
        '\xcb': 'ậ',   # Ë
        '\xcc': 'è',   # Ì
        '\xd0': 'é',   # Ð
        '\xce': 'ẻ',   # Î
        '\xcf': 'ẽ',   # Ï
        '\xd1': 'ẹ',   # Ñ
        '\xaa': 'ê',   # ª
        '\xd5': 'ế',   # Õ
        '\xd2': 'ề',   # Ò
        '\xd3': 'ể',   # Ó
        '\xd4': 'ễ',   # Ô
        '\xd6': 'ệ',   # Ö
        '\xdd': 'í',   # Ý
        '\xd7': 'ì',   # ×
        '\xd8': 'ỉ',   # Ø
        '\xdc': 'ĩ',   # Ü
        '\xde': 'ị',   # Þ
        '\xdf': 'ò',   # ß
        '\xe3': 'ó',   # ã
        '\xe1': 'ỏ',   # á
        '\xe2': 'õ',   # â
        '\xe4': 'ọ',   # ä
        '\xab': 'ô',   # «
        '\xe8': 'ố',   # è
        '\xe5': 'ồ',   # å
        '\xe6': 'ổ',   # æ
        '\xe7': 'ỗ',   # ç
        '\xe9': 'ộ',   # é
        '\xac': 'ơ',   # ¬
        '\xed': 'ớ',   # í
        '\xea': 'ờ',   # ê
        '\xeb': 'ở',   # ë
        '\xec': 'ỡ',   # ì
        '\xee': 'ợ',   # î
        '\xef': 'ù',   # ï
        '\xf3': 'ú',   # ó
        '\xf1': 'ủ',   # ñ
        '\xf2': 'ũ',   # ò
        '\xf4': 'ụ',   # ô
        '\xad': 'ư',   # soft hyphen
        '\x96': 'ư',   # en-dash
        '\xf8': 'ứ',   # ø
        '\xf5': 'ừ',   # õ
        '\xf6': 'ử',   # ö
        '\xf7': 'ữ',   # ÷
        '\xf9': 'ự',   # ù
        '\xfa': 'ỳ',   # ú
        '\xfd': 'ý',   # ý
        '\xfb': 'ỷ',   # û
        '\xfc': 'ỹ',   # ü
        '\xfe': 'ỵ',   # þ
        '\xae': 'đ',   # ®

        # Capitals in TCVN3
        '\xa1': 'Ă',   # ¡
        '\xa2': 'Â',   # ¢
        '\xa3': 'Đ',   # £
        '\xa7': 'Đ',   # §
        '\xa4': 'Ê',   # ¤
        '\xa5': 'Ô',   # ¥
        '\xa6': 'Ơ',   # ¦
    }

    VNI_WINDOWS_MAP = [
        # Chữ hoa 2 ký tự ghép VNI
        ('AÁ', 'Ấ'), ('AÀ', 'Ầ'), ('AẢ', 'Ẩ'), ('AÃ', 'Ẫ'), ('AẠ', 'Ậ'),
        ('AÉ', 'Ắ'), ('AÈ', 'Ằ'), ('AẺ', 'Ẳ'), ('AẼ', 'Ẵ'), ('AẸ', 'Ặ'),
        ('AÅ', 'Ẩ'), ('AÄ', 'Ậ'), ('AÊ', 'Ă'), ('AÂ', 'Â'),
        ('EÁ', 'Ế'), ('EÀ', 'Ề'), ('EẢ', 'Ể'), ('EÃ', 'Ễ'), ('EẠ', 'Ệ'),
        ('EÅ', 'Ể'), ('EÄ', 'Ệ'), ('EÂ', 'Ê'),
        ('OÁ', 'Ố'), ('OÀ', 'Ồ'), ('OẢ', 'Ổ'), ('OÃ', 'Ỗ'), ('OẠ', 'Ộ'),
        ('OÅ', 'Ổ'), ('OÄ', 'Ộ'), ('OÂ', 'Ô'),
        ('ÔÁ', 'Ớ'), ('ÔÀ', 'Ờ'), ('ÔẢ', 'Ở'), ('ÔÃ', 'Ỡ'), ('ÔẠ', 'Ợ'),
        ('ÔÙ', 'Ớ'), ('ÔØ', 'Ờ'), ('ÔÛ', 'Ở'), ('ÔÕ', 'Ỡ'), ('ÔÏ', 'Ợ'),
        ('ÖÁ', 'Ứ'), ('ÖÀ', 'Ừ'), ('ÖẢ', 'Ử'), ('ÖÃ', 'Ữ'), ('ÖẠ', 'Ự'),
        ('ÖÙ', 'Ứ'), ('ÖØ', 'Ừ'), ('ÖÛ', 'Ử'), ('ÖÕ', 'Ữ'), ('ÖÏ', 'Ự'),
        ('UÁ', 'Ú'), ('UÀ', 'Ù'), ('UẢ', 'Ủ'), ('UÃ', 'Ũ'), ('UẠ', 'Ụ'),
        ('UÙ', 'Ú'), ('UØ', 'Ù'), ('UÛ', 'Ủ'), ('UÕ', 'Ũ'), ('UÏ', 'Ụ'),
        ('AÙ', 'Á'), ('AØ', 'À'), ('AÛ', 'Ả'), ('AÕ', 'Ã'), ('AÏ', 'Ạ'),
        ('EÙ', 'É'), ('EØ', 'È'), ('EÛ', 'Ẻ'), ('EÕ', 'Ẽ'), ('EÏ', 'Ẹ'),
        ('OÙ', 'Ó'), ('OØ', 'Ò'), ('OÛ', 'Ỏ'), ('OÕ', 'Õ'), ('OÏ', 'Ọ'),
        ('YÙ', 'Ý'), ('YØ', 'Ỳ'), ('YÛ', 'Ỷ'), ('YÕ', 'Ỹ'),

        # Chữ thường 2 ký tự ghép VNI
        ('öôù', 'ướ'), ('öôø', 'ườ'), ('öôû', 'ưở'), ('öôõ', 'ưỡ'), ('öôï', 'ượ'), ('öô', 'ươ'),
        ('ÖÔÙ', 'ƯỚ'), ('ÖÔØ', 'ƯỜ'), ('ÖÔÛ', 'ƯỞ'), ('ÖÔÕ', 'ƯỠ'), ('ÖÔÏ', 'ƯỢ'), ('ÖÔ', 'ƯƠ'),
        ('ÖÔÁ', 'ƯỚ'), ('ÖÔÀ', 'ƯỜ'), ('ÖÔẢ', 'ƯỞ'), ('ÖÔÃ', 'ƯỠ'), ('ÖÔẠ', 'ƯỢ'),
        ('öôù', 'ướ'), ('öôá', 'ướ'), ('öôà', 'ườ'), ('öôả', 'ưở'), ('öôã', 'ưỡ'), ('öôạ', 'ượ'),
        ('aù', 'á'), ('aø', 'à'), ('aû', 'ả'), ('aõ', 'ã'), ('aï', 'ạ'),
        ('aê', 'ă'), ('aé', 'ắ'), ('aè', 'ằ'), ('aú', 'ẳ'), ('aü', 'ẵ'), ('aë', 'ặ'),
        ('aâ', 'â'), ('aá', 'ấ'), ('aà', 'ầ'), ('aå', 'ẩ'), ('aã', 'ẫ'), ('aä', 'ậ'),
        ('eù', 'é'), ('eø', 'è'), ('eû', 'ẻ'), ('eõ', 'ẽ'), ('eï', 'ẹ'),
        ('eâ', 'ê'), ('eá', 'ế'), ('eà', 'ề'), ('eå', 'ể'), ('eã', 'ễ'), ('eä', 'ệ'),
        ('où', 'ó'), ('oø', 'ò'), ('oû', 'ỏ'), ('oõ', 'õ'), ('oï', 'ọ'),
        ('oâ', 'ô'), ('oá', 'ố'), ('oà', 'ồ'), ('oå', 'ổ'), ('oã', 'ỗ'), ('oä', 'ộ'),
        ('ôù', 'ớ'), ('ôø', 'ờ'), ('ôû', 'ở'), ('ôõ', 'ỡ'), ('ôï', 'ợ'),
        ('uù', 'ú'), ('uø', 'ù'), ('uû', 'ủ'), ('uõ', 'ũ'), ('uï', 'ụ'),
        ('öù', 'ứ'), ('öø', 'ừ'), ('öû', 'ử'), ('öõ', 'ữ'), ('öï', 'ự'),
        ('yù', 'ý'), ('yø', 'ỳ'), ('yû', 'ỷ'), ('yõ', 'ỹ'),

        # Ký tự đặc biệt và từ khóa VNI
        ('CHUYEÅN', 'CHUYỂN'), ('CHUYEẢN', 'CHUYỂN'), ('DAÀM', 'DẦM'),
        ('CHÒU', 'CHỊU'), ('UOÁN', 'UỐN'), ('Ñ', 'Đ'), ('ñ', 'đ'),
        ('æ', 'ỉ'), ('î', 'ỵ'), ('Î', 'Ỵ')
    ]

    # VIQR mapping dictionary
    VIQR_MAP = [
        ("a(^'", "ắ"), ("a(^`", "ằ"), ("a(^?", "ẳ"), ("a(^~", "ẵ"), ("a(^.", "ặ"),
        ("a('", "ắ"), ("a(`", "ằ"), ("a(?", "ẳ"), ("a(~", "ẵ"), ("a(.", "ặ"), ("a(", "ă"),
        ("A(^'", "Ắ"), ("A(^`", "Ằ"), ("A(^?", "Ẳ"), ("A(^~", "Ẵ"), ("A(^.", "Ặ"),
        ("A('", "Ắ"), ("A(`", "Ằ"), ("A(?", "Ẳ"), ("A(~", "Ẵ"), ("A(.", "Ặ"), ("A(", "Ă"),

        ("a^'", "ấ"), ("a^`", "ầ"), ("a^?", "ẩ"), ("a^~", "ẫ"), ("a^.", "ậ"), ("a^", "â"),
        ("A^'", "Ấ"), ("A^`", "Ầ"), ("A^?", "Ẩ"), ("A^~", "Ẫ"), ("A^.", "Ậ"), ("A^", "Â"),

        ("e^'", "ế"), ("e^`", "ề"), ("e^?", "ể"), ("e^~", "ễ"), ("e^.", "ệ"), ("e^", "ê"),
        ("E^'", "Ế"), ("E^`", "Ề"), ("E^?", "Ể"), ("E^~", "Ễ"), ("E^.", "Ệ"), ("E^", "Ê"),

        ("o^'", "ố"), ("o^`", "ồ"), ("o^?", "ổ"), ("o^~", "ỗ"), ("o^.", "ộ"), ("o^", "ô"),
        ("O^'", "Ố"), ("O^`", "Ồ"), ("O^?", "Ổ"), ("O^~", "Ỗ"), ("O^.", "Ộ"), ("O^", "Ô"),

        ("o+'", "ớ"), ("o+`", "ờ"), ("o+?", "ở"), ("o+~", "ỡ"), ("o+.", "ợ"), ("o+", "ơ"),
        ("O+'", "Ớ"), ("O+`", "Ờ"), ("O+?", "Ở"), ("O+~", "Ỡ"), ("O+.", "Ợ"), ("O+", "Ơ"),
        ("o*'", "ớ"), ("o*`", "ờ"), ("o*?", "ở"), ("o*~", "ỡ"), ("o*.", "ợ"), ("o*", "ơ"),

        ("u+'", "ứ"), ("u+`", "ừ"), ("u+?", "ử"), ("u+~", "ữ"), ("u+.", "ự"), ("u+", "ư"),
        ("U+'", "Ứ"), ("U+`", "Ừ"), ("U+?", "Ử"), ("U+~", "Ữ"), ("U+.", "Ự"), ("U+", "Ư"),
        ("u*'", "ứ"), ("u*`", "ừ"), ("u*?", "ử"), ("u*~", "ữ"), ("u*.", "ự"), ("u*", "ư"),

        ("dd", "đ"), ("d-", "đ"), ("DD", "Đ"), ("D-", "Đ"),

        ("a'", "á"), ("a`", "à"), ("a?", "ả"), ("a~", "ã"), ("a.", "ạ"),
        ("A'", "Á"), ("A`", "À"), ("A?", "Ả"), ("A~", "Ã"), ("A.", "Ạ"),
        ("e'", "é"), ("e`", "è"), ("e?", "ẻ"), ("e~", "ẽ"), ("e.", "ẹ"),
        ("E'", "É"), ("E`", "È"), ("E?", "Ẻ"), ("E~", "Ẽ"), ("E.", "Ẹ"),
        ("i'", "í"), ("i`", "ì"), ("i?", "ỉ"), ("i~", "ĩ"), ("i.", "ị"),
        ("I'", "Í"), ("I`", "Ì"), ("I?", "Ỉ"), ("I~", "Ĩ"), ("I.", "Ị"),
        ("o'", "ó"), ("o`", "ò"), ("o?", "ỏ"), ("o~", "õ"), ("o.", "ọ"),
        ("O'", "Ó"), ("O`", "Ò"), ("O?", "Ỏ"), ("O~", "Õ"), ("O.", "Ọ"),
        ("u'", "ú"), ("u`", "ù"), ("u?", "ủ"), ("u~", "ũ"), ("u.", "ụ"),
        ("U'", "Ú"), ("U`", "Ù"), ("U?", "Ủ"), ("U~", "Ũ"), ("U.", "Ụ"),
        ("y'", "ý"), ("y`", "ỳ"), ("y?", "ỷ"), ("y~", "ỹ"), ("y.", "ỵ"),
        ("Y'", "Ý"), ("Y`", "Ỳ"), ("Y?", "Ỷ"), ("Y~", "Ỹ"), ("Y.", "Ỵ"),
    ]

    @classmethod
    def clean_pdf_ligatures(cls, text: str) -> str:
        if not text:
            return ""
        if all(ord(c) < 0xA0 for c in text):
            return text
        text = text.translate(cls._LIGATURES_TRANSLATE_TABLE)
        return cls.clean_symbol_font_chars(text)

    # Chỉ các ký tự Unicode tiếng Việt > U+00FF (chắc chắn là Unicode chuẩn, không trùng Latin-1)
    _UNICODE_VI_RE = re.compile(
        r'[\u0102\u0103\u0110\u0111\u0128\u0129\u0168\u0169\u01a0\u01a1\u01af\u01b0\u1ea0-\u1ef9]'
    )
    # Các ký tự Latin-1 có thể là chữ Việt Unicode chuẩn (À-Ý à-ý) — chỉ bảo vệ khi tạo thành âm tiết Việt hợp lệ
    _LATIN1_VI_RE = re.compile(r'[ÀÁÂÈÉÊÌÍÒÓÔÕÙÚÝàáâèéêìíòóôõùúý]')
    # Chỉ đưa ký tự TCVN3 ĐỘC QUYỀN vào bộ kích hoạt;
    # Các dấu toán/ký hiệu dùng chung trong sách khoa học ('·', '÷', '§', '¶', '¹', '¼', '½', '¾', '©', '®', '¬', '¨', 'ß', '-', 'µ', 'μ')
    # CHỈ kích hoạt khi đứng cạnh chữ cái trong cùng một từ (tránh biến a·b, § 4, ©2003, Rn×k, −E thành mojibake)!
    _TCVN3_STRONG_CHAR_RE = re.compile(
        r'[¸»Æª«¡¢£¤¥¦øþÑØÞÜÖÇËÎÏåæëîïñû]'
        r'|(?:[a-z][ÕÓÔÒÈÉÊÌÍÝ])'
        r'|(?:[a-zA-Z\xa1-\xfe®§][®§¶·¹¨»¾¼½©¬÷\xad\xb5\u03bc])'
        r'|(?:[®§¶·¹¨»¾¼½©¬÷\xad\xb5\u03bc][a-zA-Z\xa1-\xfe®§])'
    )
    _TCVN3_MIXED_HYPHEN_CHECK_RE = re.compile(r'[®§¸¶·¹¨»¾¼½Æ©ª«¬¡¢£¤¥¦ø÷þßÐÑØÞÜÕÖÇËÎÏåæëîïñû]')
    _UNIT_WORD_RE = re.compile(r'^(?:μ|µ)?(?:m|s|g|A|V|F|l|L|m[23]?|kg|cm|mm|nm|km)$')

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
        # Nếu là từ chứa dấu Latin-1 (THÔNG, HÓA, CHÍNH, TRÌNH, GÕ...) và hợp âm tiết Việt, không có dấu hiệu TCVN3 -> là Unicode chuẩn!
        if cls._LATIN1_VI_RE.search(token) and not cls._TCVN3_STRONG_CHAR_RE.search(token):
            return cls._is_valid_vn_syllable(token)
        return False

    @classmethod
    def _has_strong_tcvn3_token(cls, token: str) -> bool:
        if not token or cls._UNIT_WORD_RE.match(token):
            return False
        if cls._UNICODE_VI_RE.search(token):
            return False
        # Từ tiếng Đức hợp lệ (chứa ß cạnh nguyên âm/phụ âm Latin thường)
        if 'ß' in token and re.fullmatch(r'[A-Za-zäöüÄÖÜß]+', token):
            return False
        # Bảo vệ dấu trừ toán học Unicode (\u2212) và dấu gạch nối ASCII trong sách tiếng Anh/Toán thuần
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
        # Bảo vệ ký hiệu toán đứng đầu bằng dấu trừ (vd: −L, −r, −E, −x, −R) kể cả khi nằm trong span VnTime
        if re.match(r'^[-\xad\u2212\u0096](?:[A-Za-z0-9]+)$', token):
            tail = token[1:].lower()
            is_valid_leading_u_horn = tail in ("a", "c", "i", "m", "n", "ng", "t", "u")
            if not is_valid_leading_u_horn:
                return token
        # Chỉ chuyển soft-hyphen / dấu trừ thành 'ư' khi thực sự là font .Vn*/Type3 (force_span=True)
        # hoặc từ đó đã chứa ít nhất 1 ký tự TCVN3 độc quyền (tuyệt đối không biến −E / e−x thành ưE / eưx)
        has_tcvn3_companion = bool(cls._TCVN3_MIXED_HYPHEN_CHECK_RE.search(token))
        if force_span or has_tcvn3_companion:
            token = re.sub(r'([a-zA-Z\xa1-\xfe®§])[-\xad\u2212\u0096]', r'\1ư', token)
            token = re.sub(r'[-\xad\u2212\u0096]([a-zA-Z\xa1-\xfe®§])', r'ư\1', token)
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
        """Kiểm tra xem văn bản có chứa bất kỳ dòng/từ nào mang dấu hiệu TCVN3 / ABC không (hỗ trợ văn bản trộn lẫn Unicode + TCVN3)."""
        if not text:
            return False
        for line in text.splitlines():
            tokens = re.findall(r'[^\s,.;:!?()\[\]{}"\'/]+', line)
            if any(cls._has_strong_tcvn3_token(tok) for tok in tokens):
                return True
        return False

    @classmethod
    def convert_tcvn3(cls, text: str) -> str:
        """Chuyển đổi bảng mã TCVN3 (.VnTime, .VnArial) sang Unicode UTF-8 chuẩn theo từng dòng/từ, không làm hỏng từ Unicode có sẵn."""
        if not text:
            return ""

        # Bảo vệ đơn vị đo lường micrômét (μm) và biến số micro
        text = re.sub(r'(\d+)(\s*)μm\b', r'\1\2__MICRON_UNIT__', text)
        text = re.sub(r'\bμm\b', '__MICRON_UNIT__', text)

        out_lines = []
        for line in text.splitlines(keepends=True):
            parts = re.split(r'(\s+|[,.;:!?()\[\]{}"\'/]+)', line)
            line_has_strong = any(cls._has_strong_tcvn3_token(p) for p in parts if p)
            if not line_has_strong:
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

        converted = "".join(out_lines)
        converted = converted.replace('__MICRON_UNIT__', 'μm')
        return converted

    @classmethod
    def is_vni(cls, text: str) -> bool:
        """Kiểm tra văn bản có phải bảng mã VNI-Windows không (bỏ qua các âm tiết Unicode sạch như TOÀN, TOÁN, CHUYỂN)."""
        if not text:
            return False
        vni_markers = (
            'CHUYEÅN', 'CHUYEẢN', 'CHÒU', 'DAÀM', 'UOÁN', 'EÅ', 'EẢ',
            'aù', 'aø', 'aû', 'aõ', 'aï', 'eù', 'eø', 'eû', 'eõ', 'eï',
            'où', 'oø', 'oû', 'oõ', 'oï', 'uù', 'uø', 'uû', 'uõ', 'uï',
            'aâ', 'aá', 'aà', 'aå', 'aã', 'aä', 'aê', 'aé', 'aè',
            'eâ', 'eá', 'eà', 'eå', 'eã', 'eä',
            'oâ', 'oá', 'oà', 'oå', 'oã', 'oä',
            'öù', 'öø', 'öû', 'öõ', 'öï', 'öô', 'ôù', 'ôø', 'ôû', 'ôõ', 'ôï',
            'ñoä', 'ñöô', 'ñieä', 'ñieàu', 'ñaàu', 'ñoà', 'ñònh',
            'AÙ', 'AØ', 'AÛ', 'AÕ', 'AÏ', 'EÙ', 'EØ', 'EÛ', 'EÕ', 'EÏ',
            'OÙ', 'OØ', 'OÛ', 'OÕ', 'OÏ', 'UÙ', 'UØ', 'UÛ', 'UÕ', 'UÏ',
            'AÁ', 'AÀ', 'EÁ', 'EÀ', 'OÁ', 'OÀ', 'ÖÁ', 'ÖÙ',
        )
        tokens = re.findall(r'[^\s,.;:!?()\[\]{}"\'/]+', text)
        for tok in tokens:
            if cls._UNICODE_VI_RE.search(tok) or cls._is_valid_vn_syllable(tok):
                continue
            if any(m in tok for m in vni_markers):
                return True
            if re.fullmatch(r'VÒ', tok):
                return True
        return False

    @classmethod
    def _replace_vni_isolated_i_marks(cls, text: str, include_tilde: bool = False) -> str:
        """Chỉ chuyển ò->ị / ó->ĩ trong token VNI hoặc từ không phải âm tiết Unicode Việt hợp lệ (bảo toàn dòng, phòng, vòng, đòi...)."""
        parts = re.split(r'(\s+|[,.;:!?()\[\]{}"\'/]+)', text)
        out = []
        for p in parts:
            if not p or re.match(r'^[\s,.;:!?()\[\]{}"\'/]+$', p):
                out.append(p)
                continue
            if not any(ch in p for ch in ('ò', 'Ò', 'ó', 'Ó')):
                out.append(p)
                continue
            # Nếu token đã là âm tiết tiếng Việt Unicode hợp lệ (dòng, phòng, vòng, đòi, bóng,óng...) -> KHÔNG chạm!
            if cls._is_valid_vn_syllable(p):
                out.append(p)
                continue
            fixed = re.sub(r'(?<![oO])ò', 'ị', p)
            fixed = re.sub(r'(?<![oO])Ò', 'Ị', fixed)
            if include_tilde:
                fixed = re.sub(r'(?<![oO])ó', 'ĩ', fixed)
                fixed = re.sub(r'(?<![oO])Ó', 'Ĩ', fixed)
            out.append(fixed)
        return "".join(out)

    @classmethod
    def convert_vni(cls, text: str, is_vni_font_span: bool = False) -> str:
        """Chuyển đổi bảng mã VNI-Windows sang Unicode UTF-8"""
        if not text:
            return ""
        text = re.sub(r'\bVÒ\b', 'VỊ', text)
        text = re.sub(r'\bCHÒU\b', 'CHỊU', text)
        text = re.sub(r'\bDAÀM\b', 'DẦM', text)
        text = re.sub(r'\bUOÁN\b', 'UỐN', text)
        text = re.sub(r'\bCHUYEÅN\b|\bCHUYEẢN\b', 'CHUYỂN', text)

        # Quan trọng: đổi ò->ị, ó->ĩ (trong VNI gốc) TRƯỚC khi VNI_WINDOWS_MAP tạo ra ò/ó mới từ oø/où,
        # và bảo toàn tuyệt đối các âm tiết tiếng Việt Unicode sạch (dòng, phòng, vòng, đòi...).
        is_vni_ctx = is_vni_font_span or cls.is_vni(text)
        has_vni_exclusive = any(ch in text for ch in ('ö', 'Ö', 'ñ', 'Ñ'))
        if is_vni_ctx or has_vni_exclusive:
            text = cls._replace_vni_isolated_i_marks(text, include_tilde=is_vni_font_span)

        for old, new in cls.VNI_WINDOWS_MAP:
            if old in text:
                text = text.replace(old, new)
        # Xử lý tổ hợp ö + nguyên âm ơ đã dựng sẵn (trường hợp trộn span VNI + Unicode: löợng -> lượng, döới -> dưới, töông -> tương)
        text = text.replace('Öơ', 'Ươ').replace('Öờ', 'Ườ').replace('Öớ', 'Ướ').replace('Öở', 'Ưở').replace('Öỡ', 'Ưỡ').replace('Öợ', 'Ượ')
        text = text.replace('öơ', 'ươ').replace('öờ', 'ườ').replace('öớ', 'ướ').replace('öở', 'ưở').replace('öỡ', 'ưỡ').replace('öợ', 'ượ')
        text = text.replace('ÖƠ', 'ƯƠ').replace('ÖỜ', 'ƯỜ').replace('ÖỚ', 'ƯỚ').replace('ÖỞ', 'ƯỞ').replace('ÖỠ', 'ƯỠ').replace('ÖỢ', 'ƯỢ')
        if is_vni_ctx or has_vni_exclusive:
            text = text.replace('ö', 'ư').replace('Ö', 'Ư').replace('ñ', 'đ').replace('Ñ', 'Đ')
        return text

    @classmethod
    def is_viqr(cls, text: str) -> bool:
        """
        Kiểm tra văn bản có thực sự là bảng gõ thô VIQR hay không.
        KHÔNG bắt 'dd' hay dấu '.'/''' đơn thuần để tránh phá hỏng tài liệu tiếng Anh (additional, Java., WILEY.COM...).
        """
        if not text:
            return False
        viqr_matches = re.findall(r'\b[A-Za-z]*(?:[aeo]\^[`\'?~.]|[ou]\+[`\'?~.]|a\([`\'?~.])[A-Za-z]*\b', text, re.IGNORECASE)
        return len(viqr_matches) >= 4

    @classmethod
    def convert_viqr(cls, text: str) -> str:
        """Chuyển đổi ký hiệu VIQR sang Unicode UTF-8 chuẩn"""
        if not text:
            return ""
        for old, new in cls.VIQR_MAP:
            if old in text:
                text = text.replace(old, new)
        return text

    @classmethod
    def repair_broken_cmap_vietnamese(cls, text: str) -> str:
        """
        Khôi phục văn bản tiếng Việt từ file PDF có bảng ToUnicode CMap bị lệch ký tự ISO-8859-1 sang Unicode khác
        (ví dụ: 'liờn hợp' -> 'liên hợp', 'trờn' -> 'trên', 'cỏc' -> 'các', 'khụng' -> 'không', 'hỳt' -> 'hút',
        'phõn' -> 'phân', 'tớnh' -> 'tính', 'nhúm' -> 'nhóm', 'kộo' -> 'kéo').
        Chỉ kích hoạt khi phát hiện >= 2 từ dấu hiệu đặc trưng để tránh ảnh hưởng văn bản chuẩn.
        """
        if not text:
            return ""
        sig = re.findall(
            r'\b(?:liờn|trờn|nờn|siờu|nguyờn|cỏc|tỏc|khỏc|nhỏnh|khụng|gõy|phõn|nhõn|hỳt|tớnh|tớch|hỡnh|trỡnh|bỡnh|đỡnh|chỡnh|phớa|kộo|nhúm|đú|chỳ)\b',
            text,
            re.IGNORECASE,
        )
        if len(sig) < 2:
            return text

        # 1. Thay thế nhóm âm tiết chắc chắn bị lệch dấu (cẩn trọng giữ từ hợp lệ như 'độ', 'một', 'bền')
        res = text
        # ỡnh -> ình (tiếng Việt chuẩn không có vần 'ỡnh')
        res = re.sub(r'\b([bcdfghklmnpqrstvx]|ch|gh|kh|ng|nh|ph|qu|th|tr|gi)ỡ(nh|n|p|t)\b', r'\1ì\2', res)
        res = re.sub(r'\b([BCDFGHKLMNPQRSTVX]|CH|GH|KH|NG|NH|PH|QU|TH|TR|GI)Ỡ(NH|N|P|T)\b', r'\1Ì\2', res)
        res = re.sub(r'\btớch\b', 'tích', res)
        res = re.sub(r'\bTớch\b', 'Tích', res)
        res = re.sub(r'\bTỚCH\b', 'TÍCH', res)
        # ờ -> ê trong âm tiết có vần đóng (trừ 'ườ' như Thường, đường, trường...)
        res = re.sub(r'(?<![ưƯ])ờ([ncmptu]|ng|nh|ch)\b', r'ê\1', res, flags=re.IGNORECASE)
        res = re.sub(r'(?<![ưƯ])Ờ([NCMPUT]|NG|NH|CH)\b', r'Ê\1', res)
        # ỳ -> ú trước phụ âm cuối (vì tiếng Việt chuẩn không có vần 'ỳ' + phụ âm cuối)
        res = re.sub(r'ỳ([tcnmp]|ng|nh|ch|i)\b', r'ú\1', res)
        res = re.sub(r'Ỳ([TCNMP]|NG|NH|CH|I)\b', r'Ú\1', res)
        # ỏ -> á trong các vần/từ đặc trưng
        res = re.sub(r'ỏ([ctnmp]|ng|nh|ch|i|y)\b', r'á\1', res)
        res = re.sub(r'\bgiỏ\b', 'giá', res, flags=re.IGNORECASE)
        # õ -> â trong các âm tiết không phải 'rõ / võ / mõ / lõm'
        res = re.sub(r'(?<![rRvVmM])õ([nyum]|ng|nh)\b', r'â\1', res)
        # ụ -> ô trong các từ đặc trưng (khụng, cụng, đụng, thụng, sụi, nụi, lụi, tụi...)
        res = re.sub(r'\b(kh|c|đ|th|n|m|s|l)ụ(ng|i)\b', r'\1ô\2', res, flags=re.IGNORECASE)
        res = re.sub(r'\bdựng\b', 'dùng', res)  # xử lý 'chưa dựng' -> 'chưa dùng'
        res = re.sub(r'\bngtử([a-zA-Zà-ỹ])', r'ngtử \1', res)

        word_map = [
            (r'\bcú\b', 'có'), (r'\bCú\b', 'Có'),
            (r'\bđú\b', 'đó'), (r'\bĐú\b', 'Đó'),
            (r'\bnhúm\b', 'nhóm'), (r'\bNhúm\b', 'Nhóm'),
            (r'\btớnh\b', 'tính'), (r'\bTớnh\b', 'Tính'),
            (r'\bphớa\b', 'phía'), (r'\bPhớa\b', 'Phía'),
            (r'\bkhớ\b', 'khí'), (r'\bchớnh\b', 'chính'),
            (r'\bvớ\b', 'ví'), (r'\bớt\b', 'ít'),
            (r'\bkộo\b', 'kéo'), (r'\bKộo\b', 'Kéo'),
            (r'\bphộp\b', 'phép'), (r'\bkộm\b', 'kém'),
            (r'\bngtử', 'ngtử'),  # giữ nguyên viết tắt gốc
            (r'\bchỳ\b', 'chú'), (r'\bcỳ\b', 'cú'),
        ]
        for pat, rep in word_map:
            res = re.sub(pat, rep, res)
        return res

    @classmethod
    def normalize_vietnamese_text(cls, text: str) -> str:
        """Quy trình chuẩn hóa toàn diện: PDF Ligatures -> TCVN3 / VNI / VIQR -> broken CMap -> Unicode NFC"""
        if not text:
            return ""

        # 1. Khử ligature PDF và ký tự Unicode PUA cũ Ƣ/ƣ -> Ư/ư
        text = cls.clean_pdf_ligatures(text)
        text = text.replace("\u01a2", "Ư").replace("\u01a3", "ư")

        # 2. Phát hiện & chuyển đổi bảng mã cũ (kiểm tra VNI theo từng dòng trước để tránh TCVN3 ăn nhầm ký tự ï/ä/ö của VNI!)
        if cls.is_vni(text) and cls.is_tcvn3(text):
            fixed_lines = []
            for ln in text.splitlines(keepends=True):
                if cls.is_vni(ln):
                    fixed_lines.append(cls.convert_vni(ln))
                elif cls.is_tcvn3(ln):
                    fixed_lines.append(cls.convert_tcvn3(ln))
                else:
                    fixed_lines.append(ln)
            text = "".join(fixed_lines)
        elif cls.is_vni(text):
            text = cls.convert_vni(text)
        elif cls.is_tcvn3(text):
            text = cls.convert_tcvn3(text)
        if cls.is_viqr(text):
            text = cls.convert_viqr(text)

        # 2b. Khôi phục văn bản từ PDF có bảng CMap bị lệch ký tự (liờn -> liên, cỏc -> các, khụng -> không...)
        text = cls.repair_broken_cmap_vietnamese(text)

        # Khắc phục trường hợp PDF font TCVN3/VNI bị mất glyph hoặc lệch chữ in hoa đặc trưng
        text = re.sub(r'\bCh-ng\b', 'Chương', text)
        text = re.sub(r'\bCH-NG\b', 'CHƯƠNG', text)
        text = re.sub(r'(?<![0-9]),nh\s+s,ng\b', 'ánh sáng', text, flags=re.IGNORECASE)
        text = re.sub(r'(Chương\s+\d+)([A-ZÀ-Ỹ])', r'\1: \2', text)
        text = re.sub(r'\bCHUYẾN\s+V[ẽẼ]\s+DẰM\s+CHẼU\s+UỐN\b', 'CHUYỂN VỊ DẦM CHỊU UỐN', text)
        text = re.sub(r'\bCHẼU\b', 'CHỊU', text)

        # 3. Chuẩn hóa dạng dựng sẵn Unicode NFC
        text = unicodedata.normalize("NFC", text)

        # 3b. Tách các âm tiết tiếng Việt bị dính liền do kerning PDF & vá hậu kỳ ngữ cảnh Type3/OCR
        # Chỉ áp dụng khi văn bản thực sự là tiếng Việt (tránh biến dạng từ ngoại ngữ/công thức toán)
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

        # 4. Loại bỏ ký tự điều khiển C0/C1 ẩn ngoại trừ tab và xuống dòng (kèm phục hồi bullet C1 \x88)
        text = cls.sanitize_control_chars(text)

        # 5. Ghép từ bị ngắt dòng bằng dấu gạch nối (kinh- \ntế -> kinh tế)
        text = re.sub(r"(\w+)-\s*\n\s*(\w+)", r"\1\2", text)

        # 6. Chuẩn hóa khoảng trắng liên tiếp
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text)

        return text.strip()

    @staticmethod
    def sanitize_control_chars(text: str) -> str:
        """
        Làm sạch triệt để toàn bộ ký tự điều khiển C0 (NUL 0x00..0x1f trừ \\t/\\n/\\r) và C1 (0x7f..0x9f)
        trước khi chấm điểm từ vựng hoặc ghi PostgreSQL (phòng lỗi NUL 0x00 / \\x88 từ CMap PDF).
        """
        if not text:
            return ""
        # Một số PDF LaTeX/O'Reilly ánh xạ bullet đầu dòng thành C1 0x88
        cleaned = re.sub(r"(?m)^([ \t]*)\x88([ \t]+)", r"\1•\2", text)
        return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]", "", cleaned)

