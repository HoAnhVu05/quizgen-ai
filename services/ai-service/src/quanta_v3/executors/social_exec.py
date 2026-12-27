# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Q-Group & Forum Executor (`executors/social_exec.py`):
- Dùng `DOCUMENT_SERVICE_URL` HTTP async (`/qgroups`, `/friend-requests`, `/qgroups/invitations`, `/forum/posts`)
  kèm fallback `shared/db_compat.py` (`read_social_store`) và `AUTH_DB`.
- Bao gồm: `qgroup.findContacts`, `qgroup.sendMessage`, `qgroup.setMute` (tường minh `muted: bool`),
  `forum.listPosts`, `forum.managePost`.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import quote

try:
    from ..dev_db_fallback import fallback_get_documents_by_ids, is_cross_db_fallback_allowed
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import fallback_get_documents_by_ids, is_cross_db_fallback_allowed

from .common import (
    DOCS_DB,
    FORUM_POSTS_PATH,
    FRIEND_REQUESTS_PATH,
    QGROUPS_PATH,
    QGROUP_INVITATIONS_PATH,
    build_internal_headers,
    db_query,
    document_service_url,
    extract_search_query,
    get_system_feature_flags,
    has_backing_store,
    http_delete_json,
    http_get_json,
    http_json_with_status,
    http_patch_json,
    http_post_json,
    match_text_score,
    norm_result,
    parse_bool_arg,
    parse_bounded_int,
    payment_service_url,
    resolve_verified_user_profile,
    strip_accents,
    sync_auth_preferences,
    tokenize,
)
from .exam_helpers import (
    load_saved_exam_questions_async,
    load_saved_exam_questions_sync,
    normalize_questions_for_export,
)
from .social_helpers import (
    build_forum_meta_content,
    extract_qgroup_entities,
    fetch_social_list,
    fetch_social_list_with_status,
    filter_channels,
    filter_friends,
    is_strict_valid_email,
    is_study_channel_group,
    parse_forum_meta_content,
    parse_requests,
    resolve_and_authorize_qgroup_target,
    search_lecturers_async,
    search_lecturers_sync as _orig_search_lecturers_sync,
)

search_lecturers_sync = _orig_search_lecturers_sync
_orig_fetch_social_list = fetch_social_list


async def _fetch_social_checked(remote_path: str, local_path: str, ctx: Dict[str, Any]) -> tuple[List[Dict[str, Any]], Optional[str]]:
    if fetch_social_list is not _orig_fetch_social_list:
        return await fetch_social_list(remote_path, local_path, ctx), None
    return await fetch_social_list_with_status(remote_path, local_path, ctx)


async def _search_lecturers_for_exec(
    q: str,
    email: str,
    ent: Dict[str, List[Dict[str, Any]]],
    reqs: Dict[str, List[Dict[str, Any]]],
    limit: int,
    ctx: Dict[str, Any],
) -> List[Dict[str, Any]]:
    if search_lecturers_sync is not _orig_search_lecturers_sync:
        return await asyncio.to_thread(search_lecturers_sync, q, email, ent, reqs, limit)
    return await search_lecturers_async(q, email, ent, reqs, limit, ctx)


