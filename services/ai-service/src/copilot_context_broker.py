# -*- coding: utf-8 -*-
"""
Quanta Proactive Context Broker (0-Token Middleware):
- Chủ động đọc dữ liệu thật từ qgroups.json, friend_requests.json, forum_posts.json
  ngay trước khi gọi Gemini nếu phát hiện ý định liên quan Q-Group hoặc Diễn đàn.
- Kiểm tra nhập nhằng (trùng tên bạn bè, nhầm post_forum vs edit_post) để tự sửa hoặc
  yêu cầu AI hỏi lại Thầy trước khi đụng vào giao diện.
"""

import json
import os
import re
import unicodedata
from typing import Any, Dict, List, Optional

SERVICES_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
QGROUPS_PATH = os.path.join(SERVICES_ROOT, "document-service/data/qgroups.json")
FORUM_POSTS_PATH = os.path.join(SERVICES_ROOT, "document-service/data/forum_posts.json")
ADDRESS_MAP_PATH = os.path.abspath(os.path.join(SERVICES_ROOT, "..", "src/config/quantaUIAddressMap.json"))

_QGROUP_INTENT_RE = re.compile(
    r"(kết bạn|\bkb\b|bạn bè|hủy kết|xóa bạn|rời nhóm|thoát nhóm|huddle|gọi|chia sẻ|share|qgroup|q-group|nhóm|nhắn tin|trò chuyện)",
    re.IGNORECASE,
)
_FORUM_INTENT_RE = re.compile(
    r"(diễn đàn|forum|bài viết|bài đăng|chủ đề|đăng bài|đăng thơ|sửa bài|chỉnh sửa|thêm khổ|xóa bài|gỡ bài|\btim\b|thả tim|thích|like|bình luận|comment|chia sẻ|share|đăng lại)",
    re.IGNORECASE,
)
_EDIT_INTENT_RE = re.compile(
    r"(chỉnh sửa|sửa lại bài|sửa bài|thêm\s+\d*\s*khổ|bổ sung vào bài|không phải viết bài mới|không phải đăng mới)",
    re.IGNORECASE,
)


def _strip_accents(s: str) -> str:
    nfd = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").replace("đ", "d").strip()


def _tokens(s: str) -> List[str]:
    cleaned = re.sub(r"[^a-z0-9@._]+", " ", _strip_accents(s))
    return [t for t in cleaned.split() if t]


def _read_json_list(path: str) -> List[Dict[str, Any]]:
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def get_user_qgroup_entities(user_email: str) -> Dict[str, List[Dict[str, Any]]]:
    """Lấy danh sách bạn bè 1-1 đang kết nối và nhóm chuyên môn của user từ qgroups.json."""
    clean_me = (user_email or "").strip().lower()
    groups = _read_json_list(QGROUPS_PATH)
    friends: List[Dict[str, Any]] = []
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
            if g.get("isUnfriended"):
                continue
            # Xác định đúng người đối tác
            if clean_me and owner == clean_me and partner:
                p_email = partner
                p_name = g.get("directPartnerName") or partner.split("@")[0]
            elif clean_me and partner == clean_me and owner:
                p_email = owner
                p_name = g.get("ownerName") or owner.split("@")[0]
            else:
                other = next((m for m in members if m != clean_me), partner or owner)
                p_email = other
                p_name = g.get("directPartnerName") or g.get("name") or other
            friends.append({
                "id": g.get("id"),
                "name": str(p_name).strip(),
                "email": p_email,
                "updatedAt": g.get("updatedAt") or 0,
            })
        else:
            channels.append({
                "id": g.get("id"),
                "name": str(g.get("name") or "").strip(),
                "isOwner": bool(clean_me and owner == clean_me),
                "memberCount": g.get("memberCount") or len(members),
            })

    friends.sort(key=lambda x: x.get("updatedAt", 0), reverse=True)
    return {"friends": friends, "channels": channels}


