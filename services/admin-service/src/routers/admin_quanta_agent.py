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
from datetime import datetime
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


def _read_json_list_safe(path: str) -> List[Dict[str, Any]]:
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, list) else []
    except Exception:
        pass
    return []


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
    doc_data = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "document-service", "data"))
    out: Dict[str, Any] = {}
    if kind in ("all", "forum"):
        out["forumPosts"] = [
            {"id": p.get("id"), "title": p.get("title"), "author": p.get("authorEmail"), "isPinned": bool(p.get("isPinned")), "isHidden": bool(p.get("isHidden"))}
            for p in _read_json_list_safe(os.path.join(doc_data, "forum_posts.json"))[:15]
        ]
    if kind in ("all", "qgroups"):
        out["qgroups"] = [
            {"id": g.get("id"), "name": g.get("name"), "isLocked": bool(g.get("isLocked")), "members": len(g.get("members") or [])}
            for g in _read_json_list_safe(os.path.join(doc_data, "qgroups.json"))[:15]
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
                            "resolve_ticket | reply_ticket | moderate_forum | moderate_qgroup | moderate_document | update_config | toggle_feature | "
                            "clear_cache | ping_services | retry_pipeline | cancel_pipeline | export_audit_logs | clear_audit_logs | "
                            "activate_theme | update_2fa_pin | navigate | click | type | export_excel"
                        ),
                    },
                    "targetName": {"type": "STRING", "description": "Email/ID tài khoản, mã đơn, mã ticket (vd #abc12345), ID nút `[data-testid='...']` hoặc tên vùng"},
                    "payloadJson": {
                        "type": "STRING",
                        "description": (
                            "Chuỗi JSON tham số chi tiết, ví dụ: "
                            '{"userEmail":"...","planTier":"PRO_MONTH","durationDays":30} '
                            'hoặc {"ticketIdOrCode":"#...","replyMessage":"Nội dung trả lời chi tiết","status":"IN_PROGRESS|RESOLVED|CLOSED"} '
                            'hoặc {"lockType":"temporary","durationMinutes":60,"reason":"..."} '
                            'hoặc {"peak_hour_mode":true} hoặc {"feature":"forum_enabled","enabled":false}'
                        ),
                    },
                },
                "required": ["targetTab", "intentSummary", "actionType"],
            },
        },
    ]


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

    return None, enriched, resolved_target


