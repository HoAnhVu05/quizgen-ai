# -*- coding: utf-8 -*-
"""payment.manage executor implementation."""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any, Dict, List
from urllib.parse import quote

try:
    from ..dev_db_fallback import is_cross_db_fallback_allowed
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import is_cross_db_fallback_allowed

from .account_exec_helpers import (
    _build_v3_vh_action,
    _fallback_orders_sync,
    _fallback_plans_sync,
    _fallback_subscription_sync,
    _is_account_http_get_patched,
)
from .common import (
    PAYMENT_DB,
    build_internal_headers,
    norm_result,
    parse_bounded_int,
    payment_service_url,
)

import sys

def _ae():
    mod_name = f"{__package__}.account_exec"
    return sys.modules[mod_name]

async def exec_payment_manage(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    action = str(args.get("action") or "list_plans").strip().lower()
    valid_actions = ("list_plans", "my_subscription", "validate_voucher", "create_order", "order_history", "auto_detect")
    if action not in valid_actions:
        return norm_result(False, error=f"UNSUPPORTED_PAYMENT_ACTION:{action}")

    headers = build_internal_headers(uid, email, role, ctx)

    if action == "list_plans":
        plan_err = ""
        if _is_account_http_get_patched():
            remote = await _ae().http_get_json(f"{payment_service_url()}/plans", headers=headers, timeout=3.0)
        else:
            r_pl = await _ae().http_json_with_status("GET", f"{payment_service_url()}/plans", headers=headers, timeout=3.0)
            remote = r_pl.get("data") if r_pl.get("ok") else None
            if not r_pl.get("ok"):
                plan_err = str(r_pl.get("error") or "SERVICE_UNAVAILABLE")
        plans = remote.get("plans") if isinstance(remote, dict) and isinstance(remote.get("plans"), list) else None
        if plans is None:
            if _ae().is_cross_db_fallback_allowed():
                plans = await asyncio.to_thread(_fallback_plans_sync)
            else:
                return norm_result(False, error=plan_err or "SERVICE_UNAVAILABLE")
        want_code = str(args.get("plan_code") or args.get("planCode") or "").strip().upper()
        if want_code and isinstance(plans, list):
            exact_p = [
                p for p in plans
                if isinstance(p, dict) and (str(p.get("code") or "").upper() == want_code or str(p.get("id") or "").upper() == want_code)
            ]
            plans = exact_p or [
                p for p in plans
                if isinstance(p, dict) and (want_code in str(p.get("code") or "").upper() or want_code in str(p.get("id") or "").upper())
            ]
        first_id = str(plans[0].get("id") or "") if plans and isinstance(plans[0], dict) else ""
        return norm_result(True, item_id=first_id, items=plans, extra={"plans": plans, "count": len(plans)})

    if not email and uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    prof = await asyncio.to_thread(_ae().resolve_verified_user_profile, uid, email, ctx)
    eff_uid = str(prof.get("user_id") or uid or email).strip()
    eff_email = str(prof.get("email") or email).strip().lower()
    headers = build_internal_headers(eff_uid, eff_email, role, ctx)

    if action == "my_subscription":
        sub_err = ""
        if _is_account_http_get_patched():
            remote, token_q = await asyncio.gather(
                _ae().http_get_json(
                    f"{payment_service_url()}/subscription/my",
                    headers=headers,
                    params={"user_id": eff_uid, "email": eff_email},
                    timeout=3.0,
                ),
                asyncio.to_thread(_ae().get_token_quota_summary, eff_uid, eff_email),
            )
        else:
            r_sub, token_q = await asyncio.gather(
                _ae().http_json_with_status(
                    "GET",
                    f"{payment_service_url()}/subscription/my",
                    headers=headers,
                    params={"user_id": eff_uid, "email": eff_email},
                    timeout=3.0,
                ),
                asyncio.to_thread(_ae().get_token_quota_summary, eff_uid, eff_email),
            )
            remote = r_sub.get("data") if r_sub.get("ok") else None
            if not r_sub.get("ok"):
                sub_err = str(r_sub.get("error") or "SUBSCRIPTION_UNAVAILABLE")
        sub = remote if isinstance(remote, dict) else (
            await asyncio.to_thread(_fallback_subscription_sync, eff_uid, eff_email)
            if _ae().is_cross_db_fallback_allowed()
            else {}
        )
        if not sub:
            return norm_result(False, error=sub_err or "SUBSCRIPTION_UNAVAILABLE")
        if token_q and isinstance(sub, dict):
            sub = {**sub, "tokenQuota": token_q}
        extra_out: Dict[str, Any] = {"subscription": sub}
        if token_q:
            extra_out["tokenQuota"] = token_q
        return norm_result(True, item_id=eff_uid, items=[sub], extra=extra_out)

    if action == "order_history":
        status_f = str(args.get("status") or "").strip()
        params: Dict[str, Any] = {"user_id": eff_uid, "email": eff_email}
        if status_f:
            params["status"] = status_f
        ord_err = ""
        if _is_account_http_get_patched():
            remote = await _ae().http_get_json(f"{payment_service_url()}/orders/history", headers=headers, params=params, timeout=3.0)
        else:
            r_ord = await _ae().http_json_with_status("GET", f"{payment_service_url()}/orders/history", headers=headers, params=params, timeout=3.0)
            remote = r_ord.get("data") if r_ord.get("ok") else None
            if not r_ord.get("ok"):
                ord_err = str(r_ord.get("error") or "SERVICE_UNAVAILABLE")
        if isinstance(remote, dict) and isinstance(remote.get("orders"), list):
            orders = remote["orders"]
        elif isinstance(remote, list):
            orders = remote
        elif _ae().is_cross_db_fallback_allowed():
            orders = await asyncio.to_thread(_fallback_orders_sync, eff_uid, eff_email, status_f)
        else:
            return norm_result(False, error=ord_err or "SERVICE_UNAVAILABLE")
        first_id = str(orders[0].get("id") or "") if orders and isinstance(orders[0], dict) else ""
        return norm_result(True, item_id=first_id, items=orders, extra={"orders": orders, "count": len(orders)})

    if action == "auto_detect":
        oid = str(args.get("order_id") or args.get("orderId") or args.get("id") or "").strip()
        if not oid:
            return norm_result(False, error="MISSING_ORDER_ID")
        res = await _ae().http_json_with_status("POST", f"{payment_service_url()}/orders/{quote(oid, safe='')}/auto-detect", headers=headers, timeout=5.0)
        if not res.get("ok"):
            detail = (res.get("data") or {}).get("detail") if isinstance(res.get("data"), dict) else ""
            return norm_result(False, item_id=oid, error=str(res.get("error") or "PAYMENT_AUTO_DETECT_PENDING"), extra={"hint": str(detail or "")})
        d = res.get("data") if isinstance(res.get("data"), dict) else {}
        return norm_result(True, item_id=oid, items=[d] if d else [], extra={"order": d, **d})

    if action == "validate_voucher":
        code = str(args.get("code") or args.get("voucher_code") or args.get("voucherCode") or "").strip().upper()
        if not code:
            return norm_result(False, error="MISSING_VOUCHER_CODE")
        plan_id = str(args.get("plan_id") or args.get("planId") or "").strip() or None
        plan_code_v = str(args.get("plan_code") or args.get("planCode") or "").strip().upper()
        if not plan_id and plan_code_v:
            remote_plans = await _ae().http_get_json(f"{payment_service_url()}/plans", headers=headers, timeout=3.0)
            plans_v = (
                remote_plans.get("plans")
                if isinstance(remote_plans, dict) and isinstance(remote_plans.get("plans"), list)
                else await asyncio.to_thread(_fallback_plans_sync)
            )
            for p in plans_v:
                if isinstance(p, dict) and (str(p.get("code") or "").upper() == plan_code_v or str(p.get("id") or "").upper() == plan_code_v):
                    plan_id = str(p.get("id") or "").strip() or None
                    break
        body: Dict[str, Any] = {"code": code}
        if plan_id:
            body["plan_id"] = plan_id
        res = await _ae().http_json_with_status("POST", f"{payment_service_url()}/vouchers/validate", headers=headers, json_body=body, timeout=4.0)
        if not res.get("ok"):
            return norm_result(False, item_id=code, error=str(res.get("error") or "INVALID_VOUCHER"))
        vdata = res.get("data") if isinstance(res.get("data"), dict) else {}
        if vdata.get("valid") is False:
            return norm_result(
                False,
                item_id=code,
                error=str(vdata.get("error") or vdata.get("message") or "INVALID_VOUCHER"),
                extra={"voucher": vdata},
            )
        visual_steps = [
            {"kind": "sync_spotlight", "testId": "sidebar-billing-btn", "label": f"Đã kiểm tra voucher {code}"},
        ]
        cur_scr = str(ctx.get("currentScreen") or "dashboard").strip() or "dashboard"
        vh_act = _build_v3_vh_action(
            target_screen=cur_scr,
            command_id="payment.manage",
            params={
                "action": "validate_voucher",
                "code": code,
                "planId": plan_id or "",
                "alreadyExecutedByBackend": True,
                "deltaPayload": vdata,
            },
            intent_summary=f"Kiểm tra mã giảm giá {code}",
            sync_domain="payment",
            delta_payload=vdata,
            visual_steps=visual_steps,
        )
        return norm_result(
            True,
            item_id=code,
            action=vh_act,
            extra={"voucher": vdata, "v3_command": vh_act["data"]["v3Command"]},
        )

    # action == "create_order"
    plan_id = str(args.get("plan_id") or args.get("planId") or "").strip()
    plan_code = str(args.get("plan_code") or args.get("planCode") or "").strip().upper()
    remote_plans = await _ae().http_get_json(f"{payment_service_url()}/plans", headers=headers, timeout=3.0)
    plans_list = (
        remote_plans.get("plans")
        if isinstance(remote_plans, dict) and isinstance(remote_plans.get("plans"), list)
        else await asyncio.to_thread(_fallback_plans_sync)
    )
    matched_plan: Dict[str, Any] | None = None
    for p in plans_list:
        if not isinstance(p, dict):
            continue
        p_id = str(p.get("id") or "")
        p_code = str(p.get("code") or "").upper()
        if (plan_id and p_id == plan_id) or (plan_code and (p_code == plan_code or p_id.upper() == plan_code)):
            matched_plan = p
            plan_id = p_id or plan_id
            plan_code = p_code or plan_code
            break
    if not plan_id:
        return norm_result(False, error="MISSING_PLAN_ID")
    if (
        plan_code == "FREE"
        or plan_id.lower() == "plan_free"
        or (matched_plan is not None and int(matched_plan.get("price_vnd") or 0) <= 0)
    ):
        return norm_result(
            False,
            item_id=plan_id,
            error="FREE_PLAN_NO_ORDER_REQUIRED",
            extra={"hint": "Gói Trải Nghiệm (FREE) là gói mặc định miễn phí, không cần tạo đơn hàng thanh toán."},
        )

    user_name = str(args.get("user_name") or ctx.get("userName") or eff_email or "Giảng viên").strip()
    payment_method = str(args.get("payment_method") or args.get("paymentMethod") or "VIETQR").strip().upper()
    voucher_code = str(args.get("voucher_code") or args.get("voucherCode") or args.get("code") or "").strip().upper() or None

    order_req: Dict[str, Any] = {
        "plan_id": plan_id,
        "user_id": eff_uid,
        "user_email": eff_email,
        "user_name": user_name,
        "payment_method": payment_method,
    }
    if voucher_code:
        order_req["voucher_code"] = voucher_code

    pay_timeout = float(os.getenv("QUANTA_PAYMENT_CREATE_TIMEOUT_SEC", "20.0") or 20.0)
    res = await _ae().http_json_with_status("POST", f"{payment_service_url()}/orders/create", headers=headers, json_body=order_req, timeout=max(pay_timeout, 15.0))
    if not res.get("ok"):
        return norm_result(False, error=str(res.get("error") or "CREATE_ORDER_FAILED"))
    odata = res.get("data") if isinstance(res.get("data"), dict) else {}
    order_id = str(odata.get("order_id") or odata.get("id") or "")
    if not order_id:
        return norm_result(False, error="CREATE_ORDER_FAILED")
    qr_url = str(odata.get("qr_url") or "")
    raw_amt = odata.get("amount_vnd") if odata.get("amount_vnd") is not None else odata.get("final_amount")
    try:
        amt_int = int(raw_amt) if raw_amt is not None else -1
    except (TypeError, ValueError):
        amt_int = -1
    instant_activated = (
        str(odata.get("status") or "").upper() == "COMPLETED"
        or odata.get("instant_activated") is True
        or (amt_int == 0 and not qr_url)
    )
    odata_out = {**odata, "instantActivated": instant_activated}
    visual_steps = [
        {
            "kind": "sync_spotlight",
            "testId": "sidebar-billing-btn",
            "label": (
                f"Đã kích hoạt ngay gói {plan_code or plan_id}"
                if instant_activated
                else f"Đã khởi tạo đơn hàng gói {plan_code or plan_id}"
            ),
        },
    ]
    cur_scr = str(ctx.get("currentScreen") or "dashboard").strip() or "dashboard"
    vh_act = _build_v3_vh_action(
        target_screen=cur_scr,
        command_id="payment.manage",
        params={
            "action": "create_order",
            "planId": plan_id,
            "orderId": order_id,
            "voucherCode": voucher_code or "",
            "instantActivated": instant_activated,
            "alreadyExecutedByBackend": True,
            "deltaPayload": odata_out,
        },
        intent_summary=(
            f"Kích hoạt ngay gói {plan_code or plan_id} (0đ)"
            if instant_activated
            else f"Khởi tạo đơn hàng thanh toán gói {plan_code or plan_id}"
        ),
        sync_domain="payment",
        delta_payload=odata_out,
        visual_steps=visual_steps,
    )
    return norm_result(
        True,
        item_id=order_id,
        url=qr_url,
        action=vh_act,
        extra={"order": odata_out, "instantActivated": instant_activated, "v3_command": vh_act["data"]["v3Command"]},
    )

