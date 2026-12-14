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
import sqlite3
import unicodedata
from typing import Any, Dict, List, Optional

try:
    from .copilot_system_rag import (
        expand_ui_search_tokens,
        format_system_knowledge_prefetch,
        query_system_knowledge_sync,
        validate_low_level_ui_target,
    )
except ImportError:
    from src.copilot_system_rag import (
        expand_ui_search_tokens,
        format_system_knowledge_prefetch,
        query_system_knowledge_sync,
        validate_low_level_ui_target,
    )

SERVICES_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
QGROUPS_PATH = os.path.join(SERVICES_ROOT, "document-service/data/qgroups.json")
FRIEND_REQUESTS_PATH = os.path.join(SERVICES_ROOT, "document-service/data/friend_requests.json")
QGROUP_INVITATIONS_PATH = os.path.join(SERVICES_ROOT, "document-service/data/qgroup_invitations.json")
FORUM_POSTS_PATH = os.path.join(SERVICES_ROOT, "document-service/data/forum_posts.json")
DOCS_DB_PATH = os.path.join(SERVICES_ROOT, "document-service/data/documents.db")
EXAM_DB_PATH = os.path.join(SERVICES_ROOT, "exam-service/data/exam.db")
ADMIN_DB_PATH = os.path.join(SERVICES_ROOT, "admin-service/data/admin.db")
AUTH_DB_PATH = os.path.join(SERVICES_ROOT, "auth-service/data/auth.db")
PAYMENT_DB_PATH = os.path.join(SERVICES_ROOT, "payment-service/data/payment.db")
_DEFAULT_UI_MAP = os.path.abspath(os.path.join(SERVICES_ROOT, "..", "src/config/quantaUIAddressMap.json"))
_DOCKER_UI_MAP = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "config/quantaUIAddressMap.json"))
ADDRESS_MAP_PATH = _DEFAULT_UI_MAP if os.path.exists(_DEFAULT_UI_MAP) else _DOCKER_UI_MAP


_DOCUMENT_SERVICE_URL = os.getenv(
    "DOCUMENT_SERVICE_URL",
    "http://document-service:8002" if os.path.exists("/.dockerenv") else "http://127.0.0.1:8002",
).rstrip("/")


def _fetch_document_service_json(path: str, params: Optional[Dict[str, str]] = None) -> Optional[Any]:
    """Đọc dữ liệu live từ document-service để ai-service trong Docker luôn đồng bộ với DB/JSON."""
    if not _DOCUMENT_SERVICE_URL:
        return None
    try:
        import httpx
        headers: Dict[str, str] = {}
        gw_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
        if gw_secret:
            headers["X-Internal-Gateway-Secret"] = gw_secret
        resp = httpx.get(f"{_DOCUMENT_SERVICE_URL}{path}", params=params, headers=headers, timeout=1.8)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        return None
    return None


def _has_backing_store(path: str) -> bool:
    import sys as _sys
    _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    if _repo_root not in _sys.path:
        _sys.path.insert(0, _repo_root)
    from shared.db_compat import is_postgres_active
    if path in (QGROUPS_PATH, FRIEND_REQUESTS_PATH, QGROUP_INVITATIONS_PATH, FORUM_POSTS_PATH) and _DOCUMENT_SERVICE_URL:
        return True
    return is_postgres_active() or os.path.exists(path)

_QGROUP_INTENT_RE = re.compile(
    r"(kết bạn|\bkb\b|bạn bè|lời mời|chấp nhận|từ chối|hủy kết|xóa bạn|tạo nhóm|rời nhóm|thoát nhóm|huddle|gọi|chia sẻ|share|qgroup|q-group|nhóm|nhắn tin|tin nhắn|trò chuyện)",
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
    endpoint_map = {
        QGROUPS_PATH: "/qgroups",
        FRIEND_REQUESTS_PATH: "/friend-requests",
        QGROUP_INVITATIONS_PATH: "/qgroups/invitations",
        FORUM_POSTS_PATH: "/forum/posts",
    }
    remote_path = endpoint_map.get(path)
    if remote_path:
        remote_data = _fetch_document_service_json(remote_path)
        if isinstance(remote_data, list):
            return remote_data

    import sys as _sys
    _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    if _repo_root not in _sys.path:
        _sys.path.insert(0, _repo_root)
    from shared.db_compat import read_social_store

    return read_social_store(path)


def _serialize_broker_value(val: Any) -> Any:
    from datetime import date, datetime
    from decimal import Decimal
    from uuid import UUID

    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, Decimal):
        return int(val) if val == val.to_integral_value() else float(val)
    if isinstance(val, UUID):
        return str(val)
    return val


