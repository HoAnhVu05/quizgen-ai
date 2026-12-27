# -*- coding: utf-8 -*-
"""Q-Group contacts, messages, channels, and invitations search."""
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


async def _fetch_social_checked(remote_path: str, local_path: str, ctx: Dict[str, Any]) -> tuple[List[Dict[str, Any]], Optional[str]]:
    if _se().fetch_social_list is not _se()._orig_fetch_social_list:
        return await _se().fetch_social_list(remote_path, local_path, ctx), None
    return await fetch_social_list_with_status(remote_path, local_path, ctx)


async def _search_lecturers_for_exec(
    q: str,
    email: str,
    ent: Dict[str, List[Dict[str, Any]]],
    reqs: Dict[str, List[Dict[str, Any]]],
    limit: int,
    ctx: Dict[str, Any],
) -> List[Dict[str, Any]]:
    if _se().search_lecturers_sync is not _se()._orig_search_lecturers_sync:
        return await asyncio.to_thread(_se().search_lecturers_sync, q, email, ent, reqs, limit)
    return await search_lecturers_async(q, email, ent, reqs, limit, ctx)


async def _check_qgroup_maintenance(ctx: Dict[str, Any]) -> bool:
    if str(ctx.get("userRole") or ctx.get("role") or "").lower() == "admin":
        return False
    flags = await asyncio.to_thread(_se().get_system_feature_flags, ctx)
    return flags.get("qgroup_enabled") is False


