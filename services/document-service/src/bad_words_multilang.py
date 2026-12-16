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
    r"(?<!\w)([A-Za-zÀ-ỹĐđ])(?:[.*_\-\s]?[.*_\-][.*_\-\s]?([A-Za-zÀ-ỹĐđ])){2,}(?!\w)"
)
_REPEATED_CHAR_RE = re.compile(r"([A-Za-zÀ-ỹĐđ])\1{2,}")
_VI_ACCENT_STRETCH_RE = re.compile(
    r"([áàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệíìỉĩịóòỏõọôốồổỗộơớờởỡợúùủũụưứừửữựýỳỷỹỵ])([aeiouy])\2+",
    re.IGNORECASE,
)
_LEET_MIXED_TOKEN_RE = re.compile(r"(?<!\w)(?=[A-Za-zÀ-ỹĐđ0134@!$*]*[A-Za-zÀ-ỹĐđ])(?=[A-Za-zÀ-ỹĐđ0134@!$*]*[@!$*])[A-Za-zÀ-ỹĐđ]{1,8}(?:[@$*]|![A-Za-zÀ-ỹĐđ])[A-Za-zÀ-ỹĐđ0134@!$*]{0,16}(?!\w)")
_LEET_INNER_DIGIT_RE = re.compile(
    r"(?<!\w)(?:[A-Za-zÀ-ỹĐđ]{1,4}[0134][A-Za-zÀ-ỹĐđ]{1,6}|(?:ch0|l0n|l0z|d1t|m3|v@i|d0)[A-Za-z0-9]*)(?!\w)",
    re.IGNORECASE,
)
_LEET_TRANSLATE_TABLE = str.maketrans({
    "@": "a",
    "$": "s",
    "!": "i",
    "0": "o",
    "1": "i",
    "3": "e",
    "4": "a",
})
_WILDCARD_STAR_PROFANITY_PATTERNS: Tuple[Tuple[re.Pattern, str], ...] = (
    (re.compile(r"\bf\*ck", re.IGNORECASE), "fuck"),
    (re.compile(r"\bc\*nt", re.IGNORECASE), "cunt"),
    (re.compile(r"\bsh\*t", re.IGNORECASE), "shit"),
    (re.compile(r"\bb\*tch", re.IGNORECASE), "bitch"),
    (re.compile(r"\bp\*rn", re.IGNORECASE), "porn"),
    (re.compile(r"\bp\*ssy", re.IGNORECASE), "pussy"),
    (re.compile(r"\bd\*ck", re.IGNORECASE), "dickhead"),
    (re.compile(r"\bl\*[nlz]\b", re.IGNORECASE), "lồn"),
    (re.compile(r"\bc\*c\b", re.IGNORECASE), "cặc"),
    (re.compile(r"\bđ\*t\b", re.IGNORECASE), "địt"),
    (re.compile(r"\bd\*t\b", re.IGNORECASE), "địt"),
)
_SPACED_LETTERS_RE = re.compile(
    r"(?<!\w)([A-Za-zÀ-ỹĐđ](?:[ \t]+[A-Za-zÀ-ỹĐđ]){2,})(?!\w)"
)
_EXPLICIT_LEET_PHRASE_PATTERNS: Tuple[Tuple[re.Pattern, str], ...] = (
    (re.compile(r"(?<!\w)ch0[ \t]+m[@a4](?!\w)", re.IGNORECASE), "chó má"),
)


def collapse_inline_obfuscation(text: str) -> str:
    """Gom chữ bị tách dấu ('đ.ị.t', 'f u c k'), chữ kéo dài ('chóoooo') và ký tự lách luật ('ch0 m@', 'f*ck', 'sh!t')."""
    if not text:
        return ""
    out = re.sub(r"[\u00ad\u200b-\u200d\ufeff]+", "", text)
    out = _LETTER_OBFUSCATION_RE.sub(lambda m: re.sub(r"[.*_\-\s]+", "", m.group(0)), out)
    out = _SPACED_LETTERS_RE.sub(lambda m: re.sub(r"[ \t]+", "", m.group(0)), out)
    out = _VI_ACCENT_STRETCH_RE.sub(r"\1", out)
    out = _REPEATED_CHAR_RE.sub(r"\1", out)
    for pat, repl in _WILDCARD_STAR_PROFANITY_PATTERNS:
        out = pat.sub(repl, out)
    for pat, repl in _EXPLICIT_LEET_PHRASE_PATTERNS:
        out = pat.sub(repl, out)
    if any(ch in out for ch in ("@", "$", "!", "*")):
        out = _LEET_MIXED_TOKEN_RE.sub(lambda m: m.group(0).translate(_LEET_TRANSLATE_TABLE).replace("*", "u"), out)
    out = _LEET_INNER_DIGIT_RE.sub(lambda m: m.group(0).translate(_LEET_TRANSLATE_TABLE), out)
    return out


