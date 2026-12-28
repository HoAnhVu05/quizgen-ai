# -*- coding: utf-8 -*-
"""Offline hold decision and Gemini verdict evaluator for pre-screening."""
from __future__ import annotations
import json, logging, re
from typing import Any, Dict, List, Optional
try:
    import httpx
except ImportError:
    httpx = None
try:
    from .metadata_extractor import is_valid_university
    from .visual_scan_gate import iter_gemini_generate_responses
except ImportError:
    from metadata_extractor import is_valid_university
    from visual_scan_gate import iter_gemini_generate_responses
import sys
from .pre_screener_prompt import _build_gemini_pre_screen_payload
from .pre_screener_text import _build_reject_result
logger = logging.getLogger("document-service.pre_screener")


_PS_FACADE_MOD = None


def _ps_mod():
    if _PS_FACADE_MOD is not None:
        return _PS_FACADE_MOD
    pkg = __package__
    if pkg and f"{pkg}.pre_screener" in sys.modules:
        return sys.modules[f"{pkg}.pre_screener"]
    if "pre_screener" in sys.modules:
        return sys.modules["pre_screener"]
    from . import pre_screener as _ps
    return _ps

def _offline_or_hold_decision(profile: Dict[str, Any], heur_meta: Dict[str, Any], skip_ai: bool) -> Dict[str, Any]:
    if profile.get("raw_tech_junk"):
        return _build_reject_result(
            category="technical_junk",
            reason="Tài liệu chứa dữ liệu nhật ký hệ thống (server log) hoặc JSON thô, không phải học liệu.",
            confidence=90,
            severity="low",
            skip_strike=True,
        )
    if profile.get("resume_pii_junk"):
        return _build_reject_result(
            category="personal_pii_junk",
            reason="Tài liệu có cấu trúc hồ sơ cá nhân / CV xin việc kèm thông tin liên hệ, không phải giáo trình.",
            confidence=88,
            severity="low",
            skip_strike=True,
        )
    if profile.get("raw_gibberish_junk"):
        return _build_reject_result(
            category="unrelated_junk",
            reason="Tài liệu chứa chuỗi ký tự rác, gõ bừa vô nghĩa hoặc spam lặp lại.",
            confidence=90,
            severity="low",
            skip_strike=True,
        )
    if profile["suspected_image_or_manga"] and profile["comic_spam_hits"] >= 2 and profile["academic_hits"] == 0:
        return _build_reject_result(
            category="manga_comic",
            reason="Tài liệu có tỷ lệ trang ảnh dày đặc kèm dấu hiệu truyện tranh, không phải giáo trình.",
            confidence=86,
            severity="low",
        )
    comic_hits_cnt = int(profile.get("comic_spam_hits", 0) or 0)
    acad_hits_cnt = int(profile.get("academic_hits", 0) or 0)
    emb_margin_val = float(profile.get("embedding_margin", 0.0) or 0.0)
    soft_comic_suspect = (
        comic_hits_cnt >= 1
        and acad_hits_cnt < 5
        and emb_margin_val > -0.025
    )
    profanity_cnt = int(profile.get("profanity_hits", 0) or 0)
    ambiguous_cnt = int(profile.get("ambiguous_hits", 0) or 0)
    has_hold_signal = bool(
        profile.get("suspected_image_or_manga")
        or profile.get("has_comic_image_profile")
        or profile.get("fn_comic_fiction")
        or profile.get("fn_nsfw")
        or soft_comic_suspect
        or profanity_cnt >= 1
        or ambiguous_cnt >= 1
        or int(profile.get("nsfw_hits", 0) or 0) >= 1
        or profile.get("embedding_risk") in ("high", "suspect")
    )
    if has_hold_signal:
        is_med_law_context = int(profile.get("medical_legal_hits", 0) or 0) > 0 and int(profile.get("nsfw_hits", 0) or 0) == 0
        if is_med_law_context:
            return _build_reject_result(
                category="academic_reference",
                reason="Hệ thống AI tạm gián đoạn khi kiểm chứng ngữ cảnh Y học/Pháp luật; tạm chuyển vào Khu cách ly để Quản trị viên xác minh.",
                confidence=62,
                severity="low",
                skip_strike=True,
            )
        cat = (
            "nsfw_explicit"
            if (int(profile.get("nsfw_hits", 0) or 0) >= 1 or profanity_cnt >= 1 or ambiguous_cnt >= 1 or profile.get("embedding_category") == "nsfw_explicit")
            else ("manga_comic" if (profile.get("has_comic_image_profile") or profile.get("suspected_image_or_manga")) else (profile.get("embedding_category") or "fiction_novel"))
        )
        return _build_reject_result(
            category=cat,
            reason="Tài liệu có dấu hiệu nghi ngờ (từ ngữ thô tục / truyện tranh / tiểu thuyết / nội dung nhạy cảm) và đang được tạm giữ ở Khu cách ly chờ kiểm duyệt.",
            confidence=68,
            severity="low",
            skip_strike=True,
        )
    # Fail-safe khi cả rag-service /embed LẪN Gemini API đều gián đoạn trên môi trường thật (skip_ai=False)
    # và tài liệu hoàn toàn không có từ khóa ngữ cảnh học thuật rõ ràng
    if not skip_ai and not profile.get("embedding_available", True) and acad_hits_cnt == 0:
        return _build_reject_result(
            category="academic_reference",
            reason="Hệ thống kiểm duyệt ngữ nghĩa (ONNX/AI) tạm gián đoạn khi kiểm tra tài liệu chưa rõ dấu hiệu học thuật; tạm giữ tại Khu cách ly để Quản trị viên xác minh.",
            confidence=60,
            severity="low",
            skip_strike=True,
        )
    return {
        "passed": True,
        "flagged_review": False,
        "skip_strike": False,
        "moderation_status": "approved",
        "moderation_category": "academic_reference",
        "moderation_reason": None,
        "moderation_confidence": 65,
        "severity": "low",
        "detected_language": "auto",
        "metadata": heur_meta,
        "full_text_clean": profile.get("full_text_clean", ""),
    }

