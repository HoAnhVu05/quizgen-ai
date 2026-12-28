# -*- coding: utf-8 -*-
"""
Scanned PDF OCR Helper for DocumentParser.
Tries PyMuPDF + Tesseract first; optionally falls back to Gemini Vision.
"""

import gc
import logging
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, List, Optional

try:
    from .ocr_helper_engines import (
        _enhance_page_png_for_ocr, _get_textpage_ocr_full, _has_tesseract_binary, _load_gemini_keys,
        _ocr_batch_with_gemini, _resolve_ocr_time_budget, _select_page_indices, _split_ocr_pages,
        _tesseract_ocr_page_with_preprocess, is_gemini_vision_ocr_enabled, is_selective_vision_ocr_enabled,
        resolve_tesseract_language,
    )
except ImportError:
    _here = str(Path(__file__).resolve().parent)
    if _here not in sys.path:
        sys.path.insert(0, _here)
    from ocr_helper_engines import (
        _enhance_page_png_for_ocr, _get_textpage_ocr_full, _has_tesseract_binary, _load_gemini_keys,
        _ocr_batch_with_gemini, _resolve_ocr_time_budget, _select_page_indices, _split_ocr_pages,
        _tesseract_ocr_page_with_preprocess, is_gemini_vision_ocr_enabled, is_selective_vision_ocr_enabled,
        resolve_tesseract_language,
    )

logger = logging.getLogger("document-service.ocr")
os.environ.setdefault("OMP_THREAD_LIMIT", "1")

try:
    from dotenv import load_dotenv
    load_dotenv()
    _root_env = Path(__file__).resolve().parent.parent.parent.parent / ".env"
    if _root_env.exists():
        load_dotenv(_root_env)
except Exception:
    pass


def _load_vls():
    try:
        from .vietnamese_lexical_scorer import VietnameseLexicalScorer as _OcrVLS
    except ImportError:
        from vietnamese_lexical_scorer import VietnameseLexicalScorer as _OcrVLS
    return _OcrVLS


