# -*- coding: utf-8 -*-
"""Planner tool domain maps, visibility rules, and declaration builders."""
from __future__ import annotations
from typing import Any, Dict, Iterable, List, Optional, Set
from google.genai import types
try:
    from ..copilot_router import DOMAINS, route_intent
except (ImportError, ValueError):
    try:
        from src.copilot_router import DOMAINS, route_intent
    except ImportError:
        from copilot_router import DOMAINS, route_intent
from .tools_catalog_docs_exam import DOCS_EXAM_TOOLS, FuncDecl
from .tools_catalog_social_study import SOCIAL_STUDY_TOOLS
from .tools_catalog_account_admin_ui import ACCOUNT_ADMIN_UI_TOOLS, _normalize_legacy_name

V3_TOOLS: Dict[str, Dict[str, Any]] = {**DOCS_EXAM_TOOLS, **SOCIAL_STUDY_TOOLS, **ACCOUNT_ADMIN_UI_TOOLS}

READ_TOOL_NAMES: Set[str] = {
    "doc.list",
    "doc.readPages",
    "doc.searchRag",
    "exam.list",
    "qgroup.findContacts",
    "forum.listPosts",
    "studyGroup.list",
    "billing.read",
    "web.search",
}

WRITE_TOOL_NAMES: Set[str] = {
    "doc.manage",
    "exam.generate",
    "exam.reviewAction",
    "exam.export",
    "qgroup.sendMessage",
    "qgroup.chatManage",
    "qgroup.group",
    "qgroup.friend",
    "forum.managePost",
    "studyGroup.manage",
    "account.manage",
    "payment.manage",
    "support.prepareTicket",
    "ui.openView",
}

V3_DOMAIN_TOOLS: Dict[str, Set[str]] = {
    "docs_generate": {
        "doc.list",
        "doc.readPages",
        "doc.searchRag",
        "doc.manage",
        "exam.generate",
        "ui.openView",
    },
    "review_bank_export": {
        "doc.list",
        "exam.list",
        "exam.reviewAction",
        "exam.export",
        "ui.openView",
    },
    "qgroup": {
        "qgroup.findContacts",
        "qgroup.sendMessage",
        "qgroup.chatManage",
        "qgroup.group",
        "qgroup.friend",
        "exam.list",
        "ui.openView",
    },
    "forum": {
        "forum.listPosts",
        "forum.managePost",
        "doc.list",
        "ui.openView",
    },
    "study_groups": {
        "studyGroup.list",
        "studyGroup.manage",
        "exam.list",
        "ui.openView",
    },
    "billing_support": {
        "billing.read",
        "account.manage",
        "payment.manage",
        "support.prepareTicket",
        "doc.searchRag",
        "ui.openView",
    },
    "general": {
        "doc.list",
        "doc.searchRag",
        "exam.list",
        "billing.read",
        "account.manage",
        "web.search",
        "ui.openView",
    },
}

_DOMAIN_COMPAT_MAP: Dict[str, tuple[str, ...]] = {
    "qgroup_forum": ("qgroup", "forum"),
    "general_admin": ("general",),
}


ALWAYS_CORE_TOOLS: Set[str] = {
    "ui.openView",
    "doc.list",
    "exam.list",
    "qgroup.findContacts",
    "forum.listPosts",
    "studyGroup.list",
    "billing.read",
    "web.search",
}

_PLANNER_DOMAIN_TOOL_MAP: Dict[str, Set[str]] = {
    "docs_generate": {"doc.list", "doc.readPages", "doc.searchRag", "doc.manage", "exam.generate", "exam.export"},
    "review_bank_export": {"doc.list", "exam.list", "exam.reviewAction", "exam.export"},
    "qgroup": {"qgroup.findContacts", "qgroup.sendMessage", "qgroup.chatManage", "qgroup.group", "qgroup.friend", "studyGroup.list", "studyGroup.manage", "exam.list"},
    "forum": {"forum.listPosts", "forum.managePost"},
    "study_groups": {"studyGroup.list", "studyGroup.manage", "qgroup.findContacts", "qgroup.sendMessage", "exam.list"},
    "billing_support": {"billing.read", "support.prepareTicket", "account.manage", "payment.manage", "doc.searchRag"},
    "general": {"doc.searchRag", "doc.list", "billing.read", "account.manage", "web.search", "ui.openView"},
    # 5->7 compatibility aliases & screen shortcuts
    "qgroup_forum": {"qgroup.findContacts", "qgroup.sendMessage", "qgroup.chatManage", "qgroup.group", "qgroup.friend", "forum.listPosts", "forum.managePost"},
    "general_admin": {"doc.searchRag", "doc.list", "billing.read", "account.manage", "web.search", "ui.openView"},
    "student_groups": {"studyGroup.list", "studyGroup.manage", "qgroup.findContacts", "qgroup.sendMessage", "exam.list"},
    "exam": {"exam.list", "exam.generate", "exam.reviewAction", "exam.export"},
    "bank": {"exam.list", "exam.reviewAction", "exam.export"},
    "review": {"exam.list", "exam.reviewAction", "exam.export"},
    "generate": {"doc.list", "doc.readPages", "doc.searchRag", "exam.generate"},
    "doc": {"doc.list", "doc.readPages", "doc.searchRag", "doc.manage"},
    "upload": {"doc.list", "doc.readPages", "doc.searchRag", "doc.manage"},
    "textbook": {"doc.readPages", "doc.searchRag", "doc.manage"},
    "support": {"billing.read", "support.prepareTicket"},
    "account": {"billing.read", "account.manage"},
    "profile": {"billing.read", "account.manage"},
    "payment": {"billing.read", "payment.manage"},
    "pricing": {"billing.read", "payment.manage"},
    "billing": {"billing.read", "payment.manage", "support.prepareTicket"},
}

