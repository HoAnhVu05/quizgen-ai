# -*- coding: utf-8 -*-
"""billing.*/support.*/account.*/payment.*/ui.*/web.* atomic tool definitions."""
from __future__ import annotations
from typing import Any, Dict
try:
    from ..copilot_router import DOMAINS
except (ImportError, ValueError):
    try:
        from src.copilot_router import DOMAINS
    except ImportError:
        from copilot_router import DOMAINS
from .tools_catalog_docs_exam import Schema, T, _ATTACHMENT_SCHEMA, _arr, _b, _i, _obj, _s


def _normalize_legacy_name(name: str) -> str:
    clean = (name or "").strip()
    alias_map = {
        "doc_list": "doc.list",
        "doc_readPages": "doc.readPages",
        "doc_searchRag": "doc.searchRag",
        "doc_manage": "doc.manage",
        "exam_list": "exam.list",
        "exam_inspect": "exam.inspect",
        "exam_generate": "exam.generate",
        "exam_reviewAction": "exam.reviewAction",
        "exam_export": "exam.export",
        "qgroup_findContacts": "qgroup.findContacts",
        "qgroup_sendMessage": "qgroup.sendMessage",
        "qgroup_chatManage": "qgroup.chatManage",
        "qgroup.setMute": "qgroup.chatManage",
        "qgroup_setMute": "qgroup.chatManage",
        "qgroup.setPreference": "qgroup.chatManage",
        "qgroup_setPreference": "qgroup.chatManage",
        "qgroup.setPin": "qgroup.chatManage",
        "qgroup_setPin": "qgroup.chatManage",
        "qgroup_group": "qgroup.group",
        "qgroup_friend": "qgroup.friend",
        "forum_listPosts": "forum.listPosts",
        "forum_managePost": "forum.managePost",
        "studyGroup_list": "studyGroup.list",
        "studyGroup_manage": "studyGroup.manage",
        "billing_read": "billing.read",
        "support_prepareTicket": "support.prepareTicket",
        "account_manage": "account.manage",
        "payment_manage": "payment.manage",
        "ui_openView": "ui.openView",
        "web_search": "web.search",
    }
    return alias_map.get(clean, clean)


