# -*- coding: utf-8 -*-
"""Quanta v3 ui.openView executor."""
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


try:
    from ..ui_verbs import UI_INTERACT_VERBS, VALID_UI_ACTION_TYPES
except ImportError:
    from src.quanta_v3.ui_verbs import UI_INTERACT_VERBS, VALID_UI_ACTION_TYPES  # type: ignore

_VALID_UI_ACTION_TYPES = VALID_UI_ACTION_TYPES

from .support_exec_ui_helpers import (
    _build_ui_intent_summary, _check_doc_access_async, _check_doc_access_sync,
    _check_qgroup_ui_privacy_guard, _normalize_screen_and_tab,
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
        flags = await asyncio.to_thread(_sup().get_system_feature_flags, ctx)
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
                doc_meta = await _sup().http_get_json(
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
        _sup().validate_virtual_hands_call,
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
            await _sup().sync_auth_preferences(ctx, {"showParticles": want_on}, timeout=2.0)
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
