# -*- coding: utf-8 -*-
"""Exam blueprint/generation executor."""
from __future__ import annotations
import asyncio, os, re, uuid
from typing import Any, Dict, List, Optional
from urllib.parse import quote
import httpx
try:
    from ...copilot_media import CHAT_EXPORTS_DIR, save_questions_docx_file, slugify_vietnamese_filename
except (ImportError, ValueError):
    try:
        from src.copilot_media import CHAT_EXPORTS_DIR, save_questions_docx_file, slugify_vietnamese_filename
    except ImportError:
        from copilot_media import CHAT_EXPORTS_DIR, save_questions_docx_file, slugify_vietnamese_filename
try:
    from ..dev_db_fallback import (fallback_doc_chapters, fallback_get_documents_by_ids,
                                   fallback_list_documents, fallback_query_doc_chunks, is_cross_db_fallback_allowed)
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import (fallback_doc_chapters, fallback_get_documents_by_ids,
                                               fallback_list_documents, fallback_query_doc_chunks, is_cross_db_fallback_allowed)
try:
    from ..error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS
except (ImportError, ValueError):
    from src.quanta_v3.error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS
from .common import (
    AI_DB, DOCS_DB, _clean_alpha_tokens, build_internal_headers, can_access_document, db_query,
    document_service_url, escape_like, exam_service_url, get_system_feature_flags, has_backing_store,
    http_get_json, http_json_with_status, http_post_json, match_text_score, norm_result,
    parse_bool_arg, parse_bounded_int, rag_service_url, resolve_verified_user_profile,
)
from .exam_helpers import (
    inspect_exam_async, inspect_exam_sync, list_exams_sync, load_saved_exam_questions_async,
    load_saved_exam_questions_sync, load_workspace_and_chat_questions_async,
    load_workspace_and_chat_questions_sync, normalize_questions_for_export, write_bytes_sync,
)

from .exam_exec_list import _normalize_exam_topic_query
from .exam_exec_reconcile import _reconcile_book_against_topic_async, infer_requested_book_topic
_EE_FACADE_MOD = None
def _ee():
    if _EE_FACADE_MOD is not None:
        return _EE_FACADE_MOD
    from . import exam_exec as _m
    return _m


_SECTION_TYPE_ALIASES: Dict[str, str] = {
    "SINGLE_CHOICE": "SINGLE_CHOICE",
    "MCQ": "SINGLE_CHOICE",
    "MULTIPLE_CHOICE": "SINGLE_CHOICE",
    "SINGLE": "SINGLE_CHOICE",
    "MULTIPLE_RESPONSE": "MULTIPLE_RESPONSE",
    "MULTI_CHOICE": "MULTIPLE_RESPONSE",
    "MULTI_RESPONSE": "MULTIPLE_RESPONSE",
    "TRUE_FALSE_GROUP": "TRUE_FALSE_GROUP",
    "TRUE_FALSE": "TRUE_FALSE_GROUP",
    "TF": "TRUE_FALSE_GROUP",
    "GROUP_PASSAGE": "GROUP_PASSAGE",
    "PASSAGE": "GROUP_PASSAGE",
    "CLOZE": "GROUP_PASSAGE",
    "READING": "GROUP_PASSAGE",
    "SHORT_ANSWER": "SHORT_ANSWER",
    "SHORT": "SHORT_ANSWER",
    "FILL_BLANK": "SHORT_ANSWER",
    "MATCHING": "MATCHING",
    "MATCH": "MATCHING",
    "ESSAY": "ESSAY",
    "WRITTEN": "ESSAY",
}


def _normalize_exam_sections(raw_sections: Any) -> tuple[Optional[List[Dict[str, Any]]], int, Optional[str]]:
    if raw_sections is None or raw_sections == "":
        return None, 0, None
    if not isinstance(raw_sections, list):
        return None, 0, "INVALID_QUESTION_COUNT"
    out: List[Dict[str, Any]] = []
    total = 0
    for idx, sec in enumerate(raw_sections):
        if not isinstance(sec, dict):
            continue
        raw_qt = str(sec.get("questionType") or sec.get("question_type") or "SINGLE_CHOICE").strip().upper()
        norm_qt = _SECTION_TYPE_ALIASES.get(raw_qt, raw_qt)
        q_cnt, ok_cnt = parse_bounded_int(
            sec.get("totalQuestions") if sec.get("totalQuestions") is not None else sec.get("total_questions"),
            None,
            min_val=1,
            max_val=200,
        )
        if not ok_cnt or q_cnt is None:
            return None, 0, "INVALID_QUESTION_COUNT"
        total += q_cnt
        out.append({
            **sec,
            "order": sec.get("order") or (idx + 1),
            "questionType": norm_qt,
            "totalQuestions": q_cnt,
        })
    if total > 200:
        return None, total, "INVALID_QUESTION_COUNT"
    return (out if out else None), total, None


