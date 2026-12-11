import json
import os
import random
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AdminAuditLogDB, AdminConfigDB
from .power_controls import FORUM_POSTS_PATH, QGROUPS_PATH, _read_json_list, _write_json_list
from ..shared import resolve_service_base_url
import urllib.request
import json

router = APIRouter(prefix="/community", tags=["Admin Community Management"])


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _find_post_index(posts: List[Dict[str, Any]], identifier: str) -> Optional[int]:
    key = (identifier or "").strip().lstrip("#").lower()
    if not key:
        return None
    for i, p in enumerate(posts):
        if str(p.get("id") or "").lower() == key:
            return i
    for i, p in enumerate(posts):
        pid = str(p.get("id") or "").lower()
        if pid.startswith(key) or pid.endswith(key):
            return i
    for i, p in enumerate(posts):
        hay = f"{p.get('title') or ''} {p.get('content') or ''} {p.get('tag') or ''} {p.get('authorName') or ''} {p.get('authorEmail') or ''}".lower()
        if key in hay:
            return i
    for i, p in enumerate(posts):
        pid = str(p.get("id") or "").strip().lower()
        author_name = str(p.get("authorName") or "").strip().lower()
        author_email = str(p.get("authorEmail") or "").strip().lower()
        if (pid and pid in key) or (len(author_name) >= 3 and author_name in key) or (len(author_email) >= 5 and author_email in key):
            return i
    return None


def _find_qgroup_index(groups: List[Dict[str, Any]], identifier: str) -> Optional[int]:
    key = (identifier or "").strip().lstrip("#").lower()
    if not key:
        return None
    for i, g in enumerate(groups):
        if str(g.get("id") or "").lower() == key or str(g.get("code") or "").lower() == key:
            return i
    for i, g in enumerate(groups):
        if str(g.get("name") or "").strip().lower() == key:
            return i
    for i, g in enumerate(groups):
        gid = str(g.get("id") or "").lower()
        gcode = str(g.get("code") or "").lower()
        gname = str(g.get("name") or "").lower()
        if gid.startswith(key) or gcode.startswith(key) or key in gname or gname in key:
            return i
    return None


def _audit(db: Session, actor: str, action: str, detail: str, severity: str = "info") -> None:
    db.add(
        AdminAuditLogDB(
            actor_email=actor or "quizgen.ai.team@gmail.com",
            action=action,
            detail=detail,
            severity=severity,
        )
    )
    db.commit()


def _load_community_flags(db: Session) -> Dict[str, bool]:
    row = db.query(AdminConfigDB).filter_by(key="system_master_config").first()
    flags = {"forum_enabled": True, "qgroup_enabled": True}
    if row and row.value:
        try:
            ff = json.loads(row.value).get("feature_flags") or {}
            flags["forum_enabled"] = ff.get("forum_enabled", True) is not False
            flags["qgroup_enabled"] = ff.get("qgroup_enabled", True) is not False
        except Exception:
            pass
    return flags


@router.get("/overview")
def get_community_admin_overview(db: Session = Depends(get_db)):
    """Trả về toàn bộ dữ liệu Diễn đàn, Q-Group & Kênh học tập HS/SV cho màn hình Quản trị tối cao."""
    posts = _read_json_list(FORUM_POSTS_PATH)
    groups = _read_json_list(QGROUPS_PATH)
    posts_sorted = sorted(posts, key=lambda p: (bool(p.get("isPinned", False)), str(p.get("createdAt") or "")), reverse=True)

    study_groups: List[Dict[str, Any]] = []
    try:
        student_url = f"{resolve_service_base_url(8009)}/student/groups/admin/overview"
        headers = {
            "X-Service-Caller": "admin-service",
            "X-User-Role": "admin",
        }
        internal_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
        if internal_secret:
            headers["X-Internal-Gateway-Secret"] = internal_secret
        req = urllib.request.Request(student_url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=2.5) as resp:
            if resp.status == 200:
                payload = json.loads(resp.read().decode("utf-8"))
                study_groups = payload.get("groups") or []
    except Exception:
        study_groups = []

    return {
        "status": "success",
        "forumPosts": posts_sorted,
        "qgroups": groups,
        "studyGroups": study_groups,
        "systemFlags": _load_community_flags(db),
    }