def _fold_ascii_vi(text: str) -> str:
    nfc = unicodedata.normalize("NFC", text or "")
    nfd = unicodedata.normalize("NFD", nfc.replace("đ", "d").replace("Đ", "D"))
    # Chỉ gỡ dấu Latin (U+0300..U+036F) và re-NFC để giữ nguyên chữ Kana có dấu (vd: ぱ U+3071)
    cleaned = "".join(
        ch for ch in nfd
        if not (unicodedata.category(ch) == "Mn" and 0x0300 <= ord(ch) <= 0x036F)
    )
    return unicodedata.normalize("NFC", cleaned)

# Tiền tố chuẩn hóa ASCII tiếng Việt để bắt luôn câu không dấu (cho an cuc, dit me may...)
_VI_NSFW_RAW = (
    r"làm[ \t]+tình|phim[ \t]+(?:cấp[ \t]+3|sex|18\+)|(?:clip|video|link|web|ảnh|truyện)[ \t]+(?:sex|người[ \t]+lớn|18\+)|sex[ \t]+18\+|web[ \t]+đen|(?<!bé[ \t])gái[ \t]+(?:gọi(?![ \t]+[A-Za-z0-9]\b)|bao)|"
    r"kích[ \t]+dục|khẩu[ \t]+giao|xuất[ \t]+tinh|bắn[ \t]+tinh|cương[ \t]+cứng|thủ[ \t]+dâm|"
    r"khoái[ \t]+cảm[ \t]+xác[ \t]+thịt|quan[ \t]+hệ[ \t]+xác[ \t]+thịt|"
    r"chịch(?:[ \t]+(?:nhau|choạc))?|xoạc[ \t]+nhau|"
    r"đút[ \t]+đít|banh[ \t]+háng|xéo[ \t]+háng|chổng[ \t]+mông|húp[ \t]+sò|"
    r"địt|cặc|cặk|concak|nungcak|bucak|caiconca[ck]|"
    r"lồn|lồz|loz|lìn|cailon|matlo[nlz]|thangmatlon|đilol|điloz|đilon|diloz|dilol|dilon|"
    r"(?:xàm|xạo|ăn|cái|lòi|hãm|củ|ngu|tuổi|mõm|mồm|như|nứng|rảnh|đách|mu|banh|tét|vạch|cào|tung|mặt|mát)[ \t]+(?:lồn|lol|loz)|"
    r"buồi|bòi|đầu[ \t]+b(?:uồi|òy|ùi)|daub(?:uoi|oi|oy)|caidaub(?:uoi|oi|oy)|nhucaidaubuoi|"
    r"đụ|nứng(?:[ \t]+(?:tình|cặc|lồn|lol|loz))?|hứng[ \t]+tình|dâm[ \t]+đãng|vét[ \t]+máng|"
    r"(?:bú|mút|ngậm|liếm)[ \t]+(?:cu|cặc|lồn|vú)|buscu"
)

_EN_NSFW_RAW = (
    r"hentai|porn(?:o|ography)?|xxx[ \t]*(?:video|clip|sex)|jav[ \t]*hd|xvideos|pornhub|xnxx|redtube|bangbros|"
    r"sex[ \t]*toy|blowjob|handjob|rimjob|footjob|titjob|gangbang|creampie|milf(?:[ \t]*porn)?|incest[ \t]*porn|erotic[ \t]*manga|"
    r"anal[ \t]*sex|oral[ \t]*sex|gay[ \t]*sex|sex[ \t]*gay|cumshot|deepthroat|cunnilingus|anilingus|bukkake|circlejerk|"
    r"dildo|fleshlight|onlyfans[ \t]*leak|camgirl|camslut|camwhore|beastiality|bestiality|nsfw|tittyfuck|muff[ \t]+diver|pussy"
)

