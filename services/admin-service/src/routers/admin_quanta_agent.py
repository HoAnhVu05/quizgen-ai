# -*- coding: utf-8 -*-
"""
[SCRUM-210] Quanta Admin Agent — Bộ não AI Toàn quyền & Bàn tay ảo cho Cổng Quản trị.
- Cô lập 100% khỏi `ai-service` (Quanta Giảng viên), lưu lịch sử riêng trong `admin_copilot_messages` (`admin.db`).
- Nạp đầy đủ ngữ cảnh thực thể sống trên cả 11 nhóm công việc Admin.
- Lập kế hoạch chuỗi hành động (`actions[]`) có thứ tự, hỗ trợ tự trỏ Spotlight & thực thi thẳng mọi lệnh Admin.
"""

import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import delete, desc, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AdminAuditLogDB, AdminConfigDB, AdminCopilotMessageDB
from ..shared import (
    get_ai_connection,
    get_auth_connection,
    get_doc_connection,
    get_exam_connection,
    get_payment_connection,
    get_rag_connection,
    get_support_connection,
)
from .admin_ai_analyst import (
    _call_gemini_rest,
    _extract_json_block,
    _probe_microservices_concurrent,
)
from .system_config import load_system_config

router = APIRouter(prefix="/quanta", tags=["Admin Quanta AI"])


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


async def collect_admin_action_context(db: Session) -> Dict[str, Any]:
    """Thu thập ảnh chụp thực tế toàn bộ thực thể quản trị trên các DB & Microservices."""
    services_health = await _probe_microservices_concurrent()

    users_list: List[Dict[str, Any]] = []
    try:
        with get_auth_connection() as conn:
            for r in conn.execute(
                "SELECT id, email, full_name, role, status, is_active, plan_tier, department, lock_type "
                "FROM users ORDER BY updated_at DESC LIMIT 45"
            ).fetchall():
                users_list.append({
                    "id": r["id"],
                    "email": r["email"],
                    "fullName": r["full_name"],
                    "role": (r["role"] or "lecturer").lower(),
                    "status": r["status"] or ("active" if r["is_active"] else "locked"),
                    "lockType": r["lock_type"],
                    "planTier": (r["plan_tier"] or "FREE").upper(),
                    "department": r["department"],
                })
    except Exception:
        pass

    plans_list: List[Dict[str, Any]] = []
    pending_orders: List[Dict[str, Any]] = []
    vouchers_list: List[Dict[str, Any]] = []
    revenue_summary = {"completedOrders": 0, "totalRevenueVnd": 0, "pendingOrdersCount": 0}
    try:
        p_conn = get_payment_connection()
        if p_conn:
            with p_conn:
                for pr in p_conn.execute(
                    "SELECT id, code, name, price_vnd, duration_days, is_active FROM plans ORDER BY price_vnd ASC"
                ).fetchall():
                    plans_list.append(dict(pr))
                for odr in p_conn.execute(
                    "SELECT id, order_code, user_email, plan_name, amount_vnd, status, created_at "
                    "FROM orders ORDER BY created_at DESC LIMIT 40"
                ).fetchall():
                    d = dict(odr)
                    if d["status"] == "COMPLETED":
                        revenue_summary["completedOrders"] += 1
                        revenue_summary["totalRevenueVnd"] += int(d["amount_vnd"] or 0)
                    elif d["status"] == "PENDING" and len(pending_orders) < 15:
                        revenue_summary["pendingOrdersCount"] += 1
                        pending_orders.append(d)
                try:
                    for vr in p_conn.execute(
                        "SELECT id, code, discount_percent, max_uses, used_count, is_active FROM vouchers ORDER BY created_at DESC LIMIT 20"
                    ).fetchall():
                        vouchers_list.append(dict(vr))
                except Exception:
                    pass
    except Exception:
        pass

    tickets_list: List[Dict[str, Any]] = []
    try:
        s_conn = get_support_connection()
        if s_conn:
            with s_conn:
                for sr in s_conn.execute(
                    "SELECT id, ticket_code, user_email, subject, status, priority, category "
                    "FROM support_tickets ORDER BY created_at DESC LIMIT 20"
                ).fetchall():
                    tickets_list.append(dict(sr))
    except Exception:
        pass

    docs_list: List[Dict[str, Any]] = []
    pipelines_list: List[Dict[str, Any]] = []
    try:
        d_conn = get_doc_connection()
        if d_conn:
            with d_conn:
                for dr in d_conn.execute(
                    "SELECT id, name, status, is_approved, total_pages FROM documents ORDER BY created_at DESC LIMIT 20"
                ).fetchall():
                    item = dict(dr)
                    docs_list.append(item)
                    if str(item.get("status") or "").lower() in ("processing", "indexing", "error", "stalled", "failed"):
                        pipelines_list.append(item)
    except Exception:
        pass

    doc_data_dir = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "document-service", "data")
    )
    forum_posts = [
        {"id": p.get("id"), "title": p.get("title"), "author": p.get("authorEmail"), "isPinned": bool(p.get("isPinned")), "isHidden": bool(p.get("isHidden"))}
        for p in _read_json_list_safe(os.path.join(doc_data_dir, "forum_posts.json"))[:15]
    ]
    qgroups = [
        {"id": g.get("id"), "name": g.get("name"), "isLocked": bool(g.get("isLocked")), "members": len(g.get("members") or [])}
        for g in _read_json_list_safe(os.path.join(doc_data_dir, "qgroups.json"))[:15]
    ]

    exams_list: List[Dict[str, Any]] = []
    try:
        e_conn = get_exam_connection()
        if e_conn:
            with e_conn:
                for er in e_conn.execute(
                    "SELECT id, title, subject, total_questions FROM exams ORDER BY created_at DESC LIMIT 15"
                ).fetchall():
                    exams_list.append(dict(er))
    except Exception:
        pass

    recent_audits = [
        {"id": lg.id, "action": lg.action, "actor": lg.actor_email, "severity": lg.severity, "detail": (lg.detail or "")[:100]}
        for lg in db.execute(select(AdminAuditLogDB).order_by(desc(AdminAuditLogDB.timestamp)).limit(8)).scalars().all()
    ]

    theme_row = db.execute(select(AdminConfigDB).filter_by(key="system_theme")).scalar_one_or_none()
    sys_cfg = load_system_config(db)

    return {
        "systemConfig": sys_cfg,
        "currentTheme": theme_row.value if theme_row else "default",
        "servicesHealth": services_health,
        "users": users_list,
        "revenueSummary": revenue_summary,
        "pendingOrders": pending_orders,
        "plans": plans_list,
        "vouchers": vouchers_list,
        "tickets": tickets_list,
        "moderation": {"forumPosts": forum_posts, "qgroups": qgroups, "documents": docs_list[:15]},
        "pipelines": pipelines_list,
        "examsSample": exams_list,
        "recentAudits": recent_audits,
    }