class ForumCreateReq(BaseModel):
    content: str
    tag: Optional[str] = "Thông báo Quản trị"
    privacy: Optional[str] = "public"
    isPinned: Optional[bool] = True
    isAnnouncement: Optional[bool] = True
    actor_email: Optional[str] = "quizgen.ai.team@gmail.com"
    actor_name: Optional[str] = "Ban Quản Trị QuizGen AI"


@router.post("/forum/posts")
def admin_create_forum_post(req: ForumCreateReq, db: Session = Depends(get_db)):
    content = (req.content or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="Nội dung bài viết không được để trống.")
    posts = _read_json_list(FORUM_POSTS_PATH)
    now_ms = int(time.time() * 1000)
    post = {
        "id": f"post-adm-{now_ms}",
        "authorEmail": (req.actor_email or "quizgen.ai.team@gmail.com").strip().lower(),
        "authorName": (req.actor_name or "Ban Quản Trị QuizGen AI").strip(),
        "authorTitle": "Admin",
        "authorRole": "Ban Quản Trị",
        "authorAvatarUrl": "",
        "department": "Ban Quản trị Hệ thống",
        "timestamp": "Vừa xong",
        "createdAt": _utc_iso(),
        "tag": (req.tag or "Thông báo Quản trị").strip(),
        "privacy": (req.privacy or "public").strip(),
        "content": content,
        "likes": 0,
        "likedByEmails": [],
        "bookmarkedByEmails": [],
        "comments": [],
        "isPinned": bool(req.isPinned),
        "isHidden": False,
        "commentsLocked": False,
        "isAnnouncement": bool(req.isAnnouncement),
    }
    posts.insert(0, post)
    _write_json_list(FORUM_POSTS_PATH, posts)
    _audit(db, post["authorEmail"], "ADMIN_FORUM_CREATE_POST", f"Đăng bài quản trị: {content[:80]}")
    return {"status": "success", "post": post}


