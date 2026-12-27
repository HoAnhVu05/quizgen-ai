# -*- coding: utf-8 -*-
"""
Scanned PDF OCR Helper for DocumentParser.
Tries PyMuPDF + Tesseract first if Tesseract is installed locally; otherwise
renders scanned PDF pages to compressed JPEGs and extracts faithful academic text
via Gemini Vision (with multi-key rotation and page batching).
"""

import gc
import io
import logging
import os
import re
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable, List, Optional

logger = logging.getLogger("document-service.ocr")

# Giới hạn 1 luồng OpenMP cho mỗi tiến trình Tesseract để tránh quá tải RAM/CPU trong container 1GB
os.environ.setdefault("OMP_THREAD_LIMIT", "1")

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


def is_gemini_vision_ocr_enabled(force_ai_vision: bool = False) -> bool:
    """Chỉ kích hoạt Gemini Vision OCR khi được bật rõ ràng (mặc định TẮT để tốn 0 token AI)."""
    if force_ai_vision:
        return True
    return os.getenv("ENABLE_GEMINI_VISION_OCR", "false").strip().lower() in ("1", "true", "yes", "on")


def is_selective_vision_ocr_enabled(force_ai_vision: bool = False) -> bool:
    """Cho phép gọi Vision OCR chọn lọc riêng cho các trang quá khó (toán phân số vỡ, bảng không viền)."""
    if force_ai_vision or is_gemini_vision_ocr_enabled(force_ai_vision=False):
        return True
    return os.getenv("ENABLE_SELECTIVE_VISION_OCR", "false").strip().lower() in ("1", "true", "yes", "on")


def _enhance_page_png_for_ocr(page: Any, dpi: int = 240) -> bytes:
    """Render trang PDF sang PNG xám tăng độ tương phản & làm nét cạnh chữ bằng Pillow (0 token)."""
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    try:
        raw_png = pix.tobytes("png")
    finally:
        pix = None

    try:
        from PIL import Image, ImageFilter, ImageOps

        img = Image.open(io.BytesIO(raw_png)).convert("L")
        img = ImageOps.autocontrast(img, cutoff=1)
        img = img.filter(ImageFilter.SHARPEN)
        out = io.BytesIO()
        img.save(out, format="PNG")
        return out.getvalue()
    except Exception:
        return raw_png


def resolve_tesseract_language(scan_language: Optional[str] = None) -> str:
    """Ánh xạ mã ngôn ngữ người dùng chọn / AI nhận diện sang bộ gói Tesseract OCR hợp lệ."""
    code = (scan_language or "auto").strip().lower()
    mapping = {
        "auto": "vie+eng",
        "vi": "vie+eng",
        "vie": "vie+eng",
        "en": "eng",
        "eng": "eng",
        "zh": "chi_sim+eng",
        "zh-cn": "chi_sim+eng",
        "zh-tw": "chi_tra+eng",
        "zh-hk": "chi_tra+eng",
        "zh-hant": "chi_tra+eng",
        "chi": "chi_sim+eng",
        "chi_sim": "chi_sim+eng",
        "chi_tra": "chi_tra+eng",
        "chi_sim+chi_tra": "chi_sim+chi_tra+eng",
        "ja": "jpn+eng",
        "jpn": "jpn+eng",
        "ko": "kor+eng",
        "kor": "kor+eng",
        "ru": "rus+eng",
        "rus": "rus+eng",
        "de": "deu+eng",
        "deu": "deu+eng",
        "fr": "fra+eng",
        "fra": "fra+eng",
        "de_fr": "deu+fra+eng",
    }
    return mapping.get(code, "vie+eng")


def _get_textpage_ocr_full(target_page: Any, language: str, dpi: int) -> Any:
    """Chạy get_textpage_ocr(full=True) để OCR toàn trang render thay vì giữ nguyên lớp text PDF lỗi CMap."""
    try:
        return target_page.get_textpage_ocr(flags=0, language=language, dpi=dpi, full=True)
    except TypeError:
        return target_page.get_textpage_ocr(flags=0, language=language, dpi=dpi)


