# -*- coding: utf-8 -*-
"""
Quanta v3.1 — Account & Payment Executor (`executors/account_exec.py`):
- `account.manage`: `get_profile | update_profile | list_prefs | set_prefs | toggle_particles | revoke_sessions`
  gọi `auth-service` (`GET /me`, `PUT /profile`, `GET/PUT /preferences`, `POST /revoke-other-sessions`).
- `payment.manage`: `list_plans | my_subscription | validate_voucher | create_order | order_history`
  gọi `payment-service` (`/plans`, `/subscription/my`, `/vouchers/validate`, `/orders/create`, `/orders/history`).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any, Dict, List

from urllib.parse import quote

try:
    from ..dev_db_fallback import (
        fallback_payment_orders,
        fallback_payment_plans,
        fallback_payment_subscription_and_limits,
        fallback_query_support_tickets,
        fallback_resolve_auth_user,
        is_cross_db_fallback_allowed,
    )
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import (
        fallback_payment_orders,
        fallback_payment_plans,
        fallback_payment_subscription_and_limits,
        fallback_query_support_tickets,
        fallback_resolve_auth_user,
        is_cross_db_fallback_allowed,
    )

from .common import (
    AUTH_DB,
    PAYMENT_DB,
    auth_service_url,
    build_internal_headers,
    db_query,
    get_token_quota_summary,
    has_backing_store,
    http_get_json,
    http_json_with_status,
    norm_result,
    parse_bool_arg,
    parse_bounded_int,
    payment_service_url,
    resolve_verified_user_profile,
    support_service_url,
    sync_auth_preferences,
)

_orig_account_http_get = http_get_json


from .account_exec_helpers import (
    _AVATAR_URL_VALID_RE,
    _IMAGE_PLACEHOLDER_RE,
    _PROFILE_FIELD_ALIASES,
    _build_v3_vh_action,
    _fallback_orders_sync,
    _fallback_plans_sync,
    _fallback_profile_sync,
    _fallback_subscription_sync,
    _is_account_http_get_patched,
    _is_image_attachment,
    _is_valid_avatar_url,
    _resolve_avatar_url_from_context,
)
from .account_exec_account import exec_account_manage
from .account_exec_payment import exec_payment_manage


async def exec_billing_read(args: Dict[str, Any], ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    """Đọc hợp nhất tài khoản, gói cước, quota, đơn hàng & phiếu hỗ trợ (`billing.read`)."""
    raw_act = str(args.get("action") or args.get("mode") or "my_subscription").strip().lower()
    act_alias = {
        "plans": "list_plans",
        "subscription": "my_subscription",
        "orders": "order_history",
        "order": "order_status",
        "tickets": "list_tickets",
        "unread": "support_unread",
        "unread_count": "support_unread",
        "faq_categories": "faq",
        "faq_articles": "faq",
        "faq_detail": "faq",
        "profile": "get_profile",
        "prefs": "list_prefs",
        "preferences": "list_prefs",
    }
    action = act_alias.get(raw_act, raw_act)
    if action in ("get_profile", "list_prefs"):
        return await exec_account_manage({**args, "action": action}, ctx, user_message)
    if action in ("list_plans", "my_subscription", "order_history"):
        return await exec_payment_manage({**args, "action": action}, ctx, user_message)
    if action == "quota":
        res = await exec_payment_manage({**args, "action": "my_subscription"}, ctx, user_message)
        if res.get("ok"):
            res["quota"] = res.get("subscription")
        return res

    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    headers = build_internal_headers(uid, email, role, ctx)

    if action == "faq":
        art_slug = str(args.get("article_slug") or args.get("articleSlug") or args.get("slug") or "").strip()
        cat_id = str(args.get("category_id") or args.get("categoryId") or "").strip()
        faq_q = str(args.get("query") or args.get("keyword") or args.get("search") or "").strip()
        if art_slug:
            res = await http_json_with_status("GET", f"{support_service_url()}/faq/articles/{quote(art_slug, safe='')}", headers=headers, timeout=3.0)
            if not res.get("ok") or not isinstance(res.get("data"), dict):
                return norm_result(False, item_id=art_slug, error=str(res.get("error") or f"FAQ_ARTICLE_NOT_FOUND:{art_slug}"))
            art = res["data"]
            return norm_result(True, item_id=str(art.get("id") or art_slug), items=[art], extra={"article": art})
        if cat_id or faq_q or raw_act == "faq_articles":
            f_params = {k: v for k, v in (("category_id", cat_id), ("search", faq_q)) if v}
            res = await http_json_with_status("GET", f"{support_service_url()}/faq/articles", headers=headers, params=f_params, timeout=3.0)
            if not res.get("ok"):
                return norm_result(False, error=str(res.get("error") or "FAQ_UNAVAILABLE"))
            arts = res.get("data") if isinstance(res.get("data"), list) else []
            first_id = str(arts[0].get("id") or "") if arts and isinstance(arts[0], dict) else ""
            return norm_result(True, item_id=first_id, items=arts, extra={"articles": arts, "count": len(arts)})
        cats_res, arts_res = await asyncio.gather(
            http_json_with_status("GET", f"{support_service_url()}/faq/categories", headers=headers, timeout=3.0),
            http_json_with_status("GET", f"{support_service_url()}/faq/articles", headers=headers, timeout=3.0),
        )
        if not cats_res.get("ok") and not arts_res.get("ok"):
            return norm_result(False, error=str(cats_res.get("error") or arts_res.get("error") or "FAQ_UNAVAILABLE"))
        cats = cats_res.get("data") if isinstance(cats_res.get("data"), list) else []
        arts = arts_res.get("data") if isinstance(arts_res.get("data"), list) else []
        items_out = cats if raw_act == "faq_categories" else (arts or cats)
        first_id = str(items_out[0].get("id") or "") if items_out and isinstance(items_out[0], dict) else ""
        return norm_result(True, item_id=first_id, items=items_out, extra={"categories": cats, "articles": arts, "count": len(items_out)})

    if not email and uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    if action == "order_status":
        oid = str(args.get("order_id") or args.get("orderId") or args.get("id") or "").strip()
        if not oid:
            return norm_result(False, error="MISSING_ORDER_ID")
        res = await http_json_with_status("GET", f"{payment_service_url()}/orders/{quote(oid, safe='')}/status", headers=headers, timeout=3.5)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return norm_result(False, item_id=oid, error=str(res.get("error") or f"ORDER_NOT_FOUND:{oid}"))
        odata = res["data"]
        return norm_result(True, item_id=str(odata.get("order_id") or oid), items=[odata], extra={"order": odata})

    if action == "support_unread":
        res = await http_json_with_status("GET", f"{support_service_url()}/unread-count", headers=headers, timeout=3.0)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return norm_result(False, error=str(res.get("error") or "SUPPORT_UNREAD_UNAVAILABLE"))
        cnt = int(res["data"].get("unread_count") or 0)
        return norm_result(True, extra={"unread_count": cnt, "unreadCount": cnt})

    if action == "list_tickets":
        limit, lim_ok = parse_bounded_int(args.get("limit"), 10, min_val=1, max_val=20)
        if not lim_ok or limit is None:
            return norm_result(False, error="INVALID_LIMIT", extra={"hint": "Tham số limit phải là số nguyên từ 1 đến 20."})
        status_filter = str(args.get("status") or "").strip().upper()
        t_params: Dict[str, Any] = {"limit": limit}
        if status_filter:
            t_params["status"] = status_filter
        res = await http_json_with_status("GET", f"{support_service_url()}/tickets", headers=headers, params=t_params, timeout=3.0)
        if res.get("ok"):
            data = res.get("data")
            tickets = data[:limit] if isinstance(data, list) else (data.get("tickets", [])[:limit] if isinstance(data, dict) else [])
            first_id = str(tickets[0].get("id") or "") if tickets and isinstance(tickets[0], dict) else ""
            return norm_result(True, item_id=first_id, items=tickets, extra={"count": len(tickets), "tickets": tickets})
        if (res.get("status_code", 0) == 0 or res.get("status_code", 0) >= 500) and is_cross_db_fallback_allowed():
            tickets = await asyncio.to_thread(fallback_query_support_tickets, uid, email, limit, db_query_fn=db_query, has_store_fn=has_backing_store)
            if status_filter:
                tickets = [t for t in tickets if isinstance(t, dict) and str(t.get("status") or "").upper() == status_filter]
            first_id = str(tickets[0].get("id") or "") if tickets and isinstance(tickets[0], dict) else ""
            return norm_result(True, item_id=first_id, items=tickets, extra={"count": len(tickets), "tickets": tickets})
        return norm_result(False, error=str(res.get("error") or "TICKETS_UNAVAILABLE"))

    if action == "ticket_detail":
        tid = str(args.get("ticketId") or args.get("ticket_id") or args.get("id") or args.get("ticketCode") or "").strip()
        if not tid:
            return norm_result(False, error="MISSING_TICKET_ID")
        res = await http_json_with_status("GET", f"{support_service_url()}/tickets/{quote(tid, safe='')}", headers=headers, timeout=3.0)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return norm_result(False, item_id=tid, error=str(res.get("error") or f"TICKET_NOT_FOUND:{tid}"))
        tdata = res["data"]
        return norm_result(True, item_id=str(tdata.get("id") or tid), items=[tdata], extra={"ticket": tdata})

    return norm_result(False, error=f"UNSUPPORTED_BILLING_READ_ACTION:{raw_act}")


__all__ = ["exec_account_manage", "exec_billing_read", "exec_payment_manage"]
