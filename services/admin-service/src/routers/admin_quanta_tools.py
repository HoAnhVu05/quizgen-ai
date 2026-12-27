# -*- coding: utf-8 -*-
"""Admin Quanta read-only lookup tools and Gemini function declarations."""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from shared.db_compat import read_social_store

from ..models import AdminAuditLogDB, AdminConfigDB
from ..shared import (
    get_auth_connection,
    get_doc_connection,
    get_exam_connection,
    get_payment_connection,
    get_support_connection,
)
from .admin_ai_analyst import _probe_microservices_concurrent
from .system_config import load_system_config

def _read_json_list_safe(path: str) -> List[Dict[str, Any]]:
    try:
        return read_social_store(path)
    except Exception:
        return []


def _json_safe(val: Any) -> Any:
    """Recursively convert datetime / non-JSON types from Postgres rows into JSON-serializable values."""
    if isinstance(val, datetime):
        return val.isoformat()
    if isinstance(val, dict):
        return {str(k): _json_safe(v) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [_json_safe(v) for v in val]
    if isinstance(val, (str, int, float, bool)) or val is None:
        return val
    return str(val)


# ─── 7 READ TOOLS (chạy tự động trong ReAct loop) ────────────────────────────
def _tool_lookup_admin_users(keyword: str = "") -> Dict[str, Any]:
    kw = (keyword or "").strip().lower()
    matched = []
    with get_auth_connection() as conn:
        rows = conn.execute(
            "SELECT id, email, full_name, role, status, is_active, plan_tier, department, lock_type, plan_expires_at "
            "FROM users ORDER BY updated_at DESC"
        ).fetchall()
        for r in rows:
            u = {
                "id": r["id"],
                "email": r["email"],
                "fullName": r["full_name"],
                "role": (r["role"] or "lecturer").lower(),
                "status": r["status"] or ("active" if r["is_active"] else "locked"),
                "lockType": r["lock_type"],
                "planTier": (r["plan_tier"] or "FREE").upper(),
                "planExpiresAt": r["plan_expires_at"],
                "department": r["department"],
            }
            if not kw or kw in u["email"].lower() or kw in (u["fullName"] or "").lower() or kw in u["id"].lower():
                matched.append(u)
    return {"totalMatched": len(matched), "users": matched[:30]}


def _tool_lookup_pending_orders() -> Dict[str, Any]:
    pending, completed = [], []
    p_conn = get_payment_connection()
    if p_conn:
        with p_conn:
            for r in p_conn.execute(
                "SELECT id, order_code, user_email, plan_name, amount_vnd, status, created_at "
                "FROM orders ORDER BY created_at DESC LIMIT 30"
            ).fetchall():
                d = dict(r)
                if d["status"] == "PENDING":
                    pending.append(d)
                elif d["status"] == "COMPLETED":
                    completed.append(d)
    return {"pendingCount": len(pending), "pendingOrders": pending[:15], "recentCompleted": completed[:8]}


def _tool_lookup_support_tickets(status_filter: str = "") -> Dict[str, Any]:
    sf = (status_filter or "").strip().upper()
    tickets = []
    s_conn = get_support_connection()
    if s_conn:
        with s_conn:
            for r in s_conn.execute(
                "SELECT id, ticket_code, user_email, subject, description, status, priority, category, created_at "
                "FROM support_tickets ORDER BY created_at DESC LIMIT 30"
            ).fetchall():
                d = dict(r)
                d["shortCode"] = f"#{str(d.get('id') or '')[:8]}"
                if d.get("description"):
                    d["description"] = str(d["description"])[:320]
                if not sf or d["status"] == sf:
                    tickets.append(d)
    return {"count": len(tickets), "tickets": tickets[:15]}


def _tool_inspect_support_ticket_detail(ticket_id_or_code: str = "") -> Dict[str, Any]:
    """Đọc toàn bộ hồ sơ chi tiết của 1 phiếu hỗ trợ để Admin AI lên kế hoạch xử lý A–Z."""
    raw_hint = (ticket_id_or_code or "").strip().lstrip("#").lower()
    s_conn = get_support_connection()
    if not s_conn:
        return {"error": "Không kết nối được support.db"}
    ticket: Optional[Dict[str, Any]] = None
    messages: List[Dict[str, Any]] = []
    with s_conn:
        rows = [
            dict(r)
            for r in s_conn.execute("SELECT * FROM support_tickets ORDER BY created_at DESC LIMIT 50").fetchall()
        ]
        if not rows:
            return {"error": "support_tickets đang trống"}
        if not raw_hint or raw_hint == "latest":
            ticket = next((r for r in rows if r.get("status") in ("OPEN", "IN_PROGRESS")), rows[0])
        else:
            ticket = next(
                (
                    r for r in rows
                    if str(r.get("id") or "").lower() == raw_hint
                    or str(r.get("id") or "").lower().startswith(raw_hint)
                    or str(r.get("ticket_code") or "").lower() == raw_hint
                    or str(r.get("user_email") or "").lower() == raw_hint
                    or raw_hint in str(r.get("subject") or "").lower()
                ),
                None,
            )
        if not ticket:
            return {"error": f"Không tìm thấy phiếu #{raw_hint}", "availableTickets": [f"#{str(r['id'])[:8]} ({r.get('ticket_code')}, {r.get('user_email')}, {r.get('status')})" for r in rows[:8]]}

        for mr in s_conn.execute(
            "SELECT id, sender_name, sender_role, message_body, is_internal_note, created_at "
            "FROM support_ticket_messages WHERE ticket_id = ? ORDER BY created_at ASC",
            (ticket["id"],),
        ).fetchall():
            messages.append(dict(mr))

    ticket["shortCode"] = f"#{str(ticket['id'])[:8]}"
    user_info = None
    if ticket.get("user_email"):
        u_res = _tool_lookup_admin_users(ticket["user_email"]).get("users") or []
        if u_res:
            user_info = u_res[0]
    related_orders = [
        o for o in (_tool_lookup_pending_orders().get("pendingOrders") or [])
        if str(o.get("user_email") or "").lower() == str(ticket.get("user_email") or "").lower()
    ]
    return {
        "ticket": ticket,
        "messages": messages[-12:],
        "userAccount": user_info,
        "relatedPendingOrders": related_orders[:5],
    }


def _tool_lookup_plans_and_vouchers() -> Dict[str, Any]:
    plans, vouchers = [], []
    p_conn = get_payment_connection()
    if p_conn:
        with p_conn:
            for r in p_conn.execute("SELECT id, code, name, price_vnd, duration_days, is_active FROM plans ORDER BY price_vnd ASC").fetchall():
                plans.append(dict(r))
            try:
                for vr in p_conn.execute("SELECT id, code, discount_percent, max_uses, used_count, is_active FROM vouchers ORDER BY created_at DESC").fetchall():
                    vouchers.append(dict(vr))
            except Exception:
                pass
    return {"plans": plans, "vouchers": vouchers}


def _tool_lookup_moderation_items(kind: str = "all") -> Dict[str, Any]:
    from .power_controls import FORUM_POSTS_PATH, QGROUPS_PATH

    out: Dict[str, Any] = {}
    if kind in ("all", "forum"):
        posts = _read_json_list_safe(FORUM_POSTS_PATH)
        out["forumPostsCount"] = len(posts)
        out["forumPosts"] = [
            {
                "id": p.get("id"),
                "tag": p.get("tag"),
                "content": str(p.get("content") or p.get("title") or "")[:200],
                "authorName": p.get("authorName"),
                "authorEmail": p.get("authorEmail"),
                "isPinned": bool(p.get("isPinned")),
                "isHidden": bool(p.get("isHidden")),
                "commentsLocked": bool(p.get("commentsLocked")),
                "isAnnouncement": bool(p.get("isAnnouncement")),
                "commentsCount": len(p.get("comments") or []),
                "comments": [
                    {"id": c.get("id"), "author": c.get("authorEmail") or c.get("authorName"), "content": str(c.get("content") or "")[:100]}
                    for c in (p.get("comments") or [])[-5:]
                ],
            }
            for p in posts[:25]
        ]
    if kind in ("all", "qgroups"):
        groups = _read_json_list_safe(QGROUPS_PATH)
        out["qgroupsCount"] = len(groups)
        out["qgroups"] = [
            {
                "id": g.get("id"),
                "code": g.get("code"),
                "name": g.get("name"),
                "department": g.get("department"),
                "description": str(g.get("description") or "")[:120],
                "ownerEmail": g.get("ownerEmail"),
                "joinPolicy": g.get("joinPolicy") or "open",
                "isLocked": bool(g.get("isLocked")),
                "isDirect": bool(g.get("isDirect")),
                "members": g.get("members") or [],
                "memberCount": len(g.get("members") or []),
                "admins": g.get("admins") or [],
                "pendingRequestsCount": len(g.get("pendingRequests") or []),
                "messagesCount": len(g.get("messages") or []),
                "recentMessages": [
                    {"id": m.get("id"), "sender": m.get("senderEmail") or m.get("senderName"), "content": str(m.get("content") or "")[:100], "isPinned": bool(m.get("isPinned"))}
                    for m in (g.get("messages") or [])[-5:]
                ],
            }
            for g in groups[:25]
        ]
    if kind in ("all", "documents"):
        docs = []
        d_conn = get_doc_connection()
        if d_conn:
            with d_conn:
                for dr in d_conn.execute("SELECT id, name, status, is_approved, total_pages FROM documents ORDER BY created_at DESC LIMIT 15").fetchall():
                    docs.append(dict(dr))
        out["documents"] = docs
    return out


def _tool_lookup_pipelines_and_exams() -> Dict[str, Any]:
    pipelines, exams = [], []
    d_conn = get_doc_connection()
    if d_conn:
        with d_conn:
            for dr in d_conn.execute("SELECT id, name, status, total_pages FROM documents ORDER BY created_at DESC LIMIT 15").fetchall():
                d = dict(dr)
                if str(d.get("status") or "").lower() in ("processing", "indexing", "error", "stalled", "failed"):
                    pipelines.append(d)
    e_conn = get_exam_connection()
    if e_conn:
        with e_conn:
            for er in e_conn.execute("SELECT id, title, subject, total_questions FROM exams ORDER BY created_at DESC LIMIT 12").fetchall():
                exams.append(dict(er))
    return {"pipelines": pipelines, "exams": exams}


async def _tool_get_system_config_and_services(db: Session) -> Dict[str, Any]:
    services = await _probe_microservices_concurrent()
    theme_row = db.execute(select(AdminConfigDB).filter_by(key="system_theme")).scalar_one_or_none()
    audits = [
        {"id": lg.id, "action": lg.action, "actor": lg.actor_email, "severity": lg.severity}
        for lg in db.execute(select(AdminAuditLogDB).order_by(desc(AdminAuditLogDB.timestamp)).limit(6)).scalars().all()
    ]
    return {
        "systemConfig": load_system_config(db),
        "currentTheme": theme_row.value if theme_row else "default",
        "servicesHealth": services,
        "recentAudits": audits,
    }


def _build_admin_tool_declarations() -> List[Dict[str, Any]]:
    return [
        {
            "name": "lookup_admin_users",
            "description": "Tra cứu danh sách tài khoản thực tế trong auth.db (lọc theo tên, email hoặc để trống để lấy toàn bộ).",
            "parameters": {"type": "OBJECT", "properties": {"keyword": {"type": "STRING", "description": "Từ khóa tên/email cần tìm"}}},
        },
        {
            "name": "lookup_pending_orders",
            "description": "Tra cứu đơn hàng nâng cấp VietQR đang PENDING hoặc mới hoàn tất trong payment.db.",
            "parameters": {"type": "OBJECT", "properties": {}},
        },
        {
            "name": "lookup_support_tickets",
            "description": "Tra cứu phiếu hỗ trợ kỹ thuật (OPEN, IN_PROGRESS, RESOLVED) trong support.db.",
            "parameters": {"type": "OBJECT", "properties": {"status": {"type": "STRING", "description": "Lọc trạng thái hoặc để trống"}}},
        },
        {
            "name": "inspect_support_ticket_detail",
            "description": "Đọc TOÀN BỘ hồ sơ chi tiết của 1 phiếu hỗ trợ theo mã (#id rút gọn, TK-2026-..., UUID hoặc email) gồm mô tả, F12 error_context, toàn bộ hội thoại trước đó, thông tin gói user & đơn VietQR liên quan để tự lên kế hoạch xử lý A–Z.",
            "parameters": {"type": "OBJECT", "properties": {"ticket_id_or_code": {"type": "STRING", "description": "Mã phiếu (#..., TK-2026-..., UUID) hoặc 'latest'"}}},
        },
        {
            "name": "lookup_plans_and_vouchers",
            "description": "Lấy danh sách gói cước (plans) và mã giảm giá (vouchers) hiện có.",
            "parameters": {"type": "OBJECT", "properties": {}},
        },
        {
            "name": "lookup_moderation_items",
            "description": "Lấy danh sách bài viết Diễn đàn, nhóm Q-Group và giáo trình để kiểm duyệt.",
            "parameters": {"type": "OBJECT", "properties": {"kind": {"type": "STRING", "description": "all | forum | qgroups | documents"}}},
        },
        {
            "name": "lookup_pipelines_and_exams",
            "description": "Lấy danh sách tiến trình pipeline đang chạy/lỗi và đề thi trong exam.db.",
            "parameters": {"type": "OBJECT", "properties": {}},
        },
        {
            "name": "get_system_config_and_services",
            "description": "Đọc cấu hình vận hành system_config, giao diện hiện tại và trạng thái/độ trễ 9 microservices (8000–8008).",
            "parameters": {"type": "OBJECT", "properties": {}},
        },
        {
            "name": "execute_virtual_hands",
            "description": (
                "Kích hoạt Bàn tay ảo Quanta Admin tự trỏ Spotlight & thực thi thao tác trên giao diện Admin. "
                "Dùng cho MỌI hành động Admin: cấp gói (grant_plan), khóa/mở/xóa/tạo/reset user, đổi quyền RBAC, "
                "điều chỉnh Token AI, duyệt/từ chối đơn VietQR, tạo/sửa/xóa gói & voucher, xử lý ticket, kiểm duyệt Diễn đàn/Q-Group/Tài liệu, "
                "bật/tắt cấu hình/giờ cao điểm/phân hệ, dọn cache, ping 9 services, retry/cancel pipeline, xuất/xóa audit, đổi theme, điều hướng & trỏ nút."
            ),
            "parameters": {
                "type": "OBJECT",
                "properties": {
                    "targetTab": {
                        "type": "STRING",
                        "description": "overview | users | payments | exams | community | forum | qgroup | support | audit | rbac | tokens | services | themes | pipeline_monitor | library",
                    },
                    "intentSummary": {"type": "STRING", "description": "Mô tả ngắn thao tác hiển thị trên Thẻ Song Hành"},
                    "actionType": {
                        "type": "STRING",
                        "description": (
                            "grant_plan | lock_user | unlock_user | delete_user | create_user | reset_password | revoke_session | inspect_user | "
                            "change_user_role | update_rbac_matrix | update_user_permissions | adjust_user_tokens | update_tier_tokens | "
                            "approve_order | reject_order | create_plan | update_plan | delete_plan | create_voucher | delete_voucher | "
                            "resolve_ticket | reply_ticket | create_qgroup | moderate_qgroup | qgroup_member | qgroup_message | "
                            "create_forum_post | moderate_forum | forum_comment | moderate_document | update_config | toggle_feature | "
                            "clear_cache | ping_services | retry_pipeline | cancel_pipeline | export_audit_logs | clear_audit_logs | "
                            "activate_theme | update_2fa_pin | navigate | click | type | export_excel"
                        ),
                    },
                    "targetName": {"type": "STRING", "description": "Email/ID tài khoản, mã đơn, mã ticket (#...), tên/ID nhóm Q-Group, ID/trích đoạn bài Diễn đàn hoặc `[data-testid='...']`"},
                    "payloadJson": {
                        "type": "STRING",
                        "description": (
                            "Chuỗi JSON tham số chi tiết, ví dụ: "
                            '{"userEmail":"...","planTier":"PRO_MONTH","durationDays":30} '
                            'hoặc {"ticketIdOrCode":"#...","replyMessage":"...","status":"RESOLVED"} '
                            'hoặc Q-Group: {"action":"create","name":"Văn Tân","department":"Khoa CNTT","description":"...","joinPolicy":"open|approval|invite_only","members":["email1"]} '
                            '/ {"action":"update|lock|unlock|delete|add_member|remove_member|make_admin|remove_admin|transfer_owner|approve_request|reject_request|send_message|pin_message|unpin_message|delete_message","groupIdOrName":"...","email":"...","content":"...","isPinned":true,"messageId":"..."} '
                            'hoặc Diễn đàn: {"action":"create|update|pin|unpin|hide|unhide|lock_comments|unlock_comments|delete|comment|delete_comment","postIdOrTitle":"...","content":"...","tag":"...","isPinned":true,"commentId":"..."} '
                            'hoặc Đổi hiệu ứng: {"themeId":"default|spring|summer|autumn|winter|victory_30_4|national_day_2_9"} '
                            'hoặc {"feature":"forum_enabled|qgroup_enabled","enabled":false}'
                        ),
                    },
                },
                "required": ["targetTab", "intentSummary", "actionType"],
            },
        },
    ]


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
