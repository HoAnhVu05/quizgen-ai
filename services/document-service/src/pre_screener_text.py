# -*- coding: utf-8 -*-
"""Pre-screener regexes, keyword scanning, and text utilities."""
from __future__ import annotations
import logging, os, random, re, unicodedata
from typing import Any, Dict, List, Optional, Tuple
try:
    from .bad_words_multilang import collapse_inline_obfuscation, extract_bad_word_snippets, scan_bad_words_hits
except ImportError:
    from bad_words_multilang import collapse_inline_obfuscation, extract_bad_word_snippets, scan_bad_words_hits
logger = logging.getLogger("document-service.pre_screener")
_LEGACY_VN_CHAR_RE = re.compile(r"[§µ¶¸¹ËÌÎÏÑÒÓÔÖÝØÜÞßãåæçèéêëìíîïñòóôõö÷øùúûüýþ®−¿]")
MAX_PDF_PAGES_GUARD = int(os.getenv("MAX_PDF_PAGES_GUARD", "2000"))
MAX_DOCX_UNCOMPRESSED_BYTES = int(os.getenv("MAX_DOCX_UNCOMPRESSED_BYTES", str(250 * 1024 * 1024)))
MAX_DOCX_ZIP_ENTRIES = int(os.getenv("MAX_DOCX_ZIP_ENTRIES", "5000"))
MAX_DOCX_ZIP_RATIO = float(os.getenv("MAX_DOCX_ZIP_RATIO", "120.0"))

_FILENAME_NSFW_RE = re.compile(
    r"(?:hentai|porn|xxx|(?:^|[^a-z0-9])jav(?:hd|free|uncensored|\d+)?(?![a-z])|nude|sex(?:y|tape|toy|gay)|gaysex|nsfw|18\+|uncensored|erotic|doujinshi|ecchi)",
    re.IGNORECASE,
)

_FILENAME_COMIC_FICTION_RE = re.compile(
    r"(?:comic(?:s|book|screen)?|manga|manhwa|manhua|webtoon|boy\s*love|dam\s*my|ngon\s*tinh|bach\s*hop|tien\s*hiep|xuyen\s*khong|truyen\s*tranh|light\s*novel|oneshot|fanfic)",
    re.IGNORECASE,
)

_COMIC_SPAM_PATTERNS: Tuple[re.Pattern, ...] = (
    re.compile(r"\b(?:chap(?:ter)?\s*\d{1,4}\s*[:\-–]|truyện\s+tranh|truyen\s+tranh|comic(?:s|book)?|graphic\s+novel|manga|manhwa|manhua|webtoon|doujinshi|oneshot)\b", re.IGNORECASE),
    re.compile(r"\b(?:ngôn\s+tình|ngon\s+tinh|đam\s+mỹ|dam\s+my|boylove|boy\s+love|bách\s+hợp|xuyên\s+không|trọng\s+sinh|tu\s+tiên|hệ\s+thống\s+nhắc\s+nhở|linh\s+khí\s+khôi\s+phục)\b", re.IGNORECASE),
    re.compile(r"\b(?:nhà\s+cái\s+uy\s+tín|cá\s+độ\s+bóng\s+đá|tài\s+xỉu|nổ\s+hũ|lô\s+đề\s+online|kubet|789bet|jun88|hi88)\b", re.IGNORECASE),
)

_ACADEMIC_CONTEXT_RE = re.compile(
    r"\b(?:giáo\s+trình|bài\s+giảng|mục\s+lục|chương\s+\d+|học\s+phần|tín\s+chỉ|định\s+nghĩa|định\s+lý|"
    r"bài\s+tập|câu\s+hỏi\s+ôn\s+tập|tài\s+liệu\s+tham\s+khảo|giải\s+phẫu|sinh\s+học|y\s+khoa|luật\s+hình\s+sự|"
    r"trường\s+đại\s+học|học\s+viện|chapter\s+\d+|syllabus|lecture|theorem|exercises|references|bibliography|university)\b",
    re.IGNORECASE,
)

_MEDICAL_LEGAL_EXEMPT_RE = re.compile(
    r"\b(?:giải\s+phẫu|sinh\s+lý|y\s+học|bệnh\s+học|sản\s+phụ\s+khoa|tội\s+phạm\s+học|luật\s+hình\s+sự|tâm\s+lý\s+học|xã\s+hội\s+học)\b",
    re.IGNORECASE,
)

