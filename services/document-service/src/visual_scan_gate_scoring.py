# -*- coding: utf-8 -*-
"""CPU visual anomaly scoring & PDF/DOCX OCR preflight profiler."""

from __future__ import annotations

import io
import logging
import os
import re
import statistics
import zipfile
from typing import Any, Dict, List, Optional, Tuple

try:
    import fitz
except ImportError:  # pragma: no cover
    fitz = None
try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None
try:
    from .font_engine import UniversalFontEngine
    from .metadata_extractor import _heuristic_extract_metadata, is_valid_university
    from .policy_config import get_moderation_policy
    from .vietnamese_lexical_scorer import VietnameseLexicalScorer
except ImportError:
    try:
        from font_engine import UniversalFontEngine
    except ImportError:  # pragma: no cover
        UniversalFontEngine = None
    from metadata_extractor import _heuristic_extract_metadata, is_valid_university
    try:
        from policy_config import get_moderation_policy
    except ImportError:  # pragma: no cover
        get_moderation_policy = None  # type: ignore[assignment]
    from vietnamese_lexical_scorer import VietnameseLexicalScorer

logger = logging.getLogger("document-service.visual_scan_gate")
MAX_OCR_REQUIRED_PAGES = int(os.getenv("MAX_OCR_REQUIRED_PAGES", "300"))
CONFIRM_OCR_THRESHOLD_PAGES = int(os.getenv("CONFIRM_OCR_THRESHOLD_PAGES", "10"))
_LEGACY_VN_RE = re.compile(r"[§µ¶¸¹ËÌÎÏÑÒÓÔÖÝØÜÞßãåæçèéêëìíîïñòóôõö÷øùúûüýþ®−¿]")


def _safe_get_moderation_policy() -> Dict[str, Any]:
    if callable(get_moderation_policy):
        try:
            pol = get_moderation_policy()
            if isinstance(pol, dict):
                return pol
        except Exception:
            pass
    return {}


def score_pil_image_visual_features(img: Any) -> Dict[str, float]:
    """
    Tính 4 đặc trưng ảnh siêu nhẹ trên Pillow Image đã thu nhỏ:
    - paper_white_ratio: tỷ lệ pixel nền giấy sáng ít màu
    - dark_fill_ratio: tỷ lệ pixel mảng đen/tối đậm (screentone manga / nền tối)
    - color_sat_ratio: tỷ lệ pixel có độ bão hòa màu rõ (webtoon / ảnh chụp màu / 18+)
    - text_band_transitions: số lần chuyển nhịp dòng mực đen <-> khe giấy trắng theo chiều dọc
    """
    if img is None:
        return {
            "paper_white_ratio": 0.75,
            "dark_fill_ratio": 0.08,
            "color_sat_ratio": 0.02,
            "text_band_transitions": 28.0,
        }
    rgb = None
    small = None
    try:
        rgb = img if getattr(img, "mode", None) == "RGB" else img.convert("RGB")
        w, h = rgb.size
        target_w = min(160, max(64, w))
        target_h = min(220, max(80, int(h * (target_w / max(1, w)))))
        small = rgb.resize((target_w, target_h))
        raw = small.tobytes()
    finally:
        if small is not None:
            try:
                small.close()
            except Exception:
                pass
        if rgb is not None and rgb is not img:
            try:
                rgb.close()
            except Exception:
                pass
    total_px = max(1, target_w * target_h)

    white_px = 0
    dark_px = 0
    color_px = 0
    row_dark_counts = [0] * target_h

    stride = target_w * 3
    for y in range(target_h):
        row_off = y * stride
        dark_in_row = 0
        for x_off in range(row_off, row_off + stride, 3):
            r = raw[x_off]
            g = raw[x_off + 1]
            b = raw[x_off + 2]
            mx = r if r >= g else g
            if b > mx:
                mx = b
            mn = r if r <= g else g
            if b < mn:
                mn = b
            sat = mx - mn
            lum = (r * 77 + g * 150 + b * 29) >> 8
            if sat >= 48 and mx >= 60:
                color_px += 1
            if lum >= 202 and sat <= 34:
                white_px += 1
            elif lum <= 75:
                dark_px += 1
            if lum <= 145:
                dark_in_row += 1
        row_dark_counts[y] = dark_in_row

    transitions = 0
    in_ink_band = False
    ink_th = max(2, int(target_w * 0.045))
    gap_th = max(1, int(target_w * 0.015))
    for cnt in row_dark_counts:
        if not in_ink_band and cnt >= ink_th:
            in_ink_band = True
            transitions += 1
        elif in_ink_band and cnt <= gap_th:
            in_ink_band = False

    return {
        "paper_white_ratio": round(white_px / total_px, 4),
        "dark_fill_ratio": round(dark_px / total_px, 4),
        "color_sat_ratio": round(color_px / total_px, 4),
        "text_band_transitions": float(transitions),
    }


