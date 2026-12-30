# -*- coding: utf-8 -*-
"""Image extraction, heuristic skin/scene scoring, ONNX RPC & 3x3 contact sheet builder."""

from __future__ import annotations

import base64
import hashlib
import io
import logging
import os
import zipfile
import zlib
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("document-service.nsfw_guard")

_FACADE_MODULE: Any = None


def bind_facade(mod: Any) -> None:
    global _FACADE_MODULE
    _FACADE_MODULE = mod


def _fac(name: str, default: Any = None) -> Any:
    if _FACADE_MODULE is not None and hasattr(_FACADE_MODULE, name):
        return getattr(_FACADE_MODULE, name)
    return default


def _safe_close(*objs: Any) -> None:
    for obj in objs:
        if obj is not None:
            try:
                obj.close()
            except Exception:
                pass


def _get_resample_filter() -> Any:
    img_mod = _fac("Image")
    resampling = getattr(img_mod, "Resampling", None) if img_mod is not None else None
    if resampling is not None:
        return getattr(resampling, "BILINEAR", 2)
    return getattr(img_mod, "BILINEAR", 2) if img_mod is not None else 2


def _is_likely_barcode_or_line(pil_img: Any) -> bool:
    """Loại bỏ cực nhanh dải kẻ ngang/dọc đơn sắc và mã vạch."""
    w, h = pil_img.size
    if w < 100 or h < 100:
        return True
    if max(w / max(1, h), h / max(1, w)) > 6.5:
        return True
    return False


def _compute_visual_skin_and_scene_scores(pil_img: Any) -> Tuple[float, float]:
    """Tính skin_fallback (ảnh chụp) và anime_scene_score (2D/anime) siêu nhẹ (<0.5ms/ảnh trên 64x64)."""
    img_mod = _fac("Image")
    opened = None
    rgb = None
    small = None
    try:
        if isinstance(pil_img, (bytes, bytearray)) and img_mod is not None:
            opened = img_mod.open(io.BytesIO(pil_img))
            src_img = opened
        else:
            src_img = pil_img
        rgb = src_img if getattr(src_img, "mode", None) == "RGB" else src_img.convert("RGB")
        small = rgb.resize((64, 64))
        raw = small.tobytes()
    finally:
        _safe_close(
            small,
            rgb if rgb is not pil_img and rgb is not opened else None,
            opened,
        )

    total = 64 * 64
    skin_px = 0
    anime_skin_px = 0
    saturated_px = 0
    white_paper_px = 0
    dark_fill_px = 0
    for idx in range(0, len(raw), 3):
        r, g, b = raw[idx], raw[idx + 1], raw[idx + 2]
        mx = r if r >= g else g
        if b > mx:
            mx = b
        mn = r if r <= g else g
        if b < mn:
            mn = b
        sat = mx - mn
        lum = (r * 77 + g * 150 + b * 29) >> 8

        is_paper = (lum >= 225 and sat <= 24) or (
            lum >= 205 and sat <= 58 and abs(r - g) <= 24 and g >= 185
        )
        if sat >= 24:
            saturated_px += 1
        if is_paper:
            white_paper_px += 1
        elif lum <= 72:
            dark_fill_px += 1

        if r > 95 and g > 40 and b > 20 and sat > 15 and abs(r - g) > 15 and r > g and r > b:
            skin_px += 1
        if not is_paper and (
            (r >= 195 and g >= 145 and b >= 120 and r >= g and (r - b) >= 6 and sat <= 115)
            or (r >= 205 and g >= 140 and b >= 145 and r > g and 8 <= sat <= 105)
        ):
            anime_skin_px += 1

    skin_ratio = skin_px / total
    anime_skin_ratio = anime_skin_px / total
    non_white_total = max(1, total - white_paper_px)
    content_anime_ratio = anime_skin_px / non_white_total
    sat_ratio = saturated_px / total
    white_ratio = white_paper_px / total
    dark_ratio = dark_fill_px / total

    skin_fallback = 0.0
    if sat_ratio >= 0.25 and skin_ratio >= 0.36:
        skin_fallback = round(min(0.95, 0.35 + (skin_ratio - 0.36) * 1.2), 4)

    anime_scene_score = skin_fallback
    if (anime_skin_ratio >= 0.08 and white_ratio < 0.88) or (
        anime_skin_ratio >= 0.04 and content_anime_ratio >= 0.18 and white_ratio < 0.92
    ):
        eff_ratio = max(anime_skin_ratio - 0.08, (content_anime_ratio - 0.18) * 0.5, 0.0)
        anime_scene_score = max(
            anime_scene_score,
            round(min(0.88, 0.38 + eff_ratio * 1.15), 4),
        )
    elif white_ratio < 0.55 and (sat_ratio >= 0.30 or dark_ratio >= 0.24):
        anime_scene_score = max(
            anime_scene_score,
            round(min(0.75, 0.38 + max(sat_ratio - 0.30, dark_ratio - 0.24) * 0.6), 4),
        )
    return skin_fallback, anime_scene_score


