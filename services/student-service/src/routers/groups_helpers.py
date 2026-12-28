# -*- coding: utf-8 -*-
"""Study group realtime emit, serialization, join-code helpers, and request schemas."""

from __future__ import annotations

import json
import random
import string
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    StudentAttemptDB,
    StudyAssignmentDB,
    StudyGroupDB,
    StudyGroupMemberDB,
    StudyGroupMessageDB,
)

def _emit_study_group_realtime(
    db: Session,
    group_id: str,
    lecturer_email: str,
    extra_emails: Optional[List[str]] = None,
    actor_email: Optional[str] = None,
) -> None:
    """Bắn sự kiện Redis Realtime để cả GV lẫn SV đồng bộ ngay danh sách Kênh học tập & thành viên."""
    try:
        import os as _os
        import sys as _sys
        _repo_root = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", "..", "..", ".."))
        if _repo_root not in _sys.path:
            _sys.path.insert(0, _repo_root)
        from shared.realtime_events import publish_realtime_event

        mem_rows = db.execute(
            select(StudyGroupMemberDB.student_email).filter_by(group_id=group_id, status="approved")
        ).scalars().all()
        targets = {str(lecturer_email or "").strip().lower()}
        targets.update(str(e or "").strip().lower() for e in mem_rows if e)
        if extra_emails:
            targets.update(str(e or "").strip().lower() for e in extra_emails if e)
        targets.discard("")
        publish_realtime_event(
            event_type="qgroup.updated",
            payload={"groupId": group_id},
            target_emails=sorted(targets),
            actor_email=actor_email,
        )
    except Exception:
        pass


def _gen_join_code(db: Session) -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(12):
        code = "".join(random.choices(alphabet, k=6))
        exists = db.execute(select(StudyGroupDB.id).filter_by(join_code=code)).scalar_one_or_none()
        if not exists:
            return code
    return f"QG{uuid.uuid4().hex[:4].upper()}"


def _to_vn_iso(dt: Optional[datetime]) -> Optional[str]:
    if not dt:
        return None
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def _serialize_group(g: StudyGroupDB, db: Session, student_email: Optional[str] = None) -> Dict[str, Any]:
    members = db.execute(select(StudyGroupMemberDB).filter_by(group_id=g.id)).scalars().all()
    student_members = [m for m in members if (getattr(m, "member_role", "student") or "student") == "student"]
    co_lecturers = [m for m in members if (getattr(m, "member_role", "student") or "student") == "co_lecturer" and m.status == "approved"]
    approved_count = sum(1 for m in student_members if m.status == "approved")
    pending_count = sum(1 for m in student_members if m.status == "pending")
    my_status = None
    my_member_role = None
    if student_email:
        clean_s = student_email.strip().lower()
        if clean_s == (g.lecturer_email or "").strip().lower():
            my_status = "approved"
            my_member_role = "owner"
        else:
            me = next((m for m in members if m.student_email.lower() == clean_s), None)
            my_status = me.status if me else None
            my_member_role = (getattr(me, "member_role", "student") or "student") if me else None
    return {
        "id": g.id,
        "lecturerId": g.lecturer_id,
        "lecturerEmail": g.lecturer_email,
        "lecturerName": g.lecturer_name,
        "name": g.name,
        "subject": g.subject,
        "semester": g.semester,
        "description": g.description,
        "joinCode": g.join_code,
        "joinPolicy": g.join_policy,
        "isPublic": bool(g.is_public),
        "isPinned": bool(g.is_pinned),
        "isArchived": bool(g.is_archived),
        "memberCount": approved_count,
        "coLecturerCount": len(co_lecturers),
        "pendingCount": pending_count,
        "myStatus": my_status,
        "myMemberRole": my_member_role,
        "createdAt": _to_vn_iso(g.created_at),
        "updatedAt": _to_vn_iso(g.updated_at),
    }


class CreateGroupReq(BaseModel):
    lecturer_id: Optional[str] = ""
    lecturer_email: str
    lecturer_name: Optional[str] = "Giảng viên"
    name: str
    subject: Optional[str] = "Chung"
    semester: Optional[str] = "HK1 2026-2027"
    description: Optional[str] = ""
    join_policy: Optional[str] = "auto"  # auto | approval | closed
    is_public: Optional[bool] = False


class UpdateGroupReq(BaseModel):
    name: Optional[str] = None
    subject: Optional[str] = None
    semester: Optional[str] = None
    description: Optional[str] = None
    join_policy: Optional[str] = None
    is_public: Optional[bool] = None
    is_pinned: Optional[bool] = None
    is_archived: Optional[bool] = None
    regenerate_code: Optional[bool] = False


class JoinGroupReq(BaseModel):
    join_code: str
    student_id: Optional[str] = ""
    student_email: str
    student_name: Optional[str] = ""
    student_code: Optional[str] = ""


class MemberActionReq(BaseModel):
    action: str  # approve | reject | remove | approve_all


class AnnouncementReq(BaseModel):
    author_email: str
    author_name: Optional[str] = "Giảng viên"
    title: str
    content: Optional[str] = ""
    is_pinned: Optional[bool] = True


class JoinAsLecturerReq(BaseModel):
    join_code: str
    lecturer_id: Optional[str] = ""
    lecturer_email: Optional[str] = ""
    lecturer_name: Optional[str] = ""


class InviteLecturerReq(BaseModel):
    lecturer_email: str
    lecturer_name: Optional[str] = ""
    lecturer_id: Optional[str] = ""


class StudyGroupMessageReq(BaseModel):
    text: Optional[str] = ""
    sender_name: Optional[str] = ""
    sender_title: Optional[str] = ""
    sender_avatar_url: Optional[str] = ""
    attachment: Optional[Dict[str, Any]] = None
    reply_to: Optional[Dict[str, Any]] = None


class StudyMessageUpdateReq(BaseModel):
    text: str


class StudyMessageReactReq(BaseModel):
    emoji: str



def _extract_join_code(raw: str) -> str:
    val = (raw or "").strip()
    if val.lower().startswith("http://") or val.lower().startswith("https://"):
        try:
            qs = parse_qs(urlparse(val).query)
            val = (qs.get("joinStudyGroup") or qs.get("joinGroup") or [val])[0]
        except Exception:
            pass
    return val.strip().lstrip("#").strip().upper()



def _safe_json_loads(raw: Optional[str], fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _serialize_study_message(m: StudyGroupMessageDB) -> Dict[str, Any]:
    att = _safe_json_loads(m.attachment_json, None)
    reactions = _safe_json_loads(getattr(m, "reactions_json", None), {})
    reply_to = _safe_json_loads(getattr(m, "reply_to_json", None), None)
    dt = m.created_at
    ts_str = ""
    if dt:
        try:
            ts_str = (dt + timedelta(hours=7)).strftime("%H:%M")
        except Exception:
            ts_str = ""
    return {
        "id": m.id,
        "groupId": m.group_id,
        "senderId": m.sender_id,
        "senderEmail": m.sender_email,
        "senderName": m.sender_name or m.sender_email.split("@")[0],
        "senderTitle": m.sender_title or "",
        "senderRole": m.sender_role or "student",
        "senderAvatarUrl": m.sender_avatar_url or "",
        "text": m.text or "",
        "attachment": att,
        "reactions": reactions if isinstance(reactions, dict) else {},
        "replyTo": reply_to if isinstance(reply_to, dict) else None,
        "isPinned": bool(m.is_pinned),
        "isEdited": bool(getattr(m, "is_edited", False)),
        "timestamp": ts_str,
        "createdAt": _to_vn_iso(m.created_at),
    }
