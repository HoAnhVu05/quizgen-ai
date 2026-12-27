# -*- coding: utf-8 -*-
"""Study group preview, join, co-lecturer invite, and listing routes."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from ..auth import assert_email_owner, assert_group_owner, require_actor, require_staff_actor
from ..database import get_db
from ..models import StudyGroupDB, StudyGroupMemberDB
from .groups_helpers import (
    InviteLecturerReq,
    JoinAsLecturerReq,
    JoinGroupReq,
    _emit_study_group_realtime,
    _extract_join_code,
    _serialize_group,
)

router = APIRouter(prefix="/student/groups", tags=["StudyGroups"])

@router.get(
    "/preview/{join_code}",
    tags=["quanta_tool"],
    description="Xem trước thông tin lớp học tập / kênh học tập sinh viên từ mã tham gia.",
)
def preview_study_group(
    join_code: str,
    _actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    raw = (join_code or "").strip()
    code = _extract_join_code(raw)
    g = db.execute(select(StudyGroupDB).filter_by(join_code=code)).scalar_one_or_none()
    if not g and raw:
        g = db.execute(select(StudyGroupDB).filter_by(id=raw)).scalar_one_or_none()
    if not g or g.is_archived:
        raise HTTPException(status_code=404, detail="Lớp học tập không tồn tại hoặc đã lưu trữ.")
    return {
        "status": "success",
        "kind": "study",
        "group": _serialize_group(g, db),
    }


@router.post("/join")
def join_study_group(
    req: JoinGroupReq,
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    actor_role = (actor.get("role") or "").strip().lower()
    if actor_role in ("lecturer", "head_of_department"):
        raise HTTPException(
            status_code=403,
            detail="Tài khoản Giảng viên / Trưởng bộ môn không tham gia lớp học với tư cách Sinh viên. Vui lòng quản lý lớp trong mục Kênh học tập.",
        )
    assert_email_owner(actor, req.student_email)
    raw = (req.join_code or "").strip()
    code = _extract_join_code(raw)
    g = db.execute(select(StudyGroupDB).filter_by(join_code=code)).scalar_one_or_none()
    if not g and raw:
        g = db.execute(select(StudyGroupDB).filter_by(id=raw)).scalar_one_or_none()
    if not g or g.is_archived:
        raise HTTPException(status_code=404, detail="Mã lớp không tồn tại hoặc nhóm đã đóng lưu trữ.")
    if g.join_policy == "closed":
        raise HTTPException(status_code=403, detail="Nhóm học tập này hiện đã khóa nhận thành viên mới.")

    clean_email = (actor.get("email") or req.student_email).strip().lower()
    if clean_email and clean_email == (g.lecturer_email or "").strip().lower():
        raise HTTPException(
            status_code=400,
            detail="Bạn là Giảng viên phụ trách lớp học này nên không thể tự ghi danh làm Sinh viên.",
        )
    existing = db.execute(
        select(StudyGroupMemberDB).filter_by(group_id=g.id, student_email=clean_email)
    ).scalar_one_or_none()
    if existing:
        if existing.status == "approved":
            return {"status": "success", "membershipStatus": "approved", "message": "Bạn đã là thành viên của nhóm.", "group": _serialize_group(g, db, clean_email)}
        if existing.status == "pending":
            return {"status": "success", "membershipStatus": "pending", "message": "Yêu cầu tham gia đang chờ Giảng viên duyệt.", "group": _serialize_group(g, db, clean_email)}
        existing.status = "pending" if g.join_policy == "approval" else "approved"
        existing.student_name = (req.student_name or existing.student_name or clean_email.split("@")[0]).strip()
        existing.student_code = (req.student_code or existing.student_code).strip()
        db.commit()
        return {
            "status": "success",
            "membershipStatus": existing.status,
            "message": "Đã gửi lại yêu cầu tham gia nhóm." if existing.status == "pending" else "Đã tham gia nhóm thành công!",
            "group": _serialize_group(g, db, clean_email),
        }

    m_status = "pending" if g.join_policy == "approval" else "approved"
    m = StudyGroupMemberDB(
        id=f"sgm-{uuid.uuid4().hex[:10]}",
        group_id=g.id,
        student_id=(req.student_id or "").strip(),
        student_email=clean_email,
        student_name=(req.student_name or clean_email.split("@")[0]).strip(),
        student_code=(req.student_code or "").strip(),
        member_role="student",
        status=m_status,
    )
    db.add(m)
    db.commit()
    _emit_study_group_realtime(db, g.id, g.lecturer_email, extra_emails=[clean_email], actor_email=clean_email)
    return {
        "status": "success",
        "membershipStatus": m_status,
        "message": "Đã gửi yêu cầu tham gia — chờ Giảng viên duyệt." if m_status == "pending" else f"Đã tham gia nhóm {g.name}!",
        "group": _serialize_group(g, db, clean_email),
    }


@router.post("/join-as-lecturer")
def join_study_group_as_lecturer(
    req: JoinAsLecturerReq,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    """Giảng viên B xin tham gia nhóm học tập qua mã lớp; nếu chưa được chủ lớp mời sẽ ở trạng thái pending chờ duyệt."""
    raw = (req.join_code or "").strip()
    code = _extract_join_code(raw)
    if not code:
        raise HTTPException(status_code=400, detail="Mã mời lớp học tập không hợp lệ.")
    g = db.execute(select(StudyGroupDB).filter_by(join_code=code)).scalar_one_or_none()
    if not g or g.is_archived:
        raise HTTPException(status_code=404, detail="Mã lớp không tồn tại hoặc nhóm đã đóng lưu trữ.")

    clean_email = (actor.get("email") or req.lecturer_email or "").strip().lower()
    if not clean_email:
        raise HTTPException(status_code=400, detail="Không xác định được email Giảng viên.")

    if clean_email == (g.lecturer_email or "").strip().lower():
        return {
            "status": "success",
            "memberRole": "owner",
            "memberStatus": "approved",
            "message": f"Bạn là Giảng viên phụ trách chính của nhóm {g.name}.",
            "group": _serialize_group(g, db, clean_email),
        }

    existing = db.execute(
        select(StudyGroupMemberDB).filter_by(group_id=g.id, student_email=clean_email)
    ).scalar_one_or_none()
    # Chỉ giữ quyền co_lecturer đã duyệt nếu đã được chủ lớp mời trước đó
    already_approved_co = bool(existing and existing.member_role == "co_lecturer" and existing.status == "approved")
    target_status = "approved" if already_approved_co else "pending"
    if existing:
        existing.member_role = "co_lecturer"
        existing.status = target_status
        existing.student_id = (actor.get("user_id") or req.lecturer_id or existing.student_id or "").strip()
        existing.student_name = (req.lecturer_name or existing.student_name or clean_email.split("@")[0]).strip()
        db.commit()
    else:
        db.add(
            StudyGroupMemberDB(
                id=f"sgm-{uuid.uuid4().hex[:10]}",
                group_id=g.id,
                student_id=(actor.get("user_id") or req.lecturer_id or "").strip(),
                student_email=clean_email,
                student_name=(req.lecturer_name or clean_email.split("@")[0]).strip(),
                student_code="GV",
                member_role="co_lecturer",
                status=target_status,
            )
        )
        db.commit()

    _emit_study_group_realtime(db, g.id, g.lecturer_email, extra_emails=[clean_email], actor_email=clean_email)
    msg = (
        f"Đã tham gia nhóm {g.name} với vai trò Giảng viên đồng giảng dạy."
        if target_status == "approved"
        else f"Đã gửi yêu cầu đồng giảng dạy nhóm {g.name}. Vui lòng chờ Giảng viên phụ trách chính phê duyệt."
    )
    return {
        "status": "success",
        "memberRole": "co_lecturer",
        "memberStatus": target_status,
        "message": msg,
        "group": _serialize_group(g, db, clean_email),
    }


@router.post("/{group_id}/invite-lecturer")
def invite_co_lecturer_to_group(
    group_id: str,
    req: InviteLecturerReq,
    actor: Dict[str, str] = Depends(require_staff_actor),
    db: Session = Depends(get_db),
):
    """Giảng viên A mời trực tiếp Giảng viên B vào nhóm học tập với đầy đủ quyền giảng viên."""
    g = db.execute(select(StudyGroupDB).filter_by(id=group_id)).scalar_one_or_none()
    if not g:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm học tập.")
    assert_group_owner(actor, g, db)

    target_email = (req.lecturer_email or "").strip().lower()
    if not target_email or "@" not in target_email:
        raise HTTPException(status_code=400, detail="Email Giảng viên không hợp lệ.")
    if target_email == (g.lecturer_email or "").strip().lower():
        return {"status": "success", "message": "Giảng viên này đang là chủ nhóm.", "group": _serialize_group(g, db)}

    existing = db.execute(
        select(StudyGroupMemberDB).filter_by(group_id=g.id, student_email=target_email)
    ).scalar_one_or_none()
    if existing:
        existing.member_role = "co_lecturer"
        existing.status = "approved"
        existing.student_id = (req.lecturer_id or existing.student_id or "").strip()
        existing.student_name = (req.lecturer_name or existing.student_name or target_email.split("@")[0]).strip()
    else:
        db.add(
            StudyGroupMemberDB(
                id=f"sgm-{uuid.uuid4().hex[:10]}",
                group_id=g.id,
                student_id=(req.lecturer_id or "").strip(),
                student_email=target_email,
                student_name=(req.lecturer_name or target_email.split("@")[0]).strip(),
                student_code="GV",
                member_role="co_lecturer",
                status="approved",
            )
        )
    db.commit()
    _emit_study_group_realtime(db, g.id, g.lecturer_email, extra_emails=[target_email], actor_email=actor.get("email"))
    return {
        "status": "success",
        "message": f"Đã thêm {target_email} làm Giảng viên đồng giảng dạy của lớp {g.name}.",
        "group": _serialize_group(g, db),
    }


@router.get("/my")
def list_my_student_groups(
    student_email: str = Query(...),
    actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    assert_email_owner(actor, student_email)
    clean_email = (actor.get("email") or student_email).strip().lower()
    memberships = db.execute(
        select(StudyGroupMemberDB).filter_by(student_email=clean_email)
    ).scalars().all()
    active_ids = [
        m.group_id
        for m in memberships
        if m.status in ("approved", "pending") and (getattr(m, "member_role", "student") or "student") == "student"
    ]
    if not active_ids:
        return {"status": "success", "groups": []}
    groups = db.execute(select(StudyGroupDB).filter(StudyGroupDB.id.in_(active_ids))).scalars().all()
    out = [_serialize_group(g, db, clean_email) for g in groups if not g.is_archived]
    return {"status": "success", "groups": out}


@router.get("/public")
def list_public_groups(
    search: str = Query(""),
    student_email: str = Query(""),
    _actor: Dict[str, str] = Depends(require_actor),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(StudyGroupDB).filter_by(is_public=True, is_archived=False)
    ).scalars().all()
    q = search.strip().lower()
    items = [_serialize_group(g, db, student_email or None) for g in rows]
    if q:
        items = [
            x for x in items
            if q in x["name"].lower()
            or q in x["subject"].lower()
            or q in x["lecturerName"].lower()
            or q in (x.get("joinCode") or "").lower()
        ]
    return {"status": "success", "groups": items}
