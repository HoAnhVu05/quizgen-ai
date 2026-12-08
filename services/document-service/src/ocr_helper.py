# -*- coding: utf-8 -*-
"""
Scanned PDF OCR Helper for DocumentParser.
Tries PyMuPDF + Tesseract first if Tesseract is installed locally; otherwise
renders scanned PDF pages to compressed JPEGs and extracts faithful academic text
via Gemini Vision (with multi-key rotation and page batching).
"""

import logging
import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, List

logger = logging.getLogger("document-service.ocr")

try:
    from dotenv import load_dotenv
    load_dotenv()
    _root_env = Path(__file__).resolve().parent.parent.parent.parent / ".env"
    if _root_env.exists():
        load_dotenv(_root_env)
except Exception:
    pass


def _load_gemini_keys() -> List[str]:
    raw = os.getenv("GEMINI_API_KEYS", "") or os.getenv("GEMINI_API_KEY", "")
    return [k.strip() for k in raw.split(",") if k.strip()]


def _has_tesseract_binary() -> bool:
    if shutil.which("tesseract"):
        return True
    for p in (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ):
        if os.path.exists(p):
            return True
    return False


def _select_page_indices(total_pages: int, max_pages: int) -> List[int]:
    if total_pages <= max_pages:
        return list(range(total_pages))
    # Prioritize front/TOC + evenly sampled body pages so huge scanned textbooks stay fast and complete
    head_count = min(15, max_pages // 2)
    indices = list(range(head_count))
    remaining_slots = max_pages - head_count
    tail_span = total_pages - head_count
    step = tail_span / max(1, remaining_slots)
    for k in range(remaining_slots):
        idx = min(total_pages - 1, head_count + int(k * step))
        if idx not in indices:
            indices.append(idx)
    return sorted(indices)


def _ocr_batch_with_gemini(
    page_images: List[tuple],
    api_keys: List[str],
    batch_idx: int,
) -> dict:
    """Send a small batch of (page_number, jpeg_bytes) pairs to Gemini Flash Vision."""
    import google.generativeai as genai

    model_name = os.getenv("GEMINI_VISION_MODEL", "gemini-2.5-flash")
    page_nums = [pn for pn, _ in page_images]
    prompt = (
        "Bạn là công cụ OCR tài liệu học thuật độ chính xác cao.\n"
        "Hãy chép lại NGUYÊN VĂN nội dung chữ viết tiếng Việt/Anh và công thức toán học (bọc LaTeX $...$ nếu rõ ràng) "
        "từ từng trang ảnh đính kèm dưới đây. Giữ nguyên tiêu đề Chương/Mục, không tóm tắt, không bình luận thêm.\n"
        f"Trả về theo đúng định dạng đánh dấu trang:\n"
        + "\n".join(f"===PAGE {pn}===\n<nội dung trang {pn}>" for pn in page_nums)
    )

    last_err = None
    for offset in range(len(api_keys)):
        key = api_keys[(batch_idx + offset) % len(api_keys)]
        try:
            genai.configure(api_key=key)
            model = genai.GenerativeModel(model_name)
            parts: list = [prompt]
            for pn, img_bytes in page_images:
                parts.append(f"[Trang {pn}]")
                parts.append({"mime_type": "image/jpeg", "data": img_bytes})
            resp = model.generate_content(parts, request_options={"timeout": 60})
            raw_txt = (getattr(resp, "text", None) or "").strip()
            if raw_txt:
                return _split_ocr_pages(raw_txt, page_nums)
        except Exception as err:
            last_err = err
            logger.warning("[OCR] Gemini batch %s key attempt failed: %s", page_nums, err)
            continue

    if last_err:
        logger.error("[OCR] All Gemini keys failed for pages %s: %s", page_nums, last_err)
    return {}


def _split_ocr_pages(raw_txt: str, page_nums: List[int]) -> dict:
    """Parse ===PAGE N=== markers from Vision output back to {page_number: text}."""
    results = {}
    pattern = re.compile(r"===\s*PAGE\s+(\d+)\s*===", re.IGNORECASE)
    matches = list(pattern.finditer(raw_txt))
    if not matches:
        # Put all returned text on the first page of the batch so nothing is lost
        if page_nums:
            results[page_nums[0]] = raw_txt.strip()
        return results

    for idx, m in enumerate(matches):
        pn = int(m.group(1))
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw_txt)
        body = raw_txt[start:end].strip()
        if body:
            results[pn] = body
    return results


