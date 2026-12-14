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
import unicodedata
from typing import Dict, List, Tuple

_LETTER_OBFUSCATION_RE = re.compile(
    r"(?<!\w)([A-Za-zÀ-ỹĐđ])(?:[.*_\-]([A-Za-zÀ-ỹĐđ])){2,}(?!\w)"
)


def collapse_inline_obfuscation(text: str) -> str:
    """Gom các từ chửi bị tách dấu chấm/gạch giữa từng chữ kiểu 'đ.ị.t' hoặc 'f.u.c.k' để không lọt lưới từ khóa."""
    if not text:
        return ""
    return _LETTER_OBFUSCATION_RE.sub(lambda m: re.sub(r"[.*_\-]+", "", m.group(0)), text)


def _fold_ascii_vi(text: str) -> str:
    nfc = unicodedata.normalize("NFC", text or "")
    nfd = unicodedata.normalize("NFD", nfc.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")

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


def extract_bad_word_snippets(
    raw_text: str,
    window_chars: int = 220,
    max_snippets: int = 6,
) -> List[Dict[str, str]]:
    """
    Trích xuất chính xác các cửa sổ ngữ cảnh (±window_chars) bao quanh vị trí khớp từ khóa nhạy cảm,
    bao phủ đều đầu/giữa/cuối trang và gom các vùng chồng lấn để Gemini không bị cắt mất câu vi phạm.
    """
    if not raw_text or not raw_text.strip():
        return []

    display_txt = re.sub(r"[ \t\r\f\v]+", " ", unicodedata.normalize("NFC", raw_text)).strip()
    norm_txt = re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"[_.\-]+", " ", display_txt)).strip()
    folded_txt = _fold_ascii_vi(norm_txt)
    obf_txt = collapse_inline_obfuscation(display_txt)
    obf_norm = re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"[_.\-]+", " ", obf_txt)).strip()
    obf_folded = _fold_ascii_vi(obf_norm)

    # Giữ mapping biến thể (text_to_scan, readable_source_text)
    variants: List[Tuple[str, str]] = [(norm_txt, norm_txt)]
    if len(folded_txt) == len(norm_txt) and folded_txt != norm_txt:
        variants.append((folded_txt, norm_txt))
    elif folded_txt != norm_txt:
        variants.append((folded_txt, folded_txt))
    if obf_norm != norm_txt:
        variants.append((obf_norm, display_txt if len(obf_norm) == len(display_txt) else obf_norm))
    if obf_folded != folded_txt and obf_folded != obf_norm:
        variants.append((obf_folded, display_txt if len(obf_folded) == len(display_txt) else obf_folded))

    raw_matches: List[Tuple[int, int, str, str, str]] = []  # (start, end, kind, term, src_txt)
    for scan_s, read_s in variants:
        for pat in _HARD_NSFW_PATTERNS:
            for m in pat.finditer(scan_s):
                term = read_s[m.start():m.end()] if len(read_s) == len(scan_s) else m.group(0)
                raw_matches.append((m.start(), m.end(), "nsfw", term.strip(), read_s))
        for pat in _PROFANITY_ABUSE_PATTERNS:
            for m in pat.finditer(scan_s):
                term = read_s[m.start():m.end()] if len(read_s) == len(scan_s) else m.group(0)
                raw_matches.append((m.start(), m.end(), "profanity", term.strip(), read_s))

    if not raw_matches:
        return []

    # Gom theo từng read_s để gộp các vùng lân cận không trùng lặp, sau đó trải đều đầu/giữa/cuối
    by_source: Dict[str, List[Tuple[int, int, str, str]]] = {}
    for st, en, kind, term, read_s in raw_matches:
        by_source.setdefault(read_s, []).append((st, en, kind, term))

    candidates: List[Dict[str, str]] = []
    seen_snippets = set()
    for read_s, spans in by_source.items():
        spans.sort(key=lambda x: (x[0], x[1]))
        merged: List[List[object]] = []
        for st, en, kind, term in spans:
            if not merged or st > int(merged[-1][1]) + window_chars:
                merged.append([st, en, kind, [term]])
            else:
                merged[-1][1] = max(int(merged[-1][1]), en)
                if kind == "nsfw":
                    merged[-1][2] = "nsfw"
                if term not in merged[-1][3]:
                    merged[-1][3].append(term)
        for st_obj, en_obj, kind_obj, terms_obj in merged:
            st_i = max(0, int(st_obj) - window_chars)
            en_i = min(len(read_s), int(en_obj) + window_chars)
            snippet = read_s[st_i:en_i].strip()
            if st_i > 0:
                snippet = f"...{snippet}"
            if en_i < len(read_s):
                snippet = f"{snippet}..."
            dedup_key = re.sub(r"\s+", " ", snippet.lower())[:180]
            if dedup_key in seen_snippets:
                continue
            seen_snippets.add(dedup_key)
            candidates.append({
                "type": str(kind_obj),
                "term": ", ".join(list(terms_obj)[:3]),
                "snippet": snippet,
            })

    if len(candidates) <= max_snippets:
        return candidates
    # Trải đều đầu / giữa / cuối trang nếu có nhiều vị trí vi phạm
    picked_idxs = sorted({
        round(i * (len(candidates) - 1) / max(1, max_snippets - 1))
        for i in range(max_snippets)
    })
    return [candidates[idx] for idx in picked_idxs]
