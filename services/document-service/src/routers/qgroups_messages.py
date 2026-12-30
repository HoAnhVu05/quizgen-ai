# -*- coding: utf-8 -*-
"""Q-Group message creation, edit, recall, delete, and clear routes."""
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

@router.post(
    "/qgroups/{group_id}/messages",
    tags=["quanta_tool"],
    description="Gửi tin nhắn mới vào nhóm Q-Group hoặc phòng trò chuyện 1-1.",
)
@router.post("/documents/qgroups/{group_id}/messages")
async def add_qgroup_message(
    group_id: str,
    payload_in: QGroupMessageCreateRequest,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    msg = await coerce_router_payload(payload_in)
    msg_id = str(msg.get("id") or "").strip()

    req_sender = str(msg.get("senderEmail") or "").strip().lower()
    req_is_sys = bool(msg.get("isSystem"))
    if not is_admin:
        if req_is_sys or req_sender == "system":
            raise HTTPException(status_code=403, detail="Không được giả mạo tin nhắn hệ thống.")
        if req_sender and req_sender != caller_email:
            raise HTTPException(status_code=403, detail="Không thể gửi tin nhắn thay cho tài khoản khác.")
        msg["senderEmail"] = caller_email
        msg["isSystem"] = False
        msg["senderRole"] = str(user_info.get("role") or "lecturer")
    else:
        if not req_sender:
            msg["senderEmail"] = caller_email

    # Bổ sung senderAvatarUrl tự động từ hệ thống nếu chưa có
    if not msg.get("senderAvatarUrl") and msg.get("senderEmail"):
        avatar_map = _qg_mod().get_system_avatar_map()
        s_email = str(msg.get("senderEmail")).strip().lower()
        if s_email in avatar_map:
            msg["senderAvatarUrl"] = avatar_map[s_email]

    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        now_ms = int(time.time() * 1000)
        g = _find_group(groups, group_id, allow_code_fallback=False)
        if g:
            if g.get("isLocked") and not is_admin:
                raise HTTPException(status_code=403, detail="Nhóm này đang bị Quản trị viên tạm khóa nhắn tin.")
            s_em = str(msg.get("senderEmail") or "").strip().lower()
            is_sys = bool(msg.get("isSystem"))
            if not (is_admin and is_sys and s_em == "system"):
                if _is_direct_group(g):
                    if not is_admin and not _is_group_member(g, s_em):
                        raise HTTPException(status_code=403, detail="Chỉ 2 người trong cuộc trò chuyện 1-1 mới được phép gửi tin nhắn.")
                else:
                    if not is_admin and not _is_group_member(g, s_em):
                        raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
            if "messages" not in g or not isinstance(g["messages"], list):
                g["messages"] = []
            # Chống trùng lặp tin nhắn nếu msg_id đã tồn tại
            if msg_id and any(str(m.get("id")) == msg_id for m in g["messages"]):
                return {"status": "success", "message": msg, "duplicate": True}
            canonical_gid = str(g.get("id") or group_id).strip()
            msg.pop("roomId", None)
            msg["groupId"] = canonical_gid
            if not msg.get("createdAt"):
                msg["createdAt"] = utc_iso_now()
            if not msg.get("timestamp"):
                msg["timestamp"] = vn_hhmm_now()
            g["messages"].append(msg)
            g["updatedAt"] = now_ms
            _qg_mod().save_server_qgroups(
                groups,
                event_type="qgroup.message",
                event_payload={
                    "groupId": canonical_gid,
                    "groupName": g.get("name") or "",
                    "isDirect": bool(g.get("isDirect")),
                    "message": msg,
                },
                target_emails=collect_group_target_emails(g),
                actor_email=msg.get("senderEmail"),
            )
            return {"status": "success", "message": msg}
    raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tương ứng")


@router.post("/qgroups/{group_id}/read")
@router.post("/documents/qgroups/{group_id}/read")
async def mark_qgroup_read(
    group_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    user_email = caller_email
    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        changed = False
        target_group = _find_group(groups, group_id)
        if not target_group:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm hoặc cuộc trò chuyện")
        if not is_admin and not _is_group_member(target_group, user_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        for m in target_group.get("messages", []):
            read_by = m.get("readBy", [])
            if not isinstance(read_by, list):
                read_by = []
            if user_email not in [str(r).strip().lower() for r in read_by]:
                read_by.append(user_email)
                m["readBy"] = read_by
                changed = True
        if changed and target_group:
            _qg_mod().save_server_qgroups(
                groups,
                event_type="qgroup.read",
                event_payload={"groupId": target_group.get("id") or group_id, "userEmail": user_email},
                target_emails=collect_group_target_emails(target_group),
                actor_email=user_email,
            )
    return {"status": "success", "changed": changed}


@router.post("/qgroups/{group_id}/messages/{message_id}/recall")
@router.post("/documents/qgroups/{group_id}/messages/{message_id}/recall")
async def recall_message_endpoint(
    group_id: str,
    message_id: str,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Thu hồi tin nhắn với mọi người trên máy chủ (gỡ sạch cả văn bản lẫn tệp đính kèm)."""
    caller_email, is_admin = _caller_ctx(user_info)
    import re as _re
    base_msg_id = _re.sub(r"-att-\d+$", "", str(message_id or ""))
    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        changed = False
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, caller_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        if target:
            for m in target.get("messages", []):
                cur_id = str(m.get("id") or "")
                if cur_id == str(message_id) or (base_msg_id and cur_id == base_msg_id):
                    msg_sender = str(m.get("senderEmail") or "").strip().lower()
                    if not is_admin and caller_email != msg_sender and not _is_group_owner(target, caller_email):
                        raise HTTPException(status_code=403, detail="Chỉ người gửi hoặc Trưởng nhóm mới được thu hồi tin nhắn.")
                    m["isRecalled"] = True
                    m["text"] = "Tin nhắn đã được thu hồi"
                    m["attachment"] = None
                    m["attachments"] = []
                    m["sharedPost"] = None
                    m["reactions"] = {}
                    m["isPinned"] = False
                    changed = True
                    break
        if changed and target:
            _qg_mod().save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
            )
            return {"status": "success", "message": "Đã thu hồi tin nhắn"}
    return {"status": "error", "message": "Không tìm thấy tin nhắn"}


@router.delete(
    "/qgroups/{group_id}/messages",
    tags=["quanta_tool"],
    description="Xóa toàn bộ lịch sử tin nhắn trong một nhóm Q-Group hoặc cuộc trò chuyện 1-1.",
)
@router.delete("/documents/qgroups/{group_id}/messages")
def clear_qgroup_messages_endpoint(
    group_id: str,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Xóa toàn bộ tin nhắn trong cuộc trò chuyện Q-Group mà vẫn giữ lại kênh/bạn bè."""
    actor, is_admin = _caller_ctx(user_info)
    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm hoặc cuộc trò chuyện")
        if _is_direct_group(target):
            if not is_admin and not _is_group_member(target, actor):
                raise HTTPException(status_code=403, detail="Bạn không có quyền xóa tin nhắn cuộc trò chuyện này.")
        else:
            if not is_admin and not _is_group_owner(target, actor):
                raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền xóa toàn bộ tin nhắn nhóm.")
        cleared_count = len(target.get("messages") or [])
        target["messages"] = []
        target["updatedAt"] = int(time.time() * 1000)
        _qg_mod().save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=collect_group_target_emails(target),
            actor_email=actor or None,
        )
        return {
            "status": "success",
            "groupId": target.get("id") or group_id,
            "clearedCount": cleared_count,
            "message": f"Đã xóa {cleared_count} tin nhắn trong cuộc trò chuyện.",
        }


@router.delete("/qgroups/{group_id}/messages/{message_id}")
@router.delete("/documents/qgroups/{group_id}/messages/{message_id}")
def delete_message_endpoint(
    group_id: str,
    message_id: str,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Xóa tin nhắn vĩnh viễn khỏi máy chủ"""
    caller_email, is_admin = _caller_ctx(user_info)
    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        changed = False
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, caller_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        if target:
            target_msg = next((m for m in target.get("messages", []) if str(m.get("id")) == str(message_id)), None)
            if target_msg is not None:
                msg_sender = str(target_msg.get("senderEmail") or "").strip().lower()
                if not is_admin and caller_email != msg_sender and not _is_group_owner(target, caller_email):
                    raise HTTPException(status_code=403, detail="Chỉ người gửi hoặc Trưởng nhóm mới được xóa tin nhắn.")
                target["messages"] = [m for m in target.get("messages", []) if str(m.get("id")) != str(message_id)]
                changed = True
        if changed and target:
            _qg_mod().save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
            )
            return {"status": "success", "message": "Đã xóa tin nhắn"}
    return {"status": "error", "message": "Không tìm thấy tin nhắn"}


@router.patch("/qgroups/{group_id}/messages/{message_id}")
@router.patch("/documents/qgroups/{group_id}/messages/{message_id}")
async def edit_message_endpoint(
    group_id: str,
    message_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Cập nhật nội dung hoặc danh sách tệp đính kèm tin nhắn vào CSDL máy chủ"""
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    new_text = payload.get("text")
    attachments = payload.get("attachments")
    with QGROUP_LOCK:
        groups = _qg_mod().load_server_qgroups()
        changed = False
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, caller_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        if target:
            for m in target.get("messages", []):
                if str(m.get("id")) == str(message_id):
                    msg_sender = str(m.get("senderEmail") or "").strip().lower()
                    if not is_admin and caller_email != msg_sender:
                        raise HTTPException(status_code=403, detail="Chỉ người gửi mới được chỉnh sửa tin nhắn.")
                    if new_text is not None:
                        m["text"] = str(new_text).strip()
                        m["isEdited"] = True
                    if attachments is not None:
                        m["attachments"] = attachments
                        m["attachment"] = attachments[0] if len(attachments) > 0 else None
                    changed = True
                    break
        if changed and target:
            _qg_mod().save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
            )
            return {"status": "success", "message": "Đã cập nhật tin nhắn"}
    return {"status": "error", "message": "Không tìm thấy tin nhắn"}