def _tesseract_ocr_page_with_preprocess(
    page: Any,
    clean_fn: Callable[[str], str],
    assess_cls: Any,
    ocr_language: str = "vie+eng",
) -> List[str]:
    """
    Chạy Tesseract nội bộ (0 token) theo 2 lượt theo gói ngôn ngữ đã chọn:
    - Lượt 1: DPI 150 trực tiếp từ trang PDF.
    - Lượt 2 (chỉ khi lượt 1 ra < 40 ký tự hoặc còn vỡ nặng > 45%): DPI 220 + Pillow autocontrast/sharpen.
    Tự fallback về 'vie+eng' hoặc 'eng' nếu thiếu tệp .traineddata của ngôn ngữ ngoại lệ.
    """
    best_lines: List[str] = []
    best_score = (999999, 1.0)
    pass1_chars = 0
    active_lang = ocr_language or "vie+eng"

    def _run_textpage(target_page: Any, dpi_val: int) -> str:
        nonlocal active_lang
        try:
            tp = _get_textpage_ocr_full(target_page, active_lang, dpi_val)
            return target_page.get_text("text", textpage=tp) or ""
        except Exception:
            if active_lang != "vie+eng":
                try:
                    active_lang = "vie+eng"
                    tp = _get_textpage_ocr_full(target_page, active_lang, dpi_val)
                    return target_page.get_text("text", textpage=tp) or ""
                except Exception:
                    pass
            tp = _get_textpage_ocr_full(target_page, "eng", dpi_val)
            return target_page.get_text("text", textpage=tp) or ""

    try:
        ocr_text = _run_textpage(page, 150)
        lines = [clean_fn(l) for l in ocr_text.split("\n") if l.strip()]
        clean_lines = [l for l in lines if l]
        if clean_lines:
            pass1_chars = sum(len(l) for l in clean_lines)
            ev = assess_cls.assess_text("\n".join(clean_lines))
            score = (int(ev.get("broken_tokens", 0) or 0), float(ev.get("corrupted_ratio", 1.0) or 0.0))
            best_lines = clean_lines
            best_score = score
            # Tiết kiệm 30-40% CPU trên VM 2 vCPU: không chạy lại Lượt 2 (220 DPI) nếu Lượt 1 đã lấy được văn bản rõ ràng
            if pass1_chars >= 20 and score[1] <= 0.55 and int(score[0]) < 8:
                return best_lines
    except Exception:
        pass

    # Lượt 2 với ảnh tiền xử lý Pillow chỉ khi lượt 1 ra quá ít chữ (< 20 ký tự) hoặc còn vỡ > 55%
    if not best_lines or pass1_chars < 20 or best_score[1] > 0.55:
        img_doc = None
        try:
            import fitz

            enhanced_png = _enhance_page_png_for_ocr(page, dpi=220)
            img_doc = fitz.open()
            rect = page.rect
            img_page = img_doc.new_page(width=rect.width, height=rect.height)
            img_page.insert_image(img_page.rect, stream=enhanced_png)
            ocr_text2 = _run_textpage(img_page, 220)
            lines2 = [clean_fn(l) for l in ocr_text2.split("\n") if l.strip()]
            clean_lines2 = [l for l in lines2 if l]
            if clean_lines2:
                ev2 = assess_cls.assess_text("\n".join(clean_lines2))
                score2 = (int(ev2.get("broken_tokens", 0) or 0), float(ev2.get("corrupted_ratio", 1.0) or 0.0))
                if not best_lines or (score2[1], score2[0], -sum(len(x) for x in clean_lines2)) < (
                    best_score[1],
                    best_score[0],
                    -sum(len(x) for x in best_lines),
                ):
                    best_lines = clean_lines2
        except Exception:
            pass
        finally:
            if img_doc is not None:
                try:
                    img_doc.close()
                except Exception:
                    pass

    return best_lines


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
    if max_pages <= 0 or total_pages <= max_pages:
        return list(range(total_pages))
    # Ưu tiên giữ nguyên toàn bộ các trang đầu/mục lục (tối đa 30 trang đầu), sau đó rải đều phần còn lại
    head_count = min(30, max_pages // 2)
    indices = list(range(head_count))
    remaining_slots = max_pages - head_count
    tail_span = total_pages - head_count
    step = tail_span / max(1, remaining_slots)
    for k in range(remaining_slots):
        idx = min(total_pages - 1, head_count + int(k * step))
        if idx not in indices:
            indices.append(idx)
    return indices


def _ocr_batch_with_gemini(
    page_images: List[tuple],
    api_keys: List[str],
    batch_idx: int,
) -> dict:
    """Send a small batch of (page_number, jpeg_bytes) pairs to Gemini Flash Vision via google-genai."""
    from google import genai
    from google.genai import types

    model_name = os.getenv("GEMINI_VISION_MODEL", "gemini-2.5-flash")
    page_nums = [pn for pn, _ in page_images]
    prompt = (
        "Bạn là công cụ OCR tài liệu học thuật độ chính xác cao.\n"
        "Hãy chép lại NGUYÊN VĂN nội dung theo đúng ngôn ngữ gốc trên trang (Việt, Anh, Trung, Nhật, Hàn, Nga, Đức, Pháp...):\n"
        "- Công thức toán học/hóa học/vật lý viết chuẩn LaTeX ($...$ hoặc $$...$$).\n"
        "- Mọi bảng biểu định dạng chuẩn Markdown table (| cột 1 | cột 2 |).\n"
        "- Giữ nguyên tiêu đề Chương/Mục, thứ tự cột trái sang phải, không tóm tắt, không bình luận thêm.\n"
        f"Trả về theo đúng định dạng đánh dấu trang:\n"
        + "\n".join(f"===PAGE {pn}===\n<nội dung trang {pn}>" for pn in page_nums)
    )

    last_err = None
    for offset in range(len(api_keys)):
        key = api_keys[(batch_idx + offset) % len(api_keys)]
        try:
            client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=60000))
            parts: list = [prompt]
            for pn, img_bytes in page_images:
                parts.append(f"[Trang {pn}]")
                parts.append(types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"))
            resp = client.models.generate_content(model=model_name, contents=parts)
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


def _resolve_ocr_time_budget(max_seconds: Optional[float] = None) -> float:
    raw = max_seconds if max_seconds is not None else os.getenv("OCR_MAX_SECONDS_PER_DOC", "240")
    try:
        return float(raw)
    except Exception:
        return 240.0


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
    """
    Chạy OCR phục hồi riêng cho các trang PDF bị lỗi CMap/font hoặc trang scan cụ thể.
    Mặc định chạy bằng Tesseract nội bộ theo ngôn ngữ chọn (0 token Gemini, mặc định TESSERACT_MAX_OCR_PAGES=200
    và ngân sách thời gian OCR_MAX_SECONDS_PER_DOC=240s mỗi tài liệu).
    """
    total_pages = len(doc)
    repaired: dict = {}
    valid_indices = [idx for idx in page_indices if 0 <= idx < total_pages]
    if not valid_indices:
        return repaired

    try:
        from .vietnamese_lexical_scorer import VietnameseLexicalScorer as _OcrVLS
    except ImportError:
        from vietnamese_lexical_scorer import VietnameseLexicalScorer as _OcrVLS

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
                    time_budget,
                    count_idx - 1,
                    total_t,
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
            len(repaired),
            len(valid_indices),
            len(remaining_indices),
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
            jpeg_bytes = pix.tobytes("jpeg", jpg_quality=82)
            rendered_pages.append((p_idx + 1, jpeg_bytes))
            pix = None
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
    force_ai_vision: bool = False,
    progress_cb: Any = None,
    cancel_check: Optional[Callable[[], bool]] = None,
    max_seconds: Optional[float] = None,
    max_ocr_pages: Optional[int] = None,
    scan_language: str = "auto",
) -> List[List[str]]:
    """
    Extract text lines per page from a scanned PDF.
    1) Uses PyMuPDF Tesseract (with Pillow preprocessing fallback) at 0 AI token cost,
       bounded by TESSERACT_MAX_OCR_PAGES=200 and OCR_MAX_SECONDS_PER_DOC=240s.
    2) Falls back to Gemini Vision OCR ONLY when enabled (ENABLE_GEMINI_VISION_OCR=true or force_ai_vision=True).
    """
    total_pages = len(doc)
    ocr_pages_lines: List[List[str]] = [[] for _ in range(total_pages)]

    try:
        from .vietnamese_lexical_scorer import VietnameseLexicalScorer as _OcrVLS
    except ImportError:
        from vietnamese_lexical_scorer import VietnameseLexicalScorer as _OcrVLS

    ocr_lang = resolve_tesseract_language(scan_language)
    start_mono = time.monotonic()
    time_budget = _resolve_ocr_time_budget(max_seconds)
    stopped_early = False

    if _has_tesseract_binary():
        max_tess_pages = (
            int(max_ocr_pages)
            if max_ocr_pages is not None
            else int(os.getenv("TESSERACT_MAX_OCR_PAGES", "300"))
        )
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
                    time_budget,
                    count_idx - 1,
                    total_t,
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