def ocr_pdf_pages(
    doc: Any,
    clean_fn: Callable[[str], str],
    page_indices: List[int],
    force_ai_vision: bool = False,
    progress_cb: Any = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    max_seconds: Optional[float] = None,
    max_ocr_pages: Optional[int] = None,
    scan_language: str = "auto",
) -> dict:
    """Chạy OCR phục hồi riêng cho các trang PDF bị lỗi CMap/font hoặc trang scan cụ thể."""
    total_pages = len(doc)
    repaired: dict = {}
    valid_indices = [idx for idx in page_indices if 0 <= idx < total_pages]
    if not valid_indices:
        return repaired

    _OcrVLS = _load_vls()
    ocr_lang = resolve_tesseract_language(scan_language)
    max_tess_pages = int(max_ocr_pages) if max_ocr_pages is not None else int(os.getenv("TESSERACT_MAX_OCR_PAGES", "200"))
    tess_indices = (
        valid_indices
        if len(valid_indices) <= max_tess_pages
        else [valid_indices[i] for i in _select_page_indices(len(valid_indices), max_tess_pages)]
    )

    start_mono = time.monotonic()
    time_budget = _resolve_ocr_time_budget(max_seconds)
    stopped_early = False
    remaining_indices: List[int] = []

    if _has_tesseract_binary():
        total_t = max(1, len(tess_indices))
        for count_idx, page_idx in enumerate(tess_indices, start=1):
            if cancel_check and cancel_check():
                logger.info("[OCR] Cancelled by request after %d/%d pages.", count_idx - 1, total_t)
                stopped_early = True
                break
            if time_budget > 0 and (time.monotonic() - start_mono) >= time_budget:
                logger.warning(
                    "[OCR] Time budget %.1fs reached after %d/%d pages; keeping repaired pages.",
                    time_budget, count_idx - 1, total_t,
                )
                stopped_early = True
                break

            is_clean = False
            try:
                page = doc[page_idx]
                if ocr_lang == "vie+eng":
                    clean_lines = _tesseract_ocr_page_with_preprocess(page, clean_fn, _OcrVLS)
                else:
                    clean_lines = _tesseract_ocr_page_with_preprocess(page, clean_fn, _OcrVLS, ocr_language=ocr_lang)
                if clean_lines:
                    repaired[page_idx] = clean_lines
                    ocr_eval = _OcrVLS.assess_text("\n".join(clean_lines))
                    if not ocr_eval.get("needs_ocr") and float(ocr_eval.get("corrupted_ratio", 0.0) or 0.0) <= 0.25:
                        is_clean = True
            except Exception:
                pass
            if not is_clean:
                remaining_indices.append(page_idx)

            if progress_cb and (count_idx == 1 or count_idx % 2 == 0 or count_idx == total_t):
                try:
                    progress_cb(39 + int((count_idx / total_t) * 9), f"ocr_page_{count_idx}_{total_t}")
                except Exception:
                    pass
            time.sleep(0.02)
            if count_idx % 10 == 0:
                try:
                    import fitz as _fitz
                    _fitz.TOOLS.store_shrink(100)
                except Exception:
                    pass
                gc.collect()
    else:
        remaining_indices = valid_indices

    if stopped_early or not remaining_indices:
        return repaired

    if not is_gemini_vision_ocr_enabled(force_ai_vision=force_ai_vision):
        logger.info(
            "[OCR] 0-Token mode active: completed Tesseract OCR (%s/%s pages); skipping Gemini Vision for %s complex pages.",
            len(repaired), len(valid_indices), len(remaining_indices),
        )
        return repaired

    api_keys = _load_gemini_keys()
    if not api_keys:
        logger.warning("[OCR] No GEMINI_API_KEY configured for optional Vision OCR.")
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
            rendered_pages.append((p_idx + 1, pix.tobytes("jpeg", jpg_quality=82)))
            pix = None
        except Exception as err:
            logger.warning("[OCR] Failed to rasterize CMap-broken page %s: %s", p_idx + 1, err)

    if not rendered_pages:
        return repaired

    batches = [rendered_pages[i:i + batch_size] for i in range(0, len(rendered_pages), batch_size)]
    logger.info("[OCR] Running Vision OCR CMap repair on %s/%s pages (%s batches)...", len(rendered_pages), total_pages, len(batches))

    with ThreadPoolExecutor(max_workers=min(3, len(batches))) as pool:
        futures = [pool.submit(_ocr_batch_with_gemini, batch, api_keys, b_idx) for b_idx, batch in enumerate(batches)]
        for fut in futures:
            try:
                for pn, txt in fut.result().items():
                    if 1 <= pn <= total_pages:
                        clean_lines = [c for c in (clean_fn(l) for l in txt.split("\n") if l.strip()) if c]
                        if clean_lines:
                            repaired[pn - 1] = clean_lines
            except Exception as err:
                logger.warning("[OCR] CMap repair batch future failed: %s", err)
    return repaired