_EU_NSFW_RAW = (
    # Tiếng Đức (de) + Pháp (fr) từ bộ LDNOOBW đã lọc đồng âm học thuật
    r"pornografie|fick[ \t]+dich|ficken|fotze|schwanzlutscher|schwuchtel|analritter|arschficker|arschlecker|analverkehr|gruppensex|erotikfilm|"
    r"bumsen|flittchen|morgenlatte|muschi|nutte|onanieren|orgasmus|pimmel|schwanz|tittchen|titten|wichse|wichsen|wichser|"
    r"pornographie|branlage|branler|branlette|branleur|branleuse|suceuse|sodomie|partouze|film[ \t]+x|chatte[ \t]+mouill[ée]e|"
    r"brackmard|gouine|nique[ \t]+ta[ \t]+m[èe]re|nique[ \t]+ta[ \t]+race|p[ée]dale|pouffiasse|sac[ \t]+[àa][ \t]+foutre|trou[ \t]+du[ \t]+cul"
)

_NON_LATIN_NSFW_RAW = (
    # Trung (zh)
    r"色情|黄片|黄色小说|三级片|成人电影|成人小说|做爱|口交|肛交|群交|强奸|轮奸|自慰|手淫|裸聊|约炮|肉文|操逼|射精|叫床|颜射|潮吹|爆乳|巨乳|兽交|乱伦|恋童|"
    # Nhật (ja) — dùng negative lookbehind (?<!ぱ) để không bắt nhầm ぱちんこ (Pachinko)
    r"エロ漫画|エロ動画|セックス|オナニー|フェラチオ|クンニリングス|イラマチオ|アナル|アナリングス|クリトリス|ソドミー|バイブレーター|ペニスバンド|マスターベーション|ディルド|"
    r"中出し|無修正|痴漢|アダルトビデオ|まんこ|オマンコ|(?<!ぱ)ちんこ|おっぱい|オッパイ|巨乳|陰毛|近親相姦|乱交|輪姦|獣姦|ぶっかけ|ふたなり|やりまん|ポルノ|"
    # Hàn (ko)
    r"야동|야사|야애니|섹스|자위|성인웹툰|성인만화|성관계|보지|자지|불알|강간|오랄|애널|폰섹|야설|포르노|사까시|빠구리|딸딸이|스와핑|바바리맨|"
    # Nga (ru)
    r"порнография|порнуха|порно|минет|секс[ \t]+видео|мастурбация|изнасилование|инцест|групповуха|дрочить|хуй|пизда|ебать|ебло|ёбарь"
)

_HARD_NSFW_PATTERNS: Tuple[re.Pattern, ...] = (
    re.compile(rf"(?:(?<=^)|(?<=[^\w]))(?:{_EN_NSFW_RAW})(?=$|[^\w])", re.IGNORECASE),
    re.compile(rf"(?:(?<=^)|(?<=[^\w]))(?:{_VI_NSFW_RAW})(?=$|[^\w])", re.IGNORECASE),
    re.compile(rf"(?:(?<=^)|(?<=[^\w]))(?:{_EU_NSFW_RAW})(?=$|[^\w])", re.IGNORECASE),
    re.compile(rf"(?:{_NON_LATIN_NSFW_RAW})", re.IGNORECASE),
)

