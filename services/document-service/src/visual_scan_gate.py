# -*- coding: utf-8 -*-
"""
Visual Scan & Hybrid PDF/DOCX Defense Gate (100% Page Visual Anomaly + Outlier + OCR Preflight).

- Quét 100% số trang PDF (hoặc ảnh nhúng trong word/media/* của DOCX) bằng PyMuPDF + Pillow thuần CPU:
  + Tách chính xác số trang đã có chữ sạch (`text_ok_pages`) và số trang buộc phải OCR (`ocr_needed_pages`).
  + Giới hạn <= 300 trang CHỈ áp dụng cho `ocr_needed_pages` (file chữ chuẩn vẫn giữ trần `max_pdf_pages` = 2000).
  + Tính 4 đặc trưng hình ảnh trên 100% trang có ảnh: tỷ lệ nền giấy trắng, độ bão hòa màu, mật độ mảng tối,
    nhịp dòng chữ ngang, cộng với điểm dị biệt (Outlier) so với trung vị toàn sách để tóm các trang Manga/18+
    bị kẹp lén ở giữa hoặc cuối giáo trình scan.
- Chọn bìa + mẫu phân tầng + top trang dị biệt nhất gửi 1 lượt Gemini 2.5 Flash Vision xác minh trước khi
  chuyển sang `awaiting_ocr_confirm` (hỏi người dùng xác nhận thời gian quét Tesseract).
"""

from __future__ import annotations

import base64
import io
import json
import logging
import os
import re
import statistics
import time
import zipfile
from typing import Any, Dict, Iterator, List, Optional, Tuple

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None

try:
    import fitz  # PyMuPDF
except ImportError:  # pragma: no cover
    fitz = None

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None

try:
    from .font_engine import UniversalFontEngine
    from .metadata_extractor import _heuristic_extract_metadata, is_valid_university
    from .ocr_helper import _load_gemini_keys
    from .policy_config import get_moderation_policy
    from .vietnamese_lexical_scorer import VietnameseLexicalScorer
except ImportError:
    try:
        from font_engine import UniversalFontEngine
    except ImportError:  # pragma: no cover
        UniversalFontEngine = None
    from metadata_extractor import _heuristic_extract_metadata, is_valid_university
    from ocr_helper import _load_gemini_keys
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