_SCREEN_TO_PLANNER_DOMAIN: Dict[str, str] = {
    "upload": "upload",
    "generate": "generate",
    "review": "review",
    "bank": "bank",
    "qgroup": "qgroup",
    "forum": "forum",
    "study_groups": "study_groups",
    "student_groups": "study_groups",
    "support": "support",
    "pricing": "pricing",
    "profile": "profile",
    "dashboard": "general",
    "admin": "general",
    "analytics": "general",
}


def _expand_compat_domains(domains: Optional[Iterable[str]]) -> List[str]:
    out: List[str] = []
    for raw in domains or ():
        d = str(raw).strip().lower()
        if not d:
            continue
        for mapped in _DOMAIN_COMPAT_MAP.get(d, (d,)):
            if mapped not in out:
                out.append(mapped)
    return out


_LECTURER_ONLY_TOOLS: Set[str] = {
    "doc.manage",
    "exam.generate",
    "exam.reviewAction",
    "exam.export",
    "exam.list",
    "forum.listPosts",
    "forum.managePost",
}


def _apply_role_tool_filter(tools_map: Dict[str, Dict[str, Any]], user_role: Optional[str]) -> Dict[str, Dict[str, Any]]:
    if (user_role or "").strip().lower() == "student":
        return {k: v for k, v in tools_map.items() if k not in _LECTURER_ONLY_TOOLS}
    return tools_map