def find_matching_friends(user_email: str, query: str) -> List[Dict[str, Any]]:
    q_tokens = set(_tokens(query))
    if not q_tokens:
        return []
    entities = get_user_qgroup_entities(user_email)
    exact: List[Dict[str, Any]] = []
    partial: List[Dict[str, Any]] = []
    q_norm = _strip_accents(query)

    for fr in entities["friends"]:
        name_norm = _strip_accents(fr["name"])
        email_norm = _strip_accents(fr["email"])
        if q_norm == name_norm or q_norm == email_norm:
            exact.append(fr)
            continue
        cand_tokens = set(_tokens(fr["name"] + " " + fr["email"]))
        if q_tokens.issubset(cand_tokens):
            partial.append(fr)

    return exact if exact else partial


def find_matching_channels(user_email: str, query: str) -> List[Dict[str, Any]]:
    q_tokens = set(_tokens(query))
    entities = get_user_qgroup_entities(user_email)
    if not q_tokens:
        return entities["channels"]
    exact: List[Dict[str, Any]] = []
    partial: List[Dict[str, Any]] = []
    q_norm = _strip_accents(query)

    for ch in entities["channels"]:
        name_norm = _strip_accents(ch["name"])
        if q_norm == name_norm:
            exact.append(ch)
            continue
        if q_tokens.issubset(set(_tokens(ch["name"]))):
            partial.append(ch)

    return exact if exact else partial


def get_recent_forum_posts(limit: int = 6, query: str = "") -> List[Dict[str, Any]]:
    posts = _read_json_list(FORUM_POSTS_PATH)
    posts.sort(key=lambda p: str(p.get("createdAt") or p.get("timestamp") or ""), reverse=True)
    q_tokens = set(_tokens(query))
    q_norm = _strip_accents(query)
    out = []
    for p in posts:
        title = str(p.get("title") or "")
        content = str(p.get("content") or "")
        author = str(p.get("authorName") or "")
        if q_tokens:
            haystack = _strip_accents(f"{title} {author} {content}")
            if q_norm not in haystack and not q_tokens.issubset(set(_tokens(haystack))):
                continue
        out.append({
            "id": p.get("id"),
            "title": title,
            "authorName": author,
            "authorEmail": p.get("authorEmail") or "",
            "likes": p.get("likes") or 0,
            "commentsCount": len(p.get("comments") or []),
            "contentPreview": content[:240],
        })
        if len(out) >= limit:
            break
    return out


def build_proactive_ui_context(message: str, ctx: Dict[str, Any]) -> str:
    """Dọn sẵn tình báo hệ thống (0 token thừa) đưa vào System Instruction cho Gemini."""
    screen = str(ctx.get("currentScreen") or "dashboard")
    user_email = str(ctx.get("userEmail") or "").strip().lower()
    sections: List[str] = []

    need_qgroup = screen == "qgroup" or bool(_QGROUP_INTENT_RE.search(message or ""))
    need_forum = screen == "forum" or bool(_FORUM_INTENT_RE.search(message or ""))

    if need_qgroup and user_email:
        ent = get_user_qgroup_entities(user_email)
        if ent["friends"]:
            fr_lines = [
                f"  * {f['name']} (email: {f['email']}, targetId: {f['id']})"
                for f in ent["friends"][:15]
            ]
            sections.append("DANH SÁCH BẠN BÈ Q-GROUP ĐANG KẾT NỐI:\n" + "\n".join(fr_lines))
        if ent["channels"]:
            ch_lines = [
                f"  * {c['name']} (targetId: {c['id']}, {'Trưởng nhóm' if c['isOwner'] else 'Thành viên'})"
                for c in ent["channels"][:10]
            ]
            sections.append("DANH SÁCH NHÓM CHUYÊN MÔN Q-GROUP:\n" + "\n".join(ch_lines))

    if need_forum:
        posts = get_recent_forum_posts(limit=6)
        if posts:
            p_lines = [
                f"  * [postId={p['id']}] \"{p['title']}\" (tác giả: {p['authorName']}, likes={p['likes']}, comments={p['commentsCount']}) | trích: {p['contentPreview'][:100]}"
                for p in posts
            ]
            sections.append("BÀI VIẾT DIỄN ĐÀN MỚI NHẤT:\n" + "\n".join(p_lines))

    return "\n\n".join(sections)


