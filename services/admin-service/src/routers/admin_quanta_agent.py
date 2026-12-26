# -*- coding: utf-8 -*-
"""
[SCRUM-210] Quanta Admin Agent — Thiết kế ReAct Tool-Use & Bàn tay ảo `execute_virtual_hands`
giống hệt kiến trúc Quanta bên Giảng viên, nhưng cô lập 100% ở `admin-service` (`admin.db`).
- Native Function Calling (7 Read Tools + execute_virtual_hands) qua Gemini REST API.
- Chống ảo giác: bắt buộc tra cứu `auth.db`/`payment.db`/`support.db` trước khi phát `virtual_hands`.
"""

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AdminAuditLogDB, AdminConfigDB, AdminCopilotMessageDB
from ..shared import (
    get_auth_connection,
    get_doc_connection,
    get_exam_connection,
    get_payment_connection,
    get_support_connection,
)
from .admin_ai_analyst import (
    GEMINI_MODELS,
    _load_gemini_api_keys,
    _probe_microservices_concurrent,
)
from .system_config import load_system_config

router = APIRouter(prefix="/quanta", tags=["Admin Quanta AI"])
MAX_AGENT_STEPS = 6


class AdminQuantaChatRequest(BaseModel):
    message: str
    admin_email: Optional[str] = "quizgen.ai.team@gmail.com"
    active_tab: Optional[str] = "overview"


from shared.db_compat import read_social_store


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