def is_visually_suspect_page(feats: Dict[str, float]) -> bool:
    """Trang ảnh sạch nền trắng (slide/PDF Word có khung viền trắng) không bị tính là trang nghi vấn ảnh."""
    if not feats:
        return False
    return bool(
        float(feats.get("paper_white_ratio", 1.0)) < 0.80
        or float(feats.get("color_sat_ratio", 0.0)) >= 0.08
        or float(feats.get("dark_fill_ratio", 0.0)) >= 0.14
    )


def _rank_visual_anomalies(page_metrics: List[Tuple[int, Dict[str, float]]]) -> List[Tuple[float, int]]:
    """Kết hợp điểm nghi vấn nội tại (tranh/ảnh) + độ lệch Outlier so với trung vị toàn sách."""
    if not page_metrics:
        return []
    whites = [m["paper_white_ratio"] for _, m in page_metrics]
    darks = [m["dark_fill_ratio"] for _, m in page_metrics]
    colors = [m["color_sat_ratio"] for _, m in page_metrics]
    bands = [m["text_band_transitions"] for _, m in page_metrics]

    med_white = statistics.median(whites)
    med_dark = statistics.median(darks)
    med_color = statistics.median(colors)
    med_band = max(1.0, statistics.median(bands))

    ranked: List[Tuple[float, int]] = []
    for p_idx, m in page_metrics:
        band_norm_diff = abs(m["text_band_transitions"] - med_band) / max(15.0, med_band)
        outlier_dist = (
            abs(m["paper_white_ratio"] - med_white) * 1.6
            + abs(m["color_sat_ratio"] - med_color) * 2.3
            + abs(m["dark_fill_ratio"] - med_dark) * 1.6
            + min(1.2, band_norm_diff) * 0.9
        )
        low_text_rhythm = 0.85 if m["text_band_transitions"] < 9 else (0.35 if m["text_band_transitions"] < 15 else 0.0)
        intrinsic = (
            max(0.0, 0.72 - m["paper_white_ratio"]) * 1.45
            + m["color_sat_ratio"] * 1.85
            + max(0.0, m["dark_fill_ratio"] - 0.16) * 1.55
            + low_text_rhythm
        )
        total_score = round(intrinsic + outlier_dist * 1.35, 4)
        ranked.append((total_score, p_idx))

    ranked.sort(key=lambda item: (-item[0], item[1]))
    return ranked


