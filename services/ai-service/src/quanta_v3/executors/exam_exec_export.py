# -*- coding: utf-8 -*-
"""Exam DOCX/PDF/QTI/OMR export executor."""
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


async def exec_exam_export(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    bank_action = str(args.get("bankAction") or args.get("bank_action") or "").strip().lower()
    fmt = str(args.get("format") or ("save" if bank_action == "save" else "docx")).strip().lower()
    if fmt == "zip":
        fmt = "qti"
    if bank_action == "save":
        fmt = "save"
    if fmt not in SUPPORTED_EXAM_EXPORT_FORMATS:
        return norm_result(
            False,
            error=f"UNSUPPORTED_EXPORT_FORMAT:{fmt}",
            extra={"hint": f"Định dạng '{fmt}' không hợp lệ. Chỉ hỗ trợ: {', '.join(SUPPORTED_EXAM_EXPORT_FORMATS)}."},
        )
    if fmt == "save":
        uid_sv = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
        email_sv = str(ctx.get("userEmail") or "").strip().lower()
        exam_id_sv = str(args.get("examId") or args.get("exam_id") or "").strip()
        prof_sv = await asyncio.to_thread(_ee().resolve_verified_user_profile, uid_sv, email_sv, ctx)
        raw_arg_qs = args.get("questions") if isinstance(args.get("questions"), list) else []
        if raw_arg_qs:
            qs_sv = normalize_questions_for_export(raw_arg_qs)
            ws_meta_sv: Dict[str, Any] = {}
            title_sv = str(args.get("examTitle") or args.get("title") or ctx.get("examTitle") or "Đề thi trắc nghiệm").strip()
        else:
            bundle_sv = await _ee().load_workspace_and_chat_questions_async(prof_sv, uid_sv, email_sv, exam_id_sv, ctx, http_get_fn=_ee().http_get_json)
            ws_meta_sv = bundle_sv.get("ws_meta") if isinstance(bundle_sv.get("ws_meta"), dict) else {}
            picked_qs = (
                bundle_sv.get("ws_qs")
                or bundle_sv.get("exam_db_qs")
                or bundle_sv.get("job_qs")
                or bundle_sv.get("chat_qs")
                or []
            )
            qs_sv = normalize_questions_for_export(picked_qs)
            title_sv = str(
                args.get("examTitle")
                or args.get("title")
                or bundle_sv.get("title")
                or ws_meta_sv.get("examTitle")
                or ctx.get("examTitle")
                or ctx.get("documentName")
                or "Đề thi trắc nghiệm"
            ).strip()
        if not qs_sv:
            return norm_result(
                False,
                error="NO_QUESTIONS_TO_SAVE",
                extra={"hint": "Chưa có câu hỏi nào trong phiên làm việc để lưu thành đề thi. Thầy/Cô vui lòng tạo hoặc mở bộ câu hỏi trước ạ."},
            )
        new_eid_req = exam_id_sv or f"exam-{uuid.uuid4().hex[:8]}"
        code_cnt_sv = int(parse_bounded_int(args.get("codeCount") or args.get("examCodeCount"), 4, min_val=1, max_val=24, clamp=True)[0] or 4)
        codes_sv = [str(101 + i) for i in range(code_cnt_sv)]
        save_payload = {
            "id": new_eid_req,
            "userId": uid_sv,
            "user_id": uid_sv,
            "userEmail": email_sv,
            "title": title_sv,
            "subject": str(args.get("subject") or ws_meta_sv.get("subjectName") or ctx.get("documentName") or "Chưa đặt tên học phần"),
            "faculty": str(args.get("facultyName") or ws_meta_sv.get("facultyName") or prof_sv.get("faculty") or "Khoa Công nghệ Thông tin"),
            "university": str(args.get("universityName") or ws_meta_sv.get("universityName") or prof_sv.get("university") or "TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM"),
            "durationMinutes": int(parse_bounded_int(args.get("duration") or ws_meta_sv.get("examDuration"), 60, min_val=1, max_val=600, clamp=True)[0] or 60),
            "examCodes": codes_sv,
            "selectedQuestionIds": [str(q.get("id") or f"q-{i+1}") for i, q in enumerate(qs_sv) if isinstance(q, dict)],
            "format": "docx",
            "questions": qs_sv,
        }
        headers_sv = build_internal_headers(uid_sv, email_sv, prof_sv.get("role") or "lecturer", ctx)
        res_sv = await _ee().http_json_with_status("POST", f"{exam_service_url()}/exams/save", headers=headers_sv, json_body=save_payload, timeout=10.0)
        if not res_sv.get("ok"):
            return norm_result(
                False,
                error=str(res_sv.get("error") or "SAVE_EXAM_FAILED"),
                extra={"hint": "Chưa lưu được đề thi vào Kho Đề thi chính thức. Thầy/Cô vui lòng thử lại sau ít giây ạ."},
            )
        rdata_sv = res_sv.get("data") if isinstance(res_sv.get("data"), dict) else {}
        saved_exam_obj = rdata_sv.get("exam") if isinstance(rdata_sv.get("exam"), dict) else {}
        new_exam_id = str(rdata_sv.get("id") or rdata_sv.get("exam_id") or saved_exam_obj.get("id") or new_eid_req).strip()
        save_delta = {
            "examId": new_exam_id,
            "examTitle": title_sv,
            "format": "save",
            "bankAction": "save",
            "questionCount": len(qs_sv),
            "alreadyExecutedByBackend": True,
        }
        return norm_result(
            True,
            item_id=new_exam_id,
            action={"type": "save_exam", "data": save_delta},
            extra={
                "examId": new_exam_id,
                "examTitle": title_sv,
                "questionCount": len(qs_sv),
                "format": "save",
                "bankAction": "save",
                "v3_command": {
                    "command": "exam.export",
                    "params": {
                        "bankAction": "save",
                        "format": "save",
                        "examId": new_exam_id,
                        "examTitle": title_sv,
                        "questionCount": len(qs_sv),
                        "alreadyExecutedByBackend": True,
                    },
                    "syncDomain": "qbank",
                    "deltaPayload": save_delta,
                },
            },
        )
    raw_duration = args.get("duration") if args.get("duration") is not None else args.get("durationMinutes")
    if raw_duration is not None and raw_duration != "":
        dur_val, dur_ok = parse_bounded_int(raw_duration, None, min_val=1, max_val=600)
        if not dur_ok or dur_val is None:
            return norm_result(
                False,
                error="INVALID_EXPORT_DURATION",
                extra={"hint": "Thời lượng làm bài phải là số nguyên từ 1 đến 600 phút."},
            )
    else:
        dur_val = None
    raw_code_cnt = args.get("codeCount") if args.get("codeCount") is not None else args.get("examCodeCount")
    if raw_code_cnt is not None and raw_code_cnt != "":
        code_cnt_val, code_ok = parse_bounded_int(raw_code_cnt, None, min_val=1, max_val=24)
        if not code_ok or code_cnt_val is None:
            return norm_result(
                False,
                error="INVALID_CODE_COUNT",
                extra={"hint": "Số mã đề trộn phải là số nguyên từ 1 đến 24."},
            )
    else:
        code_cnt_val = None
    exam_id = str(args.get("examId") or args.get("exam_id") or "").strip()
    exam_title = str(args.get("examTitle") or args.get("title") or "").strip()
    via_ui = bool(parse_bool_arg(args.get("viaUi"), default=False)) or fmt == "print"

    if fmt in ("qti", "zip") and str(ctx.get("userRole") or "").lower() != "admin":
        flags = await asyncio.to_thread(_ee().get_system_feature_flags, ctx)
        if flags.get("qti_export_enabled") is False:
            return norm_result(False, error="MODULE_IN_MAINTENANCE:qti_export")

    if via_ui and not ctx.get("_hasEarlierExamGen"):
        ui_snap = ctx.get("uiSnapshot") if isinstance(ctx.get("uiSnapshot"), dict) else {}
        ui_s3 = ui_snap.get("step3_review") if isinstance(ui_snap.get("step3_review"), dict) else {}
        ui_s4 = ui_snap.get("step4_bank") if isinstance(ui_snap.get("step4_bank"), dict) else {}
        ctx_ws = ctx.get("workspaceQuestions") if isinstance(ctx.get("workspaceQuestions"), list) else []
        raw_s3 = ctx.get("step3QuestionsCount") if ctx.get("step3QuestionsCount") is not None else ui_s3.get("totalQuestions")
        raw_s4 = ctx.get("step4QuestionsCount") if ctx.get("step4QuestionsCount") is not None else ui_s4.get("totalQuestions")
        s3_cnt = int(parse_bounded_int(raw_s3, 0, min_val=0, clamp=True)[0] or 0)
        s4_cnt = int(parse_bounded_int(raw_s4, 0, min_val=0, clamp=True)[0] or 0)
        uid_chk = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
        email_chk = str(ctx.get("userEmail") or "").strip().lower()
        has_user_or_counts = bool(uid_chk or email_chk or raw_s3 is not None or raw_s4 is not None)
        if has_user_or_counts and not ctx_ws and s4_cnt == 0 and not (args.get("questions") if isinstance(args.get("questions"), list) else []):
            if uid_chk or email_chk or exam_id or exam_title:
                prof_chk = await asyncio.to_thread(_ee().resolve_verified_user_profile, uid_chk, email_chk, ctx)
                bundle_chk = await _ee().load_workspace_and_chat_questions_async(prof_chk, uid_chk, email_chk, exam_id, ctx, http_get_fn=_ee().http_get_json)
                approved_ws_qs = [
                    q for q in (bundle_chk.get("ws_qs") or [])
                    if isinstance(q, dict)
                    and str(q.get("status") or "").strip().lower() in ("", "approved")
                    and q.get("approved") is not False
                ]
                has_any_qs = bool(bundle_chk["exam_db_qs"] or approved_ws_qs)
                if not has_any_qs and exam_title and not exam_id:
                    saved_match = await load_saved_exam_questions_async(prof_chk, "", exam_title, False, ctx, http_get_fn=_ee().http_get_json)
                    has_any_qs = bool(saved_match.get("questions"))
                if not has_any_qs:
                    return norm_result(
                        False,
                        item_id=exam_id,
                        error="NO_QUESTIONS_TO_EXPORT",
                        extra={"hint": "Hiện chưa có đề thi đã lưu hoặc câu hỏi đã duyệt ở Bước 4 Ngân hàng Đề để xuất. Nếu đang có câu hỏi ở Bước 3 Duyệt đề, Thầy/Cô hãy duyệt và chuyển sang Bước 4 trước ạ."},
                    )
            else:
                return norm_result(
                    False,
                    item_id=exam_id,
                    error="NO_QUESTIONS_TO_EXPORT",
                    extra={"hint": "Hiện chưa có câu hỏi nào ở Bước 4 Ngân hàng Đề để xuất đề."},
                )

    export_overrides = {
        k: v
        for k, v in {
            "universityName": args.get("universityName") or args.get("university"),
            "facultyName": args.get("facultyName") or args.get("faculty"),
            "subject": args.get("subject") or args.get("subjectName"),
            "duration": dur_val,
            "codeCount": code_cnt_val,
            "includeAnswerKey": parse_bool_arg(args.get("includeAnswerKey") if args.get("includeAnswerKey") is not None else args.get("include_answer_key"), None),
            "includeExplanation": parse_bool_arg(args.get("includeExplanation") if args.get("includeExplanation") is not None else args.get("include_explanation"), None),
            "includeOmrSheet": parse_bool_arg(args.get("includeOmrSheet") if args.get("includeOmrSheet") is not None else args.get("include_omr_sheet"), None),
            "omrMode": str(args.get("omrMode") or args.get("omr_mode") or "").strip().lower() or None,
            "examStandard": args.get("examStandard") or args.get("exam_standard"),
            "partScope": args.get("partScope") or args.get("exportPartScope"),
        }.items()
        if v is not None and v != ""
    }

    if via_ui:
        payload = {"bankAction": "export", "examId": exam_id, "examTitle": exam_title, "format": fmt, **export_overrides}
        action = {
            "type": "virtual_hands",
            "data": {
                "targetScreen": "bank",
                "actionType": "manage_question_bank",
                "intentSummary": (
                    "Mở hộp thoại in đề thi trực tiếp tại Bước 4"
                    if fmt == "print"
                    else f"Xuất đề thi ra định dạng {fmt.upper()} tại Bước 4"
                ),
                "payload": payload,
            },
        }
        return norm_result(
            True,
            item_id=exam_id,
            action=action,
            extra={
                "v3_command": {
                    "command": "exam.export",
                    "params": payload,
                    "syncDomain": "qbank",
                    "deltaPayload": payload,
                }
            },
        )

    uid = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    prof = await asyncio.to_thread(_ee().resolve_verified_user_profile, uid, email, ctx)
    bundle = await _ee().load_workspace_and_chat_questions_async(prof, uid, email, exam_id, ctx, http_get_fn=_ee().http_get_json)

    ws_meta = dict(ctx.get("workspaceExamMeta") or bundle["ws_meta"] or {})
    ctx_ws = ctx.get("workspaceQuestions") if isinstance(ctx.get("workspaceQuestions"), list) else []
    ws_qs = ctx_ws or bundle["ws_qs"]
    qs: List[Any] = list(args.get("questions") or []) if isinstance(args.get("questions"), list) else []

    if bundle["exam_db_qs"]:
        qs = bundle["exam_db_qs"]
    elif exam_title and not exam_id:
        saved_match = await load_saved_exam_questions_async(prof, "", exam_title, False, ctx, http_get_fn=_ee().http_get_json)
        if saved_match.get("questions"):
            qs = saved_match["questions"]
            if not ws_meta and saved_match.get("meta"):
                ws_meta = saved_match["meta"]
        elif ws_qs and (bool(args.get("useWorkspace", True)) or not qs):
            qs = ws_qs
    elif ws_qs and (bool(args.get("useWorkspace", True)) or not qs):
        qs = ws_qs

    qs = normalize_questions_for_export(qs)
    if not qs:
        return norm_result(False, item_id=exam_id, error="NO_QUESTIONS_TO_EXPORT")

    title = exam_title or str(ws_meta.get("examTitle") or "Đề thi QuizGen AI")
    export_meta: Dict[str, Any] | None = None
    http_err_status: Optional[int] = None
    http_err_detail = ""
    try:
        headers = build_internal_headers(uid, email, prof.get("role") or "lecturer", ctx)
        headers["Content-Type"] = "application/json"
        export_config: Dict[str, Any] = {}
        if "examStandard" in export_overrides:
            export_config["examStandard"] = str(export_overrides["examStandard"])
        if "partScope" in export_overrides:
            export_config["exportPartScope"] = str(export_overrides["partScope"])
        if "omrMode" in export_overrides:
            export_config["omrMode"] = str(export_overrides["omrMode"])
        export_payload = {
            "examTitle": title,
            "title": title,
            "subjectName": str(export_overrides.get("subject") or ws_meta.get("subjectName") or ctx.get("documentName") or "Đề thi trắc nghiệm"),
            "subject": str(export_overrides.get("subject") or ws_meta.get("subjectName") or ctx.get("documentName") or "Đề thi trắc nghiệm"),
            "format": fmt,
            "questions": qs,
            "universityName": str(export_overrides.get("universityName") or ws_meta.get("universityName") or prof.get("university") or "TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM"),
            "facultyName": str(export_overrides.get("facultyName") or ws_meta.get("facultyName") or prof.get("faculty") or "Khoa Công nghệ Thông tin"),
            "durationMinutes": int(export_overrides.get("duration") or ws_meta.get("examDuration") or 60),
            "examCode": str(args.get("exam_code") or ws_meta.get("activeExamCode") or "101"),
            "includeAnswerKey": bool(export_overrides["includeAnswerKey"]) if "includeAnswerKey" in export_overrides else True,
            "includeExplanation": bool(export_overrides["includeExplanation"]) if "includeExplanation" in export_overrides else False,
            "includeOmrSheet": bool(export_overrides["includeOmrSheet"]) if "includeOmrSheet" in export_overrides else bool(ws_meta.get("includeOmrDefault", True)),
            **({"omrMode": str(export_overrides["omrMode"])} if "omrMode" in export_overrides else {}),
            **({"config": export_config} if export_config else {}),
            **({"examCodeCount": int(export_overrides["codeCount"])} if "codeCount" in export_overrides else {}),
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(f"{exam_service_url()}/exams/export", json=export_payload, headers=headers)
            if resp.status_code == 200 and resp.content:
                disp = resp.headers.get("content-disposition", "")
                file_name = disp.split("filename=")[-1].strip('"\' ') if "filename=" in disp else ""
                if not file_name:
                    ext = ".pdf" if fmt in ("pdf", "omr") else (".zip" if fmt in ("qti", "zip", "bundle") else ".docx")
                    file_name = f"{slugify_vietnamese_filename(title)}{ext}"
                disk_name = f"{uuid.uuid4().hex[:12]}_{file_name}"
                await asyncio.to_thread(write_bytes_sync, os.path.join(_ee().CHAT_EXPORTS_DIR, disk_name), resp.content)
                export_meta = {
                    "fileName": file_name,
                    "diskName": disk_name,
                    "sizeBytes": len(resp.content),
                    "downloadUrl": f"/api/v1/ai/chat/exports/{disk_name}",
                    "questionCount": len(qs),
                    "format": fmt,
                    "source": "exam_service",
                }
            elif resp.status_code >= 400:
                http_err_status = resp.status_code
                try:
                    err_j = resp.json()
                    if isinstance(err_j, dict):
                        http_err_detail = str(err_j.get("detail") or err_j.get("error") or "")
                except Exception:
                    http_err_detail = ""
    except Exception:
        export_meta = None

    if not export_meta:
        if http_err_status is not None and 400 <= http_err_status < 500:
            return norm_result(
                False,
                item_id=exam_id,
                error=f"EXAM_EXPORT_FAILED:{http_err_status}",
                extra={"hint": http_err_detail or f"Máy chủ xuất đề từ chối yêu cầu ({http_err_status})."},
            )
        if fmt != "docx":
            return norm_result(
                False,
                item_id=exam_id,
                error=f"EXAM_EXPORT_UNAVAILABLE:{fmt}",
                extra={"hint": f"Không thể xuất định dạng {fmt.upper()} do dịch vụ xuất đề hiện không khả dụng."},
            )
        export_meta = await asyncio.to_thread(_ee().save_questions_docx_file, title, qs)
        export_meta["source"] = "local_fallback"
        export_meta["format"] = "docx"

    action_data = {
        "title": title,
        "fileName": export_meta["fileName"],
        "downloadUrl": export_meta["downloadUrl"],
        "questionCount": export_meta["questionCount"],
        "questions": qs,
        "format": export_meta.get("format", "docx"),
        "source": export_meta.get("source", "exam_service"),
    }
    export_delta = {
        "examId": exam_id,
        "examTitle": title,
        "format": export_meta.get("format", fmt),
        "downloadUrl": export_meta.get("downloadUrl") or "",
        "fileName": export_meta.get("fileName") or "",
        "questionCount": export_meta.get("questionCount") or len(qs),
    }
    return norm_result(
        True,
        item_id=exam_id,
        url=str(export_meta.get("downloadUrl") or ""),
        action={"type": "export_docx", "data": action_data},
        extra={
            **export_meta,
            "v3_command": {
                "command": "exam.export",
                "params": {"examId": exam_id, "examTitle": title, "format": fmt, "downloadUrl": export_meta.get("downloadUrl")},
                "syncDomain": "qbank",
                "deltaPayload": export_delta,
            },
        },
    )
