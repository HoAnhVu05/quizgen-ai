from __future__ import annotations

import os
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any
try:
    from fastapi import HTTPException
except ImportError:  # pragma: no cover
    class HTTPException(Exception):
        def __init__(self, status_code: int = 400, detail: str = ""):
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

logger = logging.getLogger("document-service")
QGROUP_LOCK = threading.RLock()

STORAGE_DIR = Path(os.getenv("DOCUMENT_STORAGE_DIR", "./data/uploads"))
STORAGE_DIR.mkdir(parents=True, exist_ok=True)
QUARANTINE_DIR = STORAGE_DIR / "quarantine"
QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
EXTRACTED_IMAGES_DIR = STORAGE_DIR.parent / "extracted_images"
EXTRACTED_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
QUESTION_ATTACHMENTS_DIR = STORAGE_DIR.parent / "question_attachments"
QUESTION_ATTACHMENTS_DIR.mkdir(parents=True, exist_ok=True)

QGROUPS_FILE = STORAGE_DIR.parent / "qgroups.json"
QGROUP_ATTACHMENTS_DIR = STORAGE_DIR.parent / "uploads" / "qgroup_attachments"
QGROUP_ATTACHMENTS_DIR.mkdir(parents=True, exist_ok=True)
QGROUP_INVITATIONS_FILE = STORAGE_DIR.parent / "qgroup_invitations.json"
FRIEND_REQUESTS_FILE = STORAGE_DIR.parent / "friend_requests.json"
FORUM_POSTS_FILE = STORAGE_DIR.parent / "forum_posts.json"
FORUM_ATTACHMENTS_DIR = STORAGE_DIR.parent / "forum_attachments"
FORUM_ATTACHMENTS_DIR.mkdir(parents=True, exist_ok=True)

def _format_file_size(byte_count: int) -> str:
    """Chuyển đổi số bytes thành chuỗi dung lượng dễ đọc (B, KB, MB)"""
    if byte_count < 1024:
        return f"{byte_count} B"
    if byte_count < 1024 * 1024:
        return f"{byte_count / 1024:.1f} KB"
    return f"{byte_count / (1024 * 1024):.1f} MB"


PAYMENT_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "payment-service", "data", "payment.db"))
AUTH_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "auth-service", "data", "auth.db"))
ADMIN_DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "admin-service", "data", "admin.db"))


DEFAULT_QGROUPS = [
    {
        "id": "qg-1",
        "code": "QGRP-OS2026",
        "name": "Bộ Môn Mạng & Hệ Điều Hành",
        "department": "Khoa Công nghệ Thông tin",
        "description": "Không gian làm việc chung của giảng viên bộ môn: trao đổi ngân hàng câu hỏi, chia sẻ giáo trình và thống nhất ma trận đề thi kỳ này.",
        "ownerEmail": "vuha3608@ut.edu.vn",
        "ownerName": "TS. Hồ Anh Vũ",
        "joinPolicy": "approval_required",
        "memberCount": 4,
        "members": ["vuha3608@ut.edu.vn", "nguyentann0804@gmail.com", "ducngocong@ut.edu.vn", "lecturer@quizgen.ai"],
        "pendingRequests": [
            {
                "id": "req-1",
                "email": "thanhnt@ut.edu.vn",
                "name": "ThS. Nguyễn Tiến Thành",
                "title": "Giảng viên",
                "requestedAt": "17/11/2026 10:15"
            }
        ],
        "messages": [
            {
                "id": "msg-1",
                "senderEmail": "vuha3608@ut.edu.vn",
                "senderName": "TS. Hồ Anh Vũ",
                "senderTitle": "Trưởng bộ môn",
                "avatarColor": "bg-teal-600",
                "text": "Chào quý Thầy/Cô! Kỳ này bộ môn chúng ta thống nhất dùng chung giáo trình Chuẩn Operating System Concepts 10th để sinh đề thi trắc nghiệm nhé.",
                "timestamp": "09:15",
                "attachment": {
                    "type": "textbook",
                    "id": "tb-002",
                    "name": "2018-Operating System Concepts-10th.pdf",
                    "size": "29.7 MB",
                    "totalPages": 1278,
                    "authorName": "TS. Hồ Anh Vũ"
                }
            }
        ]
    },
    {
        "id": "qg-2",
        "code": "QGRP-LLCT2026",
        "name": "Tổ Bộ Môn Lý Luận Chính Trị",
        "department": "Khoa Lý luận Chính trị",
        "description": "Tập trung biên soạn ngân hàng đề thi trắc nghiệm môn Tư tưởng Hồ Chí Minh và Triết học Mác - Lênin.",
        "ownerEmail": "hanbich1506@gmail.com",
        "ownerName": "ThS. Hân Bích",
        "joinPolicy": "open",
        "memberCount": 3,
        "members": ["hanbich1506@gmail.com", "hieuhieu2211@gmail.com", "lecturer@quizgen.ai"],
        "pendingRequests": [],
        "messages": []
    }
]