def select_planner_tools(
    domains: Optional[Iterable[str]] = None,
    current_screen: Optional[str] = None,
    message: str = "",
    route_mode: Optional[str] = None,
    predicted_tools: Optional[Iterable[str]] = None,
    user_role: Optional[str] = None,
    route_info: Optional[Dict[str, Any]] = None,
    has_attachments: bool = False,
) -> Dict[str, Dict[str, Any]]:
    """
    Chọn tập con `V3_TOOLS` cho Phase 1 Planner theo 7 miền + màn hình + Thang mở khóa 4 tầng ONNX.
    Tương thích ngược 100% khi caller không truyền `route_info` hoặc xác suất.
    """
    if isinstance(route_info, dict) and (
        route_info.get("domain_probs")
        or route_info.get("domainProbs")
        or route_info.get("mode_probs")
        or route_info.get("modeProbs")
        or route_info.get("tool_probs")
        or route_info.get("toolProbs")
        or str(route_info.get("route_mode") or "").strip().lower() == "fallback_all"
    ):
        try:
            from .router_escalation import resolve_router_escalation_tier
        except ImportError:
            from src.quanta_v3.router_escalation import resolve_router_escalation_tier
        picked, tier, _diag = resolve_router_escalation_tier(
            route_info,
            current_screen=current_screen,
            message=message,
            user_role=user_role,
            has_attachments=has_attachments,
            v3_tools=V3_TOOLS,
            domain_tool_map=_PLANNER_DOMAIN_TOOL_MAP,
            screen_to_domain=_SCREEN_TO_PLANNER_DOMAIN,
            write_tool_names=WRITE_TOOL_NAMES,
            normalize_tool_fn=_normalize_legacy_name,
            role_filter_fn=_apply_role_tool_filter,
            predicted_tools=predicted_tools,
        )
        route_info["escalationTier"] = tier
        route_info["selectedToolCount"] = len(picked)
        return picked

    if route_mode == "fallback_all":
        return _apply_role_tool_filter(dict(V3_TOOLS), user_role)

    msg = (message or "").strip()
    if "[QUANTA_INCIDENT_RECOVERY]" in msg:
        return _apply_role_tool_filter(dict(V3_TOOLS), user_role)

    dom_list = _expand_compat_domains(domains)
    if not dom_list or len(dom_list) >= 4:
        return _apply_role_tool_filter(dict(V3_TOOLS), user_role)
    if any(d not in _PLANNER_DOMAIN_TOOL_MAP for d in dom_list):
        return _apply_role_tool_filter(dict(V3_TOOLS), user_role)

    screen_key = str(current_screen or "").strip().lower()
    valid_pred_tools = {
        norm_t
        for raw_t in (predicted_tools or [])
        if (norm_t := _normalize_legacy_name(str(raw_t).strip())) in V3_TOOLS
    }
    if route_mode == "onnx_router_int8" and valid_pred_tools:
        selected: Set[str] = {"ui.openView", "doc.searchRag"}
        selected.update(valid_pred_tools)
        for d in dom_list:
            selected.update(_PLANNER_DOMAIN_TOOL_MAP[d])
        if screen_key:
            inferred = _SCREEN_TO_PLANNER_DOMAIN.get(screen_key)
            if not inferred and screen_key in _PLANNER_DOMAIN_TOOL_MAP:
                inferred = screen_key
            if inferred and inferred != "general":
                selected.update(_PLANNER_DOMAIN_TOOL_MAP.get(inferred, set()))
        return _apply_role_tool_filter({name: V3_TOOLS[name] for name in V3_TOOLS if name in selected}, user_role)

    selected = set(ALWAYS_CORE_TOOLS)
    for d in dom_list:
        selected.update(_PLANNER_DOMAIN_TOOL_MAP[d])

    if screen_key:
        inferred_dom = _SCREEN_TO_PLANNER_DOMAIN.get(screen_key)
        if not inferred_dom and screen_key in _PLANNER_DOMAIN_TOOL_MAP:
            inferred_dom = screen_key
        if inferred_dom:
            selected.update(_PLANNER_DOMAIN_TOOL_MAP.get(inferred_dom, set()))

    return _apply_role_tool_filter({name: V3_TOOLS[name] for name in V3_TOOLS if name in selected}, user_role)


READONLY_ACTION_ALLOWLIST: Dict[str, Set[str]] = {}


def filter_v3_tool_names(
    domains: Optional[Iterable[str]] = None,
    read_only: bool = False,
    allowed_tools: Optional[Iterable[str]] = None,
    include_readonly_actions: bool = False,
    predicted_tools: Optional[Iterable[str]] = None,
) -> List[str]:
    """Lọc danh sách tên tool v3 theo 7 miền (tương thích 5->7) hoặc chế độ chỉ đọc thuần túy."""
    if allowed_tools is not None:
        allow_set = {_normalize_legacy_name(str(t)) for t in allowed_tools}
        names = [n for n in V3_TOOLS if n in allow_set]
    elif domains is not None:
        dom_set = set(_expand_compat_domains(domains))
        picked: Set[str] = set()
        for dom in dom_set:
            picked.update(V3_DOMAIN_TOOLS.get(dom, set()))
        if predicted_tools:
            picked.update(nt for t in predicted_tools if (nt := _normalize_legacy_name(str(t))) in V3_TOOLS)
        names = [n for n in V3_TOOLS if n in picked] if picked else list(V3_TOOLS.keys())
    else:
        names = list(V3_TOOLS.keys())

    if read_only:
        allowed_ro = set(READ_TOOL_NAMES)
        if include_readonly_actions and READONLY_ACTION_ALLOWLIST:
            allowed_ro.update(READONLY_ACTION_ALLOWLIST.keys())
        names = [n for n in names if n in allowed_ro]
    return names


def extract_ui_visibility_and_disabled(source: Dict[str, Any]) -> tuple[List[str], Dict[str, str]]:
    """Trích `visibleTestIds` và map `disabledTestIds -> reason` từ snapshot hoặc uiSnapshot."""
    if not isinstance(source, dict):
        return [], {}
    ui_snap = source.get("uiSnapshot") if isinstance(source.get("uiSnapshot"), dict) else {}
    snap_glob = ui_snap.get("global") if isinstance(ui_snap.get("global"), dict) else {}
    raw_vis = source.get("visibleTestIds") or ui_snap.get("visibleTestIds") or snap_glob.get("visibleTestIds") or []
    visible: List[str] = []
    if isinstance(raw_vis, list):
        for item in raw_vis:
            tid = str(item or "").strip()
            if tid and tid not in visible:
                visible.append(tid)

    raw_dis = source.get("disabledTestIds") or ui_snap.get("disabledTestIds") or snap_glob.get("disabledTestIds")
    disabled_map: Dict[str, str] = {}
    if isinstance(raw_dis, dict):
        for k, v in raw_dis.items():
            tid = str(k or "").strip()
            if tid:
                disabled_map[tid] = str(v or "").strip()
    elif isinstance(raw_dis, list):
        for item in raw_dis:
            if isinstance(item, dict):
                tid = str(item.get("id") or item.get("testId") or "").strip()
                if tid:
                    disabled_map[tid] = str(item.get("reason") or "").strip()
            elif (tid := str(item or "").strip()):
                disabled_map[tid] = ""
    return visible, disabled_map