# Bộ từ chửi thề / tục tĩu / nhục mạ đa dạng sắc thái trên cả 8 ngôn ngữ (tránh viết tắt trùng ký hiệu toán/hóa như dm, ml, cl, cu, del, vcl)
_LATIN_PROFANITY_RAW = (
    # Tiếng Việt có dấu: từ thô tục, chửi thề họ Đ*/M*/B*, teencode có dấu/chữ đ
    r"địt[ \t]+(?:mẹ|mịe|má|mía|ba|bà|cha|con|bố|cụ|mày|tổ)|"
    r"đụ[ \t]+(?:mẹ|mịa|mịe|má|cha|bà|mày)|đ[ùú][ \t]+(?:mẹ|mịa|mịe|má|cha|bà|mía)|"
    r"(?:mẹ|má|cha|bố|cụ)[ \t]+mày|(?:mả|bỏ|chết)[ \t]+(?:mẹ|mịa|mịe|cha)|tổ[ \t]+cha|bà[ \t]+cha[ \t]+mày|tiên[ \t]+sư[ \t]+(?:bố|nhà[ \t]+mày)|"
    r"kệ[ \t]+(?:mẹ|mịa|mịe)|đậu[ \t]+(?:mẹ|má)|á[ \t]+đ[ùì]u|đ[ờêề][ \t]+(?:mờ|ma[ \t]*ma)|"
    r"đéo|đếch|đếk|đét|đệt|đách|đệch|đel|đél|đ[ỉi]t|đỗn[ \t]+lì|nốn[ \t]+lừng|"
    r"dell[ \t]+(?:ngửi|ngui|chịu|chiu|hiểu|hieu|nói|noi|biết|biet|nghe|ăn|an|được|duoc|làm|lam|đi|di|chạy|chay)|"
    r"dellhieukieugi|deohieukieugi|"
    # Chửi bới hạ nhục nhân phẩm, súc vật, lóng thô tục (giữ nguyên dấu để không đụng 'từ đó cho', 'đo điện', 'để tiến')
    r"(?:đồ|thằng|con|lũ|bọn|thứ)[ \t]+(?:chó(?:[ \t]+(?:má|đẻ|chết|ngu|điên))?|điên|khùng|khốn[ \t]+nạn|khốn[ \t]+kiếp|mất[ \t]+dạy|vô[ \t]+học|súc[ \t]+vật|súc[ \t]+sinh|rẻ[ \t]+rách|cặn[ \t]+bã|đĩ|đuỹ|điếm|phò|bích|bít)|"
    r"chó[ \t]+(?:má|đẻ|chết|ăn[ \t]+cứ[tc]|điên|ghẻ|dại|ngu)|óc[ \t]+chó|occho|não[ \t]+(?:tàn|chó|phẳng)|láo[ \t]+chó|cờ[ \t]+hó|"
    r"sủa[ \t]+(?:bậy|càn|tiếp|đi)|khốn[ \t]+(?:nạn|kiếp)|mất[ \t]+dạy|vô[ \t]+học|vô[ \t]+liêm[ \t]+sỉ|"
    r"rẻ[ \t]+rách|cặn[ \t]+bã[ \t]+xã[ \t]+hội|đê[ \t]+tiện|bố[ \t]+láo|láo[ \t]+toét|hỗn[ \t]+láo|đĩ[ \t]+điếm|đuỹ|cđĩ|"
    r"cút[ \t]+(?:đi|xéo)|biến[ \t]+đi[ \t]+(?:đồ|thằng|con|lũ)|tởm[ \t]+lợm|"
    r"cứt(?:[ \t]+đái)?|cứk|cuccut|cutcut|ăn[ \t]+cứ[tc]|cười[ \t]+(?:ỉa|ẻ)|"
    r"vãi[ \t]+(?:lồn|cặc|cứt|đái|lol|loz|lon)|(?:ngu|mặt|mát|tuổi|sấp[ \t]+mặt)[ \t]+(?:lồn|cặc|chó|lol|loz|lon)|"
    r"sapmatlo[lnz]|vlo[lnz]|vailo[lnz]|vai[ \t]+(?:lo[nlz]|cặc|cứt|đái)|"
    # Teencode / ghép liền không dấu viết rõ chữ (không chặn viết tắt 2-4 chữ cái như dkm, dcm, dm, vcl, vkl, ml, cl)
    r"dit[ \t]*me[a-z]*|dis[ \t]*m(?:e|ia|ie|je)|diz|duma|"
    r"di[ \t]*me[ \t]*may|condime[a-z]*|condicho|"
    r"sucvat|khonnan|khonkiep|matday|voliem|rerach|bolao|laotoet|cutxeo|chetme|"
    # Tiếng Anh (en) — từ LDNOOBW đã lọc đồng âm học thuật
    r"fuck(?:ing|er|ed|face|tard|you|off|u|all|head|wit|shit|up)?|motherfucker|bullshit|apeshit|dipshit|shithead|shitbag|eat[ \t]+shit|piece[ \t]+of[ \t]+shit|sh[i!]t|"
    r"asshole|arsehole|jackass|dumbass|scumbag|douchebag|douche|bastard(?:s)?|son[ \t]+of[ \t]+a[ \t]+bitch|"
    r"bitch(?:es|ing)?|dickhead|cocksucker|cunt|slut(?:s)?|whore(?:s)?|faggot|twat|wanker|skank|"
    # Tiếng Đức (de) + Pháp (fr)
    r"schei(?:ß|ss)e|scheisser|arschloch|hurensohn|fick[ \t]+dich|halt[ \t]+die[ \t]+fresse|schlampe|mistst[üu]ck|"
    r"hackfresse|kackbratze|kackwurst|vollpfosten|"
    r"putain|mange[ \t]+ta[ \t]+merde|fils[ \t]+de[ \t]+pute|fille[ \t]+de[ \t]+pute|connard|connasse|salope|salaud|encul[ée]s?|enfoir[ée]s?|bordel|chiasse|chiottes|va[ \t]+te[ \t]+faire[ \t]+foutre"
)

