# -*- coding: utf-8 -*-
"""
Quanta v3.3 — Unified CapabilitySpec Registry (`capability_registry.py`):
- Nguồn chân lý khai báo cho 23 Atomic Tools: `readOnly`, `domains`, `allowedRoles`,
  `moduleFlag`, `confirmPolicy`, `syncDomain`, `defaultScreen`.
- Thay thế chuỗi `if/elif` phân tán cho cổng `PAUSED_CONFIRM` (`detect_confirm_from_registry`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple

try:
    from .executors.common import parse_bool_arg
    from .openapi_bridge import get_openapi_bridge
    from .tools_catalog import READ_TOOL_NAMES, V3_TOOLS, WRITE_TOOL_NAMES
    from .v3_command_normalizer import cmd_map
except ImportError:
    from src.quanta_v3.executors.common import parse_bool_arg
    from src.quanta_v3.openapi_bridge import get_openapi_bridge
    from src.quanta_v3.tools_catalog import READ_TOOL_NAMES, V3_TOOLS, WRITE_TOOL_NAMES
    from src.quanta_v3.v3_command_normalizer import cmd_map

_ALL_ROLES: Tuple[str, ...] = ("lecturer", "student", "admin")
_STAFF_ROLES: Tuple[str, ...] = ("lecturer", "admin")
_LECTURER_ONLY_NAMES = frozenset({
    "doc.manage", "exam.generate", "exam.reviewAction", "exam.export",
    "exam.list", "forum.listPosts", "forum.managePost",
})
_MODULE_FLAG_MAP: Dict[str, str] = {
    "forum.listPosts": "forum_enabled",
    "forum.managePost": "forum_enabled",
    "qgroup.findContacts": "qgroup_enabled",
    "qgroup.sendMessage": "qgroup_enabled",
    "qgroup.chatManage": "qgroup_enabled",
    "qgroup.group": "qgroup_enabled",
    "qgroup.friend": "qgroup_enabled",
    "payment.manage": "payments_enabled",
}
_CONFIRM_POLICY_MAP: Dict[str, str] = {
    "doc.manage": "doc_delete",
    "ui.openView": "ui_delete_or_nested",
    "forum.managePost": "forum_delete",
    "exam.reviewAction": "exam_review_danger",
    "exam.export": "exam_delete",
    "qgroup.chatManage": "qgroup_danger",
    "qgroup.group": "qgroup_danger",
    "qgroup.friend": "qgroup_danger",
    "studyGroup.manage": "study_group_delete",
    "payment.manage": "payment_order",
    "qgroup.sendMessage": "qgroup_broadcast",
    "support.prepareTicket": "support_auto_submit",
    "account.manage": "account_revoke_sessions",
}
_QGROUP_DANGER_VERBS = {
    "unfriend": "hủy kết bạn",
    "leave": "rời khỏi nhóm",
    "leave_group": "rời khỏi nhóm",
    "disband": "giải tán nhóm",
    "disband_group": "giải tán nhóm",
    "transfer_owner": "chuyển quyền chủ nhóm",
    "kick_member": "mời thành viên ra khỏi nhóm",
    "clear_messages": "xóa toàn bộ tin nhắn trong cuộc trò chuyện",
    "delete_messages": "xóa toàn bộ tin nhắn trong cuộc trò chuyện",
    "delete_message": "xóa tin nhắn",
    "recall_message": "thu hồi tin nhắn",
}
_QGROUP_SCOPE_LABELS = {
    "all": "toàn bộ bạn bè và nhóm Q-Group",
    "all_friends": "tất cả bạn bè trên Q-Group",
    "all_groups": "tất cả nhóm trên Q-Group",
}
_LEGACY_CONFIRM_TOOL_ALIASES: Dict[str, str] = {
    "qgroup.membership": "qgroup.group",
    "support.ticket": "support.prepareTicket",
}


@dataclass(frozen=True)
class CapabilitySpec:
    """Đặc tả khai báo hợp nhất cho 1 Atomic Tool trong Quanta v3."""

    toolName: str
    readOnly: bool
    domains: Tuple[str, ...]
    allowedRoles: Tuple[str, ...]
    moduleFlag: Optional[str]
    confirmPolicy: str
    syncDomain: Optional[str]
    defaultScreen: Optional[str]


def _build_capability_specs() -> Dict[str, CapabilitySpec]:
    specs: Dict[str, CapabilitySpec] = {}
    for t_name, meta in V3_TOOLS.items():
        mapped = cmd_map.get(t_name)
        default_scr = mapped[1] if mapped else None
        sync_dom = mapped[2] if mapped else None
        specs[t_name] = CapabilitySpec(
            toolName=t_name,
            readOnly=bool(meta.get("readOnly")),
            domains=tuple(meta.get("domains") or ()),
            allowedRoles=_STAFF_ROLES if t_name in _LECTURER_ONLY_NAMES else _ALL_ROLES,
            moduleFlag=_MODULE_FLAG_MAP.get(t_name),
            confirmPolicy=_CONFIRM_POLICY_MAP.get(t_name, "none"),
            syncDomain=sync_dom,
            defaultScreen=default_scr,
        )
    return specs


CAPABILITY_SPECS: Dict[str, CapabilitySpec] = _build_capability_specs()


def get_capability_spec(tool_name: str) -> Optional[CapabilitySpec]:
    clean = (tool_name or "").strip()
    canon = _LEGACY_CONFIRM_TOOL_ALIASES.get(clean, clean)
    return CAPABILITY_SPECS.get(canon)


def validate_registry_parity() -> Dict[str, Any]:
    """Kiểm tra đối soát 1:1 giữa `CAPABILITY_SPECS`, `V3_TOOLS`, Read/Write sets và `cmd_map`."""
    spec_keys = set(CAPABILITY_SPECS.keys())
    tool_keys = set(V3_TOOLS.keys())
    missing = sorted(tool_keys - spec_keys)
    extra = sorted(spec_keys - tool_keys)
    rw_overlap = sorted(READ_TOOL_NAMES & WRITE_TOOL_NAMES)
    rw_mismatch = [
        k for k, sp in CAPABILITY_SPECS.items()
        if sp.readOnly != (k in READ_TOOL_NAMES) or sp.readOnly == (k in WRITE_TOOL_NAMES)
    ]
    return {
        "ok": not (missing or extra or rw_overlap or rw_mismatch),
        "count": len(CAPABILITY_SPECS),
        "missing": missing,
        "extra": extra,
        "rwOverlap": rw_overlap,
        "rwMismatch": rw_mismatch,
    }


def _confirm_meta(danger: str, title: str, summary: str, target_label: str) -> Dict[str, str]:
    return {"dangerLevel": danger, "title": title, "summary": summary, "targetLabel": target_label}


def detect_confirm_from_registry(
    tool_name: str,
    args: Dict[str, Any],
    bridge_getter: Optional[Callable[[], Any]] = None,
) -> Optional[Dict[str, str]]:
    """Áp dụng cổng xác nhận `PAUSED_CONFIRM` dựa trên `CapabilitySpec.confirmPolicy` (và OpenAPI `api.*`)."""
    t_name = (tool_name or "").strip()
    a = args or {}

    if t_name.startswith("api."):
        spec_api = (bridge_getter or get_openapi_bridge)().get_tool_spec(t_name)
        if spec_api is not None:
            if spec_api.method == "DELETE":
                return _confirm_meta("danger", "Xác nhận thao tác xóa dữ liệu", f"Thao tác này sẽ gọi {spec_api.method} {spec_api.path} ({spec_api.summary or t_name}).", spec_api.summary or spec_api.path)
            if spec_api.method == "POST" and "/orders/create" in spec_api.path:
                label = str(a.get("plan_id") or a.get("planId") or "gói cước")
                return _confirm_meta("payment", "Xác nhận khởi tạo đơn thanh toán", f"Hệ thống sẽ tạo đơn hàng thanh toán thật qua {spec_api.path}.", label)
        return None

    cap = get_capability_spec(t_name)
    policy = cap.confirmPolicy if cap is not None else "none"
    if policy == "none":
        return None

    op = str(a.get("operation") or a.get("action") or a.get("op") or "").strip().lower()
    if policy == "doc_delete" and op == "delete":
        label = str(a.get("documentName") or a.get("documentId") or "giáo trình")
        return _confirm_meta("danger", "Xác nhận xóa giáo trình", f"Thao tác này sẽ xóa vĩnh viễn giáo trình '{label}' và dữ liệu chỉ mục liên quan.", label)

    if policy == "ui_delete_or_nested":
        act_t = str(a.get("actionType") or "").strip().lower()
        if act_t == "delete_document":
            label = str(a.get("documentName") or a.get("documentId") or "tài liệu")
            return _confirm_meta("danger", "Xác nhận xóa tài liệu", f"Thao tác này sẽ xóa vĩnh viễn tài liệu '{label}' khỏi thư viện.", label)
        nested = a.get("command") if isinstance(a.get("command"), dict) else None
        if nested:
            ncid = str(nested.get("commandId") or nested.get("command") or "").strip()
            nargs = dict(nested.get("args") or nested.get("params") or {})
            return detect_confirm_from_registry(ncid, nargs, bridge_getter=bridge_getter)
        return None

    if policy == "forum_delete" and op in ("delete", "delete_comment"):
        label = str((a.get("commentId") or a.get("content") or a.get("postId")) if op == "delete_comment" else (a.get("title") or a.get("postId") or "bài viết diễn đàn"))
        kind_vi = "bình luận" if op == "delete_comment" else "bài viết"
        return _confirm_meta("danger", "Xác nhận xóa nội dung diễn đàn", f"Thao tác này sẽ xóa vĩnh viễn {kind_vi} '{label}' khỏi Diễn đàn Học thuật.", label)

    if policy == "exam_delete" and str(a.get("bankAction") or a.get("action") or "").strip().lower() == "delete":
        label = str(a.get("examTitle") or a.get("examId") or "đề thi")
        return _confirm_meta("danger", "Xác nhận xóa đề thi", f"Thao tác này sẽ xóa đề thi '{label}' khỏi Ngân hàng Đề.", label)

    if policy == "qgroup_danger" and op in _QGROUP_DANGER_VERBS:
        label = str(a.get("targetName") or a.get("groupName") or a.get("groupId") or a.get("targetId") or a.get("targetEmail") or "nhóm/bạn bè")
        act_vi = _QGROUP_DANGER_VERBS[op]
        return _confirm_meta("danger", f"Xác nhận {act_vi}", f"Thao tác này sẽ {act_vi} đối với '{label}' trên Q-Group.", label)

    if policy == "exam_review_danger":
        rev_act = str(a.get("reviewAction") or a.get("action") or "").strip().lower()
        if rev_act == "delete_exam":
            label = str(a.get("examTitle") or a.get("examId") or a.get("exam_id") or "đề thi").strip()
            return _confirm_meta("danger", "Xác nhận xóa đề thi", f"Thao tác này sẽ xóa đề thi '{label}' khỏi Ngân hàng Đề.", label)
        if rev_act == "delete_question":
            label = str(a.get("questionId") or a.get("questionIndex") or "câu hỏi").strip()
            return _confirm_meta("danger", "Xác nhận xóa câu hỏi", f"Thao tác này sẽ xóa/loại bỏ câu hỏi '{label}'.", label)

    if policy == "study_group_delete":
        mem_act = str(a.get("memberAction") or a.get("member_action") or "").strip().lower()
        sg_scope = str(a.get("scope") or "single").strip().lower()
        if op in ("post_announcement", "send_message") and sg_scope == "all_groups":
            act_lbl = "gửi thông báo hàng loạt" if op == "post_announcement" else "gửi tin nhắn hàng loạt"
            return _confirm_meta("danger", f"Xác nhận {act_lbl} tới tất cả lớp học tập", f"Thao tác này sẽ {act_lbl} tới toàn bộ lớp học tập đang hoạt động của Thầy/Cô.", "Tất cả lớp học tập")
        _sg_danger_labels = {
            "delete_group": "xóa vĩnh viễn nhóm học tập",
            "delete": "xóa vĩnh viễn nhóm học tập",
            "delete_assignment": "xóa vĩnh viễn bài giao",
            "delete_message": "xóa tin nhắn trong lớp học tập",
            "leave_group": "rời khỏi nhóm học tập",
            "regenerate_code": "tạo lại mã tham gia mới (mã cũ sẽ mất hiệu lực)",
            "lock_attempt": "khóa bài làm sinh viên",
            "grade_manual": "lưu điểm chấm thủ công cho bài làm",
            "remove_member": "mời thành viên ra khỏi lớp học tập",
            "reject_member": "từ chối yêu cầu tham gia của sinh viên",
        }
        if op in _sg_danger_labels or (op == "member_action" and mem_act in ("remove", "reject")):
            is_asg = op == "delete_assignment"
            verb_vi = _sg_danger_labels.get(op) or ("mời thành viên ra khỏi lớp học tập" if mem_act == "remove" else "từ chối yêu cầu tham gia của sinh viên")
            label = str(
                a.get("assignmentId" if is_asg else "groupName")
                or a.get("studentName")
                or a.get("memberId")
                or a.get("groupId")
                or ("bài giao" if is_asg else "nhóm học tập")
            )
            return _confirm_meta("danger", f"Xác nhận {verb_vi.split(' (', 1)[0]}", f"Thao tác này sẽ {verb_vi} đối với '{label}'.", label)

    if policy == "payment_order" and str(a.get("action") or "").strip().lower() == "create_order":
        label = str(a.get("plan_code") or a.get("planCode") or a.get("plan_id") or a.get("planId") or "gói cước")
        return _confirm_meta("payment", "Xác nhận khởi tạo đơn thanh toán", f"Hệ thống sẽ tạo đơn hàng thanh toán thật cho gói '{label}'.", label)

    if policy == "qgroup_broadcast":
        scope = str(a.get("scope") or "single").strip().lower()
        has_single_target = bool(str(a.get("targetId") or a.get("groupId") or a.get("targetName") or a.get("targetEmail") or "").strip())
        if scope in _QGROUP_SCOPE_LABELS and not has_single_target:
            scope_label = _QGROUP_SCOPE_LABELS[scope]
            return _confirm_meta("danger", "Xác nhận gửi tin nhắn hàng loạt", f"Thao tác này sẽ gửi tin nhắn đồng loạt tới {scope_label}.", scope_label)

    if policy == "support_auto_submit":
        mode = str(a.get("mode") or "prepare").strip().lower()
        if mode == "prepare" and parse_bool_arg(a.get("autoSubmit"), default=False) is True:
            label = str(a.get("title") or "Phiếu hỗ trợ kỹ thuật").strip()
            return _confirm_meta("danger", "Xác nhận gửi ngay phiếu hỗ trợ", f"Thao tác này sẽ tự động gửi phiếu hỗ trợ '{label}' ngay lập tức cho quản trị viên.", label)
        if mode == "update_status" and str(a.get("status") or "").strip().upper() in ("CLOSED", "CANCELLED"):
            st_up = str(a.get("status") or "").strip().upper()
            label = str(a.get("ticketId") or a.get("ticket_id") or a.get("id") or "phiếu hỗ trợ").strip()
            act_vi = "đóng" if st_up == "CLOSED" else "hủy"
            return _confirm_meta("danger", f"Xác nhận {act_vi} phiếu hỗ trợ", f"Thao tác này sẽ chuyển phiếu hỗ trợ '{label}' sang trạng thái {st_up}.", label)

    if policy == "account_revoke_sessions" and str(a.get("action") or "").strip().lower() == "revoke_sessions":
        return _confirm_meta("danger", "Xác nhận đăng xuất các thiết bị khác", "Thao tác này sẽ thu hồi toàn bộ phiên đăng nhập trên tất cả thiết bị khác (giữ nguyên phiên hiện tại).", "Các phiên đăng nhập khác")

    return None