def repair_hard_pages_with_selective_vision(
    doc: Any,
    clean_fn: Callable[[str], str],
    page_indices: List[int],
    force_ai_vision: bool = False,
    max_pages: Optional[int] = None,
) -> dict:
    """
    Chỉ gửi tối đa SELECTIVE_VISION_MAX_PAGES (mặc định 12) trang PDF khó (công thức vỡ dòng / bảng không viền)
    lên Gemini Flash Vision khi ENABLE_SELECTIVE_VISION_OCR=true để giữ ngữ nghĩa chính xác.
    """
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
            jpeg_bytes = pix.tobytes("jpeg", jpg_quality=85)
            rendered.append((p_idx + 1, jpeg_bytes))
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
                page_map = fut.result()
                for pn, txt in page_map.items():
                    if 1 <= pn <= total_pages:
                        lines = [clean_fn(l) for l in txt.split("\n") if l.strip()]
                        clean_lines = [l for l in lines if l]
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
    """OCR fallback 0-token bằng Tesseract cho các file DOCX chỉ chứa ảnh scan hoặc hỗn hợp ít chữ nhiều ảnh."""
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
                    pct = 26 + int((idx_b / total_b) * 20)
                    progress_cb(min(48, pct), f"ocr_docx_image_{idx_b}_{total_b}")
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
