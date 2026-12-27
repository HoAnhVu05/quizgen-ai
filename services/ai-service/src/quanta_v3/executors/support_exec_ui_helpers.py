# -*- coding: utf-8 -*-
"""UI access/privacy guards, screen normalization, and web search executor."""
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



def _check_doc_access_sync(doc_id: str, doc_name: str, uid: str, email: str, is_delete: bool) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed() or not _sup().has_backing_store(DOCS_DB):
        return {"ok": True}
    if doc_id:
        rows = fallback_get_documents_by_ids(
            [doc_id],
            columns="id, user_id, name, is_shared",
            db_query_fn=_sup().db_query,
            has_store_fn=_sup().has_backing_store,
            require_store=False,
        )
        accessible = [r for r in rows if can_access_document(r, uid, email)]
    else:
        rows = fallback_list_documents(
            columns="id, user_id, name, is_shared",
            db_query_fn=_sup().db_query,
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
        doc_meta = await _sup().http_get_json(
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
            raw_my = await _sup().http_get_json(my_url, headers=headers, params={"scope": "my", "limit": 150}, timeout=2.0)
            raw_shared = None
        else:
            raw_my, raw_shared = await asyncio.gather(
                _sup().http_get_json(my_url, headers=headers, params={"scope": "my", "limit": 150}, timeout=2.0),
                _sup().http_get_json(my_url, headers=headers, params={"scope": "shared", "limit": 200}, timeout=2.0),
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

    return await asyncio.to_thread(_sup()._check_doc_access_sync, doc_id, doc_name, uid, email, is_delete)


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

    wants_huddle = is_huddle_click or bool(ctx.get("_plannedHuddleFollowup"))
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




async def exec_web_search(args: Dict[str, Any], _ctx: Dict[str, Any], user_message: str, generator: Any = None) -> Dict[str, Any]:
    q = str(args.get("query") or user_message or "").strip()
    max_res, max_ok = parse_bounded_int(args.get("max_results"), 5, min_val=1, max_val=10)
    if not max_ok or max_res is None:
        return norm_result(
            False,
            error="INVALID_MAX_RESULTS",
            extra={"hint": "Tham số `max_results` phải là số nguyên từ 1 đến 10."},
        )
    search_out = await _sup().run_external_web_search(query=q, generator=generator, max_results=max_res)
    items = search_out.get("results") or search_out.get("items") or []
    return norm_result(
        not bool(search_out.get("error")),
        items=items if isinstance(items, list) else [],
        error=str(search_out.get("error") or ""),
        extra=search_out,
    )
