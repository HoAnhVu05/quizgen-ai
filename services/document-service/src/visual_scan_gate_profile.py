# -*- coding: utf-8 -*-
"""PDF visual/OCR preflight profile extraction for visual_scan_gate."""

from __future__ import annotations

import io
import logging
import os
import re
import statistics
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
    from .vietnamese_lexical_scorer import VietnameseLexicalScorer
    from .visual_scan_gate_scoring import (
        CONFIRM_OCR_THRESHOLD_PAGES,
        MAX_OCR_REQUIRED_PAGES,
        _LEGACY_VN_RE,
        _rank_visual_anomalies,
        _safe_get_moderation_policy,
        estimate_ocr_duration,
        is_visually_suspect_page,
        score_pil_image_visual_features,
    )
except ImportError:
    try:
        from font_engine import UniversalFontEngine
    except ImportError:  # pragma: no cover
        UniversalFontEngine = None
    from metadata_extractor import _heuristic_extract_metadata, is_valid_university
    from vietnamese_lexical_scorer import VietnameseLexicalScorer
    from visual_scan_gate_scoring import (
        CONFIRM_OCR_THRESHOLD_PAGES,
        MAX_OCR_REQUIRED_PAGES,
        _LEGACY_VN_RE,
        _rank_visual_anomalies,
        _safe_get_moderation_policy,
        estimate_ocr_duration,
        is_visually_suspect_page,
        score_pil_image_visual_features,
    )

logger = logging.getLogger("document-service.visual_scan_gate")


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

