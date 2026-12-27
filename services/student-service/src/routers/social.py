"""Isolated 1-1 contacts & direct messages router inside student-service."""

import json
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from ..auth import require_actor
from ..database import get_db
from ..models import (
    StudentContactDB,
    StudentDirectMessageDB,
    StudyGroupDB,
    StudyGroupMemberDB,
)

router = APIRouter(tags=["StudentSocial"])
_friends_router = APIRouter(prefix="/student/social", tags=["StudentSocial"])


from .social_helpers import (
    DirectMessageEditPayload,
    DirectMessagePayload,
    DirectMessageReactPayload,
    FriendRequestPayload,
    FriendRespondPayload,
    _MAX_UPLOAD_BYTES,
    _STUDENT_DATA_DIR,
    _STUDENT_UPLOAD_DIR,
    _emit_dm_realtime,
    _is_admin_like,
    _make_pair_key,
    _safe_json,
    _serialize_dm,
    _share_approved_study_group,
    _to_vn_hhmm,
    _to_vn_iso,
    _utc_now,
)
from .social_dm import (
    clear_student_dm_history,
    delete_student_dm_message,
    download_student_chat_attachment,
    edit_student_dm_message,
    list_student_dm_messages,
    pin_student_dm_message,
    react_student_dm_message,
    router as _dm_router,
    send_student_dm_message,
    upload_student_chat_attachment,
)



