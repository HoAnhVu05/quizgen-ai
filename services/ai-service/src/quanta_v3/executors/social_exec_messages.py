# -*- coding: utf-8 -*-
"""Q-Group sendMessage executor (re-uses media grounding)."""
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

from .social_exec_media import _finalize_attachments_list, _ground_top_level_media_fields, _resolve_chat_or_doc_attachments_async
from .social_time_helpers import resolve_clean_sender_name, utc_iso_now, vn_hhmm_now
_SE_FACADE_MOD = None

def _se():
    if _SE_FACADE_MOD is not None:
        return _SE_FACADE_MOD
    from . import social_exec as _m
    return _m


async def exec_qgroup_send_message(args: Dict[str, Any], ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    if await _se()._check_qgroup_maintenance(ctx):
        return norm_result(False, error="MODULE_IN_MAINTENANCE:qgroup")

    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    prof = await asyncio.to_thread(_se().resolve_verified_user_profile, uid, email, ctx)
    v_uid = str(prof.get("id") or uid or email or "").strip()
    v_email = str(prof.get("email") or email or "").strip().lower()
    v_title = str(prof.get("academic_title") or ctx.get("academicTitle") or "ThS.").strip()
    v_name = resolve_clean_sender_name(prof, ctx, v_email, v_title)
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
        groups = await _se().fetch_social_list("/qgroups", QGROUPS_PATH, ctx)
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
        ts_now = vn_hhmm_now()
        created_iso = utc_iso_now()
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
                "createdAt": created_iso,
            }
            res_bc = await _se().http_json_with_status(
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

    groups_chk = await _se().fetch_social_list("/qgroups", QGROUPS_PATH, ctx)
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
        loaded = await load_saved_exam_questions_async(prof, ex_id, ex_title, not (ex_id or ex_title), ctx, http_get_fn=_se().http_get_json)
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
            "timestamp": vn_hhmm_now(),
            "createdAt": utc_iso_now(),
        }
        if resolved_atts:
            msg_obj["attachment"] = resolved_atts[0]
            msg_obj["attachments"] = resolved_atts
        res_send = await _se().http_json_with_status(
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