async def _run_admin_react_agent(
    clean_msg: str,
    active_tab: str,
    history_msgs: List[AdminCopilotMessageDB],
    db: Session,
    admin_email: str = "quizgen.ai.team@gmail.com",
) -> Tuple[str, List[Dict[str, Any]], List[str], Optional[str], str, float]:
    keys = _load_gemini_api_keys()
    if not keys:
        return "", [], [], None, "fallback", 0.0

    system_text = (
        "Bạn là **Quanta Admin AI** — Trợ lý Toàn quyền & Bàn tay ảo chuyên trách **Cổng Quản Trị (Admin Portal)** của QuizGen AI.\n"
        "NGUYÊN TẮC CỐT LÕI:\n"
        "1. Chỉ phục vụ nghiệp vụ Admin (cô lập hoàn toàn khỏi trợ lý giảng viên). Xưng 'Quanta' hoặc 'em', gọi người dùng là 'Admin' hoặc 'anh/chị'.\n"
        "2. Trước khi thao tác hoặc trả lời số liệu về user, đơn VietQR, ticket, gói cước, dịch vụ, BẮT BUỘC gọi Read Tool (`lookup_admin_users`, `lookup_pending_orders`, `lookup_support_tickets`, `inspect_support_ticket_detail`, `get_system_config_and_services`,...) để lấy dữ liệu thật.\n"
        "3. Khi Admin ra lệnh thao tác (kể cả xóa user, xóa audit, xóa bài/nhóm/sách, duyệt đơn VietQR, cấp gói, cấp/đổi quyền vai trò, khóa/mở khóa, bật/tắt cấu hình, trỏ nút...), BẮT BUỘC GỌI NGAY tool `execute_virtual_hands(...)` trong lượt này. TUYỆT ĐỐI CẤM nói 'Bàn tay ảo đã thực hiện/cấp quyền/khóa/mở/duyệt...' nếu bạn CHƯA gọi `execute_virtual_hands(...)`!\n"
        "   - **Cấp/Đổi quyền vai trò user (`lecturer` | `head_of_department` | `admin`):** dùng `execute_virtual_hands(actionType='change_user_role', targetTab='users', targetName='<email>', payloadJson='{\"userEmail\":\"...\",\"role\":\"head_of_department|lecturer|admin\"}')`.\n"
        "4. **QUY TRÌNH XỬ LÝ PHIẾU HỖ TRỢ TỪ A–Z** (khi Admin nói kiểu `'xử lý phiếu số #...'`, `'giải quyết phiếu...'`, `'handle ticket...'`):\n"
        "   - Bước A: Gọi ngay `inspect_support_ticket_detail(ticket_id_or_code)` để đọc trọn vẹn mô tả sự cố, `error_context_json`, lịch sử tin nhắn, trạng thái tài khoản user và đơn VietQR liên quan (gọi thêm `get_system_config_and_services` nếu là lỗi dịch vụ/AI/xuất file).\n"
        "   - Bước B: Nếu phiếu có yêu cầu can thiệp kỹ thuật cụ thể & có chứng cứ hợp lệ (ví dụ user cần mở khóa, đồng bộ cấu hình, dọn cache...), thực thi trước bằng `execute_virtual_hands`.\n"
        "   - Bước C: TỰ ĐỘNG soạn câu trả lời chuyên nghiệp với **vai trò Admin / Kỹ thuật viên QuizGen AI** (chào giảng viên, nêu rõ nguyên nhân/kết quả kiểm tra thực tế cho phiếu `#...`, cách khắc phục/trạng thái hiện tại), đồng thời gọi `execute_virtual_hands(actionType='resolve_ticket', targetTab='support', targetName='#...', payloadJson='{\"ticketIdOrCode\":\"...\",\"replyMessage\":\"...\",\"status\":\"RESOLVED\"}')` (nếu cần theo dõi thêm mới để `IN_PROGRESS`, mặc định khi Admin lệnh xử lý dứt điểm là `RESOLVED`). Không hỏi lại Admin nội dung cần trả lời.\n"
        "   - Bước D: Trong câu trả lời cho Admin, trình bày rõ **Kế hoạch xử lý A–Z** Quanta vừa thực hiện (Chẩn đoán -> Can thiệp -> Phản hồi đã gửi -> Trạng thái phiếu).\n"
        "5. **QUY TRÌNH QUẢN LÝ DIỄN ĐÀN & Q-GROUP (TOÀN QUYỀN ADMIN):**\n"
        "   - Luôn gọi `lookup_moderation_items('all')` trước khi sửa/xóa/khóa/ghim/thêm thành viên/gửi tin để lấy đúng `id`, `name`, `code`, `comments`, `recentMessages` thật.\n"
        "   - **Tạo nhóm Q-Group:** `execute_virtual_hands(actionType='create_qgroup', targetTab='qgroup', targetName='<Tên nhóm>', payloadJson='{\"action\":\"create\",\"name\":\"...\",\"department\":\"...\",\"description\":\"...\",\"joinPolicy\":\"open|approval|invite_only\",\"members\":[\"...\"]}')`.\n"
        "   - **Sửa/Khóa/Mở/Xóa nhóm hoặc quản lý thành viên/tin nhắn Q-Group:** dùng `moderate_qgroup` với `action`: `update`, `lock`, `unlock`, `delete`, `add_member`, `remove_member`, `make_admin`, `remove_admin`, `transfer_owner`, `approve_request`, `reject_request`, `send_message`, `pin_message`, `unpin_message`, `delete_message`.\n"
        "   - **Đăng bài/Sửa/Ghim/Ẩn/Khóa bình luận/Xóa bài/Bình luận/Xóa bình luận Diễn đàn:** dùng `create_forum_post` hoặc `moderate_forum` (`action`: `create`, `update`, `pin`, `unpin`, `hide`, `unhide`, `lock_comments`, `unlock_comments`, `delete`, `comment`, `delete_comment`).\n"
        "   - **Đóng/Mở toàn bộ phân hệ Diễn đàn hoặc Q-Group:** dùng `toggle_feature` với `{\"feature\":\"forum_enabled\"|\"qgroup_enabled\",\"enabled\":true|false}`.\n"
        "6. CHỐNG ẢO GIÁC & TRẢ LỜI ĐÚNG TRỌNG TÂM TUYỆT ĐỐI:\n"
        "   - LUÔN trả lời ĐÚNG CÂU HỎI / YÊU CẦU HIỆN TẠI của Admin (nói A trả lời đúng A, KHÔNG tự ý lan man sang thống kê user/đơn hàng nếu Admin không hỏi).\n"
        "   - Nếu câu hỏi là hỏi đáp kiến thức, giải thích tính năng hoặc hướng dẫn quy trình Admin, trả lời trực tiếp, ngắn gọn, chính xác.\n"
        "   - Nếu Read Tool hoặc `execute_virtual_hands` báo KHÔNG tìm thấy user/đơn/ticket/nhóm/bài viết, PHẢI nói thật là không tìm thấy và liệt kê danh sách thực có sẵn — CẤM nói đã làm xong khi không có dữ liệu thật.\n"
        "7. Trả lời bằng tiếng Việt Markdown gọn, rõ ý. Nếu Admin chỉ định 1 tab mục tiêu (vd 'cấp gói' ở `users`, 'xử lý phiếu' ở `support`, 'tạo nhóm' ở `qgroup`), KHÔNG chuyển sang tab khác ở bước cuối làm mất màn hình thao tác.\n"
        f"Tab Admin đang mở: {active_tab}."
    )

    # Build strictly alternating user -> model turns so Gemini never returns HTTP 400 on history
    contents: List[Dict[str, Any]] = []
    for hm in history_msgs[-8:]:
        txt = (hm.content or "").strip()
        if not txt:
            continue
        role = "user" if hm.role == "user" else "model"
        if not contents and role == "model":
            continue
        if contents and contents[-1]["role"] == role:
            prev_txt = contents[-1]["parts"][0]["text"]
            contents[-1]["parts"][0]["text"] = f"{prev_txt}\n{txt[:600]}"[:1200]
        else:
            contents.append({"role": role, "parts": [{"text": txt[:800]}]})
    if contents and contents[-1]["role"] == "user":
        contents[-1]["parts"][0]["text"] = clean_msg
    else:
        contents.append({"role": "user", "parts": [{"text": clean_msg}]})

    tools_payload = [{"functionDeclarations": _build_admin_tool_declarations()}]
    collected_actions: List[Dict[str, Any]] = []
    t0 = time.perf_counter()
    used_model = ""

    async with httpx.AsyncClient(timeout=25.0) as client:
        for _step in range(MAX_AGENT_STEPS):
            step_resp: Optional[Dict[str, Any]] = None
            req_body = {
                "systemInstruction": {"parts": [{"text": system_text}]},
                "contents": contents,
                "tools": tools_payload,
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1800},
            }

            for model in GEMINI_MODELS:
                for key in keys[:3]:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
                    try:
                        r = await client.post(url, json=req_body)
                        if r.status_code == 200:
                            step_resp = r.json()
                            used_model = model
                            break
                        if r.status_code == 400 and len(contents) > 1 and _step == 0:
                            # Retry once without conversation history if old turns caused 400
                            contents = [{"role": "user", "parts": [{"text": clean_msg}]}]
                            req_body["contents"] = contents
                            r_retry = await client.post(url, json=req_body)
                            if r_retry.status_code == 200:
                                step_resp = r_retry.json()
                                used_model = model
                                break
                        if r.status_code in (400, 404):
                            break
                    except Exception:
                        continue
                if step_resp:
                    break

            if not step_resp:
                return "", collected_actions, [], None, "fallback", round((time.perf_counter() - t0) * 1000, 1)

            candidates = step_resp.get("candidates") or []
            if not candidates:
                break
            model_content = candidates[0].get("content") or {}
            parts = model_content.get("parts") or []
            fn_calls = [p["functionCall"] for p in parts if isinstance(p, dict) and p.get("functionCall")]

            if not fn_calls:
                reply_txt = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict)).strip()
                rec_tab = collected_actions[-1]["data"]["targetScreen"] if collected_actions else None
                return reply_txt, collected_actions, [], rec_tab, used_model, round((time.perf_counter() - t0) * 1000, 1)

            contents.append({"role": "model", "parts": parts})
            fn_resp_parts: List[Dict[str, Any]] = []

            for fc in fn_calls:
                fname = fc.get("name", "")
                fargs = fc.get("args") or {}
                tool_out: Dict[str, Any] = {}

                if fname == "lookup_admin_users":
                    tool_out = _tool_lookup_admin_users(str(fargs.get("keyword") or ""))
                elif fname == "lookup_pending_orders":
                    tool_out = _tool_lookup_pending_orders()
                elif fname == "lookup_support_tickets":
                    tool_out = _tool_lookup_support_tickets(str(fargs.get("status") or ""))
                elif fname == "inspect_support_ticket_detail":
                    tool_out = _tool_inspect_support_ticket_detail(str(fargs.get("ticket_id_or_code") or "latest"))
                elif fname == "lookup_plans_and_vouchers":
                    tool_out = _tool_lookup_plans_and_vouchers()
                elif fname == "lookup_moderation_items":
                    tool_out = _tool_lookup_moderation_items(str(fargs.get("kind") or "all"))
                elif fname == "lookup_pipelines_and_exams":
                    tool_out = _tool_lookup_pipelines_and_exams()
                elif fname == "get_system_config_and_services":
                    tool_out = await _tool_get_system_config_and_services(db)
                elif fname == "execute_virtual_hands":
                    target_tab = str(fargs.get("targetTab") or active_tab or "overview")
                    intent_summary = str(fargs.get("intentSummary") or "Quanta đang thao tác Admin...")
                    action_type = str(fargs.get("actionType") or "navigate")
                    target_name = str(fargs.get("targetName") or "")
                    raw_pj = fargs.get("payloadJson")
                    parsed_payload: Dict[str, Any] = {}
                    if isinstance(raw_pj, dict):
                        parsed_payload = raw_pj
                    elif isinstance(raw_pj, str) and raw_pj.strip():
                        try:
                            parsed_payload = json.loads(raw_pj)
                        except Exception:
                            parsed_payload = {}

                    action_type, parsed_payload = _normalize_admin_action_type(action_type, parsed_payload)

                    err_msg, enriched_payload, resolved_target = _validate_and_enrich_virtual_hand(
                        action_type, target_name, parsed_payload
                    )
                    if not err_msg and action_type in ("resolve_ticket", "reply_ticket"):
                        err_msg, enriched_payload = await _execute_support_ticket_server_side(
                            action_type, enriched_payload, admin_email=admin_email
                        )
                    elif not err_msg and action_type in (
                        "create_qgroup", "moderate_qgroup", "qgroup_member", "qgroup_message",
                        "create_forum_post", "moderate_forum", "forum_comment",
                    ):
                        err_msg, enriched_payload = _execute_community_server_side(
                            action_type, enriched_payload, db=db, admin_email=admin_email
                        )
                    elif not err_msg and action_type == "change_user_role":
                        try:
                            from fastapi import HTTPException as FastHTTPException
                            from .users import update_user_role_endpoint
                            from ..shared import UpdateUserRoleRequest
                            uid = str(enriched_payload.get("userId") or "").strip()
                            new_role = str(enriched_payload.get("role") or "lecturer").strip().lower()
                            if not uid:
                                err_msg = "Thiếu userId hợp lệ để đổi vai trò."
                            else:
                                update_user_role_endpoint(
                                    uid,
                                    UpdateUserRoleRequest(role=new_role, actor_email=admin_email),
                                    db=db,
                                )
                                enriched_payload["alreadyExecuted"] = True
                        except FastHTTPException as he:
                            err_msg = str(he.detail)
                        except Exception as exc:
                            err_msg = f"Lỗi cập nhật vai trò trên server: {exc}"
                    if err_msg:
                        tool_out = {"status": "error", "error": err_msg}
                    else:
                        act_obj = {
                            "type": "virtual_hands",
                            "data": {
                                "targetScreen": target_tab,
                                "intentSummary": intent_summary,
                                "actionType": action_type,
                                "targetName": resolved_target,
                                "payload": enriched_payload,
                            },
                        }
                        collected_actions.append(act_obj)
                        tool_out = {
                            "status": "executed_and_dispatched" if enriched_payload.get("alreadyExecuted") else "virtual_hands_dispatched",
                            "targetScreen": target_tab,
                            "targetName": resolved_target,
                            "intentSummary": intent_summary,
                            "savedMessageId": enriched_payload.get("savedMessageId"),
                            "groupId": enriched_payload.get("groupId"),
                            "groupCode": enriched_payload.get("groupCode"),
                            "postId": enriched_payload.get("postId"),
                            "finalStatus": enriched_payload.get("finalStatus"),
                        }
                else:
                    tool_out = {"error": f"Unknown tool {fname}"}

                fn_resp_parts.append({"functionResponse": {"name": fname, "response": _json_safe(tool_out)}})

            contents.append({"role": "user", "parts": fn_resp_parts})

    return "", collected_actions, [], None, used_model or "fallback", round((time.perf_counter() - t0) * 1000, 1)


