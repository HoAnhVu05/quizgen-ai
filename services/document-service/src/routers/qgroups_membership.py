# -*- coding: utf-8 -*-
"""Q-Group invite preview, join-by-code, members, kick, and transfer routes."""
from __future__ import annotations
import json, logging, os, re, time, uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple, Union
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session
from ..auth import get_current_user_id, get_optional_user_id, get_optional_user_info, require_authenticated_user
from ..database import SessionLocal, get_db
from ..models import DocumentDB
from ..storage_helpers import (
    FORUM_ATTACHMENTS_DIR, QGROUP_ATTACHMENTS_DIR, QGROUP_LOCK, STORAGE_DIR,
    _format_file_size, _resolve_safe_attachment, coerce_router_payload,
    collect_group_target_emails, enforce_group_kind_invariants, get_system_avatar_map,
    load_friend_requests, load_server_forum_posts, load_server_invitations, load_server_qgroups,
    save_friend_requests, save_server_forum_posts, save_server_invitations, save_server_qgroups, utc_iso_now, vn_hhmm_ddmm_now, vn_hhmm_now,
)
logger = logging.getLogger("document-service")
from .qgroups_helpers import (_qg_mod, 
    QGroupDisbandRequest, QGroupLeaveRequest, QGroupMemberAddRequest,
    QGroupMessageCreateRequest, QGroupPatchRequest, QGroupUpsertRequest,
    _caller_ctx, _dm_pair_key, _find_group, _is_direct_group, _is_group_member,
    _is_group_owner, _merge_group_non_destructive, _merge_messages_preserve,
    _normalize_members, _safe_group_preview,
)
router = APIRouter()

@router.get(
    "/qgroups/preview/{code_or_id}",
    tags=["quanta_tool"],
    description="Xem trước thông tin Kênh chuyên môn / nhóm Q-Group từ mã mời hoặc ID.",
)
@router.get("/documents/qgroups/preview/{code_or_id}")
def preview_qgroup_invite(code_or_id: str):
    groups = _qg_mod().load_server_qgroups()
    key = code_or_id.strip().upper()
    if not key:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tương ứng với mã phòng.")
    target = next(
        (g for g in groups if not _is_direct_group(g) and str(g.get("code", "")).strip().upper() == key),
        None,
    )
    if not target:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tương ứng với đường link mời.")
    return {
        "status": "success",
        "kind": "qgroup",
        "group": _safe_group_preview(target),
    }


@router.post("/qgroups/{group_id}/join-by-code")
@router.post("/documents/qgroups/{group_id}/join-by-code")
async def join_qgroup_by_code(
    group_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    req_email = (payload.get("userEmail") or "").strip().lower()
    user_email = req_email if (is_admin and req_email) else caller_email
    user_name = payload.get("userName") or "Giảng viên"
    user_title = payload.get("userTitle") or "ThS."
    if not user_email:
        raise HTTPException(status_code=400, detail="Thiếu userEmail để tham gia nhóm")

    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        target = _find_group(groups, group_id, allow_code_fallback=True)
        if not target or _is_direct_group(target):
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tương ứng")

        members = _normalize_members(target.get("members"), target.get("ownerEmail"))
        target["members"] = members
        target["memberCount"] = len(members)
        if user_email in members:
            return {"status": "already_member", "message": "Bạn đã là thành viên của nhóm này", "group": target}

        policy = target.get("joinPolicy", "open")
        now_ms = int(time.time() * 1000)

        if policy == "invite_only":
            return {
                "status": "invite_only",
                "message": "Nhóm này đang đặt chế độ Riêng tư (Chỉ tham gia khi được Trưởng nhóm mời trực tiếp).",
                "group": _safe_group_preview(target),
            }

        if policy == "approval_required":
            reqs = target.get("pendingRequests", [])
            if any(str(r.get("email") or "").strip().lower() == user_email for r in reqs):
                return {
                    "status": "pending_exists",
                    "message": "Bạn đã gửi yêu cầu tham gia trước đó. Vui lòng chờ Trưởng nhóm phê duyệt.",
                    "group": _safe_group_preview(target),
                }
            req_id = f"req-{now_ms}"
            req_item = {
                "id": req_id,
                "email": user_email,
                "name": user_name,
                "title": user_title,
                "requestedAt": vn_hhmm_ddmm_now()
            }
            reqs.append(req_item)
            target["pendingRequests"] = reqs
            target["updatedAt"] = now_ms

            msgs = target.get("messages", [])
            msgs.append({
                "id": f"msg-req-{now_ms}",
                "senderEmail": "system",
                "senderName": "Hệ Thống Phê Duyệt",
                "isSystem": True,
                "isJoinRequest": True,
                "joinRequestId": req_id,
                "joinUserEmail": user_email,
                "joinUserName": user_name,
                "joinUserTitle": user_title,
                "timestamp": vn_hhmm_now(), "createdAt": utc_iso_now(),
                "text": f"🔔 {user_title} {user_name} ({user_email}) vừa gửi yêu cầu tham gia phòng qua mã liên kết. Trưởng nhóm vui lòng xét duyệt.",
            })
            target["messages"] = msgs

            _qg_mod().save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
                actor_email=user_email,
            )
            return {
                "status": "pending_approval",
                "message": f"Đã gửi yêu cầu tham gia tới Trưởng nhóm {target.get('ownerName', '')}! Vui lòng chờ phê duyệt.",
                "group": _safe_group_preview(target),
            }

        # Policy == 'open'
        members = _normalize_members(members, user_email)
        target["members"] = members
        target["memberCount"] = len(members)
        target["updatedAt"] = now_ms

        msgs = target.get("messages", [])
        msgs.append({
            "id": f"msg-{now_ms}",
            "senderEmail": "system",
            "senderName": "Hệ Thống Q-Group",
            "isSystem": True,
            "timestamp": vn_hhmm_now(), "createdAt": utc_iso_now(),
            "text": f"👋 {user_name} ({user_email}) đã tham gia nhóm qua mã phòng."
        })
        target["messages"] = msgs
        _qg_mod().save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=collect_group_target_emails(target),
            actor_email=user_email,
        )
        return {
            "status": "joined",
            "message": f"Chào mừng bạn gia nhập nhóm {target.get('name', '')}!",
            "group": target
        }