@_friends_router.get("/directory")
def get_student_peer_directory(
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    """Lấy danh sách Giảng viên & bạn cùng lớp thuộc các Kênh học tập mà người dùng đang tham gia."""
    my_email = (actor.get("email") or "").strip().lower()
    if not my_email:
        raise HTTPException(status_code=401, detail="Yêu cầu đăng nhập.")

    my_member_rows = db.execute(
        select(StudyGroupMemberDB).filter_by(student_email=my_email, status="approved")
    ).scalars().all()
    joined_group_ids = {m.group_id for m in my_member_rows}
    own_groups = db.execute(select(StudyGroupDB).filter_by(lecturer_email=my_email)).scalars().all()
    joined_group_ids.update(g.id for g in own_groups)

    peers_map: Dict[str, Dict[str, str]] = {}
    if joined_group_ids:
        groups = db.execute(select(StudyGroupDB).filter(StudyGroupDB.id.in_(list(joined_group_ids)))).scalars().all()
        for grp in groups:
            lec_em = (grp.lecturer_email or "").strip().lower()
            if lec_em and lec_em != my_email and not _is_admin_like(lec_em, grp.lecturer_name):
                peers_map[lec_em] = {
                    "email": lec_em,
                    "name": grp.lecturer_name or lec_em.split("@")[0],
                    "title": "Giảng viên",
                    "dept": grp.subject or "Lớp học tập",
                    "groupName": grp.name,
                    "role": "lecturer",
                }
            mems = db.execute(
                select(StudyGroupMemberDB).filter_by(group_id=grp.id, status="approved")
            ).scalars().all()
            for mem in mems:
                mem_em = (mem.student_email or "").strip().lower()
                if mem_em and mem_em != my_email and mem_em not in peers_map and not _is_admin_like(mem_em, mem.student_name):
                    is_co_lec = (getattr(mem, "member_role", "student") or "student") == "co_lecturer"
                    peers_map[mem_em] = {
                        "email": mem_em,
                        "name": mem.student_name or mem_em.split("@")[0],
                        "title": "Giảng viên" if is_co_lec else "Sinh viên",
                        "dept": grp.subject or "Lớp học tập",
                        "groupName": grp.name,
                        "role": "lecturer" if is_co_lec else "student",
                    }

    peers = sorted(peers_map.values(), key=lambda x: (x["name"] or x["email"]).lower())
    return {"status": "success", "peers": peers}


@_friends_router.get("/overview")
def get_student_social_overview(
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    """Lấy danh bạ DM 1-1, lời mời kết bạn nhận được và lời mời đã gửi trong student-service."""
    my_email = (actor.get("email") or "").strip().lower()
    if not my_email:
        raise HTTPException(status_code=401, detail="Yêu cầu đăng nhập.")

    rows = db.execute(
        select(StudentContactDB)
        .filter(or_(StudentContactDB.requester_email == my_email, StudentContactDB.target_email == my_email))
        .order_by(desc(StudentContactDB.updated_at))
    ).scalars().all()

    contacts: List[Dict[str, Any]] = []
    friend_requests: List[Dict[str, Any]] = []
    sent_requests: List[Dict[str, Any]] = []

    for row in rows:
        is_req = row.requester_email.lower() == my_email
        partner_email = (row.target_email if is_req else row.requester_email).strip().lower()
        partner_name = (row.target_name if is_req else row.requester_name) or partner_email.split("@")[0]
        partner_title = (row.target_title if is_req else row.requester_title) or "Sinh viên"
        partner_avatar = (row.target_avatar_url if is_req else row.requester_avatar_url) or ""

        if row.status in ("accepted", "unfriended"):
            is_unfriended = row.status == "unfriended"
            last_msg = db.execute(
                select(StudentDirectMessageDB)
                .filter_by(pair_key=row.pair_key)
                .order_by(desc(StudentDirectMessageDB.created_at))
                .limit(1)
            ).scalar_one_or_none()
            unread_count = db.execute(
                select(StudentDirectMessageDB)
                .filter_by(pair_key=row.pair_key, recipient_email=my_email, is_read=False)
            ).scalars().all()

            contacts.append({
                "id": f"sdm-{row.id}",
                "contactId": row.id,
                "pairKey": row.pair_key,
                "partnerEmail": partner_email,
                "partnerName": partner_name,
                "partnerTitle": partner_title,
                "partnerAvatarUrl": partner_avatar,
                "isUnfriended": is_unfriended,
                "lastMessage": (last_msg.text if last_msg and last_msg.text else (f"📎 {((_safe_json(last_msg.attachment_json, {}) or {}).get('name') or 'Tệp đính kèm')}" if last_msg and last_msg.attachment_json else "Bắt đầu cuộc trò chuyện")),
                "lastTimestamp": _to_vn_hhmm(last_msg.created_at) if last_msg else _to_vn_hhmm(row.updated_at),
                "lastCreatedAt": _to_vn_iso(last_msg.created_at) if last_msg else _to_vn_iso(row.updated_at),
                "unreadCount": len(unread_count),
            })
        elif row.status == "pending":
            if is_req:
                sent_requests.append({
                    "id": row.id,
                    "receiverEmail": partner_email,
                    "receiverName": partner_name,
                    "receiverTitle": partner_title,
                    "receiverAvatarUrl": partner_avatar,
                    "timestamp": _to_vn_iso(row.created_at) or "",
                })
            else:
                friend_requests.append({
                    "id": row.id,
                    "senderEmail": partner_email,
                    "senderName": partner_name,
                    "senderTitle": partner_title,
                    "senderAvatarUrl": partner_avatar,
                    "timestamp": _to_vn_iso(row.created_at) or "",
                })

    return {
        "status": "success",
        "contacts": contacts,
        "friendRequests": friend_requests,
        "sentFriendRequests": sent_requests,
    }


@_friends_router.post("/friends/request")
def send_student_friend_request(
    req: FriendRequestPayload,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    target_email = (req.target_email or "").strip().lower()
    if not my_email:
        raise HTTPException(status_code=401, detail="Yêu cầu đăng nhập.")
    if not target_email or "@" not in target_email:
        raise HTTPException(status_code=400, detail="Email người nhận không hợp lệ.")
    if target_email == my_email:
        raise HTTPException(status_code=400, detail="Không thể tự gửi lời mời kết bạn cho chính mình.")
    if _is_admin_like(target_email, req.target_name or "", req.target_title or ""):
        raise HTTPException(status_code=403, detail="Không thể gửi kết nối trực tiếp tới tài khoản Quản trị.")

    pair_key = _make_pair_key(my_email, target_email)
    existing = db.execute(select(StudentContactDB).filter_by(pair_key=pair_key)).scalar_one_or_none()
    if existing:
        if existing.status == "accepted":
            return {"status": "already_friends", "contactId": existing.id, "pairKey": pair_key}
        if existing.status == "unfriended":
            existing.requester_email = my_email
            existing.requester_name = (req.sender_name or actor.get("name") or my_email.split("@")[0]).strip()
            existing.requester_title = (req.sender_title or ("Giảng viên" if (actor.get("role") or "").lower() in ("lecturer", "hod") else "Sinh viên")).strip()
            existing.requester_avatar_url = (req.sender_avatar_url or "").strip()
            existing.target_email = target_email
            existing.target_name = (req.target_name or target_email.split("@")[0]).strip()
            existing.target_title = (req.target_title or "Sinh viên").strip()
            existing.target_avatar_url = (req.target_avatar_url or "").strip()
            existing.status = "pending"
            existing.updated_at = _utc_now()
            db.commit()
            _emit_dm_realtime([my_email, target_email], actor_email=my_email)
            return {"status": "success", "contactId": existing.id, "pairKey": pair_key}
        if existing.requester_email.lower() == target_email:
            # Người kia đã gửi lời mời trước -> tự động chấp nhận luôn
            existing.status = "accepted"
            existing.updated_at = _utc_now()
            db.commit()
            _emit_dm_realtime([my_email, target_email], actor_email=my_email)
            return {"status": "accepted", "contactId": existing.id, "pairKey": pair_key}
        return {"status": "already_pending", "contactId": existing.id, "pairKey": pair_key}

    new_row = StudentContactDB(
        id=f"sc-{uuid.uuid4().hex[:12]}",
        pair_key=pair_key,
        requester_email=my_email,
        requester_name=(req.sender_name or actor.get("name") or my_email.split("@")[0]).strip(),
        requester_title=(req.sender_title or ("Giảng viên" if (actor.get("role") or "").lower() in ("lecturer", "hod") else "Sinh viên")).strip(),
        requester_avatar_url=(req.sender_avatar_url or "").strip(),
        target_email=target_email,
        target_name=(req.target_name or target_email.split("@")[0]).strip(),
        target_title=(req.target_title or "Sinh viên").strip(),
        target_avatar_url=(req.target_avatar_url or "").strip(),
        status="pending",
    )
    db.add(new_row)
    db.commit()
    _emit_dm_realtime([my_email, target_email], actor_email=my_email)
    return {"status": "success", "contactId": new_row.id, "pairKey": pair_key}


@_friends_router.post("/friends/respond")
def respond_student_friend_request(
    req: FriendRespondPayload,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    row = db.execute(select(StudentContactDB).filter_by(id=req.request_id)).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy lời mời kết bạn.")
    if row.target_email.lower() != my_email:
        raise HTTPException(status_code=403, detail="Bạn không có quyền xử lý lời mời này.")

    action = (req.action or "").strip().lower()
    other_email = row.requester_email.lower()
    if action == "accept":
        row.status = "accepted"
        row.updated_at = _utc_now()
        db.commit()
        _emit_dm_realtime([my_email, other_email], actor_email=my_email)
        return {"status": "accepted", "pairKey": row.pair_key}
    db.delete(row)
    db.commit()
    _emit_dm_realtime([my_email, other_email], actor_email=my_email)
    return {"status": "rejected"}


@_friends_router.delete("/friends/request/{request_id}")
def cancel_sent_student_friend_request(
    request_id: str,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    row = db.execute(select(StudentContactDB).filter_by(id=request_id)).scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Không tìm thấy lời mời đã gửi.")
    if row.requester_email.lower() != my_email:
        raise HTTPException(status_code=403, detail="Bạn chỉ có thể thu hồi lời mời do mình gửi.")
    other_email = row.target_email.lower()
    db.delete(row)
    db.commit()
    _emit_dm_realtime([my_email, other_email], actor_email=my_email)
    return {"status": "cancelled"}


@_friends_router.delete("/friends/{partner_email}")
def remove_student_friend(
    partner_email: str,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    pair_key = _make_pair_key(my_email, clean_partner)
    row = db.execute(select(StudentContactDB).filter_by(pair_key=pair_key)).scalar_one_or_none()
    if row:
        # Soft-unfriend: giữ lại lịch sử tin nhắn DM và gắn cờ unfriended
        row.status = "unfriended"
        row.updated_at = _utc_now()
        db.commit()
        _emit_dm_realtime([my_email, clean_partner], actor_email=my_email)
    return {"status": "removed", "isUnfriended": True}

router.include_router(_friends_router)
router.include_router(_dm_router)
