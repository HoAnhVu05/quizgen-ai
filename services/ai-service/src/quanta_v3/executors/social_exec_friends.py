# -*- coding: utf-8 -*-
"""Q-Group friend request/accept/remove executor."""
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

from .social_exec_chat_manage import _check_social_res, _qgroup_v3_result
_SE_FACADE_MOD = None

def _se():
    if _SE_FACADE_MOD is not None:
        return _SE_FACADE_MOD
    from . import social_exec as _m
    return _m


async def exec_qgroup_friend(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    """Quản lý kết bạn Q-Group (`qgroup.friend`): `send_request | respond_request | cancel_request | unfriend`."""
    if await _se()._check_qgroup_maintenance(ctx):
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
            groups_ff = await _se().fetch_social_list("/qgroups", QGROUPS_PATH, ctx)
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
            res = await _se().http_json_with_status("POST", f"{document_service_url()}/friend-requests", headers=headers, json_body=body, timeout=5.0)
            if err := _check_social_res(res, "FRIEND_REQUEST_FAILED"):
                return norm_result(False, item_id=t_em, error=err)
            sent_targets.append(t_em)
        primary_em = sent_targets[0]
        params = {"action": "send_request", "targetId": target_id or primary_em, "targetEmail": primary_em, "targetEmails": sent_targets, "targetName": target_name or primary_em, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.friend", "send_friend_request", target_id or primary_em, target_name or primary_em, f"Gửi lời mời kết bạn tới {', '.join(sent_targets)}", params, params)

    if op in ("respond_request", "cancel_request"):
        matched_req: Optional[Dict[str, Any]] = None
        if not req_id:
            fr_list = await _se().fetch_social_list("/friend-requests", FRIEND_REQUESTS_PATH, ctx)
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
            res = await _se().http_json_with_status("DELETE", f"{document_service_url()}/friend-requests/{quote(req_id, safe='')}", headers=headers, timeout=4.0)
            if err := _check_social_res(res, "CANCEL_FRIEND_REQUEST_FAILED"):
                return norm_result(False, item_id=req_id, error=err)
            params = {"action": "cancel_request", "requestId": req_id, "targetEmail": target_email, "targetName": target_name, "alreadyExecutedByBackend": True}
            return _qgroup_v3_result("qgroup.friend", "v3_command", req_id, target_name, f"Thu hồi lời mời kết bạn ({target_name})", params, params)
        decision = str(args.get("decision") or args.get("response") or "accept").strip().lower()
        if decision not in ("accept", "reject"):
            return norm_result(False, error=f"INVALID_FRIEND_DECISION:{decision}")
        res = await _se().http_json_with_status("POST", f"{document_service_url()}/friend-requests/{quote(req_id, safe='')}/respond", headers=headers, json_body={"action": decision, "userEmail": email, "userName": user_name}, timeout=5.0)
        if err := _check_social_res(res, "RESPOND_FRIEND_REQUEST_FAILED"):
            return norm_result(False, item_id=req_id, error=err)
        params = {"action": "respond_request", "requestId": req_id, "decision": decision, "targetEmail": target_email, "targetName": target_name, "alreadyExecutedByBackend": True}
        return _qgroup_v3_result("qgroup.friend", "respond_friend_request", req_id, target_name, f"{'Chấp nhận' if decision == 'accept' else 'Từ chối'} kết bạn ({target_name})", params, params)

    # unfriend
    if not target_email:
        tid, tname, grp, q_err = await _se()._resolve_qgroup_id(ctx, email, args)
        if q_err:
            return norm_result(False, item_id=tid, error=q_err)
        if isinstance(grp, dict):
            target_id = tid
            target_name = tname
            mems = [str(m).strip().lower() for m in (grp.get("members") or []) if str(m).strip().lower() != email]
            target_email = str(grp.get("directPartnerEmail") or (mems[0] if mems else "")).strip().lower()
    if not target_email:
        return norm_result(False, error="MISSING_TARGET_EMAIL")
    res = await _se().http_json_with_status("POST", f"{document_service_url()}/friends/unfriend", headers=headers, json_body={"myEmail": email, "targetEmail": target_email}, timeout=5.0)
    if err := _check_social_res(res, "UNFRIEND_FAILED"):
        return norm_result(False, item_id=target_id or target_email, error=err)
    params = {"action": "unfriend", "targetId": target_id or target_email, "targetEmail": target_email, "targetName": target_name, "alreadyExecutedByBackend": True}
    return _qgroup_v3_result("qgroup.friend", "unfriend", target_id or target_email, target_name, f"Hủy kết bạn với {target_name}", params, params)
