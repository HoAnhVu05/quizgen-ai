# -*- coding: utf-8 -*-
"""
Bộ từ điển kiểm duyệt đa ngữ (Full 8 ngôn ngữ chính thức: vi, en, zh, ja, ko, ru, de, fr).
Tách 2 cấp rõ ràng:
- Tier 1 (`nsfw_hits`): Từ khóa khiêu dâm, web 18+, nội dung tình dục rõ rệt.
- Tier 2 (`profanity_hits`): Từ chửi thề, nhục mạ, tục tĩu nặng (ví dụ "địt mẹ mày", "chó ăn cức", "eat shit"...),
  dù chỉ xuất hiện 1 lần trong tài liệu chính thống vẫn kéo vào Làn Vàng (Hold) kèm đoạn đó để Gemini/Admin xử lý.
"""

from __future__ import annotations

import re
from typing import Dict, Tuple

# Tiền tố chuẩn hóa ASCII tiếng Việt để bắt luôn câu không dấu (cho an cuc, dit me may...)
_VI_NSFW_RAW = (
    r"làm[ \t]+tình|phim[ \t]+cấp[ \t]+3|web[ \t]+đen|clip[ \t]+nóng[ \t]*18\+|gái[ \t]+gọi|kích[ \t]+dục|khẩu[ \t]+giao|"
    r"xuất[ \t]+tinh|cương[ \t]+cứng|thủ[ \t]+dâm|khoái[ \t]+cảm[ \t]+xác[ \t]+thịt|quan[ \t]+hệ[ \t]+xác[ \t]+thịt|"
    r"phim[ \t]+sex|ảnh[ \t]+sex|truyện[ \t]+sex|truyện[ \t]+người[ \t]+lớn|chịch[ \t]+nhau|đụ[ \t]+nhau|"
    r"địt|cặc|lồn|buồi|đụ|nứng|dâm[ \t]+đãng|vét[ \t]+máng|bú[ \t]+cu|buscu"
)

_EN_NSFW_RAW = (
    r"hentai|porn(?:o|ography)?|xxx[ \t]*(?:video|clip|sex)|jav[ \t]*hd|xvideos|pornhub|xnxx|redtube|"
    r"sex[ \t]*toy|blowjob|handjob|gangbang|creampie|milf[ \t]*porn|incest[ \t]*porn|erotic[ \t]*manga|"
    r"anal[ \t]*sex|oral[ \t]*sex|gay[ \t]*sex|sex[ \t]*gay|cumshot|deepthroat|onlyfans[ \t]*leak|camgirl|nsfw"
)

_EU_NSFW_RAW = (
    # Tiếng Đức (de) + Pháp (fr)
    r"pornografie|ficken|fotze|schwanzlutscher|wichser|analverkehr|gruppensex|erotikfilm|"
    r"pornographie|branler|suceuse|sodomie|partouze|film[ \t]+x|chatte[ \t]+mouill[ée]e"
)

_NON_LATIN_NSFW_RAW = (
    # Trung (zh)
    r"色情|黄片|黄色小说|成人电影|成人小说|做爱|口交|肛交|群交|强奸|轮奸|自慰|手淫|裸聊|约炮|肉文|操逼|射精|"
    # Nhật (ja) — dùng negative lookbehind (?<!ぱ) để không bắt nhầm ぱちんこ (Pachinko)
    r"エロ漫画|エロ動画|セックス|オナニー|フェラチオ|中出し|無修正|痴漢|アダルトビデオ|まんこ|(?<!ぱ)ちんこ|近親相姦|乱交|"
    # Hàn (ko)
    r"야동|섹스|자위|성인웹툰|성인만화|보지|자지|강간|오랄|애널|폰섹|야설|성관계|"
    # Nga (ru)
    r"порнография|порнуха|порно|минет|секс[ \t]+видео|мастурбация|изнасилование|инцест|групповуха|хуй|пизда|ебать"
)

_HARD_NSFW_PATTERNS: Tuple[re.Pattern, ...] = (
    re.compile(rf"(?:(?<=^)|(?<=[^\w]))(?:{_EN_NSFW_RAW})(?=$|[^\w])", re.IGNORECASE),
    re.compile(rf"(?:(?<=^)|(?<=[^\w]))(?:{_VI_NSFW_RAW})(?=$|[^\w])", re.IGNORECASE),
    re.compile(rf"(?:(?<=^)|(?<=[^\w]))(?:{_EU_NSFW_RAW})(?=$|[^\w])", re.IGNORECASE),
    re.compile(rf"(?:{_NON_LATIN_NSFW_RAW})", re.IGNORECASE),
)