async def exec_qgroup_find_contacts(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    uid = str(ctx.get("userId") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    if not email and uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    kind = str(args.get("kind") or "all").strip().lower()
    q = extract_search_query(args)
    if kind == "messages":
        t_gid_in = str(args.get("targetId") or args.get("groupId") or "").strip()
        t_name_in = str(args.get("targetName") or args.get("groupName") or q or "").strip()
        t_email_in = str(args.get("targetEmail") or "").strip().lower()
        msg_lim, msg_ok = parse_bounded_int(args.get("limit"), 5, min_val=1, max_val=20)
        if not msg_ok or msg_lim is None:
            return norm_result(False, error="INVALID_LIMIT", extra={"hint": "Tham số limit phải là số nguyên từ 1 đến 20."})
        role_m = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
        headers_m = build_internal_headers(uid, email, role_m, ctx)
        res_m = await _se().http_json_with_status(
            "GET",
            f"{document_service_url()}/qgroups",
            headers=headers_m,
            params={"include_messages": "true"},
            timeout=4.0,
        )
        if not res_m.get("ok"):
            return norm_result(False, error=str(res_m.get("error") or "SERVICE_UNAVAILABLE"))
        raw_m = res_m.get("data")
        all_groups = raw_m.get("groups") if isinstance(raw_m, dict) else (raw_m if isinstance(raw_m, list) else [])
        if not isinstance(all_groups, list):
            all_groups = []
        if not t_gid_in and not t_name_in and not t_email_in:
            clean_me = (email or "").strip().lower()
            member_groups: List[Dict[str, Any]] = []
            for g in all_groups:
                if not isinstance(g, dict):
                    continue
                owner = str(g.get("ownerEmail") or "").strip().lower()
                partner = str(g.get("directPartnerEmail") or "").strip().lower()
                members = [str(m).strip().lower() for m in (g.get("members") or []) if m]
                if not clean_me or clean_me in members or owner == clean_me or partner == clean_me:
                    member_groups.append(g)

            def _msg_sort_ts(msg: Dict[str, Any]) -> float:
                raw_ms = msg.get("createdAtMs") or msg.get("timestampMs")
                if isinstance(raw_ms, (int, float)):
                    return float(raw_ms)
                raw_ts = str(msg.get("timestamp") or msg.get("createdAt") or "").strip()
                if raw_ts.isdigit():
                    return float(raw_ts)
                if raw_ts:
                    try:
                        from datetime import datetime as _dt
                        iso = raw_ts.replace("Z", "+00:00")
                        return _dt.fromisoformat(iso).timestamp() * 1000.0
                    except ValueError:
                        return 0.0
                return 0.0

            candidates: List[tuple[int, float, int, Dict[str, Any]]] = []
            unread_groups_count = 0
            seq_idx = 0
            for g in member_groups:
                raw_unread = g.get("unreadCount") if g.get("unreadCount") is not None else g.get("unread_count")
                try:
                    unread_cnt = max(0, int(raw_unread or 0))
                except (TypeError, ValueError):
                    unread_cnt = 0
                if unread_cnt > 0:
                    unread_groups_count += 1
                g_msgs = g.get("messages") if isinstance(g.get("messages"), list) else []
                if not g_msgs:
                    continue
                gid_i = str(g.get("id") or "")
                gname_i = str(g.get("name") or g.get("directPartnerName") or "")
                is_dir_i = bool(g.get("isDirect") or g.get("type") == "direct")
                take_per_group = g_msgs[-min(msg_lim, 3):]
                for m in take_per_group:
                    if not isinstance(m, dict):
                        continue
                    item_m = {
                        "groupId": gid_i,
                        "groupName": gname_i,
                        "isDirect": is_dir_i,
                        "unreadCount": unread_cnt,
                        "id": str(m.get("id") or ""),
                        "senderName": str(m.get("senderName") or m.get("sender_name") or ""),
                        "senderEmail": str(m.get("senderEmail") or m.get("sender_email") or ""),
                        "text": str(m.get("text") or m.get("content") or "")[:400],
                        "timestamp": str(m.get("timestamp") or m.get("createdAt") or ""),
                        **({"attachment": m["attachment"]} if m.get("attachment") else {}),
                    }
                    candidates.append((1 if unread_cnt > 0 else 0, _msg_sort_ts(m), seq_idx, item_m))
                    seq_idx += 1

            candidates.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
            aggregated_msgs = [c[3] for c in candidates[:msg_lim]]
            return norm_result(
                True,
                items=aggregated_msgs,
                extra={
                    "mode": "recent_across_groups",
                    "count": len(aggregated_msgs),
                    "unreadGroupsCount": unread_groups_count,
                    "groupsChecked": len(member_groups),
                    "messages": aggregated_msgs,
                },
            )
        grp, q_err, res_id = resolve_and_authorize_qgroup_target(
            all_groups,
            email,
            target_id=t_gid_in,
            target_name=t_name_in,
            target_email=t_email_in,
            allow_unfriended=True,
        )
        if q_err:
            return norm_result(False, item_id=res_id or t_gid_in, error=q_err)
        if not isinstance(grp, dict):
            return norm_result(False, item_id=t_gid_in, error="QGROUP_TARGET_NOT_FOUND")
        raw_msgs = grp.get("messages") if isinstance(grp.get("messages"), list) else []
        recent_msgs = [
            {
                "id": str(m.get("id") or ""),
                "senderName": str(m.get("senderName") or m.get("sender_name") or ""),
                "senderEmail": str(m.get("senderEmail") or m.get("sender_email") or ""),
                "text": str(m.get("text") or m.get("content") or "")[:400],
                "timestamp": str(m.get("timestamp") or m.get("createdAt") or ""),
                **({"attachment": m["attachment"]} if m.get("attachment") else {}),
            }
            for m in raw_msgs[-msg_lim:]
            if isinstance(m, dict)
        ]
        gid_out = str(grp.get("id") or res_id or t_gid_in)
        return norm_result(
            True,
            item_id=gid_out,
            items=recent_msgs,
            extra={
                "groupId": gid_out,
                "groupName": str(grp.get("name") or ""),
                "count": len(recent_msgs),
                "totalMessages": len(raw_msgs),
                "messages": recent_msgs,
            },
        )
    if kind == "preview":
        code_or_id = str(args.get("code_or_id") or args.get("codeOrId") or args.get("groupId") or q or "").strip()
        if not code_or_id:
            return norm_result(False, error="MISSING_GROUP_CODE")
        role_f = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
        headers_q = build_internal_headers(uid, email, role_f, ctx)
        res = await _se().http_json_with_status("GET", f"{document_service_url()}/documents/qgroups/preview/{quote(code_or_id, safe='')}", headers=headers_q, timeout=3.0)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return norm_result(False, item_id=code_or_id, error=str(res.get("error") or "QGROUP_PREVIEW_NOT_FOUND"))
        grp = res["data"].get("group") if isinstance(res["data"].get("group"), dict) else res["data"]
        return norm_result(True, item_id=str(grp.get("id") or code_or_id), items=[grp], extra={"group": grp, **res["data"]})
    limit, lim_ok = parse_bounded_int(args.get("limit"), 15, min_val=1, max_val=30)
    if not lim_ok or limit is None:
        return norm_result(False, error="INVALID_LIMIT", extra={"hint": "Tham số limit phải là số nguyên từ 1 đến 30."})

    if kind == "requests":
        (fr_raw, fr_err), (inv_raw, inv_err) = await asyncio.gather(
            _fetch_social_checked("/friend-requests", FRIEND_REQUESTS_PATH, ctx),
            _fetch_social_checked("/qgroups/invitations", QGROUP_INVITATIONS_PATH, ctx),
        )
        if not is_cross_db_fallback_allowed() and fr_err and inv_err:
            return norm_result(False, error=fr_err or inv_err or "SERVICE_UNAVAILABLE")
        reqs = parse_requests(fr_raw, inv_raw, email)
        items = (
            reqs["incomingFriendRequests"]
            + reqs["incomingGroupInvitations"]
            + reqs["outgoingFriendRequests"]
            + reqs["outgoingGroupInvitations"]
        )
        return norm_result(
            True,
            items=items,
            extra={
                **reqs,
                "incomingRequests": reqs["incomingFriendRequests"],
                "sentFriendRequests": reqs["outgoingFriendRequests"],
                "groupInvitations": reqs["incomingGroupInvitations"],
            },
        )

    (groups, groups_err), (fr_raw, _fr_err), (inv_raw, _inv_err) = await asyncio.gather(
        _fetch_social_checked("/qgroups", QGROUPS_PATH, ctx),
        _fetch_social_checked("/friend-requests", FRIEND_REQUESTS_PATH, ctx),
        _fetch_social_checked("/qgroups/invitations", QGROUP_INVITATIONS_PATH, ctx),
    )
    if not is_cross_db_fallback_allowed() and groups_err and kind != "lecturers":
        return norm_result(False, error=groups_err or "SERVICE_UNAVAILABLE")
    ent = extract_qgroup_entities(groups, email)
    reqs = parse_requests(fr_raw, inv_raw, email)

    if kind == "lecturers":
        if not q:
            return norm_result(False, error="MISSING_QUERY")
        if not is_strict_valid_email(q):
            return norm_result(
                False,
                error="EXACT_EMAIL_REQUIRED",
                extra={"hint": "Để bảo vệ quyền riêng tư, Thầy/Cô vui lòng nhập chính xác địa chỉ email đầy đủ để tìm người chưa kết bạn ạ."},
            )
        lecturers = await _se()._search_lecturers_for_exec(q, email, ent, reqs, limit, ctx)
        first_id = str(lecturers[0]["id"]) if lecturers else ""
        return norm_result(
            True,
            item_id=first_id,
            items=lecturers,
            extra={
                "count": len(lecturers),
                "lecturers": lecturers,
                "sentFriendRequests": reqs["outgoingFriendRequests"],
            },
        )

    friends = filter_friends(ent["friends"], q)[:limit] if q else ent["friends"][:limit]
    former_friends = filter_friends(ent.get("formerFriends") or [], q)[:limit] if q else (ent.get("formerFriends") or [])[:limit]
    channels = filter_channels(ent["channels"], q)[:limit] if q else ent["channels"][:limit]
    if kind == "friends":
        merged = [{"kind": "friend", **f} for f in friends] + [{"kind": "former_friend", **ff} for ff in former_friends]
    elif kind == "channels":
        merged = [{"kind": "channel", **c} for c in channels]
    else:
        merged = (
            [{"kind": "friend", **f} for f in friends]
            + [{"kind": "channel", **c} for c in channels]
            + [{"kind": "former_friend", **ff} for ff in former_friends]
        )

    # Chính sách riêng tư 3 trạng thái: TUYỆT ĐỐI KHÔNG tự móc người lạ từ danh bạ trong all/friends
    lecturers: List[Dict[str, Any]] = []
    extra_hint = ""
    if kind in ("all", "friends"):
        if not friends and (kind == "friends" or not channels) and former_friends:
            extra_hint = (
                "Người này từng có hộp thoại nhưng đã hủy kết bạn: vẫn có thể mở hộp thoại và nhắn tin bình thường, "
                "nhưng CHỈ GỌI HUDDLE ĐƯỢC KHI ĐÃ KẾT BẠN. Nếu người dùng yêu cầu gọi điện hoặc Huddle, "
                "KHÔNG được bấm nút gọi; hãy giải thích rõ lý do và đề xuất gửi lời mời kết bạn lại (chờ đối phương đồng ý mới gọi được)."
            )
        elif q and not friends and not former_friends and (kind == "friends" or not channels):
            if is_strict_valid_email(q):
                extra_hint = (
                    "Không tìm thấy địa chỉ email này trong danh sách bạn bè hoặc hộp thoại cũ. "
                    "Có thể tra cứu chính xác theo email để gửi lời mời kết bạn ạ."
                )
            else:
                extra_hint = (
                    "Không tìm thấy người này trong danh sách bạn bè Q-Group. "
                    "Để tìm người chưa kết bạn, Thầy/Cô cần nhập chính xác địa chỉ email đầy đủ ạ."
                )

    first_id = str(merged[0].get("id") or "") if merged else ""
    extra: Dict[str, Any] = {
        "friends": friends,
        "formerFriends": former_friends,
        "channels": channels,
        "friendsCount": len(friends),
        "formerFriendsCount": len(former_friends),
        "channelsCount": len(channels),
        "lecturers": lecturers,
        "lecturersCount": len(lecturers),
        "incomingFriendRequests": reqs["incomingFriendRequests"],
        "outgoingFriendRequests": reqs["outgoingFriendRequests"],
        "sentFriendRequests": reqs["outgoingFriendRequests"],
        "incomingGroupInvitations": reqs["incomingGroupInvitations"],
        "outgoingGroupInvitations": reqs["outgoingGroupInvitations"],
    }
    if extra_hint:
        extra["hint"] = extra_hint
    if q and len(friends) >= 2 and isinstance(ctx.get("_recentQGroupFriend"), dict):
        rec = ctx["_recentQGroupFriend"]
        if any(f.get("id") == rec.get("id") for f in friends):
            extra["recentMatch"] = rec
    return norm_result(True, item_id=first_id, items=merged, extra=extra)
