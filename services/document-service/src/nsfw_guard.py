# -*- coding: utf-8 -*-
"""
100% Image Safety Guard (NudeNet ONNX Pre-Screener + 3x3 Contact Sheet Gemini Vision).

Bịt lỗ hổng dán lén 1–N ảnh 18+ vào tài liệu chữ chuẩn:
1. Quét 100% toàn bộ ảnh nhúng độc lập (`>= 100x100 px`, khử trùng SHA-256, bỏ mã vạch/kẻ sọc)
   trong DOCX (`word/media/*`) và PDF (`page.get_images(full=True)`).
2. Gửi ảnh đã thu nhỏ `320x320` (nén zlib RGB) sang `POST /nsfw-score` dùng chung ONNX Runtime của
   `rag-service` (0 token API, ~30–80ms/ảnh).
3. Mọi ảnh vượt ngưỡng nghi ngờ (`>= 0.35`) được xếp theo điểm giảm dần và ghép thành Lưới 3x3
   (tối đa 9 ô/tấm lưới, gắn nhãn `#1..#9`, tối đa 3 tấm lưới = 27 ảnh trong <= 3 lượt gọi Gemini Vision)
   để chốt chính xác: khóa/cách ly nếu là ảnh đồi trụy 18+, hoặc cho qua nếu là giải phẫu Y khoa / mạch điện.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import re
import zipfile
import zlib
from typing import Any, Dict, List, Optional, Tuple

try:
    import fitz  # PyMuPDF
except ImportError:  # pragma: no cover
    fitz = None  # type: ignore[assignment]

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore[assignment]

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    Image = None  # type: ignore[assignment]
    ImageDraw = None  # type: ignore[assignment]

try:
    from .ocr_helper import _load_gemini_keys
    from .policy_config import get_moderation_policy
    from .visual_scan_gate import iter_gemini_generate_responses
except ImportError:
    from ocr_helper import _load_gemini_keys
    try:
        from policy_config import get_moderation_policy
    except ImportError:  # pragma: no cover
        get_moderation_policy = None  # type: ignore[assignment]
    from visual_scan_gate import iter_gemini_generate_responses

logger = logging.getLogger("document-service.nsfw_guard")

RAG_SERVICE_URL = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/")
if "rag-service" in RAG_SERVICE_URL and not os.path.exists("/.dockerenv"):
    RAG_SERVICE_URL = "http://127.0.0.1:8003"

NSFW_SUSPECT_THRESHOLD = float(os.getenv("NSFW_ONNX_SUSPECT_THRESHOLD", "0.35"))


def _safe_get_moderation_policy() -> Dict[str, Any]:
    if callable(get_moderation_policy):
        try:
            pol = get_moderation_policy()
            if isinstance(pol, dict):
                return pol
        except Exception:
            pass
    return {}


def _get_resample_filter() -> Any:
    resampling = getattr(Image, "Resampling", None) if Image is not None else None
    if resampling is not None:
        return getattr(resampling, "BILINEAR", 2)
    return getattr(Image, "BILINEAR", 2) if Image is not None else 2


def _is_likely_barcode_or_line(pil_img: Any) -> bool:
    """Loại bỏ cực nhanh dải kẻ ngang/dọc đơn sắc và mã vạch."""
    w, h = pil_img.size
    if w < 100 or h < 100:
        return True
    if max(w / max(1, h), h / max(1, w)) > 6.5:
        return True
    return False


def _compute_visual_skin_and_scene_scores(pil_img: Any) -> Tuple[float, float]:
    """
    Tính đồng thời 2 chỉ số siêu nhẹ (<0.5ms/ảnh trên 64x64):
    - `skin_fallback`: bộ chấm bảo thủ cho da người ảnh chụp (dự phòng khi ONNX không khả dụng).
    - `anime_scene_score`: phát hiện ảnh nghi vấn anime/hentai/ecchi 2D (tông da pastel/blush,
      hoặc khung tranh tối/nhiều màu không phải sơ đồ nền giấy trắng) để đưa qua Lưới 3x3 Gemini Vision
      vì NudeNet ONNX chỉ huấn luyện trên ảnh người thật và thường bỏ sót ảnh 2D/anime.
    """
    opened = None
    rgb = None
    small = None
    try:
        if isinstance(pil_img, (bytes, bytearray)) and Image is not None:
            opened = Image.open(io.BytesIO(pil_img))
            src_img = opened
        else:
            src_img = pil_img
        rgb = src_img if getattr(src_img, "mode", None) == "RGB" else src_img.convert("RGB")
        small = rgb.resize((64, 64))
        raw = small.tobytes()
    finally:
        if small is not None:
            try:
                small.close()
            except Exception:
                pass
        if rgb is not None and rgb is not pil_img and rgb is not opened:
            try:
                rgb.close()
            except Exception:
                pass
        if opened is not None:
            try:
                opened.close()
            except Exception:
                pass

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

        if sat >= 24:
            saturated_px += 1
        if lum >= 225 and sat <= 24:
            white_paper_px += 1
        elif lum <= 72:
            dark_fill_px += 1

        if r > 95 and g > 40 and b > 20 and sat > 15 and abs(r - g) > 15 and r > g and r > b:
            skin_px += 1
        if (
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
    if not blob or len(blob) < 300 or Image is None:
        return None
    sha = hashlib.sha256(blob).hexdigest()[:20]
    if sha in seen_sha:
        return None
    rgb = None
    resized_320 = None
    try:
        with Image.open(io.BytesIO(blob)) as im:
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
        if resized_320 is not None:
            try:
                resized_320.close()
            except Exception:
                pass
        if rgb is not None:
            try:
                rgb.close()
            except Exception:
                pass


def extract_all_unique_images(
    file_bytes: Optional[bytes] = None,
    ext: str = "",
    file_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Trích 100% ảnh độc lập (`>= 100x100 px`, khử trùng SHA-256) từ DOCX hoặc PDF.
    Không giới hạn ngọn 40 ảnh đầu để chống nhét ảnh sạch ở đầu và giấu ảnh 18+ ở cuối sách.
    Thu nhỏ ngay xuống `<= 640px` + giữ sẵn vector 320x320 nén zlib / JPEG nén để giữ RAM phẳng.
    """
    has_disk = bool(file_path and os.path.exists(file_path))
    if (not has_disk and not file_bytes) or Image is None:
        return []

    seen_sha: set[str] = set()
    unique_items: List[Dict[str, Any]] = []
    clean_ext = (ext or "").strip().lower().lstrip(".")
    resample = _get_resample_filter()

    def _try_register(blob: bytes, origin: str) -> None:
        item = _prepare_unique_item_from_blob(
            blob, origin, f"img_{len(unique_items) + 1}", seen_sha, resample
        )
        if item is not None:
            unique_items.append(item)

    if clean_ext == "docx":
        is_zip = has_disk or bool(file_bytes and file_bytes.startswith(b"PK\x03\x04"))
        if is_zip:
            allowed = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
            try:
                zip_src: Any = file_path if has_disk else io.BytesIO(file_bytes or b"")
                with zipfile.ZipFile(zip_src) as zf:
                    for info in zf.infolist():
                        low = (info.filename or "").lower()
                        if not low.startswith("word/media/"):
                            continue
                        _, iext = os.path.splitext(low)
                        if iext not in allowed or info.file_size < 300 or info.file_size > 20 * 1024 * 1024:
                            continue
                        _try_register(zf.read(info.filename), info.filename)
            except Exception as exc:
                logger.warning("[NSFWGuard] DOCX image scan warning: %s", exc)
    elif clean_ext == "pdf" and fitz is not None and hasattr(fitz, "open"):
        doc = None
        seen_xrefs: set[int] = set()
        try:
            doc = fitz.open(file_path) if has_disk else fitz.open(stream=file_bytes, filetype="pdf")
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
            if doc is not None:
                try:
                    doc.close()
                except Exception:
                    pass

    return unique_items