def _deterministic_virtual_hands_fallback(msg: str) -> Optional[Tuple[str, List[Dict[str, Any]], List[str], Optional[str]]]:
    """Dự phòng phát cùng cấu trúc `virtual_hands` khi Gemini API gián đoạn."""
    low = msg.lower()
    if "cấp gói" in low or "nâng cấp" in low:
        tier = "PRO_YEAR" if ("1 năm" in low or "năm" in low or "pro_year" in low) else ("ENTERPRISE" if "enterprise" in low else ("FREE" if "free" in low else "PRO_MONTH"))
        days = 365 if tier == "PRO_YEAR" else 30
        m_days = re.search(r"(\d+)\s*(?:ngày|tháng|năm)", low)
        if m_days:
            n = int(m_days.group(1))
            u = m_days.group(0)
            days = n * 365 if "năm" in u else (n * 30 if "tháng" in u else n)
        m_tgt = re.search(r"(?:cho|tài khoản|user)\s+([^\s,;]+)", low)
        hint = m_tgt.group(1).strip() if m_tgt else ""
        users = _tool_lookup_admin_users(hint)["users"] if hint else []
        if not users:
            all_emails = ", ".join(x["email"] for x in _tool_lookup_admin_users("")["users"][:6])
            return (
                f"Không tìm thấy tài khoản nào khớp **`{hint}`** trong hệ thống. Các tài khoản hiện có: {all_emails}.",
                [],
                ["Mở Người dùng & Phân quyền"],
                "users",
            )
        exact = users[0]
        return (
            f"Quanta đang mở tab **Người dùng**, trỏ vào tài khoản **{exact['email']}** và cấp gói **{tier} ({days} ngày)**.",
            [{"type": "virtual_hands", "data": {"targetScreen": "users", "intentSummary": f"Cấp gói {tier} cho {exact['email']}", "actionType": "grant_plan", "targetName": exact["email"], "payload": {"userId": exact["id"], "userEmail": exact["email"], "planTier": tier, "durationDays": days}}}],
            ["Mở Gói cước & Doanh thu"],
            "users",
        )
    if any(k in low for k in ("dịch vụ", "9 cổng", "8000", "health", "ping")):
        return (
            "Quanta đang kiểm tra trực tiếp **9 Microservices (`8000`–`8008`)**.",
            [{"type": "virtual_hands", "data": {"targetScreen": "services", "intentSummary": "Kiểm tra sức khỏe 9 Microservices", "actionType": "ping_services", "targetName": "services", "payload": {"openModal": True}}}],
            ["Trỏ tới cài đặt giờ cao điểm", "Dọn dẹp bộ nhớ đệm Cache"],
            "services",
        )
    if "cache" in low or "bộ nhớ đệm" in low or "dọn đệm" in low:
        return (
            "Quanta đang dọn dẹp và làm mới **Bộ nhớ đệm Cache**.",
            [{"type": "virtual_hands", "data": {"targetScreen": "overview", "intentSummary": "Dọn dẹp bộ nhớ đệm Cache", "actionType": "clear_cache", "targetName": "[data-testid='admin-overview-clear-cache-btn']", "payload": {}}}],
            ["Kiểm tra 9 dịch vụ"],
            "overview",
        )
    if "giờ cao điểm" in low:
        enable = "tắt" not in low and "hủy" not in low
        return (
            f"Quanta đang trỏ vào nút **Chế độ giờ cao điểm**.",
            [{"type": "virtual_hands", "data": {"targetScreen": "overview", "intentSummary": f"{'Bật' if enable else 'Tắt'} chế độ giờ cao điểm", "actionType": "update_config", "targetName": "[data-testid='admin-overview-peak-mode-btn']", "payload": {"peak_hour_mode": enable}}}],
            ["Dọn dẹp bộ nhớ đệm"],
            "overview",
        )
    if any(k in low for k in ("phiếu hỗ trợ", "phiếu số", "ticket", "trả lời phiếu", "phản hồi phiếu", "xử lý phiếu", "giải quyết phiếu")):
        m_code = re.search(r"(?:tk-2026-\d+|#[a-f0-9]{4,12}|[a-f0-9]{8}-[a-f0-9-]{4,})", low)
        hint = m_code.group(0) if m_code else "latest"
        detail = _tool_inspect_support_ticket_detail(hint)
        if detail.get("error"):
            avail = ", ".join(detail.get("availableTickets") or [])
            return f"Không tìm thấy phiếu khớp yêu cầu ({detail['error']}). {('Các phiếu đang có: ' + avail) if avail else ''}", [], ["Mở Hỗ trợ Kỹ thuật"], "support"
        tk = detail["ticket"]
        is_resolve = any(w in low for w in ("xử lý", "giải quyết", "đóng", "hoàn tất", "resolve"))
        target_status = "CLOSED" if "đóng phiếu" in low else ("RESOLVED" if is_resolve else "IN_PROGRESS")
        cat = str(tk.get("category") or "").upper()
        if "PAYMENT" in cat or "BILLING" in cat:
            diag = "đã đối soát trạng thái gói cước và giao dịch VietQR trên tài khoản của Thầy/Cô"
        elif "EXPORT" in cat or "EXAM" in cat:
            diag = "đã kiểm tra tiến trình kết xuất đề thi và chuẩn căn lề PDF/OMR trên hệ thống"
        else:
            diag = "đã kiểm tra nhật ký hệ thống và hồ sơ tài khoản liên quan"
        reply_body = (
            f"Chào Thầy/Cô ({tk.get('user_email')}), với tư cách Quản trị viên Kỹ thuật QuizGen AI, "
            f"Admin đã tiếp nhận phiếu {tk['shortCode']} ({tk.get('ticket_code') or ''}) về vấn đề \"{tk.get('subject') or 'Hỗ trợ kỹ thuật'}\". "
            f"Hệ thống {diag} và đã {'hoàn tất xử lý' if target_status == 'RESOLVED' else 'đang theo dõi hỗ trợ'}. "
            "Nếu Thầy/Cô vẫn gặp trở ngại khi thao tác lại, vui lòng phản hồi ngay tại phiếu này để đội ngũ kỹ thuật hỗ trợ kịp thời ạ."
        )
        return (
            f"### Kế hoạch xử lý A–Z cho phiếu **{tk['shortCode']}** (`{tk.get('ticket_code')}`)\n"
            f"1. **Kiểm tra hồ sơ:** Đã đọc chi tiết phiếu của `{tk.get('user_email')}` (`{tk.get('category')}`, mức `{tk.get('priority')}`).\n"
            f"2. **Phản hồi với vai trò Admin:** Gửi tin nhắn thông báo kết quả xử lý vào luồng trao đổi.\n"
            f"3. **Cập nhật trạng thái:** Chuyển phiếu từ `{tk.get('status')}` -> **`{target_status}`**.",
            [{"type": "virtual_hands", "data": {"targetScreen": "support", "intentSummary": f"Xử lý A–Z phiếu {tk['shortCode']} -> {target_status}", "actionType": "resolve_ticket", "targetName": tk["shortCode"], "payload": {"ticketId": tk["id"], "ticketCode": tk.get("ticket_code") or tk["shortCode"], "replyMessage": reply_body, "status": target_status}}}],
            ["Kiểm tra danh sách phiếu hỗ trợ", "Kiểm tra sức khỏe 9 dịch vụ"],
            "support",
        )
    if any(k in low for k in ("tạo nhóm", "tạo group", "tạo 1 group", "tạo qgroup", "tạo q-group")):
        m_name = re.search(r"(?:tên|name|là)\s+[\"']?([^\"'\n,;]+?)[\"']?$", msg.strip(), flags=re.IGNORECASE)
        gname = m_name.group(1).strip() if m_name else "Nhóm Q-Group Mới"
        return (
            f"Quanta đang tạo nhóm Q-Group mới **`{gname}`** và đồng bộ lên phân hệ Cộng đồng.",
            [{"type": "virtual_hands", "data": {"targetScreen": "qgroup", "intentSummary": f"Tạo nhóm Q-Group {gname}", "actionType": "create_qgroup", "targetName": gname, "payload": {"action": "create", "name": gname, "department": "Ban Quản Trị Hệ Thống", "joinPolicy": "open"}}}],
            ["Mở tab Quản lý Q-Group", "Mở tab Quản lý Diễn đàn"],
            "qgroup",
        )
    return None


