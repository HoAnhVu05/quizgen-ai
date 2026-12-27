# -*- coding: utf-8 -*-
"""Exam question review/edit/approve executor."""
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


_EE_FACADE_MOD = None

def _ee():
    if _EE_FACADE_MOD is not None:
        return _EE_FACADE_MOD
    from . import exam_exec as _m
    return _m


_OPTION_QUESTION_TYPES = {"SINGLE_CHOICE", "MULTIPLE_RESPONSE", "GROUP_PASSAGE"}


def _normalize_question_patch_fields(patch_data: Dict[str, Any], *, for_bank_put: bool = False) -> Dict[str, Any]:
    """Chuẩn hóa patch câu hỏi khi đổi loại (ví dụ SINGLE_CHOICE <-> ESSAY) để xóa sạch trường cũ."""
    clean = {k: v for k, v in patch_data.items() if v is not None}
    if "questionText" in clean and "question" not in clean:
        clean["question"] = clean["questionText"]
    qtype = str(clean.get("questionType") or "").strip().upper()
    if qtype:
        clean["questionType"] = qtype
        if not clean.get("answerMode"):
            if qtype == "ESSAY":
                clean["answerMode"] = "WRITTEN"
            elif qtype in ("TRUE_FALSE_GROUP", "SHORT_ANSWER"):
                clean["answerMode"] = "OMR_2025"
            else:
                clean["answerMode"] = "MCQ_OMR"
        if qtype not in _OPTION_QUESTION_TYPES:
            if "options" not in clean:
                clean["options"] = []
            if "correctAnswerId" not in clean:
                clean["correctAnswerId"] = ""
            if for_bank_put and "correctAnswerIds" not in clean:
                clean["correctAnswerIds"] = []
        if for_bank_put:
            if qtype != "MULTIPLE_RESPONSE" and "correctAnswerIds" not in clean:
                clean["correctAnswerIds"] = []
            if qtype != "TRUE_FALSE_GROUP" and "statements" not in clean:
                clean["statements"] = []
            if qtype != "MATCHING" and "matchingPairs" not in clean:
                clean["matchingPairs"] = []
            if qtype != "SHORT_ANSWER" and "shortAnswer" not in clean:
                clean["shortAnswer"] = ""
            if qtype != "ESSAY":
                if "sampleAnswer" not in clean:
                    clean["sampleAnswer"] = ""
                if "essayRubric" not in clean:
                    clean["essayRubric"] = []
                if "answerLines" not in clean:
                    clean["answerLines"] = 0
    return clean