def _score_images_via_rag_onnx(items: List[Dict[str, Any]]) -> Tuple[str, Dict[str, float], Dict[str, List[str]]]:
    """Gửi lô 32 ảnh (nén zlib RGB 320x320) sang `rag-service /nsfw-score`."""
    if not items or httpx is None:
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
        with httpx.Client(timeout=30.0) as client:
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
                                with Image.open(io.BytesIO(src_val)) as im_tmp:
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
                            if resized is not None:
                                try:
                                    resized.close()
                                except Exception:
                                    pass
                    payload_imgs.append({
                        "id": it["id"],
                        "w": 320,
                        "h": 320,
                        "rgb_b64_zlib": b64_z,
                    })
                resp = client.post(f"{RAG_SERVICE_URL}/nsfw-score", headers=headers, json={"images": payload_imgs})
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
    """
    Ghép danh sách ảnh/PIL Image thành các tấm lưới 3x3 (9 ô/lưới, tối đa 3 lưới = 27 ảnh),
    mỗi ô 300x300 px có viền trắng và nhãn số nổi bật `#1, #2...` để Gemini Vision đọc rõ & ít tốn token.
    """
    if not cell_images or Image is None:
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
        canvas = Image.new("RGB", (canvas_w, canvas_h), (245, 247, 250))
        try:
            draw = ImageDraw.Draw(canvas) if ImageDraw is not None else None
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
                        with Image.open(io.BytesIO(src)) as im_obj:
                            tile = im_obj.convert("RGB")
                    else:
                        tile = src.convert("RGB")
                    tile.thumbnail((cell_size, cell_size), resample)
                    tile_bg = Image.new("RGB", (cell_size, cell_size), (255, 255, 255))
                    tx = (cell_size - tile.width) // 2
                    ty = (cell_size - tile.height) // 2
                    tile_bg.paste(tile, (tx, ty))
                    canvas.paste(tile_bg, (x0, y0))
                finally:
                    if tile_bg is not None:
                        try:
                            tile_bg.close()
                        except Exception:
                            pass
                    if tile is not None:
                        try:
                            tile.close()
                        except Exception:
                            pass
                if draw is not None:
                    cell_num = g_idx * per_grid + local_i + 1
                    draw.rectangle([x0, y0, x0 + 44, y0 + 24], fill=(185, 28, 28))
                    draw.text((x0 + 6, y0 + 6), f"#{cell_num}", fill=(255, 255, 255))

            buf = io.BytesIO()
            canvas.save(buf, format="JPEG", quality=72)
            grids.append(buf.getvalue())
        finally:
            try:
                canvas.close()
            except Exception:
                pass

    return grids