ACCOUNT_ADMIN_UI_TOOLS: Dict[str, Dict[str, Any]] = {
    "billing.read": {
        "name": "billing.read",
        "readOnly": True,
        "domains": ["billing_support", "general"],
        "description": "Chỉ đọc hồ sơ/tùy chọn/gói/đơn/quota/ticket/FAQ. Tra đơn: `billing.read` hoặc `payment.manage(auto_detect)`, KHÔNG `create_order`.",
        "schema": _obj(
            {
                "action": _s(
                    "Mục cần đọc",
                    enum=["get_profile", "list_prefs", "list_plans", "my_subscription", "order_history", "order_status", "quota", "list_tickets", "ticket_detail", "support_unread", "faq"],
                ),
                "plan_code": _s("Mã gói"),
                "order_id": _s("Mã đơn"),
                "ticket_id": _s("ID ticket"),
                "category_id": _s("ID danh mục FAQ"),
                "article_slug": _s("Slug/ID FAQ"),
                "query": _s("Từ khóa FAQ"),
                "status": _s("Lọc trạng thái"),
                "limit": _i("Tối đa"),
            },
            required=["action"],
        ),
    },
    "support.prepareTicket": {
        "name": "support.prepareTicket",
        "readOnly": False,
        "domains": ["billing_support"],
        "description": "Phiếu hỗ trợ (soạn `autoSubmit: false`, trả lời, đổi TT, CSAT, FAQ).",
        "schema": _obj(
            {
                "mode": _s(
                    "Chế độ xử lý",
                    enum=["prepare", "reply", "update_status", "feedback", "faq_vote", "auto_suggest"],
                ),
                "title": _s("Tiêu đề"),
                "description": _s("Mô tả lỗi (>=15 ký tự)"),
                "category": _s("Loại phiếu", enum=["technical", "billing", "account", "feature", "academic"]),
                "priority": _s("Ưu tiên", enum=["low", "normal", "high", "urgent"]),
                "autoSubmit": _b("true chỉ khi đòi gửi ngay"),
                "ticket_id": _s("ID/mã phiếu"),
                "message": _s("Nội dung phản hồi"),
                "status": _s("Trạng thái mới", enum=["OPEN", "IN_PROGRESS", "WAITING_USER", "RESOLVED", "CLOSED", "CANCELLED"]),
                "rating": _i("Sao CSAT 1-5"),
                "comment": _s("Nhận xét CSAT/ghi chú"),
                "article_id": _s("ID bài FAQ"),
                "helpful": _b("Hữu ích?"),
            }
        ),
    },
    "account.manage": {
        "name": "account.manage",
        "readOnly": False,
        "domains": ["billing_support", "general"],
        "description": (
            "Sửa hồ sơ, tùy chọn, hạt nền, `open_change_password`, `revoke_sessions` (thiết bị khác). "
            "Đăng xuất hiện tại -> `ui.openView(click, sidebar-logout-btn)`. "
            "Đọc -> `billing.read`."
        ),
        "schema": _obj(
            {
                "action": _s(
                    "revoke_sessions: thiết bị khác; open_change_password: mở đổi MK",
                    enum=["update_profile", "set_prefs", "toggle_particles", "revoke_sessions", "open_change_password"],
                ),
                "full_name": _s("Họ tên"),
                "email": _s("Email"),
                "academic_title": _s("Học vị"),
                "academic_position": _s("Chức vụ"),
                "staff_id": _s("Mã GV"),
                "university": _s("Trường"),
                "faculty": _s("Khoa"),
                "department": _s("Bộ môn"),
                "office_room": _s("Phòng"),
                "phone_number": _s("SĐT"),
                "bio": _s("Giới thiệu"),
                "primary_subjects": _arr(_s("Môn"), desc="Môn chính"),
                "research_interests": _arr(_s("Hướng NC"), desc="Nghiên cứu"),
                "avatar_url": _s("URL ảnh thật (cấm '$IMAGE_0$')"),
                "enabled": _b("Bật/tắt hạt nền"),
                "preferences": _obj(
                    {
                        "showParticles": _b("Hạt nền"),
                        "theme": _s("Theme"),
                        "activeThemeId": _s("ID theme"),
                        "language": _s("Ngôn ngữ", enum=["vi", "en"]),
                        "notificationsEnabled": _b("Thông báo"),
                    },
                    desc="Tùy chọn (set_prefs)",
                ),
                "refresh_token": _s("Refresh token giữ lại"),
            },
            required=["action"],
        ),
    },
    "payment.manage": {
        "name": "payment.manage",
        "readOnly": False,
        "domains": ["billing_support"],
        "description": "Voucher, tạo đơn VietQR (`create_order`), đối soát (`auto_detect`). CHỈ `create_order` khi user đòi mua/nâng cấp; hỏi/tra đơn -> `billing.read` hoặc `auto_detect`.",
        "schema": _obj(
            {
                "action": _s("Thao tác thanh toán", enum=["validate_voucher", "create_order", "auto_detect"]),
                "plan_id": _s("ID gói"),
                "plan_code": _s("PRO_MONTH/PRO_YEAR/ENTERPRISE"),
                "order_id": _s("Mã đơn (auto_detect)"),
                "code": _s("Mã voucher (validate)"),
                "voucher_code": _s("Mã voucher (order)"),
                "payment_method": _s("Mặc định VIETQR", enum=["VIETQR"]),
            },
            required=["action"],
        ),
    },
    "ui.openView": {
        "name": "ui.openView",
        "readOnly": False,
        "domains": list(DOMAINS),
        "description": (
            "Điều hướng/thao tác UI thuần FE theo `UI_CANDIDATES`. "
            "Huddle: `select_item(qgroup-conversation-item)` -> `click(qgroup-header-huddle-btn)`. "
            "Đăng xuất máy này: `click(sidebar-logout-btn)`. Chỉ click nút màn khác sau khi `navigate`."
        ),
        "schema": _obj(
            {
                "actionType": _s(
                    "Loại thao tác UI",
                    enum=["navigate", "click", "type", "set_value", "select_item", "open_profile", "open_pricing", "open_billing", "open_support_tab", "wait_for"],
                ),
                "targetScreen": _s(
                    "Đích navigate/wait_for",
                    enum=["dashboard", "upload", "generate", "review", "bank", "qgroup", "forum", "study_groups", "support", "admin_portal", "student_portal"],
                ),
                "targetName": _s("ID từ UI_CANDIDATES"),
                "itemId": _s("ID/email/tên động (select_item)"),
                "kind": _s("qgroup|group|doc|exam|post|question"),
                "text": _s("Chuỗi nhập (type)"),
                "value": _s("Giá trị (set_value)"),
                "checked": _b("Checkbox (set_value)"),
                "mode": _s("Mặc định replace", enum=["replace", "append"]),
                "intentSummary": _s("Mô tả ngắn"),
                "selector": _s("CSS selector (wait_for)"),
                "timeoutMs": _i("Chờ ms"),
                "tab": _s("Tab con (my/library/qgroup; profile/security/academic; faq/my_tickets/create_ticket)"),
            },
            required=["actionType"],
        ),
    },
    "web.search": {
        "name": "web.search",
        "readOnly": True,
        "domains": ["general"],
        "description": "Tra cứu web ngoài hệ thống.",
        "schema": _obj(
            {
                "query": _s("Từ khóa"),
                "max_results": _i("Mặc định 5"),
            },
            required=["query"],
        ),
    },
}