@router.put("/forum/posts/{post_id}")
async def admin_update_forum_post(post_id: str, request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    posts = _read_json_list(FORUM_POSTS_PATH)
    idx = _find_post_index(posts, post_id)
    post = posts[idx] if idx is not None else None
    if not post:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết.")
    if "content" in payload:
        c = str(payload["content"]).strip()
        if not c:
            raise HTTPException(status_code=400, detail="Nội dung không được để trống.")
        post["content"] = c
    if "tag" in payload:
        post["tag"] = str(payload["tag"]).strip()
    if "privacy" in payload:
        post["privacy"] = str(payload["privacy"]).strip()
    post["updatedAt"] = _utc_iso()
    _write_json_list(FORUM_POSTS_PATH, posts)
    _audit(db, str(payload.get("actor_email") or "quizgen.ai.team@gmail.com"), "ADMIN_FORUM_EDIT_POST", f"Chỉnh sửa bài {post_id}")
    return {"status": "success", "post": post}


class ForumActionReq(BaseModel):
    action: str  # pin | unpin | hide | unhide | lock_comments | unlock_comments | delete
    actor_email: Optional[str] = "quizgen.ai.team@gmail.com"
    reason: Optional[str] = ""


@router.post("/forum/posts/{post_id}/action")
def admin_forum_post_action(post_id: str, req: ForumActionReq, db: Session = Depends(get_db)):
    posts = _read_json_list(FORUM_POSTS_PATH)
    idx = _find_post_index(posts, post_id)
    if idx is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết.")
    real_post_id = str(posts[idx].get("id") or post_id)
    act = (req.action or "").strip().lower()
    if act == "delete":
        posts.pop(idx)
    elif act == "pin":
        posts[idx]["isPinned"] = True
    elif act == "unpin":
        posts[idx]["isPinned"] = False
    elif act == "hide":
        posts[idx]["isHidden"] = True
    elif act == "unhide":
        posts[idx]["isHidden"] = False
    elif act == "lock_comments":
        posts[idx]["commentsLocked"] = True
    elif act == "unlock_comments":
        posts[idx]["commentsLocked"] = False
    else:
        raise HTTPException(status_code=400, detail=f"Hành động không hợp lệ: {act}")
    _write_json_list(FORUM_POSTS_PATH, posts)
    _audit(
        db,
        req.actor_email or "quizgen.ai.team@gmail.com",
        f"ADMIN_FORUM_{act.upper()}",
        f"Thao tác {act} bài viết {real_post_id}. {req.reason or ''}".strip(),
        severity="critical" if act == "delete" else "warning",
    )
    return {"status": "success", "postId": real_post_id, "message": f"Đã thực hiện '{act}' trên bài viết."}


class ForumCommentReq(BaseModel):
    content: str
    actor_email: Optional[str] = "quizgen.ai.team@gmail.com"
    actor_name: Optional[str] = "Ban Quản Trị QuizGen AI"


@router.post("/forum/posts/{post_id}/comments")
def admin_add_forum_comment(post_id: str, req: ForumCommentReq, db: Session = Depends(get_db)):
    text = (req.content or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Nội dung bình luận không được để trống.")
    posts = _read_json_list(FORUM_POSTS_PATH)
    idx = _find_post_index(posts, post_id)
    post = posts[idx] if idx is not None else None
    if not post:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết.")
    comments = post.setdefault("comments", [])
    comment = {
        "id": f"c-adm-{int(time.time() * 1000)}",
        "authorEmail": (req.actor_email or "quizgen.ai.team@gmail.com").strip().lower(),
        "authorName": (req.actor_name or "Ban Quản Trị QuizGen AI").strip(),
        "authorTitle": "Admin",
        "authorRole": "Ban Quản Trị",
        "content": text,
        "timestamp": "Vừa xong",
        "createdAt": _utc_iso(),
    }
    comments.append(comment)
    _write_json_list(FORUM_POSTS_PATH, posts)
    _audit(db, comment["authorEmail"], "ADMIN_FORUM_COMMENT", f"Bình luận bài {post_id}: {text[:80]}")
    return {"status": "success", "comment": comment}


@router.delete("/forum/posts/{post_id}/comments/{comment_id}")
def admin_delete_forum_comment(post_id: str, comment_id: str, actor_email: str = "quizgen.ai.team@gmail.com", db: Session = Depends(get_db)):
    posts = _read_json_list(FORUM_POSTS_PATH)
    idx = _find_post_index(posts, post_id)
    post = posts[idx] if idx is not None else None
    if not post:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết.")
    before = len(post.get("comments") or [])
    post["comments"] = [c for c in (post.get("comments") or []) if str(c.get("id")) != comment_id]
    if len(post["comments"]) == before:
        raise HTTPException(status_code=404, detail="Không tìm thấy bình luận cần xóa.")
    _write_json_list(FORUM_POSTS_PATH, posts)
    _audit(db, actor_email, "ADMIN_FORUM_DELETE_COMMENT", f"Xóa bình luận {comment_id} trong bài {post_id}", severity="warning")
    return {"status": "success", "message": "Đã xóa bình luận."}


class QGroupCreateReq(BaseModel):
    name: str
    department: Optional[str] = "Khoa / Bộ môn"
    description: Optional[str] = ""
    joinPolicy: Optional[str] = "open"
    ownerEmail: Optional[str] = "quizgen.ai.team@gmail.com"
    ownerName: Optional[str] = "Ban Quản Trị QuizGen AI"
    members: Optional[List[str]] = []
    actor_email: Optional[str] = "quizgen.ai.team@gmail.com"


@router.post("/qgroups")
def admin_create_qgroup(req: QGroupCreateReq, db: Session = Depends(get_db)):
    name = (req.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Tên nhóm Q-Group không được để trống.")
    groups = _read_json_list(QGROUPS_PATH)
    now_ms = int(time.time() * 1000)
    owner = (req.ownerEmail or req.actor_email or "quizgen.ai.team@gmail.com").strip().lower()
    raw_members = [str(m).strip().lower() for m in (req.members or []) if str(m).strip()]
    members_list = list(dict.fromkeys([owner] + raw_members))
    new_group = {
        "id": f"qg-adm-{now_ms}",
        "code": f"QG{random.randint(10000, 99999)}",
        "name": name,
        "department": (req.department or "Ban Quản trị Hệ thống").strip(),
        "description": (req.description or "").strip(),
        "ownerEmail": owner,
        "ownerName": (req.ownerName or owner.split("@")[0]).strip(),
        "joinPolicy": (req.joinPolicy or "open").strip(),
        "memberCount": len(members_list),
        "members": members_list,
        "admins": [owner],
        "pendingRequests": [],
        "messages": [
            {
                "id": f"msg-adm-{now_ms}",
                "senderEmail": owner,
                "senderName": req.ownerName or "Ban Quản Trị QuizGen AI",
                "senderRole": "ADMIN",
                "text": f"Nhóm \"{name}\" đã được Ban Quản Trị khởi tạo.",
                "content": f"Nhóm \"{name}\" đã được Ban Quản Trị khởi tạo.",
                "timestamp": datetime.now().strftime("%H:%M"),
                "createdAt": _utc_iso(),
                "isPinned": True,
            }
        ],
        "isLocked": False,
        "updatedAt": now_ms,
    }
    groups.insert(0, new_group)
    _write_json_list(QGROUPS_PATH, groups)
    _audit(db, req.actor_email or owner, "ADMIN_QGROUP_CREATE", f"Tạo nhóm Q-Group '{name}' ({new_group['code']})")
    return {"status": "success", "group": new_group}


@router.put("/qgroups/{group_id}")
async def admin_update_qgroup(group_id: str, request: Request, db: Session = Depends(get_db)):
    payload = await request.json()
    groups = _read_json_list(QGROUPS_PATH)
    idx = _find_qgroup_index(groups, group_id)
    grp = groups[idx] if idx is not None else None
    if not grp:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm Q-Group.")
    for field in ("name", "department", "description", "joinPolicy"):
        if field in payload and payload[field] is not None:
            grp[field] = str(payload[field]).strip()
    if "isLocked" in payload:
        grp["isLocked"] = bool(payload["isLocked"])
    if payload.get("ownerEmail"):
        new_owner = str(payload["ownerEmail"]).strip().lower()
        grp["ownerEmail"] = new_owner
        members = [str(m).strip().lower() for m in (grp.get("members") or [])]
        if new_owner not in members:
            members.append(new_owner)
            grp["members"] = members
            grp["memberCount"] = len(members)
    grp["updatedAt"] = int(time.time() * 1000)
    _write_json_list(QGROUPS_PATH, groups)
    _audit(db, str(payload.get("actor_email") or "quizgen.ai.team@gmail.com"), "ADMIN_QGROUP_UPDATE", f"Cập nhật thông tin nhóm {grp.get('name')}")
    return {"status": "success", "group": grp}


class QGroupActionReq(BaseModel):
    action: str  # lock | unlock | delete
    actor_email: Optional[str] = "quizgen.ai.team@gmail.com"


@router.post("/qgroups/{group_id}/action")
def admin_qgroup_action(group_id: str, req: QGroupActionReq, db: Session = Depends(get_db)):
    groups = _read_json_list(QGROUPS_PATH)
    idx = _find_qgroup_index(groups, group_id)
    if idx is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm Q-Group.")
    real_group_id = str(groups[idx].get("id") or group_id)
    gname = groups[idx].get("name") or group_id
    act = (req.action or "").strip().lower()
    if act == "delete":
        groups.pop(idx)
    elif act == "lock":
        groups[idx]["isLocked"] = True
    elif act == "unlock":
        groups[idx]["isLocked"] = False
    else:
        raise HTTPException(status_code=400, detail=f"Hành động không hợp lệ: {act}")
    _write_json_list(QGROUPS_PATH, groups)
    _audit(
        db,
        req.actor_email or "quizgen.ai.team@gmail.com",
        f"ADMIN_QGROUP_{act.upper()}",
        f"Thao tác {act} nhóm {gname}",
        severity="critical" if act == "delete" else "warning",
    )
    return {"status": "success", "message": f"Đã thực hiện '{act}' trên nhóm {gname}."}


class QGroupMemberReq(BaseModel):
    action: str  # add | remove | make_admin | remove_admin | transfer_owner | approve_request | reject_request
    email: str
    actor_email: Optional[str] = "quizgen.ai.team@gmail.com"


@router.post("/qgroups/{group_id}/members")
def admin_manage_qgroup_member(group_id: str, req: QGroupMemberReq, db: Session = Depends(get_db)):
    target_email = (req.email or "").strip().lower()
    if not target_email:
        raise HTTPException(status_code=400, detail="Vui lòng nhập email thành viên.")
    groups = _read_json_list(QGROUPS_PATH)
    idx = _find_qgroup_index(groups, group_id)
    grp = groups[idx] if idx is not None else None
    if not grp:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm Q-Group.")

    members = [str(m).strip().lower() for m in (grp.get("members") or [])]
    admins = [str(a).strip().lower() for a in (grp.get("admins") or [])]
    pending = grp.get("pendingRequests") or []
    act = (req.action or "").strip().lower()

    if act == "add":
        if target_email not in members:
            members.append(target_email)
    elif act == "remove":
        members = [m for m in members if m != target_email]
        admins = [a for a in admins if a != target_email]
    elif act == "make_admin":
        if target_email not in members:
            members.append(target_email)
        if target_email not in admins:
            admins.append(target_email)
    elif act == "remove_admin":
        admins = [a for a in admins if a != target_email]
    elif act == "transfer_owner":
        if target_email not in members:
            members.append(target_email)
        grp["ownerEmail"] = target_email
    elif act == "approve_request":
        if target_email not in members:
            members.append(target_email)
        pending = [r for r in pending if str((r.get("email") if isinstance(r, dict) else r) or "").strip().lower() != target_email]
    elif act == "reject_request":
        pending = [r for r in pending if str((r.get("email") if isinstance(r, dict) else r) or "").strip().lower() != target_email]
    else:
        raise HTTPException(status_code=400, detail=f"Hành động thành viên không hợp lệ: {act}")

    grp["members"] = members
    grp["admins"] = admins
    grp["pendingRequests"] = pending
    grp["memberCount"] = len(members)
    grp["updatedAt"] = int(time.time() * 1000)
    _write_json_list(QGROUPS_PATH, groups)
    _audit(db, req.actor_email or "quizgen.ai.team@gmail.com", f"ADMIN_QGROUP_MEMBER_{act.upper()}", f"{act} {target_email} ở nhóm {grp.get('name')}")
    return {"status": "success", "group": grp}


class QGroupMessageReq(BaseModel):
    content: str
    isPinned: Optional[bool] = False
    actor_email: Optional[str] = "quizgen.ai.team@gmail.com"
    actor_name: Optional[str] = "Ban Quản Trị QuizGen AI"


@router.post("/qgroups/{group_id}/messages")
def admin_send_qgroup_message(group_id: str, req: QGroupMessageReq, db: Session = Depends(get_db)):
    text = (req.content or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Nội dung tin nhắn không được để trống.")
    groups = _read_json_list(QGROUPS_PATH)
    idx = _find_qgroup_index(groups, group_id)
    grp = groups[idx] if idx is not None else None
    if not grp:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm Q-Group.")
    now_ms = int(time.time() * 1000)
    msg = {
        "id": f"msg-adm-{now_ms}",
        "senderEmail": (req.actor_email or "quizgen.ai.team@gmail.com").strip().lower(),
        "senderName": (req.actor_name or "Ban Quản Trị QuizGen AI").strip(),
        "senderRole": "ADMIN",
        "text": text,
        "content": text,
        "timestamp": datetime.now().strftime("%H:%M"),
        "createdAt": _utc_iso(),
        "isPinned": bool(req.isPinned),
    }
    grp.setdefault("messages", []).append(msg)
    grp["updatedAt"] = now_ms
    _write_json_list(QGROUPS_PATH, groups)
    _audit(db, msg["senderEmail"], "ADMIN_QGROUP_SEND_MSG", f"Gửi thông báo vào nhóm {grp.get('name')}: {text[:80]}")
    return {"status": "success", "message": msg}


class QGroupMsgActionReq(BaseModel):
    action: str  # pin | unpin | delete
    actor_email: Optional[str] = "quizgen.ai.team@gmail.com"


@router.post("/qgroups/{group_id}/messages/{message_id}/action")
def admin_qgroup_message_action(group_id: str, message_id: str, req: QGroupMsgActionReq, db: Session = Depends(get_db)):
    groups = _read_json_list(QGROUPS_PATH)
    idx_g = _find_qgroup_index(groups, group_id)
    grp = groups[idx_g] if idx_g is not None else None
    if not grp:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm Q-Group.")
    msgs = grp.get("messages") or []
    idx = next((i for i, m in enumerate(msgs) if str(m.get("id")) == message_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn.")
    act = (req.action or "").strip().lower()
    if act == "delete":
        msgs.pop(idx)
    elif act == "pin":
        msgs[idx]["isPinned"] = True
    elif act == "unpin":
        msgs[idx]["isPinned"] = False
    else:
        raise HTTPException(status_code=400, detail="Hành động không hợp lệ.")
    grp["messages"] = msgs
    grp["updatedAt"] = int(time.time() * 1000)
    _write_json_list(QGROUPS_PATH, groups)
    _audit(db, req.actor_email or "quizgen.ai.team@gmail.com", f"ADMIN_QGROUP_MSG_{act.upper()}", f"Thao tác {act} tin nhắn {message_id} trong {grp.get('name')}", severity="warning")
    return {"status": "success", "message": f"Đã thực hiện '{act}' trên tin nhắn."}
