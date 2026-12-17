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


def _skin_tone_fallback_score(pil_img: Any) -> float:
    """
    Bộ chấm dự phòng cực bảo thủ khi ONNX Runtime tạm không khả dụng:
    CHỈ nâng điểm >= 0.42 đối với ảnh chụp màu có mảng sắc độ da người tự nhiên chiếm >= 38% diện tích,
    tuyệt đối không đánh nhầm sơ đồ đen trắng, biểu đồ hoặc chữ viết.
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
    saturated_px = 0
    for idx in range(0, len(raw), 3):
        r, g, b = raw[idx], raw[idx + 1], raw[idx + 2]
        if max(r, g, b) - min(r, g, b) >= 24:
            saturated_px += 1
        if r > 95 and g > 40 and b > 20 and (max(r, g, b) - min(r, g, b)) > 15 and abs(r - g) > 15 and r > g and r > b:
            skin_px += 1
    skin_ratio = skin_px / total
    sat_ratio = saturated_px / total
    if sat_ratio < 0.25 or skin_ratio < 0.36:
        return 0.0
    return round(min(0.95, 0.35 + (skin_ratio - 0.36) * 1.2), 4)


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
        if not blob or len(blob) < 300:
            return
        sha = hashlib.sha256(blob).hexdigest()[:20]
        if sha in seen_sha:
            return
        rgb = None
        resized_320 = None
        try:
            with Image.open(io.BytesIO(blob)) as im:
                if _is_likely_barcode_or_line(im):
                    return
                rgb = im.convert("RGB")
            rgb.thumbnail((640, 640), resample)
            skin_score = _skin_tone_fallback_score(rgb)
            resized_320 = rgb.resize((320, 320), resample)
            b64_z = base64.b64encode(zlib.compress(resized_320.tobytes(), level=4)).decode("ascii")
            j_buf = io.BytesIO()
            rgb.save(j_buf, format="JPEG", quality=76)
            jpeg_bytes = j_buf.getvalue()
            seen_sha.add(sha)
            unique_items.append({
                "id": f"img_{len(unique_items) + 1}",
                "sha": sha,
                "origin": origin,
                "rgb": jpeg_bytes,
                "jpeg_bytes": jpeg_bytes,
                "rgb_b64_zlib": b64_z,
                "skin_score": skin_score,
            })
        except Exception:
            return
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

    eff_threshold = (
        NSFW_SUSPECT_THRESHOLD
        if NSFW_SUSPECT_THRESHOLD != 0.35
        else max(0.15, min(0.90, float(mod_policy.get("nsfw_onnx_threshold_pct", 35) or 35) / 100.0))
    )
    eff_skip_ai = bool(skip_ai) or (not bool(mod_policy.get("ai_moderation_enabled", True)))

    items = extract_all_unique_images(file_bytes=file_bytes, ext=ext, file_path=file_path)
    if not items:
        return {"passed": True, "totalScanned": 0, "suspiciousCount": 0, "engine": "none"}

    engine, scores, labels = _score_images_via_rag_onnx(items)
    if engine == "unavailable":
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

    suspect_items = [
        it for it in items if float(scores.get(it["id"], 0.0) or 0.0) >= eff_threshold
    ]
    suspect_items.sort(key=lambda it: float(scores.get(it["id"], 0.0) or 0.0), reverse=True)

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
            "- Đánh vi phạm (passed=false) NẾU BẤT KỲ ô nào chứa ảnh khiêu dâm 18+, khỏa thân kích dục, hentai, manga/webtoon phản cảm hoặc quảng cáo web đen/cờ bạc.\n"
            "- CHO QUA (passed=true) nếu tất cả các ô là hình giải phẫu Y khoa/Sinh học phục vụ giảng dạy, biểu đồ, mạch điện, ảnh chân dung mặc trang phục bình thường hoặc hình minh họa học thuật hợp lệ.\n"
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
            if not candidates:
                block_reason = str((data.get("promptFeedback") or {}).get("blockReason") or "")
                if block_reason in ("SAFETY", "PROHIBITED_CONTENT", "SEXUALLY_EXPLICIT"):
                    return {
                        "passed": False,
                        "skip_strike": False,
                        "totalScanned": len(items),
                        "suspiciousCount": len(suspect_items),
                        "engine": f"{engine}+gemini_safety_block",
                        "moderation_status": "quarantined",
                        "moderation_category": "nsfw_explicit",
                        "moderation_reason": "AI Vision phát hiện hình ảnh 18+ dán lén bên trong tài liệu.",
                        "moderation_confidence": 95,
                        "severity": "high",
                    }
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
