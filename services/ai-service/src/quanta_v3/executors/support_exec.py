# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Support, UI View & Web Search Executor (`executors/support_exec.py`):
- `support.prepareTicket`: tra cứu tickets (`SUPPORT_SERVICE_URL` / `SUPPORT_DB`),
  gói cước/quota (`PAYMENT_SERVICE_URL` / `PAYMENT_DB`), hoặc chuẩn bị Thẻ Phiếu Hỗ Trợ (`support.ticket`).
- `ui.openView`: điều hướng/mở view/xem giáo trình/tương tác DOM có kiểm chứng `ui_whitelist` (`ui.openView`, `ui.interact`, `doc.manage`).
- `web.search`: tra cứu thông tin thực tế ngoài hệ thống qua `web_search_helper.run_external_web_search`.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Dict, List, Optional
from urllib.parse import quote

try:
    from ...web_search_helper import run_external_web_search
except (ImportError, ValueError):
    try:
        from src.web_search_helper import run_external_web_search
    except ImportError:
        from web_search_helper import run_external_web_search

try:
    from ..ui_whitelist import authorize_ui_target, load_ui_whitelist, sanitize_ui_leaks, validate_virtual_hands_call
except ImportError:
    from src.quanta_v3.ui_whitelist import authorize_ui_target, load_ui_whitelist, sanitize_ui_leaks, validate_virtual_hands_call

try:
    from ..dev_db_fallback import (
        fallback_get_documents_by_ids,
        fallback_list_documents,
        fallback_payment_subscription_and_limits,
        fallback_query_support_tickets,
        fallback_resolve_auth_user,
        is_cross_db_fallback_allowed,
    )
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import (
        fallback_get_documents_by_ids,
        fallback_list_documents,
        fallback_payment_subscription_and_limits,
        fallback_query_support_tickets,
        fallback_resolve_auth_user,
        is_cross_db_fallback_allowed,
    )

from .common import (
    AUTH_DB,
    DOCS_DB,
    PAYMENT_DB,
    SUPPORT_DB,
    _expand_owner_alias_keys,
    match_text_score,
    build_internal_headers,
    can_access_document,
    db_query,
    document_service_url,
    get_system_feature_flags,
    get_token_quota_summary,
    has_backing_store,
    http_get_json,
    http_json_with_status,
    http_patch_json,
    norm_result,
    parse_bool_arg,
    parse_bounded_int,
    payment_service_url,
    support_service_url,
    sync_auth_preferences,
)


def _query_tickets_sync(uid: str, email: str, limit: int) -> List[Dict[str, Any]]:
    return fallback_query_support_tickets(
        uid,
        email,
        limit,
        db_query_fn=db_query,
        has_store_fn=has_backing_store,
    )


def _query_quota_sync(uid: str, email: str) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed():
        return {"user": None, "quota": None}
    cands = [x for x in (email, uid) if x and x != "guest-copilot"]
    u_row = fallback_resolve_auth_user(cands, db_query_fn=db_query, has_store_fn=has_backing_store) if cands else None
    eff_uid = str(u_row["id"]) if u_row else uid
    keys = [k for k in (eff_uid, uid, email) if k and k != "guest-copilot"]
    pay_fb = fallback_payment_subscription_and_limits(
        keys,
        base_plan_code=str((u_row or {}).get("plan_tier") or "FREE"),
        db_query_fn=db_query,
        has_store_fn=has_backing_store,
    )
    return {"user": u_row, "quota": pay_fb.get("quota") or None}