_CACHED_QGROUPS = None
_CACHED_INVITATIONS = None
_CACHED_FRIEND_REQUESTS = None

_AVATAR_MAP_CACHE: dict = {}
_AVATAR_MAP_CACHE_AT: float = 0.0


def get_system_avatar_map() -> dict:
    """Đọc bảng ánh xạ { email: avatar_url } từ cơ sở dữ liệu xác thực auth để tự động điền avatar (cache 15s)."""
    global _AVATAR_MAP_CACHE, _AVATAR_MAP_CACHE_AT
    now_ts = time.time()
    if _AVATAR_MAP_CACHE and (now_ts - _AVATAR_MAP_CACHE_AT) < 15.0:
        return dict(_AVATAR_MAP_CACHE)
    try:
        import sys as _sys
        _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        if _repo_root not in _sys.path:
            _sys.path.insert(0, _repo_root)
        from shared.db_compat import open_db_connection

        base_dir = Path(__file__).resolve().parent.parent.parent
        auth_db_path = base_dir / "services" / "auth-service" / "data" / "auth.db"
        if not auth_db_path.exists():
            auth_db_path = base_dir / "auth-service" / "data" / "auth.db"
        conn = open_db_connection(str(auth_db_path), search_path="auth,public", readonly=True, timeout=3.0)
        if conn:
            cur = conn.cursor()
            cur.execute("SELECT LOWER(email), COALESCE(avatar_url, '') FROM users WHERE email IS NOT NULL")
            rows = cur.fetchall()
            conn.close()
            mapping = {r[0].strip().lower(): (r[1] or "").strip() for r in rows if r[0]}
            _AVATAR_MAP_CACHE = mapping
            _AVATAR_MAP_CACHE_AT = now_ts
            return dict(mapping)
    except Exception:
        pass
    return {}


from .qgroup_cleanup_helper import (
    clean_email_list as _clean_email_list,
    scrub_cross_room_duplicates as _scrub_cross_room_duplicates,
    scrub_group_messages_in_place as _scrub_group_messages_in_place,
)


def _scrub_leaked_channel_messages(group: dict) -> None:
    """Loại bỏ tin nhắn hệ thống sai kênh hoặc tin nhóm/người thứ 3 lọt nhầm vào DM 1-1."""
    _scrub_group_messages_in_place(group)


def enforce_group_kind_invariants(group: Any) -> Any:
    """Bảo vệ bất biến phân loại phòng: qg-* luôn là Kênh học thuật, sgrp-* luôn là Kênh học tập, dm-* mới là chat 1-1."""
    if not isinstance(group, dict):
        return group
    gid = str(group.get("id") or "").strip().lower()
    gcode = str(group.get("code") or "").strip().upper()
    is_study_id = gid.startswith("sgrp-")
    is_academic_channel = gid.startswith("qg-") or gcode.startswith("QGRP-")

    if is_academic_channel:
        group["isDirect"] = False
        if group.get("type") == "direct":
            group["type"] = "group"
        for k in (
            "directPartnerEmail",
            "directPartnerName",
            "directPartnerAvatarUrl",
            "isStudyChannel",
            "isUnfriended",
            "unfriendedAt",
            "unfriendedBy",
        ):
            group.pop(k, None)
        norm_mems = _clean_email_list(group.get("members"), group.get("ownerEmail"))
        group["members"] = norm_mems
        group["memberCount"] = len(norm_mems)
        _scrub_leaked_channel_messages(group)
    elif is_study_id or group.get("isStudyChannel"):
        group["isDirect"] = False
        group["isStudyChannel"] = True
        if group.get("type") == "direct":
            group["type"] = "group"
        for k in (
            "directPartnerEmail",
            "directPartnerName",
            "directPartnerAvatarUrl",
            "isUnfriended",
            "unfriendedAt",
            "unfriendedBy",
        ):
            group.pop(k, None)
        norm_mems = _clean_email_list(group.get("members"), group.get("ownerEmail"))
        group["members"] = norm_mems
        group["memberCount"] = len(norm_mems)
        _scrub_leaked_channel_messages(group)
    elif gid.startswith("dm-") or group.get("isDirect") or group.get("type") == "direct":
        group["isDirect"] = True
        owner = str(group.get("ownerEmail") or "").strip().lower()
        partner = str(group.get("directPartnerEmail") or "").strip().lower()
        dm_mems = _clean_email_list([], owner, partner)
        if not dm_mems:
            dm_mems = _clean_email_list(group.get("members"))[:2]
        group["members"] = dm_mems
        group["memberCount"] = len(dm_mems)
        _scrub_leaked_channel_messages(group)
    return group


