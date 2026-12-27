# -*- coding: utf-8 -*-
"""Quanta v3.3 Atomic Tools Catalog facade (exact 23 V3_TOOLS)."""
from __future__ import annotations

import asyncio
from typing import Any, Dict, Iterable, List, Optional, Set

from google.genai import types

try:
    from .error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS
except (ImportError, ValueError):
    from src.quanta_v3.error_catalog import SUPPORTED_EXAM_EXPORT_FORMATS

try:
    from ..copilot_router import DOMAINS, route_intent
except (ImportError, ValueError):
    try:
        from src.copilot_router import DOMAINS, route_intent
    except ImportError:
        from copilot_router import DOMAINS, route_intent

try:
    from .executors import execute_domain_tool, norm_result as _norm_result
except ImportError:
    from src.quanta_v3.executors import execute_domain_tool, norm_result as _norm_result

T = types.Type
Schema = types.Schema
FuncDecl = types.FunctionDeclaration

from .tools_catalog_docs_exam import DOCS_EXAM_TOOLS, _ATTACHMENT_SCHEMA, _arr, _b, _i, _obj, _s
from .tools_catalog_social_study import SOCIAL_STUDY_TOOLS
from .tools_catalog_account_admin_ui import ACCOUNT_ADMIN_UI_TOOLS, _normalize_legacy_name
from .tools_catalog_routing import (
    ALWAYS_CORE_TOOLS, READONLY_ACTION_ALLOWLIST, READ_TOOL_NAMES, V3_DOMAIN_TOOLS, V3_TOOLS, WRITE_TOOL_NAMES,
    _DOMAIN_COMPAT_MAP, _LECTURER_ONLY_TOOLS, _PLANNER_DOMAIN_TOOL_MAP, _SCREEN_TO_PLANNER_DOMAIN,
    _apply_role_tool_filter, _expand_compat_domains, build_planner_tool_rules,
    extract_ui_visibility_and_disabled, filter_v3_tool_names, get_v3_tool_declarations,
    route_v3_tools_for_query, select_planner_tools,
)

get_v3_genai_tool = get_v3_tool_declarations

V3_TOOL_STATUS_LABELS: Dict[str, str] = {
    "doc.list": "Đang tra cứu thư viện giáo trình...",
    "doc.readPages": "Đang đọc nội dung trang & mục lục giáo trình...",
    "doc.searchRag": "Đang tìm kiếm ngữ nghĩa trong giáo trình & tri thức hệ thống...",
    "doc.manage": "Đang thao tác quản lý, xem trước hoặc chia sẻ giáo trình...",
    "exam.list": "Đang tra cứu Ngân hàng Đề thi & chi tiết câu hỏi...",
    "exam.inspect": "Đang đọc chi tiết câu hỏi trong đề thi...",
    "exam.generate": "Đang khởi chạy quy trình sinh đề trên Exam Studio...",
    "exam.reviewAction": "Đang thao tác duyệt/chỉnh sửa câu hỏi Bước 3...",
    "exam.export": "Đang xuất tệp đề thi chuẩn A4...",
    "qgroup.findContacts": "Đang tra cứu danh bạ bạn bè & hội nhóm Q-Group...",
    "qgroup.sendMessage": "Đang gửi tin nhắn/tài liệu qua Q-Group...",
    "qgroup.chatManage": "Đang cập nhật cài đặt hội thoại Q-Group...",
    "qgroup.setMute": "Đang cập nhật trạng thái thông báo Q-Group...",
    "qgroup.group": "Đang thao tác quản lý nhóm chuyên môn Q-Group...",
    "qgroup.friend": "Đang xử lý kết nối bạn bè Q-Group...",
    "forum.listPosts": "Đang tìm kiếm bài viết trên Diễn đàn Học thuật...",
    "forum.managePost": "Đang thực hiện thao tác trên Diễn đàn Học thuật...",
    "studyGroup.list": "Đang tra cứu Kênh học tập, thành viên & bài tập sinh viên...",
    "studyGroup.manage": "Đang thao tác Kênh học tập & giao bài cho sinh viên...",
    "billing.read": "Đang tra cứu hồ sơ, gói cước, hạn mức token & phiếu hỗ trợ...",
    "support.prepareTicket": "Đang tạo/soạn phiếu hỗ trợ kỹ thuật...",
    "account.manage": "Đang cập nhật hồ sơ cá nhân, tùy chọn & phiên đăng nhập...",
    "payment.manage": "Đang xử lý mã giảm giá & tạo đơn nâng cấp gói cước...",
    "ui.openView": "Quanta đang điều hướng & thao tác giao diện...",
    "web.search": "Đang tra cứu thông tin thực tế trên Internet...",
}



get_v3_genai_tool = get_v3_tool_declarations


def _norm_result(
    ok: bool,
    *,
    item_id: Optional[str] = None,
    items: Optional[List[Any]] = None,
    url: Optional[str] = None,
    error: Optional[str] = None,
    action: Optional[Dict[str, Any]] = None,
    actions: Optional[List[Dict[str, Any]]] = None,
    rag_sources: Optional[List[Dict[str, Any]]] = None,
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "ok": bool(ok),
        "id": item_id or "",
        "items": items if isinstance(items, list) else [],
        "url": url or "",
        "error": error or "",
    }
    if action is not None:
        out["action"] = action
    if actions is not None:
        out["actions"] = actions
    if rag_sources:
        out["rag_sources"] = rag_sources
    if extra:
        out.update(extra)
    return out


async def execute_v3_tool(
    name: str,
    raw_args: Optional[Dict[str, Any]],
    context: Optional[Dict[str, Any]],
    user_message: str,
    generator: Any = None,
) -> Dict[str, Any]:
    """
    Thực thi 1 Atomic Command v3 và chuẩn hóa đầu ra `{ok, id, items, url, error, ...}`.
    Ủy quyền trực tiếp tới `quanta_v3.executors` (độc lập 100% với `copilot_tool_executor.py`).
    """
    clean_in = (name or "").strip()
    tool_name = _normalize_legacy_name(clean_in)
    args = dict(raw_args or {})
    if clean_in in ("qgroup.setMute", "qgroup_setMute", "qgroup.setPreference", "qgroup_setPreference", "qgroup.setPin", "qgroup_setPin") and not (args.get("action") or args.get("operation") or args.get("op")):
        args["action"] = "pin" if ("pinned" in args or "pin" in clean_in.lower()) else "mute"
    ctx = dict(context or {})
    return await execute_domain_tool(tool_name, args, ctx, user_message, generator=generator)