@router.post("/qgroups/{group_id}/respond-join-request")
@router.post("/documents/qgroups/{group_id}/respond-join-request")
async def respond_join_request(
    group_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    req_id = payload.get("requestId")
    target_email = (payload.get("targetEmail") or "").strip().lower()
    action = payload.get("action")  # "approve" or "reject"
    admin_name = payload.get("adminName") or "Trưởng nhóm"

    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_owner(target, caller_email):
            raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền phê duyệt yêu cầu tham gia.")

        reqs = target.get("pendingRequests", [])
        matched_req = next(
            (r for r in reqs if r.get("id") == req_id or str(r.get("email") or "").strip().lower() == target_email),
            None,
        )
        if not matched_req:
            return {"status": "error", "message": "Không tìm thấy yêu cầu tham gia"}

        eff_email = str(matched_req.get("email") or target_email).strip().lower()
        target["pendingRequests"] = [
            r for r in reqs
            if r.get("id") != matched_req.get("id") and str(r.get("email") or "").strip().lower() != eff_email
        ]
        now_ms = int(time.time() * 1000)
        target["updatedAt"] = now_ms

        msgs = target.get("messages", [])
        for m in msgs:
            if m.get("isJoinRequest") and (m.get("joinRequestId") == matched_req.get("id") or str(m.get("joinUserEmail") or "").strip().lower() == eff_email):
                m["isJoinRequestHandled"] = True
                m["joinRequestStatus"] = action
                m["text"] = f"{'✓ Đã phê duyệt' if action == 'approve' else '✕ Đã từ chối'} yêu cầu của {matched_req.get('name', eff_email)} ({eff_email}) gia nhập nhóm bởi {admin_name}."

        if action == "approve":
            members = _normalize_members(target.get("members"), target.get("ownerEmail"), eff_email)
            target["members"] = members
            target["memberCount"] = len(members)

            msgs.append({
                "id": f"msg-{now_ms}",
                "senderEmail": "system",
                "senderName": "Hệ Thống Q-Group",
                "isSystem": True,
                "timestamp": vn_hhmm_now(), "createdAt": utc_iso_now(),
                "text": f"🎉 Trưởng nhóm {admin_name} đã phê duyệt cho {matched_req.get('name', 'Thành viên')} ({eff_email}) gia nhập nhóm!"
            })
        target["messages"] = msgs
        targets = collect_group_target_emails(target)
        if eff_email and eff_email not in targets:
            targets.append(eff_email)
        _qg_mod().save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=targets,
        )
        return {"status": "success", "action": action, "group": target}


