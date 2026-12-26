import json
import random
import string
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import desc, or_, select
from sqlalchemy.orm import Session

from ..auth import (
    assert_email_owner,
    assert_group_member_or_staff,
    assert_group_owner,
    require_actor,
    require_admin_or_internal,
    require_staff_actor,
)
from ..database import get_db
from ..models import (
    StudentAttemptDB,
    StudyAssignmentDB,
    StudyGroupAnnouncementDB,
    StudyGroupDB,
    StudyGroupMemberDB,
    StudyGroupMessageDB,
)

router = APIRouter(prefix="/student/groups", tags=["StudyGroups"])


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

def _extract_join_code(raw: str) -> str:
    val = (raw or "").strip()
    if val.lower().startswith("http://") or val.lower().startswith("https://"):
        try:
            qs = parse_qs(urlparse(val).query)
            val = (qs.get("joinStudyGroup") or qs.get("joinGroup") or [val])[0]
        except Exception:
            pass
    return val.strip().lstrip("#").strip().upper()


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