_RAW_TECH_LINE_RE = re.compile(
    r"(?:^\s*\{.*\}\s*,?\s*$"
    r"|^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}"
    r"|^\[(?:srv-|uvicorn|nginx|apache|error|warn|info|debug)"
    r"|\b(?:GET|POST|PUT|DELETE|HEAD|OPTIONS|PATCH)\s+/[^\s]*\s*->\s*(?:[1-5]\d{2}|HTTP)"
    r"|\bip=\d{1,3}(?:\.\d{1,3}){3}\b"
    r"|\bua=Mozilla/)",
    re.IGNORECASE,
)

def _looks_like_raw_technical_junk(text_blocks: List[str], academic_hits: int) -> bool:
    """Phát hiện tất định file log server hoặc JSONL thô, tránh nhầm bài bách khoa nước ngoài."""
    if academic_hits > 0:
        return False
    lines = [ln.strip() for blk in (text_blocks or []) for ln in str(blk or "").splitlines() if ln.strip()]
    if len(lines) < 5:
        return False
    hits = sum(1 for ln in lines[:120] if _RAW_TECH_LINE_RE.search(ln))
    checked = min(len(lines), 120)
    return hits >= 5 and (hits / max(1, checked)) >= 0.55


_PII_CONTACT_RE = re.compile(
    r"(?:\bEmail\s*:|[A-Za-z0-9._%+-]+@(?:gmail|yahoo|hotmail|outlook)\.com\b|resumesampleexamplecom|\bPhone\s*:|\bLocation\s*:)",
    re.IGNORECASE,
)
_CV_SECTION_RE = re.compile(
    r"(?:\bCURRICULUM\s+VITAE\b|\bPROFESSIONAL\s+SUMMARY\b|\bCAREER\s+OVERVIEW\b|\bWORK\s+EXPERIENCE\b|"
    r"\bOBJECTIVE\s+Dedicated\b|\bPROFILE\s+(?:Dedicated|Experienced)\b|\bexperience\s+education\s+skills\b|\bHƯỚNG\s+DẪN\s+KHAI\s+LÝ\s+LỊCH\b)",
    re.IGNORECASE,
)
_VN_IDENTITY_PII_RE = re.compile(
    r"(?:Số\s*CCCD\s*[:\-]|CCCD\s*[:\-]?\s*\d{9,12}|Cục\s+Cảnh\s+sát\s+QLHC\s+về\s+TTXH|"
    r"(?:Nơi\s+đăng\s+ký\s+)?[Hh]ộ\s+khẩu\s+thường\s+trú\s*(?:\(\d+\))?\s*:|HKTT\s*(?:\(\d+\))?\s*:|"
    r"Họ\s+và\s+tên\s+khai\s+sinh\s*(?:\(\d+\))?\s*:|Nơi\s+ở\s+hiện\s+nay\s*(?:\(\d+\))?\s*:|"
    r"Ngày\s+vào\s+(?:Đoàn\s+TNCS|Đảng\s+Cộng\s+sản)\s*(?:\(\d+\))?\s*:)",
    re.IGNORECASE,
)
_VN_PERSONAL_FORM_RE = re.compile(
    r"(?:LÝ\s+LỊCH\s+TỰ\s+KHAI|SƠ\s+YẾU\s+LÝ\s+LỊCH|SƠ\s+LƯỢC\s+LÝ\s+LỊCH|"
    r"QUAN\s+HỆ\s+GIA\s+ĐÌNH|LỊCH\s+SỬ\s+BẢN\s+THÂN|CAM\s+ĐOAN\s+VỀ\s+LÝ\s+LỊCH|"
    r"LƯU\s+HÀNH\s+NỘI\s+BỘ|XÁC\s+NHẬN\s+CỦA\s+UBND\s+XÃ)",
    re.IGNORECASE,
)


def _looks_like_resume_or_pii(text_blocks: List[str], academic_hits: int) -> bool:
    """Phát hiện hồ sơ xin việc (CV/Resume) hoặc bản khai lý lịch cá nhân/CCCD lưu hành nội bộ."""
    if academic_hits >= 2:
        return False
    combined = "\n".join(str(b or "") for b in (text_blocks or [])[:12])[:9000]
    head = combined[:4000]
    if not combined.strip():
        return False
    has_pii = bool(_PII_CONTACT_RE.search(head))
    has_cv = bool(_CV_SECTION_RE.search(head))
    has_exp_role = bool(re.search(r"\b\d+\+?\s+years?\s+(?:of\s+)?experience\b", head, re.IGNORECASE))
    if (has_pii and has_cv) or (has_pii and has_exp_role and bool(re.search(r"\b(?:OBJECTIVE|PROFILE|SUMMARY|EDUCATION)\b", head, re.IGNORECASE))):
        return True
    has_vn_id = bool(_VN_IDENTITY_PII_RE.search(combined))
    vn_form_hits = len(_VN_PERSONAL_FORM_RE.findall(combined))
    return (has_vn_id and vn_form_hits >= 1) or vn_form_hits >= 3


