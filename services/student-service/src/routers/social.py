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

router = APIRouter(prefix="/student/social", tags=["StudentSocial"])

_STUDENT_DATA_DIR = (
    Path("/app/data")
    if os.path.isdir("/app/data")
    else Path(__file__).resolve().parent.parent.parent / "data"
)
_STUDENT_UPLOAD_DIR = _STUDENT_DATA_DIR / "student_uploads"
_MAX_UPLOAD_BYTES = 15 * 1024 * 1024


def _utc_now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _to_vn_iso(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def _to_vn_hhmm(dt: Optional[datetime]) -> str:
    if not dt:
        return ""
    try:
        return (dt + timedelta(hours=7)).strftime("%H:%M")
    except Exception:
        return ""


def _make_pair_key(email_a: str, email_b: str) -> str:
    clean_a = (email_a or "").strip().lower()
    clean_b = (email_b or "").strip().lower()
    ordered = sorted([clean_a, clean_b])
    return f"{ordered[0]}::{ordered[1]}"


def _safe_json(raw: Optional[str], fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _emit_dm_realtime(emails: List[str], actor_email: Optional[str] = None, extra: Optional[Dict[str, Any]] = None) -> None:
    try:
        import os as _os
        import sys as _sys
        _repo_root = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "..", ".."))
        if _repo_root not in _sys.path:
            _sys.path.insert(0, _repo_root)
        from shared.realtime_events import publish_realtime_event

        targets = sorted({(e or "").strip().lower() for e in emails if (e or "").strip()})
        if not targets:
            return
        payload = {"scope": "student_dm"}
        if extra:
            payload.update(extra)
        publish_realtime_event(
            event_type="qgroup.updated",
            payload=payload,
            target_emails=targets,
            actor_email=actor_email,
        )
    except Exception:
        pass


def _is_admin_like(email: str, name: str = "", title: str = "") -> bool:
    em = (email or "").strip().lower()
    nm = (name or "").strip().lower()
    tt = (title or "").strip().lower()
    return (
        em in ("admin@quizgen.local", "quizgen.ai.team@gmail.com")
        or em.startswith("admin@")
        or "quản trị hệ thống" in tt
        or "admin ban quản trị" in nm
    )


def _share_approved_study_group(email_a: str, email_b: str, db: Session) -> Optional[str]:
    """Kiểm tra 2 tài khoản có cùng nằm trong 1 lớp học tập hợp lệ (GV + SV hoặc bạn cùng lớp)."""
    a = email_a.strip().lower()
    b = email_b.strip().lower()
    if not a or not b or a == b:
        return None
    all_groups = db.execute(select(StudyGroupDB)).scalars().all()
    for grp in all_groups:
        members = db.execute(
            select(StudyGroupMemberDB).filter_by(group_id=grp.id, status="approved")
        ).scalars().all()
        participants = {(grp.lecturer_email or "").strip().lower()}
        participants.update((m.student_email or "").strip().lower() for m in members)
        participants.discard("")
        if a in participants and b in participants:
            return grp.name
    return None


def _serialize_dm(m: StudentDirectMessageDB) -> Dict[str, Any]:
    return {
        "id": m.id,
        "pairKey": m.pair_key,
        "senderEmail": m.sender_email,
        "senderName": m.sender_name or m.sender_email.split("@")[0],
        "senderTitle": m.sender_title or "Sinh viên",
        "senderAvatarUrl": m.sender_avatar_url or "",
        "recipientEmail": m.recipient_email,
        "text": m.text or "",
        "attachment": _safe_json(m.attachment_json, None),
        "reactions": _safe_json(m.reactions_json, {}) or {},
        "replyTo": _safe_json(m.reply_to_json, None),
        "isPinned": bool(m.is_pinned),
        "isEdited": bool(m.is_edited),
        "isRead": bool(m.is_read),
        "timestamp": _to_vn_hhmm(m.created_at),
        "createdAt": _to_vn_iso(m.created_at),
    }