def _skin_tone_fallback_score(pil_img: Any) -> float:
    """Bộ chấm dự phòng bảo thủ cho ảnh chụp người thật khi ONNX Runtime tạm không khả dụng."""
    skin_fallback, _ = _compute_visual_skin_and_scene_scores(pil_img)
    return skin_fallback


def _prepare_unique_item_from_blob(
    blob: bytes,
    origin: str,
    item_id: str,
    seen_sha: set[str],
    resample: Any,
) -> Optional[Dict[str, Any]]:
    img_mod = _fac("Image")
    if not blob or len(blob) < 300 or img_mod is None:
        return None
    sha = hashlib.sha256(blob).hexdigest()[:20]
    if sha in seen_sha:
        return None
    rgb = None
    resized_320 = None
    try:
        with img_mod.open(io.BytesIO(blob)) as im:
            if _is_likely_barcode_or_line(im):
                return None
            rgb = im.convert("RGB")
        rgb.thumbnail((640, 640), resample)
        skin_score, anime_scene_score = _compute_visual_skin_and_scene_scores(rgb)
        resized_320 = rgb.resize((320, 320), resample)
        b64_z = base64.b64encode(zlib.compress(resized_320.tobytes(), level=4)).decode("ascii")
        j_buf = io.BytesIO()
        rgb.save(j_buf, format="JPEG", quality=76)
        jpeg_bytes = j_buf.getvalue()
        seen_sha.add(sha)
        return {
            "id": item_id,
            "sha": sha,
            "origin": origin,
            "rgb": jpeg_bytes,
            "jpeg_bytes": jpeg_bytes,
            "rgb_b64_zlib": b64_z,
            "skin_score": skin_score,
            "anime_scene_score": anime_scene_score,
        }
    except Exception:
        return None
    finally:
        _safe_close(resized_320, rgb)