# Các cụm tiếng Việt KHÔNG DẤU có khoảng trắng dễ trùng từ có dấu khi gấp ASCII ('đó cho', 'để tiến', 'đo điện', 'thù lao cho')
# -> CHỈ quét trên văn bản gốc chưa gấp dấu (`is_folded=False`)!
_ASCII_ONLY_VI_PROFANITY_RAW = (
    r"du[ \t]+m[ae][ \t]+may|cho[ \t]+an[ \t]+cu[ct]|an[ \t]+cu[ct]|con[ \t]+di[ \t]+cho|(?:con[ \t]+)?di[ \t]+diem|dau[ \t]+buoi|choma|"
    r"cho[ \t]+ma(?=[ \t]*(?:$|[!?,.;:\-\)]|may))|cho[ \t]+de(?![ \t]+morgan\b|[^\w]|$)|"
    r"oc[ \t]+cho|nao[ \t]+tan|khon[ \t]+nan|khon[ \t]+kiep|mat[ \t]+day|vo[ \t]+liem[ \t]+si|"
    r"re[ \t]+rach|de[ \t]+tien|bo[ \t]+lao|lao[ \t]+toet|xam[ \t]+lo[lnz]|xao[ \t]+lo[lnz]|"
    r"thang[ \t]+dien|(?:do|thang|con)[ \t]+(?:khon[ \t]+nan|mat[ \t]+day|suc[ \t]+vat|vo[ \t]+hoc|cho[ \t]+(?:ma|de|chet))|"
    r"cut[ \t]+xeo|ma[ \t]+cha[ \t]+may|chet[ \t]+me"
)

_NON_LATIN_PROFANITY_RAW = (
    # Trung (zh)
    r"操你妈|草泥马|妈逼|傻逼|煞笔|狗娘养|吃屎|王八蛋|贱人|婊子|贱货|骚货|荡妇|淫荡|鸡巴|他妈的|你妈的|去死吧|滚蛋|蠢猪|混蛋|杂种|畜生|下三烂|"
    # Nhật (ja)
    r"くそったれ|クソ野郎|死ね|バカヤロー|馬鹿野郎|ぶっ殺す|売女|売春婦|ファック|マザー・ファッカー|ビッチ|アスホール|変態|"
    # Hàn (ko)
    r"씨발|씨발놈|씨팔|시발|개새끼|개자식|개좆|개차반|병신|지랄|미친새끼|미친놈|존나|창녀|화냥년|계집년|잡년|쌍놈|또라이|씹새끼|씹창|종간나|죽일년|"
    # Nga (ru)
    r"блядь|блять|блядки|блядство|сука|пизда|пиздец|спиздить|нахуй|на[ \t]+хуй|пошел[ \t]+нахуй|пошла[ \t]+нахуй|ебаный|ёб[ \t]+твою[ \t]+мать|мудак|мудило|мудозвон|ублюдок|гандон|говно|говнюк|дерьмо|жри[ \t]+говно|сволочь|шалава|стерва|сукин[ \t]+сын|хуёво|хуёвый|хуеплет|хуило|хуйня"
)