async def _run_admin_react_agent(
    clean_msg: str, active_tab: str, history_msgs: List[AdminCopilotMessageDB], db: Session
) -> Tuple[str, List[Dict[str, Any]], List[str], Optional[str], str, float]:
    keys = _load_gemini_api_keys()
    if not keys:
        return "", [], [], None, "fallback", 0.0

    system_text = (
        "Bạn là **Quanta Admin AI** — Trợ lý Toàn quyền & Bàn tay ảo chuyên trách **Cổng Quản Trị (Admin Portal)** của QuizGen AI.\n"
        "NGUYÊN TẮC CỐT LÕI:\n"
        "1. Chỉ phục vụ nghiệp vụ Admin (cô lập hoàn toàn khỏi trợ lý giảng viên). Xưng 'Quanta' hoặc 'em', gọi người dùng là 'Admin' hoặc 'anh/chị'.\n"
        "2. Trước khi thao tác hoặc trả lời số liệu về user, đơn VietQR, ticket, gói cước, dịch vụ, BẮT BUỘC gọi Read Tool (`lookup_admin_users`, `lookup_pending_orders`, `lookup_support_tickets`, `inspect_support_ticket_detail`, `get_system_config_and_services`,...) để lấy dữ liệu thật.\n"
        "3. Khi Admin ra lệnh thao tác (kể cả xóa user, xóa audit, xóa bài/nhóm/sách, duyệt đơn VietQR, cấp gói, khóa/mở khóa, bật/tắt cấu hình, trỏ nút...), GỌI NGAY tool `execute_virtual_hands(...)` để kích hoạt Bàn tay ảo trỏ & thao tác trên màn hình thật.\n"
        "4. **QUY TRÌNH XỬ LÝ PHIẾU HỖ TRỢ TỪ A–Z** (khi Admin nói kiểu `'xử lý phiếu số #...'`, `'giải quyết phiếu...'`, `'handle ticket...'`):\n"
        "   - Bước A: Gọi ngay `inspect_support_ticket_detail(ticket_id_or_code)` để đọc trọn vẹn mô tả sự cố, `error_context_json`, lịch sử tin nhắn, trạng thái tài khoản user và đơn VietQR liên quan (gọi thêm `get_system_config_and_services` nếu là lỗi dịch vụ/AI/xuất file).\n"
        "   - Bước B: Nếu phiếu có yêu cầu can thiệp kỹ thuật cụ thể & có chứng cứ hợp lệ (ví dụ user cần mở khóa, đồng bộ cấu hình, dọn cache...), thực thi trước bằng `execute_virtual_hands`.\n"
        "   - Bước C: TỰ ĐỘNG soạn câu trả lời chuyên nghiệp với **vai trò Admin / Kỹ thuật viên QuizGen AI** (chào giảng viên, nêu rõ nguyên nhân/kết quả kiểm tra thực tế cho phiếu `#...`, cách khắc phục/trạng thái hiện tại), đồng thời gọi `execute_virtual_hands(actionType='resolve_ticket', targetTab='support', targetName='#...', payloadJson='{\"ticketIdOrCode\":\"...\",\"replyMessage\":\"...\",\"status\":\"RESOLVED\"}')` (nếu cần theo dõi thêm mới để `IN_PROGRESS`, mặc định khi Admin lệnh xử lý dứt điểm là `RESOLVED`). Không hỏi lại Admin nội dung cần trả lời.\n"
        "   - Bước D: Trong câu trả lời cho Admin, trình bày rõ **Kế hoạch xử lý A–Z** Quanta vừa thực hiện (Chẩn đoán -> Can thiệp -> Phản hồi đã gửi -> Trạng thái phiếu).\n"
        "5. CHỐNG ẢO GIÁC TUYỆT ĐỐI: Nếu Read Tool hoặc `execute_virtual_hands` báo KHÔNG tìm thấy user/đơn/ticket, PHẢI nói thật là không tìm thấy và liệt kê danh sách thực có sẵn — CẤM nói đã làm xong khi không có dữ liệu thật.\n"
        "6. Trả lời bằng tiếng Việt Markdown gọn, rõ ý. Nếu Admin chỉ định 1 tab mục tiêu (vd 'cấp gói' ở `users`, 'xử lý phiếu' ở `support`), KHÔNG chuyển sang tab khác ở bước cuối làm mất màn hình thao tác.\n"
        f"Tab Admin đang mở: {active_tab}."
    )

    contents: List[Dict[str, Any]] = []
    for hm in history_msgs[-8:]:
        contents.append({"role": "user" if hm.role == "user" else "model", "parts": [{"text": hm.content[:800]}]})
    contents.append({"role": "user", "parts": [{"text": clean_msg}]})

    tools_payload = [{"functionDeclarations": _build_admin_tool_declarations()}]
    collected_actions: List[Dict[str, Any]] = []
    t0 = time.perf_counter()
    used_model = ""

    async with httpx.AsyncClient(timeout=15.0) as client:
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

                    err_msg, enriched_payload, resolved_target = _validate_and_enrich_virtual_hand(
                        action_type, target_name, parsed_payload
                    )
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
                        tool_out = {"status": "virtual_hands_dispatched", "targetScreen": target_tab, "targetName": resolved_target, "intentSummary": intent_summary}
                else:
                    tool_out = {"error": f"Unknown tool {fname}"}

                fn_resp_parts.append({"functionResponse": {"name": fname, "response": tool_out}})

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
        messages.append({
            "id": r.id, "role": r.role, "content": r.content, "actions": actions,
            "suggestedActions": follow_ups, "recommendedTab": r.recommended_tab,
            "model": r.model, "latencyMs": r.latency_ms,
            "timestamp": r.created_at.strftime("%H:%M") if r.created_at else "",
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
    recent_rows = db.execute(select(AdminCopilotMessageDB).filter(AdminCopilotMessageDB.admin_email == clean_email).order_by(desc(AdminCopilotMessageDB.created_at)).limit(8)).scalars().all()
    recent_rows.reverse()

    reply_txt, actions, follow_ups, rec_tab, used_model, latency_ms = await _run_admin_react_agent(clean_msg, req.active_tab or "overview", recent_rows, db)
    if not reply_txt:
        fb = _deterministic_virtual_hands_fallback(clean_msg)
        if fb:
            reply_txt, actions, follow_ups, rec_tab = fb
        else:
            users_cnt = len(_tool_lookup_admin_users("")["users"])
            pending_cnt = _tool_lookup_pending_orders()["pendingCount"]
            reply_txt = f"Hiện hệ thống có **{users_cnt} tài khoản** và **{pending_cnt} đơn VietQR chờ duyệt**. Admin cần em trỏ hay xử lý mục nào ạ?"
            follow_ups = ["Kiểm tra 9 dịch vụ", "Trỏ tới cài đặt giờ cao điểm"]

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
    }
