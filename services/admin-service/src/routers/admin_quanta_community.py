# -*- coding: utf-8 -*-
"""Admin Quanta server-side community/Q-Group/forum action executor."""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy.orm import Session

from shared.db_compat import read_social_store

from ..models import AdminAuditLogDB
from ..shared import (
    get_auth_connection,
    get_doc_connection,
    get_support_connection,
)
from .admin_quanta_tools import _json_safe, _read_json_list_safe

def _execute_community_server_side(
    action_type: str,
    enriched: Dict[str, Any],
    db: Session,
    admin_email: str = "quizgen.ai.team@gmail.com",
) -> Tuple[Optional[str], Dict[str, Any]]:
    """Thực thi trực tiếp mọi tác vụ Diễn đàn & Q-Group vào JSON + Audit Log trước khi AI trả lời."""
    from fastapi import HTTPException as FastHTTPException
    from .community_admin import (
        ForumActionReq,
        ForumCommentReq,
        ForumCreateReq,
        QGroupActionReq,
        QGroupCreateReq,
        QGroupMemberReq,
        QGroupMessageReq,
        QGroupMsgActionReq,
        _audit,
        _find_post_index,
        _find_qgroup_index,
        _utc_iso,
        admin_add_forum_comment,
        admin_create_forum_post,
        admin_create_qgroup,
        admin_delete_forum_comment,
        admin_forum_post_action,
        admin_manage_qgroup_member,
        admin_qgroup_action,
        admin_qgroup_message_action,
        admin_send_qgroup_message,
    )
    from .power_controls import FORUM_POSTS_PATH, QGROUPS_PATH, _write_json_list

    actor = (admin_email or "quizgen.ai.team@gmail.com").strip().lower()
    act = str(enriched.get("action") or "").strip().lower()

    try:
        if action_type in {"create_qgroup", "moderate_qgroup", "qgroup_member", "qgroup_message"}:
            if act == "create":
                raw_members = enriched.get("members") or []
                if isinstance(raw_members, str):
                    raw_members = [s.strip() for s in re.split(r"[,;\n]", raw_members) if s.strip()]
                res = admin_create_qgroup(
                    QGroupCreateReq(
                        name=str(enriched.get("name") or enriched.get("groupName") or ""),
                        department=str(enriched.get("department") or "Ban Quản Trị Hệ Thống"),
                        description=str(enriched.get("description") or ""),
                        joinPolicy=str(enriched.get("joinPolicy") or "open"),
                        ownerEmail=str(enriched.get("ownerEmail") or actor),
                        ownerName=str(enriched.get("ownerName") or "Ban Quản Trị QuizGen AI"),
                        members=list(raw_members),
                        actor_email=actor,
                    ),
                    db=db,
                )
                grp = res["group"]
                enriched["groupId"] = grp["id"]
                enriched["groupIdOrName"] = grp["id"]
                enriched["groupName"] = grp["name"]
                enriched["groupCode"] = grp["code"]
                enriched["alreadyExecuted"] = True
                return None, enriched

            gid = str(enriched.get("groupId") or enriched.get("groupIdOrName") or "").strip()
            if act == "update":
                groups = _read_json_list_safe(QGROUPS_PATH)
                idx = _find_qgroup_index(groups, gid)
                if idx is None:
                    return f"Không tìm thấy nhóm Q-Group '{gid}'.", enriched
                grp = groups[idx]
                for field in ("name", "department", "description", "joinPolicy"):
                    if enriched.get(field) is not None and str(enriched.get(field)).strip() != "":
                        grp[field] = str(enriched[field]).strip()
                if enriched.get("groupName") and not enriched.get("name"):
                    grp["name"] = str(enriched["groupName"]).strip()
                if enriched.get("ownerEmail"):
                    new_owner = str(enriched["ownerEmail"]).strip().lower()
                    grp["ownerEmail"] = new_owner
                    members = [str(m).strip().lower() for m in (grp.get("members") or [])]
                    if new_owner not in members:
                        members.append(new_owner)
                        grp["members"] = members
                        grp["memberCount"] = len(members)
                grp["updatedAt"] = int(time.time() * 1000)
                _write_json_list(QGROUPS_PATH, groups)
                _audit(db, actor, "ADMIN_QGROUP_UPDATE", f"Quanta cập nhật nhóm {grp.get('name')}")
                enriched["groupName"] = grp.get("name")
                enriched["alreadyExecuted"] = True
                return None, enriched

            if act in {"lock", "unlock", "delete"}:
                admin_qgroup_action(gid, QGroupActionReq(action=act, actor_email=actor), db=db)
                enriched["alreadyExecuted"] = True
                return None, enriched

            member_map = {
                "add_member": "add", "remove_member": "remove",
                "make_admin": "make_admin", "remove_admin": "remove_admin",
                "transfer_owner": "transfer_owner",
                "approve_request": "approve_request", "reject_request": "reject_request",
            }
            if act in member_map:
                m_email = str(enriched.get("email") or "").strip().lower()
                if not m_email:
                    return "Thiếu email thành viên cần thao tác trong Q-Group.", enriched
                admin_manage_qgroup_member(gid, QGroupMemberReq(action=member_map[act], email=m_email, actor_email=actor), db=db)
                enriched["alreadyExecuted"] = True
                return None, enriched

            if act == "send_message":
                txt = str(enriched.get("content") or enriched.get("message") or "").strip()
                if not txt:
                    return "Thiếu nội dung tin nhắn gửi vào nhóm Q-Group.", enriched
                res = admin_send_qgroup_message(
                    gid,
                    QGroupMessageReq(content=txt, isPinned=bool(enriched.get("isPinned", False)), actor_email=actor),
                    db=db,
                )
                enriched["savedMessageId"] = res["message"]["id"]
                enriched["alreadyExecuted"] = True
                return None, enriched

            if act in {"pin_message", "unpin_message", "delete_message"}:
                groups = _read_json_list_safe(QGROUPS_PATH)
                idx = _find_qgroup_index(groups, gid)
                if idx is None:
                    return f"Không tìm thấy nhóm Q-Group '{gid}'.", enriched
                msgs = groups[idx].get("messages") or []
                if not msgs:
                    return "Nhóm Q-Group này chưa có tin nhắn nào để thao tác.", enriched
                msg_hint = str(enriched.get("messageId") or "").strip().lower()
                target_msg = None
                if not msg_hint or msg_hint in ("latest", "mới nhất"):
                    target_msg = msgs[-1]
                else:
                    target_msg = next(
                        (m for m in msgs if str(m.get("id") or "").lower() == msg_hint or msg_hint in str(m.get("content") or "").lower()),
                        None,
                    )
                if not target_msg:
                    return f"Không tìm thấy tin nhắn khớp '{msg_hint}' trong nhóm.", enriched
                sub_act = act.replace("_message", "")
                admin_qgroup_message_action(gid, target_msg["id"], QGroupMsgActionReq(action=sub_act, actor_email=actor), db=db)
                enriched["messageId"] = target_msg["id"]
                enriched["alreadyExecuted"] = True
                return None, enriched

            return f"Chưa hỗ trợ hành động Q-Group '{act}'.", enriched

        if action_type in {"create_forum_post", "moderate_forum", "forum_comment"}:
            if act == "create":
                res = admin_create_forum_post(
                    ForumCreateReq(
                        content=str(enriched.get("content") or ""),
                        tag=str(enriched.get("tag") or "Thông báo Quản trị"),
                        privacy=str(enriched.get("privacy") or "public"),
                        isPinned=bool(enriched.get("isPinned", True)),
                        isAnnouncement=bool(enriched.get("isAnnouncement", True)),
                        actor_email=actor,
                    ),
                    db=db,
                )
                post = res["post"]
                enriched["postId"] = post["id"]
                enriched["postIdOrTitle"] = post["id"]
                enriched["alreadyExecuted"] = True
                return None, enriched

            pid = str(enriched.get("postId") or enriched.get("postIdOrTitle") or "").strip()
            if act == "update":
                posts = _read_json_list_safe(FORUM_POSTS_PATH)
                idx = _find_post_index(posts, pid)
                if idx is None:
                    return f"Không tìm thấy bài viết Diễn đàn '{pid}'.", enriched
                if enriched.get("content"):
                    posts[idx]["content"] = str(enriched["content"]).strip()
                if enriched.get("tag"):
                    posts[idx]["tag"] = str(enriched["tag"]).strip()
                if enriched.get("privacy"):
                    posts[idx]["privacy"] = str(enriched["privacy"]).strip()
                posts[idx]["updatedAt"] = _utc_iso()
                _write_json_list(FORUM_POSTS_PATH, posts)
                _audit(db, actor, "ADMIN_FORUM_EDIT_POST", f"Quanta chỉnh sửa bài {posts[idx]['id']}")
                enriched["alreadyExecuted"] = True
                return None, enriched

            if act in {"pin", "unpin", "hide", "unhide", "lock_comments", "unlock_comments", "delete"}:
                admin_forum_post_action(
                    pid,
                    ForumActionReq(action=act, actor_email=actor, reason=str(enriched.get("reason") or "")),
                    db=db,
                )
                enriched["alreadyExecuted"] = True
                return None, enriched

            if act == "comment":
                txt = str(enriched.get("content") or enriched.get("message") or "").strip()
                if not txt:
                    return "Thiếu nội dung bình luận cần đăng.", enriched
                res = admin_add_forum_comment(pid, ForumCommentReq(content=txt, actor_email=actor), db=db)
                enriched["commentId"] = res["comment"]["id"]
                enriched["alreadyExecuted"] = True
                return None, enriched

            if act == "delete_comment":
                posts = _read_json_list_safe(FORUM_POSTS_PATH)
                idx = _find_post_index(posts, pid)
                if idx is None:
                    return f"Không tìm thấy bài viết '{pid}'.", enriched
                comments = posts[idx].get("comments") or []
                if not comments:
                    return "Bài viết này chưa có bình luận nào để xóa.", enriched
                c_hint = str(enriched.get("commentId") or "").strip().lower()
                target_c = (
                    comments[-1]
                    if (not c_hint or c_hint in ("latest", "mới nhất"))
                    else next(
                        (c for c in comments if str(c.get("id") or "").lower() == c_hint or c_hint in str(c.get("content") or "").lower()),
                        None,
                    )
                )
                if not target_c:
                    return f"Không tìm thấy bình luận khớp '{c_hint}'.", enriched
                admin_delete_forum_comment(pid, target_c["id"], actor_email=actor, db=db)
                enriched["commentId"] = target_c["id"]
                enriched["alreadyExecuted"] = True
                return None, enriched

            return f"Chưa hỗ trợ hành động Diễn đàn '{act}'.", enriched
    except FastHTTPException as he:
        return str(he.detail), enriched
    except Exception as exc:
        return f"Lỗi thực thi Diễn đàn/Q-Group trên server: {exc}", enriched

    return None, enriched
