# -*- coding: utf-8 -*-
"""
Quanta v3.0 — Q-Group & Forum Helpers (`executors/social_helpers.py`).
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Dict, List, Optional, Tuple

try:
    from ..dev_db_fallback import fallback_list_auth_users, is_cross_db_fallback_allowed
except (ImportError, ValueError):
    from src.quanta_v3.dev_db_fallback import fallback_list_auth_users, is_cross_db_fallback_allowed

from .common import (
    AUTH_DB,
    auth_service_url,
    build_internal_headers,
    db_query,
    document_service_url,
    escape_like,
    has_backing_store,
    http_get_json,
    http_json_with_status,
    read_social_store_sync,
    strip_accents,
    tokenize,
)


_orig_social_http_get = http_get_json


async def fetch_social_list_with_status(
    remote_path: str, local_path: str, ctx: Dict[str, Any]
) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    uid = str(ctx.get("userId") or "").strip()
    email = str(ctx.get("userEmail") or "").strip().lower()
    role = str(ctx.get("userRole") or ctx.get("role") or "").strip().lower()
    headers = build_internal_headers(uid, email, role, ctx)
    if http_get_json is not _orig_social_http_get:
        remote = await http_get_json(f"{document_service_url()}{remote_path}", headers=headers, timeout=2.0)
        if isinstance(remote, list):
            return remote, None
        if not is_cross_db_fallback_allowed():
            return [], "SERVICE_UNAVAILABLE"
        return await asyncio.to_thread(read_social_store_sync, local_path), None
    res = await http_json_with_status("GET", f"{document_service_url()}{remote_path}", headers=headers, timeout=2.0)
    if res.get("ok") and isinstance(res.get("data"), list):
        return res["data"], None
    if not is_cross_db_fallback_allowed():
        return [], str(res.get("error") or "SERVICE_UNAVAILABLE")
    return await asyncio.to_thread(read_social_store_sync, local_path), None


async def fetch_social_list(remote_path: str, local_path: str, ctx: Dict[str, Any]) -> List[Dict[str, Any]]:
    data, _ = await fetch_social_list_with_status(remote_path, local_path, ctx)
    return data


def is_study_channel_group(group: Any) -> bool:
    """True nếu bản ghi Q-Group là kênh phản chiếu của Lớp học tập Student Service (`sgrp-*`, tách bạch khỏi `qg-*`)."""
    if not isinstance(group, dict):
        return False
    gid = str(group.get("id") or "").strip().lower()
    if gid.startswith("sgrp-"):
        return True
    gcode = str(group.get("code") or "").strip().upper()
    if gid.startswith("qg-") or gcode.startswith("QGRP-"):
        return False
    return bool(group.get("isStudyChannel"))


STRICT_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]{2,}$")


def is_strict_valid_email(value: str) -> bool:
    return bool(STRICT_EMAIL_RE.match(str(value or "").strip().lower()))


def extract_qgroup_entities(
    groups: List[Dict[str, Any]],
    user_email: str,
    *,
    include_study_channels: bool = False,
) -> Dict[str, List[Dict[str, Any]]]:
    clean_me = (user_email or "").strip().lower()
    friends: List[Dict[str, Any]] = []
    former_friends: List[Dict[str, Any]] = []
    channels: List[Dict[str, Any]] = []
    for g in groups:
        if not isinstance(g, dict):
            continue
        owner = str(g.get("ownerEmail") or "").strip().lower()
        partner = str(g.get("directPartnerEmail") or "").strip().lower()
        members = [str(m).strip().lower() for m in (g.get("members") or []) if m]
        if clean_me and clean_me not in members and owner != clean_me and partner != clean_me:
            continue
        is_direct = bool(g.get("isDirect") or g.get("type") == "direct")
        if is_direct:
            if clean_me and owner == clean_me and partner:
                p_email, p_name = partner, g.get("directPartnerName") or partner.split("@")[0]
            elif clean_me and partner == clean_me and owner:
                p_email, p_name = owner, g.get("ownerName") or owner.split("@")[0]
            else:
                other = next((m for m in members if m != clean_me), partner or owner)
                p_email, p_name = other, g.get("directPartnerName") or g.get("name") or other
            if g.get("isUnfriended"):
                former_friends.append({
                    "id": g.get("id"),
                    "name": str(p_name).strip(),
                    "email": p_email,
                    "updatedAt": g.get("updatedAt") or 0,
                    "unfriendedAt": g.get("unfriendedAt") or g.get("updatedAt") or 0,
                    "friendshipStatus": "unfriended",
                    "hasChatHistory": True,
                    "canSendMessage": True,
                    "canSelectConversation": True,
                    "canCallHuddle": False,
                    "canRefriend": True,
                })
                continue
            friends.append({
                "id": g.get("id"),
                "name": str(p_name).strip(),
                "email": p_email,
                "updatedAt": g.get("updatedAt") or 0,
                "friendshipStatus": "friend",
                "hasChatHistory": True,
                "canSendMessage": True,
                "canSelectConversation": True,
                "canCallHuddle": True,
            })
        else:
            is_study = is_study_channel_group(g)
            if is_study and not include_study_channels:
                continue
            item_ch: Dict[str, Any] = {
                "id": g.get("id"),
                "name": str(g.get("name") or "").strip(),
                "isOwner": bool(clean_me and owner == clean_me),
                "memberCount": g.get("memberCount") or len(members),
            }
            if is_study:
                item_ch["isStudyChannel"] = True
            channels.append(item_ch)
    friends.sort(key=lambda x: x.get("updatedAt", 0), reverse=True)
    former_friends.sort(key=lambda x: x.get("updatedAt", 0), reverse=True)
    return {"friends": friends, "channels": channels, "formerFriends": former_friends}


def resolve_and_authorize_qgroup_target(
    groups: List[Dict[str, Any]],
    user_email: str,
    target_id: str = "",
    target_name: str = "",
    target_email: str = "",
    allow_discoverable_study: bool = False,
    exclude_study_channels: bool = False,
    allow_unfriended: bool = False,
) -> Tuple[Optional[Dict[str, Any]], str, str]:
    """
    Tìm hội thoại/nhóm Q-Group trong danh sách và kiểm tra quyền truy cập của `user_email`.
    Trả về `(group_dict | None, error_code, resolved_id)`:
    - error_code == "" nếu hợp lệ (hoặc store rỗng và không tra cứu được).
    - error_code == "UNFRIENDED_HUDDLE_REFRIEND_REQUIRED" nếu là `dm-*` đã hủy kết bạn và `allow_unfriended=False`.
    - error_code == "USE_STUDY_GROUP_TOOL_FOR_SGRP" nếu `exclude_study_channels=True` và đích là `sgrp-*`/`isStudyChannel`.
    - error_code == "QGROUP_PERMISSION_DENIED" nếu nhóm tồn tại nhưng user không phải thành viên.
    - error_code == "QGROUP_TARGET_NOT_FOUND" nếu store có dữ liệu nhưng không tìm thấy target (hoặc nhóm lạ chưa tham gia).
    """
    clean_me = (user_email or "").strip().lower()
    tid = (target_id or "").strip()
    temail = (target_email or "").strip().lower()
    tname_norm = strip_accents(target_name or "")
    tname_toks = set(tokenize(target_name or ""))

    matched_group: Optional[Dict[str, Any]] = None
    for g in groups:
        if not isinstance(g, dict):
            continue
        gid = str(g.get("id") or "").strip()
        if tid and gid == tid:
            matched_group = g
            break

    if matched_group is None and temail:
        # Ưu tiên box chat đang kết bạn; nếu allow_unfriended=True thì chấp nhận luôn box chat cũ đã hủy kết bạn
        for pass_unfriended in ((False, True) if allow_unfriended else (False,)):
            for g in groups:
                if not isinstance(g, dict):
                    continue
                is_direct = bool(g.get("isDirect") or g.get("type") == "direct")
                if not is_direct or bool(g.get("isUnfriended")) != pass_unfriended:
                    continue
                owner = str(g.get("ownerEmail") or "").strip().lower()
                partner = str(g.get("directPartnerEmail") or "").strip().lower()
                members = [str(m).strip().lower() for m in (g.get("members") or []) if m]
                if temail in (owner, partner) or temail in members:
                    if not clean_me or clean_me in (owner, partner) or clean_me in members:
                        matched_group = g
                        break
            if matched_group is not None:
                break

    if matched_group is None and tname_norm:
        # Chỉ tìm trong các nhóm/hội thoại mà `user_email` thực sự là thành viên (cấm dò nhóm lạ)
        study_passes = (False, True) if exclude_study_channels else (None,)
        unfriended_passes = (False, True) if allow_unfriended else (False,)
        for want_study in study_passes:
            for want_unfriended in unfriended_passes:
                exact_hits: List[Dict[str, Any]] = []
                partial_hits: List[Dict[str, Any]] = []
                seen_hit_ids = set()
                for g in groups:
                    if not isinstance(g, dict) or bool(g.get("isUnfriended")) != want_unfriended:
                        continue
                    if want_study is not None and is_study_channel_group(g) != want_study:
                        continue
                    owner = str(g.get("ownerEmail") or "").strip().lower()
                    partner = str(g.get("directPartnerEmail") or "").strip().lower()
                    members = [str(m).strip().lower() for m in (g.get("members") or []) if m]
                    is_mem = not clean_me or clean_me in members or owner == clean_me or partner == clean_me
                    if not is_mem:
                        continue
                    cand_names = [
                        str(g.get("name") or ""),
                        str(g.get("directPartnerName") or ""),
                        str(g.get("ownerName") or ""),
                    ]
                    is_exact = False
                    is_partial = False
                    for cn in cand_names:
                        cn_norm = strip_accents(cn)
                        if not cn_norm:
                            continue
                        if cn_norm == tname_norm:
                            is_exact = True
                            break
                        if tname_toks and tname_toks.issubset(set(tokenize(cn))):
                            is_partial = True
                    gid_hit = str(g.get("id") or id(g))
                    if is_exact and gid_hit not in seen_hit_ids:
                        exact_hits.append(g)
                        seen_hit_ids.add(gid_hit)
                    elif is_partial and gid_hit not in seen_hit_ids:
                        partial_hits.append(g)
                        seen_hit_ids.add(gid_hit)
                if len(exact_hits) == 1:
                    matched_group = exact_hits[0]
                    break
                if len(exact_hits) > 1:
                    return None, "AMBIGUOUS_QGROUP_TARGET", ""
                if len(partial_hits) == 1:
                    matched_group = partial_hits[0]
                    break
                if len(partial_hits) > 1:
                    return None, "AMBIGUOUS_QGROUP_TARGET", ""
            if matched_group is not None:
                break

    if matched_group is None:
        if exclude_study_channels and tid.lower().startswith("sgrp-"):
            return None, "USE_STUDY_GROUP_TOOL_FOR_SGRP", tid
        return None, ("QGROUP_TARGET_NOT_FOUND" if groups else ""), tid

    resolved_id = str(matched_group.get("id") or tid).strip()
    is_study = is_study_channel_group(matched_group)
    if exclude_study_channels and is_study:
        return matched_group, "USE_STUDY_GROUP_TOOL_FOR_SGRP", resolved_id

    owner = str(matched_group.get("ownerEmail") or "").strip().lower()
    partner = str(matched_group.get("directPartnerEmail") or "").strip().lower()
    members = [str(m).strip().lower() for m in (matched_group.get("members") or []) if m]
    is_member = not clean_me or clean_me in members or owner == clean_me or partner == clean_me
    if not is_member and not (allow_discoverable_study and is_study):
        return None, "QGROUP_PERMISSION_DENIED", resolved_id

    if matched_group.get("isUnfriended") and not allow_unfriended:
        return matched_group, "UNFRIENDED_HUDDLE_REFRIEND_REQUIRED", resolved_id

    return matched_group, "", resolved_id


_PERSON_HONORIFIC_TOKENS = {
    "ban", "thay", "co", "anh", "chi", "em", "ong", "ba", "bac", "chu",
    "ts", "ths", "pgs", "gs", "dr", "mr", "ms", "mrs", "gv", "sv",
}
_PERSON_HONORIFIC_PHRASES = (
    ("dong", "nghiep"),
    ("giang", "vien"),
    ("sinh", "vien"),
    ("hoc", "sinh"),
    ("tien", "si"),
    ("thac", "si"),
    ("giao", "su"),
    ("pho", "giao", "su"),
)


def _strip_person_honorific_query(query: str) -> str:
    """Lược tiền tố xưng hô/chức danh tiếng Việt khỏi truy vấn tìm người khi khớp nguyên cụm không ra."""
    raw_toks = [t for t in strip_accents(query).split() if t]
    if len(raw_toks) < 2:
        return ""
    idx = 0
    changed = True
    while changed and idx < len(raw_toks):
        changed = False
        for phrase in _PERSON_HONORIFIC_PHRASES:
            n = len(phrase)
            if idx + n < len(raw_toks) and tuple(raw_toks[idx : idx + n]) == phrase:
                idx += n
                changed = True
                break
        if changed:
            continue
        tok = raw_toks[idx].strip(".,:;!?\"'()-")
        if idx < len(raw_toks) - 1 and tok in _PERSON_HONORIFIC_TOKENS:
            idx += 1
            changed = True
    rem = [t for t in raw_toks[idx:] if t]
    if not rem or len(rem) == len(raw_toks):
        return ""
    return " ".join(rem)


def _match_friends(friends: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    q_tokens = set(tokenize(query))
    if not q_tokens:
        return friends
    q_norm = strip_accents(query)
    exact, partial = [], []
    for fr in friends:
        n_norm, e_norm = strip_accents(fr["name"]), strip_accents(fr["email"])
        if q_norm == n_norm or q_norm == e_norm:
            exact.append(fr)
        elif q_tokens.issubset(set(tokenize(f"{fr['name']} {fr['email']}"))):
            partial.append(fr)
    return exact if exact else partial


def filter_friends(friends: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    matched = _match_friends(friends, query)
    if not matched and query:
        clean_q = _strip_person_honorific_query(query)
        if clean_q:
            matched = _match_friends(friends, clean_q)
    return matched


def filter_channels(channels: List[Dict[str, Any]], query: str) -> List[Dict[str, Any]]:
    q_tokens = set(tokenize(query))
    if not q_tokens:
        return channels
    q_norm = strip_accents(query)
    exact, partial = [], []
    for ch in channels:
        if q_norm == strip_accents(ch["name"]):
            exact.append(ch)
        elif q_tokens.issubset(set(tokenize(ch["name"]))):
            partial.append(ch)
    return exact if exact else partial


def parse_requests(
    fr_list: List[Dict[str, Any]],
    inv_list: List[Dict[str, Any]],
    user_email: str,
) -> Dict[str, List[Dict[str, Any]]]:
    clean_me = (user_email or "").strip().lower()
    in_fr, out_fr, in_inv, out_inv = [], [], [], []
    for r in fr_list:
        if not isinstance(r, dict) or str(r.get("status") or "pending").strip().lower() != "pending":
            continue
        sender = str(r.get("senderEmail") or "").strip().lower()
        recip = str(r.get("targetEmail") or r.get("recipientEmail") or "").strip().lower()
        item = {
            "id": r.get("id"),
            "senderEmail": sender,
            "senderName": str(r.get("senderName") or sender.split("@")[0]).strip(),
            "targetEmail": recip,
            "targetName": str(r.get("targetName") or r.get("recipientName") or "").strip(),
            "status": "pending",
        }
        if clean_me and recip == clean_me:
            in_fr.append(item)
        elif clean_me and sender == clean_me:
            out_fr.append(item)
    for inv in inv_list:
        if not isinstance(inv, dict) or str(inv.get("status") or "pending").strip().lower() != "pending":
            continue
        inviter = str(inv.get("inviterEmail") or "").strip().lower()
        target = str(inv.get("targetEmail") or "").strip().lower()
        item = {
            "id": inv.get("id"),
            "groupId": inv.get("groupId") or "",
            "groupName": inv.get("groupName") or "",
            "inviterEmail": inviter,
            "targetEmail": target,
            "status": "pending",
        }
        if clean_me and target == clean_me:
            in_inv.append(item)
        elif clean_me and inviter == clean_me:
            out_inv.append(item)
    return {
        "incomingFriendRequests": in_fr,
        "outgoingFriendRequests": out_fr,
        "incomingGroupInvitations": in_inv,
        "outgoingGroupInvitations": out_inv,
    }


def fetch_auth_users_sync() -> List[Dict[str, Any]]:
    return fallback_list_auth_users(db_query_fn=db_query, has_store_fn=has_backing_store)


def _filter_lecturers_from_users(
    raw_users: List[Dict[str, Any]],
    q: str,
    email: str,
    ent: Dict[str, List[Dict[str, Any]]],
    reqs: Dict[str, List[Dict[str, Any]]],
    limit: int,
) -> List[Dict[str, Any]]:
    # Quyền riêng tư Q-Group: tìm người chưa kết bạn BẮT BUỘC khớp chính xác 100% địa chỉ email hợp lệ
    q_clean = str(q or "").strip().lower()
    if not is_strict_valid_email(q_clean):
        return []
    friends_map = {str(f["email"]).lower(): str(f["id"]) for f in (ent.get("friends") or []) if f.get("email")}
    out_set = {r["targetEmail"] for r in (reqs.get("outgoingFriendRequests") or [])}
    in_set = {r["senderEmail"] for r in (reqs.get("incomingFriendRequests") or [])}
    lecturers: List[Dict[str, Any]] = []
    for u in raw_users:
        if not isinstance(u, dict):
            continue
        ue = str(u.get("email") or "").strip().lower()
        if not ue or ue == email or ue != q_clean:
            continue
        full_name = str(u.get("full_name") or u.get("fullName") or "").strip()
        acad_title = str(u.get("academic_title") or u.get("academicTitle") or "").strip()
        dept = str(u.get("department") or "").strip()
        fac = str(u.get("faculty") or "").strip()
        st = "friends" if ue in friends_map else ("outgoing_pending" if ue in out_set else ("incoming_pending" if ue in in_set else "none"))
        is_friend = st == "friends"
        u_role = str(u.get("role") or "").strip().lower()
        lecturers.append({
            "id": str(u.get("id") or ue),
            "fullName": full_name,
            "academicTitle": acad_title,
            "email": ue,
            "department": dept,
            "faculty": fac,
            **({"role": u_role} if u_role else {}),
            "friendshipStatus": st,
            "targetId": friends_map.get(ue),
            "isFriend": is_friend,
            "canCallHuddle": is_friend,
            "canSendMessage": is_friend,
            "canSelectConversation": is_friend,
        })
        if len(lecturers) >= limit:
            break
    return lecturers


def _filter_lecturers_with_fallback(
    raw_users: List[Dict[str, Any]],
    q: str,
    _clean_q: str,
    email: str,
    ent: Dict[str, List[Dict[str, Any]]],
    reqs: Dict[str, List[Dict[str, Any]]],
    limit: int,
) -> List[Dict[str, Any]]:
    return _filter_lecturers_from_users(raw_users, q, email, ent, reqs, limit)


def search_lecturers_sync(
    q: str,
    email: str,
    ent: Dict[str, List[Dict[str, Any]]],
    reqs: Dict[str, List[Dict[str, Any]]],
    limit: int,
) -> List[Dict[str, Any]]:
    q_clean = str(q or "").strip().lower()
    if not is_strict_valid_email(q_clean):
        return []
    raw_users = fetch_auth_users_sync()
    return _filter_lecturers_from_users(raw_users, q_clean, email, ent, reqs, limit)


async def search_lecturers_async(
    q: str,
    email: str,
    ent: Dict[str, List[Dict[str, Any]]],
    reqs: Dict[str, List[Dict[str, Any]]],
    limit: int,
    ctx: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    q_clean = str(q or "").strip().lower()
    if not is_strict_valid_email(q_clean):
        return []
    safe_ctx = ctx or {}
    uid = str(safe_ctx.get("userId") or "").strip()
    role = str(safe_ctx.get("userRole") or safe_ctx.get("role") or "lecturer").strip().lower()
    headers = build_internal_headers(uid, email, role, safe_ctx)
    # Ưu tiên endpoint tra cứu exact email; nếu không có thì gọi directory với đúng q_clean và lọc cứng ue == q_clean
    lookup_res = await http_get_json(
        f"{auth_service_url()}/users/lookup",
        headers=headers,
        params={"email": q_clean},
        timeout=2.0,
    )
    if isinstance(lookup_res, dict) and lookup_res.get("exists") is True and isinstance(lookup_res.get("user"), dict):
        if not lookup_res.get("is_invited"):
            return _filter_lecturers_from_users([lookup_res["user"]], q_clean, email, ent, reqs, limit)
        return []
    remote = await http_get_json(
        f"{auth_service_url()}/internal/users/directory",
        headers=headers,
        params={"q": q_clean, "limit": 10},
        timeout=2.0,
    )
    if isinstance(remote, dict) and isinstance(remote.get("users"), list):
        return _filter_lecturers_from_users(remote["users"], q_clean, email, ent, reqs, limit)
    if is_cross_db_fallback_allowed():
        raw_users = await asyncio.to_thread(fetch_auth_users_sync)
        return _filter_lecturers_from_users(raw_users, q_clean, email, ent, reqs, limit)
    return []


_FORUM_META_RE = re.compile(r"^\s*<!--FORUM_META:(\{.*?\})-->\s*\r?\n?", re.DOTALL)


def parse_forum_meta_content(raw_content: str) -> Tuple[Dict[str, Any], str]:
    """Tách tiền tố `<!--FORUM_META:{...}-->` và nội dung thuần của bài viết Diễn đàn."""
    txt = str(raw_content or "")
    m = _FORUM_META_RE.match(txt)
    if not m:
        return {}, txt.strip()
    try:
        meta = json.loads(m.group(1))
        if not isinstance(meta, dict):
            meta = {}
    except Exception:
        meta = {}
    return meta, txt[m.end():].strip()


def build_forum_meta_content(
    *,
    title: str,
    body: str,
    category: str = "qa",
    tags: Optional[List[str]] = None,
    payload: Optional[Dict[str, Any]] = None,
    existing_post: Optional[Dict[str, Any]] = None,
) -> Tuple[str, Dict[str, Any]]:
    """Dựng chuỗi `<!--FORUM_META:{...}-->\\n<body>` tương thích 100% `ForumScreen.tsx` & `serializeForServer`."""
    ex_meta, ex_body = parse_forum_meta_content(str((existing_post or {}).get("content") or ""))
    p = payload or {}
    clean_body = str(body or "").strip() or ex_body
    clean_title = str(title or "").strip() or str(ex_meta.get("title") or (existing_post or {}).get("title") or "").strip()
    cat_cand = str(category or ex_meta.get("category") or (existing_post or {}).get("category") or "qa").strip().lower()
    safe_cat = cat_cand if cat_cand in ("exam", "qa", "textbook") else "qa"
    raw_tags = tags if tags is not None else (ex_meta.get("tags") or (existing_post or {}).get("tags") or ["Thảo luận"])
    safe_tags = [str(t).strip() for t in raw_tags if str(t).strip()] or ["Thảo luận"]

    meta: Dict[str, Any] = {
        "title": clean_title,
        "category": safe_cat,
        "tags": safe_tags,
    }
    for mk in ("linkUrl", "linkLabel", "attachmentUrl", "authorAvatarUrl", "authorTitle"):
        val = p.get(mk) if p.get(mk) not in (None, "") else (ex_meta.get(mk) if ex_meta.get(mk) not in (None, "") else (existing_post or {}).get(mk))
        if val not in (None, ""):
            meta[mk] = str(val).strip()
    enriched = f"<!--FORUM_META:{json.dumps(meta, ensure_ascii=False)}-->\n{clean_body}".strip()
    return enriched, meta
