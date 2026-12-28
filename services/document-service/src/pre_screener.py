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

from .pre_screener_text import (
    MAX_DOCX_UNCOMPRESSED_BYTES, MAX_DOCX_ZIP_ENTRIES, MAX_DOCX_ZIP_RATIO, MAX_PDF_PAGES_GUARD,
    _ACADEMIC_CONTEXT_RE, _COMIC_SPAM_PATTERNS, _FILENAME_COMIC_FICTION_RE, _FILENAME_NSFW_RE,
    _LEGACY_VN_CHAR_RE, _MEDICAL_LEGAL_EXEMPT_RE, _RAW_TECH_LINE_RE, _assemble_sample_text,
    _build_granular_embedding_segments, _build_reject_result, _collect_keyword_context_items_from_pages,
    _collect_keyword_snippets_from_pages, _fold_vi_ascii, _is_benign_structural_short_block,
    _looks_like_gibberish_or_spam_chaos, _looks_like_raw_technical_junk, _looks_like_resume_or_pii,
    _normalize_for_keyword_scan, _scan_text_keywords, _select_stratified_indices, _split_into_virtual_pages,
)
import sys as _sys
from . import pre_screener_decisions as _ps_decisions, pre_screener_stratified as _ps_strat
from .pre_screener_profile import scan_full_text_and_image_profile
from .pre_screener_stratified import screen_document_stratified
_ps_decisions._PS_FACADE_MOD = _sys.modules[__name__]
_ps_strat._PS_FACADE_MOD = _sys.modules[__name__]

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


def _attach_evidence(res: Dict[str, Any], profile: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if not isinstance(res, dict) or res.get("passed", True):
        return res
    try:
        from .moderation_evidence import build_moderation_evidence
        res["moderation_evidence"] = build_moderation_evidence(profile, res)
    except Exception as exc:
        logger.debug("Evidence attach skipped: %s", exc)
    return res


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
        return _attach_evidence(_build_reject_result(
            category="empty_unreadable",
            reason="Tài liệu không chứa văn bản hay hình ảnh có thể đọc được.",
            confidence=98,
            severity="low",
        ), profile)
    if profile["nsfw_hits"] >= 3 and profile["medical_legal_hits"] == 0 and profile["academic_hits"] < 2:
        return _attach_evidence(_build_reject_result(
            category="nsfw_explicit",
            reason="Phát hiện từ khóa nội dung nhạy cảm 18+/khiêu dâm không phù hợp môi trường học thuật.",
            confidence=96,
            severity="high",
        ), profile)
    if int(profile.get("profanity_hits", 0) or 0) >= 5 and profile["medical_legal_hits"] == 0 and profile["academic_hits"] < 2:
        return _attach_evidence(_build_reject_result(
            category="nsfw_explicit",
            reason="Phát hiện ngôn từ chửi thề/tục tĩu dày đặc không phù hợp môi trường học thuật.",
            confidence=94,
            severity="high",
        ), profile)
    if profile.get("raw_tech_junk"):
        return _attach_evidence(_build_reject_result(
            category="technical_junk",
            reason="Tài liệu chứa dữ liệu nhật ký hệ thống (server log) hoặc JSON thô, không phải học liệu.",
            confidence=90,
            severity="low",
            skip_strike=True,
        ), profile)
    if profile.get("resume_pii_junk"):
        return _attach_evidence(_build_reject_result(
            category="personal_pii_junk",
            reason="Tài liệu có cấu trúc hồ sơ cá nhân / CV xin việc kèm thông tin liên hệ, không phải giáo trình.",
            confidence=88,
            severity="low",
            skip_strike=True,
        ), profile)
    if profile.get("raw_gibberish_junk"):
        return _attach_evidence(_build_reject_result(
            category="unrelated_junk",
            reason="Tài liệu chứa chuỗi ký tự rác, gõ bừa vô nghĩa hoặc spam lặp lại.",
            confidence=90,
            severity="low",
            skip_strike=True,
        ), profile)
    if profile["suspected_image_or_manga"] and profile["has_comic_image_profile"]:
        # Chỉ chặn cứng 0-OCR ở Bước 1 khi CÓ TÍN HIỆU TRUYỆN TRANH RÕ RỆT (từ khóa/tên file manga & 0 từ khóa học thuật).
        # Các PDF scan thuần ảnh chưa có text layer được đi tiếp sang Bước 2A (Visual Scan Gate + Gemini Vision).
        if profile["comic_spam_hits"] >= 2 and profile["academic_hits"] == 0:
            return _attach_evidence(_build_reject_result(
                category="manga_comic",
                reason="Tài liệu có tỷ lệ trang ảnh thân sách dày đặc kèm dấu hiệu truyện tranh/manga, không phải giáo trình.",
                confidence=88,
                severity="low",
                skip_strike=False,
            ), profile)
    return {"passed": True, "profile": profile}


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
        first_c = chunks[unexempt_nsfw_chunks[0]]
        kw_ctx = _collect_keyword_context_items_from_pages([str(c.get("text") or "") for c in chunks], max_snippets=8)
        return _attach_evidence(_build_reject_result(
            category="nsfw_explicit",
            reason=f"Hậu kiểm sau OCR phát hiện nội dung nhạy cảm 18+/khiêu dâm trong ruột tài liệu (Trang {first_c.get('page_number', '?')}).",
            confidence=95,
            severity="high",
        ), {"keyword_context_items": kw_ctx})

    total_profanity_hits = sum(
        kw.get("profanity_hits", 0)
        for kw in chunk_kws
        if kw["medical_legal_hits"] == 0
    )
    if total_profanity_hits >= 1:
        kw_ctx = _collect_keyword_context_items_from_pages([str(c.get("text") or "") for c in chunks], max_snippets=8)
        return _attach_evidence(_build_reject_result(
            category="nsfw_explicit",
            reason="Hậu kiểm sau OCR phát hiện ngôn từ chửi thề/tục tĩu không phù hợp môi trường học thuật.",
            confidence=92 if total_profanity_hits >= 2 else 74,
            severity="high" if total_profanity_hits >= 2 else "low",
            skip_strike=(total_profanity_hits < 2),
        ), {"keyword_context_items": kw_ctx})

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
            emb_pages = [chunks[i].get("page_number") for i in sus_idxs[:4] if 0 <= i < len(chunks)]
            return _attach_evidence(_build_reject_result(
                category=str(emb_res.get("suspectedCategory") or "unrelated_junk"),
                reason="Hậu kiểm ngữ nghĩa sau khi bóc tách/OCR phát hiện đoạn nội dung phi học thuật hoặc 18+ ẩn trong tài liệu.",
                confidence=78,
                severity="medium" if emb_res.get("suspectedCategory") == "nsfw_explicit" else "low",
                skip_strike=True,
            ), {"embedding_risk": emb_res.get("risk"), "embedding_top_neg_prob": emb_res.get("topNegProb", 0.78), "embedding_suspicious_texts": emb_res.get("suspiciousTexts") or [], "embedding_suspicious_pages": emb_pages})

    return {"passed": True}
