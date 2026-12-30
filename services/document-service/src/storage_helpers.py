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

from .storage_helpers_groups import (
    _augment_qgroups_with_study_groups,
    _ensure_social_helpers,
    _scrub_leaked_channel_messages,
    collect_group_target_emails,
    deduplicate_qgroups,
    emit_realtime_social_event,
    enforce_group_kind_invariants,
    utc_iso_now,
    vn_hhmm_ddmm_now,
    vn_hhmm_now,
)
from .storage_helpers_io import (
    _resolve_safe_attachment,
    coerce_router_payload,
    load_friend_requests,
    load_server_forum_posts,
    load_server_invitations,
    load_server_qgroups,
    save_friend_requests,
    save_server_forum_posts,
    save_server_invitations,
    save_server_qgroups,
)