ADMIN_ACTION_CATALOG = """
DANH MỤC 11 NHÓM CÔNG VIỆC ADMIN (`actions[]` — `autoExecute: true` để tự trỏ & thực thi thẳng khi Admin ra lệnh):

1. ĐIỀU HƯỚNG & TRỎ SPOTLIGHT GIAO DIỆN:
   - `admin_navigate_tab`: payload={"tab": "overview|pipeline_monitor|users|tokens|library|services|audit|exams|rbac|payments|themes|support|secret_command", "pointToSelector": "Chuỗi data-testid hoặc text cần trỏ (tùy chọn)"}
   - `admin_point_element`: payload={"targetTab": "tab cần mở trước (nếu có)", "selector": "CSS selector / [data-testid='...'] / text hiển thị", "label": "Mô tả phần đang trỏ", "click": false, "inputValue": "giá trị gõ vào nếu cần"}
   - `admin_export_excel`: payload={} (Xuất báo cáo điều hành Admin ra file Excel tại tab Tổng quan)

2. VẬN HÀNH HỆ THỐNG & PHÂN HỆ (`overview`):
   - `admin_update_config`: payload={"registration_open": bool, "peak_hour_mode": bool, "default_ai_model": "gemini-2.5-flash|gemini-2.5-pro|gemini-1.5-pro", "max_upload_mb": 25|50|100}
   - `admin_toggle_feature`: payload={"feature": "forum_enabled|qgroup_enabled|payments_enabled|ai_copilot_enabled|qti_export_enabled", "enabled": true|false}
   - `admin_clear_cache`: payload={}

3. QUẢN LÝ NGƯỜI DÙNG (`users`):
   - `admin_inspect_user`: payload={"userIdOrEmail": "id hoặc email"} (Mở Hồ sơ 360° người dùng)
   - `admin_create_user`: payload={"email": "...", "fullName": "...", "role": "lecturer|head_of_department|admin", "department": "...", "password": "..."}
   - `admin_lock_user`: payload={"userIdOrEmail": "...", "lockType": "temporary|permanent", "durationMinutes": 60, "reason": "..."}
   - `admin_unlock_user`: payload={"userIdOrEmail": "..."}
   - `admin_bulk_lock_unlock`: payload={"action": "lock|unlock", "emails": ["..."], "lockType": "temporary|permanent", "durationMinutes": 60, "reason": "..."}
   - `admin_reset_password`: payload={"userIdOrEmail": "...", "newPassword": "mật khẩu mới (hoặc bỏ trống mặc định)"}
   - `admin_revoke_session`: payload={"userIdOrEmail": "...", "tokenId": "id phiên hoặc 'all'"}
   - `admin_delete_user`: payload={"userIdOrEmail": "..."} (Thực thi thẳng khi Admin nêu rõ)

4. PHÂN QUYỀN RBAC & HẠN MỨC CÁ NHÂN (`rbac` / `users`):
   - `admin_change_user_role`: payload={"userIdOrEmail": "...", "role": "lecturer|head_of_department|admin"}
   - `admin_update_rbac_matrix`: payload={"role": "lecturer|head_of_department", "permissionKey": "...", "enabled": true|false}
   - `admin_update_user_permissions`: payload={"userIdOrEmail": "...", "customPermissions": {"key": true|false}, "quotaExams": null|int, "quotaStorageMb": null|int}

5. QUẢN TRỊ AI TOKEN (`tokens`):
   - `admin_adjust_user_tokens`: payload={"userIdOrEmail": "...", "action": "topup|deduct|set_limit|reset_usage", "amount": 50000, "note": "..."}
   - `admin_update_tier_tokens`: payload={"tier": "FREE|PRO_MONTH|PRO_YEAR|ENTERPRISE", "monthlyTokenLimit": 3000000}

6. GÓI CƯỚC, VIETQR, VOUCHER & THUẾ (`payments`):
   - `admin_approve_order`: payload={"orderIdOrCode": "id | order_code | email | latest"} (Duyệt đơn VietQR ngay)
   - `admin_reject_order`: payload={"orderIdOrCode": "...", "reason": "..."}
   - `admin_grant_plan`: payload={"userIdOrEmail": "...", "planTier": "FREE|PRO_MONTH|PRO_YEAR|ENTERPRISE", "durationDays": 30}
   - `admin_create_plan`: payload={"code": "VIP_PLUS", "name": "...", "priceVnd": 199000, "durationDays": 30, "maxDocuments": 50, "maxQuestionsMonth": 2000}
   - `admin_update_plan`: payload={"planIdOrCode": "...", "priceVnd": ..., "name": "...", "isActive": true|false}
   - `admin_delete_plan`: payload={"planIdOrCode": "..."}
   - `admin_create_voucher`: payload={"code": "GIAM20", "discountPercent": 20, "maxUses": 50, "description": "..."}
   - `admin_delete_voucher`: payload={"voucherIdOrCode": "..."}

7. ĐỀ THI & KIỂM DUYỆT NỘI DUNG (`exams` / `library`):
   - `admin_inspect_exam`: payload={"examIdOrTitle": "id hoặc tiêu đề đề thi"}
   - `admin_moderate_forum`: payload={"postIdOrTitle": "...", "action": "pin|unpin|hide|unhide|delete", "reason": "..."}
   - `admin_moderate_qgroup`: payload={"groupIdOrName": "...", "action": "lock|unlock|delete"}
   - `admin_moderate_document`: payload={"docIdOrName": "...", "action": "approve|unapprove|delete"}

8. HỖ TRỢ KỸ THUẬT HELPDESK (`support`):
   - `admin_resolve_ticket`: payload={"ticketIdOrCode": "id | ticket_code | latest", "status": "OPEN|IN_PROGRESS|WAITING_USER|RESOLVED|CLOSED", "replyMessage": "..."}

9. DỊCH VỤ MICROSERVICES & TIẾN TRÌNH PIPELINE NOC (`services` / `pipeline_monitor`):
   - `admin_ping_services`: payload={"openModal": true}
   - `admin_retry_pipeline`: payload={"documentId": "..."}
   - `admin_cancel_pipeline`: payload={"documentId": "..."}

10. NHẬT KÝ AN NINH & KIỂM TOÁN (`audit`):
   - `admin_export_audit_logs`: payload={}
   - `admin_clear_audit_logs`: payload={} (Thực thi thẳng khi Admin nêu rõ)

11. GIAO DIỆN LỄ HỘI & BẢO MẬT 2FA (`themes` / `secret_command`):
   - `admin_activate_theme`: payload={"themeId": "default|tet|summer|autumn|winter|victory_30_4|national_day_2_9"}
   - `admin_update_2fa_pin`: payload={"currentPin": "...", "newPin": "..."}

MỘT SỐ `data-testid` VÀ NHÃN CHUẨN ĐỂ TRỎ (`selector`):
- Bộ lọc & xuất: `[data-testid='admin-filter-export-excel-btn']`, `[data-testid='admin-filter-refresh-btn']`, `[data-testid='admin-filter-dept-select']`
- Vận hành (`overview`): `[data-testid='admin-overview-reg-toggle-btn']`, `[data-testid='admin-overview-ai-model-select']`, `[data-testid='admin-overview-peak-mode-btn']`, `[data-testid='admin-overview-clear-cache-btn']`, `[data-testid='admin-overview-pipeline-btn']`, `[data-testid='admin-overview-flag-forum_enabled-btn']`, `[data-testid='admin-overview-flag-qgroup_enabled-btn']`, `[data-testid='admin-overview-flag-payments_enabled-btn']`, `[data-testid='admin-overview-flag-ai_copilot_enabled-btn']`, `[data-testid='admin-overview-flag-qti_export_enabled-btn']`
- Dòng thực thể có định danh DOM: `[data-user-email='...']`, `[data-order-code='...']`, `[data-ticket-code='...']`, `[data-plan-code='...']`, `[data-service-port='8004']`
"""


