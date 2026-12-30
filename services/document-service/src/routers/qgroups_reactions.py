# -*- coding: utf-8 -*-
"""Q-Group message reaction, pin, and disband/leave/settings routes."""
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
    save_friend_requests, save_server_forum_posts, save_server_invitations, save_server_qgroups,
    utc_iso_now, vn_hhmm_now,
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

@router.post("/qgroups/{group_id}/messages/{message_id}/reaction")
@router.post("/documents/qgroups/{group_id}/messages/{message_id}/reaction")
async def toggle_message_reaction_endpoint(
    group_id: str,
    message_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Đồng bộ thả/hủy cảm xúc tin nhắn vĩnh viễn vào CSDL máy chủ"""
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    emoji = str(payload.get("emoji") or "").strip()
    user_email = caller_email
    if not emoji or not user_email:
        raise HTTPException(status_code=400, detail="emoji is required")

    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        changed = False
        updated_reactions = {}
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, caller_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        if target:
            for m in target.get("messages", []):
                if str(m.get("id")) == str(message_id):
                    reactions = m.get("reactions") or {}
                    if not isinstance(reactions, dict):
                        reactions = {}
                    users = reactions.get(emoji, [])
                    if not isinstance(users, list):
                        users = []
                    users_clean = [u.strip().lower() for u in users]
                    if user_email in users_clean:
                        users = [u for u in users if u.strip().lower() != user_email]
                    else:
                        users.append(user_email)

                    if users:
                        reactions[emoji] = users
                    elif emoji in reactions:
                        del reactions[emoji]
                    m["reactions"] = reactions
                    updated_reactions = reactions
                    changed = True
                    break
        if changed and target:
            _qg_mod().save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
                actor_email=user_email,
            )
            return {"status": "success", "reactions": updated_reactions}
    return {"status": "error", "message": "Không tìm thấy tin nhắn"}


@router.post(
    "/qgroups/{group_id}/messages/{message_id}/pin",
    tags=["quanta_tool"],
    description="Ghim hoặc bỏ ghim một tin nhắn quan trọng trong nhóm Q-Group.",
)
@router.post("/documents/qgroups/{group_id}/messages/{message_id}/pin")
async def pin_message_endpoint(
    group_id: str,
    message_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Ghim hoặc bỏ ghim tin nhắn trên máy chủ (hỗ trợ pinned: bool tường minh hoặc fallback toggle)."""
    caller_email, is_admin = _caller_ctx(user_info)
    explicit_pinned: Optional[bool] = None
    try:
        raw_body = await request.body()
        if raw_body:
            payload = json.loads(raw_body.decode("utf-8"))
            if isinstance(payload, dict) and payload.get("pinned") is not None:
                explicit_pinned = bool(payload.get("pinned"))
    except Exception:
        pass
    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        changed = False
        is_pinned = False
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, caller_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        if target:
            for m in target.get("messages", []):
                if str(m.get("id")) == str(message_id):
                    m["isPinned"] = explicit_pinned if explicit_pinned is not None else (not m.get("isPinned", False))
                    is_pinned = m["isPinned"]
                    changed = True
                    break
        if changed and target:
            _qg_mod().save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
            )
            return {"status": "success", "isPinned": is_pinned}
    return {"status": "error", "message": "Không tìm thấy tin nhắn"}


@router.post(
    "/qgroups/{group_id}/disband",
    tags=["quanta_tool"],
    description="Giải tán hoàn toàn nhóm Q-Group (chỉ Trưởng nhóm thực hiện).",
)
@router.post("/documents/qgroups/{group_id}/disband")
async def disband_qgroup(
    group_id: str,
    payload_in: Optional[QGroupDisbandRequest] = Body(default=None),
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Giải tán nhóm hoàn toàn (chỉ Trưởng nhóm mới có quyền)"""
    caller_email, is_admin = _caller_ctx(user_info)
    owner_email = caller_email

    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")

        if not is_admin and target.get("ownerEmail", "").strip().lower() != caller_email:
            raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền giải tán nhóm")

        target_id = str(target.get("id") or "").strip()
        cleaned = [g for g in groups if str(g.get("id") or "").strip() != target_id]
        _qg_mod().save_server_qgroups(
            cleaned,
            event_type="qgroup.updated",
            event_payload={"groupId": target_id or group_id},
            target_emails=collect_group_target_emails(target),
            actor_email=owner_email,
        )
        return {"status": "success", "message": f"Đã giải tán nhóm {target.get('name')}"}


@router.post(
    "/qgroups/{group_id}/leave",
    tags=["quanta_tool"],
    description="Rời khỏi nhóm Q-Group hiện tại.",
)
@router.post("/documents/qgroups/{group_id}/leave")
async def leave_qgroup(
    group_id: str,
    payload_in: Optional[QGroupLeaveRequest] = Body(default=None),
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await coerce_router_payload(payload_in)
    user_email = caller_email
    user_name = payload.get("userName") or user_email

    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, user_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")

        members = _normalize_members(target.get("members"), target.get("ownerEmail"))
        if not _is_direct_group(target) and _is_group_owner(target, user_email):
            if len(members) <= 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Bạn là Trưởng nhóm duy nhất trong nhóm. Vui lòng giải tán nhóm thay vì rời nhóm.",
                )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Trưởng nhóm không thể rời nhóm khi chưa chuyển quyền Trưởng nhóm cho thành viên khác hoặc giải tán nhóm.",
            )

        new_members = [m for m in members if str(m).strip().lower() != user_email]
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
            "text": f"🚪 {user_name} ({user_email}) đã rời khỏi nhóm."
        })
        target["messages"] = msgs
        targets = collect_group_target_emails(target)
        if user_email and user_email not in targets:
            targets.append(user_email)
        _qg_mod().save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=targets,
            actor_email=user_email,
        )
        return {"status": "success", "group": target}


@router.post("/qgroups/{group_id}/settings")
@router.post("/documents/qgroups/{group_id}/settings")
async def update_qgroup_settings(
    group_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    name = payload.get("name")
    department = payload.get("department")
    description = payload.get("description")
    join_policy = payload.get("joinPolicy")  # 'open' | 'approval_required' | 'invite_only'
    admin_name = payload.get("adminName") or "Trưởng nhóm"
    
    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_owner(target, caller_email):
            raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền thay đổi cài đặt nhóm.")

        old_policy = target.get("joinPolicy", "open")
        if name:
            target["name"] = name
        if department is not None:
            target["department"] = department
        if description is not None:
            target["description"] = description

        policy_changed = False
        if join_policy and join_policy != old_policy:
            target["joinPolicy"] = join_policy
            policy_changed = True

        now_ms = int(time.time() * 1000)
        target["updatedAt"] = now_ms

        if policy_changed:
            policy_names = {
                "open": "Công khai (Bất kỳ ai có mã đều vào ngay)",
                "approval_required": "Cần phê duyệt (Trưởng nhóm duyệt mới được vào)",
                "invite_only": "Riêng tư (Chỉ khi được mời trực tiếp)"
            }
            policy_label = policy_names.get(join_policy, join_policy)
            msgs = target.get("messages", [])
            msgs.append({
                "id": f"msg-{now_ms}",
                "senderEmail": "system",
                "senderName": "Hệ Thống Q-Group",
                "isSystem": True,
                "timestamp": vn_hhmm_now(), "createdAt": utc_iso_now(),
                "text": f"⚙️ Trưởng nhóm {admin_name} đã cập nhật chế độ tham gia: **{policy_label}**"
            })
            target["messages"] = msgs

        _qg_mod().save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=collect_group_target_emails(target),
        )
        return {"status": "success", "group": target}