async def exec_exam_review_action(args: Dict[str, Any], _ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    rev_action = str(args.get("reviewAction") or "approve_all").strip()
    valid_actions = (
        "approve", "reject", "approve_all", "select_question", "proceed_to_bank",
        "patch_question", "delete_exam", "create_question", "delete_question", "generate_variants",
    )
    if rev_action not in valid_actions:
        return norm_result(False, error=f"INVALID_REVIEW_ACTION:{rev_action}")

    ctx_safe = _ctx or {}
    uid = str(ctx_safe.get("userId") or ctx_safe.get("userEmail") or "").strip()
    email = str(ctx_safe.get("userEmail") or "").strip().lower()
    role = str(ctx_safe.get("userRole") or ctx_safe.get("role") or "lecturer").strip().lower()
    target_scr = "bank" if str(args.get("targetScreen") or "").strip().lower() == "bank" else "review"
    headers = build_internal_headers(uid, email, role, ctx_safe)

    if rev_action == "delete_exam":
        ex_id = str(args.get("examId") or args.get("exam_id") or "").strip()
        if not ex_id:
            return norm_result(False, error="MISSING_EXAM_ID")
        res = await _ee().http_json_with_status("DELETE", f"{exam_service_url()}/exams/{quote(ex_id, safe='')}", headers=headers, timeout=5.0)
        if not res.get("ok"):
            return norm_result(False, item_id=ex_id, error=str(res.get("error") or "DELETE_EXAM_FAILED"))
        payload = {"reviewAction": "delete_exam", "examId": ex_id, "alreadyExecutedByBackend": True}
        v3_cmd = {"command": "exam.review", "targetScreen": "bank", "params": payload, "syncDomain": "qbank", "deltaPayload": {**payload, "deleted": True}}
        return norm_result(True, item_id=ex_id, action={"type": "virtual_hands", "data": {"targetScreen": "bank", "actionType": "v3_command", "intentSummary": f"Xóa đề thi {ex_id}", "payload": payload, "v3Command": v3_cmd}}, extra={"v3_command": v3_cmd})

    if rev_action == "create_question":
        qdata = dict(args.get("questionData") if isinstance(args.get("questionData"), dict) else (args.get("patch") if isinstance(args.get("patch"), dict) else {}))
        q_text = str(qdata.get("question") or qdata.get("question_text") or args.get("note") or "").strip()
        if not q_text:
            return norm_result(False, error="MISSING_QUESTION_TEXT")
        q_body: Dict[str, Any] = {
            **qdata,
            "question": q_text,
            "textbookName": qdata.get("textbookName") or args.get("subject") or args.get("title") or "Ngân hàng Giảng viên",
            "bloomLevel": qdata.get("bloomLevel") or "Thông hiểu",
            "options": qdata.get("options") or [],
            "status": qdata.get("status") or "approved",
        }
        res = await _ee().http_json_with_status("POST", f"{exam_service_url()}/questions", headers=headers, json_body=q_body, timeout=5.0)
        if not res.get("ok"):
            return norm_result(False, error=str(res.get("error") or "CREATE_QUESTION_FAILED"))
        created_q = res.get("data") if isinstance(res.get("data"), dict) else q_body
        qid_new = str(created_q.get("id") or "")
        payload = {"reviewAction": "create_question", "questionId": qid_new, "question": created_q, "alreadyExecutedByBackend": True}
        v3_cmd = {"command": "exam.review", "targetScreen": "bank", "params": payload, "syncDomain": "qbank", "deltaPayload": payload}
        return norm_result(True, item_id=qid_new, items=[created_q], action={"type": "virtual_hands", "data": {"targetScreen": "bank", "actionType": "v3_command", "intentSummary": "Tạo câu hỏi mới vào Ngân hàng đề", "payload": payload, "v3Command": v3_cmd}}, extra={"question": created_q, "v3_command": v3_cmd})

    if rev_action == "generate_variants":
        ex_id = str(args.get("examId") or args.get("exam_id") or "").strip()
        code_cnt, c_ok = parse_bounded_int(args.get("codeCount") or args.get("examCodeCount"), 4, min_val=1, max_val=24)
        if not c_ok or code_cnt is None:
            return norm_result(False, error="INVALID_CODE_COUNT")
        ws_qs = list(ctx_safe.get("workspaceQuestions")) if isinstance(ctx_safe.get("workspaceQuestions"), list) else []
        if ex_id:
            prof = await asyncio.to_thread(_ee().resolve_verified_user_profile, uid, email, ctx_safe)
            loaded = await load_saved_exam_questions_async(prof, ex_id, str(args.get("title") or ""), False, ctx_safe, http_get_fn=_ee().http_get_json)
            ws_qs = loaded.get("questions") or ws_qs
        if not ws_qs:
            return norm_result(False, error="NO_QUESTIONS_FOR_VARIANTS")
        v_body = {"questions": normalize_questions_for_export(ws_qs), "examCodeCount": code_cnt, "shuffleQuestions": True, "shuffleOptions": True}
        res = await _ee().http_json_with_status("POST", f"{exam_service_url()}/generate-variants", headers=headers, json_body=v_body, timeout=6.0)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return norm_result(False, item_id=ex_id, error=str(res.get("error") or "GENERATE_VARIANTS_FAILED"))
        vlist = list(res["data"].get("variants") or [])
        payload = {"reviewAction": "generate_variants", "examId": ex_id, "codeCount": code_cnt, "variantsCount": len(vlist), "alreadyExecutedByBackend": True}
        v3_cmd = {"command": "exam.review", "targetScreen": "bank", "params": payload, "syncDomain": "qbank", "deltaPayload": {**payload, "variants": vlist}}
        return norm_result(True, item_id=ex_id, items=vlist, action={"type": "virtual_hands", "data": {"targetScreen": "bank", "actionType": "v3_command", "intentSummary": f"Trộn {code_cnt} mã đề thi", "payload": payload, "v3Command": v3_cmd}}, extra={"variants": vlist, "v3_command": v3_cmd})

    q_idx: Optional[int] = None
    if args.get("questionIndex") is not None:
        q_idx, q_idx_ok = parse_bounded_int(args.get("questionIndex"), None, min_val=1, max_val=500)
        if not q_idx_ok or q_idx is None:
            return norm_result(
                False,
                error="INVALID_QUESTION_INDEX",
                extra={"hint": "Số thứ tự câu hỏi (`questionIndex`) phải là số nguyên dương từ 1 trở lên."},
            )
    if rev_action in ("approve", "reject", "select_question", "patch_question", "delete_question"):
        qid_chk = str(args.get("questionId") or "").strip()
        if not qid_chk and q_idx is None:
            return norm_result(False, error="MISSING_QUESTION_ID")

    loaded_pool: List[Any] = list(ctx_safe.get("workspaceQuestions")) if isinstance(ctx_safe.get("workspaceQuestions"), list) else []
    if target_scr != "bank" and not ctx_safe.get("_hasEarlierExamGen"):
        ui_s3 = ((ctx_safe.get("uiSnapshot") or {}).get("step3_review") or {}) if isinstance(ctx_safe.get("uiSnapshot"), dict) else {}
        explicit_s3 = ctx_safe.get("step3QuestionsCount") if ctx_safe.get("step3QuestionsCount") is not None else ui_s3.get("totalQuestions")
        ws_qs = loaded_pool if loaded_pool else None
        if explicit_s3 is not None:
            s3_parsed, _ = parse_bounded_int(explicit_s3, 0, min_val=0, clamp=True)
            if int(s3_parsed or 0) <= 0 and not ws_qs:
                return norm_result(False, error="NO_QUESTIONS_IN_REVIEW")
        uid_s3 = str(ctx_safe.get("userId") or ctx_safe.get("userEmail") or "").strip()
        if explicit_s3 is None and not ws_qs and not uid_s3 and rev_action in ("approve_all", "proceed_to_bank"):
            return norm_result(False, error="NO_QUESTIONS_IN_REVIEW")
        if uid_s3 and explicit_s3 is None and not ws_qs and rev_action != "delete_question":
            email_s3 = str(ctx_safe.get("userEmail") or "").strip().lower()
            prof = await asyncio.to_thread(_ee().resolve_verified_user_profile, uid_s3, email_s3, ctx_safe)
            bundle = await _ee().load_workspace_and_chat_questions_async(prof, uid_s3, email_s3, "", ctx_safe, http_get_fn=_ee().http_get_json)
            loaded_pool = bundle["ws_qs"] or []
            if not bundle["ws_qs"]:
                return norm_result(False, error="NO_QUESTIONS_IN_REVIEW")

    if rev_action == "delete_question":
        qid_del = str(args.get("questionId") or "").strip()
        if not qid_del and q_idx is not None and 0 <= q_idx - 1 < len(loaded_pool) and isinstance(loaded_pool[q_idx - 1], dict):
            qid_del = str(loaded_pool[q_idx - 1].get("id") or "").strip()
        if not qid_del:
            return norm_result(False, error="MISSING_QUESTION_ID")
        st_body = {"status": "rejected", "lecturerId": uid or "lecturer", "reason": str(args.get("note") or args.get("reason") or "Xóa/loại bỏ câu hỏi theo yêu cầu").strip()}
        res_del = await _ee().http_json_with_status("PATCH", f"{exam_service_url()}/questions/{quote(qid_del, safe='')}/status", headers=headers, json_body=st_body, timeout=5.0)
        if not res_del.get("ok"):
            return norm_result(False, item_id=qid_del, error=str(res_del.get("error") or "DELETE_QUESTION_FAILED"))
        sync_dom = "qbank" if target_scr == "bank" else "exam"
        payload = {"reviewAction": "delete_question", "questionId": qid_del, "alreadyExecutedByBackend": True}
        v3_cmd = {"command": "exam.review", "targetScreen": target_scr, "params": payload, "syncDomain": sync_dom, "deltaPayload": {**payload, "deleted": True}}
        return norm_result(True, item_id=qid_del, action={"type": "virtual_hands", "data": {"targetScreen": target_scr, "actionType": "v3_command", "intentSummary": f"Xóa/từ chối câu hỏi {qid_del}", "payload": payload, "v3Command": v3_cmd}}, extra={"v3_command": v3_cmd})

    if rev_action == "patch_question":
        qid = str(args.get("questionId") or "").strip()
        if not qid and q_idx is not None:
            if 0 <= q_idx - 1 < len(loaded_pool) and isinstance(loaded_pool[q_idx - 1], dict):
                qid = str(loaded_pool[q_idx - 1].get("id") or "").strip()
        if not qid and q_idx is None:
            return norm_result(False, error="MISSING_QUESTION_ID")
        patch_data = args.get("patch") if isinstance(args.get("patch"), dict) else {}
        clean_patch = _normalize_question_patch_fields(patch_data, for_bank_put=(target_scr == "bank"))
        if not clean_patch:
            return norm_result(
                False,
                error="MISSING_PATCH_FIELDS",
                extra={"hint": "Thiếu nội dung trường cần chỉnh sửa trong `patch`."},
            )
        auto_exec_parsed = parse_bool_arg(args.get("autoExecute"), default=False)
        persisted_bank = False
        if target_scr == "bank" and qid:
            put_body = {**clean_patch, "lecturerId": uid or "lecturer", "editReason": str(args.get("note") or "Cập nhật câu hỏi từ Quanta").strip()}
            res_put = await _ee().http_json_with_status("PUT", f"{exam_service_url()}/questions/{quote(qid, safe='')}", headers=headers, json_body=put_body, timeout=5.0)
            if not res_put.get("ok"):
                return norm_result(False, item_id=qid, error=str(res_put.get("error") or "PATCH_QUESTION_FAILED"))
            persisted_bank = True
        data = {
            "questionId": qid or f"idx-{q_idx}",
            **({"questionIndex": q_idx} if q_idx is not None else {}),
            "diffSummary": str(args.get("note") or "Tinh chỉnh câu hỏi theo yêu cầu"),
            "autoExecute": bool(auto_exec_parsed or persisted_bank),
            "patch": clean_patch,
            **({"alreadyExecutedByBackend": True} if persisted_bank else {}),
        }
        sync_dom = "qbank" if target_scr == "bank" else "exam"
        return norm_result(
            True,
            item_id=qid,
            action={"type": "patch_question", "data": data},
            extra={
                "v3_command": {
                    "command": "exam.review",
                    "targetScreen": target_scr,
                    "params": {"reviewAction": "patch_question", **data},
                    "syncDomain": sync_dom,
                    "deltaPayload": data,
                }
            },
        )

    payload = {
        k: v
        for k, v in {
            "reviewAction": rev_action,
            "questionId": args.get("questionId"),
            "questionIndex": args.get("questionIndex"),
            "note": args.get("note"),
        }.items()
        if v is not None and v != ""
    }
    action = {
        "type": "virtual_hands",
        "data": {
            "targetScreen": "review",
            "actionType": "review_workspace_action",
            "intentSummary": f"Thực hiện thao tác duyệt đề ({rev_action}) tại Bước 3",
            "payload": payload,
        },
    }
    return norm_result(
        True,
        item_id=str(args.get("questionId") or ""),
        action=action,
        extra={
            "v3_command": {
                "command": "exam.review",
                "params": payload,
                "syncDomain": "exam",
                "deltaPayload": payload,
            }
        },
    )