def _broker_db_query(db_path: str, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
    import sys as _sys
    _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    if _repo_root not in _sys.path:
        _sys.path.insert(0, _repo_root)
    from shared.db_compat import open_db_connection

    conn = open_db_connection(
        db_path,
        search_path="auth,documents,exams,ai,rag,payments,support,admin,social,public",
        readonly=True,
        timeout=5.0,
    )
    if not conn:
        return []
    try:
        return [{str(k): _serialize_broker_value(v) for k, v in dict(r).items()} for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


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


def get_user_friend_and_group_requests(
    user_email: str,
    direction: str = "all",
    include_processed: bool = False,
) -> Dict[str, Any]:
    """Đọc lời mời kết bạn (friend_requests.json) và lời mời vào nhóm (qgroup_invitations.json) cho userEmail."""
    clean_me = (user_email or "").strip().lower()
    dir_norm = (direction or "all").strip().lower()
    if dir_norm not in ("incoming", "outgoing", "all"):
        dir_norm = "all"

    incoming_fr: List[Dict[str, Any]] = []
    outgoing_fr: List[Dict[str, Any]] = []
    for r in _read_json_list(FRIEND_REQUESTS_PATH):
        if not isinstance(r, dict):
            continue
        status = str(r.get("status") or "pending").strip().lower()
        if not include_processed and status != "pending":
            continue
        sender = str(r.get("senderEmail") or "").strip().lower()
        recipient = str(r.get("targetEmail") or r.get("recipientEmail") or "").strip().lower()
        item = {
            "id": r.get("id"),
            "senderEmail": sender,
            "senderName": str(r.get("senderName") or sender.split("@")[0]).strip(),
            "senderTitle": str(r.get("senderTitle") or "").strip(),
            "targetEmail": recipient,
            "targetName": str(r.get("targetName") or r.get("recipientName") or (recipient.split("@")[0] if recipient else "")).strip(),
            "status": status,
            "requestedAt": r.get("requestedAt") or "",
        }
        if clean_me and recipient == clean_me and dir_norm in ("incoming", "all"):
            incoming_fr.append(item)
        elif clean_me and sender == clean_me and dir_norm in ("outgoing", "all"):
            outgoing_fr.append(item)

    incoming_inv: List[Dict[str, Any]] = []
    outgoing_inv: List[Dict[str, Any]] = []
    for inv in _read_json_list(QGROUP_INVITATIONS_PATH):
        if not isinstance(inv, dict):
            continue
        status = str(inv.get("status") or "pending").strip().lower()
        if not include_processed and status != "pending":
            continue
        inviter = str(inv.get("inviterEmail") or "").strip().lower()
        target = str(inv.get("targetEmail") or "").strip().lower()
        item = {
            "id": inv.get("id"),
            "groupId": inv.get("groupId"),
            "groupCode": inv.get("groupCode"),
            "groupName": str(inv.get("groupName") or "").strip(),
            "department": str(inv.get("department") or "").strip(),
            "inviterEmail": inviter,
            "inviterName": str(inv.get("inviterName") or "").strip(),
            "targetEmail": target,
            "targetName": str(inv.get("targetName") or "").strip(),
            "status": status,
            "invitedAt": inv.get("invitedAt") or "",
        }
        if clean_me and target == clean_me and dir_norm in ("incoming", "all"):
            incoming_inv.append(item)
        elif clean_me and inviter == clean_me and dir_norm in ("outgoing", "all"):
            outgoing_inv.append(item)

    return {
        "userEmail": clean_me,
        "direction": dir_norm,
        "incomingFriendRequests": incoming_fr,
        "outgoingFriendRequests": outgoing_fr,
        "incomingGroupInvitations": incoming_inv,
        "outgoingGroupInvitations": outgoing_inv,
        "totalPendingCount": len(incoming_fr) + len(outgoing_fr) + len(incoming_inv) + len(outgoing_inv),
    }


def _user_groups_raw(user_email: str) -> List[Dict[str, Any]]:
    clean_me = (user_email or "").strip().lower()
    groups = _read_json_list(QGROUPS_PATH)
    out: List[Dict[str, Any]] = []
    for g in groups:
        if not isinstance(g, dict):
            continue
        owner = str(g.get("ownerEmail") or "").strip().lower()
        partner = str(g.get("directPartnerEmail") or "").strip().lower()
        members = [str(m).strip().lower() for m in (g.get("members") or []) if m]
        if clean_me and clean_me not in members and owner != clean_me and partner != clean_me:
            continue
        out.append(g)
    out.sort(key=lambda x: x.get("updatedAt") or 0, reverse=True)
    return out


def get_qgroup_room_messages(
    user_email: str,
    target_id: str = "",
    target_name: str = "",
    limit: int = 15,
) -> Dict[str, Any]:
    """Đọc tin nhắn gần nhất từ qgroups.json theo targetId hoặc targetName."""
    clean_me = (user_email or "").strip().lower()
    cap = min(40, max(1, int(limit or 15)))
    groups = _user_groups_raw(clean_me)
    tid = (target_id or "").strip()
    tname = (target_name or "").strip()

    matched_group: Optional[Dict[str, Any]] = None
    if tid:
        for g in groups:
            if str(g.get("id") or "") == tid or str(g.get("code") or "") == tid:
                matched_group = g
                break
        if not matched_group:
            return {"error": f"Không tìm thấy phòng chat '{tid}' trong tài khoản của bạn.", "hint": "Gọi lookup_qgroup_contacts để lấy đúng targetId."}
    elif tname:
        fr_matches = find_matching_friends(clean_me, tname)
        if len(fr_matches) >= 2:
            return {
                "error": "AMBIGUOUS_FRIEND_TARGET",
                "matches": fr_matches,
                "hint": f"Có {len(fr_matches)} bạn bè khớp '{tname}'. Hãy hỏi lại Thầy muốn đọc tin nhắn của ai hoặc dùng targetId cụ thể.",
            }
        if len(fr_matches) == 1:
            fid = fr_matches[0]["id"]
            matched_group = next((g for g in groups if g.get("id") == fid), None)
        else:
            ch_matches = find_matching_channels(clean_me, tname)
            if len(ch_matches) >= 2:
                return {
                    "error": "AMBIGUOUS_GROUP_TARGET",
                    "matches": ch_matches,
                    "hint": f"Có {len(ch_matches)} nhóm khớp '{tname}'. Hãy hỏi lại Thầy muốn đọc tin nhắn của nhóm nào.",
                }
            if len(ch_matches) == 1:
                cid = ch_matches[0]["id"]
                matched_group = next((g for g in groups if g.get("id") == cid), None)
        if not matched_group:
            return {"error": f"Không tìm thấy phòng chat nào khớp '{tname}'.", "hint": "Gọi lookup_qgroup_contacts để xem danh sách bạn bè và nhóm hiện có."}
    else:
        # Không truyền targetId/targetName -> tóm tắt các phòng chat gần nhất
        rooms = []
        for g in groups[:10]:
            msgs = g.get("messages") or []
            last_m = msgs[-1] if msgs else None
            rooms.append({
                "targetId": g.get("id"),
                "name": g.get("directPartnerName") if (g.get("isDirect") and str(g.get("ownerEmail") or "").lower() == clean_me) else g.get("name"),
                "isDirect": bool(g.get("isDirect") or g.get("type") == "direct"),
                "messageCount": len(msgs),
                "lastMessage": {
                    "senderName": last_m.get("senderName"),
                    "timestamp": last_m.get("timestamp"),
                    "text": (last_m.get("text") or last_m.get("content") or "")[:180],
                } if isinstance(last_m, dict) else None,
            })
        return {"mode": "recent_rooms", "roomCount": len(rooms), "rooms": rooms}

    raw_msgs = [m for m in (matched_group.get("messages") or []) if isinstance(m, dict)]
    recent = raw_msgs[-cap:]
    formatted_msgs = []
    for m in recent:
        item: Dict[str, Any] = {
            "id": m.get("id"),
            "senderEmail": m.get("senderEmail") or "",
            "senderName": m.get("senderName") or "",
            "isSystem": bool(m.get("isSystem")),
            "timestamp": m.get("timestamp") or "",
            "text": str(m.get("text") or m.get("content") or ""),
        }
        if m.get("sharedPost") and isinstance(m.get("sharedPost"), dict):
            item["sharedPostTitle"] = m["sharedPost"].get("title") or ""
        if m.get("attachment") or m.get("attachments"):
            item["hasAttachment"] = True
        formatted_msgs.append(item)

    return {
        "mode": "room_messages",
        "targetId": matched_group.get("id"),
        "roomName": matched_group.get("name"),
        "isDirect": bool(matched_group.get("isDirect") or matched_group.get("type") == "direct"),
        "totalMessages": len(raw_msgs),
        "returnedCount": len(formatted_msgs),
        "messages": formatted_msgs,
    }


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
        raw_comments = [c for c in (p.get("comments") or []) if isinstance(c, dict)]
        out.append({
            "id": p.get("id"),
            "title": title,
            "authorName": author,
            "authorEmail": p.get("authorEmail") or "",
            "likes": p.get("likes") or 0,
            "commentsCount": len(raw_comments),
            "comments": [
                {
                    "id": c.get("id"),
                    "authorName": c.get("authorName") or "",
                    "authorEmail": c.get("authorEmail") or "",
                    "content": str(c.get("content") or "")[:160],
                    "createdAt": c.get("createdAt") or c.get("timestamp") or "",
                }
                for c in raw_comments[-10:]
            ],
            "contentPreview": content[:240],
        })
        if len(out) >= limit:
            break
    return out


_CONFIRM_SHORT_RE = re.compile(
    r"^\s*(?:đúng|dung|ok|oke|okay|ừ|uh|vâng|vang|chính xác|xác nhận|đồng ý|triển|làm đi|xóa đi|hủy đi|gọi đi|gửi đi|đúng rồi|phải)\b",
    re.IGNORECASE,
)


def _extract_person_keyword(message: str) -> str:
    msg = (message or "").strip()
    m = re.search(
        r"(?:xóa kết bạn|hủy kết bạn|xóa bạn|hủy kb|xóa kb|gọi\s*(?:voice|huddle)?(?:\s*cho)?|nhắn\s*(?:tin)?(?:\s*cho)?|đọc\s*(?:tin\s*nhắn|lịch\s*sử)?(?:\s*(?:của|với))?|chia sẻ(?:\s*cho)?)\s+(?:với\s+|cho\s+|của\s+|cùng\s+|tới\s+)?(?:thầy\s+|cô\s+|anh\s+|chị\s+|bạn\s+|em\s+)?([^\.,;!?]+)",
        msg,
        re.IGNORECASE,
    )
    if m:
        candidate = re.sub(r"\s+(?:với nội dung|nội dung|nhé|nha|đi|ạ|giúp|giùm).*$", "", m.group(1), flags=re.IGNORECASE).strip()
        return candidate
    return ""


def infer_recent_friend_from_history(
    user_email: str,
    history: Optional[List[Dict[str, Any]]] = None,
) -> Optional[Dict[str, Any]]:
    """Suy luận bạn bè Q-Group vừa được nhắc/chọn ở các lượt hội thoại gần nhất."""
    if not user_email or not history:
        return None
    entities = get_user_qgroup_entities(user_email)
    friends = entities.get("friends") or []
    if not friends:
        return None

    for item in reversed(history[-6:]):
        text = str((item or {}).get("content") or "").strip()
        if not text:
            continue
        norm_text = _strip_accents(text)
        # 1. Khớp email hoặc họ tên đầy đủ xuất hiện trong lượt gần nhất
        for fr in friends:
            em = _strip_accents(fr.get("email") or "")
            nm = _strip_accents(fr.get("name") or "")
            if (em and em in norm_text) or (nm and len(nm) >= 5 and nm in norm_text):
                return fr
        # 2. Nếu user vừa trả lời ngắn để chọn 1 người duy nhất (vd: 'Hồ Hiệu')
        if (item or {}).get("role") == "user" and len(text) <= 60:
            matches = find_matching_friends(user_email, text)
            if len(matches) == 1:
                return matches[0]
    return None


def _normalize_qgroup_target_payload(user_email: str, action_type: str, payload: Dict[str, Any]) -> None:
    """Chuẩn hóa targetId (nếu LLM điền nhầm email vào targetId thì map về ID phòng dm-... thật)."""
    if not user_email:
        return
    friends = get_user_qgroup_entities(user_email).get("friends") or []
    id_key = "recipientId" if action_type == "share_post" else "targetId"
    email_key = "recipientEmail" if action_type == "share_post" else "targetEmail"
    name_key = "recipientName" if action_type == "share_post" else "targetName"

    raw_id = str(payload.get(id_key) or "").strip()
    raw_email = str(payload.get(email_key) or "").strip().lower()
    if "@" in raw_id and not raw_email:
        raw_email = raw_id.lower()
        payload[email_key] = raw_email

    if raw_email and (not raw_id or "@" in raw_id):
        for fr in friends:
            if (fr.get("email") or "").strip().lower() == raw_email:
                payload[id_key] = fr["id"]
                if not payload.get(name_key):
                    payload[name_key] = fr["name"]
                break


_ADDRESS_MAP_CACHE: Dict[str, Any] = {"mtime": 0.0, "data": {}}

_SCREEN_DETECT_HINTS = [
    ("upload", re.compile(r"(?:thư\s*viện|giáo\s*trình|bước\s*1|tải\s*lên|upload)", re.IGNORECASE)),
    ("generate", re.compile(r"(?:sinh\s*đề|bước\s*2|ma\s*trận|bloom|cấu\s*hình\s*đề)", re.IGNORECASE)),
    ("review", re.compile(r"(?:duyệt\s*đề|duyệt\s*câu|đối\s*soát|chỉnh\s*sửa\s*câu|bước\s*3)", re.IGNORECASE)),
    ("bank", re.compile(r"(?:ngân\s*hàng\s*đề|bước\s*4|xuất\s*đề|trộn\s*mã|mã\s*đề|kho\s*đề)", re.IGNORECASE)),
    ("forum", re.compile(r"(?:diễn\s*đàn|forum|bài\s*đăng|bài\s*viết|bình\s*luận)", re.IGNORECASE)),
    ("qgroup", re.compile(r"(?:q-?group|hội\s*nhóm|tin\s*nhắn|bạn\s*bè|kết\s*bạn|huddle)", re.IGNORECASE)),
    ("support", re.compile(r"(?:hỗ\s*trợ|\bsupport\b|ticket|phiếu|faq)", re.IGNORECASE)),
    ("*", re.compile(r"(?:gói\s*cước|bảng\s*giá|pricing|billing|thanh\s*toán|hồ\s*sơ|avatar|tài\s*khoản|hiệu\s*ứng)", re.IGNORECASE)),
]


def _get_address_map_cached() -> Dict[str, Any]:
    """Đọc src/config/quantaUIAddressMap.json với cache tự làm mới theo mtime file."""
    if not os.path.exists(ADDRESS_MAP_PATH):
        return {}
    try:
        mtime = os.path.getmtime(ADDRESS_MAP_PATH)
        if mtime != _ADDRESS_MAP_CACHE["mtime"] or not _ADDRESS_MAP_CACHE["data"]:
            with open(ADDRESS_MAP_PATH, "r", encoding="utf-8") as f:
                _ADDRESS_MAP_CACHE["data"] = json.load(f) or {}
                _ADDRESS_MAP_CACHE["mtime"] = mtime
        return _ADDRESS_MAP_CACHE["data"]
    except Exception:
        return {}


def get_screen_ui_manifest(screen: str, message: str = "") -> str:
    """Trích xuất tự động toàn bộ địa chỉ UI thuộc màn hình hiện tại/mục tiêu cho Gemini."""
    amap = _get_address_map_cached()
    zones = amap.get("zones") or {}
    elements = amap.get("elements") or {}
    if not zones or not elements:
        return ""

    cur_screen = screen or "dashboard"
    target_screens: List[str] = [cur_screen]
    for scr, pat in _SCREEN_DETECT_HINTS:
        if scr not in target_screens and pat.search(message or ""):
            target_screens.append(scr)

    selected_non_global = set(target_screens[:3])
    msg_tokens = [t for t in _tokens(message or "") if len(t) >= 2]

    primary_entries: List[tuple] = []
    global_entries: List[tuple] = []
    for idx, (eid, edef) in enumerate(elements.items()):
        ezone = edef.get("zone") or ""
        etype = edef.get("type") or "button"
        if etype == "heading" or ezone.startswith("copilot.") or ezone == "lightbox.modal":
            continue
        zdef = zones.get(ezone) or {}
        zscreen = zdef.get("screen") or ""
        elabel = str(edef.get("label") or "").strip()
        mode_tag = f"|{edef['inputMode']}" if edef.get("inputMode") else ""
        line = f"  * {eid} [{etype}{mode_tag} @ {ezone}]: {elabel}"

        haystack = _strip_accents(f"{eid} {ezone} {elabel}")
        score = sum(1 for tok in msg_tokens if tok in haystack)

        if zscreen in selected_non_global:
            primary_entries.append((score, 0 if zscreen == cur_screen else 1, idx, line))
        elif zscreen == "*":
            is_core_nav = eid.startswith(("nav-", "topheader-", "sidebar-", "billing-", "pricing-", "profile-"))
            global_entries.append((score, 0 if is_core_nav else 1, idx, line))

    if len(primary_entries) > 220:
        primary_entries.sort(key=lambda item: (-item[0], item[1], item[2]))
    else:
        primary_entries.sort(key=lambda item: (item[1], item[2]))

    global_entries.sort(key=lambda item: (-item[0], item[1], item[2]))

    selected_primary = [item[3] for item in primary_entries[:220]]
    selected_global = [item[3] for item in global_entries[:40]]
    combined = selected_primary + selected_global
    if not combined:
        return ""

    shown_screens = sorted(selected_non_global | ({"*"} if selected_global else set()))
    header = (
        f"TẦNG 2 — ĐỊA CHỈ UI CHI TIẾT ĐÃ NẠP SẴN ({', '.join(shown_screens)}) — "
        "Dùng chính xác mã ID ở đầu dòng vào `targetName` khi gọi `execute_virtual_hands` (`click`/`type`/`set_value`/`select_item`):"
    )
    body = "\n".join(combined)
    omitted = (len(primary_entries) - len(selected_primary)) + (len(global_entries) - len(selected_global))
    if omitted > 0:
        body += f"\n  ... (còn {omitted} phần tử global/ít liên quan khác — gọi `lookup_ui_addresses` nếu cần tìm)"
    return f"{header}\n{body}"


def get_system_zone_map_summary(allowed_screens: Optional[set] = None) -> str:
    """Tầng 1 Bản đồ hệ thống: Sơ đồ cây screens -> zones -> openTriggerId (hỗ trợ cắt gọn theo miền Router)."""
    amap = _get_address_map_cached()
    zones = amap.get("zones") or {}
    if not zones:
        return ""

    filter_set = ({str(s).lower() for s in allowed_screens if s} | {"*"}) if allowed_screens else None
    by_screen: Dict[str, List[str]] = {}
    total_zones = 0
    omitted_screens = 0
    seen_omitted: set = set()
    for zid, zdef in zones.items():
        if zid.startswith("copilot.") or zid == "lightbox.modal":
            continue
        scr = str(zdef.get("screen") or "*")
        if filter_set is not None and scr.lower() not in filter_set:
            if scr not in seen_omitted:
                seen_omitted.add(scr)
                omitted_screens += 1
            continue
        total_zones += 1
        parent = zdef.get("parentZone") or ""
        trig = zdef.get("openTriggerId") or ""
        zlabel = str(zdef.get("label") or "").strip()
        meta_parts: List[str] = []
        if parent:
            meta_parts.append(f"in:{parent}")
        if trig:
            meta_parts.append(f"via:{trig}")
        meta = f"({','.join(meta_parts)})" if meta_parts else ""
        if len(zlabel) > 22:
            zlabel = zlabel[:19].rstrip() + "..."
        desc = f":{zlabel}" if zlabel and not meta else ""
        by_screen.setdefault(scr, []).append(f"{zid}{meta}{desc}")

    scope_note = f", đang lọc {len(by_screen)} màn hình trọng tâm" if omitted_screens > 0 else ""
    lines = [
        f"TẦNG 1 — BẢN ĐỒ ĐƯỜNG ĐI ({len(by_screen)} màn hình, {total_zones} zones{scope_note} — gọi `lookup_ui_addresses(query, screen)` nếu cần tìm nút ở màn khác):"
    ]
    preferred_order = ["dashboard", "upload", "generate", "review", "bank", "qgroup", "forum", "support", "*", "login", "register"]
    ordered_screens = [s for s in preferred_order if s in by_screen] + [s for s in sorted(by_screen) if s not in preferred_order]
    for scr in ordered_screens:
        lines.append(f"  [{scr}] " + " | ".join(by_screen[scr]))
    return "\n".join(lines)


def _format_ui_element_entry(eid: str, edef: Dict[str, Any], zdef: Dict[str, Any], zscreen: str) -> Dict[str, Any]:
    return {
        "id": eid,
        "screen": zscreen,
        "zone": str(edef.get("zone") or ""),
        "parentZone": zdef.get("parentZone"),
        "openTriggerId": zdef.get("openTriggerId"),
        "type": str(edef.get("type") or "button"),
        "inputMode": edef.get("inputMode"),
        "label": str(edef.get("label") or "").strip(),
    }


_UI_KEYWORD_STOPWORDS = {
    "cua", "va", "voi", "cho", "trong", "ngoai", "khi", "de", "nay", "do", "toi", "minh",
    "anh", "chi", "em", "thay", "co", "cac", "nhung", "dang", "da", "vua", "hien", "tu",
    "ra", "vao", "len", "xuong", "lai", "hay", "thi", "la", "co", "khong", "duoc", "bam",
    "nhan", "nut", "o", "cai", "muc", "giup", "truoc", "day", "nay", "nhe", "a", "nhu",
}


def lookup_ui_addresses(query: str = "", screen: str = "", limit: int = 30) -> Dict[str, Any]:
    """Tầng 2 Kính lúp Hybrid (multilingual-e5-small Vector + Keyword Synonym Fusion) trên quantaUIAddressMap.json."""
    amap = _get_address_map_cached()
    zones = amap.get("zones") or {}
    elements = amap.get("elements") or {}
    q = (query or "").strip()
    scr_filter = (screen or "").strip().lower()
    cap = min(50, max(1, int(limit or 30)))
    raw_q_tokens = expand_ui_search_tokens(q)
    q_tokens = [t for t in raw_q_tokens if t not in _UI_KEYWORD_STOPWORDS] or raw_q_tokens
    q_norm = _strip_accents(q)

    valid_entries: Dict[str, tuple] = {}
    kw_scores: Dict[str, float] = {}

    for idx, (eid, edef) in enumerate(elements.items()):
        ezone = str(edef.get("zone") or "")
        etype = str(edef.get("type") or "button")
        if etype == "heading" or ezone.startswith("copilot.") or ezone == "lightbox.modal":
            continue
        zdef = zones.get(ezone) or {}
        zscreen = str(zdef.get("screen") or "")
        if scr_filter and zscreen.lower() != scr_filter:
            continue

        valid_entries[eid] = (idx, edef, zdef, zscreen)
        if not q_tokens:
            kw_scores[eid] = 1.0
            continue

        elabel = str(edef.get("label") or "").strip()
        hay_id = _strip_accents(eid)
        hay_zone = _strip_accents(ezone)
        hay_label = _strip_accents(elabel)
        hay_all = f"{hay_id} {hay_zone} {_strip_accents(zscreen)} {hay_label}"

        hit_count = sum(1 for t in q_tokens if t in hay_all)
        if hit_count > 0:
            cov = hit_count / max(1, len(q_tokens))
            bonus = 0.25 if (q_norm and (q_norm in hay_label or q_norm in hay_id)) else 0.0
            kw_scores[eid] = min(1.0, cov * 0.85 + bonus)

    vec_scores: Dict[str, float] = {}
    if len(q) >= 2:
        try:
            vec_res = query_system_knowledge_sync(
                q,
                top_k=max(20, min(30, cap * 2)),
                screen=scr_filter or None,
                doc_type="ui_element",
                timeout_sec=0.55,
            )
            for item in (vec_res.get("contexts") or []):
                if item.get("docType") != "ui_element":
                    continue
                eid = str(item.get("elementId") or "").strip()
                if eid in valid_entries:
                    vec_scores[eid] = max(vec_scores.get(eid, 0.0), float(item.get("relevanceScore") or 0.0) / 100.0)
        except Exception:
            vec_scores = {}

    candidate_ids = set(kw_scores.keys()) | set(vec_scores.keys()) if q else set(valid_entries.keys())
    matches: List[tuple] = []

    for eid in candidate_ids:
        entry = valid_entries.get(eid)
        if not entry:
            continue
        idx, edef, zdef, zscreen = entry
        if not q:
            combined = 1.0
        elif vec_scores:
            v_raw = vec_scores.get(eid, 0.0)
            v = max(0.0, min(1.0, (v_raw - 0.50) / 0.45)) if v_raw > 0.0 else 0.0
            k = kw_scores.get(eid, 0.0)
            if v > 0.0 and k > 0.0:
                combined = 0.50 * v + 0.50 * k + 0.15
            elif k > 0.0:
                combined = 0.58 * k
            else:
                combined = 0.78 * v
        else:
            combined = kw_scores.get(eid, 0.0)

        matches.append((-combined, idx, _format_ui_element_entry(eid, edef, zdef, zscreen)))

    matches.sort(key=lambda x: (x[0], x[1]))
    results = [item[2] for item in matches[:cap]]
    return {
        "query": q,
        "screen": scr_filter or None,
        "searchMode": "hybrid_e5_keyword" if vec_scores else "keyword_fallback",
        "vectorMatches": len(vec_scores),
        "totalMatches": len(matches),
        "returnedCount": len(results),
        "elements": results,
    }


_DETAILED_TIER2_UI_RE = re.compile(
    r"(?:bấm|nhấn|click|gõ|nhập|điền|chọn\s*(?:nút|ô|tab|dropdown|slider|mục|giá\s*trị)|"
    r"\b(?:nút|ô\s*nhập|tab|checkbox|slider|dropdown|popup|modal|combobox|menu)\b|"
    r"đổi\s*(?:tên|avatar|ảnh|chế\s*độ|tab|màu)|tắt|bật|kéo\s*thanh|xem\s*(?:lịch\s*sử|chi\s*tiết|trang)|"
    r"cấu\s*hình|điều\s*khiển|chỉnh\s*(?:lại|sửa|tỉ\s*lệ|bloom)|\[QUANTA_INCIDENT_RECOVERY\])",
    re.IGNORECASE,
)


def _needs_detailed_tier2_manifest(message: str) -> bool:
    """Chỉ nạp bảng địa chỉ 220+ nút TẦNG 2 khi câu lệnh liên quan thao tác UI chi tiết."""
    return bool(_DETAILED_TIER2_UI_RE.search(message or ""))


def build_proactive_ui_context(
    message: str,
    ctx: Dict[str, Any],
    history: Optional[List[Dict[str, Any]]] = None,
    allowed_screens: Optional[set] = None,
) -> str:
    """Dọn sẵn tình báo hệ thống (0 token thừa) đưa vào System Instruction cho Gemini."""
    screen = str(ctx.get("currentScreen") or "dashboard")
    user_email = str(ctx.get("userEmail") or "").strip().lower()
    sections: List[str] = []

    zone_map = get_system_zone_map_summary(allowed_screens=allowed_screens)
    if zone_map:
        sections.append(zone_map)

    if _needs_detailed_tier2_manifest(message):
        ui_manifest = get_screen_ui_manifest(screen, message)
        if ui_manifest:
            sections.append(ui_manifest)
    else:
        sections.append(
            "TẦNG 2 — ĐỊA CHỈ UI CHI TIẾT: Đang ở chế độ tiết kiệm token; gọi `lookup_ui_addresses(query, screen)` "
            "hoặc `search_system_knowledge(query, screen)` nếu cần kiểm tra nút/chức năng thật."
        )

    sys_rag_block = format_system_knowledge_prefetch(message, screen=screen, limit=3)
    if sys_rag_block:
        sections.append(sys_rag_block)

    ui_snap = ctx.get("uiSnapshot") if isinstance(ctx.get("uiSnapshot"), dict) else {}
    snap_glob = ui_snap.get("global") if isinstance(ui_snap.get("global"), dict) else {}

    if re.search(r"\b(?:qti|lms|canvas|moodle)\b|xuất\s*gói", message or "", re.IGNORECASE):
        flags = snap_glob.get("featureFlags") if isinstance(snap_glob.get("featureFlags"), dict) else _get_system_feature_flags()
        qti_flag = flags.get("qti_export_enabled")
        qti_enabled_str = "ĐANG TẠM BẢO TRÌ (tắt bởi Admin)" if qti_flag is False else "ĐANG BẬT BÌNH THƯỜNG"
        total_qs_ui = snap_glob.get("totalQuestions")
        plan_tier = "UNKNOWN"
        allow_qti = True
        if user_email and _has_backing_store(AUTH_DB_PATH):
            u_rows = _broker_db_query(AUTH_DB_PATH, "SELECT plan_tier FROM users WHERE LOWER(email) = ? LIMIT 1", (user_email,))
            if u_rows and u_rows[0].get("plan_tier"):
                plan_tier = str(u_rows[0]["plan_tier"]).upper()
                if _has_backing_store(PAYMENT_DB_PATH):
                    p_rows = _broker_db_query(PAYMENT_DB_PATH, "SELECT allow_qti_export FROM plans WHERE UPPER(code) = ? LIMIT 1", (plan_tier,))
                    if p_rows and p_rows[0].get("allow_qti_export") is not None:
                        allow_qti = bool(p_rows[0]["allow_qti_export"])
        sections.append(
            "TRẠNG THÁI THẬT XUẤT GÓI LMS (QTI 2.1) TỪ HỆ THỐNG (0-TOKEN):\n"
            f"  * Cờ hệ thống `qti_export_enabled`: {qti_enabled_str}\n"
            f"  * Gói cước tài khoản ({plan_tier}): {'Được phép xuất QTI 2.1' if allow_qti else 'Bị giới hạn theo gói cước'}\n"
            f"  * Số câu hỏi hiện đang nạp trên Bước 4 (UI): {total_qs_ui if isinstance(total_qs_ui, int) else 'chưa rõ (nếu = 0 thì nút Xuất Gói LMS sẽ tự disable tới khi nạp đề/câu hỏi)'}\n"
            "  * Quy tắc chuẩn: Hệ thống hỗ trợ xuất IMS QTI 2.1 (.zip). TUYỆT ĐỐI KHÔNG tự bịa lỗi 'nâng cấp QTI v2.2' hay 'bug đang chờ vá' nếu các cờ trên đều đang bật bình thường!"
        )

    if re.search(r"gói\s*cước|hạn\s*mức|\bquota\b|bao\s*nhiêu\s*(?:token|câu)|còn\s*lại\s*trong\s*tháng", message or "", re.IGNORECASE):
        sections.append(
            "CHỈ DẪN BẮT BUỘC VỀ GÓI CƯỚC & QUOTA: Câu hỏi đang hỏi gói cước / hạn mức / token hoặc câu hỏi còn lại — "
            "BẮT BUỘC gọi `get_user_plan_and_quota()`, TUYỆT ĐỐI KHÔNG gọi nhầm `get_my_support_tickets()`."
        )

    need_qgroup = screen == "qgroup" or bool(_QGROUP_INTENT_RE.search(message or "")) or bool(_CONFIRM_SHORT_RE.match(message or ""))
    need_forum = screen == "forum" or bool(_FORUM_INTENT_RE.search(message or ""))

    if need_qgroup and user_email:
        ent = get_user_qgroup_entities(user_email)
        recent_fr = ctx.get("_recentQGroupFriend") or infer_recent_friend_from_history(user_email, history)
        if recent_fr:
            ctx["_recentQGroupFriend"] = recent_fr
            sections.append(
                "NGỮ CẢNH ĐỐI TƯỢNG Q-GROUP VỪA TƯƠNG TÁC GẦN NHẤT:\n"
                f"  * {recent_fr['name']} (email: {recent_fr['email']}, targetId: {recent_fr['id']})\n"
                "  -> Nếu Thầy vừa nhắn/chọn người này và gọi tiếp (nhắn tin, gọi Huddle, chia sẻ), dùng luôn đối tượng này.\n"
                "  -> Nếu Thầy ra lệnh HỦY KẾT BẠN bằng tên ngắn mơ hồ (vd 'xóa kết bạn với Hiệu'), hỏi XÁC NHẬN NGẮN 1 CÂU: "
                f"'Có phải Thầy muốn hủy kết bạn với Thầy {recent_fr['name']} ({recent_fr['email']}) vừa nhắn tin không ạ?'."
            )
        if ent["friends"]:
            fr_lines = [
                f"  * {f['name']} (email: {f['email']}, targetId: {f['id']})"
                for f in ent["friends"][:25]
            ]
            sections.append(f"DANH SÁCH BẠN BÈ Q-GROUP ĐANG KẾT NỐI (tổng {len(ent['friends'])} bạn bè):\n" + "\n".join(fr_lines))
        if ent["channels"]:
            ch_lines = [
                f"  * {c['name']} (targetId: {c['id']}, {'Trưởng nhóm' if c['isOwner'] else 'Thành viên'})"
                for c in ent["channels"][:20]
            ]
            sections.append(f"DANH SÁCH NHÓM CHUYÊN MÔN Q-GROUP (tổng {len(ent['channels'])} nhóm):\n" + "\n".join(ch_lines))
        reqs = get_user_friend_and_group_requests(user_email, direction="incoming", include_processed=False)
        if reqs["incomingFriendRequests"]:
            fr_req_lines = [
                f"  * [requestId={r['id']}] {r['senderTitle']} {r['senderName']} ({r['senderEmail']})".strip()
                for r in reqs["incomingFriendRequests"][:8]
            ]
            sections.append("LỜI MỜI KẾT BẠN ĐANG CHỜ DUYỆT:\n" + "\n".join(fr_req_lines))
        if reqs["incomingGroupInvitations"]:
            inv_lines = [
                f"  * [inviteId={i['id']}] Nhóm '{i['groupName']}' (từ {i['inviterName']})"
                for i in reqs["incomingGroupInvitations"][:8]
            ]
            sections.append("LỜI MỜI VÀO NHÓM Q-GROUP ĐANG CHỜ:\n" + "\n".join(inv_lines))

    if need_forum:
        posts = get_recent_forum_posts(limit=6)
        if posts:
            p_lines = [
                f"  * [postId={p['id']}] \"{p['title']}\" (tác giả: {p['authorName']}, likes={p['likes']}, comments={p['commentsCount']}) | trích: {p['contentPreview'][:100]}"
                for p in posts
            ]
            sections.append("BÀI VIẾT DIỄN ĐÀN MỚI NHẤT:\n" + "\n".join(p_lines))

    return "\n\n".join(sections)


def _get_system_feature_flags() -> Dict[str, Any]:
    """Đọc trạng thái bật/tắt (bảo trì) của các phân hệ từ admin.db -> admin_configs."""
    try:
        rows = _broker_db_query(
            ADMIN_DB_PATH,
            "SELECT value FROM admin_configs WHERE key = 'system_master_config' LIMIT 1",
        )
        if rows and rows[0].get("value"):
            raw = rows[0]["value"]
            parsed = json.loads(raw) if isinstance(raw, str) else raw
            if isinstance(parsed, dict):
                flags = parsed.get("feature_flags")
                return flags if isinstance(flags, dict) else {}
    except Exception:
        pass
    return {}


def validate_virtual_hands_call(
    action_type: str,
    target_name: str,
    payload: Dict[str, Any],
    user_message: str,
    ctx: Dict[str, Any],
    target_screen: str = "",
) -> Optional[Dict[str, Any]]:
    """
    Chốt chặn an toàn 0-token trước khi phát lệnh Bàn tay ảo xuống trình duyệt:
    - Chặn nếu phân hệ đích đang BẢO TRÌ (forum_enabled / qgroup_enabled / payments_enabled = False).
    - Chặn nhầm post_forum khi user yêu cầu chỉnh sửa bài cũ.
    - Tiền kiểm tồn tại & điều kiện hợp lệ của đối tượng đích (unfriend, send_friend_request, Q-Group, Forum, Docs, Exam).
    """
    user_email = str(ctx.get("userEmail") or "").strip().lower()
    user_role = str(ctx.get("userRole") or "").strip().lower()
    t_screen = (target_screen or "").strip().lower()

    # 0. Tiền kiểm trạng thái Bảo trì phân hệ (ưu tiên snapshot real-time từ Frontend, fallback admin.db)
    if user_role != "admin":
        ui_snap = ctx.get("uiSnapshot") if isinstance(ctx.get("uiSnapshot"), dict) else {}
        snap_global = ui_snap.get("global") if isinstance(ui_snap, dict) and isinstance(ui_snap.get("global"), dict) else {}
        flags = snap_global.get("featureFlags") if isinstance(snap_global.get("featureFlags"), dict) else _get_system_feature_flags()
        is_forum_act = t_screen == "forum" or action_type in (
            "post_forum", "edit_post", "delete_post", "like_comment_post", "delete_forum_comment", "share_post"
        )
        is_qgroup_act = t_screen == "qgroup" or action_type in (
            "unfriend", "send_qgroup_message", "send_qgroup_exam", "broadcast_qgroup_message", "send_friend_request",
            "respond_friend_request", "create_qgroup", "leave_group", "call_huddle", "record_voice"
        )
        is_payment_act = action_type in ("open_pricing",)
        is_qti_act = (
            "qti" in action_type.lower()
            or "qti" in str(target_name or "").lower()
            or (
                action_type == "manage_question_bank"
                and str((payload or {}).get("format") or "").strip().lower() in ("qti", "zip")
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

    ui_target_err = validate_low_level_ui_target(
        action_type=action_type,
        target_name=target_name,
        payload=payload,
        amap=_get_address_map_cached(),
        lookup_fn=lookup_ui_addresses,
    )
    if ui_target_err:
        return ui_target_err

    if action_type == "post_forum" and _EDIT_INTENT_RE.search(user_message or ""):
        return {
            "error": "INTENT_MISMATCH_EDIT_NOT_NEW",
            "hint": (
                "Người dùng yêu cầu CHỈNH SỬA / BỔ SUNG bài viết hiện có, KHÔNG phải đăng bài mới! "
                "Hãy gọi `execute_virtual_hands(actionType='edit_post', targetScreen='forum', payload={'postId': '...', 'mode': 'append', 'content': 'chỉ đoạn nội dung cần nối thêm'})`."
            ),
        }

    if action_type == "unfriend" and user_email:
        _normalize_qgroup_target_payload(user_email, action_type, payload)
        recent_fr = ctx.get("_recentQGroupFriend")
        is_explicit_confirm = bool(_CONFIRM_SHORT_RE.match(user_message or ""))
        extracted_kw = _extract_person_keyword(user_message)
        query = str(extracted_kw or payload.get("targetName") or target_name or user_message or "").strip()

        if is_explicit_confirm and recent_fr:
            payload["targetId"] = recent_fr["id"]
            payload["targetEmail"] = recent_fr["email"]
            payload["targetName"] = recent_fr["name"]
        elif query:
            matches = find_matching_friends(user_email, query)
            if len(matches) >= 2:
                # Chỉ chặn xác nhận nếu câu hiện tại không ghi rõ họ tên đầy đủ hoặc email của 1 người
                norm_msg = _strip_accents(user_message or "")
                exact_in_msg = [
                    m for m in matches
                    if (_strip_accents(m["email"]) in norm_msg) or (_strip_accents(m["name"]) in norm_msg)
                ]
                if len(exact_in_msg) == 1:
                    payload["targetId"] = exact_in_msg[0]["id"]
                    payload["targetEmail"] = exact_in_msg[0]["email"]
                    payload["targetName"] = exact_in_msg[0]["name"]
                elif recent_fr and any(m["id"] == recent_fr["id"] for m in matches):
                    return {
                        "error": "AMBIGUOUS_FRIEND_TARGET",
                        "matches": matches,
                        "recentMatch": recent_fr,
                        "hint": (
                            f"Thầy vừa tương tác với {recent_fr['name']} ({recent_fr['email']}), nhưng danh bạ có {len(matches)} bạn trùng '{query}'. "
                            f"Với thao tác HỦY KẾT BẠN, KHÔNG hỏi danh sách 1-2 dài dòng mà CHỈ hỏi xác nhận gọn 1 câu: "
                            f"'Có phải Thầy muốn hủy kết bạn với Thầy {recent_fr['name']} ({recent_fr['email']}) vừa nhắn tin không ạ?'"
                        ),
                    }
                elif not (payload.get("targetId") or payload.get("targetEmail")):
                    cand_desc = "; ".join(f"{m['name']} ({m['email']}, targetId={m['id']})" for m in matches)
                    return {
                        "error": "AMBIGUOUS_FRIEND_TARGET",
                        "matches": matches,
                        "hint": (
                            f"Đang có {len(matches)} bạn bè khớp từ khóa '{query}': {cand_desc}. "
                            "KHÔNG ĐƯỢC tự ý hủy kết bạn bừa! Hãy hỏi lại Thầy muốn hủy kết bạn với ai trong danh sách trên (nêu rõ họ tên & email) rồi chờ Thầy xác nhận."
                        ),
                    }
            elif len(matches) == 1:
                payload["targetId"] = matches[0]["id"]
                payload["targetEmail"] = matches[0]["email"]
                payload["targetName"] = matches[0]["name"]
            else:
                all_friends = get_user_qgroup_entities(user_email).get("friends") or []
                sample_names = ", ".join(f"{f['name']} ({f['email']})" for f in all_friends[:6]) or "danh bạ đang trống"
                return {
                    "error": "FRIEND_NOT_FOUND",
                    "targetQuery": query,
                    "friendsCount": len(all_friends),
                    "hint": (
                        f"KHÔNG TÌM THẤY bạn bè nào khớp '{query}' trong danh bạ Q-Group của Thầy/Cô "
                        f"(tức là CHƯA KẾT BẠN với người này!). Danh sách bạn hiện có ({len(all_friends)}): {sample_names}. "
                        "BẮT BUỘC báo trung thực với Thầy/Cô là chưa kết bạn với người này nên không thể hủy kết bạn; TUYỆT ĐỐI KHÔNG nói đã hủy thành công."
                    ),
                }
        elif not payload.get("targetId") and not payload.get("targetEmail"):
            return {
                "error": "MISSING_FRIEND_TARGET",
                "hint": "Chưa xác định được tên hoặc email người cần hủy kết bạn. Hãy hỏi rõ Thầy/Cô.",
            }
        elif payload.get("targetId"):
            all_friends = get_user_qgroup_entities(user_email).get("friends") or []
            if not any(f["id"] == payload["targetId"] for f in all_friends):
                return {
                    "error": "FRIEND_NOT_FOUND",
                    "targetId": payload["targetId"],
                    "hint": "targetId bạn bè không tồn tại trong danh bạ Q-Group hiện tại của Thầy/Cô. Hãy kiểm tra lại bằng `lookup_qgroup_contacts` và báo trung thực.",
                }

    if action_type in ("call_huddle", "record_voice", "share_post", "send_qgroup_message", "send_qgroup_exam") and user_email:
        _normalize_qgroup_target_payload(user_email, action_type, payload)
        recent_fr = ctx.get("_recentQGroupFriend")
        id_key = "recipientId" if action_type == "share_post" else "targetId"
        email_key = "recipientEmail" if action_type == "share_post" else "targetEmail"
        name_key = "recipientName" if action_type == "share_post" else "targetName"
        q_name = str(payload.get(name_key) or target_name or _extract_person_keyword(user_message) or "").strip()
        has_id = bool(payload.get(id_key) or payload.get(email_key))
        if has_id and payload.get(id_key):
            ent = get_user_qgroup_entities(user_email)
            valid_ids = {f["id"] for f in (ent.get("friends") or [])} | {c["id"] for c in (ent.get("channels") or [])}
            if payload[id_key] not in valid_ids:
                return {
                    "error": "QGROUP_TARGET_NOT_FOUND",
                    "targetId": payload[id_key],
                    "hint": "Đối tượng đích (bạn bè hoặc nhóm Q-Group) không tồn tại trong tài khoản của Thầy/Cô. Hãy báo trung thực và dùng `lookup_qgroup_contacts` kiểm tra lại.",
                }
        if not has_id and (not q_name or re.search(r"(?:bạn\s*(?:bè)?\s*gần\s*nhất|người\s*(?:nhắn\s*)?gần\s*nhất|gần\s*đây\s*nhất)", q_name or user_message or "", re.IGNORECASE)):
            ent_all = get_user_qgroup_entities(user_email)
            chosen_friend = recent_fr or ((ent_all.get("friends") or [None])[0])
            if chosen_friend:
                payload[id_key] = chosen_friend["id"]
                payload[email_key] = chosen_friend["email"]
                payload[name_key] = chosen_friend["name"]
                has_id = True
        if not has_id and q_name:
            matches = find_matching_friends(user_email, q_name)
            if len(matches) >= 2:
                # Nếu người vừa chọn ở lượt trước nằm trong danh sách khớp, ưu tiên dùng luôn khỏi hỏi lại 1-2
                if recent_fr and any(m["id"] == recent_fr["id"] for m in matches):
                    payload[id_key] = recent_fr["id"]
                    payload[email_key] = recent_fr["email"]
                    payload[name_key] = recent_fr["name"]
                else:
                    cand_desc = "; ".join(f"{m['name']} ({m['email']}, targetId={m['id']})" for m in matches)
                    return {
                        "error": "AMBIGUOUS_FRIEND_TARGET",
                        "matches": matches,
                        "hint": (
                            f"Đang có {len(matches)} bạn bè khớp '{q_name}': {cand_desc}. "
                            "Hãy hỏi lại Thầy muốn chọn ai trong danh sách trên (nêu rõ họ tên & email) rồi chờ Thầy xác nhận."
                        ),
                    }
            elif len(matches) == 1:
                payload[id_key] = matches[0]["id"]
                payload[email_key] = matches[0]["email"]
                payload[name_key] = matches[0]["name"]
            elif action_type in ("send_qgroup_message", "call_huddle"):
                ch_matches = find_matching_channels(user_email, q_name)
                if len(ch_matches) >= 2:
                    cand_desc = "; ".join(f"{c['name']} (targetId={c['id']})" for c in ch_matches)
                    return {
                        "error": "AMBIGUOUS_GROUP_TARGET",
                        "matches": ch_matches,
                        "hint": f"Đang có {len(ch_matches)} nhóm khớp '{q_name}': {cand_desc}. Hãy hỏi lại Thầy muốn chọn nhóm nào.",
                    }
                if len(ch_matches) == 1:
                    payload["targetId"] = ch_matches[0]["id"]
                    payload["groupName"] = ch_matches[0]["name"]
                    payload["targetName"] = ch_matches[0]["name"]
                elif not re.search(r"(?:tất\s*cả|toàn\s*bộ|mọi\s*nhóm|các\s*nhóm)", q_name.lower()):
                    ent = get_user_qgroup_entities(user_email)
                    friends_sample = ", ".join(f["name"] for f in (ent.get("friends") or [])[:5]) or "chưa có bạn"
                    channels_sample = ", ".join(c["name"] for c in (ent.get("channels") or [])[:5]) or "chưa có nhóm"
                    return {
                        "error": "QGROUP_TARGET_NOT_FOUND",
                        "targetQuery": q_name,
                        "hint": (
                            f"Không tìm thấy bạn bè hoặc nhóm Q-Group nào khớp '{q_name}'. "
                            f"Hiện có bạn bè: [{friends_sample}]; nhóm: [{channels_sample}]. "
                            "Hãy báo trung thực là chưa kết bạn / chưa có nhóm này, gợi ý mở rộng tìm kiếm hoặc kết bạn mới nếu cần."
                        ),
                    }
            elif action_type == "share_post":
                ent = get_user_qgroup_entities(user_email)
                friends_sample = ", ".join(f["name"] for f in (ent.get("friends") or [])[:5]) or "danh bạ đang trống"
                return {
                    "error": "FRIEND_NOT_FOUND",
                    "targetQuery": q_name,
                    "hint": (
                        f"Không tìm thấy đồng nghiệp '{q_name}' trong danh bạ Q-Group để chia sẻ bài viết. "
                        f"Danh sách bạn hiện có: {friends_sample}. Hãy báo trung thực cho Thầy/Cô."
                    ),
                }

    if action_type == "broadcast_qgroup_message":
        msg_text = str(payload.get("message") or payload.get("text") or payload.get("content") or "").strip()
        if not msg_text:
            return {
                "error": "MISSING_MESSAGE_CONTENT",
                "hint": "Thiếu nội dung tin nhắn (`payload.message`). Hãy điền rõ nội dung tin nhắn hoặc hỏi lại Thầy.",
            }
        scope = str(payload.get("scope") or "all").strip().lower()
        if scope not in ("all", "all_friends", "all_groups"):
            payload["scope"] = "all"

    if action_type == "send_qgroup_message":
        msg_text = str(payload.get("message") or payload.get("text") or payload.get("content") or "").strip()
        if not msg_text:
            return {
                "error": "MISSING_MESSAGE_CONTENT",
                "hint": "Thiếu nội dung tin nhắn (`payload.message` hoặc `payload.text`). Hãy điền rõ nội dung tin nhắn hoặc hỏi lại Thầy.",
            }
        raw_target_check = str(payload.get("targetName") or target_name or "").strip().lower()
        if not payload.get("targetId") and not payload.get("scope") and re.search(r"(?:tất\s*cả|toàn\s*bộ|mọi\s*nhóm|các\s*nhóm|mọi\s*người)", raw_target_check):
            return {
                "error": "BATCH_SPLIT_REQUIRED",
                "hint": "Để nhắn cho toàn bộ bạn bè/nhóm, hãy gọi `execute_virtual_hands(actionType='broadcast_qgroup_message', targetScreen='qgroup', payload={'scope': 'all', 'message': '...'})` hoặc tách riêng từng `targetId`!",
            }

    if action_type == "send_friend_request":
        req_email = str(payload.get("targetEmail") or "").strip().lower()
        req_name = str(payload.get("targetName") or target_name or "").strip()
        if not (req_email or req_name):
            return {
                "error": "MISSING_FRIEND_TARGET",
                "hint": "Thiếu email hoặc tên đồng nghiệp cần gửi lời mời kết bạn (`payload.targetEmail` hoặc `payload.targetName`).",
            }
        if req_email and user_email and req_email == user_email:
            return {
                "error": "SELF_FRIEND_REQUEST",
                "hint": "Không thể tự gửi lời mời kết bạn cho chính mình. Hãy báo thẳng cho Thầy/Cô.",
            }
        if user_email:
            # 1. Kiểm tra đã là bạn bè chưa
            q_match = req_email or req_name
            already_friends = find_matching_friends(user_email, q_match)
            exact_friend = next(
                (
                    f for f in already_friends
                    if (req_email and f["email"].lower() == req_email)
                    or (not req_email and _strip_accents(f["name"]) == _strip_accents(req_name))
                ),
                None,
            )
            if exact_friend:
                return {
                    "error": "ALREADY_FRIENDS",
                    "friend": exact_friend,
                    "hint": (
                        f"Thầy/Cô ĐÃ KẾT BẠN với {exact_friend['name']} ({exact_friend['email']}) rồi (ID phòng: {exact_friend['id']}). "
                        "Không cần gửi lời mời kết bạn nữa — hãy báo thẳng sự thật và hỏi có muốn nhắn tin luôn không."
                    ),
                }
            # 2. Kiểm tra đã gửi / đang có lời mời chờ chưa
            reqs_info = get_user_friend_and_group_requests(user_email, direction="all", include_processed=False)
            for out_r in reqs_info.get("outgoingFriendRequests") or []:
                out_email = str(out_r.get("targetEmail") or out_r.get("recipientEmail") or "").strip().lower()
                out_name = str(out_r.get("targetName") or out_r.get("recipientName") or out_email).strip()
                if (req_email and out_email == req_email) or (
                    req_name and out_name and _strip_accents(req_name) in _strip_accents(out_name)
                ):
                    return {
                        "error": "FRIEND_REQUEST_ALREADY_SENT",
                        "hint": f"Bạn đã gửi lời mời kết bạn tới {out_name} ({out_email}) trước đó rồi và đang chờ họ đồng ý.",
                    }
            for in_r in reqs_info.get("incomingFriendRequests") or []:
                if req_email and in_r["senderEmail"].lower() == req_email:
                    return {
                        "error": "INCOMING_FRIEND_REQUEST_EXISTS",
                        "requestId": in_r["id"],
                        "hint": (
                            f"{in_r['senderName']} ({in_r['senderEmail']}) ĐÃ gửi lời mời kết bạn cho bạn sẵn rồi (requestId={in_r['id']}). "
                            "Hãy hỏi Thầy/Cô có muốn bấm CHẤP NHẬN ngay không (`respond_friend_request`)."
                        ),
                    }

    if action_type == "respond_friend_request":
        decision = str(payload.get("decision") or "").strip().lower()
        if decision not in ("accept", "reject", "decline"):
            return {
                "error": "INVALID_FRIEND_REQUEST_DECISION",
                "hint": "Thiếu hoặc sai `payload.decision`. Phải là 'accept' (chấp nhận) hoặc 'reject' (từ chối).",
            }
        if user_email and not payload.get("requestId"):
            q_sender = str(payload.get("senderEmail") or payload.get("senderName") or target_name or "").strip()
            reqs = get_user_friend_and_group_requests(user_email, direction="incoming", include_processed=False)["incomingFriendRequests"]
            if q_sender:
                q_norm = _strip_accents(q_sender)
                q_tok = set(_tokens(q_sender))
                req_matches = [
                    r for r in reqs
                    if q_norm == _strip_accents(r["senderEmail"])
                    or q_norm == _strip_accents(r["senderName"])
                    or (q_tok and q_tok.issubset(set(_tokens(f"{r['senderName']} {r['senderEmail']}"))))
                ]
                if len(req_matches) >= 2:
                    cand_desc = "; ".join(f"{r['senderName']} ({r['senderEmail']}, requestId={r['id']})" for r in req_matches)
                    return {
                        "error": "AMBIGUOUS_FRIEND_TARGET",
                        "matches": req_matches,
                        "hint": f"Đang có {len(req_matches)} lời mời kết bạn khớp '{q_sender}': {cand_desc}. Hãy hỏi lại Thầy muốn chọn lời mời nào.",
                    }
                if len(req_matches) == 1:
                    payload["requestId"] = req_matches[0]["id"]
                    payload["senderEmail"] = req_matches[0]["senderEmail"]
                    payload["senderName"] = req_matches[0]["senderName"]
                else:
                    pending_list = ", ".join(f"{r['senderName']} ({r['senderEmail']})" for r in reqs[:5]) or "không có lời mời nào"
                    return {
                        "error": "FRIEND_REQUEST_NOT_FOUND",
                        "targetQuery": q_sender,
                        "hint": (
                            f"Không có lời mời kết bạn đang chờ nào từ '{q_sender}'. "
                            f"Danh sách lời mời đến hiện tại: {pending_list}. Hãy báo trung thực cho Thầy/Cô."
                        ),
                    }
            elif not reqs:
                return {
                    "error": "FRIEND_REQUEST_NOT_FOUND",
                    "hint": "Hiện tại Thầy/Cô không có lời mời kết bạn nào đang chờ xử lý. Hãy báo trung thực cho Thầy/Cô.",
                }

    if action_type in ("edit_post", "delete_post", "like_comment_post", "delete_forum_comment") and _has_backing_store(FORUM_POSTS_PATH):
        all_posts = _read_json_list(FORUM_POSTS_PATH)
        p_id = str(payload.get("postId") or payload.get("targetId") or "").strip()
        if p_id:
            found = next((p for p in all_posts if str(p.get("id") or "") == p_id), None)
            if not found:
                return {
                    "error": "POST_NOT_FOUND",
                    "postId": p_id,
                    "hint": f"Không tìm thấy bài viết Diễn đàn có ID '{p_id}'. Hãy gọi `list_forum_posts` để kiểm tra lại và báo trung thực.",
                }
            if action_type in ("edit_post", "delete_post") and user_email:
                author_email = str(found.get("authorEmail") or found.get("author_email") or "").strip().lower()
                if author_email and author_email != user_email and user_role != "admin":
                    return {
                        "error": "FORUM_PERMISSION_DENIED",
                        "hint": f"Bài viết '{found.get('title') or p_id}' thuộc về tác giả khác ({author_email}), bạn không có quyền chỉnh sửa/xóa bài này. Hãy nói rõ sự thật cho Thầy/Cô.",
                    }
            if action_type == "delete_forum_comment":
                c_id = str(payload.get("commentId") or "").strip()
                comments = [c for c in (found.get("comments") or []) if isinstance(c, dict)]
                if c_id:
                    target_c = next((c for c in comments if str(c.get("id") or "") == c_id), None)
                    if not target_c:
                        return {
                            "error": "COMMENT_NOT_FOUND",
                            "postId": p_id,
                            "commentId": c_id,
                            "hint": f"Không tìm thấy bình luận có ID '{c_id}' trong bài viết này.",
                        }
                    c_author = str(target_c.get("authorEmail") or "").strip().lower()
                    if user_email and c_author and c_author != user_email and user_role != "admin":
                        return {
                            "error": "FORUM_PERMISSION_DENIED",
                            "hint": f"Bình luận '{c_id}' thuộc về tác giả khác ({c_author}), bạn không có quyền xóa bình luận của người khác.",
                        }
                elif user_email and user_role != "admin":
                    own_comments = [c for c in comments if str(c.get("authorEmail") or "").strip().lower() == user_email]
                    if not own_comments:
                        return {
                            "error": "COMMENT_NOT_FOUND",
                            "postId": p_id,
                            "hint": "Không tìm thấy bình luận nào của Thầy/Cô trong bài viết này để xóa.",
                        }
                    payload["commentId"] = str(own_comments[-1].get("id") or "")

    if action_type == "create_qgroup":
        g_name = str(payload.get("groupName") or payload.get("name") or target_name or "").strip()
        if not g_name:
            return {
                "error": "MISSING_GROUP_NAME",
                "hint": "Thiếu tên nhóm mới (`payload.groupName`). Hãy hỏi Thầy tên nhóm muốn tạo.",
            }
        payload["groupName"] = g_name

    if action_type in ("open_document_preview", "delete_document"):
        d_id = str(payload.get("documentId") or "").strip()
        d_name = str(payload.get("documentName") or target_name or "").strip()
        if not (d_id or d_name):
            return {
                "error": "MISSING_DOCUMENT_TARGET",
                "hint": "Thiếu `documentId` hoặc `documentName`. Hãy gọi `list_documents` trước để lấy chính xác giáo trình.",
            }
        if _has_backing_store(DOCS_DB_PATH):
            try:
                user_id_ctx = str(ctx.get("userId") or "").strip().lower()
                owner_keys = {k for k in (user_id_ctx, user_email) if k and k != "guest-copilot"}
                if d_id:
                    doc_rows = _broker_db_query(DOCS_DB_PATH, "SELECT id, user_id, name, is_shared FROM documents WHERE id = ?", (d_id,))
                else:
                    doc_rows = _broker_db_query(DOCS_DB_PATH, "SELECT id, user_id, name, is_shared FROM documents WHERE LOWER(name) LIKE ? LIMIT 10", (f"%{d_name.lower()}%",))
                accessible = [
                    r for r in doc_rows
                    if bool(r.get("is_shared")) or (str(r.get("user_id") or "").strip().lower() in owner_keys)
                ]
                if not accessible:
                    return {
                        "error": "DOCUMENT_NOT_FOUND",
                        "targetQuery": d_id or d_name,
                        "hint": f"Không tìm thấy giáo trình khả dụng nào khớp '{d_id or d_name}' (hoặc là tài liệu riêng tư của giảng viên khác). Hãy gọi `list_documents` kiểm tra và báo trung thực.",
                    }
                if action_type == "delete_document":
                    own_only = [r for r in accessible if str(r.get("user_id") or "").strip().lower() in owner_keys]
                    if not own_only:
                        return {
                            "error": "DOCUMENT_PERMISSION_DENIED",
                            "hint": f"Giáo trình '{accessible[0].get('name')}' là tài liệu chia sẻ của giảng viên khác, bạn không thể xóa. Hãy nói thẳng cho Thầy/Cô biết.",
                        }
            except Exception:
                pass

    if action_type == "manage_question_bank":
        b_act = str(payload.get("bankAction") or "view").strip().lower()
        if b_act not in ("view", "export", "delete", "filter", "reshuffle"):
            return {
                "error": "INVALID_BANK_ACTION",
                "hint": "`payload.bankAction` phải là một trong: 'view', 'export', 'delete', 'filter', 'reshuffle'.",
            }
        ex_id = str(payload.get("examId") or "").strip()
        ex_title = str(payload.get("examTitle") or "").strip()
        if not ex_title and target_name:
            if not re.match(r"^(?:bước\s*\d|ngân\s*hàng|đóng\s*gói|kho\s*đề)", target_name.strip(), re.IGNORECASE):
                ex_title = target_name.strip()
        if b_act == "delete" and not (ex_id or ex_title):
            return {
                "error": "MISSING_EXAM_TARGET",
                "hint": "Thiếu `examId` hoặc `examTitle` khi xóa đề thi. Hãy gọi `list_saved_exams` trước để lấy đúng đề thi.",
            }
        if b_act in ("view", "export", "delete") and ex_id and _has_backing_store(EXAM_DB_PATH):
            try:
                ex_rows = _broker_db_query(EXAM_DB_PATH, "SELECT id, title FROM exams WHERE id = ? LIMIT 1", (ex_id,))
                if not ex_rows:
                    recent_ex = _broker_db_query(EXAM_DB_PATH, "SELECT id, title FROM exams ORDER BY created_at DESC LIMIT 5")
                    sample_ex = ", ".join(str(x.get("title") or x.get("id")) for x in recent_ex) or "chưa có đề thi nào được lưu"
                    return {
                        "error": "EXAM_NOT_FOUND",
                        "targetQuery": ex_id,
                        "hint": f"Không tìm thấy đề thi có ID '{ex_id}' trong Ngân hàng đề. Các đề hiện có: {sample_ex}. Hãy báo trung thực cho Thầy/Cô.",
                    }
            except Exception:
                pass

    if action_type == "review_workspace_action":
        r_act = str(payload.get("reviewAction") or "").strip().lower()
        if r_act not in ("approve", "reject", "approve_all", "select_question", "proceed_to_bank"):
            return {
                "error": "INVALID_REVIEW_ACTION",
                "hint": "`payload.reviewAction` phải là một trong: 'approve', 'reject', 'approve_all', 'select_question', 'proceed_to_bank'.",
            }

    if action_type == "leave_group" and user_email:
        g_name = str(payload.get("groupName") or target_name or "").strip()
        if payload.get("targetId"):
            ch_all = get_user_qgroup_entities(user_email).get("channels") or []
            if not any(c["id"] == payload["targetId"] for c in ch_all):
                return {
                    "error": "GROUP_NOT_FOUND",
                    "targetId": payload["targetId"],
                    "hint": "Bạn hiện không tham gia nhóm Q-Group có ID này nên không thể rời nhóm. Hãy báo trung thực cho Thầy/Cô.",
                }
        elif g_name:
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
            else:
                ch_all = get_user_qgroup_entities(user_email).get("channels") or []
                ch_names = ", ".join(c["name"] for c in ch_all[:6]) or "chưa tham gia nhóm nào"
                return {
                    "error": "GROUP_NOT_FOUND",
                    "targetQuery": g_name,
                    "hint": f"Thầy/Cô không tham gia nhóm Q-Group nào tên '{g_name}'. Các nhóm hiện có: {ch_names}. Hãy báo trung thực cho Thầy/Cô.",
                }

    return None