def deduplicate_qgroups(groups: list) -> list:
    unique = []
    seen_channel_keys = set()
    dm_map = {}

    for g in groups:
        if not isinstance(g, dict):
            continue
        enforce_group_kind_invariants(g)
        gid = str(g.get("id") or "").strip().lower()
        gcode = str(g.get("code") or "").strip().upper()
        is_explicit_channel = gid.startswith("qg-") or gid.startswith("sgrp-") or gcode.startswith("QGRP-") or bool(g.get("isStudyChannel"))

        # Xử lý gộp Tin nhắn trực tiếp 1-1: Mỗi cặp người dùng chỉ có duy nhất 1 phòng DM
        if not is_explicit_channel and (bool(g.get("isDirect")) or gid.startswith("dm-")):
            raw_members = [g.get("ownerEmail"), g.get("directPartnerEmail")]
            clean_members = sorted(list(set(str(m).strip().lower() for m in raw_members if m and str(m).strip().lower() != "system")))
            if len(clean_members) < 2:
                clean_members = sorted(list(set(str(m).strip().lower() for m in (g.get("members") or []) if m and str(m).strip().lower() != "system")))[:2]
            if not clean_members:
                continue
            pair_key = "dm::" + "::".join(clean_members)
            if pair_key in dm_map:
                # Merge messages và cập nhật timestamp mới nhất
                target = dm_map[pair_key]
                existing_msgs = {str(m.get("id")): m for m in target.get("messages", []) if m.get("id")}
                for m in g.get("messages", []):
                    mid = str(m.get("id", ""))
                    if mid and mid not in existing_msgs:
                        target.setdefault("messages", []).append(m)
                        existing_msgs[mid] = m
                target["updatedAt"] = max(target.get("updatedAt", 0) or 0, g.get("updatedAt", 0) or 0)
                continue
            else:
                dm_map[pair_key] = g
                unique.append(g)
        else:
            # Deduplicate kênh chuyên môn theo id trước, fallback code
            key = str(g.get("id") or g.get("code") or "").strip()
            if not key or key in seen_channel_keys:
                continue
            seen_channel_keys.add(key)
            unique.append(g)

    _scrub_cross_room_duplicates(unique)
    return unique

def _ensure_social_helpers():
    import sys as _sys
    _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    if _repo_root not in _sys.path:
        _sys.path.insert(0, _repo_root)
    from shared.db_compat import is_postgres_active, read_social_store, write_social_store
    return is_postgres_active, read_social_store, write_social_store


def collect_group_target_emails(group: dict) -> list[str]:
    """Collect normalized emails of everyone participating in a Q-Group or DM."""
    if not isinstance(group, dict):
        return []
    raw = [group.get("ownerEmail"), group.get("directPartnerEmail"), *(group.get("members") or [])]
    return sorted({str(m).strip().lower() for m in raw if m and str(m).strip()})


def emit_realtime_social_event(
    event_type: str,
    payload: dict | None = None,
    target_emails: list[str] | None = None,
    actor_email: str | None = None,
) -> None:
    """Emit a social/Q-Group realtime event to API Gateway via Redis Pub/Sub."""
    try:
        import sys as _sys
        _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        if _repo_root not in _sys.path:
            _sys.path.insert(0, _repo_root)
        from shared.realtime_events import publish_realtime_event

        publish_realtime_event(
            event_type=event_type,
            payload=payload,
            target_emails=target_emails,
            actor_email=actor_email,
        )
    except Exception:
        pass