def estimate_ocr_duration(ocr_pages: int, queue_ahead: int = 0) -> Dict[str, Any]:
    """Ước tính thời gian chạy Tesseract thực tế trên 1 nhân CPU (2-vCPU server isolation)."""
    pages = max(1, int(ocr_pages))
    min_sec = int(round(pages * 1.35 + 12 + queue_ahead * 180))
    max_sec = int(round(pages * 2.65 + 25 + queue_ahead * 300))
    min_min = max(1, (min_sec + 44) // 60)
    max_min = max(min_min + 1, (max_sec + 59) // 60)
    if max_sec <= 75 and queue_ahead == 0:
        label_vi = "khoảng dưới 1–2 phút"
    else:
        label_vi = f"khoảng {min_min}–{max_min} phút"
    return {
        "estimatedMinSeconds": min_sec,
        "estimatedMaxSeconds": max_sec,
        "estimatedMinMinutes": min_min,
        "estimatedMaxMinutes": max_min,
        "queueAhead": int(max(0, queue_ahead)),
        "estimatedLabelVi": label_vi,
    }



def extract_docx_media_profile(
    file_bytes: Optional[bytes] = None,
    text_chars: int = 0,
    max_ocr_limit: Optional[int] = None,
    file_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Quét toàn bộ `word/media/*` trong DOCX để chống lỗ hổng chèn 1 dòng chữ giáo trình + hàng chục ảnh Manga/18+,
    đồng thời mở đường cho DOCX toàn ảnh chụp trang sách đi qua kiểm duyệt Vision & OCR.
    """
    mod_pol = _safe_get_moderation_policy()
    eff_limit = int(
        max_ocr_limit
        if max_ocr_limit is not None
        else mod_pol.get("max_ocr_pages_per_doc", MAX_OCR_REQUIRED_PAGES)
    )
    out: Dict[str, Any] = {
        "hasAnyImages": False,
        "largeImageCount": 0,
        "exceedsOcrPageLimit": False,
        "suspectedVisualHeavy": False,
        "thumbnailsJpeg": [],
    }
    has_disk = bool(file_path and os.path.exists(file_path))
    if not has_disk and (not file_bytes or not file_bytes.startswith(b"PK\x03\x04")):
        return out

    allowed_exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
    scored_imgs: List[Tuple[int, Dict[str, float], bytes]] = []
    large_cnt = 0
    processed_media = 0

    try:
        zip_src: Any = file_path if has_disk else io.BytesIO(file_bytes or b"")
        with zipfile.ZipFile(zip_src) as zf:
            for info in zf.infolist():
                low_name = (info.filename or "").lower()
                if not low_name.startswith("word/media/"):
                    continue
                _, ext = os.path.splitext(low_name)
                if ext not in allowed_exts or info.file_size < 6 * 1024 or info.file_size > 15 * 1024 * 1024:
                    continue
                out["hasAnyImages"] = True
                if processed_media >= 320:
                    continue
                processed_media += 1
                blob = zf.read(info.filename)
                if Image is None:
                    if len(blob) >= 18 * 1024:
                        large_cnt += 1
                    continue
                rgb = None
                try:
                    with Image.open(io.BytesIO(blob)) as im:
                        w, h = im.size
                        if w < 180 or h < 180 or (w * h) < 45_000:
                            continue
                        large_cnt += 1
                        rgb = im.convert("RGB")
                    feats = score_pil_image_visual_features(rgb)
                    rgb.thumbnail((900, 900))
                    j_buf = io.BytesIO()
                    rgb.save(j_buf, format="JPEG", quality=76)
                    scored_imgs.append((processed_media - 1, feats, j_buf.getvalue()))
                except Exception:
                    continue
                finally:
                    if rgb is not None:
                        try:
                            rgb.close()
                        except Exception:
                            pass
    except Exception:
        return out

    if not out["hasAnyImages"]:
        return out

    out["largeImageCount"] = large_cnt
    is_low_text_docx = text_chars < max(350, large_cnt * 140)
    if is_low_text_docx and large_cnt > eff_limit:
        out["exceedsOcrPageLimit"] = True
        return out

    # DOCX có >= 3 ảnh lớn mà ít chữ (hoặc >= 8 ảnh lớn bất kỳ) -> bắt buộc kiểm tra ảnh qua Vision
    if large_cnt >= 3 and (text_chars < large_cnt * 200 or large_cnt >= 8):
        out["suspectedVisualHeavy"] = True
    elif text_chars < 50 and large_cnt >= 1:
        out["suspectedVisualHeavy"] = True

    if scored_imgs:
        ranked = _rank_visual_anomalies([(i, f) for i, f, _ in scored_imgs])
        by_idx = {i: jb for i, _, jb in scored_imgs}
        picked: List[int] = [scored_imgs[0][0]]
        for _, r_idx in ranked[:3]:
            if r_idx not in picked:
                picked.append(r_idx)
        if len(scored_imgs) >= 3 and scored_imgs[-1][0] not in picked:
            picked.append(scored_imgs[-1][0])
        out["thumbnailsJpeg"] = [by_idx[i] for i in picked[:4] if i in by_idx]

    return out

