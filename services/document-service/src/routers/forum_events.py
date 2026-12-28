# -*- coding: utf-8 -*-
"""Schemas, timestamp helpers & Redis/SSE broadcast hub for Forum router."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, status
from pydantic import BaseModel, ConfigDict

logger = logging.getLogger("document-service")

def _fm():
    return sys.modules[f"{__package__}.forum"]


def _caller_ctx(user_info: Any) -> tuple[str, bool]:
    if not isinstance(user_info, dict):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Yêu cầu xác thực JWT hợp lệ.",
        )
    email = str(user_info.get("email") or "").strip().lower()
    role = str(user_info.get("role") or "").strip().lower()
    is_admin = bool(user_info.get("is_admin")) or role in ("admin", "super_admin")
    if not email and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Phiên đăng nhập thiếu thông tin email.",
        )
    return email, is_admin


class ForumPostCreateRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    title: Optional[str] = None
    content: Optional[str] = None
    createdAt: Optional[str] = None
    authorEmail: Optional[str] = None
    authorName: Optional[str] = None
    authorTitle: Optional[str] = None
    authorRole: Optional[str] = None
    authorAvatarUrl: Optional[str] = None
    department: Optional[str] = None
    timestamp: Optional[str] = None
    tag: Optional[str] = None
    privacy: Optional[str] = None
    imageUrl: Optional[str] = None
    attachmentFileName: Optional[str] = None
    attachmentFileSize: Optional[str] = None
    attachmentDownloadUrl: Optional[str] = None
    documentId: Optional[str] = None
    lineageId: Optional[str] = None
    versionNumber: Optional[int] = None
    videoUrl: Optional[str] = None
    likes: Optional[int] = None
    likedByEmails: Optional[List[str]] = None
    bookmarkedByEmails: Optional[List[str]] = None
    comments: Optional[List[Dict[str, Any]]] = None


class ForumPostUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    title: Optional[str] = None
    content: Optional[str] = None
    tag: Optional[str] = None
    tags: Optional[List[str]] = None
    privacy: Optional[str] = None
    imageUrl: Optional[str] = None
    videoUrl: Optional[str] = None
    attachmentFileName: Optional[str] = None
    attachmentFileSize: Optional[str] = None
    attachmentDownloadUrl: Optional[str] = None
    documentId: Optional[str] = None
    lineageId: Optional[str] = None
    versionNumber: Optional[int] = None
    linkUrl: Optional[str] = None
    linkLabel: Optional[str] = None


class ForumUserActionRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    userEmail: Optional[str] = None


class ForumCommentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    content: Optional[str] = None
    authorEmail: Optional[str] = None
    authorName: Optional[str] = None
    authorAvatarUrl: Optional[str] = None
    authorTitle: Optional[str] = None
    timestamp: Optional[str] = None


class ForumCommentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    content: Optional[str] = None


def _utc_iso_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _parse_post_timestamp(post: Dict[str, Any]) -> float:
    """Chuyển createdAt (hoặc epoch trong id) về epoch giây để sắp xếp nhất quán mới nhất lên đầu."""
    raw_dt = str(post.get("createdAt") or "").strip()
    if raw_dt:
        try:
            norm = raw_dt[:-1] + "+00:00" if raw_dt.endswith("Z") else raw_dt
            dt = datetime.fromisoformat(norm)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=datetime.now().astimezone().tzinfo)
            return dt.timestamp()
        except Exception:
            pass
    raw_id = str(post.get("id") or "")
    m = re.search(r"(\d{13})", raw_id)
    if m:
        return int(m.group(1)) / 1000.0
    return 0.0


def _sort_posts_newest_first(posts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(
        posts,
        key=lambda p: (1 if p.get("isPinned") else 0, _parse_post_timestamp(p)),
        reverse=True,
    )


def _forum_redis_url() -> str:
    return os.getenv("REDIS_URL") or f"redis://{os.getenv('REDIS_HOST', 'localhost')}:{os.getenv('REDIS_PORT', '6379')}/0"


def _get_forum_redis_client():
    try:
        import redis as _redis
        c = _redis.from_url(_forum_redis_url(), decode_responses=True, socket_timeout=0.5, socket_connect_timeout=0.5)
        c.ping()
        return c
    except Exception:
        return None


def _fanout_forum_sse(msg: str) -> None:
    if not _fm()._FORUM_SSE_SUBSCRIBERS:
        return
    dead = []
    for q in list(_fm()._FORUM_SSE_SUBSCRIBERS):
        try:
            q.put_nowait(msg)
        except Exception:
            dead.append(q)
    for q in dead:
        _fm()._FORUM_SSE_SUBSCRIBERS.discard(q)


def _publish_forum_redis_sync(msg: str) -> None:
    r_client = _get_forum_redis_client()
    if r_client is None:
        return
    try:
        r_client.publish("quizgen:forum:events", msg)
    except Exception as exc:
        logger.debug(f"Forum Redis publish skipped: {exc}")


async def _forum_redis_subscriber_loop() -> None:
    try:
        import redis.asyncio as aioredis
    except ImportError:
        return
    while True:
        client = None
        pubsub = None
        try:
            client = aioredis.from_url(_forum_redis_url(), decode_responses=True)
            pubsub = client.pubsub()
            await pubsub.subscribe("quizgen:forum:events")
            async for item in pubsub.listen():
                if not item or item.get("type") != "message":
                    continue
                raw = item.get("data")
                if not isinstance(raw, str):
                    continue
                try:
                    parsed = json.loads(raw)
                    if parsed.get("_origin") == _fm()._FORUM_REDIS_INSTANCE_ID:
                        continue
                    parsed.pop("_origin", None)
                    _fanout_forum_sse(json.dumps(parsed, ensure_ascii=False))
                except Exception:
                    _fanout_forum_sse(raw)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.debug(f"Forum Redis subscriber retry: {exc}")
            await asyncio.sleep(5.0)
        finally:
            try:
                if pubsub is not None:
                    await pubsub.aclose()
                if client is not None:
                    await client.aclose()
            except Exception as exc:
                logger.debug(f"Forum Redis close error: {exc}")


def _ensure_forum_redis_subscriber() -> None:
    if _fm()._FORUM_REDIS_SUBSCRIBER_TASK is not None and not _fm()._FORUM_REDIS_SUBSCRIBER_TASK.done():
        return
    try:
        loop = asyncio.get_running_loop()
        _fm()._FORUM_REDIS_SUBSCRIBER_TASK = loop.create_task(_forum_redis_subscriber_loop())
    except RuntimeError:
        pass


def _broadcast_forum_event(event_type: str, payload: Dict[str, Any]) -> None:
    clean_payload = {"type": event_type, **payload}
    local_msg = json.dumps(clean_payload, ensure_ascii=False)
    redis_msg = json.dumps({**clean_payload, "_origin": _fm()._FORUM_REDIS_INSTANCE_ID}, ensure_ascii=False)
    _fanout_forum_sse(local_msg)
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(asyncio.to_thread(_publish_forum_redis_sync, redis_msg))
    except RuntimeError:
        _publish_forum_redis_sync(redis_msg)