def ocr_scanned_pdf(
    doc: Any,
    clean_fn: Callable[[str], str],
    force_ai_vision: bool = False,
    progress_cb: Any = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    max_seconds: Optional[float] = None,
    max_ocr_pages: Optional[int] = None,
    scan_language: str = "auto",
) -> List[List[str]]:
    """Extract text lines per page from a scanned PDF via Tesseract first, optional Gemini Vision fallback."""
    total_pages = len(doc)
    ocr_pages_lines: List[List[str]] = [[] for _ in range(total_pages)]
    _OcrVLS = _load_vls()
    ocr_lang = resolve_tesseract_language(scan_language)
    start_mono = time.monotonic()
    time_budget = _resolve_ocr_time_budget(max_seconds)
    stopped_early = False

    if _has_tesseract_binary():
        max_tess_pages = int(max_ocr_pages) if max_ocr_pages is not None else int(os.getenv("TESSERACT_MAX_OCR_PAGES", "300"))
        tess_indices = _select_page_indices(total_pages, max_tess_pages)
        total_t = max(1, len(tess_indices))
        for count_idx, page_idx in enumerate(tess_indices, start=1):
            if cancel_check and cancel_check():
                logger.info("[OCR] Scanned OCR cancelled by request after %d/%d pages.", count_idx - 1, total_t)
                stopped_early = True
                break
            if time_budget > 0 and (time.monotonic() - start_mono) >= time_budget:
                logger.warning(
                    "[OCR] Scanned OCR time budget %.1fs reached after %d/%d pages; keeping parsed pages.",
                    time_budget, count_idx - 1, total_t,
                )
                stopped_early = True
                break
            try:
                if ocr_lang == "vie+eng":
                    ocr_pages_lines[page_idx] = _tesseract_ocr_page_with_preprocess(doc[page_idx], clean_fn, _OcrVLS)
                else:
                    ocr_pages_lines[page_idx] = _tesseract_ocr_page_with_preprocess(doc[page_idx], clean_fn, _OcrVLS, ocr_language=ocr_lang)
            except Exception:
                pass
            if progress_cb and (count_idx == 1 or count_idx % 2 == 0 or count_idx == total_t):
                try:
                    progress_cb(30 + int((count_idx / total_t) * 18), f"ocr_scanned_{count_idx}_{total_t}")
                except Exception:
                    pass
            time.sleep(0.02)
            if count_idx % 10 == 0:
                try:
                    import fitz as _fitz
                    _fitz.TOOLS.store_shrink(100)
                except Exception:
                    pass
                gc.collect()
        if stopped_early or sum(sum(len(l) for l in lines) for lines in ocr_pages_lines) > 50:
            return ocr_pages_lines

    if not is_gemini_vision_ocr_enabled(force_ai_vision=force_ai_vision):
        logger.info("[OCR] 0-Token mode active: skipping Gemini Vision fallback for scanned PDF.")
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
            rendered_pages.append((p_idx + 1, pix.tobytes("jpeg", jpg_quality=80)))
        except Exception as err:
            logger.warning("[OCR] Failed to rasterize page %s: %s", p_idx + 1, err)

    if not rendered_pages:
        return ocr_pages_lines

    batches = [rendered_pages[i:i + batch_size] for i in range(0, len(rendered_pages), batch_size)]
    logger.info("[OCR] Running Gemini Vision OCR on %s/%s scanned pages (%s batches)...", len(rendered_pages), total_pages, len(batches))

    with ThreadPoolExecutor(max_workers=min(3, len(batches))) as pool:
        futures = [pool.submit(_ocr_batch_with_gemini, batch, api_keys, b_idx) for b_idx, batch in enumerate(batches)]
        for fut in futures:
            try:
                for pn, txt in fut.result().items():
                    if 1 <= pn <= total_pages:
                        ocr_pages_lines[pn - 1] = [c for c in (clean_fn(l) for l in txt.split("\n") if l.strip()) if c]
            except Exception as err:
                logger.warning("[OCR] Batch future failed: %s", err)
    return ocr_pages_lines