def _augment_qgroups_with_study_groups(groups: list) -> list:
    """
    Đồng bộ 2 chiều an toàn từ `student.study_groups` + `student.study_group_members` vào danh sách kênh Q-Group:
    - Bảo đảm mọi lớp học tập (# Kênh học tập) đều tồn tại trong social.qgroups với đủ GV + toàn bộ SV đã approved.
    - Không bao giờ ghi đè mất `messages` đang có; nếu kênh bị mất sạch tin nhắn trước đó nhưng còn `study_assignments`, tự khôi phục thẻ giao bài.
    """
    try:
        import sys as _sys
        _repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
        if _repo_root not in _sys.path:
            _sys.path.insert(0, _repo_root)
        from shared.db_compat import is_postgres_active, open_db_connection

        if not is_postgres_active():
            return groups

        conn = open_db_connection(search_path="student,public", readonly=True, timeout=2.5)
        if not conn:
            return groups

        try:
            all_sg_id_rows = conn.execute("SELECT id FROM student.study_groups").fetchall()
            all_sg_ids = {str(r[0] or "").strip() for r in all_sg_id_rows if r and r[0]}
            sg_rows = conn.execute(
                "SELECT id, lecturer_email, lecturer_name, name, subject, description, join_code, join_policy, updated_at "
                "FROM student.study_groups WHERE COALESCE(is_archived, false) = false"
            ).fetchall()
            if not sg_rows:
                return [
                    g for g in groups
                    if not (isinstance(g, dict) and str(g.get("id") or "").strip().lower().startswith("sgrp-") and str(g.get("id") or "").strip() not in all_sg_ids)
                ]

            mem_rows = conn.execute(
                "SELECT group_id, LOWER(TRIM(student_email)), status "
                "FROM student.study_group_members WHERE student_email IS NOT NULL"
            ).fetchall()
            user_roles: dict[str, str] = {}
            try:
                role_rows = conn.execute(
                    "SELECT LOWER(TRIM(email)), LOWER(TRIM(COALESCE(role, 'lecturer'))) "
                    "FROM auth.users WHERE email IS NOT NULL"
                ).fetchall()
                user_roles = {str(r[0]): str(r[1]) for r in role_rows if r and r[0]}
            except Exception:
                user_roles = {}
            approved_by_sg: dict[str, set[str]] = {}
            removed_by_sg: dict[str, set[str]] = {}
            for row in mem_rows:
                gid_m = str(row[0] or "").strip()
                em = str(row[1] or "").strip().lower()
                st = str(row[2] or "").strip().lower()
                if not gid_m or not em:
                    continue
                role_em = user_roles.get(em, "student")
                if role_em in ("lecturer", "head_of_department", "admin", "super_admin"):
                    removed_by_sg.setdefault(gid_m, set()).add(em)
                    continue
                if st == "approved":
                    approved_by_sg.setdefault(gid_m, set()).add(em)
                elif st in ("removed", "rejected"):
                    removed_by_sg.setdefault(gid_m, set()).add(em)

            asg_rows = conn.execute(
                "SELECT id, group_id, lecturer_email, title, mode, duration_minutes, open_at, close_at, questions_snapshot_json, created_at "
                "FROM student.study_assignments ORDER BY created_at ASC"
            ).fetchall()
            asg_by_sg: dict[str, list] = {}
            for arow in asg_rows:
                agid = str(arow[1] or "").strip()
                if agid:
                    asg_by_sg.setdefault(agid, []).append(arow)
        finally:
            conn.close()

        out = [
            g for g in groups
            if not (
                isinstance(g, dict)
                and str(g.get("id") or "").strip().lower().startswith("sgrp-")
                and str(g.get("id") or "").strip() not in all_sg_ids
            )
        ]
        by_id = {str(g.get("id") or ""): g for g in out if isinstance(g, dict) and g.get("id")}
        policy_map = {"auto": "open", "approval": "approval_required", "closed": "invite_only"}

        for sg in sg_rows:
            sg_id = str(sg[0] or "").strip()
            if not sg_id:
                continue
            lec_email = str(sg[1] or "").strip().lower()
            lec_name = str(sg[2] or "Giảng viên").strip()
            sg_name = str(sg[3] or "Kênh học tập").strip()
            sg_subject = str(sg[4] or "Kênh học tập").strip()
            sg_desc = str(sg[5] or sg_subject or "Kênh thảo luận lớp học tập HS/SV").strip()
            sg_code = str(sg[6] or sg_id).strip()
            sg_policy = policy_map.get(str(sg[7] or "auto").strip().lower(), "open")
            approved_set = set(approved_by_sg.get(sg_id, set()))
            removed_set = set(removed_by_sg.get(sg_id, set()))
            if lec_email:
                approved_set.add(lec_email)

            existing = by_id.get(sg_id)
            if existing is not None:
                cur_members = [
                    str(m).strip().lower()
                    for m in (existing.get("members") or [])
                    if str(m).strip() and str(m).strip().lower() not in removed_set
                ]
                merged_members = sorted(set(cur_members) | approved_set)
                existing["members"] = merged_members
                existing["memberCount"] = len(merged_members)
                existing["isStudyChannel"] = True
                existing["code"] = sg_code or existing.get("code") or sg_id
                existing["name"] = sg_name or existing.get("name")
                if lec_email and not existing.get("ownerEmail"):
                    existing["ownerEmail"] = lec_email
                msgs = existing.get("messages")
                if not isinstance(msgs, list):
                    msgs = []
                    existing["messages"] = msgs
            else:
                merged_members = sorted(approved_set)
                existing = {
                    "id": sg_id,
                    "code": sg_code,
                    "name": sg_name,
                    "department": sg_subject,
                    "description": sg_desc,
                    "joinPolicy": sg_policy,
                    "memberCount": len(merged_members),
                    "pendingRequests": [],
                    "isDirect": False,
                    "isStudyChannel": True,
                    "ownerEmail": lec_email,
                    "ownerName": lec_name,
                    "members": merged_members,
                    "messages": [],
                    "updatedAt": int(time.time() * 1000),
                }
                out.insert(0, existing)
                by_id[sg_id] = existing

            # Nếu kênh học tập bị trống tin nhắn nhưng có bài kiểm tra đã giao, tự tái tạo thẻ bài thi vào kênh
            if len(existing.get("messages") or []) == 0 and sg_id in asg_by_sg:
                rebuilt_msgs = []
                for arow in asg_by_sg[sg_id]:
                    aid = str(arow[0])
                    alec = str(arow[2] or lec_email).strip().lower()
                    atitle = str(arow[3] or "Bài kiểm tra").strip()
                    amode = str(arow[4] or "practice")
                    adur = int(arow[5] or 30)
                    aopen = arow[6].isoformat() + "Z" if arow[6] else None
                    aclose = arow[7].isoformat() + "Z" if arow[7] else None
                    try:
                        qlist = json.loads(arow[8] or "[]")
                        qcnt = len(qlist) if isinstance(qlist, list) else 0
                    except Exception:
                        qcnt = 0
                    ts_str = arow[9].strftime("%H:%M") if arow[9] else time.strftime("%H:%M")
                    msg_ms = int(arow[9].timestamp() * 1000) if arow[9] else int(time.time() * 1000)
                    rebuilt_msgs.append({
                        "id": f"msg-asg-{aid}",
                        "senderEmail": alec,
                        "senderName": lec_name,
                        "text": f"Đã giao bài {'Thi thử' if amode == 'mock_exam' else 'Ôn tập'}: {atitle} ({qcnt} câu · {adur} phút).",
                        "timestamp": ts_str,
                        "readBy": [alec] if alec else [],
                        "studyAssignment": {
                            "assignmentId": aid,
                            "groupId": sg_id,
                            "title": atitle,
                            "mode": amode,
                            "questionCount": qcnt,
                            "durationMinutes": adur,
                            "openAt": aopen,
                            "closeAt": aclose,
                        },
                        "_sortTs": msg_ms,
                    })
                rebuilt_msgs.sort(key=lambda x: x.get("_sortTs", 0))
                for rm in rebuilt_msgs:
                    rm.pop("_sortTs", None)
                existing["messages"] = rebuilt_msgs

        return out
    except Exception as exc:
        logger.debug(f"Study group -> QGroup sync skipped: {exc}")
        return groups