async def exec_support_prepare_ticket(args: Dict[str, Any], ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    uid = str(ctx.get("userId") or ctx.get("userEmail") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    mode = str(args.get("mode") or "prepare").strip().lower()
    if mode not in ("prepare", "list", "quota", "reply", "update_status", "feedback", "faq_vote", "auto_suggest"):
        return norm_result(False, error=f"UNSUPPORTED_SUPPORT_MODE:{mode}")

    if mode == "list":
        if not email and uid in ("", "guest-copilot"):
            return norm_result(True, items=[], extra={"count": 0, "tickets": [], "note": "Người dùng chưa đăng nhập."})
        limit, lim_ok = parse_bounded_int(args.get("limit"), 5, min_val=1, max_val=10)
        if not lim_ok or limit is None:
            return norm_result(False, error="INVALID_LIMIT", extra={"hint": "Tham số limit phải là số nguyên từ 1 đến 10."})
        headers = build_internal_headers(uid, email, role, ctx)
        remote = await http_get_json(f"{support_service_url()}/tickets", headers=headers, params={"limit": limit}, timeout=2.0)
        tickets = remote[:limit] if isinstance(remote, list) else await asyncio.to_thread(_query_tickets_sync, uid, email, limit)
        return norm_result(True, items=tickets, extra={"count": len(tickets), "tickets": tickets})

    if mode == "quota":
        if not email and uid in ("", "guest-copilot"):
            return norm_result(True, extra={"user": None, "quota": None, "note": "Người dùng chưa đăng nhập."})
        headers = build_internal_headers(uid, email, role, ctx)
        remote, token_q = await asyncio.gather(
            http_get_json(
                f"{payment_service_url()}/subscription/my",
                headers=headers,
                params={"user_id": uid, "email": email},
                timeout=2.0,
            ),
            asyncio.to_thread(get_token_quota_summary, uid, email),
        )
        if isinstance(remote, dict):
            sub_enriched = {**remote, **({"tokenQuota": token_q} if token_q else {})}
            return norm_result(
                True,
                extra={
                    "user": {"email": email, "id": uid},
                    "quota": sub_enriched,
                    "subscription": sub_enriched,
                    **({"tokenQuota": token_q} if token_q else {}),
                },
            )
        local_q = await asyncio.to_thread(_query_quota_sync, uid, email)
        if token_q:
            local_q = {**local_q, "tokenQuota": token_q}
        return norm_result(True, extra=local_q)

    if mode == "faq_vote":
        art_id = str(args.get("article_id") or args.get("articleId") or args.get("id") or "").strip()
        if not art_id:
            return norm_result(False, error="MISSING_ARTICLE_ID")
        helpful_b = bool(parse_bool_arg(args.get("helpful"), default=True))
        headers = build_internal_headers(uid, email, role, ctx)
        res = await http_json_with_status("POST", f"{support_service_url()}/faq/articles/{quote(art_id, safe='')}/vote", headers=headers, json_body={"helpful": helpful_b}, timeout=3.0)
        if not res.get("ok"):
            return norm_result(False, item_id=art_id, error=str(res.get("error") or "FAQ_VOTE_FAILED"))
        return norm_result(True, item_id=art_id, extra=res.get("data") if isinstance(res.get("data"), dict) else {"helpful": helpful_b})

    if mode == "auto_suggest":
        subj = str(args.get("title") or args.get("subject") or args.get("message") or user_message or "").strip()
        desc_s = str(args.get("description") or args.get("message") or user_message or subj).strip()
        if not desc_s:
            return norm_result(False, error="MISSING_ISSUE_DETAILS")
        headers = build_internal_headers(uid, email, role, ctx)
        body_s: Dict[str, Any] = {"subject": (subj or desc_s)[:200], "description": desc_s}
        if args.get("category"):
            body_s["category"] = str(args["category"]).strip()
        res = await http_json_with_status("POST", f"{support_service_url()}/ai/auto-suggest", headers=headers, json_body=body_s, timeout=4.0)
        if not res.get("ok"):
            return norm_result(False, error=str(res.get("error") or "AUTO_SUGGEST_FAILED"))
        d = res.get("data") if isinstance(res.get("data"), dict) else {}
        return norm_result(True, items=d.get("suggested_articles") or [], extra=d)

    if mode in ("reply", "update_status", "feedback"):
        if not email and uid in ("", "guest-copilot"):
            return norm_result(False, error="UNAUTHENTICATED")
        tid = str(args.get("ticket_id") or args.get("ticketId") or args.get("id") or "").strip()
        if not tid:
            return norm_result(False, error="MISSING_TICKET_ID")
        headers = build_internal_headers(uid, email, role, ctx)
        def _build_ticket_sync_result(op_mode: str, spotlight_lbl: str, intent_lbl: str, extra_params: Dict[str, Any], extra_out: Dict[str, Any]) -> Dict[str, Any]:
            vs = [
                {"kind": "navigate", "screen": "support", "label": "Mở Trung tâm Hỗ trợ"},
                {"kind": "sync_spotlight", "testId": "support-tab-my-tickets-btn", "label": spotlight_lbl},
            ]
            cp: Dict[str, Any] = {
                "action": op_mode,
                "mode": op_mode,
                "ticketId": tid,
                "tab": "my_tickets",
                "alreadyExecutedByBackend": True,
                "visualSteps": vs,
                **extra_params,
            }
            co = {
                "command": "support.ticket",
                "commandId": "support.ticket",
                "targetScreen": "support",
                "params": cp,
                "syncDomain": "support",
                "deltaPayload": cp,
                "visualSteps": vs,
            }
            va = {
                "type": "virtual_hands",
                "data": {
                    "targetScreen": "support",
                    "actionType": "v3_command",
                    "targetName": str(cp.get("ticketCode") or tid),
                    "intentSummary": intent_lbl,
                    "commandId": "support.ticket",
                    "params": cp,
                    "payload": cp,
                    "v3Command": co,
                },
            }
            return norm_result(True, item_id=tid, action=va, extra={"ticketId": tid, "v3_command": co, **extra_out})

        if mode == "reply":
            msg_text = str(args.get("message") or args.get("comment") or args.get("description") or "").strip()
            if not msg_text:
                return norm_result(False, error="MISSING_REPLY_MESSAGE")
            res = await http_json_with_status("POST", f"{support_service_url()}/tickets/{quote(tid, safe='')}/messages", headers=headers, json_body={"message_body": msg_text, "is_internal_note": bool(parse_bool_arg(args.get("is_internal_note"), default=False))}, timeout=4.0)
            if not res.get("ok"):
                return norm_result(False, item_id=tid, error=str(res.get("error") or "TICKET_REPLY_FAILED"))
            r_data = res.get("data") if isinstance(res.get("data"), dict) else {}
            t_code = str(r_data.get("ticket_code") or args.get("ticket_code") or args.get("ticketCode") or "").strip()
            ex_p = {"message": msg_text, **({"ticketCode": t_code} if t_code else {})}
            return _build_ticket_sync_result("reply", f"Đã gửi phản hồi cho phiếu {t_code or tid}", f"Đã gửi phản hồi phiếu hỗ trợ {t_code or tid}", ex_p, {"reply": res.get("data"), **({"ticketCode": t_code} if t_code else {})})
        if mode == "update_status":
            new_st = str(args.get("status") or "").strip().upper()
            if new_st not in ("OPEN", "IN_PROGRESS", "WAITING_USER", "RESOLVED", "CLOSED", "CANCELLED"):
                return norm_result(False, item_id=tid, error="INVALID_TICKET_STATUS")
            st_body: Dict[str, Any] = {"status": new_st}
            note_txt = str(args.get("comment") or args.get("note") or "").strip()
            if note_txt:
                st_body["note"] = note_txt
            res = await http_json_with_status("PATCH", f"{support_service_url()}/tickets/{quote(tid, safe='')}/status", headers=headers, json_body=st_body, timeout=4.0)
            if not res.get("ok"):
                return norm_result(False, item_id=tid, error=str(res.get("error") or "TICKET_STATUS_UPDATE_FAILED"))
            t_data = res.get("data") if isinstance(res.get("data"), dict) else {}
            t_code = str(t_data.get("ticket_code") or args.get("ticket_code") or args.get("ticketCode") or "").strip()
            ex_p = {"status": new_st, **({"ticketCode": t_code} if t_code else {})}
            return _build_ticket_sync_result("update_status", f"Đã cập nhật trạng thái phiếu {t_code or tid}", f"Đã cập nhật trạng thái phiếu {t_code or tid} sang {new_st}", ex_p, {"ticket": res.get("data"), **({"ticketCode": t_code} if t_code else {})})
        rating, r_ok = parse_bounded_int(args.get("rating") if args.get("rating") is not None else args.get("rating_stars"), None, min_val=1, max_val=5)
        if not r_ok or rating is None:
            return norm_result(False, item_id=tid, error="INVALID_RATING", extra={"hint": "Đánh giá CSAT phải từ 1 đến 5 sao."})
        raw_resolved = args.get("resolved_efficiently")
        eff_resolved = bool(rating >= 4) if raw_resolved is None else bool(parse_bool_arg(raw_resolved, default=(rating >= 4)))
        fb_body: Dict[str, Any] = {
            "rating_stars": rating,
            "feedback_text": str(args.get("comment") or args.get("feedback_text") or "").strip() or None,
            "resolved_efficiently": eff_resolved,
        }
        res = await http_json_with_status("POST", f"{support_service_url()}/tickets/{quote(tid, safe='')}/feedback", headers=headers, json_body=fb_body, timeout=4.0)
        if not res.get("ok"):
            return norm_result(False, item_id=tid, error=str(res.get("error") or "TICKET_FEEDBACK_FAILED"))
        fb_data = res.get("data") if isinstance(res.get("data"), dict) else {}
        t_code = str(fb_data.get("ticket_code") or args.get("ticket_code") or args.get("ticketCode") or "").strip()
        ex_p = {"rating": rating, **({"ticketCode": t_code} if t_code else {})}
        return _build_ticket_sync_result("feedback", f"Đã ghi nhận đánh giá phiếu {t_code or tid}", f"Đã đánh giá {rating} sao cho phiếu {t_code or tid}", ex_p, {"feedback": res.get("data"), **({"ticketCode": t_code} if t_code else {})})

    desc_arg = str(args.get("description") or "").strip()
    if len(desc_arg) < 15:
        return norm_result(
            False,
            error="MISSING_ISSUE_DETAILS",
            extra={"hint": "Vui lòng mô tả chi tiết sự cố (tối thiểu 15 ký tự) để hệ thống lập phiếu hỗ trợ chính xác."},
        )

    raw_cat = str(args.get("category") or "GENERAL_INQUIRY").strip().upper()
    cat_alias = {
        "TECHNICAL": "EXAM_EXPORT_ERROR",
        "EXPORT": "EXAM_EXPORT_ERROR",
        "DOC": "DOC_PARSING_ERROR",
        "AI": "AI_HALLUCINATION",
        "PAYMENT": "PAYMENT_BILLING",
        "BILLING": "PAYMENT_BILLING",
        "ACCOUNT": "ACCOUNT_SECURITY",
        "FEATURE": "FEATURE_REQUEST",
        "GENERAL": "GENERAL_INQUIRY",
        "ACADEMIC": "GENERAL_INQUIRY",
    }
    safe_cat = cat_alias.get(raw_cat, raw_cat if raw_cat in {
        "EXAM_EXPORT_ERROR", "DOC_PARSING_ERROR", "AI_HALLUCINATION",
        "PAYMENT_BILLING", "ACCOUNT_SECURITY", "FEATURE_REQUEST", "GENERAL_INQUIRY",
    } else "GENERAL_INQUIRY")

    raw_prio = str(args.get("priority") or "MEDIUM").strip().upper()
    prio_alias = {"NORMAL": "MEDIUM", "MEDIUM": "MEDIUM", "LOW": "LOW", "HIGH": "HIGH", "URGENT": "CRITICAL", "CRITICAL": "CRITICAL"}
    safe_prio = prio_alias.get(raw_prio, "MEDIUM")

    data = {
        "title": str(args.get("title") or "Yêu cầu hỗ trợ kỹ thuật"),
        "category": safe_cat,
        "priority": safe_prio,
        "description": desc_arg,
        "autoSubmit": bool(parse_bool_arg(args.get("autoSubmit"), default=False)),
    }
    if data["autoSubmit"]:
        headers = build_internal_headers(uid, email, role, ctx)
        ticket_body = {
            "subject": data["title"][:255],
            "description": data["description"],
            "category": safe_cat,
            "priority": safe_prio,
            "user_tier": str(ctx.get("planTier") or "FREE").upper(),
            "error_context_json": json.dumps(
                {"source": "Quanta v3", "currentScreen": str(ctx.get("currentScreen") or "")},
                ensure_ascii=False,
            ),
        }
        res_tk = await http_json_with_status(
            "POST",
            f"{support_service_url()}/tickets",
            headers=headers,
            json_body=ticket_body,
            timeout=5.0,
        )
        tk_data = res_tk.get("data") if isinstance(res_tk.get("data"), dict) else {}
        tk_id = str(tk_data.get("id") or "").strip()
        tk_code = str(tk_data.get("ticket_code") or "").strip()
        if res_tk.get("ok") and (tk_id or tk_code):
            be_steps: List[Dict[str, Any]] = [
                {"kind": "navigate", "screen": "support", "label": "Mở Trung tâm Hỗ trợ"},
                {"kind": "sync_spotlight", "testId": "support-tab-my-tickets-btn", "label": f"Đã gửi phiếu {tk_code or tk_id}"},
            ]
            be_params = {
                **data,
                "tab": "my_tickets",
                "ticketId": tk_id,
                "ticketCode": tk_code,
                "createdTicket": tk_data,
                "alreadyExecutedByBackend": True,
                "visualSteps": be_steps,
            }
            be_cmd = {
                "command": "support.ticket",
                "commandId": "support.ticket",
                "targetScreen": "support",
                "params": be_params,
                "syncDomain": "support",
                "deltaPayload": be_params,
                "visualSteps": be_steps,
            }
            vh_action = {
                "type": "virtual_hands",
                "data": {
                    "targetScreen": "support",
                    "actionType": "v3_command",
                    "targetName": data["title"],
                    "intentSummary": f"Đã gửi phiếu hỗ trợ: {data['title']}",
                    "commandId": "support.ticket",
                    "params": be_params,
                    "payload": be_params,
                    "v3Command": be_cmd,
                },
            }
            return norm_result(
                True,
                item_id=tk_id or tk_code,
                action={"type": "support_ticket", "data": {**data, "ticketId": tk_id, "ticketCode": tk_code, "alreadyExecutedByBackend": True}},
                extra={
                    "status": "submitted",
                    "ticketId": tk_id,
                    "ticketCode": tk_code,
                    "ticket": tk_data,
                    "autoSubmit": True,
                    "v3_command": be_cmd,
                    "actions": [vh_action],
                },
            )
        tk_err = str(res_tk.get("error") or "CREATE_TICKET_FAILED")
        if not (tk_err.startswith("SERVICE_UNAVAILABLE") and is_cross_db_fallback_allowed()):
            return norm_result(False, error=tk_err)
        # Offline unit test fallback: hạ về bản nháp, tuyệt đối cấm báo giả đã gửi
        data["autoSubmit"] = False

    visual_steps: List[Dict[str, Any]] = [
        {"kind": "navigate", "screen": "support", "label": "Mở Trung tâm Hỗ trợ"},
        {
            "kind": "open_modal",
            "triggerTestId": "support-tab-create-ticket-btn",
            "modalTestId": "support-ticket-subject-input",
            "label": "Mở biểu mẫu gửi phiếu hỗ trợ",
        },
        {
            "kind": "type",
            "testId": "support-ticket-subject-input",
            "text": data["title"],
            "mode": "replace",
            "label": "Nhập tiêu đề phiếu hỗ trợ",
        },
        {
            "kind": "type",
            "testId": "support-ticket-description-input",
            "text": data["description"],
            "mode": "replace",
            "label": "Nhập nội dung chi tiết",
        },
    ]
    visual_steps.append(
        {"kind": "sync_spotlight", "testId": "support-tab-create-ticket-btn", "label": "Đã chuẩn bị phiếu hỗ trợ"}
    )
    cmd_params = {
        **data,
        "tab": "create_ticket",
        "visualSteps": visual_steps,
    }
    cmd_obj = {
        "command": "support.ticket",
        "commandId": "support.ticket",
        "targetScreen": "support",
        "params": cmd_params,
        "syncDomain": "support",
        "deltaPayload": data,
        "visualSteps": visual_steps,
    }
    vh_action = {
        "type": "virtual_hands",
        "data": {
            "targetScreen": "support",
            "actionType": "v3_command",
            "targetName": data["title"],
            "intentSummary": f"Mở biểu mẫu và chuẩn bị phiếu hỗ trợ: {data['title']}",
            "commandId": "support.ticket",
            "params": cmd_params,
            "payload": cmd_params,
            "v3Command": cmd_obj,
        },
    }
    return norm_result(
        True,
        action={"type": "support_ticket", "data": data},
        extra={
            "status": "card_prepared",
            "autoSubmit": data["autoSubmit"],
            "v3_command": cmd_obj,
            "actions": [vh_action],
        },
    )


def _check_doc_access_sync(doc_id: str, doc_name: str, uid: str, email: str, is_delete: bool) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed() or not has_backing_store(DOCS_DB):
        return {"ok": True}
    if doc_id:
        rows = fallback_get_documents_by_ids(
            [doc_id],
            columns="id, user_id, name, is_shared",
            db_query_fn=db_query,
            has_store_fn=has_backing_store,
            require_store=False,
        )
        accessible = [r for r in rows if can_access_document(r, uid, email)]
    else:
        rows = fallback_list_documents(
            columns="id, user_id, name, is_shared",
            db_query_fn=db_query,
        )
        scored = [
            (-match_text_score(doc_name, str(r.get("name") or "")), i, r)
            for i, r in enumerate(rows)
            if can_access_document(r, uid, email) and match_text_score(doc_name, str(r.get("name") or "")) > 0.0
        ]
        scored.sort(key=lambda x: (x[0], x[1]))
        accessible = [x[2] for x in scored]
    if not accessible:
        return {"ok": False, "error": "DOCUMENT_NOT_FOUND"}
    if is_delete:
        owner_keys = {k for k in (uid.lower(), email.lower()) if k and k != "guest-copilot"}
        own_only = [r for r in accessible if str(r.get("user_id") or "").strip().lower() in owner_keys]
        if not own_only:
            return {"ok": False, "error": "DOCUMENT_PERMISSION_DENIED"}
    return {"ok": True, "doc": accessible[0]}


async def _check_doc_access_async(
    doc_id: str,
    doc_name: str,
    uid: str,
    email: str,
    role: str,
    ctx: Dict[str, Any],
    is_delete: bool,
) -> Dict[str, Any]:
    headers = build_internal_headers(uid, email, role or "lecturer", ctx)
    if doc_id:
        doc_meta = await http_get_json(
            f"{document_service_url()}/documents/{quote(doc_id, safe='')}",
            headers=headers,
            timeout=2.0,
        )
        if isinstance(doc_meta, dict) and doc_meta.get("id"):
            if not can_access_document(doc_meta, uid, email):
                return {"ok": False, "error": "DOCUMENT_PERMISSION_DENIED"}
            if is_delete:
                owner_keys = _expand_owner_alias_keys(uid, email)
                row_keys = _expand_owner_alias_keys(str(doc_meta.get("userId") or doc_meta.get("user_id") or ""))
                if not row_keys or not (row_keys & owner_keys):
                    return {"ok": False, "error": "DOCUMENT_PERMISSION_DENIED"}
            return {"ok": True, "doc": doc_meta, "doc_meta": doc_meta}
    else:
        my_url = f"{document_service_url()}/documents"
        if is_delete:
            raw_my = await http_get_json(my_url, headers=headers, params={"scope": "my", "limit": 150}, timeout=2.0)
            raw_shared = None
        else:
            raw_my, raw_shared = await asyncio.gather(
                http_get_json(my_url, headers=headers, params={"scope": "my", "limit": 150}, timeout=2.0),
                http_get_json(my_url, headers=headers, params={"scope": "shared", "limit": 200}, timeout=2.0),
            )

        def _unpack(p: Any) -> Optional[List[Dict[str, Any]]]:
            if isinstance(p, dict) and isinstance(p.get("documents"), list):
                return [d for d in p["documents"] if isinstance(d, dict)]
            if isinstance(p, list):
                return [d for d in p if isinstance(d, dict)]
            return None

        my_list = _unpack(raw_my)
        shared_list = _unpack(raw_shared) if not is_delete else []
        if my_list is not None or (not is_delete and shared_list is not None):
            pool = (my_list or []) + (shared_list or [])
            scored = [
                (-match_text_score(doc_name, str(r.get("name") or "")), i, r)
                for i, r in enumerate(pool)
                if match_text_score(doc_name, str(r.get("name") or "")) > 0.0
            ]
            scored.sort(key=lambda x: (x[0], x[1]))
            if not scored:
                return {"ok": False, "error": "DOCUMENT_NOT_FOUND"}
            best = scored[0][2]
            if is_delete:
                owner_keys = _expand_owner_alias_keys(uid, email)
                row_keys = _expand_owner_alias_keys(str(best.get("userId") or best.get("user_id") or ""))
                if not row_keys or not (row_keys & owner_keys):
                    return {"ok": False, "error": "DOCUMENT_PERMISSION_DENIED"}
            return {"ok": True, "doc": best}

    return await asyncio.to_thread(_check_doc_access_sync, doc_id, doc_name, uid, email, is_delete)


def _build_ui_intent_summary(
    act_type: str,
    target_scr: str,
    resolved_el_label: str = "",
    tab: str = "",
) -> str:
    if resolved_el_label:
        return resolved_el_label
    view_labels = {
        "open_profile": "Mở Hồ sơ cá nhân",
        "open_pricing": "Mở Bảng giá gói cước",
        "open_billing": "Mở Gói cước & Thanh toán",
        "open_support_tab": "Mở Trung tâm Hỗ trợ",
        "open_textbook_snipper": "Mở công cụ cắt ảnh giáo trình",
        "refresh_dashboard": "Làm mới Bảng điều khiển",
        "toggle_particles": "Cập nhật hiệu ứng hạt nền",
    }
    if act_type in view_labels:
        return view_labels[act_type]
    if act_type == "navigate" and tab:
        return f"Mở màn hình {target_scr} (tab {tab})"
    return f"Mở màn hình {target_scr}"


try:
    from ..ui_verbs import UI_INTERACT_VERBS, VALID_UI_ACTION_TYPES
except ImportError:
    from src.quanta_v3.ui_verbs import UI_INTERACT_VERBS, VALID_UI_ACTION_TYPES  # type: ignore

_VALID_UI_ACTION_TYPES = VALID_UI_ACTION_TYPES


def _normalize_screen_and_tab(target_scr: str, tab: str, act_type: str) -> tuple[str, str, set[str]]:
    """Đọc quantaUIAddressMap.json để kiểm danh sách screen thật & tự chuẩn hóa khi lệch (targetScreen, tab)."""
    amap = load_ui_whitelist()
    zones = amap.get("zones") or {}
    elements = amap.get("elements") or {}
    map_screens = {
        str(z.get("screen") or "").strip().lower()
        for z in zones.values()
        if isinstance(z, dict)
    } - {"", "*"}
    valid_screens = map_screens | {
        "dashboard", "upload", "generate", "review", "bank", "qgroup",
        "forum", "support", "study_groups", "pricing", "pricing.modal",
        "profile", "profile.modal", "billing", "billing.modal",
    }
    scr_norm = (target_scr or "").strip()
    if scr_norm.lower() == "admin":
        scr_norm = "admin_portal"
    elif scr_norm.lower() == "student":
        scr_norm = "student_portal"
    tab_norm = (tab or "").strip()
    if act_type == "open_support_tab":
        return "support", tab_norm, valid_screens
    if act_type in ("open_document_preview", "delete_document"):
        return "upload", tab_norm, valid_screens
    if act_type != "navigate" or not tab_norm:
        return scr_norm, tab_norm, valid_screens

    tab_low = tab_norm.lower()
    # 1. Nếu tab trùng tên 1 screen độc lập thực sự (vd targetScreen='forum', tab='bank') -> nắn sang screen đó
    if tab_low in valid_screens and tab_low != scr_norm.lower():
        return tab_low, "", valid_screens

    # 2. Tra ngược từ quantaUIAddressMap elements xem nút `-tab-{tab}` thuộc screen nào
    tab_token_dash = tab_low.replace("_", "-")
    matched_screens: set[str] = set()
    for eid, edef in elements.items():
        if not isinstance(edef, dict):
            continue
        eid_low = str(eid or "").lower()
        if "-tab-" not in eid_low:
            continue
        if eid_low.endswith(f"-tab-{tab_low}-btn") or eid_low.endswith(f"-tab-{tab_token_dash}-btn"):
            z_id = str(edef.get("zone") or "")
            z_scr = str((zones.get(z_id) or {}).get("screen") or "").strip().lower()
            if z_scr and z_scr != "*":
                matched_screens.add(z_scr)
    if len(matched_screens) == 1:
        owner_scr = next(iter(matched_screens))
        if owner_scr != scr_norm.lower():
            return owner_scr, tab_norm, valid_screens
    return scr_norm, tab_norm, valid_screens


async def _check_qgroup_ui_privacy_guard(
    act_type: str,
    target_name: str,
    target_scr: str,
    item_id: str,
    ctx: Dict[str, Any],
    user_message: str,
) -> Optional[Dict[str, Any]]:
    """Chốt chặn quyền riêng tư 3 trạng thái Q-Group trước khi mở hộp thoại hoặc bấm Huddle."""
    clean_item = str(item_id or "").strip()
    is_select_qgroup = act_type == "select_item" and (
        target_name == "qgroup-conversation-item"
        or (target_scr.lower() == "qgroup" and bool(clean_item))
    )
    is_huddle_click = act_type == "click" and target_name in (
        "qgroup-header-huddle-btn",
        "qgroup-menu-huddle-btn",
    )
    if not is_select_qgroup and not is_huddle_click:
        return None

    if is_select_qgroup and clean_item.lower().startswith("usr-"):
        return norm_result(
            False,
            item_id=clean_item,
            error="NOT_FRIENDS_NO_CONVERSATION",
            extra={
                "hint": "Chưa kết bạn với người này nên không có hộp thoại Q-Group để mở hoặc gọi Huddle. Vui lòng nhập chính xác địa chỉ email để gửi lời mời kết bạn trước ạ.",
            },
        )

    try:
        from ..turn_truth_guard import is_call_or_huddle_intent
    except ImportError:
        from src.quanta_v3.turn_truth_guard import is_call_or_huddle_intent  # type: ignore

    wants_huddle = is_huddle_click or bool(ctx.get("_plannedHuddleFollowup")) or is_call_or_huddle_intent(user_message)
    if not wants_huddle:
        return None

    check_dm_id = clean_item if is_select_qgroup else str(
        ctx.get("_priorSelectedQGroupId")
        or ctx.get("activeGroupId")
        or ctx.get("selectedGroupId")
        or ctx.get("activeConversationId")
        or ""
    ).strip()
    if not check_dm_id.lower().startswith("dm-"):
        return None

    try:
        from .common import QGROUPS_PATH
        from .social_helpers import extract_qgroup_entities, fetch_social_list
    except ImportError:
        from src.quanta_v3.executors.common import QGROUPS_PATH  # type: ignore
        from src.quanta_v3.executors.social_helpers import extract_qgroup_entities, fetch_social_list  # type: ignore

    user_email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    groups = await fetch_social_list("/qgroups", QGROUPS_PATH, ctx)
    if not isinstance(groups, list) or not groups:
        return None
    target_grp = next(
        (g for g in groups if isinstance(g, dict) and str(g.get("id") or "").strip() == check_dm_id),
        None,
    )
    if not isinstance(target_grp, dict) or not target_grp.get("isUnfriended"):
        return None

    ent = extract_qgroup_entities(groups, user_email)
    ff_match = next(
        (ff for ff in (ent.get("formerFriends") or []) if str(ff.get("id") or "").strip() == check_dm_id),
        {},
    )
    p_name = str(ff_match.get("name") or target_grp.get("directPartnerName") or target_grp.get("name") or "đồng nghiệp này").strip()
    p_email = str(ff_match.get("email") or target_grp.get("directPartnerEmail") or "").strip().lower()
    return norm_result(
        False,
        item_id=check_dm_id,
        error="UNFRIENDED_HUDDLE_REFRIEND_REQUIRED",
        extra={
            "partnerName": p_name,
            "partnerEmail": p_email,
            "dmId": check_dm_id,
            "suggestAction": "refriend",
            "hint": (
                f"Thầy/Cô và {p_name} đã hủy kết bạn nên hiện chỉ nhắn tin được trong hộp thoại cũ, "
                "chỉ gọi Huddle được khi đang là bạn bè. Em có thể gửi lời mời kết bạn lại và lưu ý phải chờ đối phương đồng ý mới gọi được ạ."
            ),
        },
    )


async def exec_ui_open_view(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    act_type = str(args.get("actionType") or "navigate").strip()
    if act_type not in _VALID_UI_ACTION_TYPES:
        return norm_result(False, error=f"UNSUPPORTED_UI_ACTION:{act_type}")

    raw_target_scr = args.get("targetScreen")
    has_explicit_scr = raw_target_scr is not None and str(raw_target_scr).strip() != ""
    explicit_scr = str(raw_target_scr or "").strip()
    target_scr = str(raw_target_scr or ("" if act_type == "wait_for" else (ctx.get("currentScreen") or "dashboard"))).strip()
    raw_tab = str(args.get("tab") or "").strip()
    target_name = str(args.get("targetName") or "").strip()
    role = str(ctx.get("userRole") or ctx.get("role") or "").lower()

    target_scr, normalized_tab, valid_screens = _normalize_screen_and_tab(target_scr, raw_tab, act_type)
    if normalized_tab != raw_tab:
        args = {**args, "tab": normalized_tab}

    if act_type == "wait_for" and not target_scr and not str(args.get("waitZone") or "").strip() and not target_name:
        return norm_result(False, error="MISSING_WAIT_TARGET")

    rbac_err = authorize_ui_target(role, target_scr, target_name)
    if rbac_err:
        return norm_result(False, error=str(rbac_err.get("error") or "FORBIDDEN_ADMIN_SCOPE"), extra={"hint": rbac_err.get("hint", "")})

    qg_guard = await _check_qgroup_ui_privacy_guard(
        act_type,
        target_name,
        target_scr,
        str(args.get("itemId") or args.get("targetGroupId") or ""),
        ctx,
        _user_message,
    )
    if qg_guard is not None:
        return qg_guard

    if role != "admin":
        flags = await asyncio.to_thread(get_system_feature_flags, ctx)
        if target_scr == "forum" and flags.get("forum_enabled") is False:
            return norm_result(False, error="MODULE_IN_MAINTENANCE:forum")
        if target_scr == "qgroup" and flags.get("qgroup_enabled") is False:
            return norm_result(False, error="MODULE_IN_MAINTENANCE:qgroup")
        if act_type == "open_pricing" and flags.get("payments_enabled") is False:
            return norm_result(False, error="MODULE_IN_MAINTENANCE:payments")

    if act_type == "navigate":
        if not has_explicit_scr and not target_scr:
            return norm_result(False, error="MISSING_TARGET_SCREEN")
        if target_scr.lower() not in valid_screens:
            return norm_result(
                False,
                error=f"INVALID_TARGET_SCREEN:{target_scr}",
                extra={"hint": f"Màn hình '{target_scr}' không tồn tại trên hệ thống."},
            )

    resolved_doc_id = str(args.get("documentId") or "").strip()
    resolved_doc_name = str(args.get("documentName") or target_name).strip()
    if act_type in ("open_document_preview", "delete_document"):
        if not (resolved_doc_id or resolved_doc_name):
            return norm_result(False, error="MISSING_DOCUMENT_TARGET")
        uid = str(ctx.get("userId") or "").strip()
        email = str(ctx.get("userEmail") or "").strip().lower()
        chk = await _check_doc_access_async(resolved_doc_id, resolved_doc_name, uid, email, role, ctx, act_type == "delete_document")
        if not chk.get("ok"):
            return norm_result(False, error=str(chk.get("error") or "DOCUMENT_NOT_FOUND"))
        doc_row = chk.get("doc") if isinstance(chk.get("doc"), dict) else {}
        if not resolved_doc_id and doc_row.get("id"):
            resolved_doc_id = str(doc_row["id"])
        if not resolved_doc_name and doc_row.get("name"):
            resolved_doc_name = str(doc_row["name"])
        if act_type == "open_document_preview" and resolved_doc_id:
            doc_meta = chk.get("doc_meta")
            if not isinstance(doc_meta, dict):
                headers = build_internal_headers(uid, email, role or "lecturer", ctx)
                doc_meta = await http_get_json(
                    f"{document_service_url()}/documents/{quote(resolved_doc_id, safe='')}",
                    headers=headers,
                    timeout=2.0,
                )
            if isinstance(doc_meta, dict) and doc_meta.get("hasOriginalFile") is False:
                raw_page = args.get("pageNumber")
                req_page = int(raw_page) if isinstance(raw_page, (int, float)) and int(raw_page) > 0 else None
                try:
                    from .docs_exec import exec_doc_read_pages
                    read_res = await exec_doc_read_pages(
                        {
                            "document_id": resolved_doc_id,
                            "start_page": req_page or 1,
                            "end_page": req_page if req_page else 3,
                            "include_chapters": True,
                        },
                        ctx,
                        _user_message,
                    )
                except Exception:
                    read_res = {}
                fallback_pages = (read_res.get("pages") or read_res.get("items") or []) if isinstance(read_res, dict) else []
                fallback_rag = (read_res.get("rag_sources") or []) if isinstance(read_res, dict) else []
                return norm_result(
                    False,
                    item_id=resolved_doc_id,
                    error="ORIGINAL_FILE_MISSING_404",
                    extra={
                        "httpStatus": 404,
                        "documentId": resolved_doc_id,
                        "documentName": resolved_doc_name,
                        "requestedPage": req_page,
                        "hasExtractedText": bool(fallback_pages),
                        "fallbackPages": fallback_pages[:4],
                        "rag_sources": fallback_rag,
                        "hint": (
                            "Tệp PDF/Word gốc của tài liệu này trả về HTTP 404 trên storage (không có tệp vật lý). "
                            "Không mở modal xem file gốc bị lỗi; hãy báo rõ lỗi 404 và trình bày nội dung văn bản đã trích từ fallbackPages (nếu có)."
                        ),
                    },
                )

    payload = {
        k: v
        for k, v in {
            "documentId": resolved_doc_id or args.get("documentId"),
            "documentName": resolved_doc_name or args.get("documentName"),
            "pageNumber": args.get("pageNumber"),
            "selector": args.get("selector"),
            "timeoutMs": args.get("timeoutMs"),
            "enabled": args.get("enabled"),
            "tab": args.get("tab"),
            "waitScreen": target_scr if act_type == "wait_for" else None,
            "text": args.get("text"),
            "value": args.get("value"),
            "checked": args.get("checked"),
            "mode": args.get("mode"),
            "targetGroupId": args.get("targetGroupId"),
            "targetPartnerEmail": args.get("targetPartnerEmail"),
            "targetGroupName": args.get("targetGroupName"),
            "itemId": args.get("itemId"),
            "kind": args.get("kind"),
        }.items()
        if v is not None and (v != "" or k in ("text", "value"))
    }
    vh_ctx = {**(ctx or {}), **({"_explicitTargetScreen": explicit_scr} if explicit_scr else {})}
    ui_err = await asyncio.to_thread(
        validate_virtual_hands_call,
        act_type,
        target_name,
        payload,
        _user_message,
        vh_ctx,
        target_scr,
    )
    if ui_err:
        err_code = str(ui_err.get("error") or "UI_VALIDATION_ERROR")
        return norm_result(False, error=err_code, extra=ui_err)

    resolved_el_label = ""
    resolved_el_href = ""
    if act_type in ("click", "type", "set_value") and target_name:
        try:
            from ..ui_whitelist import load_ui_whitelist as _load_wl
        except ImportError:
            from src.quanta_v3.ui_whitelist import load_ui_whitelist as _load_wl
        amap = _load_wl()
        el_meta = (amap.get("elements") or {}).get(target_name)
        if isinstance(el_meta, dict):
            resolved_el_label = str(el_meta.get("label") or "").strip()
            resolved_el_href = str(el_meta.get("href") or "").strip()
            ezone = str(el_meta.get("zone") or "")
            zscreen = str(((amap.get("zones") or {}).get(ezone) or {}).get("screen") or "")
            if zscreen == "*":
                target_scr = str(ctx.get("currentScreen") or target_scr or "dashboard").strip()
            elif zscreen and zscreen not in ("admin", "student"):
                target_scr = zscreen
        if resolved_el_href and not payload.get("href"):
            payload["href"] = resolved_el_href

    nested_cmd = args.get("command") if isinstance(args.get("command"), dict) else None
    nested_cmd_id = str(nested_cmd.get("commandId") or nested_cmd.get("command") or "").strip() if nested_cmd else ""
    nested_cmd_args = dict(nested_cmd.get("args") or nested_cmd.get("params") or {}) if nested_cmd else {}
    allowed_nested_cmds = {
        "ui.openView", "ui.navigate", "ui.interact",
        "qgroup.setPreference", "qgroup.membership", "qgroup.sendMessage",
        "qgroup.chatManage", "qgroup.group", "qgroup.friend",
        "studyGroup.manage", "forum.managePost", "doc.manage",
        "exam.generate", "exam.review", "exam.export", "support.ticket",
    }

    if nested_cmd_id and nested_cmd_id in allowed_nested_cmds:
        nested_domain_aliases = {
            "qgroup.setPreference": "qgroup.chatManage",
            "exam.review": "exam.reviewAction",
            "support.ticket": "support.prepareTicket",
        }
        if nested_cmd_id not in ("ui.openView", "ui.navigate", "ui.interact"):
            from ..capability_registry import get_capability_spec
            from . import execute_domain_tool
            mapped_tool = nested_domain_aliases.get(nested_cmd_id, nested_cmd_id)
            cap = get_capability_spec(mapped_tool)
            eff_role = role or "lecturer"
            if cap is not None and eff_role not in cap.allowedRoles:
                return norm_result(False, error="FORBIDDEN_ADMIN_SCOPE")
            if nested_cmd_id == "qgroup.setPreference":
                nested_cmd_args = {
                    **nested_cmd_args,
                    "action": nested_cmd_args.get("action") or ("pin" if "pinned" in nested_cmd_args else "mute"),
                }
            return await execute_domain_tool(mapped_tool, nested_cmd_args, ctx, _user_message)
        cmd_id = nested_cmd_id
        cmd_params = {**nested_cmd_args, "targetScreen": target_scr}
        act_type = "v3_command"
        payload = {"commandId": cmd_id, "args": cmd_params}
    elif act_type in ("open_document_preview", "delete_document"):
        cmd_id = "doc.manage"
        cmd_params = {
            "action": "delete" if act_type == "delete_document" else "preview",
            "documentId": resolved_doc_id or args.get("documentId") or "",
            "documentName": resolved_doc_name or args.get("documentName") or target_name,
            "pageNumber": args.get("pageNumber"),
        }
    elif act_type in UI_INTERACT_VERBS:
        cmd_id = "ui.interact"
        cmd_params = {
            "actionType": act_type,
            "targetName": target_name,
            **({"elementId": target_name} if target_name else {}),
            "targetScreen": target_scr,
            **payload,
        }
        if resolved_el_label and not args.get("intentSummary"):
            args = {**args, "intentSummary": resolved_el_label}
    else:
        if act_type == "toggle_particles":
            want_on = parse_bool_arg(args.get("enabled"), default=True)
            want_on = True if want_on is None else want_on
            await sync_auth_preferences(ctx, {"showParticles": want_on}, timeout=2.0)
            cmd_id = "account.manage"
            cmd_params = {"action": "toggle_particles", "enabled": want_on, "showParticles": want_on}
        else:
            cmd_id = "ui.openView"
            cmd_params = {"actionType": act_type, "targetScreen": target_scr, **payload}

    sync_domain = (
        "theme"
        if act_type == "toggle_particles"
        else "profile"
        if target_scr == "profile.modal" or act_type == "open_profile"
        else "payment"
        if target_scr in ("pricing", "pricing.modal") or act_type in ("open_pricing", "open_billing")
        else "textbook"
        if cmd_id == "doc.manage"
        else "qgroup"
        if cmd_id.startswith("qgroup.")
        else "forum"
        if cmd_id.startswith("forum.")
        else "support"
        if target_scr == "support" or act_type == "open_support_tab"
        else target_scr
    )
    visual_steps: List[Dict[str, Any]] = []
    if act_type == "toggle_particles":
        visual_steps = [
            {"kind": "sync_spotlight", "testId": "topheader-particle-toggle-btn", "label": "Cập nhật hiệu ứng hạt nền"}
        ]
    elif act_type == "open_profile":
        visual_steps = [
            {"kind": "open_modal", "triggerTestId": "sidebar-profile-btn", "modalTestId": "profile-modal", "label": "Mở Hồ sơ cá nhân"}
        ]
    elif act_type == "open_billing":
        visual_steps = [
            {"kind": "open_modal", "triggerTestId": "sidebar-billing-btn", "modalTestId": "sidebar-account-modal", "label": "Mở Gói cước & Hóa đơn"}
        ]
    elif act_type == "open_pricing":
        visual_steps = [
            {"kind": "open_modal", "triggerTestId": "sidebar-billing-btn", "modalTestId": "sidebar-account-modal", "label": "Mở Gói cước & Hóa đơn"},
            {"kind": "open_modal", "triggerTestId": "billing-open-pricing-btn", "modalTestId": "pricing-modal", "label": "Mở Bảng giá gói cước"},
        ]
    elif act_type == "open_support_tab" and str(args.get("tab") or "").strip().lower() == "create_ticket":
        visual_steps = [
            {"kind": "navigate", "screen": "support", "label": "Mở Trung tâm Hỗ trợ"},
            {"kind": "open_modal", "triggerTestId": "support-tab-create-ticket-btn", "modalTestId": "support-ticket-subject-input", "label": "Mở biểu mẫu tạo phiếu"},
        ]

    delta_out = {"showParticles": bool(cmd_params.get("showParticles"))} if act_type == "toggle_particles" else dict(cmd_params)
    v3_cmd_obj: Dict[str, Any] = {
        "command": cmd_id,
        **({"commandId": cmd_id} if cmd_id == "account.manage" else {}),
        "targetScreen": target_scr,
        "params": cmd_params,
        "syncDomain": sync_domain,
        "deltaPayload": delta_out,
    }
    if visual_steps:
        v3_cmd_obj["visualSteps"] = visual_steps

    computed_summary = str(args.get("intentSummary") or "").strip() or _build_ui_intent_summary(
        act_type,
        target_scr,
        resolved_el_label=resolved_el_label,
        tab=str(args.get("tab") or "").strip(),
    )

    action = {
        "type": "virtual_hands",
        "data": {
            "targetScreen": target_scr,
            "actionType": act_type,
            "targetName": target_name,
            "intentSummary": computed_summary,
            "payload": payload,
            "v3Command": v3_cmd_obj,
        },
    }
    return norm_result(
        True,
        item_id=str(args.get("documentId") or target_scr),
        url=resolved_el_href,
        action=action,
        extra={"v3_command": v3_cmd_obj, **({"href": resolved_el_href} if resolved_el_href else {})},
    )


async def exec_web_search(args: Dict[str, Any], _ctx: Dict[str, Any], user_message: str, generator: Any = None) -> Dict[str, Any]:
    q = str(args.get("query") or user_message or "").strip()
    max_res, max_ok = parse_bounded_int(args.get("max_results"), 5, min_val=1, max_val=10)
    if not max_ok or max_res is None:
        return norm_result(
            False,
            error="INVALID_MAX_RESULTS",
            extra={"hint": "Tham số `max_results` phải là số nguyên từ 1 đến 10."},
        )
    search_out = await run_external_web_search(query=q, generator=generator, max_results=max_res)
    items = search_out.get("results") or search_out.get("items") or []
    return norm_result(
        not bool(search_out.get("error")),
        items=items if isinstance(items, list) else [],
        error=str(search_out.get("error") or ""),
        extra=search_out,
    )