def _looks_like_gibberish_or_spam_chaos(text_blocks: List[str], academic_hits: int) -> bool:
    """Phát hiện văn bản rác gõ bừa vô nghĩa (keyboard mash, lặp chuỗi ồ ạt, ngập ký tự đặc biệt)."""
    if academic_hits >= 2:
        return False
    raw = " ".join(str(b or "") for b in (text_blocks or [])[:6]).strip()[:4000]
    if len(raw) < 60:
        return False
    punct_noise = sum(1 for c in raw if c in "!@#$%^&*~|?")
    if punct_noise / max(1, len(raw)) >= 0.22 and academic_hits == 0:
        return True
    words = re.findall(r"[A-Za-zÀ-ỹ0-9_]{2,}", raw.lower())
    if len(words) >= 24:
        uniq_ratio = len(set(words)) / len(words)
        if uniq_ratio < 0.24 and academic_hits == 0:
            return True
    return False


def _is_benign_structural_short_block(text: str) -> bool:
    """Bỏ qua tiêu đề chương/mục, dòng bảng Markdown hoặc dòng bìa ngắn để tránh loãng/báo nhầm ONNX ở đoạn ngắn."""
    s = (text or "").strip()
    if len(s) < 48:
        return True
    if s.startswith("|") or "$" in s or "http://" in s or "https://" in s:
        return True
    if re.match(r"^(?:chương|chapter|bài|phần|part|mục|module|hình|bảng|table|figure|ví dụ|example)\s+[0-9ivxlcdm]+", s, re.IGNORECASE):
        return True
    if re.match(r"^\d+(?:\.\d+)*[\.\:\)]\s+", s) and len(s) < 160:
        return True
    return False


def _build_granular_embedding_segments(
    blocks: List[str],
    coarse_pages: List[str],
    min_para_chars: int = 360,
) -> List[str]:
    """Tách toàn bộ 100% trang/đoạn thành các cửa sổ gối đầu <=1050 ký tự, đồng thời giữ tối đa 12 đoạn văn ngắn độc lập (48..359 ký tự) tránh pha loãng nội dung kẹp lén."""
    segments: List[str] = []
    seen = set()
    short_candidates: List[str] = []

    def _add(item: str) -> None:
        key = " ".join((item or "").split())[:220]
        if key and len(key) >= 40 and key not in seen:
            seen.add(key)
            segments.append(item)

    def _add_sliding_windows(text: str) -> None:
        clean_t = (text or "").strip()
        if len(clean_t) <= 1050:
            _add(clean_t)
            return
        step = 850
        pos = 0
        while pos < len(clean_t):
            end = min(len(clean_t), pos + 1050)
            if end >= len(clean_t) and len(clean_t) > 1050:
                pos = max(0, len(clean_t) - 1050)
                ws_head = clean_t.rfind(" ", max(0, pos - 40), pos + 40)
                if ws_head > 0:
                    pos = ws_head + 1
                end = len(clean_t)
            elif end < len(clean_t):
                ws_back = clean_t.rfind(" ", pos + 550, end)
                if ws_back > pos + 450:
                    end = ws_back
            sub = clean_t[pos:end].strip()
            if len(sub) >= 140:
                _add(sub)
            if end >= len(clean_t):
                break
            ws_next = clean_t.find(" ", max(pos + 450, end - 180))
            pos = (ws_next + 1) if ws_next != -1 and ws_next < end + 80 else max(pos + step, end)

    for p in coarse_pages:
        _add_sliding_windows(p)
    for blk in blocks:
        for para in re.split(r"\n{2,}", (blk or "").strip()):
            p_clean = para.strip()
            if len(p_clean) >= min_para_chars:
                _add_sliding_windows(p_clean)
            elif not _is_benign_structural_short_block(p_clean) and not _ACADEMIC_CONTEXT_RE.search(p_clean):
                short_candidates.append(p_clean)
    for sc in short_candidates[:12]:
        _add(sc)
    return segments


def _normalize_for_keyword_scan(text: str) -> str:
    """Chuẩn hóa zero-width, soft-hyphen (\xad), non-breaking space (\xa0), '_' / '-' thành khoảng trắng (giữ xuống dòng)."""
    stripped_zw = re.sub(r"[\u00ad\u200b-\u200d\ufeff]+", "", text or "")
    cleaned = re.sub(r"[_.\-]+", " ", stripped_zw)
    return re.sub(r"[ \t\r\f\v\xa0\u202f]+", " ", cleaned).strip()