def build_planner_tool_rules(
    selected_names: Set[str],
    openapi_tools: List[Dict[str, Any]],
    user_message: str,
) -> List[str]:
    """Sinh quy tắc kiến trúc ngắn gọn, tổng quát cho Phase 1 Planner (chi tiết nằm trong Tool Schema)."""
    del openapi_tools, user_message
    rules_lines = [
        "- Ưu tiên Atomic Tool; `ui.openView` chỉ cho điều hướng/UI thuần (cấm bấm `[DISABLED]`).",
        "- Thiếu ID/đối tượng/nội dung bắt buộc -> đọc trước bằng Read Tool hoặc `mode:\"clarify\"`, CẤM tự bịa.",
        "- Ngày/âm lịch lấy từ `timeContext` (GMT+7); dùng `web.search` kèm ngày khi tra tin mới.",
    ]
    if "qgroup.group" in selected_names or "studyGroup.manage" in selected_names:
        rules_lines.append(
            "- Tách bạch Q-Group (`qg-`, `qgroup.*`) và Lớp học tập SV (`sgrp-`, `studyGroup.manage`); "
            "`invite_lecturer` chỉ dành cho giảng viên. Chung 'nhóm X': đọc cả hai trước, >= 2 ứng viên thì `clarify`."
        )
    if "account.manage" in selected_names:
        rules_lines.append(
            "- Đăng xuất trình duyệt hiện tại: `ui.openView(actionType:\"click\", targetName:\"sidebar-logout-btn\")`; "
            "chỉ thu hồi thiết bị khác mới gọi `account.manage(action:\"revoke_sessions\")`."
        )
    if "exam.generate" in selected_names or "exam.export" in selected_names:
        rules_lines.append(
            "- Sinh đề: bám `activeBookId` nếu cùng môn, khác môn thì `doc.list` trước; giữ `topicQuery` là tên môn thuần. "
            "Chỉ ghép `exam.export` khi user yêu cầu xuất/lưu file."
        )
    if "qgroup.friend" in selected_names:
        rules_lines.append("- Chỉ tìm người -> chỉ gọi `qgroup.findContacts`, CẤM tự gọi `qgroup.friend`.")
    return rules_lines


def route_v3_tools_for_query(
    message: str,
    current_screen: str = "dashboard",
    history: Optional[List[Dict[str, Any]]] = None,
    read_only: bool = False,
) -> Dict[str, Any]:
    """Kết hợp `copilot_router.route_intent` để chọn tập con tool v3 phù hợp nhất."""
    route_info = route_intent(message, current_screen=current_screen, history=history)
    domains = route_info.get("domains") or list(DOMAINS)
    if route_info.get("route_mode") == "fallback_all":
        tool_names = filter_v3_tool_names(domains=None, read_only=read_only)
    else:
        tool_names = filter_v3_tool_names(domains=domains, read_only=read_only)
    return {
        "routeInfo": route_info,
        "toolNames": tool_names,
    }


def get_v3_tool_declarations(
    allowed_tools: Optional[Iterable[str]] = None,
    domains: Optional[Iterable[str]] = None,
    read_only: bool = False,
    include_readonly_actions: bool = False,
    predicted_tools: Optional[Iterable[str]] = None,
) -> Optional[types.Tool]:
    """Chuyển đổi tập tool v3 thành `google.genai.types.Tool` cho Gemini Function Calling."""
    names = filter_v3_tool_names(
        domains=domains,
        read_only=read_only,
        allowed_tools=allowed_tools,
        include_readonly_actions=include_readonly_actions,
        predicted_tools=predicted_tools,
    )
    if not names:
        return None
    decls = [
        FuncDecl(
            name=spec["name"],
            description=spec["description"],
            parameters=spec["schema"],
        )
        for name in names
        for spec in [V3_TOOLS[name]]
    ]
    return types.Tool(function_declarations=decls)
