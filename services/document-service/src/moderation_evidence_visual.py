# -*- coding: utf-8 -*-
"""On-demand visual evidence extractor & PDF scan page renderer for moderation modal."""

from __future__ import annotations

import base64
import io
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("document-service.moderation_evidence_visual")

_ORIGIN_PAGE_RE = re.compile(r"(?:^|[/\\_.-])(?:page|trang|p)[_-]?(\d+)(?:$|[/\\_.-])", re.IGNORECASE)
_SUSPECT_THRESHOLD = 0.35
_ONNX_UNAVAILABLE_NOTE = "Ảnh nghi vấn trích xuất đối chiếu — cần mở tệp gốc để kiểm chứng"


def _encode_jpeg_bytes(raw_bytes: bytes, max_side: int = 480, quality: int = 75) -> str:
    if not raw_bytes:
        return ""
    try:
        from PIL import Image
        with Image.open(io.BytesIO(raw_bytes)) as im:
            rgb = im.convert("RGB")
            rgb.thumbnail((max_side, max_side))
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=quality)
            return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception as exc:
        logger.debug("JPEG thumbnail encoding skipped: %s", type(exc).__name__)
        return ""


def _render_pdf_page_obj_b64(pdf_doc: Any, page_num: int, dpi: int = 96, max_side: int = 480, quality: int = 75) -> str:
    try:
        total = len(pdf_doc)
        if page_num < 1 or page_num > total:
            return ""
        pix = pdf_doc[page_num - 1].get_pixmap(dpi=dpi)
        raw_jpeg = pix.tobytes("jpeg")
        b64 = _encode_jpeg_bytes(raw_jpeg, max_side=max_side, quality=quality)
        return b64 or base64.b64encode(raw_jpeg).decode("ascii")
    except Exception as exc:
        logger.debug("PDF page %s render failed: %s", page_num, type(exc).__name__)
        return ""


def render_scanned_pdf_page_b64(pdf_doc: Any, page_num: int, dpi: int = 84, max_side: int = 640, quality: int = 75) -> str:
    """Render a scanned/image-only PDF page to compact base64 JPEG."""
    return _render_pdf_page_obj_b64(pdf_doc, page_num, dpi=dpi, max_side=max_side, quality=quality)


def _render_pdf_page_path_b64(phys_path: Path, page_num: int, dpi: int = 96, max_side: int = 480, quality: int = 75) -> str:
    try:
        import fitz
        with fitz.open(str(phys_path)) as pdf_doc:
            return _render_pdf_page_obj_b64(pdf_doc, page_num, dpi=dpi, max_side=max_side, quality=quality)
    except Exception as exc:
        logger.debug("PDF open for page %s failed: %s", page_num, type(exc).__name__)
        return ""


def _extract_sorted_images(
    phys_path: Path,
    ext: str,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], bool, Dict[str, float]]:
    """Extract unique images ranked by max(onnx_score, heur_score) matching nsfw_guard."""
    try:
        try:
            from . import nsfw_guard
            from . import nsfw_guard_vision
        except ImportError:
            import nsfw_guard
            import nsfw_guard_vision
        nsfw_guard_vision.bind_facade(nsfw_guard)
        raw_items = nsfw_guard_vision.extract_all_unique_images(file_path=str(phys_path), ext=ext)
    except Exception as exc:
        logger.debug("On-demand image extraction failed for %s: %s", phys_path.name, type(exc).__name__)
        return [], [], False, {}

    if not raw_items:
        return [], [], False, {}

    onnx_available = False
    onnx_scores: Dict[str, float] = {}
    try:
        engine, scores, _labels = nsfw_guard._score_images_via_rag_onnx(raw_items)
        if engine != "unavailable" and isinstance(scores, dict):
            onnx_available = True
            onnx_scores = scores
    except Exception as exc:
        logger.debug("ONNX scoring unavailable for evidence %s: %s", phys_path.name, type(exc).__name__)

    combined_scores: Dict[str, float] = {}
    for it in raw_items:
        img_id = str(it.get("id") or "")
        heur_sc = max(float(it.get("skin_score") or 0.0), float(it.get("anime_scene_score") or 0.0))
        if onnx_available:
            onnx_sc = float(onnx_scores.get(img_id, 0.0) or 0.0)
            combined_scores[img_id] = max(onnx_sc, float(it.get("anime_scene_score") or 0.0))
        else:
            combined_scores[img_id] = heur_sc

    all_sorted = sorted(
        raw_items,
        key=lambda it: combined_scores.get(str(it.get("id") or ""), 0.0),
        reverse=True,
    )
    suspects = [it for it in all_sorted if combined_scores.get(str(it.get("id") or ""), 0.0) >= _SUSPECT_THRESHOLD]
    return all_sorted, suspects, onnx_available, combined_scores