async def exec_exam_generate(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    mode = str(args.get("mode") or "ui_workflow").strip().lower()
    explicit_book_id = str(args.get("bookId") or args.get("documentId") or "").strip()
    explicit_book_name = str(args.get("bookName") or args.get("documentName") or "").strip()
    active_book_id = str(ctx.get("documentId") or ctx.get("activeBookId") or "").strip()
    active_book_name = str(ctx.get("documentName") or ctx.get("activeBookName") or "").strip()
    book_id = explicit_book_id or active_book_id
    book_name = explicit_book_name or (active_book_name if (not explicit_book_id or explicit_book_id == active_book_id) else "")

    if not book_id and not book_name:
        return norm_result(
            False,
            error="NO_ACTIVE_BOOK",
            extra={"hint": "Chưa xác định giáo trình nguồn. Thầy/Cô vui lòng chọn giáo trình từ thư viện trước khi lập ma trận hoặc sinh đề ạ."},
        )

    q_num: Optional[int] = None
    raw_q_arg = args.get("questionCount")
    if raw_q_arg is not None:
        q_num, q_ok = parse_bounded_int(raw_q_arg, None, min_val=1, max_val=200)
        if not q_ok or q_num is None:
            return norm_result(
                False,
                error="INVALID_QUESTION_COUNT",
                extra={"hint": "Số lượng câu hỏi phải là số nguyên dương từ 1 đến 200 câu."},
            )
    typed_vals: Dict[str, int] = {}
    for cnt_key in (
        "mcqCount", "essayCount", "trueFalseCount", "shortAnswerCount", "matchingCount",
        "mcq_count", "essay_count", "true_false_count", "short_answer_count", "matching_count",
    ):
        if args.get(cnt_key) is not None and args.get(cnt_key) != "":
            c_val, cnt_ok = parse_bounded_int(args.get(cnt_key), None, min_val=0, max_val=200)
            if not cnt_ok or c_val is None:
                return norm_result(
                    False,
                    error="INVALID_QUESTION_COUNT",
                    extra={"hint": f"Số câu thành phần `{cnt_key}` phải là số nguyên từ 0 đến 200."},
                )
            typed_vals[cnt_key] = c_val
    typed_sum_chk = (
        (typed_vals.get("mcqCount") if "mcqCount" in typed_vals else typed_vals.get("mcq_count", 0))
        + (typed_vals.get("essayCount") if "essayCount" in typed_vals else typed_vals.get("essay_count", 0))
        + (typed_vals.get("trueFalseCount") if "trueFalseCount" in typed_vals else typed_vals.get("true_false_count", 0))
        + (typed_vals.get("shortAnswerCount") if "shortAnswerCount" in typed_vals else typed_vals.get("short_answer_count", 0))
        + (typed_vals.get("matchingCount") if "matchingCount" in typed_vals else typed_vals.get("matching_count", 0))
    )
    has_explicit_mcq = ("mcqCount" in typed_vals) or ("mcq_count" in typed_vals)
    if typed_sum_chk > 200:
        return norm_result(
            False,
            error="INVALID_QUESTION_COUNT",
            extra={"hint": f"Tổng số câu thành phần ({typed_sum_chk}) vượt quá giới hạn tối đa 200 câu."},
        )
    norm_sections, sections_sum, sec_err = _normalize_exam_sections(args.get("sections"))
    if sec_err:
        return norm_result(
            False,
            error=sec_err,
            extra={"hint": "Số câu hỏi trong `sections` phải là số nguyên dương và tổng không vượt quá 200 câu."},
        )
    if q_num is not None:
        if sections_sum > 0 and sections_sum != q_num:
            return norm_result(
                False,
                error="QUESTION_COUNT_MISMATCH",
                extra={"hint": f"Tổng số câu trong các phần `sections` ({sections_sum}) không khớp với questionCount ({q_num})."},
            )
        if typed_sum_chk > 0 and (typed_sum_chk > q_num or (has_explicit_mcq and typed_sum_chk != q_num)):
            return norm_result(
                False,
                error="QUESTION_COUNT_MISMATCH",
                extra={"hint": f"Tổng số câu thành phần ({typed_sum_chk}) không khớp với questionCount ({q_num})."},
            )
    bloom_parts: Dict[str, int] = {}
    raw_bloom_arg = args.get("bloomRatio")
    has_bloom_input = False
    if isinstance(raw_bloom_arg, str) and raw_bloom_arg.strip():
        has_bloom_input = True
        b_tokens = [p.strip().rstrip("%") for p in re.split(r"[/,;|]+", raw_bloom_arg.strip()) if p.strip()]
        if len(b_tokens) != 4:
            return norm_result(
                False,
                error="INVALID_BLOOM_RATIO",
                extra={"hint": "Chuỗi `bloomRatio` phải gồm đúng 4 số nguyên (ví dụ `'30/40/20/10'`) có tổng bằng 100%."},
            )
        for b_key, raw_tok in zip(("know", "understand", "apply", "analyze"), b_tokens):
            b_val, b_ok = parse_bounded_int(raw_tok, None, min_val=0, max_val=100)
            if not b_ok or b_val is None:
                return norm_result(
                    False,
                    error="INVALID_BLOOM_RATIO",
                    extra={"hint": f"Tỷ lệ Bloom `{b_key}` phải là số nguyên từ 0 đến 100."},
                )
            bloom_parts[b_key] = b_val
    elif isinstance(raw_bloom_arg, dict) and raw_bloom_arg:
        has_bloom_input = True
        alias_map = {
            "know": ("know", "nhanBiet", "remember"),
            "understand": ("understand", "thongHieu"),
            "apply": ("apply", "vanDung"),
            "analyze": ("analyze", "phanTich"),
        }
        for b_key, aliases in alias_map.items():
            raw_v = next((raw_bloom_arg[a] for a in aliases if a in raw_bloom_arg and raw_bloom_arg[a] not in (None, "")), 0)
            b_val, b_ok = parse_bounded_int(raw_v, None, min_val=0, max_val=100)
            if not b_ok or b_val is None:
                return norm_result(
                    False,
                    error="INVALID_BLOOM_RATIO",
                    extra={"hint": f"Tỷ lệ Bloom `{b_key}` phải là số nguyên từ 0 đến 100."},
                )
            bloom_parts[b_key] = b_val

    for b_key in ("know", "understand", "apply", "analyze"):
        if args.get(b_key) is not None and args.get(b_key) != "":
            has_bloom_input = True
            b_val, b_ok = parse_bounded_int(args.get(b_key), None, min_val=0, max_val=100)
            if not b_ok or b_val is None:
                return norm_result(
                    False,
                    error="INVALID_BLOOM_RATIO",
                    extra={"hint": f"Tỷ lệ Bloom `{b_key}` phải là số nguyên từ 0 đến 100."},
                )
            bloom_parts[b_key] = b_val

    if has_bloom_input:
        norm_bloom = {k: int(bloom_parts.get(k, 0)) for k in ("know", "understand", "apply", "analyze")}
        total_b = sum(norm_bloom.values())
        if total_b != 100:
            return norm_result(
                False,
                error="INVALID_BLOOM_RATIO",
                extra={"hint": f"Tổng 4 mức Bloom (know + understand + apply + analyze) phải đúng bằng 100% (hiện đang là {total_b}%). Hãy truyền đủ cả 4 mức có tổng bằng 100%."},
            )
        bloom_parts = norm_bloom

    uid = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    book_chk = await _ee()._verify_accessible_book_async(book_id, book_name, uid, email, ctx)
    if not book_chk.get("ok"):
        return norm_result(
            False,
            item_id=book_id,
            error=str(book_chk.get("error") or "DOCUMENT_NOT_FOUND"),
            extra={"hint": "Không tìm thấy giáo trình khớp trong thư viện. Thầy/Cô vui lòng kiểm tra lại danh sách giáo trình hiện có ạ."},
        )
    book_id = str(book_chk.get("bookId") or book_id)
    book_name = str(book_chk.get("bookName") or book_name)

    # Guard chống dính cứng activeBookId khác môn (dựa trên topicQuery sạch từ schema + xác thực nội dung từ doc.list/doc.searchRag)
    used_active_book = bool(active_book_id and book_id == active_book_id and (not explicit_book_name or explicit_book_name == active_book_name))
    cur_scr = str(ctx.get("currentScreen") or "").strip().lower()
    raw_chapter_in = str(args.get("chapterTitle") or args.get("chapter_title") or "").strip()
    raw_topic_in = str(args.get("topicQuery") or args.get("topic_query") or "").strip()
    clean_bname = re.sub(r"\.(?:pdf|docx?|pptx?|txt)\b", "", book_name or "", flags=re.IGNORECASE).strip()
    if not raw_topic_in and used_active_book and _user_message:
        raw_topic_in = infer_requested_book_topic(_user_message, clean_bname)
    elif not raw_topic_in and raw_chapter_in and not active_book_id and cur_scr not in ("review", "bank"):
        raw_topic_in = raw_chapter_in
    topic_q = _normalize_exam_topic_query(raw_topic_in)
    user_selected_id = str(ctx.get("_userSelectedBookId") or "").strip()
    verified_book_ids = {str(x).strip() for x in (ctx.get("_contentVerifiedBookIds") or []) if str(x).strip()}
    content_verified = bool(book_id and book_id in verified_book_ids)
    explicit_book_mentioned = bool(
        (user_selected_id and user_selected_id == book_id)
        or content_verified
        or (clean_bname and topic_q and match_text_score(clean_bname, topic_q) >= 0.55)
        or (clean_bname and _user_message and match_text_score(clean_bname, _user_message) >= 0.55)
    )
    if (used_active_book or not explicit_book_id or (topic_q and not explicit_book_mentioned)) and topic_q and not content_verified:
        explicit_other = bool(
            re.search(r"\b(?:môn|giáo\s*trình|sách|tài\s*liệu|cuốn)\b", _user_message or "", re.IGNORECASE)
            and not (active_book_name and any(t in _clean_alpha_tokens(active_book_name) for t in topic_q.split()))
        )
        topic_res = await _ee()._reconcile_book_against_topic_async(
            book_id,
            book_name,
            topic_q,
            uid,
            email,
            ctx,
            used_active_book=used_active_book,
            explicit_other_book=explicit_other,
            content_verified=content_verified,
            raw_topic_query=raw_topic_in,
        )
        if not topic_res.get("ok"):
            err_code = str(topic_res.get("error") or "AMBIGUOUS_BOOK_FOR_TOPIC")
            cands = topic_res.get("candidates") or []
            if err_code == "NO_BOOK_MATCHING_TOPIC":
                if cands:
                    cand_names = ", ".join(str(c.get("name") or "") for c in cands[:3] if c.get("name"))
                    hint_msg = (
                        "Chưa tìm thấy giáo trình trùng khớp hoàn toàn với chủ đề yêu cầu trong thư viện "
                        f"(khác với giáo trình đang mở). Các tài liệu gần nhất hiện có: {cand_names}. "
                        "Thầy/Cô vui lòng chọn hoặc nêu rõ tên giáo trình muốn dùng ạ."
                    )
                else:
                    hint_msg = (
                        "Không tìm thấy giáo trình nào trong thư viện hiện có phù hợp với chủ đề vừa nêu. "
                        "Thầy/Cô vui lòng tải lên đúng giáo trình hoặc chọn tên sách mong muốn ạ."
                    )
            else:
                hint_msg = (
                    "Tìm thấy nhiều giáo trình phù hợp chủ đề yêu cầu (khác với sách đang mở). "
                    "Thầy/Cô vui lòng nêu rõ tên giáo trình muốn dùng ạ."
                )
            return norm_result(
                False,
                error=err_code,
                extra={
                    "candidates": cands,
                    "hint": hint_msg,
                },
            )
        book_id = str(topic_res.get("bookId") or book_id)
        book_name = str(topic_res.get("bookName") or book_name)

    resolved_chapter = str(args.get("chapterTitle") or args.get("chapter") or "").strip()
    resolved_bloom_ratio = (
        {
            "know": bloom_parts.get("know", 0),
            "understand": bloom_parts.get("understand", 0),
            "apply": bloom_parts.get("apply", 0),
            "analyze": bloom_parts.get("analyze", 0),
        }
        if has_bloom_input
        else None
    )

    if mode == "blueprint":
        raw_total = q_num if q_num is not None else (sections_sum if sections_sum > 0 else (typed_sum_chk if typed_sum_chk > 0 else 20))
        norm_mcq_bp = typed_vals.get("mcqCount") if "mcqCount" in typed_vals else typed_vals.get("mcq_count")
        if norm_mcq_bp is None and sections_sum == 0 and typed_sum_chk == 0:
            norm_mcq_bp = int(raw_total)
        data = {
            "documentId": book_id,
            "documentName": book_name or "Giáo trình QuizGen AI",
            "chapter": resolved_chapter or "Toàn bộ giáo trình",
            "questionCount": int(raw_total),
            "bloomRatio": resolved_bloom_ratio if isinstance(resolved_bloom_ratio, dict) else {
                "know": bloom_parts.get("know", 30),
                "understand": bloom_parts.get("understand", 40),
                "apply": bloom_parts.get("apply", 20),
                "analyze": bloom_parts.get("analyze", 10),
            },
        }
        for bp_k, bp_v in (
            ("mcqCount", norm_mcq_bp),
            ("essayCount", typed_vals.get("essayCount") if "essayCount" in typed_vals else typed_vals.get("essay_count")),
            ("trueFalseCount", typed_vals.get("trueFalseCount") if "trueFalseCount" in typed_vals else typed_vals.get("true_false_count")),
            ("shortAnswerCount", typed_vals.get("shortAnswerCount") if "shortAnswerCount" in typed_vals else typed_vals.get("short_answer_count")),
            ("matchingCount", typed_vals.get("matchingCount") if "matchingCount" in typed_vals else typed_vals.get("matching_count")),
            ("sections", norm_sections),
            ("examStandard", args.get("examStandard") or args.get("exam_standard")),
            ("domain", args.get("domain")),
            ("pedagogicalPrompt", args.get("pedagogicalPrompt")),
        ):
            if bp_v is not None and bp_v != "":
                data[bp_k] = bp_v
        return norm_result(True, item_id=book_id, action={"type": "exam_blueprint", "data": data}, extra={"cardType": "exam_blueprint"})

    resolved_qcount = q_num if q_num is not None else (sections_sum if sections_sum > 0 else (typed_sum_chk if typed_sum_chk > 0 else None))
    resolved_mcq = typed_vals.get("mcqCount") if "mcqCount" in typed_vals else typed_vals.get("mcq_count")
    if resolved_mcq is None and resolved_qcount is not None and sections_sum == 0 and typed_sum_chk == 0:
        resolved_mcq = int(resolved_qcount)

    append_mode_arg = parse_bool_arg(args.get("appendMode") if "appendMode" in args else args.get("append_mode"), default=None)
    payload = {
        k: v
        for k, v in {
            "bookId": book_id,
            "bookName": book_name,
            "chapterTitle": resolved_chapter or None,
            "questionCount": resolved_qcount,
            "bloomRatio": resolved_bloom_ratio,
            "pedagogicalPrompt": args.get("pedagogicalPrompt"),
            "mcqCount": resolved_mcq,
            "essayCount": typed_vals.get("essayCount") if "essayCount" in typed_vals else typed_vals.get("essay_count"),
            "trueFalseCount": typed_vals.get("trueFalseCount") if "trueFalseCount" in typed_vals else typed_vals.get("true_false_count"),
            "shortAnswerCount": typed_vals.get("shortAnswerCount") if "shortAnswerCount" in typed_vals else typed_vals.get("short_answer_count"),
            "matchingCount": typed_vals.get("matchingCount") if "matchingCount" in typed_vals else typed_vals.get("matching_count"),
            "sections": norm_sections,
            "examStandard": args.get("examStandard") or args.get("exam_standard"),
            "domain": args.get("domain"),
            "appendMode": True if append_mode_arg is True else None,
        }.items()
        if v is not None and v != ""
    }
    v3_cmd = {
        "command": "exam.generate",
        "params": payload,
        "syncDomain": "exam",
        "deltaPayload": payload,
    }
    action = {
        "type": "virtual_hands",
        "data": {
            "targetScreen": "generate",
            "actionType": "exam_generation",
            "targetName": book_name or "Bước 2 Sinh đề",
            "intentSummary": f"Thiết lập và sinh đề thi từ {book_name or 'giáo trình đã chọn'}",
            "payload": payload,
            "v3Command": v3_cmd,
        },
    }
    return norm_result(
        True,
        item_id=book_id,
        action=action,
        extra={"v3_command": v3_cmd},
    )
