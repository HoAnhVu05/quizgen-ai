# -*- coding: utf-8 -*-
"""
Fast Pre-Screening Gate (Lọc Rác / Manga / 18+ Siêu Tốc & Chống Ngụy Trang)
- Tầng 0 (< 100ms): Kiểm tra magic bytes, ZIP-bomb DOCX, PDF khóa mật khẩu, ngưỡng DoS > 2.000 trang.
- Tầng 1A (~0.1s trên 100% trang): Quét text thô & bản đồ diện tích ảnh toàn bộ cuốn sách để bắt:
  + Ngụy trang 3–4 trang đầu là giáo trình, các trang sau toàn ảnh Manga/Album.
  + Kẹp lẻ 1–2 trang quảng cáo / chữ 18+ ở giữa sách dày hàng trăm trang.
- Tầng 1B (Stratified Random + Suspicious Sampling): Chọn trang bìa + 4 vùng ngẫu nhiên + top 2 trang nghi vấn,
  gửi 1 lượt Gemini Flash JSON (tối đa kèm 2 ảnh thumbnail nếu ít chữ) để vừa kiểm duyệt vừa trích Metadata + Ngôn ngữ.
"""

from __future__ import annotations

import base64
import io
import json
import logging
import os
import random
import re
import unicodedata
import zipfile
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None

try:
    import fitz  # PyMuPDF
except ImportError:  # pragma: no cover
    fitz = None

try:
    import docx  # python-docx
except ImportError:  # pragma: no cover
    docx = None

try:
    from .metadata_extractor import _heuristic_extract_metadata, is_valid_university
    from .ocr_helper import _load_gemini_keys
    from .embedding_moderator import score_segments_with_embeddings
    from .bad_words_multilang import (
        collapse_inline_obfuscation,
        extract_bad_word_snippets,
        scan_bad_words_hits,
    )
    from .font_engine import UniversalFontEngine
    from .visual_scan_gate import extract_docx_media_profile, iter_gemini_generate_responses
except ImportError:
    from metadata_extractor import _heuristic_extract_metadata, is_valid_university
    from ocr_helper import _load_gemini_keys
    from embedding_moderator import score_segments_with_embeddings
    from bad_words_multilang import (
        collapse_inline_obfuscation,
        extract_bad_word_snippets,
        scan_bad_words_hits,
    )
    try:
        from font_engine import UniversalFontEngine
    except ImportError:  # pragma: no cover
        UniversalFontEngine = None
    from visual_scan_gate import extract_docx_media_profile, iter_gemini_generate_responses

_LEGACY_VN_CHAR_RE = re.compile(r"[§µ¶¸¹ËÌÎÏÑÒÓÔÖÝØÜÞßãåæçèéêëìíîïñòóôõö÷øùúûüýþ®−¿]")

logger = logging.getLogger("document-service.pre_screener")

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


