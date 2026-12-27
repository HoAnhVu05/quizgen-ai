# -*- coding: utf-8 -*-
"""UI target authorization and virtual-hands guard for ui_whitelist."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .ui_whitelist_lookup import _EDIT_INTENT_RE, lookup_ui_addresses
from .ui_whitelist_sanitize import get_ui_element, get_ui_zone, load_ui_whitelist

import sys

def _uw():
    return sys.modules[f"{__package__}.ui_whitelist"]

def _get_system_feature_flags(ctx: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Đọc trạng thái bật/tắt (bảo trì) của các phân hệ từ snapshot hoặc admin.db."""
    try:
        from .executors.common import get_system_feature_flags
        return get_system_feature_flags(ctx)
    except Exception:
        return {}


def authorize_ui_target(
    user_role: str,
    target_screen: str = "",
    target_name: str = "",
    amap: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, str]]:
    """
    Chốt chặn phân quyền RBAC dùng chung cho mọi lệnh điều hướng / tương tác UI (`ui.openView`, `ui.interact`, `virtual_hands`).
    Kiểm tra đồng thời cả `targetScreen` lẫn `zone.screen` tra từ `quantaUIAddressMap.json` để tránh lách quyền qua `targetName`.
    """
    role = str(user_role or "").strip().lower()
    if role == "admin":
        return None

    t_screen = str(target_screen or "").strip().lower()
    t_name = str(target_name or "").strip().lower()
    el_screen = ""
    if t_name:
        safe_map = amap if isinstance(amap, dict) else load_ui_whitelist()
        elements = safe_map.get("elements") if isinstance(safe_map.get("elements"), dict) else {}
        zones = safe_map.get("zones") if isinstance(safe_map.get("zones"), dict) else {}
        el_meta = elements.get(target_name) or elements.get(t_name)
        if isinstance(el_meta, dict):
            z_id = str(el_meta.get("zone") or "")
            el_screen = str((zones.get(z_id) or {}).get("screen") or "").strip().lower()

    effective_screens = {s for s in (t_screen, el_screen) if s}
    if any(s in ("admin", "admin_portal") or s.startswith("admin.") for s in effective_screens) or t_name.startswith(
        ("admin-", "topheader-admin-", "nav-admin-")
    ):
        return {
            "error": "FORBIDDEN_ADMIN_SCOPE",
            "hint": "Tài khoản không có quyền truy cập Cổng Quản trị Hệ thống (Admin Portal). Hãy từ chối lịch sự và thông báo giới hạn phân quyền.",
        }

    if role != "student" and (
        any(s in ("student", "student_portal") or s.startswith("student.") for s in effective_screens)
        or t_name.startswith("student-")
    ):
        return {
            "error": "FORBIDDEN_PORTAL_SCOPE",
            "hint": "Cổng Sinh viên chỉ dành cho tài khoản sinh viên hoặc quản trị viên.",
        }

    lecturer_only_screens = ("upload", "generate", "review", "bank", "qgroup", "forum", "analytics")
    if role == "student" and any(s in lecturer_only_screens for s in effective_screens):
        return {
            "error": "FORBIDDEN_PORTAL_SCOPE",
            "hint": "Tài khoản Sinh viên không có quyền truy cập không gian làm việc của Giảng viên.",
        }

    return None