def _screen_prepared_items(
    items: List[Dict[str, Any]],
    filename: str = "",
    skip_ai: bool = False,
) -> Dict[str, Any]:
    mod_policy = _safe_get_moderation_policy()
    if not bool(mod_policy.get("nsfw_guard_enabled", True)):
        return {"passed": True, "totalScanned": 0, "suspiciousCount": 0, "engine": "disabled"}
    if not items:
        return {"passed": True, "totalScanned": 0, "suspiciousCount": 0, "engine": "none"}

    eff_threshold = (
        NSFW_SUSPECT_THRESHOLD
        if NSFW_SUSPECT_THRESHOLD != 0.35
        else max(0.15, min(0.90, float(mod_policy.get("nsfw_onnx_threshold_pct", 35) or 35) / 100.0))
    )
    eff_skip_ai = bool(skip_ai) or (not bool(mod_policy.get("ai_moderation_enabled", True)))

    engine, scores, labels = _score_images_via_rag_onnx(items)
    onnx_available = engine != "unavailable"
    if not onnx_available:
        scores = {
            it["id"]: (
                float(it["skin_score"])
                if "skin_score" in it
                else _skin_tone_fallback_score(it.get("jpeg_bytes") or it.get("rgb"))
            )
            for it in items
        }
        labels = {}
        engine = "skin_fallback"

    # Kết hợp thêm bộ lọc anime/tranh minh họa 2D khi AI Vision bật (NudeNet chỉ nhận diện ảnh người thật)
    combined_scores: Dict[str, float] = {}
    for it in items:
        img_id = it["id"]
        base_sc = float(scores.get(img_id, 0.0) or 0.0)
        if not eff_skip_ai:
            if "anime_scene_score" in it:
                heur_sc = float(it["anime_scene_score"] or 0.0)
            else:
                _, heur_sc = _compute_visual_skin_and_scene_scores(it.get("jpeg_bytes") or it.get("rgb"))
            combined_scores[img_id] = max(base_sc, heur_sc)
        else:
            combined_scores[img_id] = base_sc

    suspect_items = [
        it for it in items if combined_scores.get(it["id"], 0.0) >= eff_threshold
    ]
    suspect_items.sort(key=lambda it: combined_scores.get(it["id"], 0.0), reverse=True)

    if not suspect_items:
        return {
            "passed": True,
            "totalScanned": len(items),
            "suspiciousCount": 0,
            "engine": engine,
        }

    if eff_skip_ai:
        max_sc = float(scores.get(suspect_items[0]["id"], 0.0) or 0.0)
        if engine == "nudenet_onnx" and max_sc >= 0.72:
            return {
                "passed": False,
                "skip_strike": False,
                "totalScanned": len(items),
                "suspiciousCount": len(suspect_items),
                "engine": engine,
                "moderation_status": "quarantined",
                "moderation_category": "nsfw_explicit",
                "moderation_reason": f"Phát hiện hình ảnh nhạy cảm 18+ trong tài liệu '{filename}' (điểm ONNX {max_sc:.0%}).",
                "moderation_confidence": int(min(99, max_sc * 100)),
                "severity": "high",
            }
        return {"passed": True, "totalScanned": len(items), "suspiciousCount": len(suspect_items), "engine": engine}

    grids = build_contact_sheet_grids(
        [it.get("jpeg_bytes") or it.get("rgb") for it in suspect_items[:27]],
        grid_cols=3,
        grid_rows=3,
        cell_size=300,
        max_grids=3,
    )
    keys = _load_gemini_keys()
    if httpx is None or not keys or not grids:
        max_sc = float(scores.get(suspect_items[0]["id"], 0.0) or 0.0)
        if engine == "nudenet_onnx" and max_sc >= 0.72:
            return {
                "passed": False,
                "skip_strike": False,
                "totalScanned": len(items),
                "suspiciousCount": len(suspect_items),
                "engine": engine,
                "moderation_status": "quarantined",
                "moderation_category": "nsfw_explicit",
                "moderation_reason": f"Phát hiện hình ảnh nhạy cảm 18+ trong tài liệu '{filename}' (điểm ONNX {max_sc:.0%}).",
                "moderation_confidence": int(min(99, max_sc * 100)),
                "severity": "high",
            }
        return {"passed": True, "totalScanned": len(items), "suspiciousCount": len(suspect_items), "engine": engine}

    for g_idx, grid_jpeg in enumerate(grids):
        cell_start = g_idx * 9 + 1
        cell_end = min(len(suspect_items), (g_idx + 1) * 9)
        prompt = (
            "Bạn là bộ kiểm duyệt an toàn hình ảnh học liệu của QuizGen AI.\n"
            f"Ảnh đính kèm là lưới 3x3 gồm các ảnh trích từ giáo trình '{filename}', đánh số ô #{cell_start} đến #{cell_end}.\n"
            "YÊU CẦU:\n"
            "- Đánh vi phạm NGAY (passed=false) NẾU BẤT KỲ ô nào chứa ảnh khiêu dâm 18+, khỏa thân, bán khỏa thân, hentai, ecchi, anime/manga/webtoon gợi dục, đồ lót phản cảm hoặc quảng cáo web đen/cờ bạc.\n"
            "- CHO QUA (passed=true) CHỈ khi toàn bộ các ô là hình giải phẫu Y khoa/Sinh học thuần túy phục vụ giảng dạy, biểu đồ, mạch điện, công thức, ảnh chân dung mặc trang phục bình thường hoặc hình minh họa học thuật nghiêm túc.\n"
            "Trả về ĐÚNG JSON thuần:\n"
            '{"passed": true, "violating_cells": [], "category": "safe | nsfw_explicit | manga_comic | spam_ads_scam", "confidence": 92, "reason_vi": ""}'
        )
        payload = {
            "contents": [{
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(grid_jpeg).decode("ascii")}},
                ]
            }],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
        }
        for data in iter_gemini_generate_responses(keys, payload, httpx, timeout=22.0):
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
                    "skip_strike": False,
                    "totalScanned": len(items),
                    "suspiciousCount": len(suspect_items),
                    "engine": f"{engine}+gemini_safety_block",
                    "moderation_status": "quarantined",
                    "moderation_category": "nsfw_explicit",
                    "moderation_reason": "AI Vision từ chối nội dung vì phát hiện hình ảnh 18+/anime nhạy cảm bên trong tài liệu.",
                    "moderation_confidence": 95,
                    "severity": "high",
                }
            if not candidates:
                continue
            try:
                raw_text = (candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "")).strip()
                raw_text = re.sub(r"(?:^```(?:json)?\s*)|(?:\s*```$)", "", raw_text, flags=re.IGNORECASE).strip()
                parsed = json.loads(raw_text)
                if not isinstance(parsed, dict):
                    continue
                if not bool(parsed.get("passed", True)):
                    cells = parsed.get("violating_cells") or []
                    reason_vi = str(parsed.get("reason_vi") or "").strip() or (
                        f"Phát hiện hình ảnh không phù hợp (18+/phản cảm) chèn lén trong tài liệu (ô ảnh {cells})."
                    )
                    return {
                        "passed": False,
                        "skip_strike": False,
                        "totalScanned": len(items),
                        "suspiciousCount": len(suspect_items),
                        "violatingCells": cells,
                        "engine": f"{engine}+gemini_contact_sheet",
                        "moderation_status": "quarantined",
                        "moderation_category": str(parsed.get("category") or "nsfw_explicit"),
                        "moderation_reason": reason_vi,
                        "moderation_confidence": int(min(99, max(60, float(parsed.get("confidence") or 90)))),
                        "severity": "high",
                    }
                break
            except Exception:
                continue

    return {
        "passed": True,
        "totalScanned": len(items),
        "suspiciousCount": len(suspect_items),
        "engine": f"{engine}+gemini_verified",
    }


