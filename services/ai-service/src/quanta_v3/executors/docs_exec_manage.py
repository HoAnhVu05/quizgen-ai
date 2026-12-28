# -*- coding: utf-8 -*-
"""Document doc.manage executor (share/delete/rename/upload)."""
from __future__ import annotations
import asyncio, math, os, re, unicodedata
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote
try:
    from ...copilot_system_rag import async_query_system_knowledge
    from .ui_whitelist import sanitize_ui_leaks
except (ImportError, ValueError):
    try:
        from src.copilot_system_rag import async_query_system_knowledge
        from src.quanta_v3.ui_whitelist import sanitize_ui_leaks
    except ImportError:
        from copilot_system_rag import async_query_system_knowledge
        from quanta_v3.ui_whitelist import sanitize_ui_leaks
try:
    from ..dev_db_fallback import (fallback_doc_chapters, fallback_get_documents_by_ids,
                                   fallback_list_documents, fallback_query_doc_chunks, is_cross_db_fallback_allowed)
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import (fallback_doc_chapters, fallback_get_documents_by_ids,
                                               fallback_list_documents, fallback_query_doc_chunks, is_cross_db_fallback_allowed)
from .common import (
    DOCS_DB, _GENERIC_TITLE_FILLERS, _clean_alpha_tokens, _expand_owner_alias_keys,
    build_internal_headers, can_access_document, db_query, document_service_url, escape_like,
    has_backing_store, http_get_json, http_json_with_status, http_post_json, match_text_score,
    norm_result, parse_bool_arg, parse_bounded_int, rag_service_url, strip_accents, tokenize,
)

from .docs_exec_list import _is_docs_http_get_patched, _is_docs_http_post_patched

_DE_FACADE_MOD = None

def _de():
    if _DE_FACADE_MOD is not None:
        return _DE_FACADE_MOD
    from . import docs_exec as _m
    return _m


from .docs_exec_list import _extract_docs_list, _fetch_docs_sync
from .docs_exec_upload import _doc_v3_result, _exec_upload_from_chat


