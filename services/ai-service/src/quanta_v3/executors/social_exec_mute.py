# -*- coding: utf-8 -*-
"""Q-Group setMute and membership management executors."""
from __future__ import annotations
import asyncio, json, re, time
from typing import Any, Dict, List, Optional
from urllib.parse import quote
try:
    from ..dev_db_fallback import fallback_get_documents_by_ids, is_cross_db_fallback_allowed
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import fallback_get_documents_by_ids, is_cross_db_fallback_allowed
from .common import (
    DOCS_DB, FORUM_POSTS_PATH, FRIEND_REQUESTS_PATH, QGROUPS_PATH, QGROUP_INVITATIONS_PATH,
    build_internal_headers, db_query, document_service_url, extract_search_query,
    get_system_feature_flags, has_backing_store, http_delete_json, http_get_json,
    http_json_with_status, http_patch_json, http_post_json, match_text_score, norm_result,
    parse_bool_arg, parse_bounded_int, payment_service_url, resolve_verified_user_profile,
    strip_accents, sync_auth_preferences, tokenize,
)
from .exam_helpers import load_saved_exam_questions_async, load_saved_exam_questions_sync, normalize_questions_for_export
from .social_helpers import (
    build_forum_meta_content, extract_qgroup_entities, fetch_social_list,
    fetch_social_list_with_status, filter_channels, filter_friends, is_strict_valid_email,
    is_study_channel_group, parse_forum_meta_content, parse_requests,
    resolve_and_authorize_qgroup_target, search_lecturers_async,
)

_SE_FACADE_MOD = None

def _se():
    if _SE_FACADE_MOD is not None:
        return _SE_FACADE_MOD
    from . import social_exec as _m
    return _m