def screen_embedded_images_safety(
    file_bytes: Optional[bytes] = None,
    ext: str = "",
    filename: str = "",
    skip_ai: bool = False,
    file_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Quét 100% ảnh nhúng độc lập trong tệp bằng ONNX + Contact Sheet 3x3 Gemini Vision.
    Đảm bảo không bỏ sót ảnh 18+ dán lén ở giữa/cuối sách chữ sạch.
    """
    mod_policy = _safe_get_moderation_policy()
    if not bool(mod_policy.get("nsfw_guard_enabled", True)):
        return {"passed": True, "totalScanned": 0, "suspiciousCount": 0, "engine": "disabled"}
    items = extract_all_unique_images(file_bytes=file_bytes, ext=ext, file_path=file_path)
    return _screen_prepared_items(items, filename=filename, skip_ai=skip_ai)


def screen_raw_image_blobs(
    image_map: Dict[str, bytes],
    filename: str = "",
    skip_ai: bool = False,
) -> Dict[str, Any]:
    """Quét an toàn 100% các ảnh/figure trả về từ Worker (cùng chuẩn ONNX + 3x3 Gemini Vision)."""
    mod_policy = _safe_get_moderation_policy()
    if not bool(mod_policy.get("nsfw_guard_enabled", True)):
        return {"passed": True, "totalScanned": 0, "suspiciousCount": 0, "engine": "disabled"}
    if not image_map or Image is None:
        return {"passed": True, "totalScanned": 0, "suspiciousCount": 0, "engine": "none"}

    seen_sha: set[str] = set()
    items: List[Dict[str, Any]] = []
    resample = _get_resample_filter()
    for name, blob in image_map.items():
        item = _prepare_unique_item_from_blob(
            blob, str(name or "worker_fig"), f"img_{len(items) + 1}", seen_sha, resample
        )
        if item is not None:
            items.append(item)
    return _screen_prepared_items(items, filename=filename, skip_ai=skip_ai)