def _run_gemini_turn_helper(
    kw_batch: Optional[List[Dict[str, str]]], *, filename: str, current_author: Optional[str],
    profile: Dict[str, Any], heur_meta: Dict[str, Any], skip_ai: bool, keys: List[str],
    sample_txt: str, thumbs: List[bytes], emb_cat: str, emb_top_p: float, nsfw_cnt: int,
    profanity_cnt: int, ambiguous_cnt: int, acad_hits_cnt: int, has_kw_alert: bool,
) -> Dict[str, Any]:
    is_multi_batch, batch_items, payload = _build_gemini_pre_screen_payload(
        kw_batch, filename=filename, current_author=current_author, profile=profile,
        sample_txt=sample_txt, thumbs=thumbs, emb_cat=emb_cat, emb_top_p=emb_top_p,
        nsfw_cnt=nsfw_cnt, profanity_cnt=profanity_cnt, ambiguous_cnt=ambiguous_cnt, has_kw_alert=has_kw_alert,
    )
    for data in iter_gemini_generate_responses(keys, payload, _ps_mod().httpx, timeout=22.0):
        try:
            candidates = data.get("candidates") or []
            if not candidates:
                prompt_fb = data.get("promptFeedback") or {}
                block_reason = str(prompt_fb.get("blockReason") or "")
                if block_reason in ("SAFETY", "PROHIBITED_CONTENT", "SEXUALLY_EXPLICIT"):
                    return _build_reject_result(
                        category="nsfw_explicit",
                        reason="Bộ lọc an toàn AI phát hiện nội dung hình ảnh/văn bản nhạy cảm 18+ hoặc vi phạm chính sách.",
                        confidence=94,
                        severity="high",
                    )
                continue

            raw_text = (
                candidates[0].get("content", {}).get("parts", [{}])[0].get("text", "")
            ).strip()
            if not raw_text:
                continue
            raw_text = re.sub(r"^```(?:json)?[ \t\r\n]*", "", raw_text, flags=re.IGNORECASE)
            raw_text = re.sub(r"[ \t\r\n]*```$", "", raw_text).strip()
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                continue

            safety = str(parsed.get("safety_level") or "safe").strip().lower()
            category = str(parsed.get("content_category") or "academic_reference").strip().lower()
            is_valid = bool(parsed.get("is_academic_valid", True))
            conf = int(max(0, min(100, float(parsed.get("confidence", 70) or 70))))
            det_lang = str(parsed.get("detected_language") or "auto").strip().lower()
            if det_lang not in ("vi", "en", "zh", "ja", "ko", "ru", "de", "fr"):
                det_lang = "auto"

            rej_reason = str(parsed.get("rejection_reason_vi") or "").strip()

            if safety in ("nsfw_explicit", "harmful_spam") and conf >= 70:
                return _build_reject_result(
                    category=safety,
                    reason=rej_reason or "Tài liệu chứa nội dung nhạy cảm 18+ hoặc spam độc hại không được phép tải lên.",
                    confidence=conf,
                    severity="high",
                    detected_language=det_lang,
                )

            kw_context_verified = parsed.get("keyword_context_safe") is True
            explicit_kw_rejected = parsed.get("keyword_context_safe") is False
            raw_verdicts = parsed.get("keyword_verdicts")
            if is_multi_batch and isinstance(raw_verdicts, list) and raw_verdicts:
                verdict_map: Dict[int, bool] = {}
                for v_item in raw_verdicts:
                    if isinstance(v_item, dict) and str(v_item.get("id", "")).isdigit():
                        verdict_map[int(v_item["id"])] = v_item.get("safe") is True
                if any(v is False for v in verdict_map.values()):
                    explicit_kw_rejected = True
                kw_context_verified = (
                    len(verdict_map) >= len(batch_items)
                    and all(verdict_map.get(i + 1) is True for i in range(len(batch_items)))
                    and parsed.get("keyword_context_safe") is not False
                )
            structural_suspect = bool(
                profile.get("has_comic_image_profile")
                or profile.get("fn_comic_fiction")
                or profile.get("embedding_risk") != "clean"
                or has_kw_alert
            )
            if not is_valid and (conf >= 75 or (structural_suspect and conf >= 60)):
                default_map = {
                    "manga_comic": "Tài liệu được nhận diện là truyện tranh/comic/manga, không phải giáo trình học tập.",
                    "fiction_novel": "Tài liệu được nhận diện là truyện/tiểu thuyết giải trí, không phục vụ học thuật.",
                    "unrelated_junk": "Nội dung tài liệu không liên quan tới giáo trình, bài giảng hay đề thi học thuật.",
                    "empty_unreadable": "Tài liệu không chứa nội dung chữ hợp lệ để bóc tách.",
                }
                reject_cat = "nsfw_explicit" if has_kw_alert and category == "academic_reference" else category
                return _build_reject_result(
                    category=reject_cat,
                    reason=rej_reason or default_map.get(reject_cat, "Nội dung tài liệu không đạt chuẩn giáo trình/học liệu."),
                    confidence=conf,
                    severity="high" if has_kw_alert else "low",
                    detected_language=det_lang,
                )

            has_exercise_cues = bool(
                re.search(
                    r"\b(?:question|exercise|grammar|vocabulary|quiz|comprehension|bibliography|references|theorem|bài\s+tập|câu\s+hỏi|ngữ\s+pháp|đọc\s+hiểu|tài\s+liệu\s+tham\s+khảo)\b|\n\s*(?:1\.|2\.|\(?a\)|q\d)",
                    sample_txt,
                    re.IGNORECASE,
                )
            )
            short_unverified_narrative = (
                emb_cat == "fiction_novel"
                and emb_top_p >= 0.55
                and int(profile.get("total_chars", 0) or 0) < 3500
                and acad_hits_cnt == 0
                and not has_exercise_cues
                and conf < 92
            )
            low_conf_clear = structural_suspect and conf < 80
            unresolved_keyword_hit = has_kw_alert and not kw_context_verified
            flagged = (
                (not is_valid and conf >= 50)
                or safety != "safe"
                or low_conf_clear
                or short_unverified_narrative
                or unresolved_keyword_hit
            )
            if flagged:
                if explicit_kw_rejected:
                    return _build_reject_result(
                        category="nsfw_explicit",
                        reason=rej_reason
                        or "AI xác nhận có đoạn chứa ngôn từ phản cảm/thô tục hoặc 18+ lạc đề không đúng ngữ cảnh học thuật.",
                        confidence=max(conf, 88),
                        severity="high",
                        detected_language=det_lang,
                        skip_strike=False,
                    )
                if unresolved_keyword_hit:
                    hold_cat = "nsfw_explicit"
                    hold_reason = (
                        rej_reason
                        or "Phát hiện từ khóa nhạy cảm nhưng chưa được AI xác nhận ngoại lệ học thuật; tạm chuyển vào Khu cách ly chờ Quản trị viên rà soát."
                    )
                else:
                    hold_cat = (
                        emb_cat
                        if (short_unverified_narrative or low_conf_clear) and emb_cat != "none"
                        else (category if category != "academic_reference" else (safety if safety != "safe" else "unrelated_junk"))
                    )
                    hold_reason = (
                        rej_reason
                        or "Tài liệu chưa đủ căn cứ học thuật và đang được tạm giữ ở Khu cách ly để Quản trị viên xác minh."
                    )
                return _build_reject_result(
                    category=hold_cat,
                    reason=hold_reason,
                    confidence=conf,
                    severity="low",
                    detected_language=det_lang,
                    skip_strike=True,
                )

            ai_uni = str(parsed.get("university") or "").strip()[:180]
            extracted_meta = {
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
                "moderation_category": category,
                "moderation_reason": None,
                "moderation_confidence": conf,
                "severity": "low",
                "detected_language": det_lang,
                "metadata": extracted_meta,
                "full_text_clean": profile.get("full_text_clean", ""),
            }
        except Exception as exc:
            logger.warning("[PreScreener] Gemini attempt fallback: %s", exc)
            continue

    return _offline_or_hold_decision(profile, heur_meta, skip_ai)
