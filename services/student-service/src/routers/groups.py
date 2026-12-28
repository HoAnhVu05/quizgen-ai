# -*- coding: utf-8 -*-
"""Study groups router facade (CRUD + join & messages sub-routers)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from ..auth import assert_email_owner, assert_group_owner, require_admin_or_internal, require_staff_actor
from ..database import get_db
from ..models import StudentAttemptDB, StudyAssignmentDB, StudyGroupAnnouncementDB, StudyGroupDB, StudyGroupMemberDB
from .groups_helpers import (
    AnnouncementReq,
    CreateGroupReq,
    InviteLecturerReq,
    JoinAsLecturerReq,
    JoinGroupReq,
    MemberActionReq,
    StudyGroupMessageReq,
    StudyMessageReactReq,
    StudyMessageUpdateReq,
    UpdateGroupReq,
    _emit_study_group_realtime,
    _extract_join_code,
    _gen_join_code,
    _safe_json_loads,
    _serialize_group,
    _serialize_study_message,
    _to_vn_iso,
)
from . import groups_join as _join, groups_messages as _messages

router = APIRouter(prefix="/student/groups", tags=["StudyGroups"])

@router.post("")
def create_study_group(
    req: CreateGroupReq,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    clean_name = (req.name or "").strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Tên nhóm học tập không được để trống.")
    policy = (req.join_policy or "auto").strip().lower()
    if policy not in ("auto", "approval", "closed"):
        policy = "auto"
    owner_email = (actor.get("email") or req.lecturer_email).strip().lower()
    owner_id = (actor.get("user_id") or req.lecturer_id or "").strip()
    if actor.get("role") == "admin" and req.lecturer_email:
        owner_email = req.lecturer_email.strip().lower()
        owner_id = (req.lecturer_id or owner_id).strip()
    g = StudyGroupDB(
        id=f"sgrp-{uuid.uuid4().hex[:10]}",
        lecturer_id=owner_id,
        lecturer_email=owner_email,
        lecturer_name=(req.lecturer_name or "Giảng viên").strip(),
        name=clean_name,
        subject=(req.subject or "Chung").strip(),
        semester=(req.semester or "HK1 2026-2027").strip(),
        description=(req.description or "").strip(),
        join_code=_gen_join_code(db),
        join_policy=policy,
        is_public=bool(req.is_public),
    )
    db.add(g)
    db.commit()
    db.refresh(g)
    _emit_study_group_realtime(db, g.id, g.lecturer_email, actor_email=owner_email)
    return {"status": "success", "group": _serialize_group(g, db)}


@router.get("/lecturer")
def list_lecturer_groups(
    lecturer_email: str = Query(...),
    archived: Optional[bool] = Query(None),
    search: str = Query(""),
    sort: str = Query("pinned_updated"),
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    assert_email_owner(actor, lecturer_email)
    clean_lec = (actor.get("email") or lecturer_email).strip().lower()
    co_group_ids = db.execute(
        select(StudyGroupMemberDB.group_id).filter_by(
            student_email=clean_lec,
            member_role="co_lecturer",
            status="approved",
        )
    ).scalars().all()
    if co_group_ids:
        rows = db.execute(
            select(StudyGroupDB).filter(
                or_(StudyGroupDB.lecturer_email == clean_lec, StudyGroupDB.id.in_(list(set(co_group_ids))))
            )
        ).scalars().all()
    else:
        rows = db.execute(
            select(StudyGroupDB).filter_by(lecturer_email=clean_lec)
        ).scalars().all()
    items = [_serialize_group(g, db, clean_lec) for g in rows]
    if archived is not None:
        items = [x for x in items if x["isArchived"] is archived]
    q = search.strip().lower()
    if q:
        items = [
            x for x in items
            if q in x["name"].lower() or q in x["subject"].lower() or q in x["joinCode"].lower()
        ]
    if sort == "name_asc":
        items.sort(key=lambda x: x["name"].lower())
    elif sort == "member_count":
        items.sort(key=lambda x: (-int(x["isPinned"]), -x["memberCount"], x["name"].lower()))
    elif sort == "pending_first":
        items.sort(key=lambda x: (-x["pendingCount"], -int(x["isPinned"]), x["name"].lower()))
    else:
        items.sort(key=lambda x: (-int(x["isPinned"]), x["isArchived"], x["updatedAt"] or ""), reverse=False)
        items.sort(key=lambda x: (not x["isPinned"], x["isArchived"]))
    return {"status": "success", "groups": items}


@router.put("/{group_id}")
def update_study_group(
    group_id: str,
    req: UpdateGroupReq,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    assert_group_owner(actor, g, db)
    if req.name is not None and req.name.strip():
        g.name = req.name.strip()
    if req.subject is not None:
        g.subject = req.subject.strip() or "Chung"
    if req.semester is not None:
        g.semester = req.semester.strip() or "HK1 2026-2027"
    if req.description is not None:
        g.description = req.description.strip()
    if req.join_policy in ("auto", "approval", "closed"):
        g.join_policy = req.join_policy
    if req.is_public is not None:
        g.is_public = bool(req.is_public)
    if req.is_pinned is not None:
        g.is_pinned = bool(req.is_pinned)
    if req.is_archived is not None:
        g.is_archived = bool(req.is_archived)
    if req.regenerate_code:
        g.join_code = _gen_join_code(db)
    g.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(g)
    return {"status": "success", "group": _serialize_group(g, db)}


@router.delete("/{group_id}")
def delete_study_group(
    group_id: str,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    assert_group_owner(actor, g, db, require_primary_owner=True)
    db.delete(g)
    db.commit()
    return {"status": "success", "message": "Đã xóa nhóm học tập."}


@router.get("/admin/overview")
def admin_study_groups_overview(
    _admin: Dict[str, str] = Depends(require_admin_or_internal),
    db: Session = Depends(get_db),
):
    """Tổng hợp toàn bộ Lớp học tập HS/SV, bài thi và cảnh báo gian lận SEB cho Admin Portal."""
    rows = db.execute(select(StudyGroupDB).order_by(desc(StudyGroupDB.created_at))).scalars().all()
    items = []
    for g in rows:
        base = _serialize_group(g, db)
        asg_count = len(db.execute(select(StudyAssignmentDB.id).filter_by(group_id=g.id)).scalars().all())
        attempts = db.execute(select(StudentAttemptDB).filter_by(group_id=g.id)).scalars().all()
        warning_count = sum(1 for a in attempts if int(getattr(a, "out_count", 0) or 0) > 0)
        items.append({
            **base,
            "assignmentCount": asg_count,
            "attemptCount": len(attempts),
            "warningCount": warning_count,
        })
    return {"status": "success", "groups": items}


from urllib.parse import parse_qs, urlparse



