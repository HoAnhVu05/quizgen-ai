# -*- coding: utf-8 -*-
"""Admin Quanta virtual-hand validator, support ticket executor, and community executor."""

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
    get_exam_connection,
    get_payment_connection,
    get_support_connection,
)
from .admin_quanta_tools import (
    _json_safe,
    _read_json_list_safe,
    _tool_lookup_admin_users,
    _tool_lookup_support_tickets,
)

_ACTION_TYPE_ALIAS_MAP: Dict[str, Tuple[str, Optional[str]]] = {
    "pin_post": ("moderate_forum", "pin"),
    "pin_forum_post": ("moderate_forum", "pin"),
    "forum_pin": ("moderate_forum", "pin"),
    "unpin_post": ("moderate_forum", "unpin"),
    "unpin_forum_post": ("moderate_forum", "unpin"),
    "hide_post": ("moderate_forum", "hide"),
    "hide_forum_post": ("moderate_forum", "hide"),
    "unhide_post": ("moderate_forum", "unhide"),
    "unhide_forum_post": ("moderate_forum", "unhide"),
    "delete_post": ("moderate_forum", "delete"),
    "delete_forum_post": ("moderate_forum", "delete"),
    "edit_post": ("moderate_forum", "update"),
    "edit_forum_post": ("moderate_forum", "update"),
    "update_forum_post": ("moderate_forum", "update"),
    "lock_forum_comments": ("moderate_forum", "lock_comments"),
    "unlock_forum_comments": ("moderate_forum", "unlock_comments"),
    "moderate_forum_post": ("moderate_forum", None),
    "forum_action": ("moderate_forum", None),
    "add_forum_comment": ("forum_comment", "comment"),
    "reply_forum_post": ("forum_comment", "comment"),
    "pin_qgroup_message": ("qgroup_message", "pin_message"),
    "unpin_qgroup_message": ("qgroup_message", "unpin_message"),
    "delete_qgroup_message": ("qgroup_message", "delete_message"),
    "send_qgroup_message": ("qgroup_message", "send_message"),
    "add_qgroup_member": ("qgroup_member", "add_member"),
    "remove_qgroup_member": ("qgroup_member", "remove_member"),
    "delete_qgroup": ("moderate_qgroup", "delete"),
    "lock_qgroup": ("moderate_qgroup", "lock"),
    "unlock_qgroup": ("moderate_qgroup", "unlock"),
    "edit_qgroup": ("moderate_qgroup", "update"),
    "update_qgroup": ("moderate_qgroup", "update"),
    "update_user_role": ("change_user_role", None),
    "set_user_role": ("change_user_role", None),
    "grant_role": ("change_user_role", None),
}