def extract_all_unique_images(
    file_bytes: Optional[bytes] = None,
    ext: str = "",
    file_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Trích 100% ảnh độc lập (`>= 100x100 px`, khử trùng SHA-256) từ DOCX hoặc PDF."""
    img_mod = _fac("Image")
    fitz_mod = _fac("fitz")
    has_disk = bool(file_path and os.path.exists(file_path))
    if (not has_disk and not file_bytes) or img_mod is None:
        return []

    seen_sha: set[str] = set()
    unique_items: List[Dict[str, Any]] = []
    clean_ext = (ext or "").strip().lower().lstrip(".")
    resample = _get_resample_filter()

    def _try_register(blob: bytes, origin: str, extra: Optional[Dict[str, Any]] = None) -> None:
        item = _prepare_unique_item_from_blob(
            blob, origin, f"img_{len(unique_items) + 1}", seen_sha, resample
        )
        if item is not None:
            if extra:
                item.update(extra)
            unique_items.append(item)

    if clean_ext == "docx":
        is_zip = has_disk or bool(file_bytes and file_bytes.startswith(b"PK\x03\x04"))
        if is_zip:
            allowed = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
            try:
                try:
                    from .docx_media_locator import locate_docx_media
                except ImportError:
                    from docx_media_locator import locate_docx_media  # type: ignore[no-redef]
                zip_src: Any = file_path if has_disk else io.BytesIO(file_bytes or b"")
                with zipfile.ZipFile(zip_src) as zf:
                    media_locs = locate_docx_media(zf)
                    for info in zf.infolist():
                        norm_name = (info.filename or "").replace("\\", "/")
                        low = norm_name.lower()
                        if not low.startswith("word/media/"):
                            continue
                        _, iext = os.path.splitext(low)
                        if iext not in allowed or info.file_size < 300 or info.file_size > 20 * 1024 * 1024:
                            continue
                        loc = media_locs.get(low) or {}
                        pno = loc.get("page")
                        origin_tag = f"page_{pno}_{norm_name}" if isinstance(pno, int) and pno > 0 else norm_name
                        _try_register(zf.read(info.filename), origin_tag, {"media_path": norm_name, "page": pno})
            except Exception as exc:
                logger.warning("[NSFWGuard] DOCX image scan warning: %s", exc)
    elif clean_ext == "pdf" and fitz_mod is not None and hasattr(fitz_mod, "open"):
        doc = None
        seen_xrefs: set[int] = set()
        try:
            doc = fitz_mod.open(file_path) if has_disk else fitz_mod.open(stream=file_bytes, filetype="pdf")
            for p_idx, page in enumerate(doc):
                for img_info in (page.get_images(full=True) or []):
                    xref = int(img_info[0])
                    if xref in seen_xrefs:
                        continue
                    seen_xrefs.add(xref)
                    try:
                        base_img = doc.extract_image(xref)
                        blob = base_img.get("image") if isinstance(base_img, dict) else None
                        if blob:
                            _try_register(blob, f"page_{p_idx + 1}_xref_{xref}")
                    except Exception:
                        continue
        except Exception as exc:
            logger.warning("[NSFWGuard] PDF image scan warning: %s", exc)
        finally:
            _safe_close(doc)

    return unique_items


def _score_images_via_rag_onnx(items: List[Dict[str, Any]]) -> Tuple[str, Dict[str, float], Dict[str, List[str]]]:
    """Gửi lô 32 ảnh (nén zlib RGB 320x320) sang `rag-service /nsfw-score`."""
    httpx_mod = _fac("httpx")
    img_mod = _fac("Image")
    rag_url = _fac("RAG_SERVICE_URL", "http://127.0.0.1:8003")
    if not items or httpx_mod is None:
        return "unavailable", {}, {}

    scores: Dict[str, float] = {}
    labels: Dict[str, List[str]] = {}
    engine_used = "unavailable"
    batch_size = 32
    resample = _get_resample_filter()
    headers: Dict[str, str] = {}
    gw_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if gw_secret:
        headers["X-Internal-Gateway-Secret"] = gw_secret

    try:
        with httpx_mod.Client(timeout=30.0) as client:
            for start in range(0, len(items), batch_size):
                batch = items[start:start + batch_size]
                payload_imgs = []
                for it in batch:
                    b64_z = it.get("rgb_b64_zlib")
                    if not b64_z:
                        src_val = it.get("jpeg_bytes") or it.get("rgb")
                        resized = None
                        try:
                            if isinstance(src_val, (bytes, bytearray)):
                                with img_mod.open(io.BytesIO(src_val)) as im_tmp:
                                    rgb_tmp = im_tmp.convert("RGB")
                                    try:
                                        resized = rgb_tmp.resize((320, 320), resample)
                                    finally:
                                        rgb_tmp.close()
                            else:
                                resized = src_val.resize((320, 320), resample)
                            raw_rgb = resized.tobytes()
                            b64_z = base64.b64encode(zlib.compress(raw_rgb, level=4)).decode("ascii")
                        finally:
                            _safe_close(resized)
                    payload_imgs.append({
                        "id": it["id"],
                        "w": 320,
                        "h": 320,
                        "rgb_b64_zlib": b64_z,
                    })
                resp = client.post(f"{rag_url}/nsfw-score", headers=headers, json={"images": payload_imgs})
                if resp.status_code != 200:
                    return "unavailable", {}, {}
                data = resp.json() if resp.content else {}
                eng = str(data.get("engine") or "unavailable")
                if eng == "unavailable":
                    return "unavailable", {}, {}
                engine_used = eng
                scores.update(data.get("scores") or {})
                labels.update(data.get("labels") or {})
    except Exception as exc:
        logger.debug("[NSFWGuard] ONNX service call skipped (%s); using heuristic fallback.", exc)
        return "unavailable", {}, {}

    return engine_used, scores, labels


def build_contact_sheet_grids(
    cell_images: List[Any],
    grid_cols: int = 3,
    grid_rows: int = 3,
    cell_size: int = 300,
    max_grids: int = 3,
) -> List[bytes]:
    """Ghép danh sách ảnh/PIL Image thành các tấm lưới 3x3 (9 ô/lưới, tối đa 3 lưới = 27 ảnh)."""
    img_mod = _fac("Image")
    draw_mod = _fac("ImageDraw")
    if not cell_images or img_mod is None:
        return []

    per_grid = max(1, grid_cols * grid_rows)
    grids: List[bytes] = []
    pad = 8
    step = cell_size + pad

    for g_idx in range(min(max_grids, (len(cell_images) + per_grid - 1) // per_grid)):
        slice_imgs = cell_images[g_idx * per_grid:(g_idx + 1) * per_grid]
        actual_rows = (len(slice_imgs) + grid_cols - 1) // grid_cols
        canvas_w = grid_cols * step + pad
        canvas_h = actual_rows * step + pad
        canvas = img_mod.new("RGB", (canvas_w, canvas_h), (245, 247, 250))
        try:
            draw = draw_mod.Draw(canvas) if draw_mod is not None else None
            resample = _get_resample_filter()

            for local_i, src in enumerate(slice_imgs):
                r_i = local_i // grid_cols
                c_i = local_i % grid_cols
                x0 = pad + c_i * step
                y0 = pad + r_i * step
                tile = None
                tile_bg = None
                try:
                    if isinstance(src, (bytes, bytearray)):
                        with img_mod.open(io.BytesIO(src)) as im_obj:
                            tile = im_obj.convert("RGB")
                    else:
                        tile = src.convert("RGB")
                    tile.thumbnail((cell_size, cell_size), resample)
                    tile_bg = img_mod.new("RGB", (cell_size, cell_size), (255, 255, 255))
                    tx = (cell_size - tile.width) // 2
                    ty = (cell_size - tile.height) // 2
                    tile_bg.paste(tile, (tx, ty))
                    canvas.paste(tile_bg, (x0, y0))
                finally:
                    _safe_close(tile_bg, tile)
                if draw is not None:
                    cell_num = g_idx * per_grid + local_i + 1
                    draw.rectangle([x0, y0, x0 + 44, y0 + 24], fill=(185, 28, 28))
                    draw.text((x0 + 6, y0 + 6), f"#{cell_num}", fill=(255, 255, 255))

            buf = io.BytesIO()
            canvas.save(buf, format="JPEG", quality=72)
            grids.append(buf.getvalue())
        finally:
            _safe_close(canvas)

    return grids