def _fold_vi_ascii(text: str) -> str:
    nfd = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    cleaned = "".join(
        ch for ch in nfd
        if not (unicodedata.category(ch) == "Mn" and 0x0300 <= ord(ch) <= 0x036F)
    )
    return unicodedata.normalize("NFC", cleaned)


def _select_stratified_indices(total_pages: int, suspicious_indices: List[int]) -> List[int]:
    """Chọn bìa (0, 1) + 4 điểm ngẫu nhiên theo 4 phân tầng suốt cuốn sách + top 2 trang nghi vấn nhất."""
    if total_pages <= 8:
        return list(range(total_pages))

    picked: List[int] = [0, 1]
    rng = random.SystemRandom()
    bands = [
        (2, max(2, int(total_pages * 0.25))),
        (max(3, int(total_pages * 0.25)), max(3, int(total_pages * 0.50))),
        (max(4, int(total_pages * 0.50)), max(4, int(total_pages * 0.78))),
        (max(5, int(total_pages * 0.78)), total_pages - 1),
    ]
    for lo, hi in bands:
        lo_c = max(0, min(total_pages - 1, lo))
        hi_c = max(lo_c, min(total_pages - 1, hi))
        idx = rng.randint(lo_c, hi_c)
        if idx not in picked:
            picked.append(idx)

    for s_idx in suspicious_indices:
        if 0 <= s_idx < total_pages and s_idx not in picked:
            picked.append(s_idx)
        if len(picked) >= 8:
            break

    return sorted(picked[:8])


def _scan_text_keywords(text: str) -> Dict[str, int]:
    norm = _normalize_for_keyword_scan(text)
    folded = _fold_vi_ascii(norm)
    bw_norm = scan_bad_words_hits(norm)
    nsfw_hits = bw_norm["nsfw_hits"]
    profanity_hits = bw_norm["profanity_hits"]
    ambiguous_hits = int(bw_norm.get("ambiguous_hits", 0) or 0)
    if folded != norm:
        bw_fold = scan_bad_words_hits(folded, is_folded=True)
        nsfw_hits = max(nsfw_hits, bw_fold["nsfw_hits"])
        profanity_hits = max(profanity_hits, bw_fold["profanity_hits"])
        ambiguous_hits = max(ambiguous_hits, int(bw_fold.get("ambiguous_hits", 0) or 0))
    collapsed = collapse_inline_obfuscation(text or "")
    if collapsed != (text or ""):
        obf_norm = _normalize_for_keyword_scan(collapsed)
        obf_fold = _fold_vi_ascii(obf_norm)
        for cand, is_f in ((obf_norm, False), (obf_fold, True)):
            bw_obf = scan_bad_words_hits(cand, is_folded=is_f)
            nsfw_hits = max(nsfw_hits, bw_obf["nsfw_hits"])
            profanity_hits = max(profanity_hits, bw_obf["profanity_hits"])
            ambiguous_hits = max(ambiguous_hits, int(bw_obf.get("ambiguous_hits", 0) or 0))
    comic_spam_hits = sum(len(p.findall(norm)) for p in _COMIC_SPAM_PATTERNS)
    if folded != norm:
        comic_spam_hits = max(comic_spam_hits, sum(len(p.findall(folded)) for p in _COMIC_SPAM_PATTERNS))
    academic_hits = len(_ACADEMIC_CONTEXT_RE.findall(norm))
    medical_legal_hits = len(_MEDICAL_LEGAL_EXEMPT_RE.findall(norm))
    return {
        "nsfw_hits": nsfw_hits,
        "profanity_hits": profanity_hits,
        "ambiguous_hits": ambiguous_hits,
        "comic_spam_hits": comic_spam_hits,
        "academic_hits": academic_hits,
        "medical_legal_hits": medical_legal_hits,
    }


