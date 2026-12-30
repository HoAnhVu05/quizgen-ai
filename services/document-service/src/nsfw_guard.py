# -*- coding: utf-8 -*-
"""
100% Image Safety Guard (NudeNet ONNX Pre-Screener + 3x3 Contact Sheet Gemini Vision).
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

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
    from . import nsfw_guard_vision as _vision
    from .ocr_helper import _load_gemini_keys
    from .policy_config import get_moderation_policy
    from .visual_scan_gate import iter_gemini_generate_responses
except ImportError:
    _here = str(Path(__file__).resolve().parent)
    if _here not in sys.path:
        sys.path.insert(0, _here)
    import nsfw_guard_vision as _vision
    from ocr_helper import _load_gemini_keys
    try:
        from policy_config import get_moderation_policy
    except ImportError:  # pragma: no cover
        get_moderation_policy = None  # type: ignore[assignment]
    from visual_scan_gate import iter_gemini_generate_responses

# Re-export cleanly for both package and standalone imports
_compute_visual_skin_and_scene_scores = _vision._compute_visual_skin_and_scene_scores
_get_resample_filter = _vision._get_resample_filter
_is_likely_barcode_or_line = _vision._is_likely_barcode_or_line
_prepare_unique_item_from_blob = _vision._prepare_unique_item_from_blob
_score_images_via_rag_onnx = _vision._score_images_via_rag_onnx
_skin_tone_fallback_score = _vision._skin_tone_fallback_score
build_contact_sheet_grids = _vision.build_contact_sheet_grids
extract_all_unique_images = _vision.extract_all_unique_images

logger = logging.getLogger("document-service.nsfw_guard")

RAG_SERVICE_URL = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/")
if "rag-service" in RAG_SERVICE_URL and not os.path.exists("/.dockerenv"):
    RAG_SERVICE_URL = "http://127.0.0.1:8003"

NSFW_SUSPECT_THRESHOLD = float(os.getenv("NSFW_ONNX_SUSPECT_THRESHOLD", "0.35"))

_vision.bind_facade(sys.modules[__name__])


def _safe_get_moderation_policy() -> Dict[str, Any]:
    if callable(get_moderation_policy):
        try:
            pol = get_moderation_policy()
            if isinstance(pol, dict):
                return pol
        except Exception:
            pass
    return {}


_CELL_REASON_RE = re.compile(r"(?:Ô|ô|tile|ô ảnh)\s*#?\s*(\d{1,3})", re.IGNORECASE)


def _parse_cell_numbers(cells: Any, reason_vi: str = "") -> List[int]:
    """Parse cell indices from Gemini output (ints, '#10', 'Ô #10') with reason_vi fallback."""
    out: List[int] = []
    seen: set[int] = set()
    raw_list = cells if isinstance(cells, (list, tuple)) else ([cells] if cells not in (None, "") else [])
    for c in raw_list:
        for m in re.findall(r"\d+", str(c)):
            val = int(m)
            if val > 0 and val not in seen:
                seen.add(val)
                out.append(val)
                if len(out) >= 6:
                    return out
    if not out and reason_vi:
        for m in _CELL_REASON_RE.findall(str(reason_vi)):
            val = int(m)
            if val > 0 and val not in seen:
                seen.add(val)
                out.append(val)
                if len(out) >= 6:
                    return out
    return out


def _build_violating_thumbs(
    items: List[Dict[str, Any]],
    scores: Dict[str, float],
    cells: Optional[List[Any]] = None,
    reason_vi: str = "",
) -> List[Dict[str, Any]]:
    thumbs: List[Dict[str, Any]] = []
    picks: List[tuple[int, Dict[str, Any]]] = []
    parsed_cells = _parse_cell_numbers(cells, reason_vi)
    for tile_no in parsed_cells[:4]:
        idx = tile_no - 1
        if 0 <= idx < len(items):
            picks.append((tile_no, items[idx]))
    if not picks and items:
        picks = [(1, items[0])]
    for tile_no, it in picks[:4]:
        raw_jpeg = it.get("jpeg_bytes")
        b64_thumb = ""
        if isinstance(raw_jpeg, (bytes, bytearray)) and raw_jpeg:
            try:
                if Image is not None:
                    import io
                    with Image.open(io.BytesIO(raw_jpeg)) as im:
                        im_small = im.convert("RGB")
                        im_small.thumbnail((220, 220))
                        out = io.BytesIO()
                        im_small.save(out, format="JPEG", quality=62)
                        b64_thumb = base64.b64encode(out.getvalue()).decode("ascii")
                else:
                    b64_thumb = base64.b64encode(bytes(raw_jpeg)[:40_000]).decode("ascii")
            except Exception:
                b64_thumb = ""
        raw_p = it.get("page")
        page_hint = int(raw_p) if isinstance(raw_p, int) and raw_p > 0 else None
        if page_hint is None:
            _origin_raw = str(it.get("origin") or it.get("source") or it.get("id") or "")
            m_page = re.search(r"(?:^|[/\\_.-])(?:page|trang|p)[_-]?(\d+)(?:$|[/\\_.-])", _origin_raw, re.IGNORECASE)
            if m_page:
                _p = int(m_page.group(1))
                page_hint = _p if _p > 0 else None
        thumb_entry: Dict[str, Any] = {
            "tileIndex": tile_no,
            "page": page_hint,
            "score": int(min(99, max(50, float(scores.get(it["id"], 0.85) or 0.85) * 100))),
            "thumbnailBase64": b64_thumb,
        }
        if it.get("media_path"):
            thumb_entry["mediaPath"] = str(it["media_path"])
        thumbs.append(thumb_entry)
    return thumbs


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

    suspect_items = [it for it in items if combined_scores.get(it["id"], 0.0) >= eff_threshold]
    if engine == "nudenet_onnx":
        suspect_items.sort(
            key=lambda it: (
                float(scores.get(it["id"], 0.0) or 0.0) >= eff_threshold,
                float(scores.get(it["id"], 0.0) or 0.0),
                combined_scores.get(it["id"], 0.0),
            ),
            reverse=True,
        )
    else:
        suspect_items.sort(key=lambda it: combined_scores.get(it["id"], 0.0), reverse=True)

    if not suspect_items:
        return {"passed": True, "totalScanned": len(items), "suspiciousCount": 0, "engine": engine}

    def _onnx_block_or_pass() -> Dict[str, Any]:
        max_sc = float(scores.get(suspect_items[0]["id"], 0.0) or 0.0)
        if engine == "nudenet_onnx" and max_sc >= 0.72:
            return {
                "passed": False,
                "skip_strike": False,
                "totalScanned": len(items),
                "suspiciousCount": len(suspect_items),
                "violatingCells": [1],
                "violatingImageThumbs": _build_violating_thumbs(suspect_items, combined_scores, [1]),
                "engine": engine,
                "moderation_status": "quarantined",
                "moderation_category": "nsfw_explicit",
                "moderation_reason": f"Phát hiện hình ảnh nhạy cảm 18+ trong tài liệu '{filename}' (điểm ONNX {max_sc:.0%}).",
                "moderation_confidence": int(min(99, max_sc * 100)),
                "severity": "high",
            }
        return {"passed": True, "totalScanned": len(items), "suspiciousCount": len(suspect_items), "engine": engine}

    if eff_skip_ai:
        return _onnx_block_or_pass()

    grids = build_contact_sheet_grids(
        [it.get("jpeg_bytes") or it.get("rgb") for it in suspect_items[:27]],
        grid_cols=3,
        grid_rows=3,
        cell_size=300,
        max_grids=3,
    )
    keys = _load_gemini_keys()
    if httpx is None or not keys or not grids:
        return _onnx_block_or_pass()

    for g_idx, grid_jpeg in enumerate(grids):
        grid_verified = False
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
                grid_cells = list(range(cell_start, min(cell_end, cell_start + 1) + 1))
                return {
                    "passed": False,
                    "skip_strike": False,
                    "totalScanned": len(items),
                    "suspiciousCount": len(suspect_items),
                    "violatingCells": grid_cells,
                    "violatingImageThumbs": _build_violating_thumbs(suspect_items, combined_scores, grid_cells),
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
                    raw_cells = parsed.get("violating_cells") or []
                    reason_vi = str(parsed.get("reason_vi") or "").strip() or (
                        f"Phát hiện hình ảnh không phù hợp (18+/phản cảm) chèn lén trong tài liệu (ô ảnh {raw_cells})."
                    )
                    parsed_cells = _parse_cell_numbers(raw_cells, reason_vi)
                    return {
                        "passed": False,
                        "skip_strike": False,
                        "totalScanned": len(items),
                        "suspiciousCount": len(suspect_items),
                        "violatingCells": parsed_cells,
                        "violatingImageThumbs": _build_violating_thumbs(
                            suspect_items, combined_scores, parsed_cells, reason_vi=reason_vi
                        ),
                        "engine": f"{engine}+gemini_contact_sheet",
                        "moderation_status": "quarantined",
                        "moderation_category": str(parsed.get("category") or "nsfw_explicit"),
                        "moderation_reason": reason_vi,
                        "moderation_confidence": int(min(99, max(60, float(parsed.get("confidence") or 90)))),
                        "severity": "high",
                    }
                grid_verified = True
                break
            except Exception:
                continue
        if not grid_verified:
            return _onnx_block_or_pass()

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
    """Quét 100% ảnh nhúng độc lập trong tệp bằng ONNX + Contact Sheet 3x3 Gemini Vision."""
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
