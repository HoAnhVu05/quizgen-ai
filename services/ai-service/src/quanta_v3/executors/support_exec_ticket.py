# -*- coding: utf-8 -*-
"""Support ticket lookup, quota summary, and prepareTicket executor."""
from __future__ import annotations
import asyncio, json, re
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
    from ..dev_db_fallback import (fallback_get_documents_by_ids, fallback_list_documents,
                                   fallback_payment_subscription_and_limits, fallback_query_support_tickets,
                                   fallback_resolve_auth_user, is_cross_db_fallback_allowed)
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import (fallback_get_documents_by_ids, fallback_list_documents,
                                               fallback_payment_subscription_and_limits, fallback_query_support_tickets,
                                               fallback_resolve_auth_user, is_cross_db_fallback_allowed)
from .common import (
    AUTH_DB, DOCS_DB, PAYMENT_DB, SUPPORT_DB, _expand_owner_alias_keys, build_internal_headers,
    can_access_document, db_query, document_service_url, get_system_feature_flags,
    get_token_quota_summary, has_backing_store, http_get_json, http_json_with_status,
    http_patch_json, match_text_score, norm_result, parse_bool_arg, parse_bounded_int,
    payment_service_url, support_service_url, sync_auth_preferences,
)

_SUP_FACADE_MOD = None

def _sup():
    if _SUP_FACADE_MOD is not None:
        return _SUP_FACADE_MOD
    from . import support_exec as _m
    return _m


def _query_tickets_sync(uid: str, email: str, limit: int) -> List[Dict[str, Any]]:
    return fallback_query_support_tickets(
        uid,
        email,
        limit,
        db_query_fn=_sup().db_query,
        has_store_fn=_sup().has_backing_store,
    )


def _query_quota_sync(uid: str, email: str) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed():
        return {"user": None, "quota": None}
    cands = [x for x in (email, uid) if x and x != "guest-copilot"]
    u_row = fallback_resolve_auth_user(cands, db_query_fn=_sup().db_query, has_store_fn=_sup().has_backing_store) if cands else None
    eff_uid = str(u_row["id"]) if u_row else uid
    keys = [k for k in (eff_uid, uid, email) if k and k != "guest-copilot"]
    pay_fb = fallback_payment_subscription_and_limits(
        keys,
        base_plan_code=str((u_row or {}).get("plan_tier") or "FREE"),
        db_query_fn=_sup().db_query,
        has_store_fn=_sup().has_backing_store,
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
        remote = await _sup().http_get_json(f"{support_service_url()}/tickets", headers=headers, params={"limit": limit}, timeout=2.0)
        tickets = remote[:limit] if isinstance(remote, list) else await asyncio.to_thread(_query_tickets_sync, uid, email, limit)
        return norm_result(True, items=tickets, extra={"count": len(tickets), "tickets": tickets})

    if mode == "quota":
        if not email and uid in ("", "guest-copilot"):
            return norm_result(True, extra={"user": None, "quota": None, "note": "Người dùng chưa đăng nhập."})
        headers = build_internal_headers(uid, email, role, ctx)
        remote, token_q = await asyncio.gather(
            _sup().http_get_json(
                f"{payment_service_url()}/subscription/my",
                headers=headers,
                params={"user_id": uid, "email": email},
                timeout=2.0,
            ),
            asyncio.to_thread(_sup().get_token_quota_summary, uid, email),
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
        res = await _sup().http_json_with_status("POST", f"{support_service_url()}/faq/articles/{quote(art_id, safe='')}/vote", headers=headers, json_body={"helpful": helpful_b}, timeout=3.0)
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
        res = await _sup().http_json_with_status("POST", f"{support_service_url()}/ai/auto-suggest", headers=headers, json_body=body_s, timeout=4.0)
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
            res = await _sup().http_json_with_status("POST", f"{support_service_url()}/tickets/{quote(tid, safe='')}/messages", headers=headers, json_body={"message_body": msg_text, "is_internal_note": bool(parse_bool_arg(args.get("is_internal_note"), default=False))}, timeout=4.0)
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
            res = await _sup().http_json_with_status("PATCH", f"{support_service_url()}/tickets/{quote(tid, safe='')}/status", headers=headers, json_body=st_body, timeout=4.0)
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
        res = await _sup().http_json_with_status("POST", f"{support_service_url()}/tickets/{quote(tid, safe='')}/feedback", headers=headers, json_body=fb_body, timeout=4.0)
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
        res_tk = await _sup().http_json_with_status(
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
