# -*- coding: utf-8 -*-
"""Q-Group chatManage executor and target resolution helpers."""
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


def _qgroup_v3_result(
    command_id: str,
    action_type: str,
    target_id: str,
    target_name: str,
    intent_summary: str,
    params: Dict[str, Any],
    delta_payload: Dict[str, Any],
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    cmd_obj = {
        "commandId": command_id,
        "command": command_id,
        "targetScreen": "qgroup",
        "syncDomain": "qgroup",
        "params": params,
        "deltaPayload": delta_payload,
    }
    act = {
        "type": "virtual_hands",
        "data": {
            "targetScreen": "qgroup",
            "actionType": action_type,
            "commandId": command_id,
            "targetName": target_name or "Q-Group",
            "intentSummary": intent_summary,
            "params": params,
            "payload": params,
            "v3Command": cmd_obj,
        },
    }
    return norm_result(True, item_id=target_id, action=act, extra={"v3_command": cmd_obj, **(extra or {})})


async def _resolve_qgroup_id(
    ctx: Dict[str, Any],
    email: str,
    args: Dict[str, Any],
    *,
    allow_discoverable_study: bool = False,
    exclude_study_channels: bool = False,
    allow_unfriended: bool = False,
) -> tuple[str, str, Optional[Dict[str, Any]], str]:
    target_id = str(args.get("targetId") or args.get("groupId") or "").strip()
    target_email = str(args.get("targetEmail") or "").strip().lower()
    target_name = str(args.get("targetName") or args.get("groupName") or target_id or target_email).strip()
    if exclude_study_channels and target_id.lower().startswith("sgrp-"):
        return target_id, target_name, None, "USE_STUDY_GROUP_TOOL_FOR_SGRP"
    groups = await _se().fetch_social_list("/qgroups", QGROUPS_PATH, ctx)
    if groups and (target_id or target_name or target_email):
        grp, q_err, res_id = resolve_and_authorize_qgroup_target(
            groups,
            email,
            target_id=target_id,
            target_name=target_name,
            target_email=target_email,
            allow_discoverable_study=allow_discoverable_study,
            exclude_study_channels=exclude_study_channels,
            allow_unfriended=allow_unfriended,
        )
        if q_err:
            return res_id or target_id, target_name, grp, q_err
        if res_id:
            target_id = res_id
        if exclude_study_channels and (target_id.lower().startswith("sgrp-") or is_study_channel_group(grp)):
            return target_id, target_name, grp, "USE_STUDY_GROUP_TOOL_FOR_SGRP"
        if isinstance(grp, dict) and (not target_name or target_name == target_id):
            target_name = str(grp.get("name") or target_name or target_id)
        return target_id, target_name, grp, ""
    return target_id, target_name, None, ""


def _check_social_res(res: Dict[str, Any], default_err: str) -> Optional[str]:
    """Kiểm tra HTTP status và cả HTTP 200 kèm `status in ('error', 'invite_only', 'already_friend')`."""
    if not res.get("ok"):
        return str(res.get("error") or default_err)
    rdata = res.get("data")
    if isinstance(rdata, dict):
        st = str(rdata.get("status") or "").strip().lower()
        if st == "invite_only":
            return "QGROUP_INVITE_ONLY"
        if st == "already_friend":
            return "ALREADY_FRIENDS"
        if st == "error":
            return str(rdata.get("message") or default_err)
    return None


async def exec_qgroup_chat_manage(args: Dict[str, Any], ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    """Quản lý hội thoại & tin nhắn Q-Group (`qgroup.chatManage`)."""
    if await _se()._check_qgroup_maintenance(ctx):
        return norm_result(False, error="MODULE_IN_MAINTENANCE:qgroup")
    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    if not email and uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    raw_op = str(args.get("action") or args.get("operation") or args.get("op") or "").strip().lower()
    if not raw_op:
        if args.get("pinned") is not None and args.get("muted") is None:
            raw_op = "pin"
        elif args.get("muted") is not None:
            raw_op = "mute"
    op = "clear_messages" if raw_op == "delete_messages" else raw_op
    valid_ops = (
        "mute", "pin", "clear_messages", "mark_read", "pin_message",
        "recall_message", "delete_message", "edit_message", "react_message", "hide_chat", "start_huddle",
    )
    if op not in valid_ops:
        return norm_result(False, error=f"UNSUPPORTED_CHAT_MANAGE_ACTION:{raw_op}")

    if op in ("mute", "pin"):
        eff_tid = str(args.get("targetId") or args.get("groupId") or "").strip()
        eff_tname = str(args.get("targetName") or args.get("groupName") or "").strip()
        if not eff_tid and (eff_tname or args.get("targetEmail")):
            eff_tid, eff_tname, _, q_err = await _se()._resolve_qgroup_id(
                ctx, email, args, allow_unfriended=(op != "start_huddle"),
            )
            if q_err:
                return norm_result(False, item_id=eff_tid, error=q_err)
        if not eff_tid:
            return norm_result(
                False,
                error="QGROUP_TARGET_NOT_FOUND",
                extra={"hint": "Không tìm thấy người bạn hoặc nhóm Q-Group tương ứng trong danh sách của Thầy/Cô."},
            )
        mute_args = {**args, "action": op, **({"targetId": eff_tid} if eff_tid else {}), **({"targetName": eff_tname} if eff_tname else {})}
        mute_res = await _se().exec_qgroup_set_mute(mute_args, ctx, user_message)
        if not mute_res.get("ok"):
            return mute_res
        old_cmd = mute_res.get("v3_command") or {}
        new_params = {**dict(old_cmd.get("params") or {}), "alreadyExecutedByBackend": True}
        new_cmd = {**old_cmd, "commandId": "qgroup.chatManage", "command": "qgroup.chatManage", "params": new_params}
        mute_res["v3_command"] = new_cmd
        if isinstance(mute_res.get("action"), dict) and isinstance(mute_res["action"].get("data"), dict):
            mute_res["action"]["data"]["commandId"] = "qgroup.chatManage"
            mute_res["action"]["data"]["v3Command"] = new_cmd
        return mute_res

    target_id, target_name, _, q_err = await _se()._resolve_qgroup_id(
        ctx, email, args, allow_unfriended=(op != "start_huddle"),
    )
    if not target_id and not q_err:
        return norm_result(False, error="MISSING_QGROUP_TARGET")
    if q_err:
        return norm_result(False, item_id=target_id, error=q_err)

    if op == "start_huddle":
        partner_email = str(args.get("targetEmail") or "").strip().lower()
        params = {
            "action": "start_huddle",
            "targetId": target_id,
            "groupId": target_id,
            "targetName": target_name,
            **({"targetEmail": partner_email} if partner_email else {}),
            "alreadyExecutedByBackend": False,
        }
        return _qgroup_v3_result(
            "qgroup.chatManage",
            "start_huddle",
            target_id,
            target_name,
            f"Mở phòng gọi Huddle với {target_name}",
            params,
            params,
        )

    headers = build_internal_headers(uid, email, role, ctx)
    if op == "hide_chat":
        hidden_val = parse_bool_arg(args.get("hidden"), default=True)
        hidden_bool = True if hidden_val is None else bool(hidden_val)
        synced_hide = await _se().sync_auth_preferences(ctx, {"qgroupHidden": {target_id: hidden_bool}}, timeout=2.0)
        if synced_hide is None and not is_cross_db_fallback_allowed():
            return norm_result(False, item_id=target_id, error="PREFERENCES_SYNC_FAILED")
        params = {"action": "hide_chat", "targetId": target_id, "groupId": target_id, "targetName": target_name, "hidden": hidden_bool, "alreadyExecutedByBackend": synced_hide is not None}
        return _qgroup_v3_result("qgroup.chatManage", "v3_command", target_id, target_name, f"{'Ẩn' if hidden_bool else 'Hiện'} cuộc trò chuyện ({target_name})", params, params)

    if op == "clear_messages":
        res = await _se().http_json_with_status("DELETE", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages", headers=headers, timeout=5.0)
        if err := _check_social_res(res, "CLEAR_MESSAGES_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        cleared = int((res.get("data") or {}).get("clearedCount") or 0) if isinstance(res.get("data"), dict) else 0
        params = {"action": "clear_messages", "targetId": target_id, "groupId": target_id, "targetName": target_name, "clearedCount": cleared, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.chatManage", "clear_messages", target_id, target_name, f"Xóa toàn bộ tin nhắn ({target_name})", params, params)

    if op == "mark_read":
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/read", headers=headers, json_body={"userEmail": email}, timeout=4.0)
        if err := _check_social_res(res, "MARK_READ_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "mark_read", "targetId": target_id, "groupId": target_id, "targetName": target_name, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.chatManage", "v3_command", target_id, target_name, f"Đánh dấu đã đọc ({target_name})", params, params)

    msg_id = str(args.get("messageId") or args.get("message_id") or "").strip()
    if not msg_id:
        return norm_result(False, item_id=target_id, error="MISSING_MESSAGE_ID")

    if op == "pin_message":
        want_pinned = parse_bool_arg(args.get("pinned"), default=None)
        pin_url = f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages/{quote(msg_id, safe='')}/pin"
        res = await _se().http_json_with_status("POST", pin_url, headers=headers, json_body={"pinned": want_pinned} if want_pinned is not None else {}, timeout=4.0)
        if err := _check_social_res(res, "PIN_MESSAGE_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        is_pinned = bool((res.get("data") or {}).get("isPinned")) if isinstance(res.get("data"), dict) else True
        if want_pinned is not None and is_pinned != bool(want_pinned):
            res2 = await _se().http_json_with_status("POST", pin_url, headers=headers, json_body={"pinned": want_pinned}, timeout=4.0)
            if not _check_social_res(res2, "PIN_MESSAGE_FAILED"):
                is_pinned = bool((res2.get("data") or {}).get("isPinned")) if isinstance(res2.get("data"), dict) else bool(want_pinned)
        params = {"action": "pin_message", "targetId": target_id, "groupId": target_id, "messageId": msg_id, "isPinned": is_pinned, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.chatManage", "v3_command", target_id, target_name, f"{'Ghim' if is_pinned else 'Bỏ ghim'} tin nhắn ({target_name})", params, params)

    if op == "recall_message":
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages/{quote(msg_id, safe='')}/recall", headers=headers, timeout=4.0)
        if err := _check_social_res(res, "RECALL_MESSAGE_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "recall_message", "targetId": target_id, "groupId": target_id, "messageId": msg_id, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.chatManage", "v3_command", target_id, target_name, f"Thu hồi tin nhắn ({target_name})", params, params)

    if op == "delete_message":
        res = await _se().http_json_with_status("DELETE", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages/{quote(msg_id, safe='')}", headers=headers, timeout=4.0)
        if err := _check_social_res(res, "DELETE_MESSAGE_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "delete_message", "targetId": target_id, "groupId": target_id, "messageId": msg_id, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.chatManage", "v3_command", target_id, target_name, f"Xóa tin nhắn ({target_name})", params, params)

    if op == "edit_message":
        new_txt = str(args.get("content") or args.get("text") or args.get("message") or "").strip()
        if not new_txt:
            return norm_result(False, item_id=target_id, error="MISSING_MESSAGE_CONTENT")
        res = await _se().http_json_with_status("PATCH", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages/{quote(msg_id, safe='')}", headers=headers, json_body={"text": new_txt}, timeout=4.0)
        if err := _check_social_res(res, "EDIT_MESSAGE_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "edit_message", "targetId": target_id, "groupId": target_id, "messageId": msg_id, "content": new_txt, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.chatManage", "v3_command", target_id, target_name, f"Sửa tin nhắn ({target_name})", params, params)

    # react_message
    emoji = str(args.get("emoji") or "").strip()
    if not emoji:
        return norm_result(False, item_id=target_id, error="MISSING_EMOJI")
    res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages/{quote(msg_id, safe='')}/reaction", headers=headers, json_body={"emoji": emoji, "userEmail": email}, timeout=4.0)
    if err := _check_social_res(res, "REACT_MESSAGE_FAILED"):
        return norm_result(False, item_id=target_id, error=err)
    params = {"action": "react_message", "targetId": target_id, "groupId": target_id, "messageId": msg_id, "emoji": emoji, "reactions": (res.get("data") or {}).get("reactions") if isinstance(res.get("data"), dict) else None, "alreadyExecutedByBackend": True}
    return _qgroup_v3_result("qgroup.chatManage", "v3_command", target_id, target_name, f"Thả cảm xúc {emoji} ({target_name})", params, params)