@router.post(
    "/qgroups/{group_id}/members",
    tags=["quanta_tool"],
    description="Thêm thành viên đồng nghiệp mới vào nhóm Q-Group.",
)
@router.post("/documents/qgroups/{group_id}/members")
async def add_qgroup_member(
    group_id: str,
    payload_in: QGroupMemberAddRequest,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await coerce_router_payload(payload_in)
    new_email = (payload.get("email") or payload.get("userEmail") or payload.get("targetEmail") or "").strip().lower()
    member_name = payload.get("name") or payload.get("userName") or payload.get("fullName") or new_email
    inviter_name = payload.get("inviterName") or "Đồng nghiệp"
    client_group = payload.get("group")

    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target and client_group and isinstance(client_group, dict):
            target = {k: v for k, v in client_group.items() if k != "messages"}
            target["ownerEmail"] = caller_email if not is_admin else str(target.get("ownerEmail") or caller_email).strip().lower()
            target["messages"] = []
            groups.insert(0, target)

        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, caller_email):
            raise HTTPException(status_code=403, detail="Chỉ thành viên hoặc Trưởng nhóm mới có thể thêm thành viên.")

        members = _normalize_members(target.get("members"), target.get("ownerEmail"))
        if new_email and new_email not in members:
            members = _normalize_members(members, new_email)
            target["members"] = members
            target["memberCount"] = len(members)
            now_ms = int(time.time() * 1000)
            target["updatedAt"] = now_ms
            msgs = target.get("messages", [])
            msgs.append({
                "id": f"msg-{now_ms}",
                "senderEmail": "system",
                "senderName": "Hệ Thống Q-Group",
                "isSystem": True,
                "timestamp": vn_hhmm_now(), "createdAt": utc_iso_now(),
                "text": f"🎉 {inviter_name} đã thêm {member_name} ({new_email}) vào kênh #{target.get('name', 'kênh')}."
            })
            target["messages"] = msgs
            _qg_mod().save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
                actor_email=new_email,
            )

        return {"status": "success", "group": target}


@router.post("/qgroups/{group_id}/kick-member")
@router.post("/documents/qgroups/{group_id}/kick-member")
async def kick_qgroup_member(
    group_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    target_email = (payload.get("targetEmail") or "").strip().lower()
    target_name = payload.get("targetName") or target_email
    admin_name = payload.get("adminName") or "Trưởng nhóm"

    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_owner(target, caller_email):
            raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền loại thành viên.")

        owner = (target.get("ownerEmail") or "").strip().lower()
        if target_email == owner:
            return {"status": "error", "message": "Không thể loại Trưởng nhóm khỏi phòng"}

        members = target.get("members", [])
        new_members = _normalize_members([m for m in members if str(m).strip().lower() != target_email], owner)
        target["members"] = new_members
        target["memberCount"] = len(new_members)
        now_ms = int(time.time() * 1000)
        target["updatedAt"] = now_ms

        msgs = target.get("messages", [])
        msgs.append({
            "id": f"msg-{now_ms}",
            "senderEmail": "system",
            "senderName": "Hệ Thống Q-Group",
            "isSystem": True,
            "timestamp": vn_hhmm_now(), "createdAt": utc_iso_now(),
            "text": f"⚠️ Trưởng nhóm {admin_name} đã loại {target_name} ({target_email}) khỏi nhóm."
        })
        target["messages"] = msgs
        targets = collect_group_target_emails(target)
        if target_email and target_email not in targets:
            targets.append(target_email)
        _qg_mod().save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=targets,
        )
        return {"status": "success", "group": target}


@router.post("/qgroups/{group_id}/transfer-owner")
@router.post("/documents/qgroups/{group_id}/transfer-owner")
async def transfer_qgroup_owner(
    group_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Chuyển giao quyền Trưởng nhóm cho thành viên khác (kèm tùy chọn rời nhóm)"""
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    new_owner_email = (payload.get("newOwnerEmail") or "").strip().lower()
    new_owner_name = payload.get("newOwnerName") or new_owner_email
    current_owner_name = payload.get("currentOwnerName") or "Trưởng nhóm"
    also_leave = bool(payload.get("alsoLeave", False))

    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")

        actual_owner = str(target.get("ownerEmail") or "").strip().lower()
        if not is_admin and actual_owner != caller_email:
            raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm hiện tại mới có quyền nhượng quyền")
        current_owner_email = actual_owner

        target["ownerEmail"] = new_owner_email
        target["ownerName"] = new_owner_name
        now_ms = int(time.time() * 1000)
        target["updatedAt"] = now_ms

        msgs = target.get("messages", [])
        if also_leave:
            members = target.get("members", [])
            new_members = [m for m in members if str(m).strip().lower() != current_owner_email]
            target["members"] = new_members
            target["memberCount"] = len(new_members)
            msgs.append({
                "id": f"msg-{now_ms}",
                "senderEmail": "system",
                "senderName": "Hệ Thống Q-Group",
                "isSystem": True,
                "timestamp": vn_hhmm_now(), "createdAt": utc_iso_now(),
                "text": f"👑 {current_owner_name} đã nhượng quyền Trưởng nhóm cho {new_owner_name} ({new_owner_email}) và rời khỏi nhóm."
            })
        else:
            msgs.append({
                "id": f"msg-{now_ms}",
                "senderEmail": "system",
                "senderName": "Hệ Thống Q-Group",
                "isSystem": True,
                "timestamp": vn_hhmm_now(), "createdAt": utc_iso_now(),
                "text": f"👑 {current_owner_name} đã nhượng quyền Trưởng nhóm cho {new_owner_name} ({new_owner_email})."
            })
        target["messages"] = msgs
        targets = collect_group_target_emails(target)
        if current_owner_email and current_owner_email not in targets:
            targets.append(current_owner_email)
        _qg_mod().save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=targets,
            actor_email=current_owner_email,
        )
        return {"status": "success", "group": target}