def repair_hard_pages_with_selective_vision(
    doc: Any,
    clean_fn: Callable[[str], str],
    page_indices: List[int],
    force_ai_vision: bool = False,
    max_pages: Optional[int] = None,
) -> dict:
    """Chỉ gửi tối đa SELECTIVE_VISION_MAX_PAGES trang PDF khó lên Gemini Flash Vision khi được bật."""
    if not page_indices or not is_selective_vision_ocr_enabled(force_ai_vision=force_ai_vision):
        return {}
    api_keys = _load_gemini_keys()
    if not api_keys or doc is None:
        return {}

    total_pages = len(doc)
    cap = int(max_pages) if max_pages is not None else int(os.getenv("SELECTIVE_VISION_MAX_PAGES", "12"))
    valid = [idx for idx in sorted(set(page_indices)) if 0 <= idx < total_pages][:max(1, cap)]
    rendered = []
    for p_idx in valid:
        try:
            pix = doc[p_idx].get_pixmap(dpi=150, alpha=False)
            rendered.append((p_idx + 1, pix.tobytes("jpeg", jpg_quality=85)))
            pix = None
        except Exception as err:
            logger.warning("[OCR] Selective Vision rasterize page %s failed: %s", p_idx + 1, err)

    if not rendered:
        return {}

    batch_size = int(os.getenv("SCANNED_PDF_BATCH_SIZE", "4"))
    batches = [rendered[i:i + batch_size] for i in range(0, len(rendered), batch_size)]
    repaired: dict = {}
    with ThreadPoolExecutor(max_workers=min(3, len(batches))) as pool:
        futures = [pool.submit(_ocr_batch_with_gemini, b, api_keys, b_i) for b_i, b in enumerate(batches)]
        for fut in futures:
            try:
                for pn, txt in fut.result().items():
                    if 1 <= pn <= total_pages:
                        clean_lines = [c for c in (clean_fn(l) for l in txt.split("\n") if l.strip()) if c]
                        if clean_lines:
                            repaired[pn - 1] = clean_lines
            except Exception as err:
                logger.warning("[OCR] Selective Vision batch failed: %s", err)
    return repaired


def ocr_image_blobs(
    image_blobs: List[tuple],
    clean_fn: Callable[[str], str],
    scan_language: str = "auto",
    max_images: int = 300,
    progress_cb: Any = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    max_seconds: Optional[float] = None,
) -> List[str]:
    """OCR fallback 0-token bằng Tesseract cho các file DOCX chỉ chứa ảnh scan."""
    if not image_blobs or not _has_tesseract_binary():
        return []
    try:
        import fitz
    except ImportError:
        return []

    ocr_lang = resolve_tesseract_language(scan_language)
    start_mono = time.monotonic()
    time_budget = _resolve_ocr_time_budget(max_seconds)
    target_blobs = image_blobs[: max(1, int(max_images))] if int(max_images or 0) > 0 else image_blobs
    total_b = max(1, len(target_blobs))
    extracted_blocks: List[str] = []
    for idx_b, (blob, ext) in enumerate(target_blobs, start=1):
        if cancel_check and cancel_check():
            logger.info("[OCR] DOCX image OCR cancelled by request after %d/%d images.", idx_b - 1, total_b)
            break
        if time_budget > 0 and (time.monotonic() - start_mono) >= time_budget:
            logger.warning("[OCR] DOCX image OCR time budget %.1fs reached after %d/%d images.", time_budget, idx_b - 1, total_b)
            break
        img_doc = None
        try:
            img_doc = fitz.open(stream=blob, filetype=ext or "png")
            if len(img_doc) <= 0:
                continue
            pg = img_doc[0]
            try:
                tp = _get_textpage_ocr_full(pg, ocr_lang, 180)
            except Exception:
                tp = _get_textpage_ocr_full(pg, "vie+eng", 180)
            raw = pg.get_text("text", textpage=tp) or ""
            cleaned = clean_fn(raw)
            if cleaned and len(cleaned.strip()) >= 10:
                extracted_blocks.append(cleaned.strip())
            if progress_cb and (idx_b == total_b or idx_b % 3 == 0):
                try:
                    progress_cb(min(48, 26 + int((idx_b / total_b) * 20)), f"ocr_docx_image_{idx_b}_{total_b}")
                except Exception:
                    pass
        except Exception:
            continue
        finally:
            if img_doc is not None:
                try:
                    img_doc.close()
                except Exception:
                    pass
    return extracted_blocks
