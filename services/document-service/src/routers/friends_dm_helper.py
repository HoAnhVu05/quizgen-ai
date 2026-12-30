# -*- coding: utf-8 -*-
"""Helper to open or recreate a 1-1 Q-Group DM room for accepted friends."""

from __future__ import annotations

import time
from typing import Any, Dict

from fastapi import HTTPException, status

from ..storage_helpers import (
    QGROUP_LOCK,
    collect_group_target_emails,
    load_friend_requests,
    load_server_qgroups,
    save_server_qgroups,
    utc_iso_now,
    vn_hhmm_now,
)


def open_or_recreate_dm(
    caller_email: str,
    caller_name: str,
    target_email: str,
    target_name: str = "",
) -> Dict[str, Any]:
    """Ensure an active 1-1 DM room exists for two accepted friends.

    Raises HTTP 403 if no ``accepted`` friendship record exists between the pair.
    """
    me = str(caller_email or "").strip().lower()
    other = str(target_email or "").strip().lower()
    if not me or not other or "@" not in other:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Thiếu email người nhận hợp lệ.")
    if me == other:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Không thể tạo phòng chat với chính mình.")

    reqs = load_friend_requests()
    accepted_req = next(
        (
            r for r in reqs
            if str(r.get("status") or "").strip().lower() == "accepted"
            and {
                str(r.get("senderEmail") or "").strip().lower(),
                str(r.get("targetEmail") or "").strip().lower(),
            } == {me, other}
        ),
        None,
    )
    if not accepted_req:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Hai bạn chưa là bạn bè hoặc lời mời kết bạn chưa được chấp nhận.",
        )

    sender_e = str(accepted_req.get("senderEmail") or "").strip().lower()
    partner_name = (
        str(target_name or "").strip()
        or (str(accepted_req.get("targetName") or "") if sender_e == me else str(accepted_req.get("senderName") or ""))
        or other.split("@", 1)[0]
    )
    me_name = str(caller_name or "").strip() or me.split("@", 1)[0]
    partner_avatar = (
        accepted_req.get("targetAvatarUrl") if sender_e == me else accepted_req.get("senderAvatarUrl")
    ) or ""
    me_avatar = (
        accepted_req.get("senderAvatarUrl") if sender_e == me else accepted_req.get("targetAvatarUrl")
    ) or ""

    now_ms = int(time.time() * 1000)
    with QGROUP_LOCK:
        groups = load_server_qgroups()
        existing = next(
            (
                g for g in groups
                if g.get("isDirect")
                and {str(m).strip().lower() for m in g.get("members", [])} == {me, other}
            ),
            None,
        )
        if existing:
            if existing.get("isUnfriended"):
                existing["isUnfriended"] = False
                existing.pop("unfriendedAt", None)
                existing.pop("unfriendedBy", None)
                existing["updatedAt"] = now_ms
                save_server_qgroups(
                    groups,
                    event_type="qgroup.updated",
                    event_payload={"groupId": existing.get("id")},
                    target_emails=collect_group_target_emails(existing),
                    actor_email=me,
                )
            return {"status": "success", "group": existing}

        dm_id = f"dm-{now_ms}"
        new_dm = {
            "id": dm_id,
            "code": f"DM-{dm_id[-6:].upper()}",
            "name": f"{me_name} & {partner_name}",
            "department": "Bạn bè • Tin nhắn riêng",
            "description": f"Cuộc trò chuyện giữa {me_name} và {partner_name}",
            "ownerEmail": me,
            "ownerName": me_name,
            "ownerAvatarUrl": me_avatar,
            "joinPolicy": "open",
            "memberCount": 2,
            "members": [me, other],
            "pendingRequests": [],
            "isDirect": True,
            "directPartnerEmail": other,
            "directPartnerName": partner_name,
            "directPartnerAvatarUrl": partner_avatar,
            "updatedAt": now_ms,
            "messages": [{
                "id": f"msg-{now_ms}",
                "senderEmail": "system",
                "senderName": "Hệ Thống QuizGen AI",
                "isSystem": True,
                "timestamp": vn_hhmm_now(),
                "createdAt": utc_iso_now(),
                "text": f"💬 Đã mở lại cuộc trò chuyện riêng giữa {me_name} và {partner_name}.",
                "content": f"💬 Đã mở lại cuộc trò chuyện riêng giữa {me_name} và {partner_name}.",
            }],
        }
        groups.insert(0, new_dm)
        save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": dm_id},
            target_emails=[me, other],
            actor_email=me,
        )
        return {"status": "success", "group": new_dm}
