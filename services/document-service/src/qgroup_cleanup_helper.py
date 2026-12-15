"""Deterministic cleanup helpers for mixed Q-Group / DM 1-1 messages."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple


_CHANNEL_ONLY_SYSTEM_PATTERNS = (
    "vào kênh #",
    "tham gia kênh",
    "tham gia nhóm qua mã phòng",
    "gửi yêu cầu tham gia phòng",
    "phê duyệt yêu cầu",
    "đã phê duyệt cho",
    "đã từ chối yêu cầu",
    "nhượng quyền trưởng nhóm",
    "rời khỏi nhóm",
    "giải tán nhóm",
)

_FRIEND_ONLY_SYSTEM_PATTERNS = (
    "đã trở thành bạn bè!",
    "đã hủy kết nối bạn bè",
    "đã kết nối lại bạn bè",
)


def _norm_email(value: Any) -> str:
    return str(value or "").strip().lower()


def _norm_space(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip()).lower()


def clean_email_list(raw_items: Any, *extra_emails: Optional[str]) -> List[str]:
    seen: set[str] = set()
    out: List[str] = []
    for item in [*(raw_items or []), *extra_emails]:
        clean = _norm_email(item)
        if clean and clean != "system" and clean not in seen:
            seen.add(clean)
            out.append(clean)
    return out


def is_direct_room(group: Dict[str, Any]) -> bool:
    if not isinstance(group, dict):
        return False
    gid = _norm_email(group.get("id"))
    gcode = str(group.get("code") or "").strip().upper()
    if gid.startswith("qg-") or gid.startswith("sgrp-") or gcode.startswith("QGRP-") or group.get("isStudyChannel"):
        return False
    return bool(group.get("isDirect") or group.get("type") == "direct" or gid.startswith("dm-") or gid.startswith("sdm::"))


def resolve_dm_pair(group: Dict[str, Any]) -> List[str]:
    """Return the exact 2 participant emails for a DM room when reliably known."""
    owner = _norm_email(group.get("ownerEmail"))
    partner = _norm_email(group.get("directPartnerEmail"))
    explicit_pair = clean_email_list([], owner, partner)
    if len(explicit_pair) == 2:
        return explicit_pair
    mems = clean_email_list(group.get("members"))
    if len(mems) == 2:
        return mems
    return explicit_pair or mems[:2]


def resolve_room_members(group: Dict[str, Any]) -> set[str]:
    if is_direct_room(group):
        return set(resolve_dm_pair(group))
    return set(clean_email_list(group.get("members"), group.get("ownerEmail")))


def is_system_message(msg: Dict[str, Any]) -> bool:
    if not isinstance(msg, dict):
        return False
    if msg.get("isSystem") or msg.get("isJoinRequest"):
        return True
    sender = _norm_email(msg.get("senderEmail"))
    return sender in ("system", "hệ thống", "he thong")


def _msg_preview(msg: Dict[str, Any]) -> str:
    txt = str(msg.get("text") or msg.get("content") or "").strip()
    if not txt and isinstance(msg.get("attachment"), dict):
        txt = f"[file: {msg['attachment'].get('name') or 'attachment'}]"
    return txt[:90]


def _classify_single_room_leak(
    msg: Dict[str, Any],
    is_direct: bool,
    own_name: str,
    dm_pair: set[str],
    own_gid: str = "",
) -> Optional[str]:
    stamped_gid = str(msg.get("groupId") or msg.get("roomId") or "").strip()
    if stamped_gid and own_gid and stamped_gid != own_gid:
        own_l = own_gid.lower()
        stamped_l = stamped_gid.lower()
        if is_direct != stamped_l.startswith("dm-") or (
            stamped_l.startswith(("qg-", "sgrp-")) and own_l.startswith(("qg-", "sgrp-"))
        ):
            return f"mismatched_stamped_group_id:{stamped_gid}"

    txt = str(msg.get("text") or msg.get("content") or "").strip()
    low = txt.lower()
    sys_msg = is_system_message(msg)

    if is_direct:
        if msg.get("isJoinRequest") or msg.get("joinRequestId") or msg.get("joinUserEmail"):
            return "dm_leaked_join_request"
        if sys_msg:
            if any(p in low for p in _CHANNEL_ONLY_SYSTEM_PATTERNS):
                return "dm_leaked_channel_system_notice"
            if "đã loại " in low and "khỏi nhóm" in low:
                return "dm_leaked_channel_system_notice"
            if "đã được khởi tạo bởi" in low and ("mã phòng:" in low or "nhóm \"" in low):
                return "dm_leaked_channel_system_notice"
            return None
        sender = _norm_email(msg.get("senderEmail"))
        if len(dm_pair) == 2 and sender and sender not in dm_pair:
            return f"dm_third_party_sender:{sender}"
        return None

    if not sys_msg:
        return None
    if any(p in low for p in _FRIEND_ONLY_SYSTEM_PATTERNS):
        return "group_leaked_friend_notice"
    ch_match = re.search(r"(?:vào kênh|tham gia kênh)\s+#([^\n\r\.!]+)", txt, re.IGNORECASE)
    if ch_match and own_name:
        ref_name = _norm_space(ch_match.group(1))
        if ref_name and ref_name != "kênh" and ref_name != own_name:
            return f"group_leaked_other_channel_notice:{ref_name}"
    init_match = re.search(r'nhóm\s+"([^"]+)"\s+đã được khởi tạo bởi', txt, re.IGNORECASE)
    if init_match and own_name:
        ref_name = _norm_space(init_match.group(1))
        if ref_name and ref_name != own_name:
            return f"group_leaked_other_group_init:{ref_name}"
    return None


def scrub_group_messages_in_place(group: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Remove deterministically leaked messages inside one room and return audit entries."""
    if not isinstance(group, dict):
        return []
    msgs = group.get("messages")
    if not isinstance(msgs, list) or not msgs:
        return []

    direct = is_direct_room(group)
    dm_pair = set(resolve_dm_pair(group)) if direct else set()
    own_name = _norm_space(group.get("name"))
    gid = str(group.get("id") or "")
    gname = str(group.get("name") or group.get("directPartnerName") or gid)

    cleaned: List[Dict[str, Any]] = []
    removed: List[Dict[str, Any]] = []
    for m in msgs:
        if not isinstance(m, dict):
            continue
        reason = _classify_single_room_leak(m, direct, own_name, dm_pair, gid)
        if reason:
            removed.append({
                "groupId": gid,
                "groupName": gname,
                "isDirect": direct,
                "messageId": str(m.get("id") or ""),
                "senderEmail": _norm_email(m.get("senderEmail")),
                "reason": reason,
                "preview": _msg_preview(m),
            })
            continue
        cleaned.append(m)

    if len(cleaned) != len(msgs):
        group["messages"] = cleaned
    return removed


