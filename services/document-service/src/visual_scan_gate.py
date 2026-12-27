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


try:
    from .visual_scan_gate_scoring import (
        CONFIRM_OCR_THRESHOLD_PAGES,
        MAX_OCR_REQUIRED_PAGES,
        _LEGACY_VN_RE,
        _rank_visual_anomalies,
        _safe_get_moderation_policy,
        estimate_ocr_duration,
        extract_docx_media_profile,
        is_visually_suspect_page,
        score_pil_image_visual_features,
    )
    from .visual_scan_gate_profile import (
        inspect_pdf_ocr_and_visual_profile,
    )
except ImportError:
    from visual_scan_gate_scoring import (
        CONFIRM_OCR_THRESHOLD_PAGES,
        MAX_OCR_REQUIRED_PAGES,
        _LEGACY_VN_RE,
        _rank_visual_anomalies,
        _safe_get_moderation_policy,
        estimate_ocr_duration,
        extract_docx_media_profile,
        is_visually_suspect_page,
        score_pil_image_visual_features,
    )
    from visual_scan_gate_profile import (
        inspect_pdf_ocr_and_visual_profile,
    )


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