def _pick_image_for_tile(
    tile_index: int,
    all_sorted: List[Dict[str, Any]],
    suspects: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Return strictly one matching image for tile Ô #N without duplicating fallback cards."""
    idx = max(0, int(tile_index) - 1)
    if suspects and idx < len(suspects):
        return suspects[idx]
    if idx < len(all_sorted):
        return all_sorted[idx]
    return all_sorted[0] if all_sorted else None


def _parse_origin_page(img_item: Dict[str, Any]) -> Optional[int]:
    raw_p = img_item.get("page")
    if isinstance(raw_p, int) and raw_p > 0:
        return raw_p
    origin = str(img_item.get("origin") or img_item.get("source") or "")
    m = _ORIGIN_PAGE_RE.search(origin)
    if m:
        val = int(m.group(1))
        return val if val > 0 else None
    return None


def _apply_media_location(it: Dict[str, Any], picked: Optional[Dict[str, Any]], tile_no: Optional[int]) -> bool:
    if picked is None:
        return False
    updated = False
    cur_page = it.get("page")
    has_page = isinstance(cur_page, int) and cur_page > 0
    parsed_p = _parse_origin_page(picked)
    if parsed_p and not has_page:
        it["page"] = parsed_p
        cur_note = str(it.get("note") or "")
        if f"Trang {parsed_p}" not in cur_note:
            if cur_note:
                it["note"] = f"Trang {parsed_p} · {cur_note}"
            elif tile_no:
                it["note"] = f"Trang {parsed_p} · Ô #{tile_no} — phát hiện hình ảnh vi phạm"
            else:
                it["note"] = f"Trang {parsed_p} — phát hiện hình ảnh vi phạm"
        updated = True
    media_path = str(picked.get("media_path") or "").strip()
    if media_path and not it.get("mediaPath"):
        it["mediaPath"] = media_path
        updated = True
    return updated


def enrich_evidence_with_visual_thumbnails(
    evidence: Dict[str, Any],
    phys_path: Optional[Path],
    ext: str,
    max_total_b64_bytes: int = 1_500_000,
) -> bool:
    """Populate missing thumbnailBase64, real PDF/DOCX page & DOCX mediaPath on evidence items."""
    if not phys_path or not phys_path.is_file():
        return False
    items = evidence.get("items")
    if not isinstance(items, list) or not items:
        return False
    ext_l = (ext or phys_path.suffix).lower().lstrip(".")
    if ext_l not in ("docx", "pdf"):
        return False

    needs_visual = any(
        isinstance(it, dict)
        and (
            (not it.get("thumbnailBase64") and (it.get("tileIndex") or it.get("type") == "visual_image" or (ext_l == "pdf" and it.get("page"))))
            or (not it.get("page") and (it.get("tileIndex") or it.get("type") == "visual_image"))
            or (ext_l == "docx" and not it.get("mediaPath") and (it.get("tileIndex") or it.get("type") == "visual_image"))
        )
        for it in items
    )
    if not needs_visual:
        return False

    used_b64 = sum(len(str(it.get("thumbnailBase64") or "")) for it in items if isinstance(it, dict))
    changed = False
    cached_imgs: Optional[Tuple[List[Dict[str, Any]], List[Dict[str, Any]], bool, Dict[str, float]]] = None

    def _get_imgs() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], bool, Dict[str, float]]:
        nonlocal cached_imgs
        if cached_imgs is None:
            cached_imgs = _extract_sorted_images(phys_path, ext_l)
        return cached_imgs

    def _try_attach(target: Dict[str, Any], b64: str) -> bool:
        nonlocal used_b64, changed
        if not b64 or (used_b64 + len(b64)) > max_total_b64_bytes:
            return False
        target["thumbnailBase64"] = b64
        if target.get("type") == "visual_image":
            target["snippet"] = ""
        used_b64 += len(b64)
        changed = True
        return True

    for it in items:
        if not isinstance(it, dict):
            continue
        has_thumb = bool(it.get("thumbnailBase64"))
        tile_raw = it.get("tileIndex")
        page_raw = it.get("page")
        tile_no = int(tile_raw) if isinstance(tile_raw, int) and tile_raw > 0 else None
        page_no = int(page_raw) if isinstance(page_raw, int) and page_raw > 0 else None
        if has_thumb:
            needs_loc = (not page_no) or (ext_l == "docx" and not it.get("mediaPath"))
            if needs_loc and (tile_no is not None or it.get("type") == "visual_image"):
                all_sorted, suspects, _onnx_ok, _combined_scores = _get_imgs()
                picked = _pick_image_for_tile(tile_no or 1, all_sorted, suspects)
                if _apply_media_location(it, picked, tile_no):
                    changed = True
            continue

        if tile_no is not None:
            all_sorted, suspects, onnx_ok, combined_scores = _get_imgs()
            picked = _pick_image_for_tile(tile_no, all_sorted, suspects)
            if picked is not None:
                raw_jpeg = picked.get("jpeg_bytes") or picked.get("rgb") or b""
                b64 = _encode_jpeg_bytes(bytes(raw_jpeg), max_side=480, quality=75)
                if _apply_media_location(it, picked, tile_no):
                    page_no = it.get("page") if isinstance(it.get("page"), int) else page_no
                    changed = True
                if ext_l == "pdf" and not b64 and page_no:
                    b64 = _render_pdf_page_path_b64(phys_path, page_no, dpi=96, max_side=480, quality=75)
                if _try_attach(it, b64):
                    if onnx_ok:
                        sc = combined_scores.get(str(picked.get("id") or ""))
                        if sc is not None and sc > 0:
                            it["score"] = int(min(99, max(1, round(sc * 100))))
                        if page_no:
                            it["note"] = f"Trang {page_no} · Ô #{tile_no} — phát hiện hình ảnh vi phạm"
                    else:
                        it["note"] = _ONNX_UNAVAILABLE_NOTE
                        it["score"] = None
                    changed = True
        elif ext_l == "pdf" and page_no is not None:
            b64 = _render_pdf_page_path_b64(phys_path, page_no, dpi=96, max_side=480, quality=75)
            _try_attach(it, b64)
        elif it.get("type") == "visual_image":
            all_sorted, _, onnx_ok, combined_scores = _get_imgs()
            if all_sorted:
                picked = all_sorted[0]
                raw_jpeg = picked.get("jpeg_bytes") or picked.get("rgb") or b""
                b64 = _encode_jpeg_bytes(bytes(raw_jpeg), max_side=480, quality=75)
                if _apply_media_location(it, picked, None):
                    changed = True
                if _try_attach(it, b64):
                    if onnx_ok:
                        sc = combined_scores.get(str(picked.get("id") or ""))
                        if sc is not None and sc > 0:
                            it["score"] = int(min(99, max(1, round(sc * 100))))
                    else:
                        it["note"] = _ONNX_UNAVAILABLE_NOTE
                        it["score"] = None
                    changed = True

    return changed
