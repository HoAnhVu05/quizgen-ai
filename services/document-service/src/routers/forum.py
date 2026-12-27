import os
import re
import time
import json
import uuid
import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Optional, Any

from fastapi import APIRouter, File, HTTPException, UploadFile, Depends, Query, status, Body, Request, Header
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..database import get_db, SessionLocal
from ..models import DocumentDB
from ..auth import get_optional_user_info, require_authenticated_user
from ..storage_helpers import (
    STORAGE_DIR,
    QGROUP_ATTACHMENTS_DIR,
    FORUM_ATTACHMENTS_DIR,
    _format_file_size,
    _resolve_safe_attachment,
    get_system_avatar_map,
    load_server_qgroups,
    save_server_qgroups,
    load_server_invitations,
    save_server_invitations,
    load_friend_requests,
    save_friend_requests,
    load_server_forum_posts,
    save_server_forum_posts,
    coerce_router_payload,
)

logger = logging.getLogger("document-service")
router = APIRouter()

_FORUM_SSE_SUBSCRIBERS: set = set()
_FORUM_REDIS_INSTANCE_ID = uuid.uuid4().hex[:12]
_FORUM_REDIS_SUBSCRIBER_TASK: Optional[asyncio.Task] = None
MAX_FORUM_UPLOAD_BYTES = 15 * 1024 * 1024
_FORUM_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
_FORUM_ALLOWED_EXTS = _FORUM_IMAGE_EXTS | {
    ".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".txt", ".csv", ".zip",
}



from .forum_events import (
    ForumCommentCreateRequest,
    ForumCommentUpdateRequest,
    ForumPostCreateRequest,
    ForumPostUpdateRequest,
    ForumUserActionRequest,
    _broadcast_forum_event,
    _caller_ctx,
    _ensure_forum_redis_subscriber,
    _fanout_forum_sse,
    _forum_redis_subscriber_loop,
    _forum_redis_url,
    _get_forum_redis_client,
    _parse_post_timestamp,
    _publish_forum_redis_sync,
    _sort_posts_newest_first,
    _utc_iso_now,
)
from .forum_interactions import (
    add_forum_comment,
    delete_forum_comment,
    download_forum_attachment,
    router as _interactions_router,
    toggle_forum_post_bookmark,
    toggle_forum_post_like,
    update_forum_comment,
    upload_forum_attachment,
)
import sys as _sys
from . import forum_interactions as _fi_mod
_fi_mod._FACADE_MODULE = _sys.modules[__name__]



@router.get("/forum/stream")
@router.get("/documents/forum/stream")
async def stream_forum_events(request: Request):
    """SSE đẩy tức thời bài viết mới, lượt tim và bình luận tới mọi trình duyệt đang mở Diễn đàn."""
    _ensure_forum_redis_subscriber()
    queue: asyncio.Queue = asyncio.Queue(maxsize=100)
    _FORUM_SSE_SUBSCRIBERS.add(queue)

    async def event_generator():
        try:
            yield f"data: {json.dumps({'type': 'connected'})}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    data = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield f"data: {data}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            _FORUM_SSE_SUBSCRIBERS.discard(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )


@router.get(
    "/forum/posts",
    tags=["quanta_tool"],
    description="Lấy danh sách bài viết trên Diễn đàn giảng viên (lọc theo tag, khoa, tác giả hoặc từ khóa).",
)
@router.get("/documents/forum/posts")
def get_forum_posts(
    tag: Optional[str] = Query(None, description="Lọc theo tag môn học"),
    search: Optional[str] = Query(None, description="Tìm kiếm từ khóa"),
    q: Optional[str] = Query(None, description="Alias tìm kiếm từ khóa"),
    author_email: Optional[str] = Query(None, description="Lọc theo email tác giả"),
    department: Optional[str] = Query(None, description="Lọc theo khoa"),
    include_hidden: bool = Query(False, description="Bao gồm bài viết đã bị Admin ẩn"),
    offset: int = Query(0, ge=0, description="Vị trí bắt đầu phân trang"),
    limit: Optional[int] = Query(None, ge=1, le=200, description="Giới hạn số bài viết trả về"),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
):
    caller_role = str(user_info.get("role") or "").strip().lower() if isinstance(user_info, dict) else ""
    caller_email = str(user_info.get("email") or "").strip().lower() if isinstance(user_info, dict) else ""
    is_admin = caller_role in ("admin", "super_admin")
    posts = _sort_posts_newest_first(load_server_forum_posts())
    if include_hidden and is_admin:
        result = posts
    else:
        result = [
            p for p in posts
            if (not p.get("isHidden"))
            or (caller_email and str(p.get("authorEmail") or "").strip().lower() == caller_email)
        ]
    if tag and tag.lower() != "all":
        result = [p for p in result if str(p.get("tag", "")).lower() == tag.lower()]
    if author_email:
        result = [p for p in result if str(p.get("authorEmail", "")).lower() == author_email.lower()]
    if department:
        result = [p for p in result if department.lower() in str(p.get("department", "")).lower()]
    search_val = search if isinstance(search, str) else ""
    q_val = q if isinstance(q, str) else ""
    effective_search = (search_val or q_val).strip()
    if effective_search:
        kw = effective_search.lower()
        result = [
            p for p in result
            if kw in str(p.get("title", "")).lower()
            or kw in str(p.get("content", "")).lower()
            or kw in str(p.get("authorName", "")).lower()
            or kw in str(p.get("tag", "")).lower()
            or kw in str(p.get("attachmentFileName", "")).lower()
        ]
    offset_val = offset if (isinstance(offset, int) and not isinstance(offset, bool)) else 0
    limit_val = limit if (isinstance(limit, int) and not isinstance(limit, bool)) else None
    if offset_val:
        result = result[offset_val:]
    if limit_val is not None:
        result = result[:limit_val]

    # Luôn đồng bộ avatar mới nhất cho tác giả bài viết và bình luận
    avatar_map = get_system_avatar_map()
    if avatar_map:
        for p in result:
            a_email = (p.get("authorEmail") or "").strip().lower()
            if a_email in avatar_map:
                p["authorAvatarUrl"] = avatar_map[a_email]
            for c in p.get("comments", []):
                c_email = (c.get("authorEmail") or "").strip().lower()
                if c_email in avatar_map:
                    c["authorAvatarUrl"] = avatar_map[c_email]

    return result

@router.post(
    "/forum/posts",
    tags=["quanta_tool"],
    description="Đăng bài viết mới lên Diễn đàn giảng viên.",
)
@router.post("/documents/forum/posts")
async def create_forum_post(
    payload_in: ForumPostCreateRequest,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await coerce_router_payload(payload_in)
    req_author = str(payload.get("authorEmail") or "").strip().lower()
    if req_author and req_author != caller_email and not is_admin:
        raise HTTPException(status_code=403, detail="Không thể đăng bài viết thay cho tài khoản khác.")
    effective_author = req_author if (is_admin and req_author) else caller_email
    content = str(payload.get("content", "")).strip()
    if not content:
        raise HTTPException(status_code=400, detail="Nội dung bài viết không được để trống")
    
    posts = load_server_forum_posts()
    now_ms = int(time.time() * 1000)
    post_id = payload.get("id") or f"post-{now_ms}"

    # Tránh nhân bản bài hoặc làm mới createdAt của bài cũ khi ensurePostOnServer được gọi
    existing = next((p for p in posts if p.get("id") == post_id), None)
    if existing:
        return {"status": "success", "post": existing}

    raw_created = str(payload.get("createdAt") or "").strip()
    created_at = _utc_iso_now()
    created_at_ms = now_ms
    if raw_created:
        try:
            norm = raw_created[:-1] + "+00:00" if raw_created.endswith("Z") else raw_created
            dt = datetime.fromisoformat(norm)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            created_at = dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
            created_at_ms = int(dt.timestamp() * 1000)
        except Exception:
            pass

    raw_tags = payload.get("tags")
    default_tag = "Thảo luận"
    if isinstance(raw_tags, list):
        first_tag = next((str(t).strip() for t in raw_tags if str(t).strip() and str(t).strip() != "Chung"), "")
        if first_tag:
            default_tag = first_tag
    resolved_tag = str(payload.get("tag") or "").strip() or default_tag

    new_post = {
        "id": post_id,
        "title": str(payload.get("title") or "").strip(),
        "authorEmail": effective_author,
        "authorName": payload.get("authorName", "Giảng viên UTH"),
        "authorTitle": payload.get("authorTitle", "TS."),
        "authorRole": payload.get("authorRole", "Giảng viên"),
        "authorAvatarUrl": payload.get("authorAvatarUrl", ""),
        "department": payload.get("department", "Khoa Công nghệ Thông tin"),
        "timestamp": payload.get("timestamp", "Vừa xong"),
        "createdAt": created_at,
        "createdAtMs": created_at_ms,
        "tag": resolved_tag,
        "privacy": payload.get("privacy", "public"),
        "content": content,
        "imageUrl": payload.get("imageUrl"),
        "attachmentFileName": payload.get("attachmentFileName"),
        "attachmentFileSize": payload.get("attachmentFileSize"),
        "attachmentDownloadUrl": payload.get("attachmentDownloadUrl"),
        "documentId": payload.get("documentId"),
        "lineageId": payload.get("lineageId"),
        "versionNumber": int(payload["versionNumber"]) if payload.get("versionNumber") is not None else None,
        "videoUrl": payload.get("videoUrl"),
        "likes": int(payload.get("likes") or 0),
        "likedByEmails": payload.get("likedByEmails") if isinstance(payload.get("likedByEmails"), list) else [],
        "bookmarkedByEmails": payload.get("bookmarkedByEmails") if isinstance(payload.get("bookmarkedByEmails"), list) else [],
        "comments": payload.get("comments") if isinstance(payload.get("comments"), list) else []
    }

    posts.insert(0, new_post)
    posts = _sort_posts_newest_first(posts)
    save_server_forum_posts(posts)
    _broadcast_forum_event("post_created", {"postId": post_id, "post": new_post})
    return {"status": "success", "post": new_post}

def _require_forum_owner_or_admin(user_info: Optional[Dict[str, Any]], author_email: Optional[str]) -> None:
    """Chỉ chủ sở hữu bài viết/bình luận hoặc Admin mới được phép chỉnh sửa hoặc xóa."""
    if not user_info or not user_info.get("id"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Vui lòng đăng nhập để chỉnh sửa hoặc xóa nội dung.",
        )
    caller_role = (user_info.get("role") or "").strip().lower()
    if caller_role in ("admin", "super_admin"):
        return
    caller_email = (user_info.get("email") or "").strip().lower()
    target_email = (author_email or "").strip().lower()
    if caller_email and target_email and caller_email == target_email:
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Bạn chỉ có thể chỉnh sửa hoặc xóa nội dung do chính mình đăng.",
    )


