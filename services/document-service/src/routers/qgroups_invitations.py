# -*- coding: utf-8 -*-
"""Q-Group dashboard summary and invitations routes."""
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

@router.get("/dashboard/summary")
@router.get(
    "/documents/dashboard/summary",
    tags=["quanta_tool"],
    description="Lấy số liệu tổng quan bảng điều khiển giáo trình của giảng viên và tài liệu dùng chung.",
)
def get_dashboard_summary(
    user_id: Optional[str] = Query(None),
    current_user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    target_uid = user_id or (
        (current_user_info.get("id") or current_user_info.get("user_id") or current_user_info.get("sub"))
        if current_user_info
        else None
    )
    my_docs_count = 0
    if target_uid:
        target_uids = [target_uid]
        if target_uid in ["usr-lec-001", "usr-lec-003", "lec-001"]:
            target_uids = ["usr-lec-001", "usr-lec-003", "lec-001"]
        my_docs_count = db.query(DocumentDB).filter(DocumentDB.user_id.in_(target_uids)).count()
    shared_docs = db.query(DocumentDB).filter(DocumentDB.is_shared == 1).all()

    return {
        "status": "success",
        "data": {
            "stats": {
                "textbooksIndexed": my_docs_count,
                "totalShared": len(shared_docs)
            },
            "sharedDocuments": [
                {
                    "id": d.id,
                    "name": d.name,
                    "totalPages": d.total_pages or 100,
                    "uploadedAt": d.created_at.strftime("%d/%m/%Y") if d.created_at else "Hôm nay",
                    "subject": "Khoa Chuyên Ngành"
                }
                for d in shared_docs
            ]
        }
    }


@router.get("/qgroups/invitations")
@router.get("/documents/qgroups/invitations")
def get_qgroup_invitations(
    email: Optional[str] = None,
    type: Optional[str] = None,
    role: Optional[str] = None,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    invs = _qg_mod().load_server_invitations()
    query_type = type or role or "received"
    eff_email = ((email or "").strip().lower() or None) if is_admin else caller_email
    if eff_email:
        clean_email = eff_email.strip().lower()
        if query_type == "sent":
            invs = [
                i for i in invs
                if i.get("inviterEmail", "").strip().lower() == clean_email
            ]
        elif query_type == "all":
            invs = [
                i for i in invs
                if i.get("targetEmail", "").strip().lower() == clean_email or
                   i.get("inviterEmail", "").strip().lower() == clean_email
            ]
        else:
            invs = [
                i for i in invs
                if i.get("targetEmail", "").strip().lower() == clean_email or
                   i.get("targetEmail", "").strip().lower().replace("@gmai.com", "@gmail.com") == clean_email or
                   clean_email.replace("@gmai.com", "@gmail.com") in i.get("targetEmail", "").strip().lower()
            ]
    return invs


@router.post("/qgroups/invitations")
@router.post("/documents/qgroups/invitations")
async def create_qgroup_invitation(
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    inv_gid = str(payload.get("groupId") or "").strip()
    if inv_gid and not is_admin:
        groups = _qg_mod().load_server_qgroups()
        grp = _find_group(groups, inv_gid)
        if grp and not _is_group_member(grp, caller_email):
            raise HTTPException(status_code=403, detail="Bạn không có quyền gửi lời mời vào nhóm này.")
    payload["inviterEmail"] = caller_email if not is_admin else str(payload.get("inviterEmail") or caller_email).strip().lower()
    payload.setdefault("id", f"inv-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}")
    invs = _qg_mod().load_server_invitations()
    target_email = payload.get("targetEmail", "").strip()
    if target_email.endswith("@gmai.com"):
        target_email = target_email.replace("@gmai.com", "@gmail.com")
        payload["targetEmail"] = target_email

    invs = [i for i in invs if not (i.get("groupId") == payload.get("groupId") and i.get("targetEmail", "").lower() == target_email.lower())]
    invs.insert(0, payload)
    _qg_mod().save_server_invitations(
        invs,
        event_payload={"action": "created", "invitation": payload},
        target_emails=[payload.get("inviterEmail"), target_email],
        actor_email=payload.get("inviterEmail"),
    )
    return {"status": "success", "invitation": payload}


@router.delete("/qgroups/invitations/{inv_id}")
@router.delete("/documents/qgroups/invitations/{inv_id}")
def delete_qgroup_invitation(
    inv_id: str,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Thu hồi lời mời tham gia nhóm Q-Group (chỉ người mời, chủ nhóm hoặc Admin)."""
    caller_email, is_admin = _caller_ctx(user_info)
    invs = _qg_mod().load_server_invitations()
    target_inv = next((i for i in invs if str(i.get("id")) == str(inv_id)), None)
    if not target_inv:
        raise HTTPException(status_code=404, detail="Không tìm thấy lời mời nhóm")
    inviter_email = str(target_inv.get("inviterEmail") or "").strip().lower()
    target_email = str(target_inv.get("targetEmail") or "").strip().lower()
    allowed = is_admin or caller_email == inviter_email
    if not allowed:
        groups = _qg_mod().load_server_qgroups()
        grp = _find_group(groups, str(target_inv.get("groupId") or "").strip())
        if grp and _is_group_owner(grp, caller_email):
            allowed = True
    if not allowed:
        raise HTTPException(status_code=403, detail="Chỉ người gửi lời mời hoặc Trưởng nhóm mới có quyền thu hồi.")
    remaining = [i for i in invs if str(i.get("id")) != str(inv_id)]
    _qg_mod().save_server_invitations(
        remaining,
        event_payload={"action": "revoked", "invitation": target_inv},
        target_emails=[inviter_email, target_email],
        actor_email=caller_email,
    )
    return {"status": "success", "deletedId": inv_id, "message": "Đã thu hồi lời mời tham gia nhóm."}


@router.post("/qgroups/invitations/{inv_id}/respond")
@router.post("/documents/qgroups/invitations/{inv_id}/respond")
async def respond_qgroup_invitation(
    inv_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    action = payload.get("action")
    user_name = payload.get("userName") or "Giảng viên"

    invs = _qg_mod().load_server_invitations()
    target_inv = next((i for i in invs if i.get("id") == inv_id), None)
    if not target_inv:
        raise HTTPException(status_code=404, detail="Invitation not found")
    target_email = str(target_inv.get("targetEmail") or "").strip().lower()
    if not is_admin and caller_email != target_email:
        raise HTTPException(status_code=403, detail="Chỉ người nhận lời mời mới có quyền phản hồi.")
    user_email = target_email if is_admin else caller_email

    target_inv["status"] = "accepted" if action == "accept" else "rejected"
    _qg_mod().save_server_invitations(
        invs,
        event_payload={"action": target_inv["status"], "invitation": target_inv},
        target_emails=[target_inv.get("inviterEmail"), target_inv.get("targetEmail"), user_email],
        actor_email=user_email,
    )

    if action == "accept":
        with QGROUP_LOCK:
            groups = _qg_mod().load_server_qgroups()
            inv_gid = str(target_inv.get("groupId") or "").strip()
            inv_code = str(target_inv.get("groupCode") or "").strip().upper()
            target_group = _find_group(groups, inv_gid) or (_find_group(groups, inv_code) if inv_code else None)
            if target_group:
                eff_email = (user_email or target_inv.get("targetEmail") or "").strip().lower()
                members = _normalize_members(target_group.get("members"), target_group.get("ownerEmail"), eff_email)
                target_group["members"] = members
                target_group["memberCount"] = len(members)
                now_ms = int(time.time() * 1000)
                target_group["updatedAt"] = now_ms
                msgs = target_group.get("messages", [])
                inviter_name = target_inv.get("inviterName") or "Trưởng nhóm"
                msgs.append({
                    "id": f"msg-{now_ms}",
                    "senderEmail": "system",
                    "senderName": "Hệ Thống Q-Group",
                    "isSystem": True,
                    "timestamp": vn_hhmm_now(),
                    "createdAt": utc_iso_now(),
                    "text": f"🎉 {user_name} ({eff_email}) đã chấp nhận lời mời của {inviter_name} và chính thức tham gia kênh #{target_group.get('name', 'kênh')}!"
                })
                target_group["messages"] = msgs
                _qg_mod().save_server_qgroups(
                    groups,
                    event_type="qgroup.updated",
                    event_payload={"groupId": target_group.get("id")},
                    target_emails=collect_group_target_emails(target_group),
                    actor_email=eff_email,
                )

    return {"status": "success", "invitation": target_inv}
