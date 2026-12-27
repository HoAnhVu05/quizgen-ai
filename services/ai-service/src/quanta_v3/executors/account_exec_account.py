# -*- coding: utf-8 -*-
"""account.manage executor implementation."""

from __future__ import annotations

import asyncio
import os
import re
from typing import Any, Dict, List

try:
    from ..dev_db_fallback import is_cross_db_fallback_allowed
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import is_cross_db_fallback_allowed

from .account_exec_helpers import (
    _PROFILE_FIELD_ALIASES,
    _build_v3_vh_action,
    _fallback_profile_sync,
    _is_account_http_get_patched,
    _is_valid_avatar_url,
    _resolve_avatar_url_from_context,
)
from .common import AUTH_DB, auth_service_url, build_internal_headers, norm_result, parse_bool_arg

import sys

def _ae():
    mod_name = f"{__package__}.account_exec"
    return sys.modules[mod_name]

async def exec_account_manage(args: Dict[str, Any], ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    action = str(args.get("action") or "get_profile").strip().lower()
    valid_actions = ("get_profile", "update_profile", "list_prefs", "set_prefs", "toggle_particles", "revoke_sessions", "open_change_password")
    if action not in valid_actions:
        return norm_result(False, error=f"UNSUPPORTED_ACCOUNT_ACTION:{action}")

    if action == "open_change_password":
        v3_cmd = {
            "command": "ui.openView",
            "actionType": "open_profile",
            "tab": "security",
            "alreadyExecutedByBackend": False,
            "visualSteps": [
                {"kind": "click", "testId": "sidebar-profile-btn"},
                {"kind": "wait_for", "selector": '[data-testid="profile-modal"]'},
                {"kind": "click", "testId": "profile-tab-security-btn"},
            ],
        }
        return norm_result(
            True,
            item_id="profile-security-change-password-btn",
            extra={
                "action": "open_change_password",
                "tab": "security",
                "alreadyExecutedByBackend": False,
                "v3_command": v3_cmd,
                "deltaPayload": {"action": "open_change_password", "tab": "security"},
            },
        )

    if not email and uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    headers = build_internal_headers(uid, email, role, ctx)

    if action == "get_profile":
        res = await _ae().http_json_with_status("GET", f"{auth_service_url()}/me", headers=headers, timeout=3.0)
        profile = res.get("data") if res.get("ok") and isinstance(res.get("data"), dict) else None
        if profile is None and (res.get("status_code", 0) == 0 or res.get("status_code", 0) >= 500):
            profile = await asyncio.to_thread(_fallback_profile_sync, uid, email)
        if not profile:
            return norm_result(False, error=res.get("error") or "PROFILE_NOT_FOUND")
        return norm_result(
            True,
            item_id=str(profile.get("id") or uid),
            items=[profile],
            extra={"profile": profile},
        )

    if action == "update_profile":
        nested_prof = args.get("profile") if isinstance(args.get("profile"), dict) else {}
        raw_updates = {**args, **nested_prof}
        body: Dict[str, Any] = {}
        for k, v in raw_updates.items():
            mapped_k = _PROFILE_FIELD_ALIASES.get(str(k))
            if mapped_k and v is not None:
                if mapped_k in ("primary_subjects", "research_interests") and isinstance(v, list):
                    body[mapped_k] = ", ".join(str(x).strip() for x in v if str(x).strip())
                else:
                    body[mapped_k] = str(v).strip() if isinstance(v, str) else v
        if "avatar_url" in body or (not body and (ctx.get("_chatAttachments") or ctx.get("chatAttachments"))):
            resolved_avt, avt_err = await _resolve_avatar_url_from_context(body.get("avatar_url", ""), ctx)
            if avt_err:
                return norm_result(
                    False,
                    error=avt_err,
                    extra={"hint": "URL ảnh đại diện chưa hợp lệ (hoặc thiếu tệp ảnh đính kèm để đổi avatar). Thầy/Cô vui lòng đính kèm ảnh hoặc cung cấp URL hợp lệ ạ."},
                )
            if resolved_avt or "avatar_url" in body:
                body["avatar_url"] = resolved_avt
        if not body:
            return norm_result(False, error="MISSING_PROFILE_FIELDS")
        if "phone_number" in body and body["phone_number"] != "":
            if not re.fullmatch(r"[+\d\s().-]{4,20}", str(body["phone_number"]).strip()):
                return norm_result(False, error="INVALID_PHONE_NUMBER", extra={"hint": "Số điện thoại không đúng định dạng (4–20 ký tự số/ký hiệu hợp lệ)."})
        if "bio" in body and len(str(body["bio"])) > 2000:
            return norm_result(False, error="BIO_TOO_LONG", extra={"hint": "Phần giới thiệu bản thân tối đa 2000 ký tự."})

        res = await _ae().http_json_with_status("PUT", f"{auth_service_url()}/profile", headers=headers, json_body=body, timeout=4.0)
        if not res.get("ok"):
            return norm_result(False, error=str(res.get("error") or "PROFILE_UPDATE_FAILED"))
        updated = res.get("data") if isinstance(res.get("data"), dict) else {}
        if "avatar_url" in body and body["avatar_url"]:
            saved_avt = str(updated.get("avatar_url") or updated.get("avatarUrl") or "").strip()
            if saved_avt != body["avatar_url"]:
                me_chk = await _ae().http_json_with_status("GET", f"{auth_service_url()}/me", headers=headers, timeout=3.0)
                if me_chk.get("ok") and isinstance(me_chk.get("data"), dict):
                    updated = me_chk["data"]
                    saved_avt = str(updated.get("avatar_url") or updated.get("avatarUrl") or "").strip()
            if saved_avt != body["avatar_url"] or not _is_valid_avatar_url(saved_avt):
                return norm_result(
                    False,
                    error="AVATAR_PERSISTENCE_FAILED",
                    extra={"hint": "Hệ thống chưa lưu được URL ảnh đại diện mới vào cơ sở dữ liệu. Thầy/Cô vui lòng thử tải ảnh lại ạ."},
                )
        if not updated:
            updated = body
        visual_steps: List[Dict[str, Any]] = [
            {"kind": "sync_spotlight", "testId": "sidebar-profile-btn", "label": "Đã lưu hồ sơ vào CSDL"}
        ]

        cur_scr = str(ctx.get("currentScreen") or "dashboard").strip() or "dashboard"
        params = {
            "action": "update_profile",
            **body,
            "alreadyExecutedByBackend": True,
            "deltaPayload": updated,
        }
        vh_act = _build_v3_vh_action(
            target_screen=cur_scr,
            command_id="account.manage",
            params=params,
            intent_summary="Cập nhật thông tin hồ sơ giảng viên",
            sync_domain="profile",
            delta_payload=updated,
            visual_steps=visual_steps,
        )
        return norm_result(
            True,
            item_id=str(updated.get("id") or uid),
            items=[updated],
            action=vh_act,
            extra={
                "profile": updated,
                "v3_command": vh_act["data"]["v3Command"],
            },
        )

    if action == "list_prefs":
        res = await _ae().http_json_with_status("GET", f"{auth_service_url()}/preferences", headers=headers, timeout=3.0)
        if res.get("ok") and isinstance(res.get("data"), dict):
            prefs = res["data"]
            return norm_result(True, item_id=uid, items=[prefs], extra={"preferences": prefs})
        return norm_result(False, error=str(res.get("error") or "PREFERENCES_UNAVAILABLE"))

    if action == "set_prefs":
        prefs_in = args.get("preferences") if isinstance(args.get("preferences"), dict) else {}
        if not prefs_in:
            prefs_in = {
                k: v
                for k, v in args.items()
                if k not in ("action", "targetScreen", "intentSummary") and v is not None
            }
        if not prefs_in:
            return norm_result(False, error="MISSING_PREFERENCES")
        synced = await _ae().sync_auth_preferences(ctx, prefs_in, timeout=3.0)
        if synced is None and not _ae().is_cross_db_fallback_allowed():
            return norm_result(False, item_id=uid, error="PREFERENCES_SYNC_FAILED")
        sync_domain = "theme" if set(prefs_in.keys()).issubset({"showParticles", "theme", "activeThemeId"}) else "profile"
        params = {"action": "set_prefs", "preferences": prefs_in, "alreadyExecutedByBackend": synced is not None}
        delta = synced if isinstance(synced, dict) else prefs_in
        vh_act = _build_v3_vh_action(
            target_screen=str(ctx.get("currentScreen") or "dashboard"),
            command_id="account.manage",
            params=params,
            intent_summary="Cập nhật tùy chọn tài khoản",
            sync_domain=sync_domain,
            delta_payload=delta,
        )
        return norm_result(
            True,
            item_id=uid,
            items=[delta],
            action=vh_act,
            extra={"preferences": delta, "syncedRemote": synced is not None, "v3_command": vh_act["data"]["v3Command"]},
        )

    if action == "toggle_particles":
        raw_enabled = args.get("enabled") if args.get("enabled") is not None else args.get("showParticles")
        if raw_enabled is None:
            return norm_result(
                False,
                error="MISSING_BOOL_PARAM",
                extra={"hint": "Thiếu tham số boolean `enabled` (true/false) để bật hoặc tắt hiệu ứng hạt nền."},
            )
        parsed_on = parse_bool_arg(raw_enabled, default=None)
        if parsed_on is None:
            return norm_result(False, error="INVALID_BOOL_PARAM")
        want_on = parsed_on
        synced = await _ae().sync_auth_preferences(ctx, {"showParticles": want_on}, timeout=2.5)
        if synced is None and not _ae().is_cross_db_fallback_allowed():
            return norm_result(False, item_id=uid, error="PREFERENCES_SYNC_FAILED")
        cur_scr = str(ctx.get("currentScreen") or "dashboard").strip()
        params = {"action": "toggle_particles", "enabled": want_on, "showParticles": want_on, "alreadyExecutedByBackend": synced is not None}
        delta = {"showParticles": want_on}
        visual_steps = [
            {
                "kind": "sync_spotlight",
                "testId": "topheader-particle-toggle-btn",
                "label": f"{'Bật' if want_on else 'Tắt'} hiệu ứng hạt nền",
            }
        ]
        cmd_obj = {
            "commandId": "account.manage",
            "command": "account.manage",
            "params": params,
            "targetScreen": cur_scr,
            "syncDomain": "theme",
            "deltaPayload": delta,
            "visualSteps": visual_steps,
        }
        vh_act = {
            "type": "virtual_hands",
            "data": {
                "targetScreen": cur_scr,
                "actionType": "toggle_particles",
                "targetName": "Hiệu ứng hạt nền",
                "intentSummary": f"{'Bật' if want_on else 'Tắt'} hiệu ứng hạt nền",
                "payload": {"enabled": want_on},
                "v3Command": cmd_obj,
            },
        }
        return norm_result(
            True,
            item_id=uid,
            action=vh_act,
            extra={"enabled": want_on, "syncedRemote": synced is not None, "v3_command": cmd_obj},
        )

    # action == "revoke_sessions"
    refresh_tok = str(args.get("refresh_token") or args.get("refreshToken") or ctx.get("refreshToken") or "").strip()
    body = {"refresh_token": refresh_tok} if refresh_tok else None
    res = await _ae().http_json_with_status("POST", f"{auth_service_url()}/revoke-other-sessions", headers=headers, json_body=body, timeout=4.0)
    if not res.get("ok"):
        return norm_result(False, error=str(res.get("error") or "REVOKE_SESSIONS_FAILED"))
    data = res.get("data") if isinstance(res.get("data"), dict) else {}
    revoked_count = int(data.get("revoked_count") or data.get("revokedCount") or 0)
    delta = {"sessionsRevoked": True, "revokedCount": revoked_count}
    visual_steps = [
        {"kind": "sync_spotlight", "testId": "sidebar-profile-btn", "label": "Đã thu hồi các phiên khác"},
    ]
    cur_scr = str(ctx.get("currentScreen") or "dashboard").strip() or "dashboard"
    vh_act = _build_v3_vh_action(
        target_screen=cur_scr,
        command_id="account.manage",
        params={
            "action": "revoke_sessions",
            "revokedCount": revoked_count,
            "alreadyExecutedByBackend": True,
            "deltaPayload": delta,
        },
        intent_summary="Thu hồi toàn bộ phiên đăng nhập trên các thiết bị khác",
        sync_domain="profile",
        delta_payload=delta,
        visual_steps=visual_steps,
    )
    return norm_result(
        True,
        item_id=uid,
        action=vh_act,
        extra={
            "revokedCount": revoked_count,
            "message": data.get("message") or "",
            "v3_command": vh_act["data"]["v3Command"],
        },
    )