async def exec_qgroup_set_mute(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    if await _se()._check_qgroup_maintenance(ctx):
        return norm_result(False, error="MODULE_IN_MAINTENANCE:qgroup")
    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    target_id = str(args.get("targetId") or args.get("groupId") or "").strip()
    target_name = str(args.get("targetName") or args.get("groupName") or target_id).strip()
    if not target_id and (target_name or args.get("targetEmail")):
        resolved_tid, resolved_tname, _, q_err = await _se()._resolve_qgroup_id(ctx, email, args)
        if q_err:
            return norm_result(False, item_id=resolved_tid, error=q_err)
        target_id = resolved_tid
        if resolved_tname:
            target_name = resolved_tname
    if not target_id:
        return norm_result(
            False,
            error="QGROUP_TARGET_NOT_FOUND",
            extra={"hint": "Chưa tìm thấy người bạn hoặc nhóm Q-Group tương ứng trong danh sách hiện có của Thầy/Cô."},
        )

    raw_action = str(args.get("action") or "").strip().lower()
    is_pin = raw_action == "pin" or (not raw_action and args.get("pinned") is not None and args.get("muted") is None)
    pref_action = "pin" if is_pin else "mute"

    if is_pin:
        raw_val = args.get("pinned") if args.get("pinned") is not None else args.get("value")
        if raw_val is None:
            return norm_result(False, error="EXPLICIT_PIN_STATE_REQUIRED")
        state_val = parse_bool_arg(raw_val, default=None)
        if state_val is None:
            return norm_result(False, error="INVALID_BOOL_PARAM")
        pref_patch = {"qgroupPinned": {target_id: state_val}, "pinnedGroupId": target_id, "pinned": state_val}
        group_patch = {"pinned": state_val}
        delta_key = "pinned"
        spotlight_tid = "qgroup-menu-pin-btn"
        action_label = f"{'Ghim' if state_val else 'Bỏ ghim'} hội thoại {target_name}"
    else:
        raw_val = args.get("muted") if args.get("muted") is not None else args.get("value")
        if raw_val is None:
            return norm_result(False, error="EXPLICIT_MUTE_STATE_REQUIRED")
        state_val = parse_bool_arg(raw_val, default=None)
        if state_val is None:
            return norm_result(False, error="INVALID_BOOL_PARAM")
        pref_patch = {"qgroupMuted": {target_id: state_val}, "mutedGroupId": target_id, "muted": state_val}
        group_patch = {"muted": state_val}
        delta_key = "muted"
        spotlight_tid = "qgroup-header-mute-btn"
        action_label = f"{'Tắt' if state_val else 'Bật'} thông báo cho {target_name}"

    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()

    groups = await _se().fetch_social_list("/qgroups", QGROUPS_PATH, ctx)
    ent = extract_qgroup_entities(groups, email)
    known_ids = {
        str(item.get("id") or "").strip()
        for item in (ent.get("friends") or []) + (ent.get("channels") or [])
        if isinstance(item, dict) and str(item.get("id") or "").strip()
    }
    if groups:
        _, q_err, _ = resolve_and_authorize_qgroup_target(
            groups,
            email,
            target_id=target_id,
            target_name=target_name,
            allow_discoverable_study=False,
        )
        if q_err == "QGROUP_PERMISSION_DENIED":
            return norm_result(
                False,
                item_id=target_id,
                error="QGROUP_PERMISSION_DENIED",
                extra={"hint": "Bạn chưa là thành viên của nhóm/hội thoại Q-Group này."},
            )
    if known_ids and target_id not in known_ids:
        return norm_result(
            False,
            item_id=target_id,
            error=f"QGROUP_TARGET_NOT_FOUND:{target_id}",
            extra={"hint": "Không tìm thấy nhóm hoặc người bạn Q-Group này trong danh sách của Thầy/Cô."},
        )

    headers = build_internal_headers(uid, email, role, ctx)
    synced_pref, patch_res = await asyncio.gather(
        _se().sync_auth_preferences(ctx, pref_patch, timeout=2.0),
        _se().http_patch_json(
            f"{document_service_url()}/qgroups/{quote(target_id, safe='')}",
            headers=headers,
            json_body=group_patch,
            timeout=2.0,
        ),
    )
    if not is_cross_db_fallback_allowed() and (synced_pref is None or patch_res is None):
        return norm_result(False, item_id=target_id, error="PREFERENCES_SYNC_FAILED")
    if patch_res is None and is_cross_db_fallback_allowed() and _se().has_backing_store(DOCS_DB) and target_id not in known_ids:
        return norm_result(
            False,
            item_id=target_id,
            error=f"QGROUP_TARGET_NOT_FOUND:{target_id}",
            extra={"hint": "Không tìm thấy nhóm hoặc người bạn Q-Group này trong danh sách của Thầy/Cô."},
        )

    params = {"action": pref_action, "groupId": target_id, "value": state_val, "targetName": target_name}
    delta_payload = {"id": target_id, "groupId": target_id, "targetName": target_name, delta_key: state_val}
    visual_steps = [
        {"kind": "navigate", "screen": "qgroup", "label": "Mở Hội nhóm Q-Group"},
        {
            "kind": "sync_spotlight",
            "testId": spotlight_tid,
            "label": action_label,
        },
    ]
    cmd_payload = {
        "commandId": "qgroup.setPreference",
        "command": "qgroup.setPreference",
        "params": params,
        "targetScreen": "qgroup",
        "spotlightTestId": spotlight_tid,
        "label": action_label,
        "targetId": target_id,
        "targetName": target_name,
        delta_key: state_val,
        "syncDomain": "qgroup",
        "deltaPayload": delta_payload,
        "visualSteps": visual_steps,
    }
    action = {
        "type": "virtual_hands",
        "data": {
            "targetScreen": "qgroup",
            "actionType": "v3_command",
            "targetName": target_name,
            "intentSummary": action_label,
            "commandId": "qgroup.setPreference",
            "params": params,
            "spotlightTestId": spotlight_tid,
            "payload": {
                "commandId": "qgroup.setPreference",
                "params": params,
                "targetScreen": "qgroup",
                "spotlightTestId": spotlight_tid,
                "targetId": target_id,
                "targetName": target_name,
                delta_key: state_val,
            },
            "v3Command": cmd_payload,
        },
    }
    return norm_result(True, item_id=target_id, action=action, extra={delta_key: state_val, "v3_command": cmd_payload})


async def exec_qgroup_membership(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    """Thực thi nhóm thao tác thành viên / kết bạn / quản trị nhóm Q-Group (`qgroup.membership`) chuẩn hóa."""
    if await _se()._check_qgroup_maintenance(ctx):
        return norm_result(False, error="MODULE_IN_MAINTENANCE:qgroup")

    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    if not email and uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    raw_op = str(args.get("operation") or args.get("action") or args.get("op") or "").strip().lower()
    op_alias = {
        "create_group": "create_qgroup",
        "create_channel": "create_qgroup",
        "join_group": "join_qgroup",
        "join_by_code": "join_qgroup",
        "disband": "disband_group",
        "delete_messages": "clear_messages",
    }
    op = op_alias.get(raw_op, raw_op)
    valid_ops = {
        "send_friend_request": ("send_friend_request", "Gửi lời mời kết bạn Q-Group"),
        "respond_friend_request": ("respond_friend_request", "Phản hồi lời mời kết bạn Q-Group"),
        "unfriend": ("unfriend", "Hủy kết bạn Q-Group"),
        "create_qgroup": ("create_qgroup", "Tạo nhóm Q-Group mới"),
        "join_qgroup": ("join_qgroup", "Tham gia kênh học thuật Q-Group"),
        "leave_group": ("leave_group", "Rời nhóm Q-Group"),
        "invite_member": ("invite_member", "Mời thành viên vào nhóm Q-Group"),
        "clear_messages": ("clear_messages", "Xóa toàn bộ tin nhắn cuộc trò chuyện Q-Group"),
        "disband_group": ("disband_group", "Giải tán nhóm Q-Group"),
    }
    if op not in valid_ops:
        return norm_result(False, error=f"UNSUPPORTED_MEMBERSHIP_OPERATION:{op}")

    vh_type, summary_prefix = valid_ops[op]
    target_id = str(args.get("targetId") or args.get("groupId") or "").strip()
    target_email = str(args.get("targetEmail") or "").strip().lower()
    target_name = str(args.get("targetName") or args.get("groupName") or target_id or target_email).strip()
    headers = build_internal_headers(uid, email, role, ctx)
    already_exec = False
    extra_delta: Dict[str, Any] = {}

    if op == "create_qgroup":
        gname = str(args.get("groupName") or args.get("name") or target_name or "").strip()
        if not gname:
            return norm_result(False, error="MISSING_GROUP_NAME")
        g_desc = str(args.get("description") or "").strip()
        g_type = str(args.get("type") or "group").strip().lower()
        new_gid = f"qg-{int(time.time() * 1000)}"
        req_body = {
            "id": new_gid,
            "name": gname,
            "description": g_desc,
            "department": str(args.get("department") or "").strip(),
            "ownerEmail": email,
            "members": [m for m in [email, target_email] if m],
            "isDirect": False,
            "isStudyChannel": g_type in ("study", "channel", "study_channel"),
            "type": g_type,
        }
        created_res = await _se().http_post_json(
            f"{document_service_url()}/qgroups",
            headers=headers,
            json_body=req_body,
            timeout=5.0,
        )
        created_group = (
            created_res.get("group")
            if isinstance(created_res, dict) and isinstance(created_res.get("group"), dict)
            else req_body
        )
        target_id = str(created_group.get("id") or new_gid)
        target_name = str(created_group.get("name") or gname)
        already_exec = bool(isinstance(created_res, dict) and created_res.get("status") == "success")
        extra_delta["group"] = created_group
        payload = {
            "groupName": target_name,
            "name": target_name,
            "description": g_desc,
            "group": created_group,
            "groupId": target_id,
            "targetId": target_id,
            "alreadyExecutedByBackend": already_exec,
        }
    elif op in ("join_qgroup", "leave_group", "unfriend", "clear_messages", "disband_group", "invite_member"):
        if not (target_id or target_name or target_email or args.get("code")):
            return norm_result(False, error="MISSING_QGROUP_TARGET")
        if target_id.lower().startswith("sgrp-"):
            return norm_result(
                False,
                item_id=target_id,
                error="USE_STUDY_GROUP_TOOL_FOR_SGRP",
                extra={"hint": "Đây là lớp học tập sinh viên, không phải nhóm chat Q-Group. Em sẽ xử lý ở phần lớp học tập; Thầy/Cô vui lòng xác nhận lại ạ."},
            )
        groups = await _se().fetch_social_list("/qgroups", QGROUPS_PATH, ctx)
        if groups and not args.get("code"):
            resolved_grp, q_err, resolved_id = resolve_and_authorize_qgroup_target(
                groups,
                email,
                target_id=target_id,
                target_name=target_name,
                target_email=target_email,
                allow_discoverable_study=(op == "join_qgroup"),
                exclude_study_channels=True,
            )
            if q_err == "USE_STUDY_GROUP_TOOL_FOR_SGRP":
                return norm_result(
                    False,
                    item_id=resolved_id or target_id,
                    error="USE_STUDY_GROUP_TOOL_FOR_SGRP",
                    extra={"hint": "Đây là lớp học tập sinh viên, không phải nhóm chat Q-Group. Em sẽ xử lý ở phần lớp học tập; Thầy/Cô vui lòng xác nhận lại ạ."},
                )
            if q_err in ("QGROUP_PERMISSION_DENIED", "QGROUP_TARGET_NOT_FOUND"):
                return norm_result(False, item_id=resolved_id or target_id, error=q_err)
            if resolved_id:
                target_id = resolved_id
            if target_id.lower().startswith("sgrp-") or is_study_channel_group(resolved_grp):
                return norm_result(
                    False,
                    item_id=target_id,
                    error="USE_STUDY_GROUP_TOOL_FOR_SGRP",
                    extra={"hint": "Đây là lớp học tập sinh viên, không phải nhóm chat Q-Group. Em sẽ xử lý ở phần lớp học tập; Thầy/Cô vui lòng xác nhận lại ạ."},
                )
            if isinstance(resolved_grp, dict) and not target_name:
                target_name = str(resolved_grp.get("name") or target_id)
            if op == "disband_group" and isinstance(resolved_grp, dict) and role != "admin":
                owner_em = str(resolved_grp.get("ownerEmail") or "").strip().lower()
                if owner_em and email and owner_em != email:
                    return norm_result(False, item_id=target_id, error="QGROUP_OWNER_REQUIRED")

        if op == "clear_messages" and target_id:
            del_res = await _se().http_delete_json(
                f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages",
                headers=headers,
                timeout=5.0,
            )
            already_exec = bool(isinstance(del_res, dict) and del_res.get("status") == "success")
        elif op == "disband_group" and target_id:
            del_res = await _se().http_delete_json(
                f"{document_service_url()}/qgroups/{quote(target_id, safe='')}",
                headers=headers,
                timeout=5.0,
            )
            already_exec = bool(isinstance(del_res, dict) and del_res.get("status") == "success")

        payload = {k: v for k, v in args.items() if v is not None}
        payload["targetId"] = target_id
        payload["groupId"] = target_id
        if already_exec:
            payload["alreadyExecutedByBackend"] = True
    else:
        if not (target_id or target_email or target_name or args.get("requestId")):
            return norm_result(False, error="MISSING_QGROUP_TARGET")
        payload = {k: v for k, v in args.items() if v is not None}

    delta_payload = {"operation": op, "action": op, "targetId": target_id, "targetName": target_name, **extra_delta}
    cmd_obj = {
        "command": "qgroup.membership",
        "params": {"operation": op, "action": op, **payload},
        "syncDomain": "qgroup",
        "deltaPayload": delta_payload,
    }
    action = {
        "type": "virtual_hands",
        "data": {
            "targetScreen": "qgroup",
            "actionType": vh_type,
            "targetName": target_name or "Q-Group",
            "intentSummary": f"{summary_prefix} ({target_name or target_id or email})",
            "payload": payload,
            "v3Command": cmd_obj,
        },
    }
    return norm_result(
        True,
        item_id=target_id or target_email,
        action=action,
        extra={"v3_command": cmd_obj, **({"group": extra_delta["group"]} if "group" in extra_delta else {})},
    )
