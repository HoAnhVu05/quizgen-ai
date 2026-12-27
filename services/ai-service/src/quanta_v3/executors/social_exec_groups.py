# -*- coding: utf-8 -*-
"""Q-Group group CRUD/join/disband/leave executor."""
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

from .social_exec_chat_manage import _check_social_res, _qgroup_v3_result, _resolve_qgroup_id
_SE_FACADE_MOD = None

def _se():
    if _SE_FACADE_MOD is not None:
        return _SE_FACADE_MOD
    from . import social_exec as _m
    return _m


async def exec_qgroup_group(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    """Quản trị nhóm Q-Group (`qgroup.group`)."""
    if await _se()._check_qgroup_maintenance(ctx):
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
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups", headers=headers, json_body=req_body, timeout=5.0)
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
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(join_key, safe='')}/join-by-code", headers=headers, json_body={"userEmail": email, "userName": user_name}, timeout=5.0)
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
            invs = await _se().fetch_social_list(f"/qgroups/invitations?email={quote(email, safe='')}&type=received", QGROUP_INVITATIONS_PATH, ctx)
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
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups/invitations/{quote(inv_id, safe='')}/respond", headers=headers, json_body={"action": decision, "userEmail": email, "userName": user_name}, timeout=5.0)
        if err := _check_social_res(res, "RESPOND_INVITATION_FAILED"):
            return norm_result(False, item_id=inv_id, error=err)
        params = {"action": "respond_invitation", "invitationId": inv_id, "decision": decision, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.group", "v3_command", inv_id, inv_id, f"{'Chấp nhận' if decision == 'accept' else 'Từ chối'} lời mời vào nhóm Q-Group", params, params)

    target_id, target_name, grp, q_err = await _se()._resolve_qgroup_id(ctx, email, args, exclude_study_channels=True)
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
            res = await _se().http_json_with_status("DELETE", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}", headers=headers, timeout=5.0)
        else:
            res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/disband", headers=headers, json_body={"ownerEmail": email}, timeout=5.0)
        if err := _check_social_res(res, "DISBAND_QGROUP_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "disband", "groupId": target_id, "targetId": target_id, "targetName": target_name, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.group", "disband_group", target_id, target_name, f"Giải tán nhóm {target_name}", params, params)

    if op == "leave":
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/leave", headers=headers, json_body={"userEmail": email, "userName": user_name}, timeout=5.0)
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
            res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/members", headers=headers, json_body={"email": inv_email, "name": inv_name, "inviterName": user_name}, timeout=5.0)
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
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/kick-member", headers=headers, json_body={"targetEmail": t_em, "targetName": t_nm, "adminName": user_name}, timeout=5.0)
        if err := _check_social_res(res, "KICK_MEMBER_FAILED"):
            return norm_result(False, item_id=target_id, error=err)
        params = {"action": "kick_member", "groupId": target_id, "targetId": target_id, "targetEmail": t_em, "targetName": target_name, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.group", "v3_command", target_id, target_name, f"Xóa thành viên {t_em} khỏi nhóm {target_name}", params, params)

    if op == "transfer_owner":
        new_em = str(args.get("targetEmail") or args.get("memberEmail") or args.get("email") or "").strip().lower()
        if not new_em:
            return norm_result(False, item_id=target_id, error="MISSING_NEW_OWNER_EMAIL")
        new_nm = str(args.get("targetName") or args.get("memberName") or new_em).strip()
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/transfer-owner", headers=headers, json_body={"currentOwnerEmail": email, "currentOwnerName": user_name, "newOwnerEmail": new_em, "newOwnerName": new_nm}, timeout=5.0)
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
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/settings", headers=headers, json_body={**body, "adminName": user_name}, timeout=5.0)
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
    res = await _se().http_json_with_status("POST", f"{document_service_url()}/qgroups/{quote(target_id, safe='')}/respond-join-request", headers=headers, json_body={"requestId": req_id, "targetEmail": str(args.get("targetEmail") or "").strip().lower(), "action": decision, "adminName": user_name}, timeout=5.0)
    if err := _check_social_res(res, "RESPOND_JOIN_FAILED"):
        return norm_result(False, item_id=target_id, error=err)
    params = {"action": "respond_join", "groupId": target_id, "targetId": target_id, "decision": decision, "alreadyExecutedByBackend": True}
    return _qgroup_v3_result("qgroup.group", "v3_command", target_id, target_name, f"{'Duyệt' if decision == 'approve' else 'Từ chối'} yêu cầu vào nhóm {target_name}", params, params)