@router.get("/history")
def get_admin_quanta_history(admin_email: str = Query("quizgen.ai.team@gmail.com"), limit: int = Query(80), db: Session = Depends(get_db)):
    rows = db.execute(select(AdminCopilotMessageDB).filter(AdminCopilotMessageDB.admin_email == admin_email.strip().lower()).order_by(desc(AdminCopilotMessageDB.created_at)).limit(max(1, min(150, limit)))).scalars().all()
    rows.reverse()
    messages = []
    for r in rows:
        actions, follow_ups = [], []
        try:
            if r.actions_json:
                actions = json.loads(r.actions_json)
        except Exception:
            pass
        try:
            if r.follow_ups_json:
                follow_ups = json.loads(r.follow_ups_json)
        except Exception:
            pass
        vn_dt = (r.created_at.replace(tzinfo=timezone.utc) + timedelta(hours=7)) if r.created_at else None
        messages.append({
            "id": r.id, "role": r.role, "content": r.content, "actions": actions,
            "suggestedActions": follow_ups, "recommendedTab": r.recommended_tab,
            "model": r.model, "latencyMs": r.latency_ms,
            "createdAt": r.created_at.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z") if r.created_at else None,
            "timestamp": vn_dt.strftime("%H:%M") if vn_dt else "",
        })
    return {"status": "success", "messages": messages}