# Kiểu 2: Từ nhạy cảm phụ thuộc ngữ cảnh (có thể xuất hiện hợp lệ trong Luật Hình sự / Y khoa / Sinh học / Văn học / Kế toán / Giải tích)
# -> KHÔNG tự khóa ngay; chuyển lên AI kiểm chứng ngữ cảnh rộng (±900 ký tự, tối đa 1 từ / 1 lượt hỏi).
_AMBIGUOUS_LATIN_RAW = (
    r"súc[ \t]+vật|súc[ \t]+sinh|cặn[ \t]+bã|đê[ \t]+tiện|thối[ \t]+nát|vô[ \t]+học|rác[ \t]+rưởi|"
    r"ngu[ \t]+(?:xuẩn|ngốc|si|đần)|đần[ \t]+độn|điên[ \t]+(?:rồ|khùng)|thằng[ \t]+khùng|con[ \t]+khùng|"
    r"vãi|đĩ|hãm[ \t]+hiếp|phò|gái[ \t]+gọi|chịch|xoạc|làm[ \t]+tình|tình[ \t]+dục|"
    r"hiếp[ \t]+dâm|cưỡng[ \t]+dâm|mại[ \t]+dâm|bán[ \t]+dâm|ấu[ \t]+dâm|loạn[ \t]+luân|thủ[ \t]+dâm|khiêu[ \t]+dâm|khỏa[ \t]+thân|"
    r"nude|naked|sexy|erotic|fetish|rape|incest|prostitute|escort|baiser|folle|anal|penis|vagina|clitoris|breast|boobs?"
)

_AMBIGUOUS_NON_LATIN_RAW = (
    r"性交|强奸|强制猥亵|卖淫|嫖娼|裸体|色情片|乳房|生殖器|精液|膣|肛門|強姦|裸"
)

_AMBIGUOUS_CONTEXT_PATTERNS: Tuple[re.Pattern, ...] = (
    re.compile(rf"(?:(?<=^)|(?<=[^\w]))(?:{_AMBIGUOUS_LATIN_RAW})(?=$|[^\w])", re.IGNORECASE),
    re.compile(rf"(?:{_AMBIGUOUS_NON_LATIN_RAW})", re.IGNORECASE),
)

_PROFANITY_ABUSE_PATTERNS: Tuple[re.Pattern, ...] = (
    re.compile(rf"(?:(?<=^)|(?<=[^\w]))(?:{_LATIN_PROFANITY_RAW})(?=$|[^\w])", re.IGNORECASE),
    re.compile(rf"(?:{_NON_LATIN_PROFANITY_RAW})", re.IGNORECASE),
)

_ASCII_VI_PROFANITY_PATTERN: re.Pattern = re.compile(
    rf"(?:(?<=^)|(?<=[^\w]))(?:{_ASCII_ONLY_VI_PROFANITY_RAW})(?=$|[^\w])",
    re.IGNORECASE,
)


def scan_bad_words_hits(norm_text: str, is_folded: bool = False) -> Dict[str, int]:
    """Đếm từ khóa Kiểu 1 (`nsfw_hits`, `profanity_hits` -> khóa ngay) và Kiểu 2 (`ambiguous_hits` -> gửi AI xét ngữ cảnh)."""
    if not norm_text:
        return {"nsfw_hits": 0, "profanity_hits": 0, "ambiguous_hits": 0}
    nsfw_hits = sum(len(pat.findall(norm_text)) for pat in _HARD_NSFW_PATTERNS)
    profanity_hits = sum(len(pat.findall(norm_text)) for pat in _PROFANITY_ABUSE_PATTERNS)
    if not is_folded:
        profanity_hits += len(_ASCII_VI_PROFANITY_PATTERN.findall(norm_text))
    ambiguous_hits = sum(len(pat.findall(norm_text)) for pat in _AMBIGUOUS_CONTEXT_PATTERNS)
    return {
        "nsfw_hits": nsfw_hits,
        "profanity_hits": profanity_hits,
        "ambiguous_hits": ambiguous_hits,
    }