def load_server_qgroups() -> list:
    with QGROUP_LOCK:
        is_pg, read_social, _ = _ensure_social_helpers()
        if is_pg():
            data = read_social(str(QGROUPS_FILE), default_items=DEFAULT_QGROUPS)
            base = deduplicate_qgroups(data) if isinstance(data, list) and len(data) > 0 else list(DEFAULT_QGROUPS)
            # Tách bạch 100% DB Q-Group Giảng viên khỏi student.study_groups (không trộn sgrp-* từ student-service)
            return deduplicate_qgroups(base)
        if not QGROUPS_FILE.exists():
            save_server_qgroups(DEFAULT_QGROUPS)
            return DEFAULT_QGROUPS
        try:
            with open(QGROUPS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list) and len(data) > 0:
                    return deduplicate_qgroups(data)
        except Exception:
            pass
        return DEFAULT_QGROUPS

def save_server_qgroups(
    groups: list,
    *,
    event_type: str = "qgroup.updated",
    event_payload: dict | None = None,
    target_emails: list[str] | None = None,
    actor_email: str | None = None,
    emit_event: bool = True,
):
    with QGROUP_LOCK:
        cleaned = deduplicate_qgroups(groups)
        is_pg, _, write_social = _ensure_social_helpers()
        try:
            if is_pg():
                write_social(str(QGROUPS_FILE), cleaned)
            else:
                QGROUPS_FILE.parent.mkdir(parents=True, exist_ok=True)
                with open(QGROUPS_FILE, "w", encoding="utf-8") as f:
                    json.dump(cleaned, f, ensure_ascii=False, indent=2)
            if emit_event:
                emit_realtime_social_event(
                    event_type=event_type,
                    payload=event_payload or {"count": len(cleaned)},
                    target_emails=target_emails,
                    actor_email=actor_email,
                )
        except Exception as e:
            logger.error(f"Error saving qgroups to server storage: {e}")