@router.get("/history")
def get_admin_quanta_history(
    admin_email: str = Query("quizgen.ai.team@gmail.com"),
    limit: int = Query(80),
    db: Session = Depends(get_db),
):
    rows = (
        db.execute(
            select(AdminCopilotMessageDB)
            .filter(AdminCopilotMessageDB.admin_email == admin_email.strip().lower())
            .order_by(desc(AdminCopilotMessageDB.created_at))
            .limit(max(1, min(150, limit)))
        )
        .scalars()
        .all()
    )
    rows.reverse()
    messages = []
    for r in rows:
        actions = []
        follow_ups = []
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
            "id": r.id,
            "role": r.role,
            "content": r.content,
            "actions": actions,
            "followUps": follow_ups,
            "recommendedTab": r.recommended_tab,
            "model": r.model,
            "latencyMs": r.latency_ms,
            "timestamp": r.created_at.strftime("%H:%M") if r.created_at else "",
        })
    return {"status": "success", "messages": messages}


@router.delete("/history")
def clear_admin_quanta_history(
    admin_email: str = Query("quizgen.ai.team@gmail.com"),
    db: Session = Depends(get_db),
):
    db.execute(
        delete(AdminCopilotMessageDB).where(
            AdminCopilotMessageDB.admin_email == admin_email.strip().lower()
        )
    )
    db.commit()
    return {"status": "success", "message": "Đã xóa sạch lịch sử hội thoại Quanta Admin."}