class FriendRequestPayload(BaseModel):
    target_email: str
    target_name: Optional[str] = ""
    target_title: Optional[str] = ""
    target_avatar_url: Optional[str] = ""
    sender_name: Optional[str] = ""
    sender_title: Optional[str] = ""
    sender_avatar_url: Optional[str] = ""


class FriendRespondPayload(BaseModel):
    request_id: str
    action: str  # accept | reject


class DirectMessagePayload(BaseModel):
    text: Optional[str] = ""
    sender_name: Optional[str] = ""
    sender_title: Optional[str] = ""
    sender_avatar_url: Optional[str] = ""
    partner_name: Optional[str] = ""
    partner_title: Optional[str] = ""
    partner_avatar_url: Optional[str] = ""
    attachment: Optional[Dict[str, Any]] = None
    reply_to: Optional[Dict[str, Any]] = None


class DirectMessageEditPayload(BaseModel):
    text: str


class DirectMessageReactPayload(BaseModel):
    emoji: str


@router.get("/directory")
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


@router.get("/overview")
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


@router.post("/friends/request")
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


@router.post("/friends/respond")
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


@router.delete("/friends/request/{request_id}")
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


@router.delete("/friends/{partner_email}")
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


@router.get("/dm/{partner_email}/messages")
def list_student_dm_messages(
    partner_email: str,
    limit: int = Query(150, ge=1, le=500),
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    if not my_email or not clean_partner:
        raise HTTPException(status_code=400, detail="Thiếu thông tin người nhận.")

    pair_key = _make_pair_key(my_email, clean_partner)
    contact = db.execute(select(StudentContactDB).filter_by(pair_key=pair_key)).scalar_one_or_none()
    shared_group = _share_approved_study_group(my_email, clean_partner, db)
    if (not contact or contact.status not in ("accepted", "unfriended")) and not shared_group:
        raise HTTPException(status_code=403, detail="Hai bạn chưa kết nối hoặc không cùng lớp học tập.")

    rows = db.execute(
        select(StudentDirectMessageDB)
        .filter_by(pair_key=pair_key)
        .order_by(StudentDirectMessageDB.created_at.asc())
        .limit(limit)
    ).scalars().all()

    dirty = False
    for r in rows:
        if r.recipient_email.lower() == my_email and not r.is_read:
            r.is_read = True
            dirty = True
    if dirty:
        db.commit()

    return {"status": "success", "messages": [_serialize_dm(r) for r in rows]}


@router.post("/dm/{partner_email}/messages")
def send_student_dm_message(
    partner_email: str,
    req: DirectMessagePayload,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    clean_text = (req.text or "").strip()
    if not my_email or not clean_partner:
        raise HTTPException(status_code=400, detail="Thiếu thông tin người nhận.")
    if not clean_text and not req.attachment:
        raise HTTPException(status_code=400, detail="Nội dung tin nhắn không được để trống.")
    if _is_admin_like(clean_partner, req.partner_name or "", req.partner_title or ""):
        raise HTTPException(status_code=403, detail="Không hỗ trợ nhắn trực tiếp tới tài khoản Quản trị.")

    pair_key = _make_pair_key(my_email, clean_partner)
    contact = db.execute(select(StudentContactDB).filter_by(pair_key=pair_key)).scalar_one_or_none()
    shared_group = _share_approved_study_group(my_email, clean_partner, db)

    if not contact:
        if not shared_group:
            raise HTTPException(status_code=403, detail="Hãy gửi lời mời kết bạn hoặc tham gia cùng lớp học trước khi nhắn 1-1.")
        contact = StudentContactDB(
            id=f"sc-{uuid.uuid4().hex[:12]}",
            pair_key=pair_key,
            requester_email=my_email,
            requester_name=(req.sender_name or actor.get("name") or my_email.split("@")[0]).strip(),
            requester_title=(req.sender_title or "Sinh viên").strip(),
            requester_avatar_url=(req.sender_avatar_url or "").strip(),
            target_email=clean_partner,
            target_name=(req.partner_name or clean_partner.split("@")[0]).strip(),
            target_title=(req.partner_title or "Sinh viên").strip(),
            target_avatar_url=(req.partner_avatar_url or "").strip(),
            status="accepted",
        )
        db.add(contact)
    elif contact.status not in ("accepted", "unfriended"):
        if shared_group:
            contact.status = "accepted"
        else:
            raise HTTPException(status_code=403, detail="Lời mời kết bạn chưa được chấp nhận.")
    else:
        contact.updated_at = _utc_now()

    msg = StudentDirectMessageDB(
        id=f"sdmmsg-{uuid.uuid4().hex[:12]}",
        pair_key=pair_key,
        sender_email=my_email,
        sender_name=(req.sender_name or actor.get("name") or my_email.split("@")[0]).strip(),
        sender_title=(req.sender_title or "Sinh viên").strip(),
        sender_avatar_url=(req.sender_avatar_url or "").strip(),
        recipient_email=clean_partner,
        text=clean_text,
        attachment_json=json.dumps(req.attachment, ensure_ascii=False) if req.attachment else None,
        reply_to_json=json.dumps(req.reply_to, ensure_ascii=False) if req.reply_to else None,
        reactions_json="{}",
        is_pinned=False,
        is_edited=False,
        is_read=False,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    _emit_dm_realtime([my_email, clean_partner], actor_email=my_email, extra={"partnerEmail": my_email})
    return {"status": "success", "message": _serialize_dm(msg)}


@router.put("/dm/{partner_email}/messages/{message_id}")
def edit_student_dm_message(
    partner_email: str,
    message_id: str,
    req: DirectMessageEditPayload,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    pair_key = _make_pair_key(my_email, clean_partner)
    msg = db.execute(select(StudentDirectMessageDB).filter_by(id=message_id, pair_key=pair_key)).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn.")
    if msg.sender_email.lower() != my_email:
        raise HTTPException(status_code=403, detail="Bạn chỉ có thể sửa tin nhắn của chính mình.")
    clean_text = (req.text or "").strip()
    if not clean_text:
        raise HTTPException(status_code=400, detail="Nội dung tin nhắn không được để trống.")
    msg.text = clean_text
    msg.is_edited = True
    db.commit()
    db.refresh(msg)
    _emit_dm_realtime([my_email, clean_partner], actor_email=my_email)
    return {"status": "success", "message": _serialize_dm(msg)}


@router.post("/dm/{partner_email}/messages/{message_id}/pin")
def pin_student_dm_message(
    partner_email: str,
    message_id: str,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    pair_key = _make_pair_key(my_email, clean_partner)
    msg = db.execute(select(StudentDirectMessageDB).filter_by(id=message_id, pair_key=pair_key)).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn.")
    msg.is_pinned = not bool(msg.is_pinned)
    db.commit()
    _emit_dm_realtime([my_email, clean_partner], actor_email=my_email)
    return {"status": "success", "isPinned": bool(msg.is_pinned)}


@router.post("/dm/{partner_email}/messages/{message_id}/react")
def react_student_dm_message(
    partner_email: str,
    message_id: str,
    req: DirectMessageReactPayload,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    pair_key = _make_pair_key(my_email, clean_partner)
    msg = db.execute(select(StudentDirectMessageDB).filter_by(id=message_id, pair_key=pair_key)).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn.")
    emoji = (req.emoji or "").strip()
    if not emoji:
        raise HTTPException(status_code=400, detail="Thiếu biểu tượng cảm xúc.")
    reactions = _safe_json(msg.reactions_json, {}) or {}
    if not isinstance(reactions, dict):
        reactions = {}
    users = [str(u).strip().lower() for u in (reactions.get(emoji) or []) if str(u).strip()]
    if my_email in users:
        users = [u for u in users if u != my_email]
    else:
        users.append(my_email)
    if users:
        reactions[emoji] = users
    else:
        reactions.pop(emoji, None)
    msg.reactions_json = json.dumps(reactions, ensure_ascii=False)
    db.commit()
    _emit_dm_realtime([my_email, clean_partner], actor_email=my_email)
    return {"status": "success", "reactions": reactions}


@router.delete("/dm/{partner_email}/messages/{message_id}")
def delete_student_dm_message(
    partner_email: str,
    message_id: str,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    pair_key = _make_pair_key(my_email, clean_partner)
    msg = db.execute(select(StudentDirectMessageDB).filter_by(id=message_id, pair_key=pair_key)).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn.")
    if msg.sender_email.lower() != my_email:
        raise HTTPException(status_code=403, detail="Bạn chỉ có thể thu hồi tin nhắn của chính mình.")
    db.delete(msg)
    db.commit()
    _emit_dm_realtime([my_email, clean_partner], actor_email=my_email)
    return {"status": "success"}


@router.delete("/dm/{partner_email}/clear")
def clear_student_dm_history(
    partner_email: str,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    my_email = (actor.get("email") or "").strip().lower()
    clean_partner = (partner_email or "").strip().lower()
    pair_key = _make_pair_key(my_email, clean_partner)
    msgs = db.execute(select(StudentDirectMessageDB).filter_by(pair_key=pair_key)).scalars().all()
    for m in msgs:
        db.delete(m)
    db.commit()
    _emit_dm_realtime([my_email, clean_partner], actor_email=my_email)
    return {"status": "cleared"}


@router.post("/upload")
def upload_student_chat_attachment(
    file: UploadFile = File(...),
    actor: Dict[str, str] = Depends(require_actor),
):
    """Lưu tệp/ảnh/ghi âm cho chat Kênh học tập & DM Sinh viên bên trong student-service."""
    if not (actor.get("email") or "").strip():
        raise HTTPException(status_code=401, detail="Yêu cầu đăng nhập.")
    raw_name = Path(file.filename or "attachment.bin").name
    safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_name).strip("._") or "attachment.bin"
    stored_name = f"{uuid.uuid4().hex[:10]}_{safe_stem[:80]}"

    _STUDENT_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    target_path = (_STUDENT_UPLOAD_DIR / stored_name).resolve()
    if _STUDENT_UPLOAD_DIR.resolve() not in target_path.parents:
        raise HTTPException(status_code=400, detail="Tên tệp không hợp lệ.")

    content = file.file.read(_MAX_UPLOAD_BYTES + 1)
    if len(content) > _MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Tệp vượt quá giới hạn 15MB.")
    target_path.write_bytes(content)

    return {
        "status": "success",
        "name": raw_name,
        "size": len(content),
        "contentType": file.content_type or "application/octet-stream",
        "fileUrl": f"/api/v1/student/social/uploads/{stored_name}",
    }


_MEDIA_TYPE_BY_EXT = {
    ".wav": "audio/wav",
    ".webm": "audio/webm",
    ".m4a": "audio/mp4",
    ".mp4": "video/mp4",
    ".ogg": "audio/ogg",
    ".mp3": "audio/mpeg",
    ".aac": "audio/aac",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".pdf": "application/pdf",
}


@router.get("/uploads/{stored_name}")
def download_student_chat_attachment(stored_name: str):
    clean_name = Path(stored_name).name
    if not clean_name or clean_name != stored_name:
        raise HTTPException(status_code=400, detail="Đường dẫn tệp không hợp lệ.")
    target_path = (_STUDENT_UPLOAD_DIR / clean_name).resolve()
    if _STUDENT_UPLOAD_DIR.resolve() not in target_path.parents or not target_path.is_file():
        raise HTTPException(status_code=404, detail="Không tìm thấy tệp.")
    ext = target_path.suffix.lower()
    media_type = _MEDIA_TYPE_BY_EXT.get(ext, "application/octet-stream")
    return FileResponse(path=str(target_path), filename=clean_name, media_type=media_type)
