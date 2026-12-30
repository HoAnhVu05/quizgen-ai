# -*- coding: utf-8 -*-
"""Low-level Tesseract & Gemini Vision OCR primitives for DocumentParser."""

import io
import logging
import os
import re
import shutil
from typing import Any, Callable, List, Optional

logger = logging.getLogger("document-service.ocr")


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
    """Chạy Tesseract nội bộ (0 token) theo 2 lượt: DPI 150 trực tiếp, dự phòng DPI 220 + Pillow."""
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
            if pass1_chars >= 20 and score[1] <= 0.55 and int(score[0]) < 8:
                return best_lines
    except Exception:
        pass

    if not best_lines or pass1_chars < 20 or best_score[1] > 0.55 or int(best_score[0]) >= 8:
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


def _split_ocr_pages(raw_txt: str, page_nums: List[int]) -> dict:
    """Parse ===PAGE N=== markers from Vision output back to {page_number: text}."""
    results = {}
    pattern = re.compile(r"===\s*PAGE\s+(\d+)\s*===", re.IGNORECASE)
    matches = list(pattern.finditer(raw_txt))
    if not matches:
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


def _resolve_ocr_time_budget(max_seconds: Optional[float] = None) -> float:
    raw = max_seconds if max_seconds is not None else os.getenv("OCR_MAX_SECONDS_PER_DOC", "240")
    try:
        return float(raw)
    except Exception:
        return 240.0