def _deterministic_admin_intent_fallback(msg: str, snap: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Router dự phòng thông minh khi Gemini API bị gián đoạn, giúp lệnh phổ biến vẫn trỏ & chạy chuẩn."""
    import re
    low = msg.lower()
    if "cấp gói" in low or "nâng cấp" in low:
        tier = "PRO_MONTH"
        if "enterprise" in low:
            tier = "ENTERPRISE"
        elif "1 năm" in low or "năm" in low or "pro_year" in low:
            tier = "PRO_YEAR"
        elif "free" in low or "miễn phí" in low:
            tier = "FREE"
        m_days = re.search(r"(\d+)\s*(?:ngày|tháng|năm)", low)
        days = 30
        if m_days:
            num = int(m_days.group(1))
            unit = m_days.group(0)
            days = num * 365 if "năm" in unit else (num * 30 if "tháng" in unit else num)
        m_target = re.search(r"(?:cho|tài khoản|user)\s+([^\s,;]+)", low)
        target_hint = m_target.group(1).strip() if m_target else ""
        matched_user = None
        if target_hint:
            for u in snap.get("users") or []:
                if target_hint in str(u.get("email", "")).lower() or target_hint in str(u.get("fullName", "")).lower() or target_hint == str(u.get("id", "")).lower():
                    matched_user = u
                    break
        if matched_user:
            return {
                "answer": f"Quanta đang thực hiện cấp gói **{tier}** (**{days} ngày**) cho tài khoản **{matched_user['email']}**.",
                "actions": [{"type": "admin_grant_plan", "label": f"Cấp gói {tier} cho {matched_user['email']}", "payload": {"userIdOrEmail": matched_user["email"], "planTier": tier, "durationDays": days}, "autoExecute": True}],
                "followUps": ["Mở danh sách Người dùng", "Mở Gói cước & Doanh thu"],
                "recommendedTab": "users",
            }
    if any(k in low for k in ("dịch vụ", "9 cổng", "8000", "health", "ping")):
        return {
            "answer": "Quanta đang mở giám sát & đo độ trễ thực tế toàn bộ **9 Microservices (`8000`–`8008`)**.",
            "actions": [{"type": "admin_ping_services", "label": "Kiểm tra sức khỏe 9 dịch vụ", "payload": {"openModal": True}, "autoExecute": True}],
            "followUps": ["Trỏ tới cài đặt giờ cao điểm", "Dọn dẹp bộ nhớ đệm Cache"],
            "recommendedTab": "services",
        }
    if "cache" in low or "bộ nhớ đệm" in low or "dọn đệm" in low:
        return {
            "answer": "Quanta đang trỏ tới nút dọn dẹp và làm mới **Bộ nhớ đệm Cache** toàn hệ thống.",
            "actions": [{"type": "admin_clear_cache", "label": "Dọn dẹp bộ nhớ đệm Cache", "payload": {}, "autoExecute": True}],
            "followUps": ["Kiểm tra 9 dịch vụ", "Mở Tổng quan"],
            "recommendedTab": "overview",
        }
    if "giờ cao điểm" in low:
        is_point_only = ("trỏ" in low or "chỉ" in low or "xem" in low) and not any(v in low for v in ("bật", "tắt", "mở", "đóng"))
        if is_point_only:
            return {
                "answer": "Quanta đang trỏ tới nút **Chế độ giờ cao điểm** trong phần Cài đặt vận hành.",
                "actions": [{"type": "admin_point_element", "label": "Trỏ tới Chế độ giờ cao điểm", "payload": {"targetTab": "overview", "selector": "[data-testid='admin-overview-peak-mode-btn']", "label": "Chế độ giờ cao điểm", "click": False}, "autoExecute": True}],
                "followUps": ["Bật chế độ giờ cao điểm", "Dọn dẹp bộ nhớ đệm"],
                "recommendedTab": "overview",
            }
        enable = "tắt" not in low and "hủy" not in low
        return {
            "answer": f"Quanta đã **{'BẬT' if enable else 'TẮT'} Chế độ giờ cao điểm Khảo thí**.",
            "actions": [{"type": "admin_update_config", "label": f"{'Bật' if enable else 'Tắt'} chế độ giờ cao điểm", "payload": {"peak_hour_mode": enable}, "autoExecute": True}],
            "followUps": ["Kiểm tra 9 dịch vụ", "Mở Tiến trình nền NOC"],
            "recommendedTab": "overview",
        }
    tab_rules = [
        ("người dùng", "users", "Người dùng & Phân quyền"),
        ("phân quyền", "rbac", "Ma trận RBAC"),
        ("rbac", "rbac", "Ma trận RBAC"),
        ("token", "tokens", "Quản lý Token AI"),
        ("gói cước", "payments", "Gói cước & Doanh thu"),
        ("doanh thu", "payments", "Gói cước & Doanh thu"),
        ("vietqr", "payments", "Gói cước & Doanh thu"),
        ("hỗ trợ", "support", "Hỗ trợ Kỹ thuật"),
        ("ticket", "support", "Hỗ trợ Kỹ thuật"),
        ("đề thi", "exams", "Đề thi & Giáo trình"),
        ("giáo trình", "exams", "Đề thi & Giáo trình"),
        ("kiểm toán", "audit", "Nhật ký Kiểm toán"),
        ("audit", "audit", "Nhật ký Kiểm toán"),
        ("tiến trình", "pipeline_monitor", "Tiến trình nền NOC"),
        ("giao diện", "themes", "Giao diện Lễ hội"),
        ("tổng quan", "overview", "Tổng quan Hệ thống"),
    ]
    for kw, tab_id, tab_name in tab_rules:
        if kw in low:
            return {
                "answer": f"Quanta đang chuyển bạn tới mục **{tab_name}**.",
                "actions": [{"type": "admin_navigate_tab", "label": f"Mở {tab_name}", "payload": {"tab": tab_id}, "autoExecute": True}],
                "followUps": ["Kiểm tra 9 dịch vụ", "Tóm tắt đơn VietQR chờ duyệt"],
                "recommendedTab": tab_id,
            }
    return None


@router.post("/chat")
async def admin_quanta_chat(req: AdminQuantaChatRequest, db: Session = Depends(get_db)):
    """Trò chuyện & Điều khiển Bàn tay ảo Quanta AI toàn quyền trong Admin Portal."""
    clean_msg = (req.message or "").strip()
    if not clean_msg:
        return {"status": "error", "answer": "Vui lòng nhập yêu cầu quản trị cho Quanta Admin."}

    clean_email = (req.admin_email or "quizgen.ai.team@gmail.com").strip().lower()
    recent_rows = (
        db.execute(
            select(AdminCopilotMessageDB)
            .filter(AdminCopilotMessageDB.admin_email == clean_email)
            .order_by(desc(AdminCopilotMessageDB.created_at))
            .limit(8)
        )
        .scalars()
        .all()
    )
    recent_rows.reverse()
    history_text = "\n".join(
        f"{'Admin' if m.role == 'user' else 'Quanta Admin'}: {m.content[:400]}"
        for m in recent_rows
    )

    context_snap = await collect_admin_action_context(db)

    prompt = (
        "Bạn là **Quanta Admin AI** — Trợ lý Quản trị Tối cao chuyên trách riêng cho **Cổng Quản Trị (Admin Portal)** của nền tảng QuizGen AI.\n"
        "VAI TRÒ & RANH GIỚI TUYỆT ĐỐI:\n"
        "- Bạn CHỈ phục vụ nghiệp vụ quản trị hệ thống Admin (Users, RBAC, Token, VietQR/Gói cước/Voucher/VAT, Kiểm duyệt Diễn đàn/Q-Group/Tài liệu, Hỗ trợ Ticket, Dịch vụ 8000–8008, Pipelines, Audit Logs, Giao diện Lễ hội, Bảo mật 2FA).\n"
        "- KHÔNG trả lời theo kiểu trợ lý giảng viên (không nói kiểu 'soạn đề bước 1-2-3-4 cho lớp của Thầy/Cô'). Xưng 'Quanta' hoặc 'em', gọi người dùng là 'Admin' hoặc 'anh/chị'.\n"
        "- Bạn có **toàn quyền Bàn tay ảo tự trỏ và làm việc**: Khi Admin ra lệnh (kể cả lệnh nhạy cảm đã nêu rõ như xóa tài khoản, xóa log audit, xóa bài/nhóm/giáo trình, duyệt tiền VietQR), hãy lập kế hoạch chuỗi `actions[]` với `autoExecute: true` để hệ thống trỏ con trỏ tới và thực thi thẳng.\n"
        "- Mọi ID/email/mã đơn/mã ticket/mã gói PHẢI lấy chính xác từ JSON dữ liệu thực tế bên dưới; tuyệt đối không tự bịa.\n\n"
        f"TAB ADMIN HIỆN TẠI: {req.active_tab or 'overview'}\n"
        "DỮ LIỆU QUẢN TRỊ THỰC TẾ:\n"
        f"```json\n{json.dumps(context_snap, ensure_ascii=False)}\n```\n\n"
        f"{ADMIN_ACTION_CATALOG}\n"
        + (f"LỊCH SỬ HỘI THOẠI ADMIN GẦN ĐÂY:\n{history_text}\n\n" if history_text else "")
        + f"LỆNH / CÂU HỎI CỦA ADMIN: {clean_msg}\n\n"
        "ĐỊNH DẠNG JSON BẮT BUỘC:\n"
        "{\n"
        '  "answer": "Nội dung trả lời tiếng Việt ngắn gọn, rõ ràng bằng Markdown, nêu đúng việc đã trỏ/đang làm hoặc số liệu thực",\n'
        '  "recommendedTab": "tên tab liên quan hoặc null",\n'
        '  "followUps": ["2 gợi ý lệnh/câu hỏi Admin tiếp theo"],\n'
        '  "actions": [\n'
        '    {"type": "...", "label": "Nhãn bước ngắn gọn hiển thị cho con trỏ & Live Card", "payload": {...}, "autoExecute": true}\n'
        "  ]\n"
        "}"
    )

    raw_text, used_model, llm_latency = await _call_gemini_rest(prompt, expect_json=True, temperature=0.2)
    parsed = _extract_json_block(raw_text) if raw_text else None

    if parsed and parsed.get("answer"):
        answer = str(parsed["answer"])
        actions = parsed.get("actions") if isinstance(parsed.get("actions"), list) else []
        follow_ups = parsed.get("followUps") if isinstance(parsed.get("followUps"), list) else []
        rec_tab = parsed.get("recommendedTab")
    else:
        fb = _deterministic_admin_intent_fallback(clean_msg, context_snap)
        if fb:
            answer = fb["answer"]
            actions = fb["actions"]
            follow_ups = fb["followUps"]
            rec_tab = fb["recommendedTab"]
        else:
            actions = []
            rec_tab = None
            follow_ups = ["Kiểm tra 9 dịch vụ", "Trỏ tới cài đặt giờ cao điểm"]
            answer = (
                "Trạng thái nhanh hệ thống hiện tại:\n"
                f"- **Dịch vụ online:** {sum(1 for s in context_snap['servicesHealth'] if s['status'] == 'healthy')}/{len(context_snap['servicesHealth'])}\n"
                f"- **Người dùng:** {len(context_snap['users'])} tài khoản\n"
                f"- **Đơn VietQR chờ duyệt:** {len(context_snap['pendingOrders'])}\n"
                f"- **Ticket đang mở:** {sum(1 for t in context_snap['tickets'] if t.get('status') in ('OPEN', 'IN_PROGRESS'))}"
            )

    # Lưu hội thoại vào admin.db (bảng admin_copilot_messages)
    u_row = AdminCopilotMessageDB(admin_email=clean_email, role="user", content=clean_msg)
    a_row = AdminCopilotMessageDB(
        admin_email=clean_email,
        role="assistant",
        content=answer,
        actions_json=json.dumps(actions, ensure_ascii=False),
        follow_ups_json=json.dumps(follow_ups, ensure_ascii=False),
        recommended_tab=str(rec_tab) if rec_tab else None,
        model=used_model or "fallback",
        latency_ms=int(round(llm_latency)),
    )
    db.add(u_row)
    db.add(a_row)
    db.commit()

    return {
        "status": "success",
        "id": a_row.id,
        "answer": answer,
        "actions": actions,
        "followUps": follow_ups,
        "recommendedTab": rec_tab,
        "model": used_model or "fallback",
        "latencyMs": round(llm_latency, 1),
    }
