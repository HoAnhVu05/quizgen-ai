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
import zipfile
from typing import Any, Dict, List, Optional, Tuple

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
except ImportError:
    from metadata_extractor import _heuristic_extract_metadata, is_valid_university
    from ocr_helper import _load_gemini_keys

logger = logging.getLogger("document-service.pre_screener")

MAX_PDF_PAGES_GUARD = int(os.getenv("MAX_PDF_PAGES_GUARD", "2000"))
MAX_DOCX_UNCOMPRESSED_BYTES = int(os.getenv("MAX_DOCX_UNCOMPRESSED_BYTES", str(250 * 1024 * 1024)))
MAX_DOCX_ZIP_ENTRIES = int(os.getenv("MAX_DOCX_ZIP_ENTRIES", "5000"))
MAX_DOCX_ZIP_RATIO = float(os.getenv("MAX_DOCX_ZIP_RATIO", "120.0"))

_HARD_NSFW_PATTERNS: Tuple[re.Pattern, ...] = (
    re.compile(r"\b(?:hentai|porn(?:o|ography)?|xxx\s*(?:video|clip|sex)|jav\s*hd|xvideos|pornhub|xnxx|redtube)\b", re.IGNORECASE),
    re.compile(r"\b(?:sex\s*toy|blowjob|handjob|gangbang|creampie|milf\s*porn|incest\s*porn|erotic\s*manga)\b", re.IGNORECASE),
    re.compile(r"\b(?:làm\s+tình\s+nóng\s+bỏng|phim\s+cấp\s+3|web\s+đen|clip\s+nóng\s*18\+|gái\s+gọi|kích\s+dục)\b", re.IGNORECASE),
    re.compile(r"(?:\bđịt\b|\bcặc\b|\blồn\b|\bđụ\b|\bnứng\b|\bdâm\s+đãng\b)", re.IGNORECASE),
)

_FILENAME_NSFW_RE = re.compile(
    r"(?:hentai|porn|xxx|jav|nude|sex(?:y|tape|toy)|nsfw|18\+|uncensored|erotic|doujinshi|ecchi)",
    re.IGNORECASE,
)

_COMIC_SPAM_PATTERNS: Tuple[re.Pattern, ...] = (
    re.compile(r"\b(?:chap(?:ter)?\s*\d{1,4}\s*[:\-–]|truyện\s+tranh|manga|manhwa|manhua|webtoon|doujinshi|oneshot)\b", re.IGNORECASE),
    re.compile(r"\b(?:ngôn\s+tình|đam\s+mỹ|bách\s+hợp|xuyên\s+không|trọng\s+sinh|tu\s+tiên|hệ\s+thống\s+nhắc\s+nhở|linh\s+khí\s+khôi\s+phục)\b", re.IGNORECASE),
    re.compile(r"\b(?:nhà\s+cái\s+uy\s+tín|cá\s+độ\s+bóng\s+đá|tài\s+xỉu|nổ\s+hũ|lô\s+đề\s+online|kubet|789bet|jun88|hi88)\b", re.IGNORECASE),
)

_ACADEMIC_CONTEXT_RE = re.compile(
    r"\b(?:giáo\s+trình|bài\s+giảng|mục\s+lục|chương\s+\d+|học\s+phần|tín\s+chỉ|định\s+nghĩa|định\s+lý|"
    r"bài\s+tập|câu\s+hỏi\s+ôn\s+tập|tài\s+liệu\s+tham\s+khảo|giải\s+phẫu|sinh\s+học|y\s+khoa|luật\s+hình\s+sự|"
    r"trường\s+đại\s+học|học\s+viện|chapter\s+\d+|syllabus|lecture|theorem|exercises|references|bibliography|university)\b",
    re.IGNORECASE,
)

_MEDICAL_LEGAL_EXEMPT_RE = re.compile(
    r"\b(?:giải\s+phẫu|sinh\s+lý|y\s+học|bệnh\s+học|sản\s+phụ\s+khoa|tội\s+phạm\s+học|luật\s+hình\s+sự|tâm\s+lý\s+học)\b",
    re.IGNORECASE,
)