async def exec_doc_manage(args: Dict[str, Any], ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    """Quản lý giáo trình hợp nhất (`doc.manage`)."""
    raw_act = str(args.get("action") or args.get("operation") or args.get("op") or "preview").strip().lower()
    act_alias = {
        "inspect": "preview",
        "open_preview": "preview",
        "update_meta": "update",
        "rename": "update",
        "toggle_share": "share",
        "cancel": "cancel_ocr",
        "set_default": "set_default_version",
        "approve": "approve_hod",
        "resolve_duplicate": "resolve_similar",
    }
    action = act_alias.get(raw_act, raw_act)
    valid_actions = (
        "preview", "update", "share", "share_email", "delete",
        "confirm_ocr", "cancel_ocr", "retry", "reprocess",
        "analyze_metadata", "set_default_version", "resolve_similar", "report", "appeal", "approve_hod",
        "upload_from_chat",
    )
    if action not in valid_actions:
        return norm_result(False, error=f"UNSUPPORTED_DOC_ACTION:{raw_act}")

    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    if action != "preview" and not email and uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    if action == "upload_from_chat":
        return await _exec_upload_from_chat(args, ctx, uid, email, role)

    doc_id = str(args.get("documentId") or args.get("document_id") or args.get("versionId") or args.get("version_id") or args.get("id") or "").strip()
    doc_name = str(args.get("documentName") or args.get("document_name") or args.get("targetName") or "").strip()
    if not doc_id and not doc_name:
        return norm_result(False, error="MISSING_DOCUMENT_TARGET")

    headers = build_internal_headers(uid, email, role, ctx)
    doc_meta: Optional[Dict[str, Any]] = None
    if doc_id:
        res_single = await _de().http_get_json(f"{document_service_url()}/documents/{quote(doc_id, safe='')}", headers=headers, timeout=2.5)
        if isinstance(res_single, dict) and res_single.get("id"):
            doc_meta = res_single
    if doc_meta is None:
        my_raw = await _de().http_get_json(f"{document_service_url()}/documents", headers=headers, params={"scope": "my", "limit": 150, "group_by_lineage": "false"}, timeout=2.5)
        shared_raw = (
            await _de().http_get_json(f"{document_service_url()}/documents", headers=headers, params={"scope": "shared", "limit": 200, "group_by_lineage": "false"}, timeout=2.5)
            if action in ("preview", "share_email", "report", "approve_hod")
            else None
        )
        my_rows = _extract_docs_list(my_raw)
        shared_rows = _extract_docs_list(shared_raw) or []
        if my_rows is not None or (shared_raw is not None):
            pool = (my_rows or []) + shared_rows
        elif _de().is_cross_db_fallback_allowed() and _de().has_backing_store(DOCS_DB):
            pool = await asyncio.to_thread(_fetch_docs_sync)
            pool = [r for r in pool if can_access_document(r, uid, email)]
        else:
            pool = []

        if doc_id:
            doc_meta = next((r for r in pool if str(r.get("id") or "").strip() == doc_id), None)
        elif doc_name and pool:
            scored = [(-match_text_score(doc_name, str(r.get("name") or "")), i, r) for i, r in enumerate(pool)]
            scored = [s for s in scored if -s[0] > 0.0]
            scored.sort(key=lambda x: (x[0], x[1]))
            if action != "preview" and len(scored) >= 2:
                dn_low = unicodedata.normalize("NFC", doc_name.strip().lower())
                exact = [
                    s for s in scored
                    if unicodedata.normalize("NFC", str(s[2].get("name") or "").strip().lower()) == dn_low or -s[0] >= 0.95
                ]
                if len(exact) == 1:
                    doc_meta = exact[0][2]
                else:
                    return norm_result(
                        False,
                        error="AMBIGUOUS_DOCUMENT",
                        extra={
                            "candidates": [
                            {
                                "id": s[2].get("id"),
                                "name": s[2].get("name"),
                                "versionNumber": int(s[2].get("versionNumber") or s[2].get("version_number") or 1),
                            }
                            for s in scored[:6]
                        ],
                            "hint": f"Tìm thấy {len(scored)} giáo trình khớp '{doc_name}'. Thầy/Cô vui lòng nêu rõ tên đầy đủ của giáo trình cần thao tác ạ.",
                        },
                    )
            else:
                doc_meta = scored[0][2] if scored else None

    if not isinstance(doc_meta, dict) or not doc_meta.get("id"):
        return norm_result(False, item_id=doc_id, error=f"DOCUMENT_NOT_FOUND:{doc_id or doc_name}")

    doc_id = str(doc_meta.get("id") or doc_id).strip()
    doc_name = str(doc_meta.get("name") or doc_name or "Giáo trình").strip()
    is_shared_doc = bool(doc_meta.get("is_shared") if "is_shared" in doc_meta else doc_meta.get("isShared"))
    owner_keys = _expand_owner_alias_keys(uid, email)
    row_keys = _expand_owner_alias_keys(str(doc_meta.get("userId") or doc_meta.get("user_id") or ""))
    is_owner_or_admin = (role == "admin") or bool(row_keys and (row_keys & owner_keys))

    if action == "preview":
        if not can_access_document(doc_meta, uid, email):
            return norm_result(False, item_id=doc_id, error="DOCUMENT_PERMISSION_DENIED")
        if doc_meta.get("hasOriginalFile") is False:
            raw_page = args.get("pageNumber")
            req_page = int(raw_page) if isinstance(raw_page, (int, float)) and int(raw_page) > 0 else None
            read_res = await _de().exec_doc_read_pages(
                {"document_id": doc_id, "start_page": req_page or 1, "end_page": req_page or 3, "include_chapters": True},
                ctx,
                user_message,
            )
            fb_pages = (read_res.get("pages") or read_res.get("items") or []) if isinstance(read_res, dict) else []
            return norm_result(
                False,
                item_id=doc_id,
                error="ORIGINAL_FILE_MISSING_404",
                extra={
                    "httpStatus": 404,
                    "documentId": doc_id,
                    "documentName": doc_name,
                    "requestedPage": req_page,
                    "hasExtractedText": bool(fb_pages),
                    "fallbackPages": fb_pages[:4],
                    "rag_sources": (read_res.get("rag_sources") or []) if isinstance(read_res, dict) else [],
                },
            )
        page_num = args.get("pageNumber")
        cmd_params = {"action": "preview", "documentId": doc_id, "documentName": doc_name, **({"pageNumber": page_num} if page_num is not None else {})}
        return _doc_v3_result("preview", doc_id, doc_name, f"Mở xem giáo trình {doc_name}", cmd_params, cmd_params, action_type="open_document_preview")

    if action == "share_email":
        if not is_shared_doc and not is_owner_or_admin:
            return norm_result(False, item_id=doc_id, error="DOCUMENT_PERMISSION_DENIED")
        rec_one = str(args.get("shareWith") or args.get("recipientEmail") or args.get("recipient_email") or args.get("email") or "").strip()
        rec_many = args.get("recipientEmails") or args.get("recipient_emails") or args.get("emails") or []
        if isinstance(rec_many, str):
            rec_many = [x.strip() for x in re.split(r"[,;\s]+", rec_many) if x.strip()]
        if not rec_one and not rec_many:
            return norm_result(False, item_id=doc_id, error="MISSING_RECIPIENT_EMAIL")
        share_body: Dict[str, Any] = {
            **({"recipient_email": rec_one} if rec_one else {}),
            **({"recipient_emails": rec_many} if rec_many else {}),
            "message": str(args.get("message") or "").strip(),
            "attach_file": bool(parse_bool_arg(args.get("attachFile") if args.get("attachFile") is not None else args.get("attach_file"), default=False)),
        }
        res_em = await _de().http_json_with_status("POST", f"{document_service_url()}/documents/{quote(doc_id, safe='')}/share-email", headers=headers, json_body=share_body, timeout=10.0)
        if not res_em.get("ok"):
            return norm_result(False, item_id=doc_id, error=str(res_em.get("error") or "SHARE_EMAIL_FAILED"))
        cmd_params = {"action": "share_email", "documentId": doc_id, "documentName": doc_name, "alreadyExecutedByBackend": True}
        return _doc_v3_result("share_email", doc_id, doc_name, f"Chia sẻ giáo trình {doc_name} qua email", cmd_params, {**cmd_params, "shareResult": res_em.get("data")}, extra={"shareResult": res_em.get("data")})

    if action == "report":
        if not can_access_document(doc_meta, uid, email):
            return norm_result(False, item_id=doc_id, error="DOCUMENT_PERMISSION_DENIED")
        reason = str(args.get("reason") or args.get("message") or "").strip()
        if len(reason) < 5:
            return norm_result(False, item_id=doc_id, error="MISSING_REPORT_REASON", extra={"hint": "Vui lòng nhập lý do báo cáo tối thiểu 5 ký tự."})
        rep_body: Dict[str, Any] = {"category": str(args.get("category") or "font_or_math_error").strip(), "reason": reason}
        if args.get("pageHint"):
            rep_body["pageHint"] = str(args["pageHint"]).strip()
        res_rep = await _de().http_json_with_status("POST", f"{document_service_url()}/documents/{quote(doc_id, safe='')}/report", headers=headers, json_body=rep_body, timeout=5.0)
        if not res_rep.get("ok"):
            return norm_result(False, item_id=doc_id, error=str(res_rep.get("error") or "DOCUMENT_REPORT_FAILED"))
        cmd_params = {"action": "report", "documentId": doc_id, "documentName": doc_name, "alreadyExecutedByBackend": True}
        return _doc_v3_result("report", doc_id, doc_name, f"Báo cáo giáo trình {doc_name}", cmd_params, {**cmd_params, "report": res_rep.get("data")}, extra={"report": res_rep.get("data")})

    if action == "approve_hod":
        want_app = parse_bool_arg(args.get("isApproved") if args.get("isApproved") is not None else args.get("is_approved"), default=True)
        res_hod = await _de().http_json_with_status("POST", f"{document_service_url()}/documents/{quote(doc_id, safe='')}/approve", headers=headers, json_body={"is_approved": bool(True if want_app is None else want_app)}, timeout=5.0)
        if not res_hod.get("ok"):
            return norm_result(False, item_id=doc_id, error=str(res_hod.get("error") or "DOCUMENT_HOD_APPROVE_FAILED"))
        cmd_params = {"action": "approve_hod", "documentId": doc_id, "documentName": doc_name, "isApproved": bool(want_app), "alreadyExecutedByBackend": True}
        return _doc_v3_result("approve_hod", doc_id, doc_name, f"Thẩm định chuẩn HOD cho {doc_name}", cmd_params, {**cmd_params, **(res_hod.get("data") or {})}, extra=res_hod.get("data") if isinstance(res_hod.get("data"), dict) else None)

    if not is_owner_or_admin:
        return norm_result(False, item_id=doc_id, error="DOCUMENT_PERMISSION_DENIED")

    if action == "delete":
        del_scope = str(args.get("deleteScope") or args.get("delete_scope") or args.get("scope") or "version").strip().lower()
        if del_scope not in ("version", "lineage"):
            del_scope = "version"
        res_del = await _de().http_json_with_status(
            "DELETE",
            f"{document_service_url()}/documents/{quote(doc_id, safe='')}",
            headers=headers,
            params={"scope": del_scope},
            timeout=6.0,
        )
        if not res_del.get("ok"):
            return norm_result(False, item_id=doc_id, error=str(res_del.get("error") or "DOCUMENT_DELETE_FAILED"))
        cmd_params = {"action": "delete", "documentId": doc_id, "documentName": doc_name, "deleteScope": del_scope, "alreadyExecutedByBackend": True}
        delta = {"action": "delete", "id": doc_id, "documentId": doc_id, "documentName": doc_name, "deleteScope": del_scope, "deleted": True}
        return _doc_v3_result("delete", doc_id, doc_name, f"Xóa giáo trình {doc_name}", cmd_params, delta, action_type="delete_document")

    if action == "resolve_similar":
        res_act_val = str(args.get("resolveAction") or args.get("resolve_action") or args.get("mode") or "").strip().lower()
        if res_act_val not in ("attach_lineage", "keep_independent", "discard_use_existing"):
            return norm_result(
                False,
                item_id=doc_id,
                error="INVALID_RESOLVE_ACTION",
                extra={"hint": "Vui lòng chọn cách xử lý trùng lặp: ghép vào Đời sách, lưu độc lập hoặc hủy dùng bản đã có."},
            )
        res_body: Dict[str, Any] = {"action": res_act_val}
        v_note = str(args.get("versionNote") or args.get("version_note") or args.get("message") or "").strip()
        if v_note:
            res_body["version_note"] = v_note[:300]
        res_sim = await _de().http_json_with_status(
            "POST",
            f"{document_service_url()}/documents/{quote(doc_id, safe='')}/resolve-similar",
            headers=headers,
            json_body=res_body,
            timeout=10.0,
        )
        if not res_sim.get("ok"):
            return norm_result(False, item_id=doc_id, error=str(res_sim.get("error") or "DOCUMENT_RESOLVE_SIMILAR_FAILED"))
        rdata = res_sim.get("data") if isinstance(res_sim.get("data"), dict) else {}
        cmd_params = {
            "action": "resolve_similar",
            "documentId": doc_id,
            "documentName": doc_name,
            "resolveAction": res_act_val,
            "alreadyExecutedByBackend": True,
        }
        return _doc_v3_result("resolve_similar", doc_id, doc_name, f"Xác nhận xử lý trùng lặp cho {doc_name}", cmd_params, {**cmd_params, **rdata}, extra=rdata)

    if action in ("confirm_ocr", "cancel_ocr", "retry", "reprocess", "analyze_metadata", "set_default_version", "appeal"):
        base_doc_url = f"{document_service_url()}/documents"
        if action == "confirm_ocr":
            ocr_act = str(args.get("ocrAction") or args.get("mode") or "proceed").strip().lower()
            res_act = await _de().http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/confirm-ocr", headers=headers, json_body={"action": ocr_act}, timeout=8.0)
            lbl = f"{'Xác nhận quét OCR' if ocr_act in ('proceed', 'accept', 'confirm') else 'Hủy quét OCR'} {doc_name}"
        elif action == "cancel_ocr":
            res_act = await _de().http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/cancel", headers=headers, timeout=5.0)
            lbl = f"Dừng xử lý giáo trình {doc_name}"
        elif action == "retry":
            ep_retry = "retry-scan" if str(doc_meta.get("status") or "").lower() == "cancelled" else "retry"
            res_act = await _de().http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/{ep_retry}", headers=headers, timeout=8.0)
            if not res_act.get("ok") and ep_retry == "retry":
                res_act = await _de().http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/retry-scan", headers=headers, timeout=8.0)
            lbl = f"Chạy lại xử lý giáo trình {doc_name}"
        elif action == "reprocess":
            rep_mode = str(args.get("mode") or "unified").strip().lower()
            bg_flag = parse_bool_arg(args.get("background"), default=True)
            res_act = await _de().http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/reprocess", headers=headers, params={"mode": rep_mode, "background": bool(True if bg_flag is None else bg_flag)}, timeout=12.0)
            lbl = f"Xử lý lại font/RAG giáo trình {doc_name}"
        elif action == "analyze_metadata":
            res_act = await _de().http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/analyze-metadata", headers=headers, timeout=10.0)
            lbl = f"AI phân tích siêu dữ liệu {doc_name}"
        elif action == "set_default_version":
            vid = str(args.get("versionId") or args.get("version_id") or doc_id).strip()
            res_act = await _de().http_json_with_status("POST", f"{base_doc_url}/{quote(vid, safe='')}/set-default-version", headers=headers, timeout=5.0)
            lbl = f"Đặt bản mặc định cho {doc_name}"
        else:  # appeal
            reason = str(args.get("reason") or args.get("message") or "").strip()
            if len(reason) < 8:
                return norm_result(False, item_id=doc_id, error="MISSING_APPEAL_REASON", extra={"hint": "Vui lòng nhập giải trình khiếu nại tối thiểu 8 ký tự."})
            res_act = await _de().http_json_with_status("POST", f"{base_doc_url}/{quote(doc_id, safe='')}/appeal", headers=headers, json_body={"reason": reason}, timeout=6.0)
            lbl = f"Gửi khiếu nại kiểm duyệt {doc_name}"

        if not res_act.get("ok"):
            return norm_result(False, item_id=doc_id, error=str(res_act.get("error") or f"DOCUMENT_{action.upper()}_FAILED"))
        rdata = res_act.get("data") if isinstance(res_act.get("data"), dict) else {}
        cmd_params = {"action": action, "documentId": doc_id, "documentName": doc_name, "alreadyExecutedByBackend": True}
        return _doc_v3_result(action, doc_id, doc_name, lbl, cmd_params, {**cmd_params, **rdata}, extra=rdata)

    # action in ("update", "share")
    patch_body: Dict[str, Any] = {}
    new_name = str(args.get("name") or args.get("newName") or args.get("title") or "").strip()
    if new_name:
        patch_body["name"] = new_name
    for src_k, dst_k in (("author", "author_name"), ("authorName", "author_name"), ("author_name", "author_name"), ("subject", "subject"), ("major", "major"), ("faculty", "faculty"), ("university", "university"), ("academicLevel", "academic_level"), ("academic_level", "academic_level"), ("sharingScope", "sharing_scope"), ("sharing_scope", "sharing_scope")):
        if args.get(src_k) is not None and str(args.get(src_k)).strip() != "":
            patch_body[dst_k] = str(args[src_k]).strip()
    raw_shared = args.get("isShared") if args.get("isShared") is not None else args.get("is_shared")
    if raw_shared is not None:
        parsed_sh = parse_bool_arg(raw_shared, default=None)
        if parsed_sh is not None:
            patch_body["is_shared"] = parsed_sh
    elif "sharing_scope" in patch_body:
        sc_low = str(patch_body["sharing_scope"]).strip().lower()
        if sc_low == "private":
            patch_body["is_shared"] = False
        elif sc_low in ("public", "qgroup", "department"):
            patch_body["is_shared"] = True
    elif action == "share":
        patch_body["is_shared"] = True
        patch_body["sharing_scope"] = "public"
    if not patch_body:
        return norm_result(False, item_id=doc_id, error="MISSING_UPDATE_FIELDS")

    raw_apply_scope = str(args.get("applyScope") or args.get("apply_scope") or "lineage").strip().lower()
    apply_scope = "version" if raw_apply_scope == "version" else "lineage"
    has_meta_fields = any(k in patch_body for k in ("name", "author_name", "subject", "major", "faculty", "university", "academic_level"))
    if action == "share" and not has_meta_fields and patch_body.get("sharing_scope", "public") in ("public", "department", "private", None):
        share_req = {
            "is_shared": bool(patch_body.get("is_shared", True)),
            "sharing_scope": str(patch_body.get("sharing_scope") or ("department" if patch_body.get("is_shared", True) else "private")),
            "apply_scope": apply_scope,
        }
        res_upd = await _de().http_json_with_status("POST", f"{document_service_url()}/documents/{quote(doc_id, safe='')}/share", headers=headers, json_body=share_req, timeout=5.0)
    else:
        res_upd = await _de().http_json_with_status("PATCH", f"{document_service_url()}/documents/{quote(doc_id, safe='')}", headers=headers, json_body=patch_body, timeout=5.0)
    if not res_upd.get("ok"):
        return norm_result(False, item_id=doc_id, error=str(res_upd.get("error") or "DOCUMENT_UPDATE_FAILED"))
    upd_doc = (res_upd.get("data") or {}).get("document") if isinstance(res_upd.get("data"), dict) else {}
    final_name = str((upd_doc or {}).get("name") or patch_body.get("name") or doc_name)
    cmd_params = {"action": action, "documentId": doc_id, "documentName": final_name, "applyScope": apply_scope, **patch_body, "alreadyExecutedByBackend": True}
    delta = {"action": action, "id": doc_id, "documentId": doc_id, "documentName": final_name, "document": upd_doc or patch_body}
    return _doc_v3_result(action, doc_id, final_name, f"Cập nhật giáo trình {final_name}", cmd_params, delta, extra={"document": upd_doc})