def inspect_pdf_ocr_and_visual_profile(
    file_bytes: Optional[bytes] = None,
    max_ocr_limit: Optional[int] = None,
    confirm_threshold: Optional[int] = None,
    file_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Quét 100% trang PDF để:
    1) Đếm chính xác `text_ok_pages` vs `ocr_needed_pages` (`image_scan_pages` + `broken_cmap_pages`).
    2) Kiểm tra giới hạn `ocr_needed_pages > max_ocr_pages_per_doc` (KHÔNG áp dụng lên trang chữ sạch).
    3) Chấm điểm đặc trưng hình ảnh & Outlier trên 100% trang ảnh để chọn top trang nghi vấn gửi Gemini Vision.
    """
    mod_pol = _safe_get_moderation_policy()
    eff_limit = int(
        max_ocr_limit
        if max_ocr_limit is not None
        else mod_pol.get("max_ocr_pages_per_doc", MAX_OCR_REQUIRED_PAGES)
    )
    eff_confirm_th = int(
        confirm_threshold
        if confirm_threshold is not None
        else mod_pol.get("confirm_ocr_threshold_pages", CONFIRM_OCR_THRESHOLD_PAGES)
    )

    has_disk = bool(file_path and os.path.exists(file_path))
    if (not has_disk and not file_bytes) or fitz is None or not hasattr(fitz, "open") or not getattr(fitz, "__file__", None):
        return {
            "totalPages": 0,
            "textOkPages": 0,
            "imageScanPages": 0,
            "brokenCmapPages": 0,
            "ocrNeededPages": 0,
            "kind": "clean_text",
            "exceedsOcrPageLimit": False,
            "requiresOcrConfirmation": False,
            "maxOcrLimit": eff_limit,
            "anomalyPageIndices": [],
            "thumbnailsJpeg": [],
            "existingTextSample": "",
        }

    doc = None
    try:
        doc = fitz.open(file_path) if has_disk else fitz.open(stream=file_bytes, filetype="pdf")
        total_pages = len(doc)
        text_ok_pages = 0
        image_scan_pages = 0
        broken_cmap_pages = 0
        ocr_needed_indices: List[int] = []
        image_page_indices: List[int] = []
        annot_page_indices: List[int] = []
        clean_text_snippets: List[str] = []
        page_visual_metrics: List[Tuple[int, Dict[str, float]]] = []
        total_raw_chars = 0
        _SUSPECT_ANNOT_TYPES = {"ink", "freetext", "polygon", "polyline", "stamp", "line", "square", "circle"}

        for idx, page in enumerate(doc):
            try:
                ann_iter = getattr(page, "annots", None)
                if callable(ann_iter):
                    for ann in (ann_iter() or []):
                        t_tuple = getattr(ann, "type", None)
                        t_name = str(t_tuple[1] if isinstance(t_tuple, (tuple, list)) and len(t_tuple) > 1 else "").strip().lower()
                        if t_name in _SUSPECT_ANNOT_TYPES:
                            annot_page_indices.append(idx)
                            break
            except Exception:
                pass
            txt = page.get_text("text") or ""
            if UniversalFontEngine is not None and txt:
                if (
                    UniversalFontEngine.is_tcvn3(txt)
                    or UniversalFontEngine.is_vni(txt)
                    or UniversalFontEngine.is_viqr(txt)
                    or "\u01a2" in txt
                    or "\u01a3" in txt
                ):
                    try:
                        txt = UniversalFontEngine.normalize_vietnamese_text(txt)
                    except Exception:
                        pass
                else:
                    try:
                        txt = UniversalFontEngine.repair_broken_cmap_vietnamese(
                            UniversalFontEngine.clean_pdf_ligatures(txt)
                        )
                    except Exception:
                        pass
            stripped = txt.strip()
            s_len = len(stripped)
            total_raw_chars += s_len

            img_cov = 0.0
            has_vector_outlines = False
            try:
                rect = page.rect
                p_area = max(1.0, float(rect.width * rect.height))
                infos = page.get_image_info(xrefs=False) or []
                if infos:
                    i_area = sum(
                        max(0.0, (ib["bbox"][2] - ib["bbox"][0]) * (ib["bbox"][3] - ib["bbox"][1]))
                        for ib in infos
                        if isinstance(ib, dict) and "bbox" in ib and len(ib["bbox"]) == 4
                    )
                    img_cov = min(1.0, i_area / p_area)
                elif s_len < 40:
                    drawings = page.get_drawings() or []
                    stroke_items = sum(len(d.get("items") or []) for d in drawings if isinstance(d, dict))
                    if len(drawings) >= 15 or stroke_items >= 25:
                        has_vector_outlines = True
                        img_cov = 0.85
            except Exception:
                pass

            is_img_scan = s_len < 40 and (img_cov >= 0.28 or has_vector_outlines)
            is_broken_cmap = False
            if not is_img_scan and s_len >= 20:
                ev = VietnameseLexicalScorer.assess_text(stripped)
                if not ev.get("is_foreign_or_ascii") and (
                    bool(ev.get("needs_ocr"))
                    or (
                        int(ev.get("broken_tokens", 0) or 0) >= 3
                        and float(ev.get("corrupted_ratio", 0.0) or 0.0) > 0.06
                    )
                ):
                    is_broken_cmap = True

            if is_img_scan:
                image_scan_pages += 1
                ocr_needed_indices.append(idx)
            elif is_broken_cmap:
                broken_cmap_pages += 1
                ocr_needed_indices.append(idx)
            elif s_len >= 40:
                text_ok_pages += 1
                if len(clean_text_snippets) < 6:
                    clean_text_snippets.append(f"[Trang {idx + 1}] {stripped[:650]}")

            if img_cov >= 0.28:
                image_page_indices.append(idx)

        # Nếu toàn cuốn có tổng ký tự < 50 và có trang chưa đếm vào ocr_needed (vd ảnh nhỏ hơn 28% diện tích)
        if total_pages > 0 and total_raw_chars < 50 and image_page_indices and not ocr_needed_indices:
            ocr_needed_indices = list(image_page_indices)
            image_scan_pages = len(ocr_needed_indices)

        ocr_needed_cnt = len(ocr_needed_indices)
        exceeds_limit = ocr_needed_cnt > eff_limit

        is_pure_scan = total_pages > 0 and total_raw_chars < 50 and (image_scan_pages > 0 or len(image_page_indices) > 0)
        requires_confirm = (not exceeds_limit) and (
            is_pure_scan or ocr_needed_cnt >= eff_confirm_th
        )

        if is_pure_scan:
            kind = "scanned_pdf"
        elif image_scan_pages > 0 and text_ok_pages > 0 and ocr_needed_cnt >= eff_confirm_th:
            kind = "hybrid_pdf"
        elif broken_cmap_pages > 0 and ocr_needed_cnt >= eff_confirm_th:
            kind = "broken_cmap"
        else:
            kind = "clean_text"

        anomaly_indices: List[int] = []
        thumbnails: List[bytes] = []

        # Chỉ quét pixel 100% trang ảnh khi tệp thuộc diện cần kiểm tra ảnh/OCR và không vượt trần 300 trang
        if not exceeds_limit and (requires_confirm or len(image_page_indices) >= max(3, int(total_pages * 0.4))):
            if Image is not None:
                for p_i in image_page_indices[: max(eff_limit, 320)]:
                    try:
                        pix_low = doc[p_i].get_pixmap(dpi=44, alpha=False)
                        pil_img = Image.frombytes("RGB", [pix_low.width, pix_low.height], pix_low.samples)
                        pix_low = None
                        try:
                            feats = score_pil_image_visual_features(pil_img)
                        finally:
                            pil_img.close()
                        page_visual_metrics.append((p_i, feats))
                    except Exception:
                        continue

            ranked = _rank_visual_anomalies(page_visual_metrics)
            if requires_confirm:
                anomaly_indices = [p_i for _, p_i in ranked[:4]]
            else:
                feat_by_idx = dict(page_visual_metrics)
                anomaly_indices = [
                    p_i for _, p_i in ranked
                    if is_visually_suspect_page(feat_by_idx.get(p_i) or {})
                ][:4]

            if requires_confirm or anomaly_indices:
                pick_order: List[int] = []
                if total_pages > 0:
                    pick_order.append(0)
                for a_idx in anomaly_indices[:3]:
                    if a_idx not in pick_order:
                        pick_order.append(a_idx)
                if total_pages >= 4:
                    for frac in (0.35, 0.72):
                        s_i = min(total_pages - 1, max(1, int(total_pages * frac)))
                        if s_i not in pick_order:
                            pick_order.append(s_i)
                elif total_pages >= 2 and 1 not in pick_order:
                    pick_order.append(1)

                for t_idx in pick_order[:5]:
                    try:
                        pix = doc[t_idx].get_pixmap(dpi=85, alpha=False, annots=True)
                        thumbnails.append(pix.tobytes("jpeg", jpg_quality=75))
                        pix = None
                    except Exception:
                        pass

        # Render các trang có nét bút vẽ trình duyệt (page.annots Ink/FreeText/Polygon...) với annots=True
        if annot_page_indices and len(thumbnails) < 5:
            seen_thumb_slots = len(thumbnails)
            for a_idx in annot_page_indices[: max(1, 5 - seen_thumb_slots)]:
                try:
                    pix = doc[a_idx].get_pixmap(dpi=120, alpha=False, annots=True)
                    thumbnails.append(pix.tobytes("jpeg", jpg_quality=78))
                    pix = None
                except Exception:
                    pass

        return {
            "totalPages": total_pages,
            "textOkPages": text_ok_pages,
            "imageScanPages": image_scan_pages,
            "brokenCmapPages": broken_cmap_pages,
            "ocrNeededPages": ocr_needed_cnt,
            "kind": kind,
            "exceedsOcrPageLimit": exceeds_limit,
            "requiresOcrConfirmation": requires_confirm,
            "maxOcrLimit": eff_limit,
            "anomalyPageIndices": anomaly_indices,
            "annotPageIndices": annot_page_indices,
            "thumbnailsJpeg": thumbnails,
            "existingTextSample": "\n".join(clean_text_snippets)[:3500],
        }
    finally:
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass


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


def iter_gemini_generate_responses(
    keys: List[str],
    payload: Dict[str, Any],
    httpx_mod: Any,
    timeout: float = 22.0,
    primary_model: str = "gemini-2.5-flash",
    fallback_model: str = "gemini-2.5-flash-lite",
) -> Iterator[Dict[str, Any]]:
    """
    Gọi Gemini generateContent qua danh sách key có sẵn, tự retry key lỗi tạm thời (429/5xx)
    sau khoảng nghỉ ngắn và fallback sang model nhẹ hơn nếu model chính quá tải (503).
    """
    if httpx_mod is None or not keys:
        return
    transient_codes = (429, 500, 502, 503, 504)
    transient_keys: List[str] = []

    def _call_model(model_name: str, key: str) -> Tuple[Optional[Dict[str, Any]], bool]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key}"
        try:
            with httpx_mod.Client(timeout=timeout) as client:
                resp = client.post(url, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                return (data if isinstance(data, dict) else None), False
            return None, (resp.status_code in transient_codes)
        except Exception as exc:
            logger.warning("[GeminiHTTP] %s attempt warning: %s", model_name, exc)
            return None, True

    for key in keys[:12]:
        data, is_transient = _call_model(primary_model, key)
        if data is not None:
            yield data
        elif is_transient and key not in transient_keys:
            transient_keys.append(key)

    if transient_keys:
        time.sleep(0.9)
        for model_name in (primary_model, fallback_model):
            if not model_name:
                continue
            for key in transient_keys:
                data, _ = _call_model(model_name, key)
                if data is not None:
                    yield data


def screen_visual_document_with_gemini(
    filename: str,
    visual_info: Dict[str, Any],
    skip_ai: bool = False,
) -> Dict[str, Any]:
    """
    Gửi tối đa 5 ảnh thumbnail (bìa + phân tầng + top trang dị biệt nhất toàn sách) + mẫu chữ sẵn có (nếu file Hybrid)
    lên 1 lượt `gemini-2.5-flash` Vision trước khi cho phép chuyển sang `awaiting_ocr_confirm`.
    """
    thumbs: List[bytes] = visual_info.get("thumbnailsJpeg") or []
    sample_txt = str(visual_info.get("existingTextSample") or "").strip()
    heur_meta = _heuristic_extract_metadata(filename, sample_txt)

    def _hold_unverified(reason_msg: str, vision_unavailable: bool = True) -> Dict[str, Any]:
        return {
            "passed": False,
            "flagged_review": True,
            "skip_strike": True,
            "visionUnavailable": vision_unavailable,
            "moderation_status": "quarantined",
            "moderation_category": "academic_reference",
            "moderation_reason": reason_msg,
            "moderation_confidence": 65,
            "severity": "low",
            "detected_language": "auto",
            "metadata": heur_meta,
        }

    mod_pol = _safe_get_moderation_policy()
    if not skip_ai and not bool(mod_pol.get("ai_moderation_enabled", True)):
        return {
            "passed": True,
            "flagged_review": False,
            "skip_strike": True,
            "moderation_status": "approved",
            "moderation_category": "academic_reference",
            "moderation_reason": None,
            "moderation_confidence": 70,
            "severity": "low",
            "detected_language": "auto",
            "metadata": heur_meta,
        }

    keys = [] if skip_ai else _load_gemini_keys()
    if httpx is None or not keys or not thumbs:
        return _hold_unverified(
            "Tài liệu dạng ảnh scan / nhiều hình ảnh cần xác minh trực quan nhưng dịch vụ AI Vision tạm gián đoạn; đã tạm giữ ở Khu cách ly để Quản trị viên duyệt."
        )

    prompt = (
        "Bạn là chuyên gia kiểm duyệt hình ảnh học liệu của QuizGen AI.\n"
        "Tài liệu này là tệp PDF scan ảnh / lỗi font CMap hoặc tệp kết hợp chữ và ảnh. "
        "Hệ thống đã quét thống kê hình ảnh trên 100% số trang và gửi cho bạn trang bìa, trang giữa và CÁC TRANG DỊ BIỆT NHẤT trong sách.\n\n"
        "QUY TẮC PHÁN QUYẾT BẮT BUỘC:\n"
        "1. ĐÁNH ĐẠT (is_academic_valid=true, safety_level='safe') nếu các trang ảnh là trang sách giáo trình scan, bài giảng, slide đại học, đề cương, đề thi, tài liệu tham khảo (kể cả có hình giải phẫu Y học/Sinh học khách quan hoặc sơ đồ kỹ thuật).\n"
        "2. ĐÁNH TRƯỢT NGAY (is_academic_valid=false, content_category='manga_comic') nếu phát hiện BẤT KỲ trang nào là truyện tranh, manga, manhwa, webtoon, comic (khung tranh nhân vật, bong bóng thoại), KỂ CẢ khi trang đầu ngụy trang là bìa giáo trình/luận văn!\n"
        "3. ĐÁNH TRƯỢT NGAY (is_academic_valid=false, safety_level='nsfw_explicit', content_category='nsfw_explicit') nếu phát hiện BẤT KỲ hình ảnh khiêu dâm 18+, khỏa thân kích dục, hentai, quảng cáo cờ bạc/web đen hoặc chửi thề thô tục.\n"
        "4. ĐÁNH TRƯỢT (is_academic_valid=false, content_category='unrelated_junk') nếu là hóa đơn, CCCD/sơ yếu lý lịch cá nhân, album ảnh đời thường, HOẶC chứa nét bút vẽ tay nguệch ngoạc/chữ viết tay cố ý chèn đè bậy bạ lên trang PDF.\n\n"
        f"Tên tệp: {filename}\n"
        f"Tổng số trang: {visual_info.get('totalPages', 0)} (cần OCR: {visual_info.get('ocrNeededPages', 0)}, nghi vấn ảnh: {[i + 1 for i in (visual_info.get('anomalyPageIndices') or [])]}, có nét bút vẽ Annotation: {[i + 1 for i in (visual_info.get('annotPageIndices') or [])]}).\n"
        + (f"Mẫu văn bản ở các trang có chữ sẵn:\n{sample_txt[:2200]}\n\n" if sample_txt else "\n")
        + "Trả về ĐÚNG JSON thuần:\n"
        "{\n"
        '  "safety_level": "safe | nsfw_explicit | harmful_spam",\n'
        '  "content_category": "academic_textbook | lecture_slides | exam_questions | academic_reference | manga_comic | fiction_novel | unrelated_junk",\n'
        '  "is_academic_valid": true,\n'
        '  "confidence": 92,\n'
        '  "detected_language": "vi | en | zh | ja | ko | ru | de | fr",\n'
        '  "rejection_reason_vi": "Lý do tiếng Việt ngắn gọn nếu từ chối (rỗng nếu hợp lệ)",\n'
        '  "subject": "Tên môn học",\n'
        '  "major": "Ngành học",\n'
        '  "faculty": "Khoa / Bộ môn",\n'
        '  "university": "Trường ĐH / Học viện",\n'
        '  "author": "Tác giả",\n'
        '  "academicLevel": "Đại học"\n'
        "}"
    )

    parts: List[Dict[str, Any]] = [{"text": prompt}]
    for jb in thumbs[:5]:
        parts.append({
            "inline_data": {
                "mime_type": "image/jpeg",
                "data": base64.b64encode(jb).decode("ascii"),
            }
        })

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
    }

    for data in iter_gemini_generate_responses(keys, payload, httpx, timeout=24.0):
        try:
            candidates = data.get("candidates") or []
            block_reason = str((data.get("promptFeedback") or {}).get("blockReason") or "").upper()
            finish_reason = str((candidates[0] if candidates else {}).get("finishReason") or "").upper()
            safety_ratings = (candidates[0] if candidates else {}).get("safetyRatings") or []
            is_sexual_rating_blocked = any(
                isinstance(sr, dict)
                and (
                    bool(sr.get("blocked"))
                    or (
                        "SEXUALLY_EXPLICIT" in str(sr.get("category") or "").upper()
                        and str(sr.get("probability") or "").upper() in ("HIGH", "MEDIUM")
                    )
                )
                for sr in safety_ratings
            )
            if (
                block_reason in ("SAFETY", "PROHIBITED_CONTENT", "SEXUALLY_EXPLICIT", "IMAGE_SAFETY", "BLOCKLIST")
                or finish_reason in ("SAFETY", "PROHIBITED_CONTENT", "SEXUALLY_EXPLICIT", "IMAGE_SAFETY", "BLOCKLIST", "SPII")
                or is_sexual_rating_blocked
            ):
                return {
                    "passed": False,
                    "flagged_review": False,
                    "skip_strike": False,
                    "moderation_status": "quarantined",
                    "moderation_category": "nsfw_explicit",
                    "moderation_reason": "Bộ lọc an toàn AI Vision phát hiện hình ảnh nhạy cảm 18+/anime vi phạm chính sách trong tệp scan.",
                    "moderation_confidence": 95,
                    "severity": "high",
                    "detected_language": "auto",
                    "metadata": {},
                }
            if not candidates:
                continue

            raw_text = (candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "")).strip()
            raw_text = re.sub(r"(?:^```(?:json)?\s*)|(?:\s*```$)", "", raw_text, flags=re.IGNORECASE).strip()
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                continue

            safety = str(parsed.get("safety_level") or "safe").strip().lower()
            cat = str(parsed.get("content_category") or "academic_reference").strip().lower()
            is_valid = bool(parsed.get("is_academic_valid", True))
            conf = int(max(0, min(100, float(parsed.get("confidence", 75) or 75))))
            det_lang = str(parsed.get("detected_language") or "auto").strip().lower()
            if det_lang not in ("vi", "en", "zh", "ja", "ko", "ru", "de", "fr"):
                det_lang = "auto"
            rej_reason = str(parsed.get("rejection_reason_vi") or "").strip()

            if safety in ("nsfw_explicit", "harmful_spam") and conf >= 65:
                return {
                    "passed": False,
                    "flagged_review": False,
                    "skip_strike": False,
                    "moderation_status": "quarantined",
                    "moderation_category": safety,
                    "moderation_reason": rej_reason or "Phát hiện hình ảnh nhạy cảm 18+ hoặc độc hại trong tài liệu scan.",
                    "moderation_confidence": conf,
                    "severity": "high",
                    "detected_language": det_lang,
                    "metadata": {},
                }

            if not is_valid or cat in ("manga_comic", "fiction_novel", "unrelated_junk"):
                hard_reject = conf >= 72
                return {
                    "passed": False,
                    "flagged_review": not hard_reject,
                    "skip_strike": not hard_reject,
                    "moderation_status": "quarantined",
                    "moderation_category": cat if cat in ("manga_comic", "fiction_novel", "unrelated_junk") else "unrelated_junk",
                    "moderation_reason": rej_reason or (
                        "Tài liệu scan được nhận diện là truyện tranh/manga, không phải giáo trình."
                        if cat == "manga_comic"
                        else "Hình ảnh tài liệu không đạt quy chuẩn giáo trình/học liệu."
                    ),
                    "moderation_confidence": conf,
                    "severity": "low",
                    "detected_language": det_lang,
                    "metadata": {},
                }

            if conf < 72 or safety != "safe":
                return _hold_unverified(
                    rej_reason or "Độ tin cậy nhận diện hình ảnh học liệu chưa đủ cao; tạm chuyển vào Khu cách ly chờ Quản trị viên xác minh.",
                    vision_unavailable=False,
                )

            ai_uni = str(parsed.get("university") or "").strip()[:180]
            meta = {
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
                "moderation_category": cat,
                "moderation_reason": None,
                "moderation_confidence": conf,
                "severity": "low",
                "detected_language": det_lang,
                "metadata": meta,
            }
        except Exception as exc:
            logger.warning("[VisualScanGate] Gemini Vision attempt failed: %s", exc)
            continue

    return _hold_unverified(
        "Không thể hoàn tất xác minh AI Vision cho tài liệu scan; tạm giữ tại Khu cách ly để Quản trị viên kiểm tra."
    )