def validate_virtual_hands_call(
    action_type: str,
    target_name: str,
    payload: Optional[Dict[str, Any]],
    user_message: str = "",
    ctx: Optional[Dict[str, Any]] = None,
    target_screen: str = "",
    *,
    explicit_target_screen: str = "",
) -> Optional[Dict[str, Any]]:
    """
    Chốt chặn Closed-World UI Grounding trước khi phát lệnh Bàn tay ảo xuống trình duyệt:
    - Chặn nếu phân hệ đích đang BẢO TRÌ (`forum_enabled`, `qgroup_enabled`, `payments_enabled`, `qti_export_enabled`).
    - Xác minh chặt `targetName` / `waitZone` / `select_item` / `.modal` với `quantaUIAddressMap.json`.
    - Chặn nhầm `post_forum` khi người dùng yêu cầu chỉnh sửa bài cũ.
    """
    safe_ctx = ctx or {}
    safe_payload = payload if isinstance(payload, dict) else {}
    user_role = str(safe_ctx.get("userRole") or safe_ctx.get("role") or "").strip().lower()
    t_screen = (target_screen or "").strip().lower()
    amap = load_ui_whitelist()

    rbac_err = authorize_ui_target(user_role, t_screen, str(target_name or ""), amap=amap)
    if rbac_err:
        return rbac_err

    if user_role != "admin":
        ui_snap = safe_ctx.get("uiSnapshot") if isinstance(safe_ctx.get("uiSnapshot"), dict) else {}
        snap_global = ui_snap.get("global") if isinstance(ui_snap.get("global"), dict) else {}
        flags = (
            snap_global.get("featureFlags")
            if isinstance(snap_global.get("featureFlags"), dict) and snap_global.get("featureFlags")
            else _uw()._get_system_feature_flags(safe_ctx)
        )
        is_forum_act = t_screen == "forum" or action_type in (
            "post_forum", "edit_post", "delete_post", "like_comment_post", "delete_forum_comment", "share_post"
        )
        is_qgroup_act = t_screen == "qgroup" or action_type in (
            "unfriend", "send_qgroup_message", "send_qgroup_exam", "broadcast_qgroup_message", "send_friend_request",
            "respond_friend_request", "create_qgroup", "leave_group", "call_huddle", "record_voice",
        )
        is_payment_act = action_type in ("open_pricing",)
        is_qti_act = (
            "qti" in (action_type or "").lower()
            or "qti" in str(target_name or "").lower()
            or (
                action_type == "manage_question_bank"
                and str(safe_payload.get("format") or "").strip().lower() in ("qti", "zip")
            )
        )
        if is_forum_act and flags.get("forum_enabled") is False:
            return {
                "error": "MODULE_IN_MAINTENANCE",
                "module": "forum",
                "hint": "Phân hệ Diễn đàn Học thuật hiện đang BẢO TRÌ theo cấu hình Quản trị viên. BẮT BUỘC dừng thao tác và báo thẳng sự thật cho Thầy/Cô biết.",
            }
        if is_qgroup_act and flags.get("qgroup_enabled") is False:
            return {
                "error": "MODULE_IN_MAINTENANCE",
                "module": "qgroup",
                "hint": "Phân hệ Nhóm Q-Group hiện đang BẢO TRÌ theo cấu hình Quản trị viên. BẮT BUỘC dừng thao tác và báo thẳng sự thật cho Thầy/Cô biết.",
            }
        if is_payment_act and flags.get("payments_enabled") is False:
            return {
                "error": "MODULE_IN_MAINTENANCE",
                "module": "payments",
                "hint": "Phân hệ Thanh toán & Gói cước hiện đang BẢO TRÌ theo cấu hình Quản trị viên. Hãy báo thẳng cho Thầy/Cô biết.",
            }
        if is_qti_act and flags.get("qti_export_enabled") is False:
            return {
                "error": "MODULE_IN_MAINTENANCE",
                "module": "qti_export",
                "hint": "Tính năng Xuất Gói LMS (QTI 2.1) hiện đang TẠM BẢO TRÌ theo cấu hình Quản trị viên. Hãy báo thẳng sự thật cho Thầy/Cô biết.",
            }

    ui_snap_ctx = safe_ctx.get("uiSnapshot") if isinstance(safe_ctx.get("uiSnapshot"), dict) else {}
    snap_glob_ctx = ui_snap_ctx.get("global") if isinstance(ui_snap_ctx.get("global"), dict) else {}
    if "visibleTestIds" in safe_ctx and safe_ctx["visibleTestIds"] is not None:
        raw_vis_ids = safe_ctx["visibleTestIds"]
    elif "visibleTestIds" in ui_snap_ctx and ui_snap_ctx["visibleTestIds"] is not None:
        raw_vis_ids = ui_snap_ctx["visibleTestIds"]
    else:
        raw_vis_ids = snap_glob_ctx.get("visibleTestIds")
    vis_ids_list = [str(x).strip() for x in raw_vis_ids if str(x).strip()] if isinstance(raw_vis_ids, list) else None
    cur_screen_ctx = str(safe_ctx.get("currentScreen") or snap_glob_ctx.get("currentScreen") or "").strip().lower()
    open_modal_ctx = str(safe_ctx.get("openModalId") or ui_snap_ctx.get("openModalId") or snap_glob_ctx.get("openModalId") or "").strip()
    eff_explicit_scr = (explicit_target_screen or str(safe_ctx.get("_explicitTargetScreen") or "")).strip().lower()

    ui_target_err = _uw().validate_low_level_ui_target(
        action_type=action_type,
        target_name=target_name,
        payload=safe_payload,
        amap=amap,
        lookup_fn=lookup_ui_addresses,
        current_screen=cur_screen_ctx,
        visible_test_ids=vis_ids_list,
        open_modal_id=open_modal_ctx,
        explicit_target_screen=eff_explicit_scr,
    )
    if ui_target_err:
        return ui_target_err

    if action_type in ("click", "type", "set_value") and target_name:
        _matched_id, el_meta = _uw().resolve_registered_ui_element(str(target_name).strip(), amap.get("elements") or {})
        if isinstance(el_meta, dict) and el_meta.get("aiCallable") is False:
            return {
                "error": "UI_ELEMENT_NOT_AI_CALLABLE",
                "targetName": str(target_name).strip(),
                "hint": f"Phần tử '{target_name}' được đánh dấu aiCallable=false, không thể bấm/nhập trực tiếp qua Bàn tay ảo.",
            }

    if action_type == "post_forum" and _EDIT_INTENT_RE.search(user_message or ""):
        return {
            "error": "INTENT_MISMATCH_EDIT_NOT_NEW",
            "hint": (
                "Người dùng yêu cầu CHỈNH SỬA / BỔ SUNG bài viết hiện có, KHÔNG phải đăng bài mới! "
                "Hãy gọi `edit_post` với `mode='append'`."
            ),
        }

    if action_type == "create_qgroup":
        g_name = str(safe_payload.get("groupName") or safe_payload.get("name") or target_name or "").strip()
        if not g_name:
            return {
                "error": "MISSING_GROUP_NAME",
                "hint": "Thiếu tên nhóm mới (`payload.groupName`). Hãy hỏi Thầy tên nhóm muốn tạo.",
            }
        safe_payload["groupName"] = g_name

    if action_type == "manage_question_bank":
        b_act = str(safe_payload.get("bankAction") or "view").strip().lower()
        if b_act not in ("view", "export", "delete", "filter", "reshuffle"):
            return {
                "error": "INVALID_BANK_ACTION",
                "hint": "`payload.bankAction` phải là một trong: 'view', 'export', 'delete', 'filter', 'reshuffle'.",
            }

    if action_type == "review_workspace_action":
        r_act = str(safe_payload.get("reviewAction") or "").strip().lower()
        if r_act not in ("approve", "reject", "approve_all", "select_question", "proceed_to_bank"):
            return {
                "error": "INVALID_REVIEW_ACTION",
                "hint": "`payload.reviewAction` phải là một trong: 'approve', 'reject', 'approve_all', 'select_question', 'proceed_to_bank'.",
            }

    return None
