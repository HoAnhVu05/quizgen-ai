# -*- coding: utf-8 -*-
"""
Quanta v3.2 — V3 Command Normalizer (`v3_command_normalizer.py`):
- Chuẩn hóa kết quả tool Backend và OpenAPI Tool Bridge về các Frontend Commands hợp nhất (`cmd_map`).
- Suy luận `(syncDomain, targetScreen)` đồng bộ trạng thái UI (`SYNC_DOMAIN_EVENT_MAP`).
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Optional, Tuple

try:
    from .openapi_bridge import get_openapi_bridge
    from .ui_verbs import UI_INTERACT_VERBS
except ImportError:
    from src.quanta_v3.openapi_bridge import get_openapi_bridge
    from src.quanta_v3.ui_verbs import UI_INTERACT_VERBS

# Bảng ánh xạ lệnh chuẩn (raw_tool_or_cmd -> (commandId, defaultScreen, defaultSyncDomain)).
# Giữ nguyên cấu trúc 3-tuple literal để contract test (`test_layer1_contracts.py`) đối soát tự động.
cmd_map: Dict[str, Tuple[str, Optional[str], Optional[str]]] = {
    "qgroup.sendMessage": ("qgroup.sendMessage", "qgroup", "qgroup"),
    "qgroup.membership": ("qgroup.membership", "qgroup", "qgroup"),
    "qgroup.chatManage": ("qgroup.chatManage", "qgroup", "qgroup"),
    "qgroup.group": ("qgroup.group", "qgroup", "qgroup"),
    "qgroup.friend": ("qgroup.friend", "qgroup", "qgroup"),
    "studyGroup.manage": ("studyGroup.manage", "qgroup", "study_groups"),
    "forum.managePost": ("forum.managePost", "forum", "forum"),
    "doc.manage": ("doc.manage", "upload", "textbook"),
    "exam.generate": ("exam.generate", "generate", "exam"),
    "exam.reviewAction": ("exam.review", "review", "exam"),
    "exam.review": ("exam.review", "review", "exam"),
    "exam.export": ("exam.export", "bank", "qbank"),
    "support.prepareTicket": ("support.ticket", "support", "support"),
    "support.ticket": ("support.ticket", "support", "support"),
    "account.manage": ("account.manage", "profile.modal", "profile"),
    "payment.manage": ("payment.manage", "pricing.modal", "payment"),
    "ui.openView": ("ui.openView", None, "theme"),
    "ui.interact": ("ui.interact", None, None),
}

V3_COMMAND_MAP = cmd_map


def _infer_openapi_sync_target(service_name: str, path: str) -> Tuple[str, str]:
    """Suy luận `(syncDomain, targetScreen)` cho thao tác ghi qua OpenAPI Tool Bridge."""
    svc = (service_name or "").strip().lower()
    p = (path or "").strip().lower()
    if "/forum" in p:
        return "forum", "forum"
    if "/student/groups" in p or "/student/assignments" in p or svc == "student":
        return "study_groups", "qgroup"
    if "/qgroup" in p or "/friend" in p:
        return "qgroup", "qgroup"
    if svc == "document" or "/document" in p or "/textbook" in p or "/upload" in p:
        return "textbook", "upload"
    if svc == "exam":
        if "/bank" in p or "/exam" in p or "/export" in p:
            return "qbank", "bank"
        return "exam", "review"
    if svc == "support" or "/ticket" in p:
        return "support", "support"
    if svc == "payment" or any(k in p for k in ("/order", "/voucher", "/plan", "/subscription")):
        return "payment", "dashboard"
    if svc == "auth" or any(k in p for k in ("/profile", "/preferences", "/session")):
        return "profile", "dashboard"
    return "dashboard", "dashboard"


def _normalize_qgroup_preference(
    cmd_src: Dict[str, Any],
    resolved_args: Dict[str, Any],
    out: Dict[str, Any],
) -> Dict[str, Any]:
    params = dict(cmd_src.get("params") or {})
    group_id = str(
        params.get("groupId") or cmd_src.get("targetId") or resolved_args.get("targetId") or out.get("id") or ""
    ).strip()
    pref_action = str(
        params.get("action")
        or ("pin" if ("pinned" in cmd_src or "pinned" in resolved_args or str(resolved_args.get("action") or "").lower() == "pin") else "mute")
    ).strip().lower()
    if pref_action not in ("mute", "pin"):
        pref_action = "mute"
    state_key = "pinned" if pref_action == "pin" else "muted"
    state_val = bool(
        params["value"] if "value" in params
        else cmd_src[state_key] if state_key in cmd_src
        else resolved_args.get(state_key, True)
    )
    target_name = str(
        params.get("targetName") or cmd_src.get("targetName") or resolved_args.get("targetName") or group_id
    ).strip()
    default_spot = "qgroup-menu-pin-btn" if pref_action == "pin" else "qgroup-header-mute-btn"
    default_lbl = (
        f"{'Ghim' if state_val else 'Bỏ ghim'} hội thoại {target_name}"
        if pref_action == "pin"
        else f"{'Tắt' if state_val else 'Bật'} thông báo cho {target_name}"
    )
    norm_qgroup: Dict[str, Any] = {
        "commandId": "qgroup.setPreference",
        "command": "qgroup.setPreference",
        "params": {"action": pref_action, "groupId": group_id, "value": state_val, "targetName": target_name},
        "targetScreen": "qgroup",
        "spotlightTestId": cmd_src.get("spotlightTestId") or default_spot,
        "label": cmd_src.get("label") or default_lbl,
        "targetId": group_id,
        "targetName": target_name,
        state_key: state_val,
        "syncDomain": cmd_src.get("syncDomain") or "qgroup",
        "deltaPayload": cmd_src.get("deltaPayload") or {"id": group_id, "groupId": group_id, "targetName": target_name, state_key: state_val},
    }
    if cmd_src.get("visualSteps"):
        norm_qgroup["visualSteps"] = cmd_src["visualSteps"]
    return norm_qgroup


def _normalize_v3_command(
    tool_name: str,
    resolved_args: Dict[str, Any],
    out: Dict[str, Any],
    bridge_getter: Optional[Callable[[], Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Chuẩn hóa v3_command về Frontend Commands hợp nhất, giữ nguyên compatibility fields."""
    raw_cmd = out.get("v3_command") if isinstance(out.get("v3_command"), dict) else None
    raw_action = out.get("action") if isinstance(out.get("action"), dict) else None
    if raw_cmd is None and raw_action is None:
        if tool_name.startswith("api."):
            bridge = (bridge_getter or get_openapi_bridge)()
            spec = bridge.get_tool_spec(tool_name)
            if spec is not None and spec.method in ("POST", "PUT", "PATCH", "DELETE"):
                sync_domain, target_scr = _infer_openapi_sync_target(spec.service_name, spec.path)
                delta_payload = (
                    dict(out["data"])
                    if isinstance(out.get("data"), dict)
                    else {"id": str(out.get("id") or "")}
                )
                params_sync = {
                    "alreadyExecutedByBackend": True,
                    "deltaPayload": delta_payload,
                    "apiTool": tool_name,
                }
                return {
                    "commandId": tool_name,
                    "command": tool_name,
                    "params": params_sync,
                    "targetScreen": target_scr,
                    "syncDomain": sync_domain,
                    "deltaPayload": delta_payload,
                    "label": spec.summary or f"{spec.method} {spec.path}",
                }
        return None

    cmd_src = dict(raw_cmd or {})
    raw_name = str(cmd_src.get("commandId") or cmd_src.get("command") or tool_name).strip()
    params = dict(cmd_src.get("params") or {})

    if raw_name in ("qgroup.setMute", "qgroup.setPreference"):
        return _normalize_qgroup_preference(cmd_src, resolved_args, out)

    if raw_name == "ui.openView":
        act_type = str(params.get("actionType") or resolved_args.get("actionType") or "navigate").strip()
        if act_type in ("open_document_preview", "delete_document"):
            raw_name = "doc.manage"
            params = params or {
                "action": "delete" if act_type == "delete_document" else "preview",
                "documentId": resolved_args.get("documentId") or out.get("id") or "",
                "documentName": resolved_args.get("documentName") or "",
                "pageNumber": resolved_args.get("pageNumber"),
            }
        elif act_type in UI_INTERACT_VERBS:
            raw_name = "ui.interact"
            el_id = str(params.get("elementId") or params.get("targetName") or params.get("documentName") or resolved_args.get("targetName") or "").strip()
            if el_id and not params.get("elementId"):
                params["elementId"] = el_id
            if not params.get("actionType"):
                params["actionType"] = act_type

    mapped = cmd_map.get(raw_name)
    if not mapped:
        return raw_cmd
    cid, mapped_scr, mapped_sync = mapped
    default_scr = mapped_scr or str(resolved_args.get("targetScreen") or "dashboard")
    default_sync = mapped_sync or str(resolved_args.get("targetScreen") or "dashboard")
    if not params:
        act_payload = (raw_action or {}).get("data", {}).get("payload") if raw_action else None
        params = dict(act_payload) if isinstance(act_payload, dict) else dict(resolved_args)
    target_scr = str(cmd_src.get("targetScreen") or default_scr)
    if target_scr == "study_groups":
        target_scr = "qgroup"
    if cid == "ui.openView":
        act_t_norm = str(params.get("actionType") or resolved_args.get("actionType") or "").lower()
        if act_t_norm == "open_support_tab":
            target_scr = "support"
            params = {**params, "targetScreen": "support"}
    inferred_sync = cmd_src.get("syncDomain")
    if not inferred_sync:
        if cid == "account.manage" and str(params.get("action") or "") == "toggle_particles":
            inferred_sync = "theme"
        elif cid == "ui.openView":
            act_t = str(params.get("actionType") or resolved_args.get("actionType") or "").lower()
            inferred_sync = (
                "theme" if act_t == "toggle_particles"
                else "profile" if (target_scr == "profile.modal" or act_t == "open_profile")
                else "payment" if (target_scr in ("pricing", "pricing.modal") or act_t in ("open_pricing", "open_billing"))
                else "support" if (target_scr == "support" or act_t == "open_support_tab")
                else target_scr
            )
        else:
            inferred_sync = default_sync
    delta_payload = cmd_src.get("deltaPayload") if isinstance(cmd_src.get("deltaPayload"), dict) else dict(params)
    return {
        **cmd_src,
        "commandId": cid,
        "command": cid,
        "params": params,
        "targetScreen": target_scr,
        "syncDomain": inferred_sync,
        "deltaPayload": delta_payload,
    }