async def _check_qgroup_maintenance(ctx: Dict[str, Any]) -> bool:
    if str(ctx.get("userRole") or ctx.get("role") or "").lower() == "admin":
        return False
    flags = await asyncio.to_thread(get_system_feature_flags, ctx)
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
        res_m = await http_json_with_status(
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
        res = await http_json_with_status("GET", f"{document_service_url()}/documents/qgroups/preview/{quote(code_or_id, safe='')}", headers=headers_q, timeout=3.0)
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
        lecturers = await _search_lecturers_for_exec(q, email, ent, reqs, limit, ctx)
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


def _normalize_fe_message_attachment(att: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(att, dict):
        return None
    url = str(att.get("fileUrl") or att.get("url") or att.get("data") or "").strip()
    name = str(att.get("name") or att.get("fileName") or "attachment").strip()
    mime = str(att.get("fileType") or att.get("mimeType") or "").strip().lower()
    raw_kind = str(att.get("type") or "").strip().lower()
    if raw_kind == "textbook" or att.get("documentId"):
        att_type = "textbook"
    elif raw_kind == "image" or mime.startswith("image/") or re.search(r"\.(?:png|jpe?g|webp|gif)$", name, re.IGNORECASE):
        att_type = "image"
    else:
        att_type = "file"
    if not (url or name or att.get("documentId")):
        return None
    out: Dict[str, Any] = {
        "id": str(att.get("id") or f"att-{int(time.time() * 1000)}"),
        "type": att_type,
        "name": name,
        "size": int(att.get("size") or 0) if str(att.get("size") or "").isdigit() else (att.get("size") or 0),
        "fileType": mime or ("image/png" if att_type == "image" else "application/octet-stream"),
    }
    if url:
        out["fileUrl"] = url
    if att.get("documentId"):
        out["documentId"] = str(att["documentId"])
    return out


def _finalize_attachments_list(raw_list: List[Any]) -> List[Dict[str, Any]]:
    normalized: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    for item in raw_list[:5]:
        norm = _normalize_fe_message_attachment(item)
        if not norm:
            continue
        key = str(norm.get("fileUrl") or norm.get("documentId") or norm.get("id") or "")
        if key and key in seen_ids:
            continue
        if key:
            seen_ids.add(key)
        normalized.append(norm)
    return normalized


def _resolve_chat_or_doc_attachments(args: Dict[str, Any], ctx: Dict[str, Any]) -> List[Dict[str, Any]]:
    raw_list: List[Any] = []
    if isinstance(args.get("attachments"), list):
        raw_list.extend(args["attachments"])
    if isinstance(args.get("attachment"), dict):
        raw_list.append(args["attachment"])
    if not raw_list:
        doc_id = str(args.get("documentId") or "").strip()
        doc_name = str(args.get("documentName") or "").strip()
        if doc_id:
            if not doc_name and is_cross_db_fallback_allowed() and has_backing_store(DOCS_DB):
                rows = fallback_get_documents_by_ids([doc_id], columns="id, name", db_query_fn=db_query, has_store_fn=has_backing_store)
                if rows:
                    doc_name = str(rows[0].get("name") or "")
            raw_list.append({
                "id": doc_id,
                "type": "textbook",
                "name": doc_name or f"Giáo trình {doc_id}",
                "documentId": doc_id,
                "fileType": "application/pdf",
            })
        elif isinstance(ctx.get("_chatAttachments"), list) and ctx["_chatAttachments"]:
            raw_list.extend(ctx["_chatAttachments"])
        elif isinstance(ctx.get("chatAttachments"), list) and ctx["chatAttachments"]:
            raw_list.extend(ctx["chatAttachments"])
    return _finalize_attachments_list(raw_list)


async def _resolve_chat_or_doc_attachments_async(
    args: Dict[str, Any],
    ctx: Dict[str, Any],
    user_message: str = "",
) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    from .media_grounding import validate_and_ground_attachment_list

    raw_list: List[Any] = []
    if isinstance(args.get("attachments"), list):
        raw_list.extend(args["attachments"])
    if isinstance(args.get("attachment"), dict):
        raw_list.append(args["attachment"])
    if raw_list:
        raw_list, att_err = validate_and_ground_attachment_list(raw_list, ctx, user_message)
        if att_err:
            return [], att_err
        enriched_raw: List[Any] = []
        for _item in raw_list:
            if isinstance(_item, dict) and _item.get("documentId"):
                _did = str(_item["documentId"]).strip()
                _dname = str(_item.get("name") or _item.get("fileName") or "").strip()
                _ver = _item.get("versionNumber") or _item.get("version_number")
                _lin = str(_item.get("lineageId") or _item.get("lineage_id") or "").strip()
                if not _dname or _ver is None or not _lin:
                    _uid = str(ctx.get("userId") or "").strip()
                    _em = str(ctx.get("userEmail") or "").strip().lower()
                    _rl = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
                    _hdr = build_internal_headers(_uid, _em, _rl, ctx)
                    _meta = await http_get_json(f"{document_service_url()}/documents/{quote(_did, safe='')}", headers=_hdr, timeout=2.0)
                    if isinstance(_meta, dict):
                        _dname = _dname or str(_meta.get("name") or "")
                        if _ver is None and (_meta.get("versionNumber") or _meta.get("version_number")):
                            _ver = int(_meta.get("versionNumber") or _meta.get("version_number") or 1)
                        _lin = _lin or str(_meta.get("lineageId") or _meta.get("lineage_id") or "")
                _url = str(_item.get("fileUrl") or _item.get("url") or _item.get("attachmentUrl") or "").strip()
                if not _url:
                    _url = f"/api/v1/documents/documents/{quote(_did, safe='')}/download"
                _upd = {
                    **_item,
                    "documentId": _did,
                    "type": _item.get("type") or "textbook",
                    "name": _dname or f"Giáo trình {_did}",
                    "fileUrl": _url,
                    **({"versionNumber": int(_ver)} if _ver is not None else {}),
                    **({"lineageId": _lin} if _lin else {}),
                }
                enriched_raw.append(_upd)
            else:
                enriched_raw.append(_item)
        raw_list = enriched_raw
    if not raw_list:
        doc_id = str(args.get("documentId") or "").strip()
        doc_name = str(args.get("documentName") or "").strip()
        if doc_id:
            ver_num: Optional[int] = None
            lineage_id = ""
            is_shared_flag: Optional[bool] = None
            if not doc_name or args.get("versionNumber") is None:
                uid = str(ctx.get("userId") or "").strip()
                email = str(ctx.get("userEmail") or "").strip().lower()
                role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
                headers = build_internal_headers(uid, email, role, ctx)
                meta = await http_get_json(f"{document_service_url()}/documents/{quote(doc_id, safe='')}", headers=headers, timeout=2.0)
                if isinstance(meta, dict):
                    if not doc_name and meta.get("name"):
                        doc_name = str(meta["name"])
                    if meta.get("versionNumber") or meta.get("version_number"):
                        ver_num = int(meta.get("versionNumber") or meta.get("version_number") or 1)
                    lineage_id = str(meta.get("lineageId") or meta.get("lineage_id") or "")
                    if "isShared" in meta or "is_shared" in meta:
                        is_shared_flag = bool(meta.get("isShared") if "isShared" in meta else meta.get("is_shared"))
                elif is_cross_db_fallback_allowed() and has_backing_store(DOCS_DB):
                    rows = await asyncio.to_thread(
                        fallback_get_documents_by_ids, [doc_id], "id, name, version_number, lineage_id, is_shared", db_query, has_backing_store
                    )
                    if rows:
                        doc_name = doc_name or str(rows[0].get("name") or "")
                        ver_num = int(rows[0].get("version_number") or 1)
                        lineage_id = str(rows[0].get("lineage_id") or "")
                        is_shared_flag = bool(rows[0].get("is_shared"))
            tb_att: Dict[str, Any] = {
                "id": doc_id,
                "type": "textbook",
                "name": doc_name or f"Giáo trình {doc_id}",
                "documentId": doc_id,
                "fileType": "application/pdf",
                "fileUrl": f"/api/v1/documents/documents/{quote(doc_id, safe='')}/download",
            }
            if ver_num is not None:
                tb_att["versionNumber"] = ver_num
            if lineage_id:
                tb_att["lineageId"] = lineage_id
            if is_shared_flag is not None:
                tb_att["isShared"] = is_shared_flag
            raw_list.append(tb_att)
        elif isinstance(ctx.get("_chatAttachments"), list) and ctx["_chatAttachments"]:
            raw_list.extend(ctx["_chatAttachments"])
        elif isinstance(ctx.get("chatAttachments"), list) and ctx["chatAttachments"]:
            raw_list.extend(ctx["chatAttachments"])
    return _finalize_attachments_list(raw_list), None


def _ground_top_level_media_fields(
    target: Dict[str, Any],
    ctx: Dict[str, Any],
    user_message: str,
) -> Optional[str]:
    from .media_grounding import validate_or_ground_media_url

    for key, prefer_img in (("imageUrl", True), ("attachmentUrl", False), ("attachmentDownloadUrl", False)):
        if target.get(key):
            g_url, g_err = validate_or_ground_media_url(target.get(key), ctx, user_message, prefer_image=prefer_img)
            if g_err:
                return g_err
            if g_url:
                target[key] = g_url
            else:
                target.pop(key, None)
    return None


async def exec_qgroup_send_message(args: Dict[str, Any], ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    if await _check_qgroup_maintenance(ctx):
        return norm_result(False, error="MODULE_IN_MAINTENANCE:qgroup")

    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    prof = await asyncio.to_thread(resolve_verified_user_profile, uid, email, ctx)
    v_uid = str(prof.get("id") or uid or email or "").strip()
    v_email = str(prof.get("email") or email or "").strip().lower()
    v_name = str(ctx.get("userName") or prof.get("name") or (v_email.split("@")[0] if v_email else "Giảng viên")).strip()
    v_title = str(prof.get("academic_title") or ctx.get("academicTitle") or "ThS.").strip()
    headers = build_internal_headers(v_uid, v_email, role, ctx)
    scope = str(args.get("scope") or "single").strip().lower()
    msg_text = str(args.get("message") or args.get("content") or args.get("text") or "").strip()

    raw_media_probe: Dict[str, Any] = {k: v for k, v in args.items() if v is not None}
    top_err = _ground_top_level_media_fields(raw_media_probe, ctx, user_message)
    if top_err:
        return norm_result(False, error=top_err)
    has_explicit_att_arg = isinstance(args.get("attachments"), list) or isinstance(args.get("attachment"), dict)
    pre_resolved_atts: Optional[List[Dict[str, Any]]] = None
    if has_explicit_att_arg:
        pre_resolved_atts, pre_att_err = await _resolve_chat_or_doc_attachments_async(args, ctx, user_message)
        if pre_att_err:
            return norm_result(False, error=pre_att_err)

    has_explicit_target = bool(
        str(args.get("targetId") or args.get("groupId") or args.get("targetName") or args.get("targetEmail") or "").strip()
    )
    if scope in ("all", "all_friends", "all_groups") and has_explicit_target:
        scope = "single"

    if scope in ("all", "all_friends", "all_groups"):
        if not msg_text:
            return norm_result(False, error="MISSING_MESSAGE_CONTENT")
        groups = await fetch_social_list("/qgroups", QGROUPS_PATH, ctx)
        ent = extract_qgroup_entities(groups, v_email)
        targets: List[Dict[str, str]] = []
        seen = set()
        if scope in ("all", "all_friends"):
            for f in ent["friends"]:
                fid = str(f.get("id") or "")
                if fid and fid not in seen:
                    seen.add(fid)
                    targets.append({"id": fid, "email": str(f.get("email") or ""), "name": str(f.get("name") or fid)})
        if scope in ("all", "all_groups"):
            for ch in ent["channels"]:
                cid = str(ch.get("id") or "")
                if cid and cid not in seen:
                    seen.add(cid)
                    targets.append({"id": cid, "email": "", "name": str(ch.get("name") or cid)})
        if not targets:
            return norm_result(False, error="NO_QGROUP_RECIPIENTS")

        sent_ids: List[str] = []
        service_offline = False
        last_http_err = ""
        ts_now = time.strftime("%H:%M")
        base_ms = int(time.time() * 1000)
        for idx_t, t in enumerate(targets):
            msg_obj = {
                "id": f"qgmsg-{base_ms}-{idx_t}",
                "senderEmail": v_email,
                "senderName": v_name,
                "senderTitle": v_title,
                "avatarColor": "bg-teal-600",
                "text": msg_text,
                "timestamp": ts_now,
            }
            res_bc = await http_json_with_status(
                "POST",
                f"{document_service_url()}/qgroups/{quote(t['id'], safe='')}/messages",
                headers=headers,
                json_body=msg_obj,
                timeout=4.0,
            )
            bc_err = str(res_bc.get("error") or "")
            if bc_err.startswith("SERVICE_UNAVAILABLE"):
                service_offline = True
                last_http_err = bc_err
                break
            if res_bc.get("ok"):
                sent_ids.append(t["id"])
            else:
                last_http_err = bc_err or f"HTTP_{int(res_bc.get('status_code') or 500)}"

        if sent_ids and not service_offline and not last_http_err:
            bc_vsteps = [
                {"kind": "navigate", "screen": "qgroup", "label": "Mở Q-Group"},
                {"kind": "sync_spotlight", "testId": "qgroup-composer-send-btn", "label": f"Đã gửi tới {len(sent_ids)} phòng"},
            ]
            bc_params = {
                "scope": scope,
                "message": msg_text,
                "recipientCount": len(sent_ids),
                "sentTargets": sent_ids,
                "alreadyExecutedByBackend": True,
                "visualSteps": bc_vsteps,
            }
            bc_cmd = {
                "command": "qgroup.sendMessage",
                "targetScreen": "qgroup",
                "params": bc_params,
                "syncDomain": "qgroup",
                "deltaPayload": bc_params,
                "visualSteps": bc_vsteps,
            }
            return norm_result(
                True,
                action={
                    "type": "virtual_hands",
                    "data": {
                        "targetScreen": "qgroup",
                        "actionType": "v3_command",
                        "commandId": "qgroup.sendMessage",
                        "targetName": "Q-Group",
                        "intentSummary": f"Phát sóng tin nhắn Q-Group tới {len(sent_ids)} phòng",
                        "params": bc_params,
                        "payload": bc_params,
                        "v3Command": bc_cmd,
                    },
                },
                extra={"recipientCount": len(sent_ids), "v3_command": bc_cmd},
            )

        if not (service_offline and is_cross_db_fallback_allowed() and not sent_ids):
            return norm_result(
                False,
                error=last_http_err or "SERVICE_UNAVAILABLE",
                extra={"sentTargets": sent_ids, "recipientCount": len(sent_ids)},
            )

        batch_actions = [
            {
                "type": "virtual_hands",
                "data": {
                    "targetScreen": "qgroup",
                    "actionType": "send_qgroup_message",
                    "targetName": t["name"],
                    "intentSummary": f"Nhắn tin Q-Group tới {t['name']}",
                    "payload": {"targetId": t["id"], "targetEmail": t["email"], "targetName": t["name"], "message": msg_text},
                },
            }
            for t in targets
        ]
        return norm_result(
            True,
            actions=batch_actions,
            extra={
                "recipientCount": len(batch_actions),
                "v3_command": {
                    "command": "qgroup.sendMessage",
                    "params": {"scope": scope, "message": msg_text, "recipientCount": len(batch_actions)},
                    "syncDomain": "qgroup",
                    "deltaPayload": {"scope": scope, "message": msg_text, "recipientCount": len(batch_actions)},
                },
            },
        )

    target_id = str(args.get("targetId") or args.get("groupId") or "").strip()
    target_name = str(args.get("targetName") or target_id).strip()
    target_email = str(args.get("targetEmail") or "").strip()
    if not (target_id or target_email or target_name):
        return norm_result(False, error="MISSING_QGROUP_TARGET")

    groups_chk = await fetch_social_list("/qgroups", QGROUPS_PATH, ctx)
    if groups_chk:
        matched_grp, q_err, resolved_id = resolve_and_authorize_qgroup_target(
            groups_chk,
            v_email,
            target_id=target_id,
            target_name=target_name,
            target_email=target_email,
            allow_discoverable_study=False,
            allow_unfriended=True,
        )
        if q_err == "QGROUP_PERMISSION_DENIED":
            return norm_result(
                False,
                item_id=resolved_id or target_id,
                error="QGROUP_PERMISSION_DENIED",
                extra={"hint": "Bạn chưa là thành viên của nhóm/hội thoại Q-Group này nên không thể gửi tin nhắn hoặc đề thi vào đó."},
            )
        ent_chk = extract_qgroup_entities(groups_chk, v_email)
        has_user_entities = bool(ent_chk.get("friends") or ent_chk.get("formerFriends") or ent_chk.get("channels"))
        if q_err == "QGROUP_TARGET_NOT_FOUND" and has_user_entities and target_id:
            return norm_result(
                False,
                item_id=target_id,
                error=f"QGROUP_TARGET_NOT_FOUND:{target_id}",
                extra={"hint": "Không tìm thấy người nhận hoặc nhóm Q-Group tương ứng trong danh sách của Thầy/Cô."},
            )
        if resolved_id and not target_id:
            target_id = resolved_id
        if isinstance(matched_grp, dict) and (not target_name or target_name == target_id):
            target_name = str(matched_grp.get("name") or matched_grp.get("directPartnerName") or target_name or target_id)

    ex_id = str(args.get("examId") or "").strip()
    ex_title = str(args.get("examTitle") or "").strip()
    is_exam = bool(ex_id or ex_title)
    if pre_resolved_atts is not None:
        resolved_atts = pre_resolved_atts
    else:
        resolved_atts, att_err = await _resolve_chat_or_doc_attachments_async(args, ctx, user_message)
        if att_err:
            return norm_result(False, error=att_err)

    payload: Dict[str, Any] = dict(raw_media_probe)
    if resolved_atts:
        payload["attachments"] = resolved_atts
        payload["attachment"] = resolved_atts[0]
    vh_type = "send_qgroup_message"
    if is_exam:
        vh_type = "send_qgroup_exam"
        loaded = await load_saved_exam_questions_async(prof, ex_id, ex_title, not (ex_id or ex_title), ctx, http_get_fn=http_get_json)
        ex_row, ex_qs = loaded["exam"], normalize_questions_for_export(loaded["questions"])
        if not ex_row or not ex_qs:
            return norm_result(False, error="EXAM_NOT_FOUND")
        fmt = str(args.get("format") or "docx").strip().lower()
        if fmt not in ("docx", "pdf"):
            fmt = "docx"
        payload.update({
            "examId": ex_row["id"],
            "examTitle": ex_row.get("title") or "Đề thi QuizGen AI",
            "examSubject": ex_row.get("subject") or ex_row.get("title") or "Đề thi",
            "format": fmt,
            "questions": ex_qs,
            "message": msg_text or f"Gửi đồng nghiệp tệp đề thi: {ex_row.get('title')} ({len(ex_qs)} câu)",
        })
    elif not msg_text:
        if resolved_atts:
            att_name = str(resolved_atts[0].get("name") or "tệp đính kèm")
            msg_text = f"Gửi tệp đính kèm: {att_name}"
            payload["message"] = msg_text
        else:
            return norm_result(False, error="MISSING_MESSAGE_CONTENT")

    cmd_params: Dict[str, Any] = {
        "targetId": target_id,
        "groupId": target_id,
        "targetEmail": target_email,
        "targetName": target_name,
        "message": payload.get("message", msg_text),
        "scope": "single",
    }
    if resolved_atts:
        cmd_params["attachments"] = resolved_atts
        cmd_params["attachment"] = resolved_atts[0]
    if is_exam:
        cmd_params["examId"] = payload.get("examId")
        cmd_params["format"] = payload.get("format")

    if not is_exam and target_id:
        msg_obj: Dict[str, Any] = {
            "id": str(args.get("messageId") or f"qgmsg-{int(time.time() * 1000)}"),
            "senderEmail": v_email,
            "senderName": v_name,
            "senderTitle": v_title,
            "avatarColor": "bg-teal-600",
            "text": payload.get("message", msg_text),
            "timestamp": time.strftime("%H:%M"),
        }
        if resolved_atts:
            msg_obj["attachment"] = resolved_atts[0]
            msg_obj["attachments"] = resolved_atts
        res_send = await http_json_with_status(
            "POST",
            f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages",
            headers=headers,
            json_body=msg_obj,
            timeout=5.0,
        )
        if res_send.get("ok"):
            saved_msg = (res_send.get("data") or {}).get("message") if isinstance(res_send.get("data"), dict) else None
            if not isinstance(saved_msg, dict):
                saved_msg = dict(msg_obj)
            saved_msg.setdefault("groupId", target_id)
            be_vsteps = [
                {"kind": "navigate", "screen": "qgroup", "label": "Mở Q-Group"},
                {"kind": "sync_spotlight", "testId": "qgroup-composer-send-btn", "label": f"Đã gửi tới {target_name}"},
            ]
            be_params = {**cmd_params, "messageId": str(saved_msg.get("id") or msg_obj["id"]), "alreadyExecutedByBackend": True, "visualSteps": be_vsteps}
            be_delta = {**be_params, "newMessage": saved_msg}
            be_cmd = {"command": "qgroup.sendMessage", "targetScreen": "qgroup", "params": be_params, "syncDomain": "qgroup", "deltaPayload": be_delta, "visualSteps": be_vsteps}
            return norm_result(
                True,
                item_id=target_id,
                action={
                    "type": "virtual_hands",
                    "data": {
                        "targetScreen": "qgroup",
                        "actionType": "v3_command",
                        "commandId": "qgroup.sendMessage",
                        "targetName": target_name,
                        "intentSummary": f"Gửi tin nhắn Q-Group tới {target_name}",
                        "params": be_params,
                        "payload": be_params,
                        "v3Command": be_cmd,
                    },
                },
                extra={"v3_command": be_cmd, "message": saved_msg},
            )
        sc = int(res_send.get("status_code") or 0)
        err_s = str(res_send.get("error") or "")
        if sc == 403:
            return norm_result(False, item_id=target_id, error="QGROUP_PERMISSION_DENIED")
        if sc == 404:
            return norm_result(False, item_id=target_id, error=f"QGROUP_TARGET_NOT_FOUND:{target_id}")
        if not (err_s.startswith("SERVICE_UNAVAILABLE") and is_cross_db_fallback_allowed()):
            return norm_result(False, item_id=target_id, error=err_s or "SERVICE_UNAVAILABLE")

    action = {
        "type": "virtual_hands",
        "data": {
            "targetScreen": "qgroup",
            "actionType": vh_type,
            "targetName": target_name,
            "intentSummary": f"Gửi {'đề thi' if is_exam else 'tin nhắn'} Q-Group tới {target_name}",
            "payload": payload,
        },
    }
    return norm_result(
        True,
        item_id=target_id,
        action=action,
        extra={
            "v3_command": {
                "command": "qgroup.sendMessage",
                "params": cmd_params,
                "syncDomain": "qgroup",
                "deltaPayload": cmd_params,
            }
        },
    )


async def exec_qgroup_set_mute(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    if await _check_qgroup_maintenance(ctx):
        return norm_result(False, error="MODULE_IN_MAINTENANCE:qgroup")
    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    target_id = str(args.get("targetId") or args.get("groupId") or "").strip()
    target_name = str(args.get("targetName") or args.get("groupName") or target_id).strip()
    if not target_id and (target_name or args.get("targetEmail")):
        resolved_tid, resolved_tname, _, q_err = await _resolve_qgroup_id(ctx, email, args)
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

    groups = await fetch_social_list("/qgroups", QGROUPS_PATH, ctx)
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
        sync_auth_preferences(ctx, pref_patch, timeout=2.0),
        http_patch_json(
            f"{document_service_url()}/qgroups/{quote(target_id, safe='')}",
            headers=headers,
            json_body=group_patch,
            timeout=2.0,
        ),
    )
    if not is_cross_db_fallback_allowed() and (synced_pref is None or patch_res is None):
        return norm_result(False, item_id=target_id, error="PREFERENCES_SYNC_FAILED")
    if patch_res is None and is_cross_db_fallback_allowed() and has_backing_store(DOCS_DB) and target_id not in known_ids:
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


async def exec_forum_list_posts(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    q = str(args.get("query") or "").strip()
    limit, lim_ok = parse_bounded_int(args.get("limit"), 10, min_val=1, max_val=20)
    if not lim_ok or limit is None:
        return norm_result(False, error="INVALID_LIMIT", extra={"hint": "Tham số limit phải là số nguyên từ 1 đến 20."})
    if fetch_social_list is not _orig_fetch_social_list:
        posts = await fetch_social_list("/forum/posts", FORUM_POSTS_PATH, ctx)
    else:
        posts, fetch_err = await fetch_social_list_with_status("/forum/posts", FORUM_POSTS_PATH, ctx)
        if fetch_err:
            return norm_result(False, error=fetch_err)
    def _forum_ts_ms(post_obj: Dict[str, Any]) -> int:
        raw_ms = post_obj.get("createdAtMs") or post_obj.get("created_at_ms")
        if raw_ms is not None:
            try:
                return int(raw_ms)
            except (ValueError, TypeError):
                pass
        raw_iso = str(post_obj.get("createdAt") or post_obj.get("timestamp") or "").strip()
        if raw_iso:
            try:
                from datetime import datetime as _dt
                parsed_dt = _dt.fromisoformat(raw_iso.replace("Z", "+00:00"))
                return int(parsed_dt.timestamp() * 1000)
            except Exception:
                pass
        return 0

    def _fmt_gmt7(ms_val: int, fallback: str) -> str:
        if ms_val <= 0:
            return fallback
        try:
            from datetime import datetime as _dt, timezone as _tz, timedelta as _td
            return _dt.fromtimestamp(ms_val / 1000.0, tz=_tz(_td(hours=7))).strftime("%d/%m/%Y %H:%M")
        except Exception:
            return fallback

    posts.sort(key=lambda p: (_forum_ts_ms(p), str(p.get("createdAt") or p.get("timestamp") or "")), reverse=True)
    q_tokens = set(tokenize(q))
    q_norm = strip_accents(q)
    out: List[Dict[str, Any]] = []
    for p in posts:
        if not isinstance(p, dict):
            continue
        raw_content = str(p.get("content") or "")
        meta: Dict[str, Any] = {}
        content = raw_content
        m_meta = re.match(r"^<!--FORUM_META:(.*?)-->\s*\n?", raw_content)
        if m_meta:
            try:
                parsed_meta = json.loads(m_meta.group(1))
                if isinstance(parsed_meta, dict):
                    meta = parsed_meta
                content = raw_content[m_meta.end() :]
            except Exception:
                pass
        title = str(meta.get("title") or p.get("title") or "").strip()
        if not title and content:
            title = content.split("\n", 1)[0][:80]
        author = str(p.get("authorName") or "")
        comments_list = p.get("comments") if isinstance(p.get("comments"), list) else []
        if q_tokens:
            comments_blob = " ".join(
                f"{c.get('authorName', '')} {c.get('content', '')}"
                for c in comments_list
                if isinstance(c, dict)
            )
            hay = strip_accents(f"{title} {author} {content} {comments_blob}")
            if q_norm not in hay and not q_tokens.issubset(set(tokenize(hay))):
                continue
        p_ms = _forum_ts_ms(p)
        p_created = _fmt_gmt7(p_ms, str(p.get("createdAt") or p.get("timestamp") or ""))
        out.append({
            "id": p.get("id"),
            "title": title,
            "authorName": author,
            "authorEmail": p.get("authorEmail") or "",
            "createdAt": p_created,
            "createdAtMs": p_ms,
            "timestamp": str(p.get("timestamp") or p_created),
            "likes": p.get("likes") or 0,
            "commentsCount": len(comments_list),
            "comments": [
                {
                    "id": str(c.get("id") or ""),
                    "authorName": str(c.get("authorName") or ""),
                    "authorEmail": str(c.get("authorEmail") or ""),
                    "content": str(c.get("content") or "")[:140],
                }
                for c in comments_list[-8:]
                if isinstance(c, dict) and c.get("id")
            ],
            "content": content,
            "contentPreview": content[:240],
        })
        if len(out) >= limit:
            break
    first_id = str(out[0].get("id") or "") if out else ""
    return norm_result(True, item_id=first_id, items=out, extra={"count": len(out), "posts": out})


def _is_raster_image_att(att: Dict[str, Any], url: str, filename: str) -> bool:
    t = str(att.get("type") or "").strip().lower()
    mt = str(att.get("fileType") or att.get("mimeType") or "").strip().lower()
    if mt == "image/svg+xml" or url.lower().endswith(".svg") or filename.lower().endswith(".svg"):
        return False
    if t == "image" or mt.startswith("image/"):
        return True
    check_str = (url or filename).lower().split("?", 1)[0]
    return check_str.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif"))


def _extract_forum_media_body(payload: Dict[str, Any]) -> Dict[str, str]:
    raw_atts = payload.get("attachments")
    if isinstance(raw_atts, list):
        att_list = [a for a in raw_atts if isinstance(a, dict)]
    elif isinstance(raw_atts, dict):
        att_list = [raw_atts]
    else:
        att_list = []

    out: Dict[str, str] = {}
    img = payload.get("imageUrl")
    if isinstance(img, str) and img.strip() and "$IMAGE_" not in img:
        out["imageUrl"] = img.strip()

    explicit_doc_url = payload.get("attachmentUrl") or payload.get("attachmentDownloadUrl")
    if isinstance(explicit_doc_url, str) and explicit_doc_url.strip():
        out["attachmentDownloadUrl"] = explicit_doc_url.strip()
        out["attachmentUrl"] = explicit_doc_url.strip()
    if payload.get("attachmentFileName"):
        out["attachmentFileName"] = str(payload["attachmentFileName"]).strip()
    if payload.get("attachmentFileSize") is not None and str(payload.get("attachmentFileSize")).strip():
        out["attachmentFileSize"] = str(payload["attachmentFileSize"]).strip()

    for item in att_list:
        cand_url = str(
            item.get("imageUrl")
            or item.get("attachmentUrl")
            or item.get("attachmentDownloadUrl")
            or item.get("fileUrl")
            or item.get("url")
            or ""
        ).strip()
        cand_doc_id = str(item.get("documentId") or "").strip()
        if not cand_url and cand_doc_id:
            cand_url = f"/api/v1/documents/documents/{quote(cand_doc_id, safe='')}/download"
        cand_name = str(
            item.get("attachmentFileName")
            or item.get("fileName")
            or item.get("name")
            or ""
        ).strip()
        cand_size = item.get("attachmentFileSize") or item.get("fileSize") or item.get("size")
        if not cand_url or "$IMAGE_" in cand_url:
            continue
        if cand_doc_id and "documentId" not in out:
            out["documentId"] = cand_doc_id
        if item.get("lineageId") and "lineageId" not in out:
            out["lineageId"] = str(item["lineageId"]).strip()
        if item.get("versionNumber") is not None and "versionNumber" not in out:
            out["versionNumber"] = str(item["versionNumber"]).strip()
        if _is_raster_image_att(item, cand_url, cand_name):
            if "imageUrl" not in out:
                out["imageUrl"] = cand_url
        else:
            if "attachmentDownloadUrl" not in out:
                out["attachmentDownloadUrl"] = cand_url
                out["attachmentUrl"] = cand_url
                if cand_name and "attachmentFileName" not in out:
                    out["attachmentFileName"] = cand_name
                if cand_size is not None and str(cand_size).strip() and "attachmentFileSize" not in out:
                    out["attachmentFileSize"] = str(cand_size).strip()

    if payload.get("videoUrl"):
        out["videoUrl"] = str(payload["videoUrl"]).strip()
    return out


async def _try_exec_forum_backend(
    op: str,
    post_id: str,
    comment_id: str,
    payload: Dict[str, Any],
    found: Optional[Dict[str, Any]],
    args: Dict[str, Any],
    ctx: Dict[str, Any],
    user_email: str,
    role: str,
) -> Optional[Dict[str, Any]]:
    """Thực thi đột biến Diễn đàn trực tiếp qua `document-service`; trả `None` nếu `SERVICE_UNAVAILABLE` (offline dev/test)."""
    uid_raw = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    prof = await asyncio.to_thread(resolve_verified_user_profile, uid_raw, user_email, ctx)
    v_uid = str(prof.get("id") or uid_raw or user_email or "").strip()
    v_email = str(prof.get("email") or user_email or "").strip().lower()
    v_name = str(ctx.get("userName") or prof.get("name") or (v_email.split("@")[0] if v_email else "Giảng viên")).strip()
    v_title = str(prof.get("academic_title") or ctx.get("academicTitle") or "ThS.").strip()
    v_dept = str(ctx.get("department") or prof.get("faculty") or prof.get("department") or "Khoa Công nghệ Thông tin").strip()
    v_avatar = str(ctx.get("avatarUrl") or prof.get("avatar_url") or "").strip()
    headers = build_internal_headers(v_uid, v_email, role or "lecturer", ctx)
    media = _extract_forum_media_body(payload)

    def _be_res(item_id_val: str, summary: str, params_obj: Dict[str, Any], delta_obj: Dict[str, Any], extra_top: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        is_share = str(params_obj.get("operation") or "") == "share"
        t_screen = "qgroup" if is_share else "forum"
        spot_id = "qgroup-composer-send-btn" if is_share else "forum-main-feed"
        min_steps = [
            {"kind": "navigate", "screen": t_screen, "label": "Mở Q-Group" if is_share else "Mở Diễn đàn Học thuật"},
            {"kind": "sync_spotlight", "testId": spot_id, "label": summary},
        ]
        params_with_steps = {**params_obj, "visualSteps": min_steps}
        cmd = {"command": "forum.managePost", "targetScreen": t_screen, "params": params_with_steps, "syncDomain": "forum", "deltaPayload": delta_obj, "visualSteps": min_steps}
        ex = {"v3_command": cmd, **(extra_top or {})}
        return norm_result(
            True,
            item_id=item_id_val,
            action={"type": "virtual_hands", "data": {"targetScreen": t_screen, "actionType": "v3_command", "commandId": "forum.managePost", "targetName": str(params_obj.get("title") or item_id_val or "Diễn đàn"), "intentSummary": summary, "params": params_with_steps, "payload": params_with_steps, "v3Command": cmd}},
            extra=ex,
        )

    def _http_err(res: Dict[str, Any], default_code: str, item_val: str) -> Optional[Dict[str, Any]]:
        err_s = str(res.get("error") or default_code)
        if err_s.startswith("SERVICE_UNAVAILABLE"):
            return None
        sc = int(res.get("status_code") or 0)
        if sc in (401, 403):
            return norm_result(False, item_id=item_val, error="FORUM_PERMISSION_DENIED")
        if sc == 404:
            return norm_result(False, item_id=item_val, error="COMMENT_NOT_FOUND" if op == "delete_comment" else f"POST_NOT_FOUND:{item_val}")
        return norm_result(False, item_id=item_val, error=err_s)

    if op == "create":
        new_pid = f"post-{int(time.time() * 1000)}"
        tags_in = payload.get("tags") if isinstance(payload.get("tags"), list) else ([str(payload["tag"]).strip()] if payload.get("tag") else ["Thảo luận"])
        cat_in = str(payload.get("category") or "qa").strip().lower()
        enriched, meta_obj = build_forum_meta_content(
            title=str(payload.get("title") or ""),
            body=str(payload.get("content") or ""),
            category=cat_in,
            tags=tags_in,
            payload={**payload, **media, **({"authorAvatarUrl": v_avatar} if v_avatar else {}), **({"authorTitle": v_title} if v_title else {})},
        )
        req_body: Dict[str, Any] = {
            "id": new_pid,
            "title": meta_obj["title"],
            "content": enriched,
            "authorEmail": v_email,
            "authorName": v_name,
            "authorTitle": v_title,
            "authorRole": "Giảng viên",
            "authorAvatarUrl": v_avatar,
            "department": v_dept,
            "tag": str(payload.get("tag") or (meta_obj["tags"][0] if meta_obj.get("tags") else "Thảo luận")),
            "tags": meta_obj["tags"],
            "privacy": str(payload.get("privacy") or "public"),
            **{k: v for k, v in media.items() if k in ("imageUrl", "attachmentFileName", "attachmentFileSize", "attachmentDownloadUrl", "videoUrl", "documentId", "lineageId", "versionNumber")},
        }
        res = await http_json_with_status("POST", f"{document_service_url()}/forum/posts", headers=headers, json_body=req_body, timeout=5.0)
        if not res.get("ok"):
            return _http_err(res, "CREATE_POST_FAILED", new_pid)
        saved_post = (res.get("data") or {}).get("post") if isinstance(res.get("data"), dict) and isinstance((res.get("data") or {}).get("post"), dict) else req_body
        saved_id = str(saved_post.get("id") or new_pid)
        be_params = {"operation": "create", "id": saved_id, "postId": saved_id, "title": meta_obj["title"], "content": str(payload.get("content") or ""), "category": meta_obj["category"], "tags": meta_obj["tags"], "alreadyExecutedByBackend": True}
        be_delta = {**be_params, "createdPostId": saved_id, "createdPost": {**saved_post, "title": meta_obj["title"], "content": str(payload.get("content") or ""), "category": meta_obj["category"], "tags": meta_obj["tags"]}}
        return _be_res(saved_id, "Đăng bài viết lên Diễn đàn Học thuật", be_params, be_delta)

    if op == "edit":
        _, old_body = parse_forum_meta_content(str((found or {}).get("content") or ""))
        edit_mode = "replace" if str(payload.get("mode") or "").strip().lower() == "replace" else "append"
        incoming = str(payload.get("content") or payload.get("text") or "").strip()
        next_body = f"{old_body.rstrip()}\n\n{incoming}" if (edit_mode == "append" and old_body and incoming) else (incoming or old_body)
        next_title = str(payload.get("title") or "").strip() or str((found or {}).get("title") or "").strip()
        tags_in = payload.get("tags") if isinstance(payload.get("tags"), list) else ([str(payload["tag"]).strip()] if payload.get("tag") else None)
        enriched, meta_obj = build_forum_meta_content(
            title=next_title,
            body=next_body,
            category=str(payload.get("category") or ""),
            tags=tags_in,
            payload={**payload, **media, **({"authorAvatarUrl": v_avatar} if v_avatar else {}), **({"authorTitle": v_title} if v_title else {})},
            existing_post=found,
        )
        req_body = {"title": meta_obj["title"], "content": enriched, "tag": str(payload.get("tag") or (meta_obj["tags"][0] if meta_obj.get("tags") else "Thảo luận"))}
        for k in (
            "privacy",
            "imageUrl",
            "videoUrl",
            "attachmentFileName",
            "attachmentFileSize",
            "attachmentDownloadUrl",
            "documentId",
            "lineageId",
            "versionNumber",
        ):
            val = payload.get(k) if payload.get(k) is not None else media.get(k)
            if val is not None:
                req_body[k] = val
        res = await http_json_with_status("PUT", f"{document_service_url()}/forum/posts/{quote(post_id, safe='')}", headers=headers, json_body=req_body, timeout=5.0)
        if not res.get("ok"):
            return _http_err(res, "EDIT_POST_FAILED", post_id)
        saved_post = (res.get("data") or {}).get("post") if isinstance(res.get("data"), dict) and isinstance((res.get("data") or {}).get("post"), dict) else {**(found or {}), **req_body, "id": post_id}
        be_params = {"operation": "edit", "id": post_id, "postId": post_id, "title": meta_obj["title"], "content": next_body, "category": meta_obj["category"], "tags": meta_obj["tags"], "alreadyExecutedByBackend": True}
        be_delta = {**be_params, "updatedPostId": post_id, "updatedPost": {**saved_post, "title": meta_obj["title"], "content": next_body, "category": meta_obj["category"], "tags": meta_obj["tags"]}}
        return _be_res(post_id, "Cập nhật bài viết trên Diễn đàn Học thuật", be_params, be_delta)

    if op == "delete":
        res = await http_json_with_status("DELETE", f"{document_service_url()}/forum/posts/{quote(post_id, safe='')}", headers=headers, timeout=5.0)
        if not res.get("ok"):
            return _http_err(res, "DELETE_POST_FAILED", post_id)
        be_params = {"operation": "delete", "id": post_id, "postId": post_id, "deletedPostId": post_id, "alreadyExecutedByBackend": True}
        return _be_res(post_id, "Xóa bài viết khỏi Diễn đàn Học thuật", be_params, be_params)

    if op == "like":
        res = await http_json_with_status("POST", f"{document_service_url()}/forum/posts/{quote(post_id, safe='')}/like", headers=headers, json_body={"userEmail": v_email}, timeout=4.0)
        if not res.get("ok"):
            return _http_err(res, "LIKE_POST_FAILED", post_id)
        rdata = res.get("data") if isinstance(res.get("data"), dict) else {}
        be_params = {"operation": "like", "postId": post_id, "interactedPostId": post_id, "likes": rdata.get("likes"), "hasLiked": rdata.get("hasLiked"), "alreadyExecutedByBackend": True}
        be_delta = {**be_params, "likedByEmails": rdata.get("likedByEmails")}
        return _be_res(post_id, "Thả tim bài viết trên Diễn đàn", be_params, be_delta)

    if op == "comment":
        cmt_body = {"content": str(payload.get("content") or ""), "authorEmail": v_email, "authorName": v_name, "authorAvatarUrl": v_avatar, "authorTitle": v_title}
        res = await http_json_with_status("POST", f"{document_service_url()}/forum/posts/{quote(post_id, safe='')}/comments", headers=headers, json_body=cmt_body, timeout=5.0)
        if not res.get("ok"):
            return _http_err(res, "COMMENT_POST_FAILED", post_id)
        cmt_obj = (res.get("data") or {}).get("comment") if isinstance(res.get("data"), dict) else None
        be_params = {"operation": "comment", "postId": post_id, "interactedPostId": post_id, "content": cmt_body["content"], "alreadyExecutedByBackend": True}
        be_delta = {**be_params, "comment": cmt_obj}
        return _be_res(post_id, "Gửi bình luận lên Diễn đàn", be_params, be_delta)

    if op == "delete_comment":
        res = await http_json_with_status("DELETE", f"{document_service_url()}/forum/posts/{quote(post_id, safe='')}/comments/{quote(comment_id, safe='')}", headers=headers, timeout=5.0)
        if not res.get("ok"):
            return _http_err(res, "DELETE_COMMENT_FAILED", comment_id)
        be_params = {"operation": "delete_comment", "postId": post_id, "commentId": comment_id, "deletedCommentId": comment_id, "alreadyExecutedByBackend": True}
        return _be_res(comment_id, "Xóa bình luận trên Diễn đàn", be_params, be_params)

    if op == "share":
        t_gid, t_gname, _, q_err = await _resolve_qgroup_id(ctx, v_email, {"targetId": payload.get("targetId"), "targetName": payload.get("targetName"), "targetEmail": payload.get("targetEmail")})
        if q_err:
            return norm_result(False, item_id=post_id, error=q_err)
        if not t_gid:
            return norm_result(False, item_id=post_id, error="QGROUP_TARGET_NOT_FOUND")
        _, body_clean = parse_forum_meta_content(str((found or {}).get("content") or ""))
        note_txt = str(args.get("note") or payload.get("note") or "").strip()
        share_msg: Dict[str, Any] = {
            "id": f"msg-share-{int(time.time() * 1000)}",
            "senderEmail": v_email,
            "senderName": v_name,
            "senderTitle": v_title,
            "avatarColor": "bg-slate-700",
            **({"text": note_txt} if note_txt else {}),
            "timestamp": time.strftime("%H:%M"),
            "sharedPost": {
                "id": post_id,
                "tag": str((found or {}).get("tag") or "Chuyên môn"),
                "title": str((found or {}).get("title") or ""),
                "authorName": str((found or {}).get("authorName") or v_name),
                "department": str((found or {}).get("department") or v_dept),
                "content": (body_clean[:150] + "...") if len(body_clean) > 150 else body_clean,
                "fullContent": body_clean,
                "timestamp": "Vừa xong",
                **({"note": note_txt} if note_txt else {}),
            },
        }
        res = await http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(t_gid, safe='')}/messages", headers=headers, json_body=share_msg, timeout=5.0)
        if not res.get("ok"):
            return _http_err(res, "SHARE_POST_FAILED", post_id)
        saved_msg = (res.get("data") or {}).get("message") if isinstance(res.get("data"), dict) else share_msg
        be_params = {"operation": "share", "postId": post_id, "targetId": t_gid, "targetName": t_gname, "alreadyExecutedByBackend": True}
        be_delta = {**be_params, "newMessage": saved_msg}
        return _be_res(post_id, f"Chia sẻ bài viết sang {t_gname or t_gid}", be_params, be_delta)
    return None


async def exec_forum_manage_post(args: Dict[str, Any], ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    role = str(ctx.get("userRole") or ctx.get("role") or "").lower()
    if role != "admin":
        flags = await asyncio.to_thread(get_system_feature_flags, ctx)
        if flags.get("forum_enabled") is False:
            return norm_result(False, error="MODULE_IN_MAINTENANCE:forum")

    op = str(args.get("operation") or args.get("action") or args.get("op") or "").strip().lower()
    op_to_vh = {
        "create": "post_forum",
        "edit": "edit_post",
        "delete": "delete_post",
        "delete_comment": "delete_forum_comment",
        "edit_comment": "edit_forum_comment",
        "like": "like_comment_post",
        "comment": "like_comment_post",
        "share": "share_post",
        "bookmark": "bookmark_post",
    }
    vh_type = op_to_vh.get(op)
    if not vh_type:
        return norm_result(False, error=f"UNSUPPORTED_FORUM_OPERATION:{op}")

    post_id = str(args.get("postId") or "").strip()
    comment_id = str(args.get("commentId") or "").strip()
    user_email = str(ctx.get("userEmail") or "").strip().lower()

    if op in ("comment", "edit_comment"):
        cmt_pre = str(args.get("content") or args.get("commentText") or args.get("text") or "").strip()
        if not cmt_pre:
            return norm_result(False, error="MISSING_COMMENT_CONTENT")
    elif op == "create":
        raw_pre = str(args.get("content") or args.get("text") or args.get("title") or "").strip()
        if not raw_pre:
            return norm_result(False, error="MISSING_POST_CONTENT")

    if op != "create" and not post_id:
        return norm_result(False, error="MISSING_POST_ID")
    if op == "edit":
        if not (str(args.get("title") or "").strip() or str(args.get("content") or args.get("text") or "").strip()):
            return norm_result(False, item_id=post_id, error="MISSING_EDIT_CONTENT")
    elif op == "share":
        if not str(args.get("targetId") or args.get("targetName") or "").strip():
            return norm_result(False, item_id=post_id, error="MISSING_SHARE_TARGET")

    if op in ("edit", "delete", "delete_comment", "edit_comment", "like", "comment", "share", "bookmark") and post_id:
        posts = await fetch_social_list("/forum/posts", FORUM_POSTS_PATH, ctx)
        found = next((p for p in posts if isinstance(p, dict) and str(p.get("id") or "") == post_id), None)
        if not found:
            return norm_result(False, item_id=post_id, error=f"POST_NOT_FOUND:{post_id}")
    else:
        found = None
    if found is not None:
        if op == "bookmark":
            uid_f = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
            headers_f = build_internal_headers(uid_f, user_email, role or "lecturer", ctx)
            res_bm = await http_json_with_status(
                "POST",
                f"{document_service_url()}/documents/forum/posts/{quote(post_id, safe='')}/bookmark",
                headers=headers_f,
                json_body={"userEmail": user_email} if user_email else {},
                timeout=4.0,
            )
            if not res_bm.get("ok"):
                return norm_result(False, item_id=post_id, error=str(res_bm.get("error") or "BOOKMARK_POST_FAILED"))
            is_bm = bool((res_bm.get("data") or {}).get("isBookmarked", True)) if isinstance(res_bm.get("data"), dict) else True
            bm_steps = [
                {"kind": "navigate", "screen": "forum", "label": "Mở Diễn đàn Học thuật"},
                {"kind": "sync_spotlight", "testId": "forum-main-feed", "label": "Lưu / bỏ lưu bài viết trên Diễn đàn"},
            ]
            bm_params = {"operation": "bookmark", "postId": post_id, "isBookmarked": is_bm, "alreadyExecutedByBackend": True, "visualSteps": bm_steps}
            bm_cmd = {"command": "forum.managePost", "targetScreen": "forum", "params": bm_params, "syncDomain": "forum", "deltaPayload": bm_params, "visualSteps": bm_steps}
            return norm_result(True, item_id=post_id, action={"type": "virtual_hands", "data": {"targetScreen": "forum", "actionType": "v3_command", "commandId": "forum.managePost", "targetName": post_id, "intentSummary": "Lưu / bỏ lưu bài viết trên Diễn đàn", "params": bm_params, "payload": bm_params, "v3Command": bm_cmd}}, extra={"isBookmarked": is_bm, "v3_command": bm_cmd})
        if op in ("edit", "delete") and role != "admin":
            author_email = str(found.get("authorEmail") or found.get("author_email") or "").strip().lower()
            if not user_email or not author_email or author_email != user_email:
                return norm_result(False, item_id=post_id, error="FORUM_PERMISSION_DENIED")
        if op in ("delete_comment", "edit_comment"):
            comments = found.get("comments") if isinstance(found.get("comments"), list) else []
            target_comment = None
            if comment_id:
                target_comment = next((c for c in comments if isinstance(c, dict) and str(c.get("id") or "") == comment_id), None)
            elif comments:
                content_hint = strip_accents(str(args.get("content") or args.get("commentText") or "")) if op == "delete_comment" else ""
                if role == "admin":
                    pool = [c for c in comments if isinstance(c, dict)]
                else:
                    pool = [
                        c for c in comments
                        if isinstance(c, dict)
                        and user_email
                        and str(c.get("authorEmail") or c.get("author_email") or "").strip().lower() == user_email
                    ]
                if content_hint:
                    matches = [c for c in pool if content_hint in strip_accents(str(c.get("content") or ""))]
                    if len(matches) == 1:
                        target_comment = matches[0]
                    elif len(matches) >= 2:
                        return norm_result(
                            False,
                            item_id=post_id,
                            error="AMBIGUOUS_COMMENT",
                            extra={
                                "candidates": [{"id": c.get("id"), "content": str(c.get("content") or "")[:100]} for c in matches[:5]],
                                "hint": "Có nhiều bình luận khớp nội dung yêu cầu. Thầy/Cô vui lòng nêu rõ bình luận cần thao tác ạ.",
                            },
                        )
                else:
                    if len(pool) == 1:
                        target_comment = pool[0]
                    elif len(pool) >= 2:
                        return norm_result(
                            False,
                            item_id=post_id,
                            error="AMBIGUOUS_COMMENT",
                            extra={
                                "candidates": [{"id": c.get("id"), "content": str(c.get("content") or "")[:100]} for c in pool[:5]],
                                "hint": "Thầy/Cô có nhiều bình luận trên bài viết này. Vui lòng nêu rõ nội dung bình luận cần sửa hoặc xóa ạ.",
                            },
                        )
                if target_comment is not None:
                    comment_id = str(target_comment.get("id") or "").strip()
            if not target_comment or not comment_id:
                return norm_result(False, item_id=post_id, error="COMMENT_NOT_FOUND")
            if role != "admin":
                c_email = str(target_comment.get("authorEmail") or target_comment.get("author_email") or "").strip().lower()
                if not user_email or not c_email or c_email != user_email:
                    return norm_result(False, item_id=comment_id, error="FORUM_PERMISSION_DENIED")
        if op == "edit_comment":
            new_cmt = str(args.get("content") or args.get("commentText") or args.get("text") or "").strip()
            uid_f = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
            headers_f = build_internal_headers(uid_f, user_email, role or "lecturer", ctx)
            res_ec = await http_json_with_status(
                "PUT",
                f"{document_service_url()}/forum/posts/{quote(post_id, safe='')}/comments/{quote(comment_id, safe='')}",
                headers=headers_f,
                json_body={"content": new_cmt},
                timeout=5.0,
            )
            if not res_ec.get("ok"):
                return norm_result(False, item_id=comment_id, error=str(res_ec.get("error") or "EDIT_COMMENT_FAILED"))
            ec_steps = [
                {"kind": "navigate", "screen": "forum", "label": "Mở Diễn đàn Học thuật"},
                {"kind": "sync_spotlight", "testId": "forum-main-feed", "label": "Cập nhật bình luận trên Diễn đàn"},
            ]
            ec_params = {"operation": "edit_comment", "postId": post_id, "commentId": comment_id, "content": new_cmt, "alreadyExecutedByBackend": True, "visualSteps": ec_steps}
            ec_cmd = {"command": "forum.managePost", "targetScreen": "forum", "params": ec_params, "syncDomain": "forum", "deltaPayload": {**ec_params, "comment": (res_ec.get("data") or {}).get("comment") if isinstance(res_ec.get("data"), dict) else None}, "visualSteps": ec_steps}
            return norm_result(True, item_id=comment_id, action={"type": "virtual_hands", "data": {"targetScreen": "forum", "actionType": "v3_command", "commandId": "forum.managePost", "targetName": post_id, "intentSummary": "Cập nhật bình luận trên Diễn đàn", "params": ec_params, "payload": ec_params, "v3Command": ec_cmd}}, extra={"v3_command": ec_cmd})

    payload = {k: v for k, v in args.items() if k != "operation" and v is not None}
    if op in ("create", "edit", "comment"):
        forum_atts, forum_att_err = await _resolve_chat_or_doc_attachments_async(args, ctx, user_message)
        if forum_att_err:
            return norm_result(False, error=forum_att_err)
        if forum_atts:
            payload["attachments"] = forum_atts
            payload["attachment"] = forum_atts[0]
        else:
            payload.pop("attachments", None)
            payload.pop("attachment", None)
        top_forum_err = _ground_top_level_media_fields(payload, ctx, user_message)
        if top_forum_err:
            return norm_result(False, error=top_forum_err)
    if comment_id:
        payload["commentId"] = comment_id
    for tk in ("title", "content"):
        if isinstance(payload.get(tk), str) and "$IMAGE_" in payload[tk]:
            payload[tk] = re.sub(r"!\[[^\]]*\]\(\$IMAGE_\d+\$\)|\$IMAGE_\d+\$", "", payload[tk]).strip()
    if op == "like":
        payload["like"] = True

    visual_steps: List[Dict[str, Any]] = []
    if op == "delete_comment":
        visual_steps = [
            {"kind": "navigate", "screen": "forum", "label": "Mở Diễn đàn Học thuật"},
            {"kind": "sync_spotlight", "testId": "forum-main-feed", "label": "Đã xóa bình luận trên Diễn đàn"},
        ]
    elif op == "delete":
        visual_steps = [
            {"kind": "navigate", "screen": "forum", "label": "Mở Diễn đàn Học thuật"},
            {"kind": "sync_spotlight", "testId": "forum-main-feed", "label": "Đã xóa bài viết khỏi Diễn đàn"},
        ]
    elif op == "comment":
        cmt_txt = str(payload.get("content") or payload.get("commentText") or payload.get("text") or "").strip()
        if not cmt_txt:
            return norm_result(False, error="MISSING_COMMENT_CONTENT")
        payload["content"] = cmt_txt
    elif op == "create":
        from .media_grounding import user_requests_media_post
        media_check = _extract_forum_media_body(payload)
        if user_requests_media_post(user_message) and not media_check.get("imageUrl") and not media_check.get("attachmentDownloadUrl"):
            return norm_result(False, error="MISSING_MEDIA_ATTACHMENT")
        raw_content = str(payload.get("content") or payload.get("text") or payload.get("title") or "").strip()
        if not raw_content:
            return norm_result(False, error="MISSING_POST_CONTENT")
        raw_title = str(payload.get("title") or "").strip()
        if not raw_title or raw_title.lower() == raw_content.lower():
            first_line = re.split(r"[\n.!?]", raw_content)[0].strip()
            if len(first_line) > 72:
                sliced = first_line[:72]
                sp = sliced.rfind(" ")
                first_line = (sliced[:sp] if sp > 24 else sliced).strip()
            raw_title = first_line or "Thảo luận chuyên môn"
        payload["title"] = raw_title
        payload["content"] = raw_content
        is_draft_create = bool(parse_bool_arg(args.get("draftOnly"), default=False)) or (parse_bool_arg(args.get("autoSubmit"), default=True) is False)
        visual_steps = [
            {"kind": "navigate", "screen": "forum", "label": "Mở Diễn đàn Học thuật"},
            {
                "kind": "open_modal",
                "triggerTestId": "create-post-btn",
                "modalTestId": "forum-composer-title-input",
                "label": "Mở khung soạn bài viết",
            },
            {
                "kind": "type",
                "testId": "forum-composer-title-input",
                "text": str(payload["title"]),
                "mode": "replace",
                "label": "Nhập tiêu đề bài viết",
            },
            {
                "kind": "type",
                "testId": "forum-composer-content-input",
                "text": str(payload["content"]),
                "mode": "replace",
                "label": "Nhập nội dung bài viết",
            },
        ]
        if is_draft_create:
            payload["draftOnly"] = True
            payload["autoSubmit"] = False
            payload["alreadyExecutedByBackend"] = False
            visual_steps.append(
                {
                    "kind": "sync_spotlight",
                    "testId": "forum-composer-content-input",
                    "label": "Đã điền sẵn bản nháp bài viết trên khung soạn thảo",
                }
            )
        else:
            visual_steps.extend([
                {
                    "kind": "fake_click",
                    "testId": "forum-post-submit",
                    "closeTestId": "forum-composer-close-btn",
                    "label": "Đăng bài lên Diễn đàn",
                },
                {"kind": "sync_spotlight", "testId": "forum-main-feed", "label": "Đã đăng bài viết Diễn đàn"},
            ])
    elif op == "edit":
        post_sel = f'[data-post-id="{post_id}"] ' if post_id else ""
        visual_steps = [
            {"kind": "navigate", "screen": "forum", "label": "Mở Diễn đàn Học thuật"},
            {
                "kind": "open_modal",
                "triggerTestId": "post-options-btn",
                "triggerSelector": f'{post_sel}[data-testid="post-options-btn"]',
                "modalTestId": "forum-post-edit-btn",
                "label": "Mở tùy chọn bài viết",
            },
            {
                "kind": "open_modal",
                "triggerTestId": "forum-post-edit-btn",
                "triggerSelector": f'{post_sel}[data-testid="forum-post-edit-btn"]',
                "modalTestId": "forum-edit-title-input",
                "label": "Mở hộp thoại chỉnh sửa bài viết",
            },
            {
                "kind": "type",
                "testId": "forum-edit-title-input",
                "text": str(payload.get("title") or ""),
                "mode": "replace",
                "label": "Sửa tiêu đề bài viết",
            },
            {
                "kind": "type",
                "testId": "forum-edit-content-input",
                "text": str(payload.get("content") or ""),
                "mode": "replace",
                "label": "Sửa nội dung bài viết",
            },
            {
                "kind": "fake_click",
                "testId": "forum-edit-save-btn",
                "closeTestId": "forum-edit-close-btn",
                "label": "Lưu chỉnh sửa bài viết",
            },
            {"kind": "sync_spotlight", "testId": "forum-main-feed", "label": "Đã cập nhật bài Diễn đàn"},
        ]

    is_draft = bool(parse_bool_arg(args.get("draftOnly"), default=False)) or (parse_bool_arg(args.get("autoSubmit"), default=True) is False)
    if is_draft:
        payload["draftOnly"] = True
        payload["alreadyExecutedByBackend"] = False
    else:
        be_res = await _try_exec_forum_backend(
            op, post_id, comment_id, payload, found, args, ctx, user_email, role
        )
        if be_res is not None:
            return be_res

    delta_payload = {"operation": op, "id": post_id, "postId": post_id, **payload}
    cmd_obj: Dict[str, Any] = {
        "command": "forum.managePost",
        "params": {"operation": op, **payload},
        "syncDomain": "forum",
        "deltaPayload": delta_payload,
    }
    if visual_steps:
        cmd_obj["visualSteps"] = visual_steps

    action = {
        "type": "virtual_hands",
        "data": {
            "targetScreen": "forum",
            "actionType": vh_type,
            "targetName": str(args.get("title") or post_id or "Diễn đàn"),
            "intentSummary": f"Thực hiện {op} trên Diễn đàn Học thuật",
            "payload": payload,
            "v3Command": cmd_obj,
        },
    }
    return norm_result(
        True,
        item_id=post_id,
        action=action,
        extra={"v3_command": cmd_obj},
    )


async def exec_qgroup_membership(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    """Thực thi nhóm thao tác thành viên / kết bạn / quản trị nhóm Q-Group (`qgroup.membership`) chuẩn hóa."""
    if await _check_qgroup_maintenance(ctx):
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
        created_res = await http_post_json(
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
        groups = await fetch_social_list("/qgroups", QGROUPS_PATH, ctx)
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
            del_res = await http_delete_json(
                f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages",
                headers=headers,
                timeout=5.0,
            )
            already_exec = bool(isinstance(del_res, dict) and del_res.get("status") == "success")
        elif op == "disband_group" and target_id:
            del_res = await http_delete_json(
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
    groups = await fetch_social_list("/qgroups", QGROUPS_PATH, ctx)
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
    if await _check_qgroup_maintenance(ctx):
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
            eff_tid, eff_tname, _, q_err = await _resolve_qgroup_id(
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
        mute_res = await exec_qgroup_set_mute(mute_args, ctx, user_message)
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

    target_id, target_name, _, q_err = await _resolve_qgroup_id(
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
        synced_hide = await sync_auth_preferences(ctx, {"qgroupHidden": {target_id: hidden_bool}}, timeout=2.0)
        if synced_hide is None and not is_cross_db_fallback_allowed():
            return norm_result(False, item_id=target_id, error="PREFERENCES_SYNC_FAILED")
        params = {"action": "hide_chat", "targetId": target_id, "groupId": target_id, "targetName": target_name, "hidden": hidden_bool, "alreadyExecutedByBackend": synced_hide is not None}
        return _qgroup_v3_result("qgroup.chatManage", "v3_command", target_id, target_name, f"{'Ẩn' if hidden_bool else 'Hiện'} cuộc trò chuyện ({target_name})", params, params)

    if op == "clear_messages":
        res = await http_json_with_status("DELETE", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages", headers=headers, timeout=5.0)
        if err := _check_social_res(res, "CLEAR_MESSAGES_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        cleared = int((res.get("data") or {}).get("clearedCount") or 0) if isinstance(res.get("data"), dict) else 0
        params = {"action": "clear_messages", "targetId": target_id, "groupId": target_id, "targetName": target_name, "clearedCount": cleared, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.chatManage", "clear_messages", target_id, target_name, f"Xóa toàn bộ tin nhắn ({target_name})", params, params)

    if op == "mark_read":
        res = await http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/read", headers=headers, json_body={"userEmail": email}, timeout=4.0)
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
        res = await http_json_with_status("POST", pin_url, headers=headers, json_body={"pinned": want_pinned} if want_pinned is not None else {}, timeout=4.0)
        if err := _check_social_res(res, "PIN_MESSAGE_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        is_pinned = bool((res.get("data") or {}).get("isPinned")) if isinstance(res.get("data"), dict) else True
        if want_pinned is not None and is_pinned != bool(want_pinned):
            res2 = await http_json_with_status("POST", pin_url, headers=headers, json_body={"pinned": want_pinned}, timeout=4.0)
            if not _check_social_res(res2, "PIN_MESSAGE_FAILED"):
                is_pinned = bool((res2.get("data") or {}).get("isPinned")) if isinstance(res2.get("data"), dict) else bool(want_pinned)
        params = {"action": "pin_message", "targetId": target_id, "groupId": target_id, "messageId": msg_id, "isPinned": is_pinned, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.chatManage", "v3_command", target_id, target_name, f"{'Ghim' if is_pinned else 'Bỏ ghim'} tin nhắn ({target_name})", params, params)

    if op == "recall_message":
        res = await http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages/{quote(msg_id, safe='')}/recall", headers=headers, timeout=4.0)
        if err := _check_social_res(res, "RECALL_MESSAGE_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "recall_message", "targetId": target_id, "groupId": target_id, "messageId": msg_id, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.chatManage", "v3_command", target_id, target_name, f"Thu hồi tin nhắn ({target_name})", params, params)

    if op == "delete_message":
        res = await http_json_with_status("DELETE", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages/{quote(msg_id, safe='')}", headers=headers, timeout=4.0)
        if err := _check_social_res(res, "DELETE_MESSAGE_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "delete_message", "targetId": target_id, "groupId": target_id, "messageId": msg_id, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.chatManage", "v3_command", target_id, target_name, f"Xóa tin nhắn ({target_name})", params, params)

    if op == "edit_message":
        new_txt = str(args.get("content") or args.get("text") or args.get("message") or "").strip()
        if not new_txt:
            return norm_result(False, item_id=target_id, error="MISSING_MESSAGE_CONTENT")
        res = await http_json_with_status("PATCH", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages/{quote(msg_id, safe='')}", headers=headers, json_body={"text": new_txt}, timeout=4.0)
        if err := _check_social_res(res, "EDIT_MESSAGE_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "edit_message", "targetId": target_id, "groupId": target_id, "messageId": msg_id, "content": new_txt, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.chatManage", "v3_command", target_id, target_name, f"Sửa tin nhắn ({target_name})", params, params)

    # react_message
    emoji = str(args.get("emoji") or "").strip()
    if not emoji:
        return norm_result(False, item_id=target_id, error="MISSING_EMOJI")
    res = await http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/messages/{quote(msg_id, safe='')}/reaction", headers=headers, json_body={"emoji": emoji, "userEmail": email}, timeout=4.0)
    if err := _check_social_res(res, "REACT_MESSAGE_FAILED"):
        return norm_result(False, item_id=target_id, error=err)
    params = {"action": "react_message", "targetId": target_id, "groupId": target_id, "messageId": msg_id, "emoji": emoji, "reactions": (res.get("data") or {}).get("reactions") if isinstance(res.get("data"), dict) else None, "alreadyExecutedByBackend": True}
    return _qgroup_v3_result("qgroup.chatManage", "v3_command", target_id, target_name, f"Thả cảm xúc {emoji} ({target_name})", params, params)


async def exec_qgroup_group(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    """Quản trị nhóm Q-Group (`qgroup.group`)."""
    if await _check_qgroup_maintenance(ctx):
        return norm_result(False, error="MODULE_IN_MAINTENANCE:qgroup")
    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    if not email and uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    raw_op = str(args.get("action") or args.get("operation") or args.get("op") or "").strip().lower()
    alias = {
        "create_qgroup": "create", "create_group": "create", "create_channel": "create",
        "join_qgroup": "join", "join_group": "join", "join_by_code": "join",
        "invite": "invite_member", "leave_group": "leave", "disband_group": "disband",
    }
    op = alias.get(raw_op, raw_op)
    valid_ops = (
        "create", "join", "invite_member", "add_member", "leave", "disband",
        "update", "respond_join", "kick_member", "transfer_owner", "respond_invitation",
    )
    if op not in valid_ops:
        return norm_result(False, error=f"UNSUPPORTED_QGROUP_GROUP_ACTION:{raw_op}")

    headers = build_internal_headers(uid, email, role, ctx)
    user_name = str(ctx.get("userName") or email.split("@")[0] or "Giảng viên").strip()

    if op == "create":
        gname = str(args.get("groupName") or args.get("name") or args.get("targetName") or "").strip()
        if not gname:
            return norm_result(False, error="MISSING_GROUP_NAME")
        g_type = str(args.get("type") or "group").strip().lower()
        new_gid = f"qg-{int(time.time() * 1000)}"
        extra_mems = [str(e).strip().lower() for e in (args.get("targetEmails") or []) if str(e).strip()]
        single_mem = str(args.get("targetEmail") or "").strip().lower()
        mems_unique = list(dict.fromkeys([m for m in [email, single_mem, *extra_mems] if m]))
        req_body = {
            "id": new_gid, "name": gname, "description": str(args.get("description") or "").strip(),
            "department": str(args.get("department") or "").strip(), "ownerEmail": email,
            "members": mems_unique,
            "isDirect": False, "isStudyChannel": g_type in ("study", "channel", "study_channel"), "type": g_type,
        }
        res = await http_json_with_status("POST", f"{document_service_url()}/qgroups", headers=headers, json_body=req_body, timeout=5.0)
        if err := _check_social_res(res, "CREATE_QGROUP_FAILED"):
            return norm_result(False, error=err)
        grp = (res.get("data") or {}).get("group") if isinstance(res.get("data"), dict) and isinstance((res.get("data") or {}).get("group"), dict) else req_body
        gid = str(grp.get("id") or new_gid)
        params = {"action": "create", "groupId": gid, "targetId": gid, "groupName": gname, "group": grp, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.group", "create_qgroup", gid, gname, f"Tạo nhóm Q-Group {gname}", params, params, extra={"group": grp})

    if op == "join":
        code = str(args.get("code") or args.get("joinCode") or args.get("join_code") or "").strip()
        if not code:
            return norm_result(
                False,
                error="EXACT_ROOM_CODE_REQUIRED",
                extra={"hint": "Để tham gia nhóm Q-Group mới, Thầy/Cô vui lòng cung cấp chính xác mã phòng ạ."},
            )
        target_id, target_name, join_key = "", "", code
        res = await http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(join_key, safe='')}/join-by-code", headers=headers, json_body={"userEmail": email, "userName": user_name}, timeout=5.0)
        if err := _check_social_res(res, "JOIN_QGROUP_FAILED"):
            rdata_err = res.get("data") if isinstance(res.get("data"), dict) else {}
            return norm_result(False, item_id=join_key, error=err, extra={"hint": rdata_err.get("message") or ""})
        rdata = res.get("data") if isinstance(res.get("data"), dict) else {}
        grp = rdata.get("group") if isinstance(rdata.get("group"), dict) else {}
        gid = str(grp.get("id") or target_id or join_key)
        gname = str(grp.get("name") or target_name or gid)
        j_stat = str(rdata.get("status") or "joined")
        lbl = f"Đã gửi yêu cầu tham gia nhóm {gname} (chờ duyệt)" if j_stat in ("pending_approval", "pending_exists") else f"Tham gia nhóm Q-Group {gname}"
        params = {"action": "join", "groupId": gid, "targetId": gid, "groupName": gname, "joinStatus": j_stat, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.group", "join_qgroup", gid, gname, lbl, params, {**params, "group": grp})

    if op == "respond_invitation":
        inv_id = str(args.get("invitationId") or args.get("requestId") or args.get("request_id") or "").strip()
        raw_dec = str(args.get("decision") or args.get("response") or "accept").strip().lower()
        decision = "accept" if raw_dec == "approve" else raw_dec
        if decision not in ("accept", "reject"):
            return norm_result(False, error=f"INVALID_INVITATION_DECISION:{raw_dec}")
        if not inv_id:
            invs = await fetch_social_list(f"/qgroups/invitations?email={quote(email, safe='')}&type=received", QGROUP_INVITATIONS_PATH, ctx)
            want_gid = str(args.get("groupId") or "").strip()
            want_gname = strip_accents(str(args.get("groupName") or args.get("targetName") or ""))
            for iv in invs:
                if not isinstance(iv, dict) or str(iv.get("status") or "pending").lower() != "pending":
                    continue
                if want_gid and str(iv.get("groupId") or "") == want_gid:
                    inv_id = str(iv.get("id") or "")
                    break
                if want_gname and want_gname in strip_accents(str(iv.get("groupName") or "")):
                    inv_id = str(iv.get("id") or "")
                    break
        if not inv_id:
            return norm_result(False, error="MISSING_INVITATION_ID")
        res = await http_json_with_status("POST", f"{document_service_url()}/qgroups/invitations/{quote(inv_id, safe='')}/respond", headers=headers, json_body={"action": decision, "userEmail": email, "userName": user_name}, timeout=5.0)
        if err := _check_social_res(res, "RESPOND_INVITATION_FAILED"):
            return norm_result(False, item_id=inv_id, error=err)
        params = {"action": "respond_invitation", "invitationId": inv_id, "decision": decision, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.group", "v3_command", inv_id, inv_id, f"{'Chấp nhận' if decision == 'accept' else 'Từ chối'} lời mời vào nhóm Q-Group", params, params)

    target_id, target_name, grp, q_err = await _resolve_qgroup_id(ctx, email, args, exclude_study_channels=True)
    if not target_id and not q_err:
        return norm_result(False, error="MISSING_QGROUP_TARGET")
    if q_err == "USE_STUDY_GROUP_TOOL_FOR_SGRP":
        return norm_result(
            False,
            item_id=target_id,
            error="USE_STUDY_GROUP_TOOL_FOR_SGRP",
            extra={"hint": "Đây là lớp học tập sinh viên, không phải nhóm chat Q-Group. Em sẽ xử lý ở phần lớp học tập; Thầy/Cô vui lòng xác nhận lại ạ."},
        )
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

    if op == "disband":
        if isinstance(grp, dict) and role != "admin":
            owner_em = str(grp.get("ownerEmail") or "").strip().lower()
            if owner_em and owner_em != email:
                return norm_result(False, item_id=target_id, error="QGROUP_OWNER_REQUIRED")
        if role == "admin":
            res = await http_json_with_status("DELETE", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}", headers=headers, timeout=5.0)
        else:
            res = await http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/disband", headers=headers, json_body={"ownerEmail": email}, timeout=5.0)
        if err := _check_social_res(res, "DISBAND_QGROUP_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "disband", "groupId": target_id, "targetId": target_id, "targetName": target_name, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.group", "disband_group", target_id, target_name, f"Giải tán nhóm {target_name}", params, params)

    if op == "leave":
        res = await http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/leave", headers=headers, json_body={"userEmail": email, "userName": user_name}, timeout=5.0)
        if err := _check_social_res(res, "LEAVE_QGROUP_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "leave", "groupId": target_id, "targetId": target_id, "targetName": target_name, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.group", "leave_group", target_id, target_name, f"Rời nhóm {target_name}", params, params)

    if op in ("invite_member", "add_member"):
        raw_many = args.get("targetEmails") if isinstance(args.get("targetEmails"), list) else []
        single_em = str(args.get("memberEmail") or args.get("targetEmail") or args.get("email") or "").strip().lower()
        email_list = list(dict.fromkeys([e for e in [single_em, *[str(x).strip().lower() for x in raw_many]] if e]))
        if not email_list:
            return norm_result(False, item_id=target_id, error="MISSING_MEMBER_EMAIL")
        added_emails: List[str] = []
        for idx_em, inv_email in enumerate(email_list):
            inv_name = str(args.get("memberName") or args.get("userName") or inv_email).strip() if idx_em == 0 and single_em == inv_email else inv_email
            res = await http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/members", headers=headers, json_body={"email": inv_email, "name": inv_name, "inviterName": user_name}, timeout=5.0)
            if err := _check_social_res(res, "INVITE_MEMBER_FAILED"):
                return norm_result(False, item_id=target_id, error=err)
            added_emails.append(inv_email)
        params = {"action": op, "groupId": target_id, "targetId": target_id, "targetEmail": added_emails[0], "targetEmails": added_emails, "targetName": target_name, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.group", "invite_member", target_id, target_name, f"Thêm {', '.join(added_emails)} vào nhóm {target_name}", params, params)

    if op == "kick_member":
        t_em = str(args.get("targetEmail") or args.get("memberEmail") or args.get("email") or "").strip().lower()
        if not t_em:
            return norm_result(False, item_id=target_id, error="MISSING_MEMBER_EMAIL")
        t_nm = str(args.get("targetName") or args.get("memberName") or t_em).strip()
        res = await http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/kick-member", headers=headers, json_body={"targetEmail": t_em, "targetName": t_nm, "adminName": user_name}, timeout=5.0)
        if err := _check_social_res(res, "KICK_MEMBER_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "kick_member", "groupId": target_id, "targetId": target_id, "targetEmail": t_em, "targetName": target_name, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.group", "v3_command", target_id, target_name, f"Xóa thành viên {t_em} khỏi nhóm {target_name}", params, params)

    if op == "transfer_owner":
        new_em = str(args.get("targetEmail") or args.get("memberEmail") or args.get("email") or "").strip().lower()
        if not new_em:
            return norm_result(False, item_id=target_id, error="MISSING_NEW_OWNER_EMAIL")
        new_nm = str(args.get("targetName") or args.get("memberName") or new_em).strip()
        res = await http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/transfer-owner", headers=headers, json_body={"currentOwnerEmail": email, "currentOwnerName": user_name, "newOwnerEmail": new_em, "newOwnerName": new_nm}, timeout=5.0)
        if err := _check_social_res(res, "TRANSFER_OWNER_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "transfer_owner", "groupId": target_id, "targetId": target_id, "targetEmail": new_em, "targetName": target_name, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.group", "v3_command", target_id, target_name, f"Chuyển quyền trưởng nhóm {target_name} cho {new_em}", params, params)

    if op == "update":
        body: Dict[str, Any] = {}
        upd_name = args.get("name") if args.get("name") is not None else args.get("groupName")
        if upd_name is not None and str(upd_name).strip():
            body["name"] = str(upd_name).strip()
        for k in ("description", "department", "joinPolicy"):
            if args.get(k) is not None:
                body[k] = args.get(k)
        if not body:
            return norm_result(False, item_id=target_id, error="MISSING_UPDATE_FIELDS")
        res = await http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/settings", headers=headers, json_body={**body, "adminName": user_name}, timeout=5.0)
        if err := _check_social_res(res, "UPDATE_QGROUP_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "update", "groupId": target_id, "targetId": target_id, "targetName": str(body.get("name") or target_name), **body, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.group", "v3_command", target_id, target_name, f"Cập nhật nhóm {target_name}", params, params)

    # respond_join
    raw_dec = str(args.get("decision") or args.get("response") or "approve").strip().lower()
    decision = "approve" if raw_dec == "accept" else raw_dec
    if decision not in ("approve", "reject"):
        return norm_result(False, item_id=target_id, error=f"INVALID_JOIN_DECISION:{raw_dec}")
    req_id = str(args.get("requestId") or args.get("request_id") or "").strip() or None
    res = await http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/respond-join-request", headers=headers, json_body={"requestId": req_id, "targetEmail": str(args.get("targetEmail") or "").strip().lower(), "action": decision, "adminName": user_name}, timeout=5.0)
    if err := _check_social_res(res, "RESPOND_JOIN_FAILED"):
        return norm_result(False, item_id=target_id, error=err)
    params = {"action": "respond_join", "groupId": target_id, "targetId": target_id, "decision": decision, "alreadyExecutedByBackend": True}
    return _qgroup_v3_result("qgroup.group", "v3_command", target_id, target_name, f"{'Duyệt' if decision == 'approve' else 'Từ chối'} yêu cầu vào nhóm {target_name}", params, params)


async def exec_qgroup_friend(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    """Quản lý kết bạn Q-Group (`qgroup.friend`): `send_request | respond_request | cancel_request | unfriend`."""
    if await _check_qgroup_maintenance(ctx):
        return norm_result(False, error="MODULE_IN_MAINTENANCE:qgroup")
    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    if not email and uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    raw_op = str(args.get("action") or args.get("operation") or args.get("op") or "").strip().lower()
    op = {"send_friend_request": "send_request", "respond_friend_request": "respond_request"}.get(raw_op, raw_op)
    if op not in ("send_request", "respond_request", "cancel_request", "unfriend"):
        return norm_result(False, error=f"UNSUPPORTED_QGROUP_FRIEND_ACTION:{raw_op}")

    headers = build_internal_headers(uid, email, role, ctx)
    user_name = str(ctx.get("userName") or email.split("@")[0] or "Giảng viên").strip()
    target_email = str(args.get("targetEmail") or args.get("email") or "").strip().lower()
    target_id = str(args.get("targetId") or "").strip()
    target_name = str(args.get("targetName") or target_email or target_id).strip()
    req_id = str(args.get("requestId") or "").strip()

    if op == "send_request":
        raw_many = args.get("targetEmails") if isinstance(args.get("targetEmails"), list) else []
        batch_emails = list(dict.fromkeys([e for e in [target_email, *[str(x).strip().lower() for x in raw_many]] if is_strict_valid_email(e)]))
        if not batch_emails and target_email and not is_strict_valid_email(target_email):
            return norm_result(
                False,
                error="EXACT_EMAIL_REQUIRED",
                extra={"hint": "Vui lòng nhập chính xác địa chỉ email đầy đủ để gửi lời mời kết bạn ạ."},
            )
        if not batch_emails and target_name:
            # Chỉ cho phép tìm theo tên trong `formerFriends` (đã từng có box chat cũ); cấm dò người lạ theo tên
            groups_ff = await fetch_social_list("/qgroups", QGROUPS_PATH, ctx)
            ent_ff = extract_qgroup_entities(groups_ff, email)
            ff_hits = filter_friends(ent_ff.get("formerFriends") or [], target_name)
            if len(ff_hits) > 1:
                return norm_result(
                    False,
                    error="AMBIGUOUS_LECTURER",
                    extra={
                        "candidates": [
                            {"email": c.get("email"), "fullName": c.get("name"), "id": c.get("id")}
                            for c in ff_hits[:6]
                        ],
                        "hint": f"Có {len(ff_hits)} đồng nghiệp từng trò chuyện khớp '{target_name}'. Thầy/Cô vui lòng nêu rõ họ tên đầy đủ hoặc email ạ.",
                    },
                )
            if len(ff_hits) == 1:
                target_email = str(ff_hits[0].get("email") or "").strip().lower()
                target_name = str(ff_hits[0].get("name") or target_name)
                target_id = target_id or str(ff_hits[0].get("id") or "")
                if is_strict_valid_email(target_email):
                    batch_emails = [target_email]
            if not batch_emails:
                return norm_result(
                    False,
                    error="EXACT_EMAIL_REQUIRED",
                    extra={"hint": "Vui lòng cung cấp chính xác địa chỉ email để gửi lời mời kết bạn tới người chưa từng kết nối ạ."},
                )
        if not batch_emails:
            return norm_result(False, error="EXACT_EMAIL_REQUIRED", extra={"hint": "Vui lòng cung cấp chính xác địa chỉ email để gửi lời mời kết bạn ạ."})
        fr_msg = str(args.get("message") or "").strip()
        sent_targets: List[str] = []
        for idx_fr, t_em in enumerate(batch_emails):
            t_nm = target_name if (idx_fr == 0 and t_em == target_email and target_name) else t_em
            body: Dict[str, Any] = {"id": f"fr-{int(time.time() * 1000)}-{idx_fr}", "senderEmail": email, "senderName": user_name, "targetEmail": t_em, "targetName": t_nm}
            if fr_msg:
                body["message"] = fr_msg
            res = await http_json_with_status("POST", f"{document_service_url()}/friend-requests", headers=headers, json_body=body, timeout=5.0)
            if err := _check_social_res(res, "FRIEND_REQUEST_FAILED"):
                return norm_result(False, item_id=t_em, error=err)
            sent_targets.append(t_em)
        primary_em = sent_targets[0]
        params = {"action": "send_request", "targetId": target_id or primary_em, "targetEmail": primary_em, "targetEmails": sent_targets, "targetName": target_name or primary_em, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.friend", "send_friend_request", target_id or primary_em, target_name or primary_em, f"Gửi lời mời kết bạn tới {', '.join(sent_targets)}", params, params)

    if op in ("respond_request", "cancel_request"):
        matched_req: Optional[Dict[str, Any]] = None
        if not req_id:
            fr_list = await fetch_social_list("/friend-requests", FRIEND_REQUESTS_PATH, ctx)
            pending_dir: List[Dict[str, Any]] = []
            for r in fr_list:
                if not isinstance(r, dict):
                    continue
                if str(r.get("status") or "pending").strip().lower() != "pending":
                    continue
                s_em = str(r.get("senderEmail") or "").strip().lower()
                t_em = str(r.get("targetEmail") or r.get("recipientEmail") or "").strip().lower()
                if op == "cancel_request" and s_em != email:
                    continue
                if op == "respond_request" and t_em != email:
                    continue
                pending_dir.append(r)

            if target_email or target_name:
                for r in pending_dir:
                    cand_em = str((r.get("targetEmail") or r.get("recipientEmail")) if op == "cancel_request" else r.get("senderEmail") or "").strip().lower()
                    cand_nm = str((r.get("targetName") or r.get("recipientName")) if op == "cancel_request" else r.get("senderName") or "").strip()
                    if target_email and cand_em == target_email:
                        matched_req = r
                        break
                    if target_name and (
                        strip_accents(target_name) in strip_accents(f"{cand_nm} {cand_em}")
                        or match_text_score(target_name, f"{cand_nm} {cand_em}") > 0.0
                    ):
                        matched_req = r
                        break
                if matched_req is None:
                    return norm_result(
                        False,
                        error="NO_PENDING_FRIEND_REQUEST",
                        extra={"hint": f"Không tìm thấy lời mời kết bạn đang chờ nào khớp với '{target_name or target_email}'."},
                    )
            else:
                if len(pending_dir) == 1:
                    matched_req = pending_dir[0]
                elif len(pending_dir) >= 2:
                    cands = [
                        {
                            "id": str(r.get("id") or ""),
                            "email": str((r.get("targetEmail") or r.get("recipientEmail")) if op == "cancel_request" else r.get("senderEmail") or "").strip().lower(),
                            "name": str((r.get("targetName") or r.get("recipientName")) if op == "cancel_request" else r.get("senderName") or "").strip(),
                        }
                        for r in pending_dir[:8]
                    ]
                    return norm_result(
                        False,
                        error="AMBIGUOUS_FRIEND_REQUEST",
                        extra={
                            "candidates": cands,
                            "hint": "Hiện có nhiều lời mời kết bạn đang chờ. Thầy/Cô vui lòng nêu rõ tên hoặc email người cần thao tác ạ.",
                        },
                    )
                else:
                    return norm_result(
                        False,
                        error="NO_PENDING_FRIEND_REQUEST",
                        extra={"hint": "Hiện không có lời mời kết bạn nào đang chờ để thao tác ạ."},
                    )

            req_id = str(matched_req.get("id") or "").strip()
            if not req_id:
                return norm_result(
                    False,
                    error="NO_PENDING_FRIEND_REQUEST",
                    extra={"hint": "Không tìm thấy lời mời kết bạn hợp lệ đang chờ xử lý ạ."},
                )
            if not target_email:
                target_email = str((matched_req.get("targetEmail") or matched_req.get("recipientEmail")) if op == "cancel_request" else matched_req.get("senderEmail") or "").strip().lower()
            if not target_name or target_name == target_id:
                target_name = str((matched_req.get("targetName") or matched_req.get("recipientName")) if op == "cancel_request" else matched_req.get("senderName") or target_email).strip()
        if op == "cancel_request":
            res = await http_json_with_status("DELETE", f"{document_service_url()}/friend-requests/{quote(req_id, safe='')}", headers=headers, timeout=4.0)
            if err := _check_social_res(res, "CANCEL_FRIEND_REQUEST_FAILED"):
                return norm_result(False, item_id=req_id, error=err)
            params = {"action": "cancel_request", "requestId": req_id, "targetEmail": target_email, "targetName": target_name, "alreadyExecutedByBackend": True}
            return _qgroup_v3_result("qgroup.friend", "v3_command", req_id, target_name, f"Thu hồi lời mời kết bạn ({target_name})", params, params)
        decision = str(args.get("decision") or args.get("response") or "accept").strip().lower()
        if decision not in ("accept", "reject"):
            return norm_result(False, error=f"INVALID_FRIEND_DECISION:{decision}")
        res = await http_json_with_status("POST", f"{document_service_url()}/friend-requests/{quote(req_id, safe='')}/respond", headers=headers, json_body={"action": decision, "userEmail": email, "userName": user_name}, timeout=5.0)
        if err := _check_social_res(res, "RESPOND_FRIEND_REQUEST_FAILED"):
            return norm_result(False, item_id=req_id, error=err)
        params = {"action": "respond_request", "requestId": req_id, "decision": decision, "targetEmail": target_email, "targetName": target_name, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.friend", "respond_friend_request", req_id, target_name, f"{'Chấp nhận' if decision == 'accept' else 'Từ chối'} kết bạn ({target_name})", params, params)

    # unfriend
    if not target_email:
        tid, tname, grp, q_err = await _resolve_qgroup_id(ctx, email, args)
        if q_err:
            return norm_result(False, item_id=tid, error=q_err)
        if isinstance(grp, dict):
            target_id = tid
            target_name = tname
            mems = [str(m).strip().lower() for m in (grp.get("members") or []) if str(m).strip().lower() != email]
            target_email = str(grp.get("directPartnerEmail") or (mems[0] if mems else "")).strip().lower()
    if not target_email:
        return norm_result(False, error="MISSING_TARGET_EMAIL")
    res = await http_json_with_status("POST", f"{document_service_url()}/friends/unfriend", headers=headers, json_body={"myEmail": email, "targetEmail": target_email}, timeout=5.0)
    if err := _check_social_res(res, "UNFRIEND_FAILED"):
        return norm_result(False, item_id=target_id or target_email, error=err)
    params = {"action": "unfriend", "targetId": target_id or target_email, "targetEmail": target_email, "targetName": target_name, "alreadyExecutedByBackend": True}
    return _qgroup_v3_result("qgroup.friend", "unfriend", target_id or target_email, target_name, f"Hủy kết bạn với {target_name}", params, params)
