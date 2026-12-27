# -*- coding: utf-8 -*-
"""Q-Group router facade preserving static-before-dynamic route order."""
from __future__ import annotations
import json, logging, os, re, shutil, sys, time, uuid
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
)
logger = logging.getLogger("document-service")
from .qgroups_helpers import (
    QGroupDisbandRequest, QGroupLeaveRequest, QGroupMemberAddRequest,
    QGroupMessageCreateRequest, QGroupPatchRequest, QGroupUpsertRequest,
    _caller_ctx, _dm_pair_key, _find_group, _is_direct_group, _is_group_member,
    _is_group_owner, _merge_group_non_destructive, _merge_messages_preserve,
    _normalize_members, _safe_group_preview,
)
from .qgroups_helpers import (MAX_CHAT_ATTACHMENT_BYTES, _VIDEO_COMPRESS_SEMS, _VIDEO_MIN_COMPRESS_BYTES, _get_video_compress_sem, _maybe_compress_video, _write_upload_chunk_sync)
from . import (qgroups_invitations as _inv, qgroups_media as _med, qgroups_membership as _mem, qgroups_messages as _msg, qgroups_reactions as _rx)
router = APIRouter()
router.include_router(_med.router)
router.include_router(_inv.router)

@router.get(
    "/qgroups",
    tags=["quanta_tool"],
    description="Lấy danh sách hội nhóm Q-Group và cuộc trò chuyện 1-1 của giảng viên.",
)
@router.get("/documents/qgroups")
def get_qgroups(
    email: Optional[str] = Query(None),
    query: Optional[str] = Query(None, description="Lọc theo tên nhóm hoặc đối tác"),
    limit: Optional[int] = Query(None, ge=1, le=200, description="Giới hạn số nhóm trả về"),
    include_messages: bool = Query(True, description="Có trả kèm lịch sử tin nhắn hay chỉ metadata nhóm"),
    request: Request = None,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    caller_role = str(user_info.get("role") or "").strip().lower()
    groups = load_server_qgroups()
    if is_admin:
        user_email = (email or "").strip().lower() or None
    else:
        user_email = caller_email
    filtered = groups
    if user_email:
        clean = user_email.strip().lower()
        filtered = [
            g for g in groups
            if (
                clean == (g.get("ownerEmail") or "").strip().lower()
                or clean == (g.get("directPartnerEmail") or "").strip().lower()
                or clean in [str(m).strip().lower() for m in g.get("members", [])]
            )
            and not (
                (bool(g.get("isStudyChannel")) or str(g.get("id") or "").strip().lower().startswith("sgrp-"))
                and caller_role in ("lecturer", "head_of_department", "admin", "super_admin")
                and clean != (g.get("ownerEmail") or "").strip().lower()
                and clean not in [str(m).strip().lower() for m in g.get("members", [])]
            )
        ]
    elif not is_admin:
        filtered = []

    kw = query.strip().lower() if isinstance(query, str) else ""
    limit_val = limit if (isinstance(limit, int) and not isinstance(limit, bool)) else None
    inc_msgs = bool(include_messages) if isinstance(include_messages, bool) else True
    if kw:
        filtered = [
            g for g in filtered
            if kw in str(g.get("name") or "").lower()
            or kw in str(g.get("directPartnerName") or "").lower()
            or kw in str(g.get("directPartnerEmail") or "").lower()
            or kw in str(g.get("ownerName") or "").lower()
            or kw in str(g.get("code") or "").lower()
        ]
    if limit_val is not None:
        filtered = filtered[:limit_val]

    # Luôn đồng bộ avatar mới nhất từ hệ thống (kể cả khi người dùng đổi hoặc gỡ ảnh đại diện)
    avatar_map = get_system_avatar_map()
    out_groups: List[Dict[str, Any]] = []
    for g in filtered:
        g_out = dict(g)
        if not g_out.get("isDirect"):
            norm_mems = _normalize_members(g_out.get("members"), g_out.get("ownerEmail"))
            g_out["members"] = norm_mems
            g_out["memberCount"] = len(norm_mems)
        msgs = g_out.get("messages") if isinstance(g_out.get("messages"), list) else []
        g_out["messageCount"] = len(msgs)
        if avatar_map:
            if g_out.get("isDirect"):
                p_email = (g_out.get("directPartnerEmail") or "").strip().lower()
                o_email = (g_out.get("ownerEmail") or "").strip().lower()
                if p_email in avatar_map:
                    g_out["directPartnerAvatarUrl"] = avatar_map[p_email]
                if o_email in avatar_map:
                    g_out["ownerAvatarUrl"] = avatar_map[o_email]
            if inc_msgs:
                for m in msgs:
                    s_email = (m.get("senderEmail") or "").strip().lower()
                    if s_email in avatar_map:
                        m["senderAvatarUrl"] = avatar_map[s_email]
        if not inc_msgs:
            g_out["messages"] = []
        out_groups.append(g_out)
    return out_groups


@router.post(
    "/qgroups",
    tags=["quanta_tool"],
    description="Tạo mới hoặc đồng bộ cập nhật thông tin hội nhóm Q-Group.",
)
@router.post("/documents/qgroups")
async def save_qgroups_endpoint(
    payload_in: Union[QGroupUpsertRequest, List[QGroupUpsertRequest]],
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    actor_email, is_admin = _caller_ctx(user_info)
    payload: Any = await coerce_router_payload(payload_in)
    with QGROUP_LOCK:
        current = load_server_qgroups()
        current_by_id = {str(g.get("id") or "").strip(): i for i, g in enumerate(current) if g.get("id")}
        current_by_dm = {_dm_pair_key(g): i for i, g in enumerate(current) if _dm_pair_key(g)}
        current_by_code = {
            str(g.get("code") or "").strip().upper(): i
            for i, g in enumerate(current)
            if not _is_direct_group(g) and str(g.get("code") or "").strip()
        }

        def _upsert_one(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
            gid = str(item.get("id") or "").strip()
            gcode = str(item.get("code") or "").strip().upper()
            item_is_direct = _is_direct_group(item)
            match_idx = current_by_id.get(gid) if gid else None
            if match_idx is not None and _is_direct_group(current[match_idx]) != item_is_direct:
                match_idx = None
            if match_idx is None and item_is_direct:
                dm_key = _dm_pair_key(item)
                if dm_key:
                    match_idx = current_by_dm.get(dm_key)
            if match_idx is None and (not item_is_direct) and gcode:
                cand_idx = current_by_code.get(gcode)
                if cand_idx is not None and not _is_direct_group(current[cand_idx]):
                    match_idx = cand_idx
            if match_idx is not None:
                existing_g = current[match_idx]
                if not is_admin and not _is_group_member(existing_g, actor_email):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Bạn không phải thành viên của nhóm này.",
                    )
                safe_item = dict(item)
                if not is_admin and not _is_group_owner(existing_g, actor_email):
                    # Non-owner member sync cannot overwrite ownership/policy/members
                    for restricted_k in ("ownerEmail", "joinPolicy", "isLocked", "members", "memberCount"):
                        safe_item.pop(restricted_k, None)
                merged = _merge_group_non_destructive(existing_g, safe_item)
                current[match_idx] = merged
                return merged
            else:
                item_copy = dict(item)
                if item_is_direct:
                    dm_participants = set(_normalize_members(
                        item_copy.get("members"),
                        item_copy.get("ownerEmail"),
                        item_copy.get("directPartnerEmail"),
                    ))
                    if not is_admin and actor_email not in dm_participants:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Không thể tạo hội thoại 1-1 thay cho tài khoản khác.",
                        )
                    owner = str(item_copy.get("ownerEmail") or actor_email).strip().lower()
                else:
                    owner = (
                        str(item_copy.get("ownerEmail") or actor_email).strip().lower()
                        if is_admin
                        else actor_email
                    )
                item_copy["ownerEmail"] = owner
                if not item_copy.get("name") and item_copy.get("groupName"):
                    item_copy["name"] = str(item_copy.get("groupName") or "").strip()
                raw_mems = item_copy.get("members")
                if isinstance(raw_mems, str):
                    item_copy["members"] = [m.strip().lower() for m in raw_mems.split(",") if m.strip()]
                if not item_is_direct:
                    item_copy["members"] = _normalize_members(item_copy.get("members"), owner)
                    item_copy["memberCount"] = len(item_copy["members"])
                    if "isDirect" not in item_copy:
                        item_copy["isDirect"] = False
                    if "isStudyChannel" not in item_copy:
                        item_copy["isStudyChannel"] = str(item_copy.get("id") or "").strip().lower().startswith("sgrp-")
                    if not str(item_copy.get("code") or "").strip():
                        item_copy["code"] = f"QG-{int(time.time() * 1000) % 1000000}"
                # Phòng mới tạo chỉ giữ lại tin nhắn hệ thống khởi tạo (không cho phép bơm tin nhắn chat qua POST /documents/qgroups)
                raw_msgs = item_copy.get("messages") if isinstance(item_copy.get("messages"), list) else []
                item_gid = gid or f"qg-{int(time.time() * 1000)}"
                item_copy["id"] = item_gid
                item_copy["messages"] = [
                    {**m, "groupId": item_gid}
                    for m in raw_msgs
                    if isinstance(m, dict) and bool(m.get("isSystem"))
                ]
                cleaned_item = enforce_group_kind_invariants(item_copy)
                new_idx = len(current)
                current.append(cleaned_item)
                current_by_id[str(cleaned_item.get("id") or "").strip()] = new_idx
                new_dm_key = _dm_pair_key(cleaned_item)
                if new_dm_key:
                    current_by_dm[new_dm_key] = new_idx
                elif (not _is_direct_group(cleaned_item)) and str(cleaned_item.get("code") or "").strip():
                    current_by_code[str(cleaned_item.get("code") or "").strip().upper()] = new_idx
                return cleaned_item

        if isinstance(payload, list):
            touched_targets: set[str] = set()
            touched_groups: List[Dict[str, Any]] = []
            for g in payload:
                if isinstance(g, dict):
                    saved_g = _upsert_one(g)
                    if saved_g is not None:
                        touched_groups.append(saved_g)
                        touched_targets.update(collect_group_target_emails(saved_g))
            save_server_qgroups(
                current,
                event_type="qgroup.updated",
                target_emails=sorted(touched_targets) if touched_targets else None,
                emit_event=bool(touched_targets),
            )
            return {"status": "success", "count": len(touched_groups), "data": touched_groups}
        elif isinstance(payload, dict):
            if "groups" in payload and isinstance(payload["groups"], list):
                touched_targets = set()
                touched_groups = []
                for g in payload["groups"]:
                    if isinstance(g, dict):
                        saved_g = _upsert_one(g)
                        if saved_g is not None:
                            touched_groups.append(saved_g)
                            touched_targets.update(collect_group_target_emails(saved_g))
                save_server_qgroups(
                    current,
                    event_type="qgroup.updated",
                    target_emails=sorted(touched_targets) if touched_targets else None,
                    emit_event=bool(touched_targets),
                )
                return {"status": "success", "count": len(touched_groups), "data": touched_groups}
            else:
                saved_g = _upsert_one(payload)
                if saved_g is not None:
                    targets = collect_group_target_emails(saved_g)
                    save_server_qgroups(
                        current,
                        event_type="qgroup.updated",
                        event_payload={"groupId": saved_g.get("id") or saved_g.get("code")},
                        target_emails=targets or None,
                        actor_email=saved_g.get("ownerEmail"),
                    )
                    return {"status": "success", "id": saved_g.get("id"), "group": saved_g, "data": [saved_g]}
    return {"status": "error", "message": "Invalid payload format"}


@router.delete("/qgroups/{group_id}")
@router.delete("/documents/qgroups/{group_id}")
def delete_qgroup_endpoint(
    group_id: str,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Xóa bỏ hoàn toàn một nhóm chat hoặc cuộc trò chuyện trực tiếp 1-1"""
    caller_email, is_admin = _caller_ctx(user_info)
    with QGROUP_LOCK:
        groups = load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            return {"status": "success", "message": f"Nhóm {group_id} không tồn tại", "remaining": len(groups)}
        if _is_direct_group(target):
            if not is_admin and not _is_group_member(target, caller_email):
                raise HTTPException(status_code=403, detail="Bạn không có quyền xóa cuộc trò chuyện này.")
        else:
            if not is_admin and not _is_group_owner(target, caller_email):
                raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền xóa nhóm.")
        target_id = str(target.get("id") or "").strip()
        cleaned = [g for g in groups if str(g.get("id") or "").strip() != target_id]
        save_server_qgroups(
            cleaned,
            event_type="qgroup.updated",
            event_payload={"groupId": target_id or group_id},
            target_emails=collect_group_target_emails(target),
        )
    return {"status": "success", "message": f"Đã xóa nhóm {group_id}", "remaining": len(cleaned)}


@router.patch(
    "/qgroups/{group_id}",
    tags=["quanta_tool"],
    description="Cập nhật thông tin hoặc danh sách thành viên/ghim của nhóm Q-Group.",
)
@router.patch("/documents/qgroups/{group_id}")
async def patch_qgroup(
    group_id: str,
    payload_in: QGroupPatchRequest,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    actor_email, is_admin = _caller_ctx(user_info)
    payload = await coerce_router_payload(payload_in)
    with QGROUP_LOCK:
        groups = load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target and payload.get("group") and isinstance(payload.get("group"), dict):
            target = {k: v for k, v in payload.get("group").items() if k != "messages"}
            target["ownerEmail"] = actor_email if not is_admin else str(target.get("ownerEmail") or actor_email).strip().lower()
            target["messages"] = []
            groups.insert(0, target)

        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, actor_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        owner_fields = ("members", "memberCount", "name", "description", "department", "joinPolicy", "pinnedBy", "mutedBy")
        if any(k in payload for k in owner_fields) and not is_admin and not _is_group_owner(target, actor_email):
            raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền chỉnh sửa cấu hình nhóm.")

        for key, value in payload.items():
            if key in ("members", "memberCount", "name", "description", "department", "joinPolicy"):
                target[key] = value
            elif key in ("muted", "pinned"):
                field_list = "mutedBy" if key == "muted" else "pinnedBy"
                cur_list = _normalize_members(target.get(field_list) or [])
                if bool(value) and actor_email not in cur_list:
                    cur_list.append(actor_email)
                elif not bool(value):
                    cur_list = [e for e in cur_list if e != actor_email]
                target[field_list] = cur_list
            elif key in ("pinnedBy", "mutedBy") and isinstance(value, list):
                target[key] = _normalize_members(value)

        now_ms = int(time.time() * 1000)
        target["updatedAt"] = now_ms
        save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=collect_group_target_emails(target),
        )
        return {"status": "success", "group": target}

from . import qgroups_helpers as _qg_helpers
_qg_helpers._QG_FACADE_MOD = sys.modules[__name__]
router.include_router(_msg.router)
router.include_router(_rx.router)
router.include_router(_mem.router)

# Backward-compatible handler re-exports for direct module imports/tests
from .qgroups_media import get_qgroup_attachment, upload_qgroup_attachment
from .qgroups_messages import (
    add_qgroup_message, clear_qgroup_messages_endpoint, delete_message_endpoint,
    edit_message_endpoint, mark_qgroup_read, recall_message_endpoint,
)
from .qgroups_reactions import (
    disband_qgroup, leave_qgroup, pin_message_endpoint,
    toggle_message_reaction_endpoint, update_qgroup_settings,
)
from .qgroups_membership import (
    add_qgroup_member, join_qgroup_by_code, kick_qgroup_member,
    preview_qgroup_invite, respond_join_request, transfer_qgroup_owner,
)
from .qgroups_invitations import (
    create_qgroup_invitation, delete_qgroup_invitation, get_dashboard_summary,
    get_qgroup_invitations, respond_qgroup_invitation,
)