def ocr_pdf_pages(
    doc: Any,
    clean_fn: Callable[[str], str],
    page_indices: List[int],
) -> dict:
    """
    Chạy OCR phục hồi riêng cho các trang PDF bị lỗi CMap/font hoặc trang scan cụ thể.
    Trả về dict {page_idx: List[str]} với các dòng văn bản sạch của từng trang.
    """
    total_pages = len(doc)
    repaired: dict = {}
    valid_indices = [idx for idx in page_indices if 0 <= idx < total_pages]
    if not valid_indices:
        return repaired

    remaining_indices: List[int] = []
    if _has_tesseract_binary():
        try:
            from .vietnamese_lexical_scorer import VietnameseLexicalScorer as _OcrVLS
        except ImportError:
            from vietnamese_lexical_scorer import VietnameseLexicalScorer as _OcrVLS
        for page_idx in valid_indices:
            try:
                page = doc[page_idx]
                textpage = page.get_textpage_ocr(flags=0, language="vie+eng", dpi=150)
                ocr_text = page.get_text("text", textpage=textpage) or ""
                lines = [clean_fn(l) for l in ocr_text.split("\n") if l.strip()]
                clean_lines = [l for l in lines if l]
                if clean_lines:
                    ocr_eval = _OcrVLS.assess_text("\n".join(clean_lines))
                    if not ocr_eval.get("needs_ocr") and int(ocr_eval.get("broken_tokens", 0) or 0) < 3:
                        repaired[page_idx] = clean_lines
                        continue
                    # Giữ tạm kết quả Tesseract tốt nhất phòng khi không có API key fallback
                    repaired[page_idx] = clean_lines
            except Exception:
                pass
            remaining_indices.append(page_idx)
    else:
        remaining_indices = valid_indices

    if not remaining_indices:
        return repaired

    api_keys = _load_gemini_keys()
    if not api_keys:
        logger.warning("[OCR] No Tesseract binary and no GEMINI_API_KEY configured for CMap repair OCR.")
        return repaired

    max_ocr_pages = int(os.getenv("CMAP_REPAIR_MAX_OCR_PAGES", os.getenv("SCANNED_PDF_MAX_OCR_PAGES", "60")))
    batch_size = int(os.getenv("SCANNED_PDF_BATCH_SIZE", "4"))
    target_indices = (
        remaining_indices if len(remaining_indices) <= max_ocr_pages
        else [remaining_indices[i] for i in _select_page_indices(len(remaining_indices), max_ocr_pages)]
    )

    rendered_pages = []
    for p_idx in target_indices:
        try:
            pix = doc[p_idx].get_pixmap(dpi=135, alpha=False)
            jpeg_bytes = pix.tobytes("jpeg", jpg_quality=82)
            rendered_pages.append((p_idx + 1, jpeg_bytes))
        except Exception as err:
            logger.warning("[OCR] Failed to rasterize CMap-broken page %s: %s", p_idx + 1, err)

    if not rendered_pages:
        return repaired

    batches = [rendered_pages[i:i + batch_size] for i in range(0, len(rendered_pages), batch_size)]
    logger.info("[OCR] Running Vision OCR CMap repair on %s/%s pages (%s batches)...", len(rendered_pages), total_pages, len(batches))

    with ThreadPoolExecutor(max_workers=min(3, len(batches))) as pool:
        futures = [
            pool.submit(_ocr_batch_with_gemini, batch, api_keys, b_idx)
            for b_idx, batch in enumerate(batches)
        ]
        for fut in futures:
            try:
                page_map = fut.result()
                for pn, txt in page_map.items():
                    if 1 <= pn <= total_pages:
                        lines = [clean_fn(l) for l in txt.split("\n") if l.strip()]
                        clean_lines = [l for l in lines if l]
                        if clean_lines:
                            repaired[pn - 1] = clean_lines
            except Exception as err:
                logger.warning("[OCR] CMap repair batch future failed: %s", err)

    return repaired


def ocr_scanned_pdf(
    doc: Any,
    clean_fn: Callable[[str], str],
) -> List[List[str]]:
    """
    Extract text lines per page from a scanned PDF.
    1) Uses PyMuPDF Tesseract if installed.
    2) Falls back to Gemini Vision OCR when Tesseract is unavailable.
    """
    total_pages = len(doc)
    ocr_pages_lines: List[List[str]] = [[] for _ in range(total_pages)]

    if _has_tesseract_binary():
        for page_idx, page in enumerate(doc):
            try:
                textpage = page.get_textpage_ocr(flags=0, language="vie+eng", dpi=150)
                ocr_text = page.get_text("text", textpage=textpage) or ""
                lines = [clean_fn(l) for l in ocr_text.split("\n") if l.strip()]
                ocr_pages_lines[page_idx] = [l for l in lines if l]
            except Exception:
                continue
        if sum(sum(len(l) for l in lines) for lines in ocr_pages_lines) > 50:
            return ocr_pages_lines

    api_keys = _load_gemini_keys()
    if not api_keys:
        logger.warning("[OCR] No Tesseract binary and no GEMINI_API_KEY configured for scanned PDF OCR.")
        return ocr_pages_lines

    max_ocr_pages = int(os.getenv("SCANNED_PDF_MAX_OCR_PAGES", "40"))
    batch_size = int(os.getenv("SCANNED_PDF_BATCH_SIZE", "4"))
    target_indices = _select_page_indices(total_pages, max_ocr_pages)

    rendered_pages = []
    for p_idx in target_indices:
        try:
            pix = doc[p_idx].get_pixmap(dpi=130, alpha=False)
            jpeg_bytes = pix.tobytes("jpeg", jpg_quality=80)
            rendered_pages.append((p_idx + 1, jpeg_bytes))
        except Exception as err:
            logger.warning("[OCR] Failed to rasterize page %s: %s", p_idx + 1, err)

    if not rendered_pages:
        return ocr_pages_lines

    batches = [rendered_pages[i:i + batch_size] for i in range(0, len(rendered_pages), batch_size)]
    logger.info("[OCR] Running Gemini Vision OCR on %s/%s scanned pages (%s batches)...", len(rendered_pages), total_pages, len(batches))

    with ThreadPoolExecutor(max_workers=min(3, len(batches))) as pool:
        futures = [
            pool.submit(_ocr_batch_with_gemini, batch, api_keys, b_idx)
            for b_idx, batch in enumerate(batches)
        ]
        for fut in futures:
            try:
                page_map = fut.result()
                for pn, txt in page_map.items():
                    if 1 <= pn <= total_pages:
                        lines = [clean_fn(l) for l in txt.split("\n") if l.strip()]
                        ocr_pages_lines[pn - 1] = [l for l in lines if l]
            except Exception as err:
                logger.warning("[OCR] Batch future failed: %s", err)

    return ocr_pages_lines
