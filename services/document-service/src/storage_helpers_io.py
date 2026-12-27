# -*- coding: utf-8 -*-
"""JSON/PG social store loaders, savers & safe attachment resolver."""

from __future__ import annotations

import json
import logging
import os
import sys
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

from .storage_helpers_groups import (
    _augment_qgroups_with_study_groups,
    _ensure_social_helpers,
    deduplicate_qgroups,
    emit_realtime_social_event,
    enforce_group_kind_invariants,
)

logger = logging.getLogger("document-service")

def _sh():
    return sys.modules[f"{__package__}.storage_helpers"]


_CACHED_INVITATIONS = None
_CACHED_FRIEND_REQUESTS = None


def load_server_qgroups() -> list:
    with _sh().QGROUP_LOCK:
        is_pg, read_social, _ = _ensure_social_helpers()
        if is_pg():
            data = read_social(str(_sh().QGROUPS_FILE), default_items=_sh().DEFAULT_QGROUPS)
            base = deduplicate_qgroups(data) if isinstance(data, list) and len(data) > 0 else list(_sh().DEFAULT_QGROUPS)
            # Tách bạch 100% DB Q-Group Giảng viên khỏi student.study_groups (không trộn sgrp-* từ student-service)
            return deduplicate_qgroups(base)
        if not _sh().QGROUPS_FILE.exists():
            save_server_qgroups(_sh().DEFAULT_QGROUPS)
            return _sh().DEFAULT_QGROUPS
        try:
            with open(_sh().QGROUPS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list) and len(data) > 0:
                    return deduplicate_qgroups(data)
        except Exception:
            pass
        return _sh().DEFAULT_QGROUPS

def save_server_qgroups(
    groups: list,
    *,
    event_type: str = "qgroup.updated",
    event_payload: dict | None = None,
    target_emails: list[str] | None = None,
    actor_email: str | None = None,
    emit_event: bool = True,
):
    with _sh().QGROUP_LOCK:
        cleaned = deduplicate_qgroups(groups)
        is_pg, _, write_social = _ensure_social_helpers()
        try:
            if is_pg():
                write_social(str(_sh().QGROUPS_FILE), cleaned)
            else:
                _sh().QGROUPS_FILE.parent.mkdir(parents=True, exist_ok=True)
                with open(_sh().QGROUPS_FILE, "w", encoding="utf-8") as f:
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
        return read_social(str(_sh().QGROUP_INVITATIONS_FILE), default_items=[])
    if _CACHED_INVITATIONS is not None:
        return _CACHED_INVITATIONS
    if not _sh().QGROUP_INVITATIONS_FILE.exists():
        _CACHED_INVITATIONS = []
        return []
    try:
        with open(_sh().QGROUP_INVITATIONS_FILE, "r", encoding="utf-8") as f:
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
            write_social(str(_sh().QGROUP_INVITATIONS_FILE), invitations)
        else:
            _sh().QGROUP_INVITATIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(_sh().QGROUP_INVITATIONS_FILE, "w", encoding="utf-8") as f:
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
        return read_social(str(_sh().FRIEND_REQUESTS_FILE), default_items=[])
    if _CACHED_FRIEND_REQUESTS is not None:
        return _CACHED_FRIEND_REQUESTS
    if not _sh().FRIEND_REQUESTS_FILE.exists():
        _CACHED_FRIEND_REQUESTS = []
        return []
    try:
        with open(_sh().FRIEND_REQUESTS_FILE, "r", encoding="utf-8") as f:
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
            write_social(str(_sh().FRIEND_REQUESTS_FILE), requests)
        else:
            _sh().FRIEND_REQUESTS_FILE.parent.mkdir(parents=True, exist_ok=True)
            with open(_sh().FRIEND_REQUESTS_FILE, "w", encoding="utf-8") as f:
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
        return read_social(str(_sh().FORUM_POSTS_FILE), default_items=[])
    if not _sh().FORUM_POSTS_FILE.exists():
        _CACHED_FORUM_POSTS = []
        _CACHED_FORUM_MTIME_NS = None
        return []
    try:
        stat = _sh().FORUM_POSTS_FILE.stat()
        if _CACHED_FORUM_POSTS is not None and _CACHED_FORUM_MTIME_NS == stat.st_mtime_ns:
            return list(_CACHED_FORUM_POSTS)
        with open(_sh().FORUM_POSTS_FILE, "r", encoding="utf-8") as f:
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
            write_social(str(_sh().FORUM_POSTS_FILE), _CACHED_FORUM_POSTS)
            return
        _sh().FORUM_POSTS_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = _sh().FORUM_POSTS_FILE.with_suffix(".json.tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(_CACHED_FORUM_POSTS, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, _sh().FORUM_POSTS_FILE)
        _CACHED_FORUM_MTIME_NS = _sh().FORUM_POSTS_FILE.stat().st_mtime_ns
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