def _message_fingerprint(msg: Dict[str, Any]) -> Tuple[str, str]:
    sender = _norm_email(msg.get("senderEmail"))
    txt = _norm_space(msg.get("text") or msg.get("content"))
    att = msg.get("attachment")
    att_name = _norm_space(att.get("name")) if isinstance(att, dict) else ""
    return (sender, txt or att_name)


def scrub_cross_room_duplicates(groups: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Remove duplicated messages (same id + sender/content) from rooms where they clearly do not belong."""
    if not isinstance(groups, list) or len(groups) < 2:
        return []

    room_meta: List[Tuple[set[str], set[str], bool]] = []
    occurrences: Dict[Tuple[str, Tuple[str, str]], List[Tuple[int, Dict[str, Any]]]] = {}

    for idx, g in enumerate(groups):
        if not isinstance(g, dict):
            room_meta.append((set(), set(), False))
            continue
        members = resolve_room_members(g)
        direct = is_direct_room(g)
        msg_ids: set[str] = set()
        for m in g.get("messages") or []:
            if not isinstance(m, dict):
                continue
            mid = str(m.get("id") or "").strip()
            if not mid:
                continue
            msg_ids.add(mid)
            if is_system_message(m):
                continue
            fp = (mid, _message_fingerprint(m))
            occurrences.setdefault(fp, []).append((idx, m))
        room_meta.append((members, msg_ids, direct))

    drops_by_group: Dict[int, Dict[str, str]] = {}
    removed: List[Dict[str, Any]] = []

    for (mid, _fp), entries in occurrences.items():
        distinct_rooms = {idx for idx, _ in entries}
        if len(distinct_rooms) < 2:
            continue

        scored: List[Tuple[int, Dict[str, Any], bool, bool, int]] = []
        for idx, m in entries:
            members, msg_ids, _ = room_meta[idx]
            sender = _norm_email(m.get("senderEmail"))
            in_members = bool(sender and sender in members)
            reply_obj = m.get("replyTo")
            reply_id = str(reply_obj.get("id") or "").strip() if isinstance(reply_obj, dict) else ""
            reply_in_room = bool(reply_id and reply_id in msg_ids)
            read_by = {_norm_email(r) for r in (m.get("readBy") or []) if _norm_email(r) and _norm_email(r) != "system"}
            outside_readers = len(read_by - members) if (members and read_by) else 0
            scored.append((idx, m, in_members, reply_in_room, outside_readers))

        has_member_owner = any(in_m for _, _, in_m, _, _ in scored)
        has_reply_owner = any(rep and in_m for _, _, in_m, rep, _ in scored)
        has_clean_readby_owner = any(in_m and out_r == 0 for _, _, in_m, _, out_r in scored)

        for idx, m, in_m, rep, out_r in scored:
            reason = None
            if has_member_owner and not in_m:
                reason = "cross_room_dup_sender_not_member"
            elif has_reply_owner and not rep:
                reason = "cross_room_dup_reply_in_other_room"
            elif has_clean_readby_owner and out_r > 0:
                reason = "cross_room_dup_readby_outside_members"

            if reason:
                drops_by_group.setdefault(idx, {})[mid] = reason
                g = groups[idx]
                removed.append({
                    "groupId": str(g.get("id") or ""),
                    "groupName": str(g.get("name") or g.get("directPartnerName") or g.get("id") or ""),
                    "isDirect": is_direct_room(g),
                    "messageId": mid,
                    "senderEmail": _norm_email(m.get("senderEmail")),
                    "reason": reason,
                    "preview": _msg_preview(m),
                })

    for idx, drop_map in drops_by_group.items():
        g = groups[idx]
        msgs = g.get("messages")
        if isinstance(msgs, list):
            g["messages"] = [m for m in msgs if str((m or {}).get("id") or "").strip() not in drop_map]

    return removed


def cleanup_qgroups_collection(groups: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Run all deterministic Q-Group & DM message cleanups and return (groups, audit_entries)."""
    audit: List[Dict[str, Any]] = []
    if not isinstance(groups, list):
        return [], audit
    for g in groups:
        audit.extend(scrub_group_messages_in_place(g))
    audit.extend(scrub_cross_room_duplicates(groups))
    return groups, audit
