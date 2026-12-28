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

_ORIGIN_PAGE_RE = re.compile(r"page_(\d+)_", re.IGNORECASE)
_SUSPECT_THRESHOLD = 0.35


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


def _score_key(item: Dict[str, Any]) -> float:
    return max(float(item.get("skin_score") or 0.0), float(item.get("anime_scene_score") or 0.0))


def _extract_sorted_images(phys_path: Path, ext: str) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Extract unique images sorted descending by max(skin_score, anime_scene_score) matching nsfw_guard."""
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
        return [], []
    all_sorted = sorted(raw_items, key=_score_key, reverse=True)
    suspects = [it for it in all_sorted if _score_key(it) >= _SUSPECT_THRESHOLD]
    return all_sorted, suspects


def _pick_image_for_tile(
    tile_index: int,
    all_sorted: List[Dict[str, Any]],
    suspects: List[Dict[str, Any]],
) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]]]:
    idx = max(0, int(tile_index) - 1)
    if suspects and idx < len(suspects):
        return suspects[idx], []
    if idx < len(all_sorted):
        return all_sorted[idx], []
    fallbacks = all_sorted[:2]
    primary = fallbacks[0] if fallbacks else None
    extras = fallbacks[1:] if len(fallbacks) > 1 else []
    return primary, extras


def _parse_origin_page(img_item: Dict[str, Any]) -> Optional[int]:
    origin = str(img_item.get("origin") or img_item.get("source") or "")
    m = _ORIGIN_PAGE_RE.search(origin)
    if m:
        val = int(m.group(1))
        return val if val > 0 else None
    return None


def enrich_evidence_with_visual_thumbnails(
    evidence: Dict[str, Any],
    phys_path: Optional[Path],
    ext: str,
    max_total_b64_bytes: int = 1_500_000,
) -> bool:
    """Populate missing thumbnailBase64 (and real PDF page from origin) on evidence items."""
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
        and not it.get("thumbnailBase64")
        and (it.get("tileIndex") or it.get("type") == "visual_image" or (ext_l == "pdf" and it.get("page")))
        for it in items
    )
    if not needs_visual:
        return False

    used_b64 = sum(len(str(it.get("thumbnailBase64") or "")) for it in items if isinstance(it, dict))
    changed = False
    cached_imgs: Optional[Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]] = None
    extra_items_to_add: List[Dict[str, Any]] = []

    def _get_imgs() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        nonlocal cached_imgs
        if cached_imgs is None:
            cached_imgs = _extract_sorted_images(phys_path, ext_l)
        return cached_imgs

    def _try_attach(target: Dict[str, Any], b64: str) -> bool:
        nonlocal used_b64, changed
        if not b64 or (used_b64 + len(b64)) > max_total_b64_bytes:
            return False
        target["thumbnailBase64"] = b64
        used_b64 += len(b64)
        changed = True
        return True

    for it in items:
        if not isinstance(it, dict) or it.get("thumbnailBase64"):
            continue
        tile_raw = it.get("tileIndex")
        page_raw = it.get("page")
        tile_no = int(tile_raw) if isinstance(tile_raw, int) and tile_raw > 0 else None
        page_no = int(page_raw) if isinstance(page_raw, int) and page_raw > 0 else None

        if tile_no is not None:
            all_sorted, suspects = _get_imgs()
            picked, extras = _pick_image_for_tile(tile_no, all_sorted, suspects)
            if picked is not None:
                raw_jpeg = picked.get("jpeg_bytes") or picked.get("rgb") or b""
                b64 = _encode_jpeg_bytes(bytes(raw_jpeg), max_side=480, quality=75)
                if ext_l == "pdf":
                    parsed_p = _parse_origin_page(picked)
                    if parsed_p and not page_no:
                        it["page"] = parsed_p
                        page_no = parsed_p
                        note_cur = str(it.get("note") or "")
                        if f"Trang {parsed_p}" not in note_cur:
                            it["note"] = f"Trang {parsed_p} · {note_cur}" if note_cur else f"Trang {parsed_p} — ảnh vi phạm"
                        changed = True
                    if not b64 and page_no:
                        b64 = _render_pdf_page_path_b64(phys_path, page_no, dpi=96, max_side=480, quality=75)
                _try_attach(it, b64)
                for ex_img in extras[:2]:
                    ex_b64 = _encode_jpeg_bytes(bytes(ex_img.get("jpeg_bytes") or ex_img.get("rgb") or b""), max_side=480, quality=75)
                    if ex_b64 and (used_b64 + len(ex_b64)) <= max_total_b64_bytes:
                        ex_page = _parse_origin_page(ex_img) if ext_l == "pdf" else None
                        extra_items_to_add.append({
                            "type": "visual_image",
                            "page": ex_page,
                            "tileIndex": None,
                            "matchedTerm": "",
                            "snippet": "Ảnh nghi vấn điểm cao trích xuất đối chiếu từ tệp gốc.",
                            "score": int(min(99, max(50, round(_score_key(ex_img) * 100)))),
                            "note": (f"Trang {ex_page} — ảnh nghi vấn đối chiếu" if ex_page else "Ảnh nghi vấn đối chiếu"),
                            "thumbnailBase64": ex_b64,
                        })
                        used_b64 += len(ex_b64)
                        changed = True
        elif ext_l == "pdf" and page_no is not None:
            b64 = _render_pdf_page_path_b64(phys_path, page_no, dpi=96, max_side=480, quality=75)
            _try_attach(it, b64)
        elif it.get("type") == "visual_image":
            all_sorted, _ = _get_imgs()
            if all_sorted:
                raw_jpeg = all_sorted[0].get("jpeg_bytes") or all_sorted[0].get("rgb") or b""
                b64 = _encode_jpeg_bytes(bytes(raw_jpeg), max_side=480, quality=75)
                if ext_l == "pdf":
                    parsed_p = _parse_origin_page(all_sorted[0])
                    if parsed_p and not page_no:
                        it["page"] = parsed_p
                        changed = True
                _try_attach(it, b64)

    if extra_items_to_add and len(items) < 6:
        items.extend(extra_items_to_add[: max(0, 6 - len(items))])
    return changed