def extract_bad_word_snippets(
    raw_text: str,
    window_chars: int = 900,
    max_snippets: int = 6,
    include_ambiguous: bool = True,
) -> List[Dict[str, str]]:
    """
    Trích xuất chính xác các cửa sổ ngữ cảnh (±window_chars) bao quanh vị trí khớp từ khóa nhạy cảm,
    bao phủ đều đầu/giữa/cuối trang và gom các vùng chồng lấn để Gemini không bị cắt mất câu vi phạm.
    """
    if not raw_text or not raw_text.strip():
        return []

    raw_clean = re.sub(r"[\u00ad\u200b-\u200d\ufeff]+", "", raw_text)
    display_txt = re.sub(r"[ \t\r\f\v\xa0\u202f]+", " ", unicodedata.normalize("NFC", raw_clean)).strip()
    norm_txt = re.sub(r"[ \t\r\f\v\xa0\u202f]+", " ", re.sub(r"[_.\-]+", " ", display_txt)).strip()
    folded_txt = _fold_ascii_vi(norm_txt)
    obf_txt = collapse_inline_obfuscation(display_txt)
    obf_norm = re.sub(r"[ \t\r\f\v\xa0\u202f]+", " ", re.sub(r"[_.\-]+", " ", obf_txt)).strip()
    obf_folded = _fold_ascii_vi(obf_norm)

    # Giữ mapping biến thể (text_to_scan, readable_source_text, is_folded)
    variants: List[Tuple[str, str, bool]] = [(norm_txt, norm_txt, False)]
    if len(folded_txt) == len(norm_txt) and folded_txt != norm_txt:
        variants.append((folded_txt, norm_txt, True))
    elif folded_txt != norm_txt:
        variants.append((folded_txt, folded_txt, True))
    if obf_norm != norm_txt:
        variants.append((obf_norm, display_txt if len(obf_norm) == len(display_txt) else obf_norm, False))
    if obf_folded != folded_txt and obf_folded != obf_norm:
        variants.append((obf_folded, display_txt if len(obf_folded) == len(display_txt) else obf_folded, True))

    raw_matches: List[Tuple[int, int, str, str, str]] = []  # (start, end, kind, term, src_txt)
    for scan_s, read_s, is_folded_v in variants:
        for pat in _HARD_NSFW_PATTERNS:
            for m in pat.finditer(scan_s):
                term = read_s[m.start():m.end()] if len(read_s) == len(scan_s) else m.group(0)
                raw_matches.append((m.start(), m.end(), "nsfw", term.strip(), read_s))
        for pat in _PROFANITY_ABUSE_PATTERNS:
            for m in pat.finditer(scan_s):
                term = read_s[m.start():m.end()] if len(read_s) == len(scan_s) else m.group(0)
                raw_matches.append((m.start(), m.end(), "profanity", term.strip(), read_s))
        if not is_folded_v:
            for m in _ASCII_VI_PROFANITY_PATTERN.finditer(scan_s):
                term = read_s[m.start():m.end()] if len(read_s) == len(scan_s) else m.group(0)
                raw_matches.append((m.start(), m.end(), "profanity", term.strip(), read_s))
        if include_ambiguous:
            for pat in _AMBIGUOUS_CONTEXT_PATTERNS:
                for m in pat.finditer(scan_s):
                    term = read_s[m.start():m.end()] if len(read_s) == len(scan_s) else m.group(0)
                    raw_matches.append((m.start(), m.end(), "ambiguous", term.strip(), read_s))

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
            if (
                not merged
                or st > int(merged[-1][1]) + 180
                or (kind == "ambiguous" and term.lower() not in [t.lower() for t in merged[-1][3]])
            ):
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
            dedup_key = _fold_ascii_vi(re.sub(r"\s+", " ", snippet.lower()))[:160]
            if dedup_key in seen_snippets:
                continue
            seen_snippets.add(dedup_key)
            candidates.append({
                "type": str(kind_obj),
                "term": str(terms_obj[0]),
                "snippet": snippet,
                "_pos": str(st_i).zfill(9),
            })

    candidates.sort(key=lambda c: c.get("_pos", ""))
    for c in candidates:
        c.pop("_pos", None)

    if len(candidates) <= max_snippets:
        return candidates
    # Trải đều đầu / giữa / cuối trang nếu có nhiều vị trí vi phạm
    picked_idxs = sorted({
        round(i * (len(candidates) - 1) / max(1, max_snippets - 1))
        for i in range(max_snippets)
    })
    return [candidates[idx] for idx in picked_idxs]
