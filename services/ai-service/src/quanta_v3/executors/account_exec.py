# -*- coding: utf-8 -*-
"""
Quanta v3.1 — Account & Payment Executor (`executors/account_exec.py`):
- `account.manage`: `get_profile | update_profile | list_prefs | set_prefs | toggle_particles | revoke_sessions`
  gọi `auth-service` (`GET /me`, `PUT /profile`, `GET/PUT /preferences`, `POST /revoke-other-sessions`).
- `payment.manage`: `list_plans | my_subscription | validate_voucher | create_order | order_history`
  gọi `payment-service` (`/plans`, `/subscription/my`, `/vouchers/validate`, `/orders/create`, `/orders/history`).
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any, Dict, List

from urllib.parse import quote

try:
    from ..dev_db_fallback import (
        fallback_payment_orders,
        fallback_payment_plans,
        fallback_payment_subscription_and_limits,
        fallback_query_support_tickets,
        fallback_resolve_auth_user,
        is_cross_db_fallback_allowed,
    )
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import (
        fallback_payment_orders,
        fallback_payment_plans,
        fallback_payment_subscription_and_limits,
        fallback_query_support_tickets,
        fallback_resolve_auth_user,
        is_cross_db_fallback_allowed,
    )

from .common import (
    AUTH_DB,
    PAYMENT_DB,
    auth_service_url,
    build_internal_headers,
    db_query,
    get_token_quota_summary,
    has_backing_store,
    http_get_json,
    http_json_with_status,
    norm_result,
    parse_bool_arg,
    parse_bounded_int,
    payment_service_url,
    resolve_verified_user_profile,
    support_service_url,
    sync_auth_preferences,
)

_PROFILE_FIELD_ALIASES: Dict[str, str] = {
    "email": "email",
    "fullName": "full_name",
    "full_name": "full_name",
    "academicTitle": "academic_title",
    "academic_title": "academic_title",
    "staffId": "staff_id",
    "staff_id": "staff_id",
    "staffCode": "staff_id",
    "staff_code": "staff_id",
    "lecturerId": "staff_id",
    "lecturer_id": "staff_id",
    "lecturerCode": "staff_id",
    "lecturer_code": "staff_id",
    "teacherId": "staff_id",
    "teacher_id": "staff_id",
    "teacherCode": "staff_id",
    "teacher_code": "staff_id",
    "maGiangVien": "staff_id",
    "ma_giang_vien": "staff_id",
    "lecturerNumber": "staff_id",
    "lecturer_number": "staff_id",
    "staffNumber": "staff_id",
    "staff_number": "staff_id",
    "employeeId": "staff_id",
    "employee_id": "staff_id",
    "code": "staff_id",
    "academicPosition": "academic_position",
    "academic_position": "academic_position",
    "university": "university",
    "faculty": "faculty",
    "department": "department",
    "phoneNumber": "phone_number",
    "phone_number": "phone_number",
    "phone": "phone_number",
    "officeRoom": "office_room",
    "office_room": "office_room",
    "office": "office_room",
    "primarySubjects": "primary_subjects",
    "primary_subjects": "primary_subjects",
    "subjects": "primary_subjects",
    "researchInterests": "research_interests",
    "research_interests": "research_interests",
    "researchFocus": "research_interests",
    "bio": "bio",
    "avatarUrl": "avatar_url",
    "avatar_url": "avatar_url",
    "avatar": "avatar_url",
    "avatarImage": "avatar_url",
    "avatar_image": "avatar_url",
    "photoUrl": "avatar_url",
    "photo_url": "avatar_url",
    "imageUrl": "avatar_url",
    "image_url": "avatar_url",
}


_AVATAR_URL_VALID_RE = re.compile(r"^(?:https?://|/|data:image/[a-z0-9.+-]+;base64,)", re.IGNORECASE)
_IMAGE_PLACEHOLDER_RE = re.compile(r"^(?:!\[[^\]]*\]\()?\s*\$?IMAGE_(\d+)\$?\s*\)?$", re.IGNORECASE)


def _is_image_attachment(att: Any) -> bool:
    if not isinstance(att, dict):
        return False
    mime = str(att.get("mimeType") or att.get("fileType") or att.get("type") or "").strip().lower()
    name = str(att.get("name") or att.get("fileName") or "").strip().lower()
    data = str(att.get("data") or "").strip().lower()
    url = str(att.get("url") or att.get("fileUrl") or "").strip().lower()
    if mime.startswith("image/") or mime == "image" or data.startswith("data:image/"):
        return True
    if re.search(r"\.(?:png|jpe?g|webp|gif)$", name):
        return True
    if re.search(r"\.(?:png|jpe?g|webp|gif)(?:\?|$)", url):
        return True
    return False


def _is_valid_avatar_url(val: str) -> bool:
    s = (val or "").strip()
    if s == "":
        return True
    if "$IMAGE_" in s.upper() or _IMAGE_PLACEHOLDER_RE.match(s):
        return False
    return bool(_AVATAR_URL_VALID_RE.match(s))


async def _resolve_avatar_url_from_context(raw_val: Any, ctx: Dict[str, Any]) -> Tuple[str, Optional[str]]:
    """Giải mã `$IMAGE_n$` hoặc tên tệp ảnh đính kèm sang URL thật (`/api/v1/ai/chat/uploads/...`)."""
    s = str(raw_val or "").strip()
    raw_atts = ctx.get("_chatAttachments") or ctx.get("chatAttachments") or []
    img_atts = [a for a in raw_atts if _is_image_attachment(a)] if isinstance(raw_atts, list) else []

    ph_m = _IMAGE_PLACEHOLDER_RE.match(s)
    idx_pick: Optional[int] = int(ph_m.group(1)) if ph_m else None
    if idx_pick is None and "$IMAGE_" in s.upper():
        idx_m = re.search(r"IMAGE_(\d+)", s, re.IGNORECASE)
        idx_pick = int(idx_m.group(1)) if idx_m else 0

    chosen_att: Optional[Dict[str, Any]] = None
    if idx_pick is not None:
        if 0 <= idx_pick < len(img_atts):
            chosen_att = img_atts[idx_pick]
        elif img_atts:
            chosen_att = img_atts[0]
        else:
            return "", "INVALID_AVATAR_URL"
    elif not s and img_atts:
        chosen_att = img_atts[0]
    elif s and not _is_valid_avatar_url(s):
        # Cho phép khớp theo tên file / id của ảnh đính kèm trong context
        for cand in img_atts:
            cname = str(cand.get("name") or cand.get("fileName") or "").strip()
            cid = str(cand.get("id") or "").strip()
            if s in (cname, cid):
                chosen_att = cand
                break
        if chosen_att is None:
            return "", "INVALID_AVATAR_URL"

    if chosen_att is not None:
        resolved = str(chosen_att.get("url") or chosen_att.get("fileUrl") or "").strip()
        if not resolved and isinstance(chosen_att.get("data"), str) and chosen_att["data"].startswith("data:image/"):
            try:
                try:
                    from ...copilot_media import persist_chat_attachments
                except (ImportError, ValueError):
                    from src.copilot_media import persist_chat_attachments
                persisted = await asyncio.to_thread(persist_chat_attachments, [chosen_att])
                if persisted and isinstance(persisted[0], dict):
                    resolved = str(persisted[0].get("url") or persisted[0].get("data") or "").strip()
            except Exception:
                resolved = str(chosen_att.get("data") or "").strip()
        if not resolved or not _is_valid_avatar_url(resolved):
            return "", "INVALID_AVATAR_URL"
        return resolved, None

    if not _is_valid_avatar_url(s):
        return "", "INVALID_AVATAR_URL"
    if s and not s.startswith("/api/v1/") and not s.startswith("data:image/"):
        from .media_grounding import is_trusted_media_url
        if not is_trusted_media_url(s, ctx, ""):
            return "", "INVALID_AVATAR_URL"
    return s, None


def _fallback_profile_sync(uid: str, email: str) -> Dict[str, Any] | None:
    if not is_cross_db_fallback_allowed():
        return None
    cands = [x for x in (email, uid) if x and x != "guest-copilot"]
    if not cands:
        return None
    return fallback_resolve_auth_user(cands, db_query_fn=db_query, has_store_fn=has_backing_store)


def _fallback_plans_sync() -> List[Dict[str, Any]]:
    return fallback_payment_plans(db_query_fn=db_query, has_store_fn=has_backing_store)


def _fallback_orders_sync(uid: str, email: str, status_filter: str) -> List[Dict[str, Any]]:
    return fallback_payment_orders(uid, email, status_filter, db_query_fn=db_query, has_store_fn=has_backing_store)


def _fallback_subscription_sync(uid: str, email: str) -> Dict[str, Any]:
    if not is_cross_db_fallback_allowed():
        return {}
    prof = _fallback_profile_sync(uid, email) or {}
    eff_uid = str(prof.get("id") or uid)
    keys = [k for k in (eff_uid, uid, email) if k and k != "guest-copilot"]
    fb = fallback_payment_subscription_and_limits(
        keys,
        base_plan_code=str(prof.get("plan_tier") or "FREE"),
        db_query_fn=db_query,
        has_store_fn=has_backing_store,
    )
    sub = fb.get("subscription") or {}
    q = fb.get("quota") or {}
    return {
        "plan_code": sub.get("plan_code") or q.get("plan_code") or prof.get("plan_tier") or "FREE",
        "status": sub.get("status") or "active",
        "expires_at": sub.get("expires_at") or prof.get("plan_expires_at"),
        "quota": q,
    }


def _build_v3_vh_action(
    *,
    target_screen: str,
    command_id: str,
    params: Dict[str, Any],
    intent_summary: str,
    sync_domain: str,
    delta_payload: Dict[str, Any],
    visual_steps: List[Dict[str, Any]] | None = None,
    action_type: str = "v3_command",
) -> Dict[str, Any]:
    cmd_obj: Dict[str, Any] = {
        "commandId": command_id,
        "command": command_id,
        "params": params,
        "targetScreen": target_screen,
        "syncDomain": sync_domain,
        "deltaPayload": delta_payload,
    }
    if visual_steps:
        cmd_obj["visualSteps"] = visual_steps
    return {
        "type": "virtual_hands",
        "data": {
            "targetScreen": target_screen,
            "actionType": action_type,
            "targetName": intent_summary,
            "intentSummary": intent_summary,
            "commandId": command_id,
            "params": params,
            "payload": params if action_type != "v3_command" else {"commandId": command_id, "params": params, "syncDomain": sync_domain, "deltaPayload": delta_payload},
            "v3Command": cmd_obj,
        },
    }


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
        res = await http_json_with_status("GET", f"{auth_service_url()}/me", headers=headers, timeout=3.0)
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

        res = await http_json_with_status("PUT", f"{auth_service_url()}/profile", headers=headers, json_body=body, timeout=4.0)
        if not res.get("ok"):
            return norm_result(False, error=str(res.get("error") or "PROFILE_UPDATE_FAILED"))
        updated = res.get("data") if isinstance(res.get("data"), dict) else {}
        if "avatar_url" in body and body["avatar_url"]:
            saved_avt = str(updated.get("avatar_url") or updated.get("avatarUrl") or "").strip()
            if saved_avt != body["avatar_url"]:
                me_chk = await http_json_with_status("GET", f"{auth_service_url()}/me", headers=headers, timeout=3.0)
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
        res = await http_json_with_status("GET", f"{auth_service_url()}/preferences", headers=headers, timeout=3.0)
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
        synced = await sync_auth_preferences(ctx, prefs_in, timeout=3.0)
        if synced is None and not is_cross_db_fallback_allowed():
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
        synced = await sync_auth_preferences(ctx, {"showParticles": want_on}, timeout=2.5)
        if synced is None and not is_cross_db_fallback_allowed():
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
    res = await http_json_with_status("POST", f"{auth_service_url()}/revoke-other-sessions", headers=headers, json_body=body, timeout=4.0)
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


_orig_account_http_get = http_get_json


def _is_account_http_get_patched() -> bool:
    return http_get_json is not _orig_account_http_get


async def exec_payment_manage(args: Dict[str, Any], ctx: Dict[str, Any], _user_message: str) -> Dict[str, Any]:
    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    action = str(args.get("action") or "list_plans").strip().lower()
    valid_actions = ("list_plans", "my_subscription", "validate_voucher", "create_order", "order_history", "auto_detect")
    if action not in valid_actions:
        return norm_result(False, error=f"UNSUPPORTED_PAYMENT_ACTION:{action}")

    headers = build_internal_headers(uid, email, role, ctx)

    if action == "list_plans":
        plan_err = ""
        if _is_account_http_get_patched():
            remote = await http_get_json(f"{payment_service_url()}/plans", headers=headers, timeout=3.0)
        else:
            r_pl = await http_json_with_status("GET", f"{payment_service_url()}/plans", headers=headers, timeout=3.0)
            remote = r_pl.get("data") if r_pl.get("ok") else None
            if not r_pl.get("ok"):
                plan_err = str(r_pl.get("error") or "SERVICE_UNAVAILABLE")
        plans = remote.get("plans") if isinstance(remote, dict) and isinstance(remote.get("plans"), list) else None
        if plans is None:
            if is_cross_db_fallback_allowed():
                plans = await asyncio.to_thread(_fallback_plans_sync)
            else:
                return norm_result(False, error=plan_err or "SERVICE_UNAVAILABLE")
        want_code = str(args.get("plan_code") or args.get("planCode") or "").strip().upper()
        if want_code and isinstance(plans, list):
            exact_p = [
                p for p in plans
                if isinstance(p, dict) and (str(p.get("code") or "").upper() == want_code or str(p.get("id") or "").upper() == want_code)
            ]
            plans = exact_p or [
                p for p in plans
                if isinstance(p, dict) and (want_code in str(p.get("code") or "").upper() or want_code in str(p.get("id") or "").upper())
            ]
        first_id = str(plans[0].get("id") or "") if plans and isinstance(plans[0], dict) else ""
        return norm_result(True, item_id=first_id, items=plans, extra={"plans": plans, "count": len(plans)})

    if not email and uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    prof = await asyncio.to_thread(resolve_verified_user_profile, uid, email, ctx)
    eff_uid = str(prof.get("user_id") or uid or email).strip()
    eff_email = str(prof.get("email") or email).strip().lower()
    headers = build_internal_headers(eff_uid, eff_email, role, ctx)

    if action == "my_subscription":
        sub_err = ""
        if _is_account_http_get_patched():
            remote, token_q = await asyncio.gather(
                http_get_json(
                    f"{payment_service_url()}/subscription/my",
                    headers=headers,
                    params={"user_id": eff_uid, "email": eff_email},
                    timeout=3.0,
                ),
                asyncio.to_thread(get_token_quota_summary, eff_uid, eff_email),
            )
        else:
            r_sub, token_q = await asyncio.gather(
                http_json_with_status(
                    "GET",
                    f"{payment_service_url()}/subscription/my",
                    headers=headers,
                    params={"user_id": eff_uid, "email": eff_email},
                    timeout=3.0,
                ),
                asyncio.to_thread(get_token_quota_summary, eff_uid, eff_email),
            )
            remote = r_sub.get("data") if r_sub.get("ok") else None
            if not r_sub.get("ok"):
                sub_err = str(r_sub.get("error") or "SUBSCRIPTION_UNAVAILABLE")
        sub = remote if isinstance(remote, dict) else (
            await asyncio.to_thread(_fallback_subscription_sync, eff_uid, eff_email)
            if is_cross_db_fallback_allowed()
            else {}
        )
        if not sub:
            return norm_result(False, error=sub_err or "SUBSCRIPTION_UNAVAILABLE")
        if token_q and isinstance(sub, dict):
            sub = {**sub, "tokenQuota": token_q}
        extra_out: Dict[str, Any] = {"subscription": sub}
        if token_q:
            extra_out["tokenQuota"] = token_q
        return norm_result(True, item_id=eff_uid, items=[sub], extra=extra_out)

    if action == "order_history":
        status_f = str(args.get("status") or "").strip()
        params: Dict[str, Any] = {"user_id": eff_uid, "email": eff_email}
        if status_f:
            params["status"] = status_f
        ord_err = ""
        if _is_account_http_get_patched():
            remote = await http_get_json(f"{payment_service_url()}/orders/history", headers=headers, params=params, timeout=3.0)
        else:
            r_ord = await http_json_with_status("GET", f"{payment_service_url()}/orders/history", headers=headers, params=params, timeout=3.0)
            remote = r_ord.get("data") if r_ord.get("ok") else None
            if not r_ord.get("ok"):
                ord_err = str(r_ord.get("error") or "SERVICE_UNAVAILABLE")
        if isinstance(remote, dict) and isinstance(remote.get("orders"), list):
            orders = remote["orders"]
        elif isinstance(remote, list):
            orders = remote
        elif is_cross_db_fallback_allowed():
            orders = await asyncio.to_thread(_fallback_orders_sync, eff_uid, eff_email, status_f)
        else:
            return norm_result(False, error=ord_err or "SERVICE_UNAVAILABLE")
        first_id = str(orders[0].get("id") or "") if orders and isinstance(orders[0], dict) else ""
        return norm_result(True, item_id=first_id, items=orders, extra={"orders": orders, "count": len(orders)})

    if action == "auto_detect":
        oid = str(args.get("order_id") or args.get("orderId") or args.get("id") or "").strip()
        if not oid:
            return norm_result(False, error="MISSING_ORDER_ID")
        res = await http_json_with_status("POST", f"{payment_service_url()}/orders/{quote(oid, safe='')}/auto-detect", headers=headers, timeout=5.0)
        if not res.get("ok"):
            detail = (res.get("data") or {}).get("detail") if isinstance(res.get("data"), dict) else ""
            return norm_result(False, item_id=oid, error=str(res.get("error") or "PAYMENT_AUTO_DETECT_PENDING"), extra={"hint": str(detail or "")})
        d = res.get("data") if isinstance(res.get("data"), dict) else {}
        return norm_result(True, item_id=oid, items=[d] if d else [], extra={"order": d, **d})

    if action == "validate_voucher":
        code = str(args.get("code") or args.get("voucher_code") or args.get("voucherCode") or "").strip().upper()
        if not code:
            return norm_result(False, error="MISSING_VOUCHER_CODE")
        plan_id = str(args.get("plan_id") or args.get("planId") or "").strip() or None
        plan_code_v = str(args.get("plan_code") or args.get("planCode") or "").strip().upper()
        if not plan_id and plan_code_v:
            remote_plans = await http_get_json(f"{payment_service_url()}/plans", headers=headers, timeout=3.0)
            plans_v = (
                remote_plans.get("plans")
                if isinstance(remote_plans, dict) and isinstance(remote_plans.get("plans"), list)
                else await asyncio.to_thread(_fallback_plans_sync)
            )
            for p in plans_v:
                if isinstance(p, dict) and (str(p.get("code") or "").upper() == plan_code_v or str(p.get("id") or "").upper() == plan_code_v):
                    plan_id = str(p.get("id") or "").strip() or None
                    break
        body: Dict[str, Any] = {"code": code}
        if plan_id:
            body["plan_id"] = plan_id
        res = await http_json_with_status("POST", f"{payment_service_url()}/vouchers/validate", headers=headers, json_body=body, timeout=4.0)
        if not res.get("ok"):
            return norm_result(False, item_id=code, error=str(res.get("error") or "INVALID_VOUCHER"))
        vdata = res.get("data") if isinstance(res.get("data"), dict) else {}
        if vdata.get("valid") is False:
            return norm_result(
                False,
                item_id=code,
                error=str(vdata.get("error") or vdata.get("message") or "INVALID_VOUCHER"),
                extra={"voucher": vdata},
            )
        visual_steps = [
            {"kind": "sync_spotlight", "testId": "sidebar-billing-btn", "label": f"Đã kiểm tra voucher {code}"},
        ]
        cur_scr = str(ctx.get("currentScreen") or "dashboard").strip() or "dashboard"
        vh_act = _build_v3_vh_action(
            target_screen=cur_scr,
            command_id="payment.manage",
            params={
                "action": "validate_voucher",
                "code": code,
                "planId": plan_id or "",
                "alreadyExecutedByBackend": True,
                "deltaPayload": vdata,
            },
            intent_summary=f"Kiểm tra mã giảm giá {code}",
            sync_domain="payment",
            delta_payload=vdata,
            visual_steps=visual_steps,
        )
        return norm_result(
            True,
            item_id=code,
            action=vh_act,
            extra={"voucher": vdata, "v3_command": vh_act["data"]["v3Command"]},
        )

    # action == "create_order"
    plan_id = str(args.get("plan_id") or args.get("planId") or "").strip()
    plan_code = str(args.get("plan_code") or args.get("planCode") or "").strip().upper()
    remote_plans = await http_get_json(f"{payment_service_url()}/plans", headers=headers, timeout=3.0)
    plans_list = (
        remote_plans.get("plans")
        if isinstance(remote_plans, dict) and isinstance(remote_plans.get("plans"), list)
        else await asyncio.to_thread(_fallback_plans_sync)
    )
    matched_plan: Dict[str, Any] | None = None
    for p in plans_list:
        if not isinstance(p, dict):
            continue
        p_id = str(p.get("id") or "")
        p_code = str(p.get("code") or "").upper()
        if (plan_id and p_id == plan_id) or (plan_code and (p_code == plan_code or p_id.upper() == plan_code)):
            matched_plan = p
            plan_id = p_id or plan_id
            plan_code = p_code or plan_code
            break
    if not plan_id:
        return norm_result(False, error="MISSING_PLAN_ID")
    if (
        plan_code == "FREE"
        or plan_id.lower() == "plan_free"
        or (matched_plan is not None and int(matched_plan.get("price_vnd") or 0) <= 0)
    ):
        return norm_result(
            False,
            item_id=plan_id,
            error="FREE_PLAN_NO_ORDER_REQUIRED",
            extra={"hint": "Gói Trải Nghiệm (FREE) là gói mặc định miễn phí, không cần tạo đơn hàng thanh toán."},
        )

    user_name = str(args.get("user_name") or ctx.get("userName") or eff_email or "Giảng viên").strip()
    payment_method = str(args.get("payment_method") or args.get("paymentMethod") or "VIETQR").strip().upper()
    voucher_code = str(args.get("voucher_code") or args.get("voucherCode") or args.get("code") or "").strip().upper() or None

    order_req: Dict[str, Any] = {
        "plan_id": plan_id,
        "user_id": eff_uid,
        "user_email": eff_email,
        "user_name": user_name,
        "payment_method": payment_method,
    }
    if voucher_code:
        order_req["voucher_code"] = voucher_code

    pay_timeout = float(os.getenv("QUANTA_PAYMENT_CREATE_TIMEOUT_SEC", "20.0") or 20.0)
    res = await http_json_with_status("POST", f"{payment_service_url()}/orders/create", headers=headers, json_body=order_req, timeout=max(pay_timeout, 15.0))
    if not res.get("ok"):
        return norm_result(False, error=str(res.get("error") or "CREATE_ORDER_FAILED"))
    odata = res.get("data") if isinstance(res.get("data"), dict) else {}
    order_id = str(odata.get("order_id") or odata.get("id") or "")
    if not order_id:
        return norm_result(False, error="CREATE_ORDER_FAILED")
    qr_url = str(odata.get("qr_url") or "")
    raw_amt = odata.get("amount_vnd") if odata.get("amount_vnd") is not None else odata.get("final_amount")
    try:
        amt_int = int(raw_amt) if raw_amt is not None else -1
    except (TypeError, ValueError):
        amt_int = -1
    instant_activated = (
        str(odata.get("status") or "").upper() == "COMPLETED"
        or odata.get("instant_activated") is True
        or (amt_int == 0 and not qr_url)
    )
    odata_out = {**odata, "instantActivated": instant_activated}
    visual_steps = [
        {
            "kind": "sync_spotlight",
            "testId": "sidebar-billing-btn",
            "label": (
                f"Đã kích hoạt ngay gói {plan_code or plan_id}"
                if instant_activated
                else f"Đã khởi tạo đơn hàng gói {plan_code or plan_id}"
            ),
        },
    ]
    cur_scr = str(ctx.get("currentScreen") or "dashboard").strip() or "dashboard"
    vh_act = _build_v3_vh_action(
        target_screen=cur_scr,
        command_id="payment.manage",
        params={
            "action": "create_order",
            "planId": plan_id,
            "orderId": order_id,
            "voucherCode": voucher_code or "",
            "instantActivated": instant_activated,
            "alreadyExecutedByBackend": True,
            "deltaPayload": odata_out,
        },
        intent_summary=(
            f"Kích hoạt ngay gói {plan_code or plan_id} (0đ)"
            if instant_activated
            else f"Khởi tạo đơn hàng thanh toán gói {plan_code or plan_id}"
        ),
        sync_domain="payment",
        delta_payload=odata_out,
        visual_steps=visual_steps,
    )
    return norm_result(
        True,
        item_id=order_id,
        url=qr_url,
        action=vh_act,
        extra={"order": odata_out, "instantActivated": instant_activated, "v3_command": vh_act["data"]["v3Command"]},
    )


async def exec_billing_read(args: Dict[str, Any], ctx: Dict[str, Any], user_message: str) -> Dict[str, Any]:
    """Đọc hợp nhất tài khoản, gói cước, quota, đơn hàng & phiếu hỗ trợ (`billing.read`)."""
    raw_act = str(args.get("action") or args.get("mode") or "my_subscription").strip().lower()
    act_alias = {
        "plans": "list_plans",
        "subscription": "my_subscription",
        "orders": "order_history",
        "order": "order_status",
        "tickets": "list_tickets",
        "unread": "support_unread",
        "unread_count": "support_unread",
        "faq_categories": "faq",
        "faq_articles": "faq",
        "faq_detail": "faq",
        "profile": "get_profile",
        "prefs": "list_prefs",
        "preferences": "list_prefs",
    }
    action = act_alias.get(raw_act, raw_act)
    if action in ("get_profile", "list_prefs"):
        return await exec_account_manage({**args, "action": action}, ctx, user_message)
    if action in ("list_plans", "my_subscription", "order_history"):
        return await exec_payment_manage({**args, "action": action}, ctx, user_message)
    if action == "quota":
        res = await exec_payment_manage({**args, "action": "my_subscription"}, ctx, user_message)
        if res.get("ok"):
            res["quota"] = res.get("subscription")
        return res

    uid = str(ctx.get("userId") or ctx.get("user_id") or "").strip()
    email = str(ctx.get("userEmail") or ctx.get("user_email") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "lecturer").strip().lower()
    headers = build_internal_headers(uid, email, role, ctx)

    if action == "faq":
        art_slug = str(args.get("article_slug") or args.get("articleSlug") or args.get("slug") or "").strip()
        cat_id = str(args.get("category_id") or args.get("categoryId") or "").strip()
        faq_q = str(args.get("query") or args.get("keyword") or args.get("search") or "").strip()
        if art_slug:
            res = await http_json_with_status("GET", f"{support_service_url()}/faq/articles/{quote(art_slug, safe='')}", headers=headers, timeout=3.0)
            if not res.get("ok") or not isinstance(res.get("data"), dict):
                return norm_result(False, item_id=art_slug, error=str(res.get("error") or f"FAQ_ARTICLE_NOT_FOUND:{art_slug}"))
            art = res["data"]
            return norm_result(True, item_id=str(art.get("id") or art_slug), items=[art], extra={"article": art})
        if cat_id or faq_q or raw_act == "faq_articles":
            f_params = {k: v for k, v in (("category_id", cat_id), ("search", faq_q)) if v}
            res = await http_json_with_status("GET", f"{support_service_url()}/faq/articles", headers=headers, params=f_params, timeout=3.0)
            if not res.get("ok"):
                return norm_result(False, error=str(res.get("error") or "FAQ_UNAVAILABLE"))
            arts = res.get("data") if isinstance(res.get("data"), list) else []
            first_id = str(arts[0].get("id") or "") if arts and isinstance(arts[0], dict) else ""
            return norm_result(True, item_id=first_id, items=arts, extra={"articles": arts, "count": len(arts)})
        cats_res, arts_res = await asyncio.gather(
            http_json_with_status("GET", f"{support_service_url()}/faq/categories", headers=headers, timeout=3.0),
            http_json_with_status("GET", f"{support_service_url()}/faq/articles", headers=headers, timeout=3.0),
        )
        if not cats_res.get("ok") and not arts_res.get("ok"):
            return norm_result(False, error=str(cats_res.get("error") or arts_res.get("error") or "FAQ_UNAVAILABLE"))
        cats = cats_res.get("data") if isinstance(cats_res.get("data"), list) else []
        arts = arts_res.get("data") if isinstance(arts_res.get("data"), list) else []
        items_out = cats if raw_act == "faq_categories" else (arts or cats)
        first_id = str(items_out[0].get("id") or "") if items_out and isinstance(items_out[0], dict) else ""
        return norm_result(True, item_id=first_id, items=items_out, extra={"categories": cats, "articles": arts, "count": len(items_out)})

    if not email and uid in ("", "guest-copilot"):
        return norm_result(False, error="UNAUTHENTICATED")

    if action == "order_status":
        oid = str(args.get("order_id") or args.get("orderId") or args.get("id") or "").strip()
        if not oid:
            return norm_result(False, error="MISSING_ORDER_ID")
        res = await http_json_with_status("GET", f"{payment_service_url()}/orders/{quote(oid, safe='')}/status", headers=headers, timeout=3.5)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return norm_result(False, item_id=oid, error=str(res.get("error") or f"ORDER_NOT_FOUND:{oid}"))
        odata = res["data"]
        return norm_result(True, item_id=str(odata.get("order_id") or oid), items=[odata], extra={"order": odata})

    if action == "support_unread":
        res = await http_json_with_status("GET", f"{support_service_url()}/unread-count", headers=headers, timeout=3.0)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return norm_result(False, error=str(res.get("error") or "SUPPORT_UNREAD_UNAVAILABLE"))
        cnt = int(res["data"].get("unread_count") or 0)
        return norm_result(True, extra={"unread_count": cnt, "unreadCount": cnt})

    if action == "list_tickets":
        limit, lim_ok = parse_bounded_int(args.get("limit"), 10, min_val=1, max_val=20)
        if not lim_ok or limit is None:
            return norm_result(False, error="INVALID_LIMIT", extra={"hint": "Tham số limit phải là số nguyên từ 1 đến 20."})
        status_filter = str(args.get("status") or "").strip().upper()
        t_params: Dict[str, Any] = {"limit": limit}
        if status_filter:
            t_params["status"] = status_filter
        res = await http_json_with_status("GET", f"{support_service_url()}/tickets", headers=headers, params=t_params, timeout=3.0)
        if res.get("ok"):
            data = res.get("data")
            tickets = data[:limit] if isinstance(data, list) else (data.get("tickets", [])[:limit] if isinstance(data, dict) else [])
            first_id = str(tickets[0].get("id") or "") if tickets and isinstance(tickets[0], dict) else ""
            return norm_result(True, item_id=first_id, items=tickets, extra={"count": len(tickets), "tickets": tickets})
        if (res.get("status_code", 0) == 0 or res.get("status_code", 0) >= 500) and is_cross_db_fallback_allowed():
            tickets = await asyncio.to_thread(fallback_query_support_tickets, uid, email, limit, db_query_fn=db_query, has_store_fn=has_backing_store)
            if status_filter:
                tickets = [t for t in tickets if isinstance(t, dict) and str(t.get("status") or "").upper() == status_filter]
            first_id = str(tickets[0].get("id") or "") if tickets and isinstance(tickets[0], dict) else ""
            return norm_result(True, item_id=first_id, items=tickets, extra={"count": len(tickets), "tickets": tickets})
        return norm_result(False, error=str(res.get("error") or "TICKETS_UNAVAILABLE"))

    if action == "ticket_detail":
        tid = str(args.get("ticketId") or args.get("ticket_id") or args.get("id") or args.get("ticketCode") or "").strip()
        if not tid:
            return norm_result(False, error="MISSING_TICKET_ID")
        res = await http_json_with_status("GET", f"{support_service_url()}/tickets/{quote(tid, safe='')}", headers=headers, timeout=3.0)
        if not res.get("ok") or not isinstance(res.get("data"), dict):
            return norm_result(False, item_id=tid, error=str(res.get("error") or f"TICKET_NOT_FOUND:{tid}"))
        tdata = res["data"]
        return norm_result(True, item_id=str(tdata.get("id") or tid), items=[tdata], extra={"ticket": tdata})

    return norm_result(False, error=f"UNSUPPORTED_BILLING_READ_ACTION:{raw_act}")


__all__ = ["exec_account_manage", "exec_billing_read", "exec_payment_manage"]
