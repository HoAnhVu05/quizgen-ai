# -*- coding: utf-8 -*-
"""Study group member, announcement, and chat message routes."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from ..auth import assert_group_member_or_staff, assert_group_owner, require_actor, require_staff_actor
from ..database import get_db
from ..models import (
    StudyAssignmentDB,
    StudyGroupAnnouncementDB,
    StudyGroupDB,
    StudyGroupMemberDB,
    StudyGroupMessageDB,
)
from .groups_helpers import (
    AnnouncementReq,
    MemberActionReq,
    StudyGroupMessageReq,
    StudyMessageReactReq,
    StudyMessageUpdateReq,
    _emit_study_group_realtime,
    _safe_json_loads,
    _serialize_study_message,
    _to_vn_iso,
)

router = APIRouter(prefix="/student/groups", tags=["StudyGroups"])

@router.get("/{group_id}/members")
def list_group_members(
    group_id: str,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    my_role_in_group = assert_group_member_or_staff(actor, g, db)
    is_staff_viewer = my_role_in_group in ("owner_lecturer", "co_lecturer", "admin")
    rows = db.execute(
        select(StudyGroupMemberDB).filter_by(group_id=group_id).order_by(desc(StudyGroupMemberDB.joined_at))
    ).scalars().all()
    if not is_staff_viewer:
        rows = [m for m in rows if m.status == "approved"]
    return {
        "status": "success",
        "lecturer": {
            "email": (g.lecturer_email or "").strip().lower(),
            "name": g.lecturer_name or "Giảng viên",
            "title": "Giảng viên",
            "role": "owner_lecturer",
        },
        "members": [
            {
                "id": m.id,
                "studentId": m.student_id,
                "studentEmail": m.student_email,
                "studentName": m.student_name,
                "studentCode": m.student_code,
                "memberRole": getattr(m, "member_role", "student") or "student",
                "status": m.status,
                "joinedAt": _to_vn_iso(m.joined_at),
            }
            for m in rows
        ],
    }


@router.post("/{group_id}/leave")
def leave_study_group(
    group_id: str,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    """Cho phép Sinh viên hoặc Đồng giảng viên tự rời khỏi Kênh học tập."""
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    actor_email = (actor.get("email") or "").strip().lower()
    if actor_email == (g.lecturer_email or "").strip().lower():
        raise HTTPException(status_code=400, detail="Giảng viên chủ nhiệm không thể tự rời lớp học của mình.")
    mem = db.execute(
        select(StudyGroupMemberDB).filter_by(group_id=group_id, student_email=actor_email)
    ).scalar_one_or_none()
    if not mem:
        return {"status": "left"}
    db.delete(mem)
    db.commit()
    _emit_study_group_realtime(db, g.id, g.lecturer_email, extra_emails=[actor_email], actor_email=actor_email)
    return {"status": "left"}


@router.post("/{group_id}/members/{member_id}/action")
def act_on_group_member(
    group_id: str,
    member_id: str,
    req: MemberActionReq,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    assert_group_owner(actor, g, db)
    act = (req.action or "").strip().lower()
    if act == "approve_all":
        pendings = db.execute(
            select(StudyGroupMemberDB).filter_by(group_id=group_id, status="pending")
        ).scalars().all()
        for p in pendings:
            p.status = "approved"
        db.commit()
        _emit_study_group_realtime(db, g.id, g.lecturer_email, actor_email=actor.get("email"))
        return {"status": "success", "approvedCount": len(pendings)}

    m = db.execute(select(StudyGroupMemberDB).filter_by(id=member_id, group_id=group_id)).scalar_one_or_none()
    if not m:
        raise HTTPException(status_code=404, detail="Không tìm thấy thành viên trong nhóm.")
    if act == "approve":
        m.status = "approved"
    elif act == "reject":
        m.status = "rejected"
    elif act == "remove":
        m.status = "removed"
    else:
        raise HTTPException(status_code=400, detail=f"Hành động không hợp lệ: {act}")
    db.commit()
    _emit_study_group_realtime(db, g.id, g.lecturer_email, extra_emails=[m.student_email], actor_email=actor.get("email"))
    return {"status": "success", "memberStatus": m.status}


@router.get("/{group_id}/announcements")
def list_group_announcements(
    group_id: str,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy lớp học tập.")
    if not bool(getattr(g, "is_public", False)):
        assert_group_member_or_staff(actor, g, db)
    rows = db.execute(
        select(StudyGroupAnnouncementDB)
        .filter_by(group_id=group_id)
        .order_by(desc(StudyGroupAnnouncementDB.is_pinned), desc(StudyGroupAnnouncementDB.created_at))
    ).scalars().all()
    return {
        "status": "success",
        "announcements": [
            {
                "id": a.id,
                "authorEmail": a.author_email,
                "authorName": a.author_name,
                "title": a.title,
                "content": a.content,
                "isPinned": bool(a.is_pinned),
                "createdAt": _to_vn_iso(a.created_at),
            }
            for a in rows
        ],
    }


@router.post("/{group_id}/announcements")
def create_group_announcement(
    group_id: str,
    req: AnnouncementReq,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    assert_group_owner(actor, g, db)
    if not (req.title or "").strip():
        raise HTTPException(status_code=400, detail="Tiêu đề thông báo không được để trống.")
    ann = StudyGroupAnnouncementDB(
        id=f"sga-{uuid.uuid4().hex[:10]}",
        group_id=group_id,
        author_email=req.author_email.strip().lower(),
        author_name=(req.author_name or "Giảng viên").strip(),
        title=req.title.strip(),
        content=(req.content or "").strip(),
        is_pinned=bool(req.is_pinned),
    )
    db.add(ann)
    db.commit()
    return {"status": "success", "id": ann.id}



@router.get("/{group_id}/messages")
def list_study_group_messages(
    group_id: str,
    limit: int = Query(150, ge=1, le=500),
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    """Lấy luồng chat tách biệt hoàn toàn bên trong student.study_group_messages (không đọc social.qgroups)."""
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    my_role_in_group = assert_group_member_or_staff(actor, g, db)

    rows = db.execute(
        select(StudyGroupMessageDB)
        .filter_by(group_id=group_id)
        .order_by(StudyGroupMessageDB.created_at.asc())
        .limit(limit)
    ).scalars().all()
    items = [_serialize_study_message(r) for r in rows]

    # Nếu nhóm học tập cũ chưa có chat trong study_group_messages nhưng đã có bài giao -> dựng thẻ bài giao làm mốc thảo luận ban đầu
    if not items:
        asg_rows = db.execute(
            select(StudyAssignmentDB)
            .filter_by(group_id=group_id)
            .order_by(StudyAssignmentDB.created_at.asc())
        ).scalars().all()
        for a in asg_rows:
            try:
                q_count = len(json.loads(a.questions_snapshot_json or "[]"))
            except Exception:
                q_count = 0
            ts_str = (a.created_at + timedelta(hours=7)).strftime("%H:%M") if a.created_at else ""
            items.append({
                "id": f"sgm-asg-{a.id}",
                "groupId": group_id,
                "senderId": g.lecturer_id or "",
                "senderEmail": a.lecturer_email or g.lecturer_email,
                "senderName": g.lecturerName if hasattr(g, "lecturerName") else (g.lecturer_name or "Giảng viên"),
                "senderTitle": "Giảng viên",
                "senderRole": "owner_lecturer",
                "senderAvatarUrl": "",
                "text": f"📚 Đã giao bài {'thi thử' if a.mode == 'mock_exam' else 'luyện tập'}: {a.title} ({q_count} câu · {a.duration_minutes or 30} phút)",
                "attachment": {
                    "type": "study_assignment",
                    "id": a.id,
                    "name": a.title,
                    "mode": a.mode,
                    "durationMinutes": int(a.duration_minutes or 30),
                    "questionCount": q_count,
                },
                "isPinned": bool(getattr(a, "is_pinned", False)),
                "timestamp": ts_str,
                "createdAt": _to_vn_iso(a.created_at),
            })

    return {
        "status": "success",
        "myMemberRole": my_role_in_group,
        "messages": items,
    }


@router.post("/{group_id}/messages")
def send_study_group_message(
    group_id: str,
    req: StudyGroupMessageReq,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    """Gửi tin nhắn thảo luận vào student.study_group_messages."""
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    member_role = assert_group_member_or_staff(actor, g, db)

    clean_text = (req.text or "").strip()
    if not clean_text and not req.attachment:
        raise HTTPException(status_code=400, detail="Nội dung tin nhắn không được để trống.")

    clean_email = (actor.get("email") or "").strip().lower()
    default_title = "Giảng viên" if member_role in ("owner_lecturer", "co_lecturer", "admin") else "Sinh viên"
    msg = StudyGroupMessageDB(
        id=f"sgmsg-{uuid.uuid4().hex[:12]}",
        group_id=group_id,
        sender_id=(actor.get("user_id") or "").strip(),
        sender_email=clean_email,
        sender_name=(req.sender_name or clean_email.split("@")[0] or default_title).strip(),
        sender_title=(req.sender_title or default_title).strip(),
        sender_role=member_role,
        sender_avatar_url=(req.sender_avatar_url or "").strip(),
        text=clean_text,
        attachment_json=json.dumps(req.attachment, ensure_ascii=False) if req.attachment else None,
        reply_to_json=json.dumps(req.reply_to, ensure_ascii=False) if req.reply_to else None,
        reactions_json="{}",
        is_pinned=False,
        is_edited=False,
    )
    db.add(msg)
    db.commit()
    db.refresh(msg)
    _emit_study_group_realtime(db, g.id, g.lecturer_email, actor_email=clean_email)
    return {"status": "success", "message": _serialize_study_message(msg)}


@router.post("/{group_id}/messages/{message_id}/pin")
def toggle_pin_study_message(
    group_id: str,
    message_id: str,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    assert_group_owner(actor, g, db)
    if message_id.startswith("asg-msg-"):
        asg_id = message_id[len("asg-msg-"):]
        asg = db.execute(select(StudyAssignmentDB).filter_by(id=asg_id, group_id=group_id)).scalar_one_or_none()
        if not asg:
            raise HTTPException(status_code=404, detail="Không tìm thấy bài giao cần ghim.")
        asg.is_pinned = not bool(getattr(asg, "is_pinned", False))
        db.commit()
        _emit_study_group_realtime(db, group_id, g.lecturer_email, actor_email=actor.get("email") or "")
        return {"status": "success", "isPinned": bool(asg.is_pinned)}
    msg = db.execute(select(StudyGroupMessageDB).filter_by(id=message_id, group_id=group_id)).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn.")
    msg.is_pinned = not bool(msg.is_pinned)
    db.commit()
    _emit_study_group_realtime(db, group_id, g.lecturer_email, actor_email=actor.get("email") or "")
    return {"status": "success", "isPinned": bool(msg.is_pinned)}


@router.delete("/{group_id}/messages/{message_id}")
def delete_study_message(
    group_id: str,
    message_id: str,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    member_role = assert_group_member_or_staff(actor, g, db)
    msg = db.execute(select(StudyGroupMessageDB).filter_by(id=message_id, group_id=group_id)).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn.")
    actor_email = (actor.get("email") or "").strip().lower()
    if member_role not in ("owner_lecturer", "co_lecturer", "admin") and msg.sender_email.lower() != actor_email:
        raise HTTPException(status_code=403, detail="Bạn chỉ có thể thu hồi tin nhắn của chính mình.")
    db.delete(msg)
    db.commit()
    _emit_study_group_realtime(db, g.id, g.lecturer_email, actor_email=actor_email)
    return {"status": "success"}


@router.put("/{group_id}/messages/{message_id}")
def edit_study_message(
    group_id: str,
    message_id: str,
    req: StudyMessageUpdateReq,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    assert_group_member_or_staff(actor, g, db)
    msg = db.execute(select(StudyGroupMessageDB).filter_by(id=message_id, group_id=group_id)).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn.")
    actor_email = (actor.get("email") or "").strip().lower()
    if msg.sender_email.lower() != actor_email:
        raise HTTPException(status_code=403, detail="Bạn chỉ có thể sửa tin nhắn của chính mình.")
    clean_text = (req.text or "").strip()
    if not clean_text:
        raise HTTPException(status_code=400, detail="Nội dung tin nhắn không được để trống.")
    msg.text = clean_text
    msg.is_edited = True
    db.commit()
    db.refresh(msg)
    _emit_study_group_realtime(db, g.id, g.lecturer_email, actor_email=actor_email)
    return {"status": "success", "message": _serialize_study_message(msg)}


@router.post("/{group_id}/messages/{message_id}/react")
def react_study_message(
    group_id: str,
    message_id: str,
    req: StudyMessageReactReq,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    assert_group_member_or_staff(actor, g, db)
    msg = db.execute(select(StudyGroupMessageDB).filter_by(id=message_id, group_id=group_id)).scalar_one_or_none()
    if not msg:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn.")
    emoji = (req.emoji or "").strip()
    if not emoji:
        raise HTTPException(status_code=400, detail="Thiếu biểu tượng cảm xúc.")
    actor_email = (actor.get("email") or "").strip().lower()
    reactions = _safe_json_loads(getattr(msg, "reactions_json", None), {})
    if not isinstance(reactions, dict):
        reactions = {}
    users = [str(u).strip().lower() for u in (reactions.get(emoji) or []) if str(u).strip()]
    if actor_email in users:
        users = [u for u in users if u != actor_email]
    else:
        users.append(actor_email)
    if users:
        reactions[emoji] = users
    else:
        reactions.pop(emoji, None)
    msg.reactions_json = json.dumps(reactions, ensure_ascii=False)
    db.commit()
    _emit_study_group_realtime(db, g.id, g.lecturer_email, actor_email=actor_email)
    return {"status": "success", "reactions": reactions}