@router.put(
    "/forum/posts/{post_id}",
    tags=["quanta_tool"],
    description="Chỉnh sửa nội dung, chủ đề hoặc quyền riêng tư của bài viết diễn đàn.",
)
@router.put("/documents/forum/posts/{post_id}")
async def update_forum_post(
    post_id: str,
    payload_in: ForumPostUpdateRequest,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    if isinstance(payload_in, BaseModel):
        payload = payload_in.model_dump(exclude_unset=True)
    else:
        payload = await coerce_router_payload(payload_in)
    posts = load_server_forum_posts()
    post = next((p for p in posts if p.get("id") == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết")
    _require_forum_owner_or_admin(user_info, post.get("authorEmail"))
    
    if "title" in payload and payload["title"] is not None:
        post["title"] = str(payload["title"]).strip()
    if "content" in payload and payload["content"] is not None:
        post["content"] = str(payload["content"]).strip()
    for field in (
        "tag",
        "tags",
        "privacy",
        "imageUrl",
        "videoUrl",
        "attachmentFileName",
        "attachmentFileSize",
        "attachmentDownloadUrl",
        "documentId",
        "lineageId",
        "versionNumber",
        "linkUrl",
        "linkLabel",
    ):
        if field in payload:
            post[field] = payload[field]
    post["updatedAt"] = _utc_iso_now()

    save_server_forum_posts(posts)
    _broadcast_forum_event("post_updated", {"postId": post_id, "post": post})
    return {"status": "success", "post": post}

@router.delete(
    "/forum/posts/{post_id}",
    tags=["quanta_tool"],
    description="Xóa bài viết khỏi Diễn đàn giảng viên.",
)
@router.delete("/documents/forum/posts/{post_id}")
def delete_forum_post(
    post_id: str,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    posts = load_server_forum_posts()
    idx = next((i for i, p in enumerate(posts) if p.get("id") == post_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết để xóa")
    _require_forum_owner_or_admin(user_info, posts[idx].get("authorEmail"))
    
    deleted = posts.pop(idx)
    save_server_forum_posts(posts)
    _broadcast_forum_event("post_deleted", {"postId": post_id})
    return {"status": "success", "deletedPostId": post_id}


router.include_router(_interactions_router)