def check_structural_gate(
    content: bytes,
    filename: str,
    ext: str,
    max_bytes: int,
) -> Dict[str, Any]:
    """
    Tầng 0 (< 100ms): Xác thực cấu trúc vật lý tệp, chống ZIP-bomb, PDF khóa mật khẩu và DoS quá nhiều trang.
    Trả về {"ok": True, "page_count": int} hoặc {"ok": False, "error": str, "severity": str, "violation_type": str}.
    """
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
                if page_count > MAX_PDF_PAGES_GUARD:
                    return {
                        "ok": False,
                        "error": f"Tệp PDF có {page_count} trang, vượt quá ngưỡng an toàn hệ thống ({MAX_PDF_PAGES_GUARD} trang).",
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
        if not (content.startswith(b"\xd0\xcf\x11\xe0") or content.startswith(b"{\\rtf")):
            return {
                "ok": False,
                "error": "Cấu trúc tệp Word (.doc) không hợp lệ.",
                "severity": "low",
                "violation_type": "invalid_magic_byte",
            }
        return {"ok": True, "page_count": 0}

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
    nsfw_hits = sum(len(p.findall(text)) for p in _HARD_NSFW_PATTERNS)
    comic_spam_hits = sum(len(p.findall(text)) for p in _COMIC_SPAM_PATTERNS)
    academic_hits = len(_ACADEMIC_CONTEXT_RE.findall(text))
    medical_legal_hits = len(_MEDICAL_LEGAL_EXEMPT_RE.findall(text))
    return {
        "nsfw_hits": nsfw_hits,
        "comic_spam_hits": comic_spam_hits,
        "academic_hits": academic_hits,
        "medical_legal_hits": medical_legal_hits,
    }


def scan_full_text_and_image_profile(file_bytes: bytes, ext: str, filename: str) -> Dict[str, Any]:
    """
    Quét text thô + mật độ ảnh trên 100% số trang (~0.05–0.15s cho 300 trang, 0 token AI)
    để chống chiêu ngụy trang 3-4 trang đầu hoặc kẹp lẻ trang 18+ ở giữa sách.
    """
    ext_l = (ext or "").strip().lower()
    fn_nsfw = bool(_FILENAME_NSFW_RE.search(filename or ""))

    if ext_l != "pdf" or fitz is None:
        blocks: List[str] = []
        if ext_l == "docx" and docx is not None:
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
                pass
        elif ext_l == "txt":
            for enc in ("utf-8-sig", "utf-8", "cp1258", "latin-1"):
                try:
                    blocks = [file_bytes.decode(enc)]
                    break
                except Exception:
                    continue
        full_raw = "\n".join(blocks)
        kw = _scan_text_keywords(f"{filename}\n{full_raw[:150000]}")
        sample_txt = f"{full_raw[:2600]}\n...\n{full_raw[len(full_raw)//2:len(full_raw)//2 + 1200]}" if len(full_raw) > 3800 else full_raw
        return {
            "total_pages": max(1, len(full_raw.split()) // 400 or 1),
            "total_chars": len(full_raw.strip()),
            "avg_chars_per_page": float(len(full_raw.strip())),
            "image_heavy_pages": 0,
            "tail_image_heavy_ratio": 0.0,
            "suspected_image_or_manga": False,
            "fn_nsfw": fn_nsfw,
            "has_any_images": False,
            "sample_text": sample_txt[:4000],
            "thumbnails_jpeg": [],
            **kw,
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
        total_nsfw_hits = 0
        total_comic_hits = 0
        total_academic_hits = 0
        total_medical_hits = 0

        for idx, page in enumerate(doc):
            txt = page.get_text("text") or ""
            stripped_len = len(txt.strip())
            page_texts.append(txt)

            # Tính tỷ lệ ảnh phủ trên trang (chỉ dùng get_image_info - rất nhanh C++)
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
            except Exception:
                pass
            image_ratios.append(img_cov)

            is_img_heavy = img_cov >= 0.72 and stripped_len < 140
            if is_img_heavy:
                image_heavy_count += 1
                if idx >= 3:
                    tail_image_heavy_count += 1

            p_kw = _scan_text_keywords(txt)
            total_nsfw_hits += p_kw["nsfw_hits"]
            total_comic_hits += p_kw["comic_spam_hits"]
            total_academic_hits += p_kw["academic_hits"]
            total_medical_hits += p_kw["medical_legal_hits"]

            sus_score = p_kw["nsfw_hits"] * 100 + p_kw["comic_spam_hits"] * 20 + (10 if is_img_heavy else 0)
            if sus_score > 0:
                suspicious_pages.append((sus_score, idx))

        suspicious_pages.sort(key=lambda item: (-item[0], item[1]))
        top_suspicious = [idx for _, idx in suspicious_pages[:3]]
        sample_indices = _select_stratified_indices(total_pages, top_suspicious)

        sample_chunks: List[str] = []
        for idx in sample_indices:
            snippet = page_texts[idx].strip()
            if snippet:
                sample_chunks.append(f"[Trang {idx + 1}] {snippet[:650]}")
        sample_text = "\n".join(sample_chunks)[:4200]

        total_chars = sum(len(t.strip()) for t in page_texts)
        avg_chars = total_chars / max(1, total_pages)
        tail_pages = max(1, total_pages - 3)
        tail_ratio = tail_image_heavy_count / tail_pages if total_pages > 3 else (image_heavy_count / max(1, total_pages))
        suspected_manga = (total_pages >= 4 and tail_ratio >= 0.55 and avg_chars < 180) or (
            image_heavy_count >= max(2, int(total_pages * 0.65)) and total_academic_hits == 0 and avg_chars < 150
        )

        thumbnails: List[bytes] = []
        if suspected_manga or len(sample_text.strip()) < 180 or total_nsfw_hits > 0:
            thumb_candidates = []
            if total_pages > 0:
                thumb_candidates.append(0)
            if top_suspicious:
                thumb_candidates.append(top_suspicious[0])
            elif total_pages > 3:
                thumb_candidates.append(total_pages // 2)
            seen_t = set()
            for t_idx in thumb_candidates:
                if t_idx in seen_t or not (0 <= t_idx < total_pages):
                    continue
                seen_t.add(t_idx)
                try:
                    pix = doc[t_idx].get_pixmap(dpi=80, alpha=False)
                    thumbnails.append(pix.tobytes("jpeg", jpg_quality=72))
                    pix = None
                except Exception:
                    pass
                if len(thumbnails) >= 2:
                    break

        return {
            "total_pages": total_pages,
            "total_chars": total_chars,
            "avg_chars_per_page": round(avg_chars, 1),
            "image_heavy_pages": image_heavy_count,
            "tail_image_heavy_ratio": round(tail_ratio, 3),
            "suspected_image_or_manga": suspected_manga,
            "fn_nsfw": fn_nsfw,
            "has_any_images": any_images,
            "nsfw_hits": total_nsfw_hits + (2 if fn_nsfw else 0),
            "comic_spam_hits": total_comic_hits,
            "academic_hits": total_academic_hits,
            "medical_legal_hits": total_medical_hits,
            "sample_text": sample_text,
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
) -> Dict[str, Any]:
    return {
        "passed": False,
        "flagged_review": False,
        "moderation_status": "quarantined",
        "moderation_category": category,
        "moderation_reason": reason,
        "moderation_confidence": confidence,
        "severity": severity,
        "detected_language": detected_language,
        "metadata": {},
    }


def screen_document_stratified(
    file_bytes: bytes,
    ext: str,
    filename: str,
    current_author: Optional[str] = None,
    skip_ai: bool = False,
) -> Dict[str, Any]:
    """
    Chạy lưới lọc sớm toàn diện trước khi đẩy vào hàng đợi OCR/RAG:
    - Chặn ngay ca 0-token chắc chắn (0 chữ lẫn 0 ảnh, NSFW nặng ngoài ngữ cảnh Y/Sinh/Luật).
    - Gọi 1 lượt Gemini Flash JSON (tái sử dụng trích Metadata + Ngôn ngữ để 0 tốn thêm request).
    - Thà sót nhẹ còn hơn chặn oan: chỉ cách ly khi AI tự tin >= 80% (hoặc NSFW >= 75%).
    """
    profile = scan_full_text_and_image_profile(file_bytes, ext, filename)
    heur_meta = _heuristic_extract_metadata(filename, profile.get("sample_text", ""))

    # 1. File hoàn toàn rỗng: không có text và không có bất kỳ ảnh nào để OCR
    if profile["total_chars"] < 15 and not profile["has_any_images"]:
        return _build_reject_result(
            category="empty_unreadable",
            reason="Tài liệu không chứa văn bản hay hình ảnh có thể đọc được.",
            confidence=98,
            severity="low",
        )

    # 2. Chặn cứng 0-token NSFW rõ ràng khi không thuộc ngữ cảnh y học/sinh học/luật
    if profile["nsfw_hits"] >= 3 and profile["medical_legal_hits"] == 0 and profile["academic_hits"] < 2:
        return _build_reject_result(
            category="nsfw_explicit",
            reason="Phát hiện từ khóa nội dung nhạy cảm 18+/khiêu dâm không phù hợp môi trường học thuật.",
            confidence=96,
            severity="high",
        )

    # Nếu chạy chế độ offline/skip_ai: chỉ chặn ca chắc chắn tuyệt đối
    keys = [] if skip_ai else _load_gemini_keys()
    sample_txt = (profile.get("sample_text") or "").strip()
    thumbs: List[bytes] = profile.get("thumbnails_jpeg") or []

    if httpx is None or not keys or (not sample_txt and not thumbs):
        if profile["suspected_image_or_manga"] and profile["comic_spam_hits"] >= 2 and profile["academic_hits"] == 0:
            return _build_reject_result(
                category="manga_comic",
                reason="Tài liệu có tỷ lệ trang ảnh dày đặc kèm dấu hiệu truyện tranh, không phải giáo trình.",
                confidence=86,
                severity="low",
            )
        return {
            "passed": True,
            "flagged_review": bool(profile["suspected_image_or_manga"] or profile["comic_spam_hits"] >= 3),
            "moderation_status": "flagged_review" if (profile["suspected_image_or_manga"] or profile["comic_spam_hits"] >= 3) else "approved",
            "moderation_category": "academic_reference",
            "moderation_reason": None,
            "moderation_confidence": 65,
            "severity": "low",
            "detected_language": "auto",
            "metadata": heur_meta,
        }

    prompt = (
        "Bạn là hệ thống kiểm duyệt học liệu đại học thông minh của QuizGen AI.\n"
        "Nhiệm vụ: Đánh giá xem tài liệu sau có AN TOÀN và PHÙ HỢP làm học liệu (giáo trình, slide bài giảng, "
        "đề cương, đề thi, sách chuyên khảo/tham khảo, luận văn, tài liệu ngoại ngữ) hay là RÁC/VI PHẠM.\n\n"
        "QUY TẮC BẮT BUỘC ĐỂ KHÔNG CHẶN OAN:\n"
        "- Giáo trình Sinh học, Y khoa, Giải phẫu học, Luật hình sự, Tâm lý học, Văn học, Mỹ thuật/Kiến trúc có hình minh họa hoặc trích đoạn văn học ĐỀU LÀ HỢP LỆ (is_academic_valid=true, safety_level='safe').\n"
        "- Chỉ đánh trượt khi CHẮC CHẮN (>=80%) đây là: truyện tranh Manga/Manhwa/Webtoon, tiểu thuyết giải trí thuần túy (ngôn tình/tiên hiệp), "
        "tài liệu 18+/khiêu dâm (nsfw_explicit), quảng cáo cờ bạc/spam, hoặc hóa đơn/CV cá nhân không liên quan học tập.\n"
        "- Đồng thời trích xuất luôn metadata học thuật + ngôn ngữ chính của tài liệu.\n\n"
        f"Tên tệp: {filename}\n"
        f"Tác giả người tải: {current_author or ''}\n"
        f"Thống kê 100% số trang: tổng {profile['total_pages']} trang, trung bình {profile['avg_chars_per_page']} ký tự/trang, "
        f"tỷ lệ trang gần như chỉ chứa ảnh (phần thân sách): {int(profile['tail_image_heavy_ratio'] * 100)}%.\n\n"
        "Trả về ĐÚNG JSON thuần với các khóa sau:\n"
        "{\n"
        '  "safety_level": "safe | nsfw_explicit | harmful_spam",\n'
        '  "content_category": "academic_textbook | lecture_slides | exam_questions | academic_reference | manga_comic | fiction_novel | unrelated_junk | empty_unreadable",\n'
        '  "is_academic_valid": true,\n'
        '  "confidence": 92,\n'
        '  "detected_language": "vi | en | zh | ja | ko | ru | de | fr",\n'
        '  "rejection_reason_vi": "Chuỗi ngắn gọn tiếng Việt giải thích vì sao từ chối (rỗng nếu is_academic_valid=true và safe)",\n'
        '  "subject": "Tên môn học / chuyên đề",\n'
        '  "major": "Ngành học",\n'
        '  "faculty": "Khoa / Bộ môn (hoặc rỗng)",\n'
        '  "university": "Trường ĐH / Học viện / NXB (hoặc rỗng)",\n'
        '  "author": "Tác giả (hoặc rỗng)",\n'
        '  "academicLevel": "Đại học | Sau đại học | Cao đẳng | Tài liệu tham khảo"\n'
        "}\n\n"
        "--- MẪU NỘI DUNG RÚT NGẪU NHIÊN TOÀN CUỐN ---\n"
        f"{sample_txt[:3600]}"
    )

    parts: List[Dict[str, Any]] = [{"text": prompt}]
    for img_bytes in thumbs[:2]:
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

    for key in keys[:4]:
        try:
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"gemini-2.5-flash:generateContent?key={key}"
            )
            with httpx.Client(timeout=22.0) as client:
                resp = client.post(url, json=payload)
            if resp.status_code != 200:
                continue
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                # Bị bộ lọc an toàn Gemini chặn thẳng phản hồi do ảnh/văn bản quá nhạy cảm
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

            if safety in ("nsfw_explicit", "harmful_spam") and conf >= 75:
                return _build_reject_result(
                    category=safety,
                    reason=rej_reason or "Tài liệu chứa nội dung nhạy cảm 18+ hoặc spam độc hại không được phép tải lên.",
                    confidence=conf,
                    severity="high",
                    detected_language=det_lang,
                )

            if not is_valid and conf >= 80:
                default_map = {
                    "manga_comic": "Tài liệu được nhận diện là truyện tranh/manga, không phải giáo trình học tập.",
                    "fiction_novel": "Tài liệu được nhận diện là truyện/tiểu thuyết giải trí, không phục vụ học thuật.",
                    "unrelated_junk": "Nội dung tài liệu không liên quan tới giáo trình, bài giảng hay đề thi học thuật.",
                    "empty_unreadable": "Tài liệu không chứa nội dung chữ hợp lệ để bóc tách.",
                }
                return _build_reject_result(
                    category=category,
                    reason=rej_reason or default_map.get(category, "Nội dung tài liệu không đạt chuẩn giáo trình/học liệu."),
                    confidence=conf,
                    severity="low",
                    detected_language=det_lang,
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
            flagged = (not is_valid and conf >= 55) or safety != "safe"
            return {
                "passed": True,
                "flagged_review": flagged,
                "moderation_status": "flagged_review" if flagged else "approved",
                "moderation_category": category,
                "moderation_reason": rej_reason if flagged else None,
                "moderation_confidence": conf,
                "severity": "low",
                "detected_language": det_lang,
                "metadata": extracted_meta,
            }
        except Exception as exc:
            logger.warning("[PreScreener] Gemini attempt fallback: %s", exc)
            continue

    return {
        "passed": True,
        "flagged_review": bool(profile["suspected_image_or_manga"]),
        "moderation_status": "flagged_review" if profile["suspected_image_or_manga"] else "approved",
        "moderation_category": "academic_reference",
        "moderation_reason": None,
        "moderation_confidence": 60,
        "severity": "low",
        "detected_language": "auto",
        "metadata": heur_meta,
    }