def load_server_invitations() -> list:
    global _CACHED_INVITATIONS
    is_pg, read_social, _ = _ensure_social_helpers()
    if is_pg():
        return read_social(str(QGROUP_INVITATIONS_FILE), default_items=[])
    if _CACHED_INVITATIONS is not None:
        return _CACHED_INVITATIONS
    if not QGROUP_INVITATIONS_FILE.exists():
        _CACHED_INVITATIONS = []
        return []
    try:
        with open(QGROUP_INVITATIONS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                _CACHED_INVITATIONS = data
                return _CACHED_INVITATIONS
    except Exception:
        pass
    _CACHED_INVITATIONS = []
    return []

def save_server_invitations(
    invitations: list,
    *,
    event_payload: dict | None = None,
    target_emails: list[str] | None = None,
    actor_email: str | None = None,
    emit_event: bool = True,
):
    global _CACHED_INVITATIONS
    _CACHED_INVITATIONS = invitations
    is_pg, _, write_social = _ensure_social_helpers()
    try:
        if is_pg():
            write_social(str(QGROUP_INVITATIONS_FILE), invitations)
        else:
            QGROUP_INVITATIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(QGROUP_INVITATIONS_FILE, "w", encoding="utf-8") as f:
                json.dump(invitations, f, ensure_ascii=False, indent=2)
        if emit_event:
            emit_realtime_social_event(
                event_type="invitation.updated",
                payload=event_payload or {"count": len(invitations)},
                target_emails=target_emails,
                actor_email=actor_email,
            )
    except Exception as e:
        logger.error(f"Error saving invitations: {e}")


def _resolve_safe_attachment(base_dirs, filename: str) -> Path:
    import urllib.parse
    raw_name = filename
    unquoted_name = urllib.parse.unquote(filename)
    for candidate in (unquoted_name, raw_name):
        if not candidate or "/" in candidate or "\\" in candidate or ".." in candidate:
            continue
        safe_name = Path(candidate).name
        if not safe_name or safe_name != candidate:
            continue
        for base_dir in base_dirs:
            base_resolved = base_dir.resolve()
            target = (base_resolved / safe_name).resolve()
            if os.path.commonpath([str(target), str(base_resolved)]) == str(base_resolved) and target.exists() and target.is_file():
                return target
    raise HTTPException(status_code=404, detail="Attachment not found")




def load_friend_requests() -> list:
    global _CACHED_FRIEND_REQUESTS
    is_pg, read_social, _ = _ensure_social_helpers()
    if is_pg():
        return read_social(str(FRIEND_REQUESTS_FILE), default_items=[])
    if _CACHED_FRIEND_REQUESTS is not None:
        return _CACHED_FRIEND_REQUESTS
    if not FRIEND_REQUESTS_FILE.exists():
        _CACHED_FRIEND_REQUESTS = []
        return []
    try:
        with open(FRIEND_REQUESTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                _CACHED_FRIEND_REQUESTS = data
                return _CACHED_FRIEND_REQUESTS
    except Exception:
        pass
    _CACHED_FRIEND_REQUESTS = []
    return []

def save_friend_requests(
    requests: list,
    *,
    event_payload: dict | None = None,
    target_emails: list[str] | None = None,
    actor_email: str | None = None,
    emit_event: bool = True,
):
    global _CACHED_FRIEND_REQUESTS
    _CACHED_FRIEND_REQUESTS = requests
    is_pg, _, write_social = _ensure_social_helpers()
    try:
        if is_pg():
            write_social(str(FRIEND_REQUESTS_FILE), requests)
        else:
            FRIEND_REQUESTS_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(FRIEND_REQUESTS_FILE, "w", encoding="utf-8") as f:
                json.dump(requests, f, ensure_ascii=False, indent=2)
        if emit_event:
            emit_realtime_social_event(
                event_type="friend_request.updated",
                payload=event_payload or {"count": len(requests)},
                target_emails=target_emails,
                actor_email=actor_email,
            )
    except Exception as e:
        logger.error(f"Error saving friend_requests: {e}")


_CACHED_FORUM_POSTS = None
_CACHED_FORUM_MTIME_NS = None

def load_server_forum_posts() -> list:
    global _CACHED_FORUM_POSTS, _CACHED_FORUM_MTIME_NS
    is_pg, read_social, _ = _ensure_social_helpers()
    if is_pg():
        return read_social(str(FORUM_POSTS_FILE), default_items=[])
    if not FORUM_POSTS_FILE.exists():
        _CACHED_FORUM_POSTS = []
        _CACHED_FORUM_MTIME_NS = None
        return []
    try:
        stat = FORUM_POSTS_FILE.stat()
        if _CACHED_FORUM_POSTS is not None and _CACHED_FORUM_MTIME_NS == stat.st_mtime_ns:
            return list(_CACHED_FORUM_POSTS)
        with open(FORUM_POSTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                _CACHED_FORUM_POSTS = data
                _CACHED_FORUM_MTIME_NS = stat.st_mtime_ns
                return list(_CACHED_FORUM_POSTS)
    except Exception as e:
        logger.error(f"Error loading forum posts from server storage: {e}")
    return list(_CACHED_FORUM_POSTS) if isinstance(_CACHED_FORUM_POSTS, list) else []

def save_server_forum_posts(posts: list):
    global _CACHED_FORUM_POSTS, _CACHED_FORUM_MTIME_NS
    _CACHED_FORUM_POSTS = list(posts)
    is_pg, _, write_social = _ensure_social_helpers()
    try:
        if is_pg():
            write_social(str(FORUM_POSTS_FILE), _CACHED_FORUM_POSTS)
            return
        FORUM_POSTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = FORUM_POSTS_FILE.with_suffix(".json.tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(_CACHED_FORUM_POSTS, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, FORUM_POSTS_FILE)
        _CACHED_FORUM_MTIME_NS = FORUM_POSTS_FILE.stat().st_mtime_ns
    except Exception as e:
        logger.error(f"Error saving forum posts to server storage: {e}")


async def coerce_router_payload(payload_in: Any) -> Any:
    """Chuẩn hóa payload đầu vào từ Pydantic model, dict/list hoặc Request/_FakeRequest."""
    if isinstance(payload_in, list):
        return [await coerce_router_payload(item) for item in payload_in]
    if hasattr(payload_in, "model_dump"):
        return payload_in.model_dump(exclude_unset=True)
    if isinstance(payload_in, dict):
        return dict(payload_in)
    if hasattr(payload_in, "json"):
        data = await payload_in.json()
        return data if isinstance(data, (dict, list)) else {}
    return {}


