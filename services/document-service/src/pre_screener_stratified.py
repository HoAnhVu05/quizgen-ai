# -*- coding: utf-8 -*-
"""Stratified pre-screening orchestrator (dynamic _load_gemini_keys lookup)."""
from __future__ import annotations
import sys
from typing import Any, Callable, Dict, List, Optional
try:
    import httpx
except ImportError:
    httpx = None
try:
    from .metadata_extractor import _heuristic_extract_metadata
except ImportError:
    from metadata_extractor import _heuristic_extract_metadata
from .pre_screener_decisions import _offline_or_hold_decision, _run_gemini_turn_helper
from .pre_screener_profile import scan_full_text_and_image_profile
from .pre_screener_text import _build_reject_result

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

def _finalize_reject(res: Dict[str, Any], profile: Dict[str, Any]) -> Dict[str, Any]:
    if not res.get("passed", True):
        try:
            from .moderation_evidence import build_moderation_evidence
            res["moderation_evidence"] = build_moderation_evidence(profile, res)
        except Exception:
            pass
    return res


def screen_document_stratified(
    file_bytes: bytes,
    ext: str,
    filename: str,
    current_author: Optional[str] = None,
    skip_ai: bool = False,
    embed_fn: Optional[Callable[[List[str], str], Optional[List[List[float]]]]] = None,
    parsed_pages_override: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Kiểm duyệt tổng thể (tái sử dụng văn bản đã bóc tách/OCR qua `parsed_pages_override` để chỉ chạy ONNX đúng 1 lần):
    - Tầng 1A: Quét từ khóa xấu 8 ngôn ngữ + mật độ ảnh + Ra-đa Embedding E5 trên 100% đoạn.
    - Tầng 1B: Chỉ tham vấn Gemini Flash cho ca Làn Vàng (Hold) với đầy đủ đoạn nghi vấn & ảnh thân sách.
    """
    profile = scan_full_text_and_image_profile(
        file_bytes,
        ext,
        filename,
        embed_fn=embed_fn,
        run_embedding=True,
        parsed_pages_override=parsed_pages_override,
    )
    heur_meta = _heuristic_extract_metadata(filename, profile.get("sample_text", ""))

    # 1. File hoàn toàn rỗng: không có text và không có bất kỳ ảnh nào để OCR
    if profile["total_chars"] < 15 and not profile["has_any_images"]:
        return _finalize_reject(_build_reject_result(
            category="empty_unreadable",
            reason="Tài liệu không chứa văn bản hay hình ảnh có thể đọc được.",
            confidence=98,
            severity="low",
        ), profile)

    # 2. Kiểu 1 (Chắc chắn nói bậy / 18+ rõ ràng): KHÓA NGAY lập tức khi KHÔNG thuộc ngữ cảnh Y khoa / Sinh học / Luật hình sự
    # Ngoại lệ chống bắt nhầm OCR scan Toán/Học thuật: đúng 1 từ đơn rất ngắn (<= 3 ký tự, vd Tesseract đọc nhầm ký hiệu B_n -> "Đụ")
    # nằm giữa tài liệu có từ khóa học thuật rõ rệt -> chuyển xuống tầng Gemini đọc ngữ cảnh +-250 từ thẩm định thay vì khóa oan.
    hard_bad_cnt = int(profile.get("nsfw_hits", 0) or 0) + int(profile.get("profanity_hits", 0) or 0)
    kw_items_check = list(profile.get("keyword_context_items") or [])
    is_single_short_ocr_noise_in_academic = (
        hard_bad_cnt == 1
        and int(profile.get("academic_hits", 0) or 0) >= 2
        and len(kw_items_check) <= 1
        and all(len(str(it.get("term") or "").strip()) <= 3 for it in kw_items_check)
    )
    if hard_bad_cnt >= 1 and int(profile.get("medical_legal_hits", 0) or 0) == 0 and not is_single_short_ocr_noise_in_academic:
        return _finalize_reject(_build_reject_result(
            category="nsfw_explicit",
            reason="Phát hiện từ khóa 18+ hoặc ngôn từ chửi thề/tục tĩu rõ ràng không phù hợp môi trường học thuật.",
            confidence=96,
            severity="high",
        ), profile)


    # [Policy Combiner] Layer 1 tự quyết các ca RÕ RÀNG (không để Gemini lật kèo hoặc tốn API vô ích)
    clear_hard_comic = (
        bool(profile.get("suspected_image_or_manga"))
        and bool(profile.get("has_comic_image_profile"))
        and int(profile.get("comic_spam_hits", 0) or 0) >= 2
        and int(profile.get("academic_hits", 0) or 0) == 0
    )
    layer1_clear_block = bool(
        profile.get("raw_tech_junk")
        or profile.get("resume_pii_junk")
        or profile.get("raw_gibberish_junk")
        or clear_hard_comic
        or profile.get("embedding_risk") == "high"
    )
    if layer1_clear_block:
        return _finalize_reject(_offline_or_hold_decision(profile, heur_meta, skip_ai), profile)

    sample_txt = (profile.get("sample_text") or "").strip()
    thumbs: List[bytes] = profile.get("thumbnails_jpeg") or []
    comic_hits_cnt = int(profile.get("comic_spam_hits", 0) or 0)
    acad_hits_cnt = int(profile.get("academic_hits", 0) or 0)
    emb_margin_val = float(profile.get("embedding_margin", 0.0) or 0.0)
    profanity_cnt = int(profile.get("profanity_hits", 0) or 0)
    ambiguous_cnt = int(profile.get("ambiguous_hits", 0) or 0)
    needs_gemini_consult = bool(
        profile.get("suspected_image_or_manga")
        or profile.get("has_comic_image_profile")
        or profile.get("fn_comic_fiction")
        or profile.get("fn_nsfw")
        or (comic_hits_cnt >= 1 and acad_hits_cnt < 5 and emb_margin_val > -0.025)
        or profanity_cnt >= 1
        or ambiguous_cnt >= 1
        or int(profile.get("nsfw_hits", 0) or 0) >= 1
        or profile.get("embedding_risk") == "suspect"
        or (not profile.get("embedding_available", True) and acad_hits_cnt < 2)
        or len(sample_txt) < 180
    )
    if not needs_gemini_consult:
        res_clean = _offline_or_hold_decision(profile, heur_meta, skip_ai)
        res_clean["full_text_clean"] = profile.get("full_text_clean", "")
        return res_clean

    keys = [] if skip_ai else _ps_mod()._load_gemini_keys()
    if _ps_mod().httpx is None or not keys or (not sample_txt and not thumbs):
        return _finalize_reject(_offline_or_hold_decision(profile, heur_meta, skip_ai), profile)

    emb_cat = profile.get("embedding_category") or "none"
    emb_top_p = float(profile.get("embedding_top_neg_prob", 0.0) or 0.0)
    nsfw_cnt = int(profile.get("nsfw_hits", 0) or 0)
    kw_context_items: List[Dict[str, str]] = list(profile.get("keyword_context_items") or [])
    has_kw_alert = bool(nsfw_cnt >= 1 or profanity_cnt >= 1 or ambiguous_cnt >= 1)


    def _run_gemini_turn(kw_batch: Optional[List[Dict[str, str]]]) -> Dict[str, Any]:
        return _run_gemini_turn_helper(
            kw_batch, filename=filename, current_author=current_author, profile=profile,
            heur_meta=heur_meta, skip_ai=skip_ai, keys=keys, sample_txt=sample_txt, thumbs=thumbs,
            emb_cat=emb_cat, emb_top_p=emb_top_p, nsfw_cnt=nsfw_cnt, profanity_cnt=profanity_cnt,
            ambiguous_cnt=ambiguous_cnt, acad_hits_cnt=acad_hits_cnt, has_kw_alert=has_kw_alert,
        )


    if kw_context_items:
        # Gom tối đa 6 vị trí nhạy cảm (±550 ký tự/mục, tối đa 4 lượt = 24 đoạn) gửi AI kiểm tra trước:
        # - Hễ có BẤT KỲ đoạn nào trong 24 đoạn bị AI đánh fail -> KẾT LUẬN VI PHẠM ngay (không chỉ cách ly nhẹ).
        # - Chỉ khi cả 24 đoạn gửi AI đều PASS mà tổng số điểm nghi ngờ toàn tệp vẫn > 24
        #   -> chuyển Khu cách ly (skip_strike=True) để Admin rà soát thêm phần vượt ngưỡng.
        has_overflow_beyond_24 = len(kw_context_items) > 24
        capped_items = kw_context_items[:24]
        batch_size = 6
        last_pass_res: Optional[Dict[str, Any]] = None
        for b_start in range(0, len(capped_items), batch_size):
            batch_slice = capped_items[b_start:b_start + batch_size]
            turn_res = _run_gemini_turn(batch_slice)
            if not turn_res.get("passed", False):
                return _finalize_reject(turn_res, profile)
            last_pass_res = turn_res
        if has_overflow_beyond_24:
            return _finalize_reject(_build_reject_result(
                category="nsfw_explicit",
                reason="Đã kiểm tra 24 đoạn đại diện với AI (tạm hợp lệ), nhưng toàn tệp có hơn 24 vị trí nhạy cảm chưa quét hết; tạm chuyển vào Khu cách ly để Quản trị viên duyệt trước khi phát hành.",
                confidence=78,
                severity="low",
                detected_language=(last_pass_res or {}).get("detected_language", "auto"),
                skip_strike=True,
            ), profile)
        if last_pass_res is not None:
            return last_pass_res

    return _finalize_reject(_run_gemini_turn(None), profile)
