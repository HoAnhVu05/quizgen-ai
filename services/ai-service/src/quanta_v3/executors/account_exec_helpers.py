# -*- coding: utf-8 -*-
"""Helpers & fallbacks for Account/Payment Quanta executor."""

from __future__ import annotations

import asyncio
import re
from typing import Any, Dict, List, Optional, Tuple

try:
    from ..dev_db_fallback import (
        fallback_payment_orders,
        fallback_payment_plans,
        fallback_payment_subscription_and_limits,
        fallback_resolve_auth_user,
        is_cross_db_fallback_allowed,
    )
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import (
        fallback_payment_orders,
        fallback_payment_plans,
        fallback_payment_subscription_and_limits,
        fallback_resolve_auth_user,
        is_cross_db_fallback_allowed,
    )

from .common import AUTH_DB, PAYMENT_DB, auth_service_url, build_internal_headers, db_query, has_backing_store, http_get_json

import sys

def _ae():
    mod_name = f"{__package__}.account_exec"
    return sys.modules[mod_name]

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


def _is_account_http_get_patched() -> bool:
    return _ae().http_get_json is not _ae()._orig_account_http_get