def _normalize_admin_action_type(action_type: str, payload: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    norm = (action_type or "").strip()
    if norm.startswith("admin_"):
        norm = norm[len("admin_"):]
    out_payload = dict(payload or {})
    mapped = _ACTION_TYPE_ALIAS_MAP.get(norm.lower())
    if mapped:
        canonical_type, inferred_sub_act = mapped
        if inferred_sub_act and not out_payload.get("action"):
            out_payload["action"] = inferred_sub_act
        return canonical_type, out_payload
    return norm, out_payload


def _validate_and_enrich_virtual_hand(
    action_type: str, target_name: str, payload: Dict[str, Any]
) -> Tuple[Optional[str], Dict[str, Any], str]:
    """Chống ảo giác: xác thực & điền đủ ID/email thật từ DB trước khi gửi virtual_hands ra Frontend."""
    enriched = dict(payload or {})
    resolved_target = (target_name or "").strip()

    user_actions = {
        "grant_plan", "lock_user", "unlock_user", "delete_user", "reset_password",
        "revoke_session", "inspect_user", "change_user_role", "update_user_permissions",
    }
    if action_type in user_actions:
        hint = str(enriched.get("userEmail") or enriched.get("userIdOrEmail") or resolved_target).strip()
        if not hint:
            return "Thiếu email hoặc tên tài khoản mục tiêu. Hãy gọi lookup_admin_users và hỏi lại Admin.", enriched, resolved_target
        res = _tool_lookup_admin_users(hint)
        users = res["users"]
        if not users:
            return (
                f"KHÔNG tìm thấy tài khoản nào khớp '{hint}' trong auth.db. "
                "Tuyệt đối không giả vờ đã thực thi; hãy báo đúng không tìm thấy tài khoản và liệt kê các email có sẵn từ lookup_admin_users.",
                enriched,
                resolved_target,
            )
        exact = next((u for u in users if u["email"].lower() == hint.lower() or u["id"].lower() == hint.lower()), users[0])
        enriched["userId"] = exact["id"]
        enriched["userEmail"] = exact["email"]
        enriched["userIdOrEmail"] = exact["email"]
        enriched["userFullName"] = exact["fullName"]
        resolved_target = exact["email"]

        if action_type == "change_user_role":
            raw_role = str(enriched.get("role") or "lecturer").strip().lower()
            role_aliases = {
                "lecturer": "lecturer", "giảng viên": "lecturer", "giang vien": "lecturer",
                "head_of_department": "head_of_department", "hod": "head_of_department",
                "trưởng bộ môn": "head_of_department", "truong bo mon": "head_of_department",
                "admin": "admin", "quản trị viên": "admin", "quan tri vien": "admin",
            }
            enriched["role"] = role_aliases.get(raw_role, "head_of_department" if "head" in raw_role or "trưởng" in raw_role else ("admin" if "admin" in raw_role else "lecturer"))

    elif action_type == "activate_theme":
        raw_theme = str(
            enriched.get("themeId")
            or enriched.get("theme_id")
            or enriched.get("theme")
            or enriched.get("id")
            or resolved_target
            or "default"
        ).strip().lower()
        theme_aliases = {
            "default": "default", "mac dinh": "default", "mặc định": "default",
            "spring": "spring", "tet": "spring", "tết": "spring", "mua xuan": "spring", "mùa xuân": "spring",
            "summer": "summer", "mua ha": "summer", "mùa hạ": "summer", "mua he": "summer", "mùa hè": "summer",
            "autumn": "autumn", "mua thu": "autumn", "mùa thu": "autumn", "thu": "autumn",
            "winter": "winter", "mua dong": "winter", "mùa đông": "winter", "đông": "winter",
            "victory_30_4": "victory_30_4", "30/4": "victory_30_4", "30-4": "victory_30_4",
            "national_day_2_9": "national_day_2_9", "2/9": "national_day_2_9", "2-9": "national_day_2_9", "quốc khánh": "national_day_2_9",
        }
        canonical_theme = theme_aliases.get(raw_theme)
        if not canonical_theme:
            for k, v in theme_aliases.items():
                if k in raw_theme:
                    canonical_theme = v
                    break
        canonical_theme = canonical_theme or "default"
        enriched["themeId"] = canonical_theme
        resolved_target = canonical_theme

        if action_type == "grant_plan":
            raw_tier = str(enriched.get("planTier") or "PRO_MONTH").upper()
            if raw_tier in ("PRO", "STANDARD", "PRO_MONTH"):
                enriched["planTier"] = "PRO_MONTH"
            elif raw_tier in ("PRO_YEAR", "YEAR"):
                enriched["planTier"] = "PRO_YEAR"
            elif raw_tier == "ENTERPRISE":
                enriched["planTier"] = "ENTERPRISE"
            else:
                enriched["planTier"] = "FREE"
            enriched["durationDays"] = int(enriched.get("durationDays") or (365 if enriched["planTier"] == "PRO_YEAR" else 30))

    if action_type in {"resolve_ticket", "reply_ticket"}:
        hint = str(
            enriched.get("ticketId")
            or enriched.get("ticketCode")
            or enriched.get("ticketIdOrCode")
            or resolved_target
        ).strip().lstrip("#").lower()
        t_list = _tool_lookup_support_tickets("")["tickets"]
        if not t_list:
            return "Hiện không có phiếu hỗ trợ nào trong support.db.", enriched, resolved_target
        exact_tk = None
        if not hint or hint == "latest":
            exact_tk = next((t for t in t_list if t.get("status") in ("OPEN", "IN_PROGRESS")), t_list[0])
        else:
            exact_tk = next(
                (
                    t for t in t_list
                    if str(t.get("id") or "").lower() == hint
                    or str(t.get("id") or "").lower().startswith(hint)
                    or str(t.get("ticket_code") or "").lower() == hint
                    or str(t.get("user_email") or "").lower() == hint
                    or hint in str(t.get("user_email") or "").lower()
                    or hint in str(t.get("subject") or "").lower()
                ),
                None,
            )
        if not exact_tk:
            avail = ", ".join(f"{t.get('shortCode')} ({t.get('user_email')} - {t.get('subject')})" for t in t_list[:6])
            return (
                f"KHÔNG tìm thấy phiếu hỗ trợ khớp '{hint}' trong support.db. "
                f"Các phiếu đang có: {avail}. Hãy chọn đúng phiếu có thật.",
                enriched,
                resolved_target,
            )
        enriched["ticketId"] = exact_tk["id"]
        enriched["ticketCode"] = exact_tk.get("ticket_code") or exact_tk["shortCode"]
        enriched["ticketIdOrCode"] = exact_tk["id"]
        enriched["ticketSubject"] = exact_tk.get("subject") or ""
        enriched["userEmail"] = exact_tk.get("user_email") or ""
        if action_type == "reply_ticket" and not enriched.get("replyMessage"):
            enriched["replyMessage"] = str(enriched.get("message") or enriched.get("content") or "").strip()
        resolved_target = exact_tk["shortCode"]

    qgroup_actions = {"create_qgroup", "moderate_qgroup", "qgroup_member", "qgroup_message"}
    if action_type in qgroup_actions:
        from .community_admin import _find_qgroup_index
        from .power_controls import QGROUPS_PATH

        raw_act = str(enriched.get("action") or "").strip().lower()
        if action_type == "create_qgroup" and not raw_act:
            raw_act = "create"
        elif action_type == "qgroup_member" and not raw_act:
            raw_act = "add_member"
        elif action_type == "qgroup_message" and not raw_act:
            raw_act = "send_message"

        act_aliases = {
            "create_group": "create", "new": "create", "add_group": "create",
            "edit": "update", "update_group": "update", "rename": "update",
            "lock_group": "lock", "unlock_group": "unlock", "delete_group": "delete", "remove_group": "delete",
            "add": "add_member", "invite": "add_member", "remove": "remove_member", "kick": "remove_member",
            "promote": "make_admin", "demote": "remove_admin", "message": "send_message", "announce": "send_message",
            "post_message": "send_message",
        }
        norm_act = act_aliases.get(raw_act, raw_act or "lock")
        if norm_act == "add" and (enriched.get("email") or enriched.get("memberEmail")):
            norm_act = "add_member"
        enriched["action"] = norm_act

        if norm_act == "create":
            gname = str(enriched.get("name") or enriched.get("groupName") or resolved_target or "").strip()
            if not gname:
                return "Thiếu tên nhóm Q-Group cần tạo. Vui lòng cung cấp tên nhóm.", enriched, resolved_target
            enriched["name"] = gname
            enriched["groupName"] = gname
            resolved_target = gname
        else:
            groups = _read_json_list_safe(QGROUPS_PATH)
            hint = str(enriched.get("groupId") or enriched.get("groupIdOrName") or enriched.get("groupName") or enriched.get("name") or resolved_target).strip()
            idx = _find_qgroup_index(groups, hint)
            if idx is None:
                avail = ", ".join(f"{g.get('name')} ({g.get('code') or g.get('id')})" for g in groups[:8])
                return f"KHÔNG tìm thấy nhóm Q-Group nào khớp '{hint}'. Các nhóm đang có: {avail or 'trống'}.", enriched, resolved_target
            grp = groups[idx]
            enriched["groupId"] = grp["id"]
            enriched["groupIdOrName"] = grp["id"]
            enriched["groupName"] = grp.get("name") or grp["id"]
            enriched["groupCode"] = grp.get("code") or ""
            resolved_target = grp.get("name") or grp["id"]

            member_actions = {"add_member", "remove_member", "make_admin", "remove_admin", "transfer_owner", "approve_request", "reject_request"}
            if norm_act in member_actions:
                m_hint = str(enriched.get("email") or enriched.get("memberEmail") or enriched.get("userEmail") or "").strip()
                if m_hint and "@" not in m_hint:
                    u_matches = _tool_lookup_admin_users(m_hint)["users"]
                    if u_matches:
                        m_hint = u_matches[0]["email"]
                enriched["email"] = m_hint.lower()

    forum_actions = {"create_forum_post", "moderate_forum", "forum_comment"}
    if action_type in forum_actions:
        from .community_admin import _find_post_index
        from .power_controls import FORUM_POSTS_PATH

        raw_act = str(enriched.get("action") or "").strip().lower()
        if action_type == "create_forum_post" and not raw_act:
            raw_act = "create"
        elif action_type == "forum_comment" and not raw_act:
            raw_act = "comment"

        f_aliases = {
            "create_post": "create", "new_post": "create", "post": "create",
            "edit": "update", "edit_post": "update", "update_post": "update",
            "pin_post": "pin", "ghim": "pin", "unpin_post": "unpin", "bỏ ghim": "unpin", "bo ghim": "unpin",
            "hide_post": "hide", "ẩn": "hide", "an": "hide", "unhide_post": "unhide", "hiện": "unhide", "hien": "unhide",
            "lock": "lock_comments", "khóa bình luận": "lock_comments", "unlock": "unlock_comments", "mở khóa bình luận": "unlock_comments",
            "delete_post": "delete", "remove": "delete", "xóa": "delete", "xoa": "delete",
            "add_comment": "comment", "reply": "comment", "remove_comment": "delete_comment",
        }
        norm_act = f_aliases.get(raw_act, raw_act or "hide")
        enriched["action"] = norm_act

        if norm_act == "create":
            raw_title = str(enriched.get("title") or "").strip()
            raw_content = str(enriched.get("content") or enriched.get("message") or "").strip()
            if raw_title and raw_content and raw_title.lower() not in raw_content.lower():
                txt = f"{raw_title}\n{raw_content}"
            else:
                txt = raw_content or raw_title or str(resolved_target or "").strip()
            if not txt:
                return "Thiếu nội dung bài viết cần đăng lên Diễn đàn.", enriched, resolved_target
            enriched["content"] = txt
            resolved_target = txt[:60]
        else:
            posts = _read_json_list_safe(FORUM_POSTS_PATH)
            hint = str(enriched.get("postId") or enriched.get("postIdOrTitle") or resolved_target).strip()
            idx = _find_post_index(posts, hint)
            if idx is None and hint in ("", "latest", "mới nhất"):
                idx = 0 if posts else None
            if idx is None:
                avail = ", ".join(f"{p.get('id')} ({str(p.get('content') or '')[:35]}...)" for p in posts[:6])
                return f"KHÔNG tìm thấy bài viết Diễn đàn khớp '{hint}'. Các bài đang có: {avail or 'trống'}.", enriched, resolved_target
            p_obj = posts[idx]
            enriched["postId"] = p_obj["id"]
            enriched["postIdOrTitle"] = p_obj["id"]
            resolved_target = str(p_obj.get("content") or p_obj["id"])[:45]

    return None, enriched, resolved_target


async def _execute_support_ticket_server_side(
    action_type: str,
    enriched: Dict[str, Any],
    admin_email: str = "quizgen.ai.team@gmail.com",
) -> Tuple[Optional[str], Dict[str, Any]]:
    """Thực thi gửi tin nhắn & cập nhật trạng thái ticket trực tiếp tới support-service trước khi AI trả lời."""
    tid = str(enriched.get("ticketId") or "").strip()
    if not tid:
        return "Thiếu ticketId thực tế để gửi phản hồi.", enriched

    reply_text = str(
        enriched.get("replyMessage")
        or enriched.get("reply")
        or enriched.get("message")
        or enriched.get("content")
        or ""
    ).strip()
    target_status = str(enriched.get("status") or "").strip().upper()

    if action_type == "reply_ticket" and not reply_text:
        return "Thiếu nội dung replyMessage để gửi cho giảng viên.", enriched

    support_url = os.getenv("SUPPORT_SERVICE_URL", "http://127.0.0.1:8008").rstrip("/")
    gw_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    headers = {
        "Content-Type": "application/json",
        "x-user-role": "ADMIN",
        "x-user-email": (admin_email or "quizgen.ai.team@gmail.com").strip().lower(),
        "x-user-id": "usr-adm-quizgen",
    }
    if gw_secret:
        headers["X-Internal-Gateway-Secret"] = gw_secret

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            t_res = await client.get(f"{support_url}/tickets/{tid}", headers=headers)
            if t_res.status_code != 200:
                return f"Không đọc được hồ sơ phiếu {tid} trên support-service (HTTP {t_res.status_code}).", enriched
            tk_live = t_res.json()
            cur_status = str(tk_live.get("status") or "OPEN").upper()
            had_first_reply = bool(tk_live.get("first_responded_at"))
            reopened = False

            if reply_text and cur_status in ("CLOSED", "CANCELLED"):
                ro_res = await client.patch(
                    f"{support_url}/tickets/{tid}/status",
                    headers=headers,
                    json={"status": "IN_PROGRESS", "note": "Mở lại tạm thời để Admin Quanta phản hồi"},
                )
                if ro_res.status_code >= 400:
                    return f"Không mở lại được phiếu đã đóng (HTTP {ro_res.status_code}: {ro_res.text[:160]}).", enriched
                cur_status = "IN_PROGRESS"
                reopened = True

            if reply_text:
                m_res = await client.post(
                    f"{support_url}/tickets/{tid}/messages",
                    headers=headers,
                    json={
                        "message_body": reply_text,
                        "content": reply_text,
                        "message": reply_text,
                        "is_internal_note": False,
                    },
                )
                if m_res.status_code >= 400:
                    return f"Gửi tin nhắn thất bại trên support-service (HTTP {m_res.status_code}: {m_res.text[:180]}).", enriched
                msg_data = m_res.json()
                enriched["savedMessageId"] = msg_data.get("id")
                if not had_first_reply:
                    cur_status = "WAITING_USER"

            if target_status and (target_status != cur_status or reopened):
                s_res = await client.patch(
                    f"{support_url}/tickets/{tid}/status",
                    headers=headers,
                    json={
                        "status": target_status,
                        "note": f"Cập nhật bởi Quanta Admin ({admin_email})",
                    },
                )
                if s_res.status_code >= 400:
                    return f"Cập nhật trạng thái phiếu thất bại (HTTP {s_res.status_code}: {s_res.text[:160]}).", enriched
                cur_status = target_status

            enriched["alreadyExecuted"] = True
            enriched["finalStatus"] = cur_status
            return None, enriched
    except Exception as exc:
        return f"Lỗi kết nối support-service khi xử lý phiếu: {exc}", enriched