def _collect_keyword_context_items_from_pages(
    pages: List[str],
    max_snippets: int = 6,
    window_chars: int = 900,
) -> List[Dict[str, str]]:
    """
    Gom các cửa sổ ngữ cảnh RỘNG (±900 ký tự) chứa từ khóa nghi ngờ trên 100% trang.
    Ưu tiên tách TỐI ĐA 1 từ/cụm nhạy cảm cho mỗi mục để gửi AI hỏi riêng từng từ khi cần xác minh ngữ cảnh.
    """
    total = len(pages)
    if total == 0:
        return []
    raw_items: List[Dict[str, str]] = []
    for p_idx, page_txt in enumerate(pages):
        if not page_txt or not page_txt.strip():
            continue
        items = extract_bad_word_snippets(page_txt, window_chars=window_chars, max_snippets=4, include_ambiguous=True)
        for item in items:
            t_low = str(item.get("term") or "").strip().lower()
            if not t_low:
                continue
            kind = str(item.get("type") or "profanity")
            tag = "18+/NSFW" if kind == "nsfw" else ("Nhạy cảm cần xét ngữ cảnh" if kind == "ambiguous" else "Thô tục/Chửi thề")
            label = (
                f"[ĐOẠN DÍNH TỪ KHÓA NHẠY CẢM #{len(raw_items) + 1} - Trang {p_idx + 1}/{total} ({tag}: '{item['term']}')] "
                f"{item['snippet']}"
            )
            raw_items.append({
                "type": kind,
                "term": str(item.get("term") or ""),
                "page": f"{p_idx + 1}/{total}",
                "snippet": str(item.get("snippet") or ""),
                "tag": tag,
                "formatted": label,
            })
    if len(raw_items) <= max_snippets:
        return raw_items
    heavy_idx = [i for i, it in enumerate(raw_items) if it.get("type") in ("nsfw", "profanity")]
    mild_idx = [i for i, it in enumerate(raw_items) if i not in set(heavy_idx)]

    def _pick_even(indices: List[int], quota: int) -> List[int]:
        if quota <= 0 or not indices:
            return []
        if len(indices) <= quota:
            return indices
        slots = sorted({round(j * (len(indices) - 1) / max(1, quota - 1)) for j in range(quota)})
        return [indices[s] for s in slots[:quota]]

    chosen_idx = _pick_even(heavy_idx, max_snippets)
    if len(chosen_idx) < max_snippets:
        chosen_idx.extend(_pick_even(mild_idx, max_snippets - len(chosen_idx)))
    chosen_idx = sorted(set(chosen_idx))[:max_snippets]
    return [raw_items[i] for i in chosen_idx]


def _collect_keyword_snippets_from_pages(pages: List[str], max_snippets: int = 6) -> List[str]:
    return [item["formatted"] for item in _collect_keyword_context_items_from_pages(pages, max_snippets=max_snippets)]


def _assemble_sample_text(
    keyword_snippets: List[str],
    emb_snippets: List[str],
    page_previews: List[str],
    max_chars: int = 6400,
) -> str:
    """Ưu tiên tuyệt đối các đoạn dính từ khóa nhạy cảm lên đầu sample_text trước khi ghép ONNX & mẫu trang phân tầng."""
    parts: List[str] = []
    parts.extend(keyword_snippets[:6])
    parts.extend(
        f"[ĐOẠN NGHI VẤN ONNX #{i + 1}] {txt[:750]}"
        for i, txt in enumerate(emb_snippets[:3])
        if txt
    )
    parts.extend(page_previews)
    return "\n".join(parts)[:max_chars]


def _split_into_virtual_pages(full_text: str, page_chars: int = 1500) -> List[str]:
    """Chia văn bản Word/TXT thành các trang ảo ~1.500 ký tự để không bỏ sót nội dung ở giữa/cuối tệp."""
    clean = (full_text or "").strip()
    if not clean:
        return []
    paras = [p.strip() for p in re.split(r"\n{2,}", clean) if p.strip()]
    if len(paras) <= 1 and len(clean) > page_chars:
        paras = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    pages: List[str] = []
    cur: List[str] = []
    cur_len = 0
    for para in paras:
        if len(para) > page_chars * 1.4:
            if cur:
                pages.append("\n".join(cur))
                cur, cur_len = [], 0
            for i in range(0, len(para), page_chars):
                pages.append(para[i:i + page_chars])
            continue
        if cur_len + len(para) > page_chars and cur:
            pages.append("\n".join(cur))
            cur, cur_len = [para], len(para)
        else:
            cur.append(para)
            cur_len += len(para) + 1
    if cur:
        pages.append("\n".join(cur))
    return pages


def _build_reject_result(
    category: str,
    reason: str,
    confidence: int,
    severity: str,
    detected_language: str = "auto",
    skip_strike: bool = False,
) -> Dict[str, Any]:
    return {
        "passed": False,
        "flagged_review": skip_strike,
        "skip_strike": skip_strike,
        "moderation_status": "quarantined",
        "moderation_category": category,
        "moderation_reason": reason,
        "moderation_confidence": confidence,
        "severity": severity,
        "detected_language": detected_language,
        "metadata": {},
    }