# Bộ từ chửi thề / tục tĩu / nhục mạ rõ ràng trên cả 8 ngôn ngữ (dùng [ \t]+ tránh ghép qua xuống dòng, bỏ viết tắt trùng toán học VCL/CMM)
_LATIN_PROFANITY_RAW = (
    # Tiếng Việt có dấu & biến thể phổ biến
    r"địt[ \t]+mẹ|đụ[ \t]+mẹ|mẹ[ \t]+mày|má[ \t]+mày|cha[ \t]+mày|bố[ \t]+mày|cụ[ \t]+mày|"
    r"chó[ \t]+ăn[ \t]+cứ[tc]|ăn[ \t]+cứ[tc]|cứt[ \t]+đái|đồ[ \t]+chó|chó[ \t]+đẻ|thằng[ \t]+chó|con[ \t]+đĩ|"
    r"vãi[ \t]+lồn|vãi[ \t]+cặc|vãi[ \t]+cứt|vãi[ \t]+đái|ngu[ \t]+lồn|đồ[ \t]+khốn[ \t]+nạn|"
    r"đéo|đcm|đkm|vkl|clmm|đmm|"
    # Tiếng Việt không dấu rõ nghĩa (bỏ cụm trùng tên riêng nước ngoài như 'cho De' trong De Morgan)
    r"dit[ \t]+me|du[ \t]+me[ \t]+may|cho[ \t]+an[ \t]+cuc|cho[ \t]+an[ \t]+cut|an[ \t]+cuc|an[ \t]+cut|vai[ \t]+lon|vai[ \t]+cac|"
    r"thang[ \t]+cho|do[ \t]+khon[ \t]+nan|"
    # Tiếng Anh (en)
    r"fuck(?:ing|er|ed)?|motherfucker|bullshit|eat[ \t]+shit|piece[ \t]+of[ \t]+shit|asshole|"
    r"son[ \t]+of[ \t]+a[ \t]+bitch|bitch(?:es)?|dickhead|cocksucker|cunt|slut|whore|faggot|"
    # Tiếng Đức (de) + Pháp (fr)
    r"schei(?:ß|ss)e|arschloch|hurensohn|fick[ \t]+dich|halt[ \t]+die[ \t]+fresse|schlampe|mistst[üu]ck|"
    r"putain|mange[ \t]+ta[ \t]+merde|fils[ \t]+de[ \t]+pute|connard|salope|encul[ée]|va[ \t]+te[ \t]+faire[ \t]+foutre"
)

_NON_LATIN_PROFANITY_RAW = (
    # Trung (zh)
    r"操你妈|草泥马|妈逼|傻逼|煞笔|狗娘养|吃屎|王八蛋|贱人|婊子|"
    # Nhật (ja)
    r"くそったれ|クソ野郎|死ね|バカヤロー|馬鹿野郎|ぶっ殺す|売女|"
    # Hàn (ko)
    r"씨발|시발|개새끼|병신|지랄|미친놈|존나|창녀|"
    # Nga (ru)
    r"блядь|блять|сука|пиздец|нахуй|пошел\s+нахуй|ебаный|мудак|ублюдок|говно|жри\s+говно"
)

_PROFANITY_ABUSE_PATTERNS: Tuple[re.Pattern, ...] = (
    re.compile(rf"(?:(?<=^)|(?<=[^\w]))(?:{_LATIN_PROFANITY_RAW})(?=$|[^\w])", re.IGNORECASE),
    re.compile(rf"(?:{_NON_LATIN_PROFANITY_RAW})", re.IGNORECASE),
)


def scan_bad_words_hits(norm_text: str) -> Dict[str, int]:
    """Đếm số lần khớp từ khóa 18+ (`nsfw_hits`) và chửi thề/tục tĩu (`profanity_hits`) trên văn bản đã chuẩn hóa."""
    if not norm_text:
        return {"nsfw_hits": 0, "profanity_hits": 0}
    nsfw_hits = sum(len(pat.findall(norm_text)) for pat in _HARD_NSFW_PATTERNS)
    profanity_hits = sum(len(pat.findall(norm_text)) for pat in _PROFANITY_ABUSE_PATTERNS)
    return {
        "nsfw_hits": nsfw_hits,
        "profanity_hits": profanity_hits,
    }