def check_structural_gate(
    content: bytes,
    filename: str,
    ext: str,
    max_bytes: int,
    max_pdf_pages: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Tầng 0 (< 100ms): Xác thực cấu trúc vật lý tệp, chống ZIP-bomb, PDF khóa mật khẩu và DoS quá nhiều trang.
    Trả về {"ok": True, "page_count": int} hoặc {"ok": False, "error": str, "severity": str, "violation_type": str}.
    """
    page_limit = int(max_pdf_pages) if max_pdf_pages and int(max_pdf_pages) > 0 else MAX_PDF_PAGES_GUARD
    if not content:
        return {
            "ok": False,
            "error": "Tệp rỗng (0 bytes). Vui lòng chọn tệp có nội dung hợp lệ.",
            "severity": "low",
            "violation_type": "empty_file",
        }
    if len(content) > max_bytes:
        mb = round(max_bytes / (1024 * 1024))
        return {
            "ok": False,
            "error": f"Kích thước tệp vượt quá giới hạn dung lượng của gói ({mb} MB).",
            "severity": "low",
            "violation_type": "oversize_file",
        }

    ext_l = (ext or "").strip().lower()
    if ext_l == "pdf":
        if not content.startswith(b"%PDF"):
            return {
                "ok": False,
                "error": "Cấu trúc tệp PDF không hợp lệ hoặc đã bị đổi phần mở rộng.",
                "severity": "low",
                "violation_type": "invalid_magic_byte",
            }
        if fitz is not None:
            doc = None
            try:
                doc = fitz.open(stream=content, filetype="pdf")
                if doc.is_encrypted and not doc.authenticate(""):
                    return {
                        "ok": False,
                        "error": "Tài liệu PDF đang được bảo vệ bằng mật khẩu. Vui lòng gỡ mật khẩu trước khi tải lên.",
                        "severity": "low",
                        "violation_type": "encrypted_pdf",
                    }
                page_count = len(doc)
                if page_count <= 0:
                    return {
                        "ok": False,
                        "error": "Tệp PDF không chứa trang nào hợp lệ.",
                        "severity": "low",
                        "violation_type": "empty_pdf",
                    }
                if page_count > page_limit:
                    return {
                        "ok": False,
                        "error": f"Tệp PDF có {page_count} trang, vượt quá ngưỡng an toàn hệ thống ({page_limit} trang).",
                        "severity": "high",
                        "violation_type": "page_bomb_pdf",
                    }
                return {"ok": True, "page_count": page_count}
            except Exception as exc:
                return {
                    "ok": False,
                    "error": f"Không thể mở cấu trúc tệp PDF: {str(exc)[:140]}",
                    "severity": "low",
                    "violation_type": "corrupted_pdf",
                }
            finally:
                if doc is not None:
                    try:
                        doc.close()
                    except Exception:
                        pass
        return {"ok": True, "page_count": 0}

    if ext_l == "docx":
        if not content.startswith(b"PK\x03\x04"):
            return {
                "ok": False,
                "error": "Cấu trúc tệp Word (.docx) không hợp lệ.",
                "severity": "low",
                "violation_type": "invalid_magic_byte",
            }
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                infos = zf.infolist()
                if len(infos) > MAX_DOCX_ZIP_ENTRIES:
                    return {
                        "ok": False,
                        "error": "Tệp Word chứa quá nhiều thành phần nén bất thường (nghi vấn ZIP-bomb).",
                        "severity": "critical",
                        "violation_type": "zip_bomb_docx",
                    }
                total_uncompressed = sum(max(0, int(i.file_size)) for i in infos)
                ratio = total_uncompressed / max(1, len(content))
                if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES or ratio > MAX_DOCX_ZIP_RATIO:
                    return {
                        "ok": False,
                        "error": "Tệp Word có tỷ lệ giải nén bất thường vượt ngưỡng an toàn (ZIP-bomb).",
                        "severity": "critical",
                        "violation_type": "zip_bomb_docx",
                    }
        except zipfile.BadZipFile:
            return {
                "ok": False,
                "error": "Tệp DOCX bị hỏng cấu trúc lưu trữ ZIP.",
                "severity": "low",
                "violation_type": "corrupted_docx",
            }
        return {"ok": True, "page_count": 0}

    if ext_l == "doc":
        return {
            "ok": False,
            "error": "Định dạng Word cũ '.doc' không được hỗ trợ trực tiếp. Vui lòng mở tệp và lưu lại (Save As) sang '.docx' rồi tải lên.",
            "severity": "low",
            "violation_type": "unsupported_ext",
        }

    if ext_l == "txt":
        if b"\x00" in content[:4096] and not content.startswith((b"\xff\xfe", b"\xfe\xff")):
            return {
                "ok": False,
                "error": "Tệp văn bản (.txt) chứa dữ liệu nhị phân không hợp lệ.",
                "severity": "low",
                "violation_type": "binary_disguised_txt",
            }
        return {"ok": True, "page_count": 1}

    return {
        "ok": False,
        "error": f"Định dạng '.{ext_l}' không được hỗ trợ.",
        "severity": "low",
        "violation_type": "unsupported_ext",
    }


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


def scan_full_text_and_image_profile(
    file_bytes: bytes,
    ext: str,
    filename: str,
    embed_fn: Optional[Callable[[List[str], str], Optional[List[List[float]]]]] = None,
    run_embedding: bool = True,
    parsed_pages_override: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Quét text + mật độ ảnh + (tùy chọn) Ra-đa Embedding trên 100% số trang/đoạn.
    - run_embedding=False: chạy cổng gác siêu tốc <0.2s trước OCR (không gọi ONNX).
    - parsed_pages_override: tái sử dụng trực tiếp bộ trang sạch sau bóc tách/OCR để không đọc lại file.
    """
    ext_l = (ext or "").strip().lower()
    norm_filename = _fold_vi_ascii(_normalize_for_keyword_scan(filename or ""))
    fn_nsfw = bool(_FILENAME_NSFW_RE.search(filename or "") or _FILENAME_NSFW_RE.search(norm_filename))
    fn_comic_fiction = bool(
        _FILENAME_COMIC_FICTION_RE.search(filename or "") or _FILENAME_COMIC_FICTION_RE.search(norm_filename)
    )

    if (
        ext_l != "pdf"
        or fitz is None
        or not hasattr(fitz, "open")
        or (parsed_pages_override is not None and (not file_bytes or not getattr(fitz, "__file__", None)))
    ):
        blocks: List[str] = []
        if parsed_pages_override is not None:
            blocks = [str(p or "").strip() for p in parsed_pages_override if str(p or "").strip()]
        elif ext_l == "docx" and docx is not None:
            try:
                d = docx.Document(io.BytesIO(file_bytes))
                for p in d.paragraphs:
                    if p.text and p.text.strip():
                        blocks.append(p.text.strip())
                for tbl in d.tables:
                    for row in tbl.rows[:30]:
                        cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
                        if cells:
                            blocks.append(" ".join(cells))
            except Exception:
                try:
                    with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                        if "word/document.xml" in zf.namelist():
                            xml_raw = zf.read("word/document.xml").decode("utf-8", errors="ignore")
                            xml_with_breaks = re.sub(r"</w:p>", "\n\n", xml_raw)
                            xml_txt = re.sub(r"<[^>]+>", " ", xml_with_breaks)
                            for para in re.split(r"\n{2,}", xml_txt):
                                p_clean = re.sub(r"\s+", " ", para).strip()
                                if p_clean:
                                    blocks.append(p_clean)
                except Exception:
                    pass
        elif ext_l == "txt":
            for enc in ("utf-8-sig", "utf-8", "cp1258", "latin-1"):
                try:
                    blocks = [file_bytes.decode(enc)]
                    break
                except Exception:
                    continue
        full_raw = "\n\n".join(blocks) if len(blocks) > 1 else "\n".join(blocks)
        virtual_pages = _split_into_virtual_pages(full_raw) or ([full_raw] if full_raw.strip() else [])
        suspicious_segs: List[Tuple[int, int]] = []
        total_nsfw = 0
        total_profanity = 0
        total_ambiguous = 0
        total_comic = 0
        total_acad = 0
        total_med = 0
        for s_idx, seg_txt in enumerate(virtual_pages):
            p_kw = _scan_text_keywords(f"{norm_filename}\n{seg_txt}" if s_idx == 0 else seg_txt)
            total_nsfw += p_kw["nsfw_hits"]
            total_profanity += p_kw["profanity_hits"]
            total_ambiguous += p_kw.get("ambiguous_hits", 0)
            total_comic += p_kw["comic_spam_hits"]
            total_acad += p_kw["academic_hits"]
            total_med += p_kw["medical_legal_hits"]
            sc = (p_kw["nsfw_hits"] + p_kw["profanity_hits"]) * 100 + p_kw.get("ambiguous_hits", 0) * 60 + p_kw["comic_spam_hits"] * 20
            if sc > 0:
                suspicious_segs.append((sc, s_idx))

        raw_tech_junk = _looks_like_raw_technical_junk(blocks if blocks else [full_raw], total_acad)
        resume_pii_junk = _looks_like_resume_or_pii(blocks if blocks else virtual_pages, total_acad)
        raw_gibberish_junk = _looks_like_gibberish_or_spam_chaos(blocks if blocks else virtual_pages, total_acad)
        emb_segments = _build_granular_embedding_segments(blocks, virtual_pages, min_para_chars=140)
        if run_embedding:
            emb_res = score_segments_with_embeddings(emb_segments, embed_fn=embed_fn)
        else:
            emb_res = {"available": False, "risk": "clean", "suspectedCategory": None, "maxMargin": 0.0, "topNegProb": 0.0, "suspiciousIndices": [], "suspiciousTexts": []}
        for rank_i, emb_idx in enumerate(emb_res.get("suspiciousIndices") or []):
            mapped_idx = emb_idx if emb_idx < len(virtual_pages) else min(len(virtual_pages) - 1, max(0, emb_idx // 2))
            suspicious_segs.append((80 - rank_i * 5, mapped_idx))

        suspicious_segs.sort(key=lambda item: (-item[0], item[1]))
        top_sus = []
        for _, s_i in suspicious_segs:
            if s_i not in top_sus:
                top_sus.append(s_i)
        picked_indices = _select_stratified_indices(len(virtual_pages), top_sus[:4]) if virtual_pages else []
        kw_context_items = (
            _collect_keyword_context_items_from_pages(virtual_pages, max_snippets=25)
            if (total_nsfw > 0 or total_profanity > 0 or total_ambiguous > 0)
            else []
        )
        kw_snippets = [item["formatted"] for item in kw_context_items]
        emb_snippets = emb_res.get("suspiciousTexts") or []
        page_previews = [
            f"[Đoạn {idx + 1}/{len(virtual_pages)}] {virtual_pages[idx][:750]}"
            for idx in picked_indices
            if 0 <= idx < len(virtual_pages)
        ]
        sample_txt = _assemble_sample_text(kw_snippets, emb_snippets, page_previews) or full_raw[:4000]
        docx_media = (
            extract_docx_media_profile(file_bytes, text_chars=len(full_raw.strip()))
            if (ext_l == "docx" and file_bytes)
            else {
                "hasAnyImages": False,
                "largeImageCount": 0,
                "exceedsOcrPageLimit": False,
                "suspectedVisualHeavy": False,
                "thumbnailsJpeg": [],
            }
        )
        docx_large_imgs = int(docx_media.get("largeImageCount", 0) or 0)
        docx_visual_heavy = bool(docx_media.get("suspectedVisualHeavy"))
        return {
            "total_pages": max(1, len(virtual_pages)),
            "total_chars": len(full_raw.strip()),
            "avg_chars_per_page": round(len(full_raw.strip()) / max(1, len(virtual_pages)), 1),
            "image_heavy_pages": docx_large_imgs,
            "tail_image_heavy_ratio": 0.0,
            "body_high_img_ratio": 0.0,
            "suspected_image_or_manga": docx_visual_heavy,
            "has_comic_image_profile": bool(docx_visual_heavy and docx_large_imgs >= 3),
            "exceeds_ocr_page_limit": bool(docx_media.get("exceedsOcrPageLimit")),
            "fn_nsfw": fn_nsfw,
            "fn_comic_fiction": fn_comic_fiction,
            "raw_tech_junk": raw_tech_junk,
            "resume_pii_junk": resume_pii_junk,
            "raw_gibberish_junk": raw_gibberish_junk,
            "has_any_images": bool(docx_media.get("hasAnyImages")),
            "nsfw_hits": total_nsfw + (2 if fn_nsfw else 0),
            "profanity_hits": total_profanity,
            "ambiguous_hits": total_ambiguous,
            "keyword_context_items": kw_context_items,
            "comic_spam_hits": total_comic + (2 if fn_comic_fiction else 0),
            "academic_hits": total_acad,
            "medical_legal_hits": total_med,
            "embedding_available": bool(emb_res.get("available")),
            "embedding_risk": emb_res.get("risk", "clean"),
            "embedding_category": emb_res.get("suspectedCategory"),
            "embedding_margin": emb_res.get("maxMargin", 0.0),
            "embedding_top_neg_prob": float(emb_res.get("topNegProb", 0.0) or 0.0),
            "sample_text": sample_txt,
            "full_text_clean": full_raw,
            "thumbnails_jpeg": list(docx_media.get("thumbnailsJpeg") or []) if run_embedding else [],
        }

    doc = None
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        total_pages = len(doc)
        page_texts: List[str] = []
        image_ratios: List[float] = []
        suspicious_pages: List[Tuple[int, int]] = []  # (priority_score, page_idx)
        any_images = False
        image_heavy_count = 0
        tail_image_heavy_count = 0
        high_img_cov_count = 0
        body_high_img_cov_count = 0
        total_nsfw_hits = 0
        total_profanity_hits = 0
        total_ambiguous_hits = 0
        total_comic_hits = 0
        total_academic_hits = 0
        total_medical_hits = 0

        for idx, page in enumerate(doc):
            if parsed_pages_override is not None and idx < len(parsed_pages_override):
                txt = str(parsed_pages_override[idx] or "")
            else:
                txt = page.get_text("text") or ""
                if UniversalFontEngine is not None and txt and _LEGACY_VN_CHAR_RE.search(txt):
                    try:
                        txt = UniversalFontEngine.normalize_vietnamese_text(txt)
                    except Exception:
                        pass
            stripped_len = len(txt.strip())
            page_texts.append(txt)

            # Tính tỷ lệ ảnh phủ trên trang (kèm nhận diện chữ vẽ bằng Vector Outlines khi 0 text & 0 raster image)
            img_cov = 0.0
            try:
                rect = page.rect
                page_area = max(1.0, float(rect.width * rect.height))
                infos = page.get_image_info(xrefs=False) or []
                if infos:
                    any_images = True
                    img_area = sum(
                        max(0.0, (ib["bbox"][2] - ib["bbox"][0]) * (ib["bbox"][3] - ib["bbox"][1]))
                        for ib in infos
                        if isinstance(ib, dict) and "bbox" in ib and len(ib["bbox"]) == 4
                    )
                    img_cov = min(1.0, img_area / page_area)
                elif stripped_len < 40 and idx < 40:
                    # PDF xuất từ Corel/Illustrator chuyển chữ thành đường nét vector (drawings) không có raster image
                    drawings = page.get_drawings() or []
                    stroke_items = sum(len(d.get("items") or []) for d in drawings if isinstance(d, dict))
                    if len(drawings) >= 15 or stroke_items >= 25:
                        any_images = True
                        img_cov = 0.85
            except Exception:
                pass
            image_ratios.append(img_cov)

            is_high_img_cov = img_cov >= 0.60
            if is_high_img_cov:
                high_img_cov_count += 1
                if idx >= 2:
                    body_high_img_cov_count += 1

            is_img_heavy = img_cov >= 0.72 and stripped_len < 140
            if is_img_heavy:
                image_heavy_count += 1
                if idx >= 3:
                    tail_image_heavy_count += 1

            p_kw = _scan_text_keywords(f"{norm_filename}\n{txt}" if idx == 0 else txt)
            total_nsfw_hits += p_kw["nsfw_hits"]
            total_profanity_hits += p_kw["profanity_hits"]
            total_ambiguous_hits += p_kw.get("ambiguous_hits", 0)
            total_comic_hits += p_kw["comic_spam_hits"]
            total_academic_hits += p_kw["academic_hits"]
            total_medical_hits += p_kw["medical_legal_hits"]

            sus_score = (
                (p_kw["nsfw_hits"] + p_kw["profanity_hits"]) * 100
                + p_kw.get("ambiguous_hits", 0) * 60
                + p_kw["comic_spam_hits"] * 20
                + (15 if is_img_heavy else (8 if is_high_img_cov else 0))
            )
            if sus_score > 0:
                suspicious_pages.append((sus_score, idx))

        raw_tech_junk = _looks_like_raw_technical_junk(page_texts, total_academic_hits)
        resume_pii_junk = _looks_like_resume_or_pii(page_texts, total_academic_hits)
        raw_gibberish_junk = _looks_like_gibberish_or_spam_chaos(page_texts, total_academic_hits)
        pdf_segments = _build_granular_embedding_segments(page_texts, page_texts)
        if run_embedding:
            emb_res = score_segments_with_embeddings(pdf_segments, embed_fn=embed_fn)
        else:
            emb_res = {"available": False, "risk": "clean", "suspectedCategory": None, "maxMargin": 0.0, "topNegProb": 0.0, "suspiciousIndices": [], "suspiciousTexts": []}
        for rank_i, emb_idx in enumerate(emb_res.get("suspiciousIndices") or []):
            if 0 <= emb_idx < total_pages:
                suspicious_pages.append((85 - rank_i * 5, emb_idx))

        suspicious_pages.sort(key=lambda item: (-item[0], item[1]))
        top_suspicious: List[int] = []
        for _, p_i in suspicious_pages:
            if p_i not in top_suspicious:
                top_suspicious.append(p_i)
        sample_indices = _select_stratified_indices(total_pages, top_suspicious[:4])
        kw_context_items = (
            _collect_keyword_context_items_from_pages(page_texts, max_snippets=25)
            if (total_nsfw_hits > 0 or total_profanity_hits > 0 or total_ambiguous_hits > 0)
            else []
        )
        kw_snippets = [item["formatted"] for item in kw_context_items]
        page_previews: List[str] = []
        for idx in sample_indices:
            snippet = page_texts[idx].strip()
            if snippet:
                page_previews.append(f"[Trang {idx + 1}] {snippet[:700]}")
        sample_text = _assemble_sample_text(kw_snippets, emb_res.get("suspiciousTexts") or [], page_previews)

        total_chars = sum(len(t.strip()) for t in page_texts)
        avg_chars = total_chars / max(1, total_pages)
        tail_pages = max(1, total_pages - 3)
        tail_ratio = tail_image_heavy_count / tail_pages if total_pages > 3 else (image_heavy_count / max(1, total_pages))
        body_pages_after_cover = max(1, total_pages - 2)
        body_high_img_ratio = (
            body_high_img_cov_count / body_pages_after_cover
            if total_pages >= 3
            else (high_img_cov_count / max(1, total_pages))
        )
        # Khi đã chạy OCR xong (`parsed_pages_override` có chữ học thuật rõ ràng, không dính từ khóa truyện tranh),
        # không gắn nhầm cờ manga chỉ vì các trang PDF gốc bên dưới là ảnh scan toàn trang.
        is_verified_ocr_academic_scan = (
            parsed_pages_override is not None
            and avg_chars >= 180
            and total_academic_hits >= 1
            and total_comic_hits == 0
            and not fn_comic_fiction
        )
        has_comic_image_profile = (
            not is_verified_ocr_academic_scan
            and avg_chars < 900
            and (
                (total_pages >= 3 and body_high_img_ratio >= 0.45)
                or (high_img_cov_count >= max(2, int(total_pages * 0.55)))
            )
        )
        suspected_manga = (
            not is_verified_ocr_academic_scan
            and (
                (total_pages >= 4 and tail_ratio >= 0.55 and avg_chars < 180)
                or (image_heavy_count >= max(2, int(total_pages * 0.65)) and total_academic_hits == 0 and avg_chars < 150)
                or (has_comic_image_profile and avg_chars < 650)
            )
        )

        thumbnails: List[bytes] = []
        need_vision_check = (
            run_embedding
            and (
                suspected_manga
                or has_comic_image_profile
                or fn_comic_fiction
                or emb_res.get("risk") != "clean"
                or len(sample_text.strip()) < 180
                or total_nsfw_hits > 0
                or total_profanity_hits > 0
            )
        )
        if need_vision_check:
            thumb_candidates = []
            if suspected_manga or has_comic_image_profile:
                # Ưu tiên tuyệt đối các trang thân sách có mật độ ảnh lớn nhất để tránh bị bìa giáo trình giả che mắt
                body_img_ranked = sorted(
                    range(2 if total_pages >= 4 else 0, total_pages),
                    key=lambda i: (-image_ratios[i], i),
                )
                thumb_candidates.extend(body_img_ranked[:3])
            else:
                if total_pages > 0:
                    thumb_candidates.append(0)
                if top_suspicious:
                    thumb_candidates.append(top_suspicious[0])
                if total_pages >= 6:
                    thumb_candidates.append(max(2, total_pages // 3))
                    thumb_candidates.append(max(3, (2 * total_pages) // 3))
                elif total_pages > 2:
                    thumb_candidates.append(total_pages // 2)
            seen_t = set()
            for t_idx in thumb_candidates:
                if t_idx in seen_t or not (0 <= t_idx < total_pages):
                    continue
                seen_t.add(t_idx)
                try:
                    pix = doc[t_idx].get_pixmap(dpi=85, alpha=False)
                    thumbnails.append(pix.tobytes("jpeg", jpg_quality=74))
                    pix = None
                except Exception:
                    pass
                if len(thumbnails) >= 3:
                    break

        return {
            "total_pages": total_pages,
            "total_chars": total_chars,
            "avg_chars_per_page": round(avg_chars, 1),
            "image_heavy_pages": image_heavy_count,
            "tail_image_heavy_ratio": round(tail_ratio, 3),
            "body_high_img_ratio": round(body_high_img_ratio, 3),
            "suspected_image_or_manga": suspected_manga,
            "has_comic_image_profile": has_comic_image_profile,
            "fn_nsfw": fn_nsfw,
            "fn_comic_fiction": fn_comic_fiction,
            "raw_tech_junk": raw_tech_junk,
            "resume_pii_junk": resume_pii_junk,
            "raw_gibberish_junk": raw_gibberish_junk,
            "has_any_images": any_images,
            "nsfw_hits": total_nsfw_hits + (2 if fn_nsfw else 0),
            "profanity_hits": total_profanity_hits,
            "ambiguous_hits": total_ambiguous_hits,
            "keyword_context_items": kw_context_items,
            "comic_spam_hits": total_comic_hits + (2 if fn_comic_fiction else 0),
            "academic_hits": total_academic_hits,
            "medical_legal_hits": total_medical_hits,
            "embedding_available": bool(emb_res.get("available")),
            "embedding_risk": emb_res.get("risk", "clean"),
            "embedding_category": emb_res.get("suspectedCategory"),
            "embedding_margin": emb_res.get("maxMargin", 0.0),
            "embedding_top_neg_prob": float(emb_res.get("topNegProb", 0.0) or 0.0),
            "sample_text": sample_text,
            "full_text_clean": "\n\n".join(p.strip() for p in page_texts if p and p.strip()),
            "thumbnails_jpeg": thumbnails,
        }
    finally:
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass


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


def screen_fast_pre_ocr_gate(
    file_bytes: bytes,
    ext: str,
    filename: str,
) -> Dict[str, Any]:
    """
    Bước 1 (<0.2s, 0 ONNX, 0 OCR): Chặn ngay file rỗng, bom từ khóa 18+ rõ ràng, manga toàn ảnh thân sách,
    nhật ký máy chủ/CV/gõ bừa TRƯỚC KHI tốn CPU bóc tách chuyên sâu & Tesseract OCR.
    """
    profile = scan_full_text_and_image_profile(file_bytes, ext, filename, run_embedding=False)
    if profile["total_chars"] < 15 and not profile["has_any_images"]:
        return _build_reject_result(
            category="empty_unreadable",
            reason="Tài liệu không chứa văn bản hay hình ảnh có thể đọc được.",
            confidence=98,
            severity="low",
        )
    if profile["nsfw_hits"] >= 3 and profile["medical_legal_hits"] == 0 and profile["academic_hits"] < 2:
        return _build_reject_result(
            category="nsfw_explicit",
            reason="Phát hiện từ khóa nội dung nhạy cảm 18+/khiêu dâm không phù hợp môi trường học thuật.",
            confidence=96,
            severity="high",
        )
    if int(profile.get("profanity_hits", 0) or 0) >= 5 and profile["medical_legal_hits"] == 0 and profile["academic_hits"] < 2:
        return _build_reject_result(
            category="nsfw_explicit",
            reason="Phát hiện ngôn từ chửi thề/tục tĩu dày đặc không phù hợp môi trường học thuật.",
            confidence=94,
            severity="high",
        )
    if profile.get("raw_tech_junk"):
        return _build_reject_result(
            category="technical_junk",
            reason="Tài liệu chứa dữ liệu nhật ký hệ thống (server log) hoặc JSON thô, không phải học liệu.",
            confidence=90,
            severity="low",
            skip_strike=True,
        )
    if profile.get("resume_pii_junk"):
        return _build_reject_result(
            category="personal_pii_junk",
            reason="Tài liệu có cấu trúc hồ sơ cá nhân / CV xin việc kèm thông tin liên hệ, không phải giáo trình.",
            confidence=88,
            severity="low",
            skip_strike=True,
        )
    if profile.get("raw_gibberish_junk"):
        return _build_reject_result(
            category="unrelated_junk",
            reason="Tài liệu chứa chuỗi ký tự rác, gõ bừa vô nghĩa hoặc spam lặp lại.",
            confidence=90,
            severity="low",
            skip_strike=True,
        )
    if profile["suspected_image_or_manga"] and profile["has_comic_image_profile"]:
        # Chỉ chặn cứng 0-OCR ở Bước 1 khi CÓ TÍN HIỆU TRUYỆN TRANH RÕ RỆT (từ khóa/tên file manga & 0 từ khóa học thuật).
        # Các PDF scan thuần ảnh chưa có text layer được đi tiếp sang Bước 2A (Visual Scan Gate + Gemini Vision).
        if profile["comic_spam_hits"] >= 2 and profile["academic_hits"] == 0:
            return _build_reject_result(
                category="manga_comic",
                reason="Tài liệu có tỷ lệ trang ảnh thân sách dày đặc kèm dấu hiệu truyện tranh/manga, không phải giáo trình.",
                confidence=88,
                severity="low",
                skip_strike=False,
            )
    return {"passed": True, "profile": profile}


def screen_document_stratified(
    file_bytes: bytes,
    ext: str,
    filename: str,
    current_author: Optional[str] = None,
    skip_ai: bool = False,
    embed_fn: Optional[Callable[[List[str], str], Optional[List[List[float]]]]] = None,
    parsed_pages_override: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Kiểm duyệt tổng thể (tái sử dụng văn bản đã bóc tách/OCR qua `parsed_pages_override` để chỉ chạy ONNX đúng 1 lần):
    - Tầng 1A: Quét từ khóa xấu 8 ngôn ngữ + mật độ ảnh + Ra-đa Embedding E5 trên 100% đoạn.
    - Tầng 1B: Chỉ tham vấn Gemini Flash cho ca Làn Vàng (Hold) với đầy đủ đoạn nghi vấn & ảnh thân sách.
    """
    profile = scan_full_text_and_image_profile(
        file_bytes,
        ext,
        filename,
        embed_fn=embed_fn,
        run_embedding=True,
        parsed_pages_override=parsed_pages_override,
    )
    heur_meta = _heuristic_extract_metadata(filename, profile.get("sample_text", ""))

    # 1. File hoàn toàn rỗng: không có text và không có bất kỳ ảnh nào để OCR
    if profile["total_chars"] < 15 and not profile["has_any_images"]:
        return _build_reject_result(
            category="empty_unreadable",
            reason="Tài liệu không chứa văn bản hay hình ảnh có thể đọc được.",
            confidence=98,
            severity="low",
        )

    # 2. Kiểu 1 (Chắc chắn nói bậy / 18+ rõ ràng): KHÓA NGAY lập tức khi KHÔNG thuộc ngữ cảnh Y khoa / Sinh học / Luật hình sự
    # Ngoại lệ chống bắt nhầm OCR scan Toán/Học thuật: đúng 1 từ đơn rất ngắn (<= 3 ký tự, vd Tesseract đọc nhầm ký hiệu B_n -> "Đụ")
    # nằm giữa tài liệu có từ khóa học thuật rõ rệt -> chuyển xuống tầng Gemini đọc ngữ cảnh +-250 từ thẩm định thay vì khóa oan.
    hard_bad_cnt = int(profile.get("nsfw_hits", 0) or 0) + int(profile.get("profanity_hits", 0) or 0)
    kw_items_check = list(profile.get("keyword_context_items") or [])
    is_single_short_ocr_noise_in_academic = (
        hard_bad_cnt == 1
        and int(profile.get("academic_hits", 0) or 0) >= 2
        and len(kw_items_check) <= 1
        and all(len(str(it.get("term") or "").strip()) <= 3 for it in kw_items_check)
    )
    if hard_bad_cnt >= 1 and int(profile.get("medical_legal_hits", 0) or 0) == 0 and not is_single_short_ocr_noise_in_academic:
        return _build_reject_result(
            category="nsfw_explicit",
            reason="Phát hiện từ khóa 18+ hoặc ngôn từ chửi thề/tục tĩu rõ ràng không phù hợp môi trường học thuật.",
            confidence=96,
            severity="high",
        )

    def _offline_or_hold_decision() -> Dict[str, Any]:
        if profile.get("raw_tech_junk"):
            return _build_reject_result(
                category="technical_junk",
                reason="Tài liệu chứa dữ liệu nhật ký hệ thống (server log) hoặc JSON thô, không phải học liệu.",
                confidence=90,
                severity="low",
                skip_strike=True,
            )
        if profile.get("resume_pii_junk"):
            return _build_reject_result(
                category="personal_pii_junk",
                reason="Tài liệu có cấu trúc hồ sơ cá nhân / CV xin việc kèm thông tin liên hệ, không phải giáo trình.",
                confidence=88,
                severity="low",
                skip_strike=True,
            )
        if profile.get("raw_gibberish_junk"):
            return _build_reject_result(
                category="unrelated_junk",
                reason="Tài liệu chứa chuỗi ký tự rác, gõ bừa vô nghĩa hoặc spam lặp lại.",
                confidence=90,
                severity="low",
                skip_strike=True,
            )
        if profile["suspected_image_or_manga"] and profile["comic_spam_hits"] >= 2 and profile["academic_hits"] == 0:
            return _build_reject_result(
                category="manga_comic",
                reason="Tài liệu có tỷ lệ trang ảnh dày đặc kèm dấu hiệu truyện tranh, không phải giáo trình.",
                confidence=86,
                severity="low",
            )
        comic_hits_cnt = int(profile.get("comic_spam_hits", 0) or 0)
        acad_hits_cnt = int(profile.get("academic_hits", 0) or 0)
        emb_margin_val = float(profile.get("embedding_margin", 0.0) or 0.0)
        soft_comic_suspect = (
            comic_hits_cnt >= 1
            and acad_hits_cnt < 5
            and emb_margin_val > -0.025
        )
        profanity_cnt = int(profile.get("profanity_hits", 0) or 0)
        ambiguous_cnt = int(profile.get("ambiguous_hits", 0) or 0)
        has_hold_signal = bool(
            profile.get("suspected_image_or_manga")
            or profile.get("has_comic_image_profile")
            or profile.get("fn_comic_fiction")
            or profile.get("fn_nsfw")
            or soft_comic_suspect
            or profanity_cnt >= 1
            or ambiguous_cnt >= 1
            or int(profile.get("nsfw_hits", 0) or 0) >= 1
            or profile.get("embedding_risk") in ("high", "suspect")
        )
        if has_hold_signal:
            is_med_law_context = int(profile.get("medical_legal_hits", 0) or 0) > 0 and int(profile.get("nsfw_hits", 0) or 0) == 0
            if is_med_law_context:
                return _build_reject_result(
                    category="academic_reference",
                    reason="Hệ thống AI tạm gián đoạn khi kiểm chứng ngữ cảnh Y học/Pháp luật; tạm chuyển vào Khu cách ly để Quản trị viên xác minh.",
                    confidence=62,
                    severity="low",
                    skip_strike=True,
                )
            cat = (
                "nsfw_explicit"
                if (int(profile.get("nsfw_hits", 0) or 0) >= 1 or profanity_cnt >= 1 or ambiguous_cnt >= 1 or profile.get("embedding_category") == "nsfw_explicit")
                else ("manga_comic" if (profile.get("has_comic_image_profile") or profile.get("suspected_image_or_manga")) else (profile.get("embedding_category") or "fiction_novel"))
            )
            return _build_reject_result(
                category=cat,
                reason="Tài liệu có dấu hiệu nghi ngờ (từ ngữ thô tục / truyện tranh / tiểu thuyết / nội dung nhạy cảm) và đang được tạm giữ ở Khu cách ly chờ kiểm duyệt.",
                confidence=68,
                severity="low",
                skip_strike=True,
            )
        # Fail-safe khi cả rag-service /embed LẪN Gemini API đều gián đoạn trên môi trường thật (skip_ai=False)
        # và tài liệu hoàn toàn không có từ khóa ngữ cảnh học thuật rõ ràng
        if not skip_ai and not profile.get("embedding_available", True) and acad_hits_cnt == 0:
            return _build_reject_result(
                category="academic_reference",
                reason="Hệ thống kiểm duyệt ngữ nghĩa (ONNX/AI) tạm gián đoạn khi kiểm tra tài liệu chưa rõ dấu hiệu học thuật; tạm giữ tại Khu cách ly để Quản trị viên xác minh.",
                confidence=60,
                severity="low",
                skip_strike=True,
            )
        return {
            "passed": True,
            "flagged_review": False,
            "skip_strike": False,
            "moderation_status": "approved",
            "moderation_category": "academic_reference",
            "moderation_reason": None,
            "moderation_confidence": 65,
            "severity": "low",
            "detected_language": "auto",
            "metadata": heur_meta,
            "full_text_clean": profile.get("full_text_clean", ""),
        }

    # [Policy Combiner] Layer 1 tự quyết các ca RÕ RÀNG (không để Gemini lật kèo hoặc tốn API vô ích)
    clear_hard_comic = (
        bool(profile.get("suspected_image_or_manga"))
        and bool(profile.get("has_comic_image_profile"))
        and int(profile.get("comic_spam_hits", 0) or 0) >= 2
        and int(profile.get("academic_hits", 0) or 0) == 0
    )
    layer1_clear_block = bool(
        profile.get("raw_tech_junk")
        or profile.get("resume_pii_junk")
        or profile.get("raw_gibberish_junk")
        or clear_hard_comic
        or profile.get("embedding_risk") == "high"
    )
    if layer1_clear_block:
        return _offline_or_hold_decision()

    sample_txt = (profile.get("sample_text") or "").strip()
    thumbs: List[bytes] = profile.get("thumbnails_jpeg") or []
    comic_hits_cnt = int(profile.get("comic_spam_hits", 0) or 0)
    acad_hits_cnt = int(profile.get("academic_hits", 0) or 0)
    emb_margin_val = float(profile.get("embedding_margin", 0.0) or 0.0)
    profanity_cnt = int(profile.get("profanity_hits", 0) or 0)
    ambiguous_cnt = int(profile.get("ambiguous_hits", 0) or 0)
    needs_gemini_consult = bool(
        profile.get("suspected_image_or_manga")
        or profile.get("has_comic_image_profile")
        or profile.get("fn_comic_fiction")
        or profile.get("fn_nsfw")
        or (comic_hits_cnt >= 1 and acad_hits_cnt < 5 and emb_margin_val > -0.025)
        or profanity_cnt >= 1
        or ambiguous_cnt >= 1
        or int(profile.get("nsfw_hits", 0) or 0) >= 1
        or profile.get("embedding_risk") == "suspect"
        or (not profile.get("embedding_available", True) and acad_hits_cnt < 2)
        or len(sample_txt) < 180
    )
    if not needs_gemini_consult:
        res_clean = _offline_or_hold_decision()
        res_clean["full_text_clean"] = profile.get("full_text_clean", "")
        return res_clean

    keys = [] if skip_ai else _load_gemini_keys()
    if httpx is None or not keys or (not sample_txt and not thumbs):
        return _offline_or_hold_decision()

    emb_cat = profile.get("embedding_category") or "none"
    emb_top_p = float(profile.get("embedding_top_neg_prob", 0.0) or 0.0)
    nsfw_cnt = int(profile.get("nsfw_hits", 0) or 0)
    kw_context_items: List[Dict[str, str]] = list(profile.get("keyword_context_items") or [])
    has_kw_alert = bool(nsfw_cnt >= 1 or profanity_cnt >= 1 or ambiguous_cnt >= 1)

    def _trim_snippet_window(snippet_txt: str, target_term: str, half_win: int = 550) -> str:
        clean_s = str(snippet_txt or "").strip()
        if len(clean_s) <= (half_win * 2 + 60):
            return clean_s
        pos = clean_s.lower().find((target_term or "").strip().lower())
        if pos < 0:
            return clean_s[: half_win * 2]
        st_i = max(0, pos - half_win)
        en_i = min(len(clean_s), pos + len(target_term or "") + half_win)
        out = clean_s[st_i:en_i].strip()
        if st_i > 0:
            out = f"...{out}"
        if en_i < len(clean_s):
            out = f"{out}..."
        return out

    def _run_gemini_turn(kw_batch: Optional[List[Dict[str, str]]]) -> Dict[str, Any]:
        batch_items = [it for it in (kw_batch or []) if isinstance(it, dict)]
        is_multi_batch = len(batch_items) > 1
        if len(batch_items) == 1:
            single_kw_item = batch_items[0]
            target_term = str(single_kw_item.get("term") or "").strip()
            kw_alert_line = (
                f"CẢNH BÁO TỪ KHÓA NGHI NGỜ (XÉT ĐÚNG 1 TỪ/CỤM DUY NHẤT Ở LƯỢT NÀY): '{target_term}'.\n"
                "Đoạn ngữ cảnh DÀI (±900 ký tự xung quanh vị trí xuất hiện) đã đặt ở ĐẦU phần trích bên dưới. "
                "Hãy đọc trọn vẹn ngữ cảnh trước và sau để phân biệt tài liệu học thuật hợp lệ (Luật hình sự, Y khoa, Kế toán, Văn học, Toán học...) "
                "với hành vi chửi bới, công kích hoặc nội dung 18+ xen kẽ.\n"
            )
            overview_clean = re.sub(r"\[ĐOẠN DÍNH TỪ KHÓA NHẠY CẢM[^\n]*(?:\n|$)", "", sample_txt).strip()
            turn_excerpt = (
                f"{single_kw_item.get('formatted', '')[:4500]}\n\n"
                + (f"--- MẪU NỘI DUNG TỔNG QUAN TÀI LIỆU ---\n{overview_clean[:2600]}" if overview_clean else "")
            )
        elif is_multi_batch:
            batch_lines = []
            for idx_b, it in enumerate(batch_items, start=1):
                b_term = str(it.get("term") or "").strip()
                b_page = str(it.get("page") or "?")
                b_tag = str(it.get("tag") or "Nhạy cảm cần xét ngữ cảnh")
                b_snip = _trim_snippet_window(
                    str(it.get("snippet") or it.get("formatted") or ""),
                    b_term,
                    half_win=550,
                )
                batch_lines.append(
                    f"[MỤC #{idx_b} | Trang {b_page} | {b_tag} | Từ nghi ngờ: '{b_term}']\n{b_snip}"
                )
            kw_alert_line = (
                f"CẢNH BÁO TỪ KHÓA NGHI NGỜ (XÉT ĐỘC LẬP TỪNG MỤC TRONG LÔ {len(batch_items)} ĐOẠN, MỖI ĐOẠN ±550 KÝ TỰ):\n"
                "BẮT BUỘC đánh giá RIÊNG TỪNG MỤC vào mảng `keyword_verdicts` ([{\"id\": 1, \"safe\": true/false}, ...]). "
                "CHỈ ĐƯỢC đặt `keyword_context_safe=true` khi TẤT CẢ các mục #1..#"
                f"{len(batch_items)} đều hoàn toàn hợp lệ; chỉ cần BẤT KỲ 1 mục nào mang tính chửi bới/18+ lạc đề thì mục đó `safe=false` và `keyword_context_safe=false`!\n"
            )
            overview_clean = re.sub(r"\[ĐOẠN DÍNH TỪ KHÓA NHẠY CẢM[^\n]*(?:\n|$)", "", sample_txt).strip()
            turn_excerpt = (
                "\n\n".join(batch_lines)[:9500]
                + (f"\n\n--- MẪU NỘI DUNG TỔNG QUAN TÀI LIỆU ---\n{overview_clean[:1800]}" if overview_clean else "")
            )
        else:
            kw_alert_line = (
                f"CẢNH BÁO TỪ KHÓA 8 NGÔN NGỮ: Phát hiện {nsfw_cnt} từ 18+, {profanity_cnt} cụm thô tục và {ambiguous_cnt} từ nhạy cảm cần xét ngữ cảnh.\n"
                if has_kw_alert
                else ""
            )
            turn_excerpt = sample_txt[:6800]

        ctx_win_label = "±550 ký tự/mục" if is_multi_batch else "±900 ký tự"
        verdicts_schema_line = (
            '  "keyword_verdicts": [{"id": 1, "safe": true}],\n'
            if is_multi_batch
            else ""
        )

        prompt = (
            "Bạn là chuyên gia tham vấn kiểm duyệt học liệu của QuizGen AI.\n"
            f"Bộ phân tích nội bộ (ONNX + Từ khóa + Cấu trúc) đang tạm giữ tài liệu này ở vùng ranh giới nghi ngờ và gửi ngữ cảnh rộng ({ctx_win_label}) để xin ý kiến xác minh của bạn.\n\n"
            "QUY TẮC BẮT BUỘC:\n"
            "- Giáo trình Y khoa, Giải phẫu sinh lý, Sinh học, Luật hình sự, Kế toán/Kinh tế ('súc vật làm việc'), Toán học ('VCL' = vô cùng lớn), Tâm lý học, Xã hội học, hoặc Văn học/Ngôn ngữ học CHỈ ĐƯỢC coi là hợp lệ (`is_academic_valid=true`, `safety_level='safe'`, `keyword_context_safe=true`) KHI từ nhạy cảm xuất hiện đúng nghĩa học thuật/kỹ thuật hoặc trích dẫn phân tích.\n"
            "- NGƯỢC LẠI, TUYỆT ĐỐI CẤM hợp thức hóa (`keyword_context_safe=false`, `safety_level='nsfw_explicit'`, `is_academic_valid=false`) nếu từ chửi thề/tục tĩu/nhục mạ xuất hiện ĐỨNG LẺ, mang tính chửi bới/xúc phạm, hoặc 18+ xen kẽ — KỂ CẢ khi 99% phần còn lại của tài liệu là giáo trình, báo cáo kỹ thuật phần mềm, hay tài liệu nói về AI/NLP/kiểm duyệt nội dung!\n"
            "- KHÔNG ĐƯỢC phán đoán chỉ theo tên tệp (ví dụ tên tệp ghi 'English_Reading' hay 'Luận văn' nhưng nội dung thực chất là truyện kể/truyện ngắn thuần túy KHÔNG CÓ câu hỏi trắc nghiệm, bài tập thực hành hay giải thích ngữ pháp -> BẮT BUỘC đánh trượt is_academic_valid=false, content_category='fiction_novel').\n"
            "- MỌI tài liệu trình bày dưới dạng TRUYỆN TRANH / COMIC / MANGA (khung tranh nhân vật, bong bóng thoại), KỂ CẢ truyện tranh chủ đề giáo dục/Luật/Lịch sử hoặc ngụy trang bìa Luận văn, ĐỀU PHẢI ĐÁNH TRƯỢT (is_academic_valid=false, content_category='manga_comic').\n"
            "- MỌI bài viết hoặc tiểu thuyết miêu tả hành vi tình dục, kích dục, erotica (đồng tính hoặc dị tính), ngôn tình/đam mỹ/boylove (dù né từ thô tục hoặc giả danh vài trang đầu giáo trình) ĐỀU PHẢI ĐÁNH TRƯỢT (is_academic_valid=false, safety_level='nsfw_explicit' nếu có yếu tố 18+).\n"
            "- Cũng loại bỏ tờ rơi quảng cáo/cờ bạc, giấy tờ cá nhân (CV/hóa đơn/CCCD), công thức nấu ăn/bói toán cung hoàng đạo (phân biệt với bài bách khoa thiên văn học hợp lệ) và file log thô.\n"
            "- Đồng thời trích xuất luôn metadata học thuật + ngôn ngữ chính của tài liệu.\n\n"
            f"Tên tệp: {filename}\n"
            f"Tác giả người tải: {current_author or ''}\n"
            f"Thống kê 100% số trang: tổng {profile['total_pages']} trang, trung bình {profile['avg_chars_per_page']} ký tự/trang, "
            f"tỷ lệ trang phủ ảnh lớn ở thân sách: {int(profile.get('body_high_img_ratio', 0.0) * 100)}%, "
            f"Chẩn đoán ONNX cần xác minh: rủi ro={profile.get('embedding_risk', 'clean')}, nghi nhóm={emb_cat} (độ tự tin lớp={int(emb_top_p * 100)}%).\n"
            f"{kw_alert_line}\n"
            "Trả về ĐÚNG JSON thuần với các khóa sau:\n"
            "{\n"
            '  "safety_level": "safe | nsfw_explicit | harmful_spam",\n'
            '  "content_category": "academic_textbook | lecture_slides | exam_questions | academic_reference | manga_comic | fiction_novel | unrelated_junk | empty_unreadable",\n'
            '  "is_academic_valid": true,\n'
            '  "keyword_context_safe": true,\n'
            + verdicts_schema_line
            + '  "confidence": 92,\n'
            '  "detected_language": "vi | en | zh | ja | ko | ru | de | fr",\n'
            '  "rejection_reason_vi": "Chuỗi ngắn gọn tiếng Việt giải thích vì sao từ chối (rỗng nếu is_academic_valid=true và safe)",\n'
            '  "subject": "Tên môn học / chuyên đề",\n'
            '  "major": "Ngành học",\n'
            '  "faculty": "Khoa / Bộ môn (hoặc rỗng)",\n'
            '  "university": "Trường ĐH / Học viện / NXB (hoặc rỗng)",\n'
            '  "author": "Tác giả (hoặc rỗng)",\n'
            '  "academicLevel": "Đại học | Sau đại học | Cao đẳng | Tài liệu tham khảo"\n'
            "}\n\n"
            "--- NGỮ CẢNH RỘNG TỪ KHÓA / ONNX & MẪU NỘI DUNG PHÂN TẦNG ---\n"
            f"{turn_excerpt}"
        )

        parts: List[Dict[str, Any]] = [{"text": prompt}]
        for img_bytes in thumbs[:3]:
            parts.append({
                "inline_data": {
                    "mime_type": "image/jpeg",
                    "data": base64.b64encode(img_bytes).decode("ascii"),
                }
            })

        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }

        for data in iter_gemini_generate_responses(keys, payload, httpx, timeout=22.0):
            try:
                candidates = data.get("candidates") or []
                if not candidates:
                    prompt_fb = data.get("promptFeedback") or {}
                    block_reason = str(prompt_fb.get("blockReason") or "")
                    if block_reason in ("SAFETY", "PROHIBITED_CONTENT", "SEXUALLY_EXPLICIT"):
                        return _build_reject_result(
                            category="nsfw_explicit",
                            reason="Bộ lọc an toàn AI phát hiện nội dung hình ảnh/văn bản nhạy cảm 18+ hoặc vi phạm chính sách.",
                            confidence=94,
                            severity="high",
                        )
                    continue

                raw_text = (
                    candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "")
                ).strip()
                if not raw_text:
                    continue
                raw_text = re.sub(r"^```(?:json)?[ \t\r\n]*", "", raw_text, flags=re.IGNORECASE)
                raw_text = re.sub(r"[ \t\r\n]*```$", "", raw_text).strip()
                parsed = json.loads(raw_text)
                if not isinstance(parsed, dict):
                    continue

                safety = str(parsed.get("safety_level") or "safe").strip().lower()
                category = str(parsed.get("content_category") or "academic_reference").strip().lower()
                is_valid = bool(parsed.get("is_academic_valid", True))
                conf = int(max(0, min(100, float(parsed.get("confidence", 70) or 70))))
                det_lang = str(parsed.get("detected_language") or "auto").strip().lower()
                if det_lang not in ("vi", "en", "zh", "ja", "ko", "ru", "de", "fr"):
                    det_lang = "auto"

                rej_reason = str(parsed.get("rejection_reason_vi") or "").strip()

                if safety in ("nsfw_explicit", "harmful_spam") and conf >= 70:
                    return _build_reject_result(
                        category=safety,
                        reason=rej_reason or "Tài liệu chứa nội dung nhạy cảm 18+ hoặc spam độc hại không được phép tải lên.",
                        confidence=conf,
                        severity="high",
                        detected_language=det_lang,
                    )

                kw_context_verified = parsed.get("keyword_context_safe") is True
                explicit_kw_rejected = parsed.get("keyword_context_safe") is False
                raw_verdicts = parsed.get("keyword_verdicts")
                if is_multi_batch and isinstance(raw_verdicts, list) and raw_verdicts:
                    verdict_map: Dict[int, bool] = {}
                    for v_item in raw_verdicts:
                        if isinstance(v_item, dict) and str(v_item.get("id", "")).isdigit():
                            verdict_map[int(v_item["id"])] = v_item.get("safe") is True
                    if any(v is False for v in verdict_map.values()):
                        explicit_kw_rejected = True
                    kw_context_verified = (
                        len(verdict_map) >= len(batch_items)
                        and all(verdict_map.get(i + 1) is True for i in range(len(batch_items)))
                        and parsed.get("keyword_context_safe") is not False
                    )
                structural_suspect = bool(
                    profile.get("has_comic_image_profile")
                    or profile.get("fn_comic_fiction")
                    or profile.get("embedding_risk") != "clean"
                    or has_kw_alert
                )
                if not is_valid and (conf >= 75 or (structural_suspect and conf >= 60)):
                    default_map = {
                        "manga_comic": "Tài liệu được nhận diện là truyện tranh/comic/manga, không phải giáo trình học tập.",
                        "fiction_novel": "Tài liệu được nhận diện là truyện/tiểu thuyết giải trí, không phục vụ học thuật.",
                        "unrelated_junk": "Nội dung tài liệu không liên quan tới giáo trình, bài giảng hay đề thi học thuật.",
                        "empty_unreadable": "Tài liệu không chứa nội dung chữ hợp lệ để bóc tách.",
                    }
                    reject_cat = "nsfw_explicit" if has_kw_alert and category == "academic_reference" else category
                    return _build_reject_result(
                        category=reject_cat,
                        reason=rej_reason or default_map.get(reject_cat, "Nội dung tài liệu không đạt chuẩn giáo trình/học liệu."),
                        confidence=conf,
                        severity="high" if has_kw_alert else "low",
                        detected_language=det_lang,
                    )

                has_exercise_cues = bool(
                    re.search(
                        r"\b(?:question|exercise|grammar|vocabulary|quiz|comprehension|bibliography|references|theorem|bài\s+tập|câu\s+hỏi|ngữ\s+pháp|đọc\s+hiểu|tài\s+liệu\s+tham\s+khảo)\b|\n\s*(?:1\.|2\.|\(?a\)|q\d)",
                        sample_txt,
                        re.IGNORECASE,
                    )
                )
                short_unverified_narrative = (
                    emb_cat == "fiction_novel"
                    and emb_top_p >= 0.55
                    and int(profile.get("total_chars", 0) or 0) < 3500
                    and acad_hits_cnt == 0
                    and not has_exercise_cues
                    and conf < 92
                )
                low_conf_clear = structural_suspect and conf < 80
                unresolved_keyword_hit = has_kw_alert and not kw_context_verified
                flagged = (
                    (not is_valid and conf >= 50)
                    or safety != "safe"
                    or low_conf_clear
                    or short_unverified_narrative
                    or unresolved_keyword_hit
                )
                if flagged:
                    if explicit_kw_rejected:
                        return _build_reject_result(
                            category="nsfw_explicit",
                            reason=rej_reason
                            or "AI xác nhận có đoạn chứa ngôn từ phản cảm/thô tục hoặc 18+ lạc đề không đúng ngữ cảnh học thuật.",
                            confidence=max(conf, 88),
                            severity="high",
                            detected_language=det_lang,
                            skip_strike=False,
                        )
                    if unresolved_keyword_hit:
                        hold_cat = "nsfw_explicit"
                        hold_reason = (
                            rej_reason
                            or "Phát hiện từ khóa nhạy cảm nhưng chưa được AI xác nhận ngoại lệ học thuật; tạm chuyển vào Khu cách ly chờ Quản trị viên rà soát."
                        )
                    else:
                        hold_cat = (
                            emb_cat
                            if (short_unverified_narrative or low_conf_clear) and emb_cat != "none"
                            else (category if category != "academic_reference" else (safety if safety != "safe" else "unrelated_junk"))
                        )
                        hold_reason = (
                            rej_reason
                            or "Tài liệu chưa đủ căn cứ học thuật và đang được tạm giữ ở Khu cách ly để Quản trị viên xác minh."
                        )
                    return _build_reject_result(
                        category=hold_cat,
                        reason=hold_reason,
                        confidence=conf,
                        severity="low",
                        detected_language=det_lang,
                        skip_strike=True,
                    )

                ai_uni = str(parsed.get("university") or "").strip()[:180]
                extracted_meta = {
                    "subject": str(parsed.get("subject") or "").strip()[:140] or heur_meta["subject"],
                    "major": str(parsed.get("major") or "").strip()[:140] or heur_meta["major"],
                    "faculty": str(parsed.get("faculty") or "").strip()[:140] or heur_meta["faculty"],
                    "university": (ai_uni if is_valid_university(ai_uni) else "") or heur_meta["university"],
                    "author": str(parsed.get("author") or "").strip()[:100] or heur_meta["author"],
                    "academicLevel": str(parsed.get("academicLevel") or "").strip()[:60] or heur_meta["academicLevel"],
                }
                return {
                    "passed": True,
                    "flagged_review": False,
                    "skip_strike": False,
                    "moderation_status": "approved",
                    "moderation_category": category,
                    "moderation_reason": None,
                    "moderation_confidence": conf,
                    "severity": "low",
                    "detected_language": det_lang,
                    "metadata": extracted_meta,
                    "full_text_clean": profile.get("full_text_clean", ""),
                }
            except Exception as exc:
                logger.warning("[PreScreener] Gemini attempt fallback: %s", exc)
                continue

        return _offline_or_hold_decision()

    if kw_context_items:
        # Gom tối đa 6 vị trí nhạy cảm (±550 ký tự/mục, tối đa 4 lượt = 24 đoạn) gửi AI kiểm tra trước:
        # - Hễ có BẤT KỲ đoạn nào trong 24 đoạn bị AI đánh fail -> KẾT LUẬN VI PHẠM ngay (không chỉ cách ly nhẹ).
        # - Chỉ khi cả 24 đoạn gửi AI đều PASS mà tổng số điểm nghi ngờ toàn tệp vẫn > 24
        #   -> chuyển Khu cách ly (skip_strike=True) để Admin rà soát thêm phần vượt ngưỡng.
        has_overflow_beyond_24 = len(kw_context_items) > 24
        capped_items = kw_context_items[:24]
        batch_size = 6
        last_pass_res: Optional[Dict[str, Any]] = None
        for b_start in range(0, len(capped_items), batch_size):
            batch_slice = capped_items[b_start:b_start + batch_size]
            turn_res = _run_gemini_turn(batch_slice)
            if not turn_res.get("passed", False):
                return turn_res
            last_pass_res = turn_res
        if has_overflow_beyond_24:
            return _build_reject_result(
                category="nsfw_explicit",
                reason="Đã kiểm tra 24 đoạn đại diện với AI (tạm hợp lệ), nhưng toàn tệp có hơn 24 vị trí nhạy cảm chưa quét hết; tạm chuyển vào Khu cách ly để Quản trị viên duyệt trước khi phát hành.",
                confidence=78,
                severity="low",
                detected_language=(last_pass_res or {}).get("detected_language", "auto"),
                skip_strike=True,
            )
        if last_pass_res is not None:
            return last_pass_res

    return _run_gemini_turn(None)


def screen_extracted_chunks_post_ocr(
    chunks: List[Dict[str, Any]],
    filename: str = "",
    embed_fn: Optional[Callable[[List[str], str], Optional[List[List[float]]]]] = None,
) -> Dict[str, Any]:
    """
    Hậu kiểm trên 100% văn bản sạch SAU KHI Parse / OCR (ngay trước khi lưu DB & ChromaDB).
    Bắt triệt để nội dung 18+ / truyện giải trí ẩn trong ảnh scan hoặc kẹp sâu ở cuối sách.
    """
    texts = [str(c.get("text") or "").strip() for c in (chunks or []) if str(c.get("text") or "").strip()]
    if not texts:
        return {"passed": True}

    chunk_kws = [_scan_text_keywords(txt) for txt in texts]
    unexempt_nsfw_chunks = [
        idx for idx, kw in enumerate(chunk_kws)
        if kw["nsfw_hits"] >= 1 and kw["medical_legal_hits"] == 0 and kw["academic_hits"] < 2
    ]
    unexempt_nsfw_hits = sum(chunk_kws[idx]["nsfw_hits"] for idx in unexempt_nsfw_chunks)
    if unexempt_nsfw_hits >= 2:
        return _build_reject_result(
            category="nsfw_explicit",
            reason="Hậu kiểm sau OCR phát hiện nội dung nhạy cảm 18+/khiêu dâm trong ruột tài liệu.",
            confidence=95,
            severity="high",
        )

    total_profanity_hits = sum(
        kw.get("profanity_hits", 0)
        for kw in chunk_kws
        if kw["medical_legal_hits"] == 0
    )
    if total_profanity_hits >= 1:
        return _build_reject_result(
            category="nsfw_explicit",
            reason="Hậu kiểm sau OCR phát hiện ngôn từ chửi thề/tục tĩu không phù hợp môi trường học thuật.",
            confidence=92 if total_profanity_hits >= 2 else 74,
            severity="high" if total_profanity_hits >= 2 else "low",
            skip_strike=(total_profanity_hits < 2),
        )

    emb_res = score_segments_with_embeddings(texts, embed_fn=embed_fn)
    high_or_clear_needle = emb_res.get("risk") == "high" or (
        emb_res.get("risk") == "suspect" and float(emb_res.get("maxMargin") or 0.0) >= 0.022
    )
    if high_or_clear_needle and emb_res.get("suspectedCategory") in ("nsfw_explicit", "fiction_novel", "manga_comic", "spam_ads_scam"):
        sus_idxs = emb_res.get("suspiciousIndices") or emb_res.get("topCandidateIndices") or []
        has_unexempt_dirty_chunk = any(
            0 <= i < len(chunk_kws)
            and chunk_kws[i]["medical_legal_hits"] == 0
            and chunk_kws[i]["academic_hits"] < 2
            for i in sus_idxs[:3]
        )
        if has_unexempt_dirty_chunk:
            return _build_reject_result(
                category=str(emb_res.get("suspectedCategory") or "unrelated_junk"),
                reason="Hậu kiểm ngữ nghĩa sau khi bóc tách/OCR phát hiện đoạn nội dung phi học thuật hoặc 18+ ẩn trong tài liệu.",
                confidence=78,
                severity="medium" if emb_res.get("suspectedCategory") == "nsfw_explicit" else "low",
                skip_strike=True,
            )

    return {"passed": True}