def validate_virtual_hands_call(
    action_type: str,
    target_name: str,
    payload: Dict[str, Any],
    user_message: str,
    ctx: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """
    Chốt chặn an toàn 0-token trước khi phát lệnh Bàn tay ảo xuống trình duyệt:
    - Chặn nhầm post_forum khi user yêu cầu chỉnh sửa bài cũ.
    - Chặn hủy kết bạn bừa khi có >= 2 bạn bè trùng tên mà chưa chọn targetId/targetEmail cụ thể.
    """
    user_email = str(ctx.get("userEmail") or "").strip().lower()

    if action_type == "post_forum" and _EDIT_INTENT_RE.search(user_message or ""):
        return {
            "error": "INTENT_MISMATCH_EDIT_NOT_NEW",
            "hint": (
                "Người dùng yêu cầu CHỈNH SỬA / BỔ SUNG bài viết hiện có, KHÔNG phải đăng bài mới! "
                "Hãy gọi `execute_virtual_hands(actionType='edit_post', targetScreen='forum', payload={'postId': '...', 'mode': 'append', 'content': 'chỉ đoạn nội dung cần nối thêm'})`."
            ),
        }

    if action_type == "unfriend" and user_email:
        has_specific_id = bool(payload.get("targetId") or payload.get("targetEmail"))
        query = str(payload.get("targetName") or target_name or user_message or "").strip()
        if not has_specific_id and query:
            matches = find_matching_friends(user_email, query)
            if len(matches) >= 2:
                cand_desc = "; ".join(f"{m['name']} ({m['email']}, targetId={m['id']})" for m in matches)
                return {
                    "error": "AMBIGUOUS_FRIEND_TARGET",
                    "matches": matches,
                    "hint": (
                        f"Đang có {len(matches)} bạn bè khớp từ khóa '{query}': {cand_desc}. "
                        "KHÔNG ĐƯỢC tự ý hủy kết bạn bừa! Hãy hỏi lại Thầy muốn hủy kết bạn với ai trong danh sách trên (nêu rõ họ tên & email) rồi chờ Thầy xác nhận."
                    ),
                }
            if len(matches) == 1:
                payload["targetId"] = matches[0]["id"]
                payload["targetEmail"] = matches[0]["email"]
                payload["targetName"] = matches[0]["name"]

    if action_type in ("call_huddle", "share_post") and user_email:
        q_name = str(payload.get("recipientName") or payload.get("targetName") or target_name or "").strip()
        has_id = bool(payload.get("targetId") or payload.get("recipientId") or payload.get("targetEmail") or payload.get("recipientEmail"))
        if not has_id and q_name:
            matches = find_matching_friends(user_email, q_name)
            if len(matches) >= 2:
                cand_desc = "; ".join(f"{m['name']} ({m['email']}, targetId={m['id']})" for m in matches)
                return {
                    "error": "AMBIGUOUS_FRIEND_TARGET",
                    "matches": matches,
                    "hint": (
                        f"Đang có {len(matches)} bạn bè khớp '{q_name}': {cand_desc}. "
                        "Hãy hỏi lại Thầy muốn chọn ai trong danh sách trên (nêu rõ họ tên & email) rồi chờ Thầy xác nhận."
                    ),
                }
            if len(matches) == 1:
                if action_type == "share_post":
                    payload["recipientId"] = matches[0]["id"]
                    payload["recipientEmail"] = matches[0]["email"]
                    payload["recipientName"] = matches[0]["name"]
                else:
                    payload["targetId"] = matches[0]["id"]
                    payload["targetEmail"] = matches[0]["email"]
                    payload["targetName"] = matches[0]["name"]

    if action_type == "leave_group" and user_email:
        g_name = str(payload.get("groupName") or target_name or "").strip()
        if not payload.get("targetId") and g_name:
            ch_matches = find_matching_channels(user_email, g_name)
            if len(ch_matches) >= 2:
                cand_desc = "; ".join(f"{c['name']} (targetId={c['id']})" for c in ch_matches)
                return {
                    "error": "AMBIGUOUS_GROUP_TARGET",
                    "matches": ch_matches,
                    "hint": f"Đang có {len(ch_matches)} nhóm khớp '{g_name}': {cand_desc}. Hãy hỏi lại Thầy muốn rời nhóm nào.",
                }
            if len(ch_matches) == 1:
                payload["targetId"] = ch_matches[0]["id"]
                payload["groupName"] = ch_matches[0]["name"]

    return None