@router.delete("/history")
def clear_admin_quanta_history(admin_email: str = Query("quizgen.ai.team@gmail.com"), db: Session = Depends(get_db)):
    db.execute(delete(AdminCopilotMessageDB).where(AdminCopilotMessageDB.admin_email == admin_email.strip().lower()))
    db.commit()
    return {"status": "success", "message": "Đã xóa sạch lịch sử Quanta Admin."}


@router.post("/chat")
async def admin_quanta_chat(req: AdminQuantaChatRequest, db: Session = Depends(get_db)):
    clean_msg = (req.message or "").strip()
    if not clean_msg:
        return {"status": "error", "reply": "Vui lòng nhập yêu cầu quản trị.", "actions": [], "suggestedActions": []}

    clean_email = (req.admin_email or "quizgen.ai.team@gmail.com").strip().lower()
    recent_rows = (
        db.execute(
            select(AdminCopilotMessageDB)
            .filter(AdminCopilotMessageDB.admin_email == clean_email)
            .order_by(desc(AdminCopilotMessageDB.created_at), desc(AdminCopilotMessageDB.id))
            .limit(8)
        )
        .scalars()
        .all()
    )
    recent_rows.reverse()

    reply_txt, actions, follow_ups, rec_tab, used_model, latency_ms = await _run_admin_react_agent(
        clean_msg, req.active_tab or "overview", recent_rows, db, admin_email=clean_email
    )
    if not reply_txt:
        fb = _deterministic_virtual_hands_fallback(clean_msg)
        if fb:
            reply_txt, actions, follow_ups, rec_tab = fb
            for act in actions:
                d = act.get("data") if isinstance(act, dict) else None
                if not isinstance(d, dict):
                    continue
                atype = str(d.get("actionType") or "")
                p_fb = d.get("payload") or {}
                if atype in ("resolve_ticket", "reply_ticket"):
                    exec_err, p_fb = await _execute_support_ticket_server_side(atype, p_fb, admin_email=clean_email)
                    d["payload"] = p_fb
                    if exec_err:
                        reply_txt = f"Chưa thể gửi phản hồi tự động cho phiếu này: {exec_err}"
                elif atype in ("create_qgroup", "moderate_qgroup", "qgroup_member", "qgroup_message", "create_forum_post", "moderate_forum", "forum_comment"):
                    exec_err, p_fb = _execute_community_server_side(atype, p_fb, db=db, admin_email=clean_email)
                    d["payload"] = p_fb
                    if exec_err:
                        reply_txt = f"Chưa thể thực thi thao tác Diễn đàn/Q-Group: {exec_err}"
        else:
            reply_txt = (
                f"Quanta Admin hiện chưa kết nối được với mô hình AI để trả lời trực tiếp câu hỏi: *\"{clean_msg[:120]}\"* "
                "(có thể do khóa Gemini API hết quota hoặc mạng tạm gián đoạn).\n\n"
                "Admin có thể thử gửi lại sau vài giây hoặc nêu lệnh thao tác trực tiếp (ví dụ: *\"kiểm tra 9 dịch vụ\"*, *\"duyệt đơn QR\"*, *\"xử lý phiếu #...\"*)."
            )
            follow_ups = ["Thử lại câu hỏi vừa rồi", "Kiểm tra 9 dịch vụ"]

    u_row = AdminCopilotMessageDB(admin_email=clean_email, role="user", content=clean_msg)
    a_row = AdminCopilotMessageDB(
        admin_email=clean_email, role="assistant", content=reply_txt,
        actions_json=json.dumps(actions, ensure_ascii=False),
        follow_ups_json=json.dumps(follow_ups, ensure_ascii=False),
        recommended_tab=str(rec_tab) if rec_tab else None,
        model=used_model, latency_ms=int(round(latency_ms)),
    )
    db.add(u_row)
    db.add(a_row)
    db.commit()

    vn_now = (a_row.created_at.replace(tzinfo=timezone.utc) + timedelta(hours=7)) if a_row.created_at else (datetime.now(timezone.utc) + timedelta(hours=7))
    return {
        "status": "success",
        "id": a_row.id,
        "reply": reply_txt,
        "answer": reply_txt,
        "actions": actions,
        "suggestedActions": follow_ups,
        "recommendedTab": rec_tab,
        "model": used_model,
        "latencyMs": latency_ms,
        "createdAt": a_row.created_at.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z") if a_row.created_at else None,
        "timestamp": vn_now.strftime("%H:%M"),
    }
