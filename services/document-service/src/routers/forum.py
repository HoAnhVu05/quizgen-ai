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
    if not _FORUM_SSE_SUBSCRIBERS:
        return
    dead = []
    for q in list(_FORUM_SSE_SUBSCRIBERS):
        try:
            q.put_nowait(msg)
        except Exception:
            dead.append(q)
    for q in dead:
        _FORUM_SSE_SUBSCRIBERS.discard(q)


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
                    if parsed.get("_origin") == _FORUM_REDIS_INSTANCE_ID:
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
    global _FORUM_REDIS_SUBSCRIBER_TASK
    if _FORUM_REDIS_SUBSCRIBER_TASK is not None and not _FORUM_REDIS_SUBSCRIBER_TASK.done():
        return
    try:
        loop = asyncio.get_running_loop()
        _FORUM_REDIS_SUBSCRIBER_TASK = loop.create_task(_forum_redis_subscriber_loop())
    except RuntimeError:
        pass


def _broadcast_forum_event(event_type: str, payload: Dict[str, Any]) -> None:
    clean_payload = {"type": event_type, **payload}
    local_msg = json.dumps(clean_payload, ensure_ascii=False)
    redis_msg = json.dumps({**clean_payload, "_origin": _FORUM_REDIS_INSTANCE_ID}, ensure_ascii=False)
    _fanout_forum_sse(local_msg)
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(asyncio.to_thread(_publish_forum_redis_sync, redis_msg))
    except RuntimeError:
        _publish_forum_redis_sync(redis_msg)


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

@router.post(
    "/forum/posts/{post_id}/like",
    tags=["quanta_tool"],
    description="Thả tim hoặc bỏ thích bài viết trên Diễn đàn.",
)
@router.post("/documents/forum/posts/{post_id}/like")
async def toggle_forum_post_like(
    post_id: str,
    payload_in: Optional[ForumUserActionRequest] = Body(default=None),
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await coerce_router_payload(payload_in)
    req_email = str(payload.get("userEmail") or "").strip().lower()
    if req_email and req_email != caller_email and not is_admin:
        raise HTTPException(status_code=403, detail="Không thể thích bài viết thay cho tài khoản khác.")
    user_email = req_email if (is_admin and req_email) else caller_email
    
    posts = load_server_forum_posts()
    post = next((p for p in posts if p.get("id") == post_id), None)
    if not post or (post.get("isHidden") and not is_admin and str(post.get("authorEmail") or "").strip().lower() != caller_email):
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết")
    
    liked_by = [str(e).strip().lower() for e in (post.get("likedByEmails") or []) if str(e).strip()]
    if user_email in liked_by:
        liked_by = [e for e in liked_by if e != user_email]
        has_liked = False
    else:
        liked_by.append(user_email)
        has_liked = True
        
    post["likedByEmails"] = liked_by
    post["likes"] = len(liked_by)
    save_server_forum_posts(posts)
    _broadcast_forum_event("post_updated", {"postId": post_id, "post": post})
    return {"status": "success", "likes": post["likes"], "hasLiked": has_liked, "likedByEmails": liked_by}

@router.post(
    "/forum/posts/{post_id}/bookmark",
    tags=["quanta_tool"],
    description="Lưu hoặc bỏ lưu bài viết Diễn đàn vào mục đánh dấu cá nhân.",
)
@router.post("/documents/forum/posts/{post_id}/bookmark")
async def toggle_forum_post_bookmark(
    post_id: str,
    payload_in: Optional[ForumUserActionRequest] = Body(default=None),
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await coerce_router_payload(payload_in)
    req_email = str(payload.get("userEmail") or "").strip().lower()
    if req_email and req_email != caller_email and not is_admin:
        raise HTTPException(status_code=403, detail="Không thể lưu bài viết thay cho tài khoản khác.")
    user_email = req_email if (is_admin and req_email) else caller_email
    
    posts = load_server_forum_posts()
    post = next((p for p in posts if p.get("id") == post_id), None)
    if not post or (post.get("isHidden") and not is_admin and str(post.get("authorEmail") or "").strip().lower() != caller_email):
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết")
    
    bookmarks = post.get("bookmarkedByEmails", [])
    if user_email in bookmarks:
        bookmarks.remove(user_email)
        is_bookmarked = False
    else:
        bookmarks.append(user_email)
        is_bookmarked = True
        
    post["bookmarkedByEmails"] = bookmarks
    save_server_forum_posts(posts)
    _broadcast_forum_event("post_updated", {"postId": post_id, "post": post})
    return {"status": "success", "isBookmarked": is_bookmarked}

@router.post(
    "/forum/posts/{post_id}/comments",
    tags=["quanta_tool"],
    description="Thêm bình luận mới vào bài viết trên Diễn đàn.",
)
@router.post("/documents/forum/posts/{post_id}/comments")
async def add_forum_comment(
    post_id: str,
    payload_in: ForumCommentCreateRequest,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await coerce_router_payload(payload_in)
    content = str(payload.get("content", "")).strip()
    if not content:
        raise HTTPException(status_code=400, detail="Nội dung bình luận không được rỗng")
        
    posts = load_server_forum_posts()
    post = next((p for p in posts if p.get("id") == post_id), None)
    if not post or (post.get("isHidden") and not is_admin and str(post.get("authorEmail") or "").strip().lower() != caller_email):
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết")
    if post.get("commentsLocked") and not is_admin:
        raise HTTPException(status_code=403, detail="Quản trị viên đã khóa bình luận bài viết này.")
        
    comments = post.get("comments", [])
    comment_id = f"c-{int(time.time() * 1000)}"
    req_author = str(payload.get("authorEmail") or "").strip().lower()
    if req_author and req_author != caller_email and not is_admin:
        raise HTTPException(status_code=403, detail="Không thể bình luận thay cho tài khoản khác.")
    new_comment = {
        "id": comment_id,
        "authorEmail": req_author if (is_admin and req_author) else caller_email,
        "authorName": payload.get("authorName", "Giảng viên"),
        "authorAvatarUrl": payload.get("authorAvatarUrl", ""),
        "authorTitle": payload.get("authorTitle", "ThS."),
        "content": content,
        "timestamp": payload.get("timestamp", "Vừa xong"),
        "createdAt": _utc_iso_now()
    }
    comments.append(new_comment)
    post["comments"] = comments
    save_server_forum_posts(posts)
    _broadcast_forum_event("post_updated", {"postId": post_id, "post": post})
    return {"status": "success", "comment": new_comment, "totalComments": len(comments)}

@router.put("/forum/posts/{post_id}/comments/{comment_id}")
@router.put("/documents/forum/posts/{post_id}/comments/{comment_id}")
async def update_forum_comment(
    post_id: str,
    comment_id: str,
    payload_in: ForumCommentUpdateRequest,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    payload = await coerce_router_payload(payload_in)
    content = str(payload.get("content", "")).strip()
    if not content:
        raise HTTPException(status_code=400, detail="Nội dung bình luận không được rỗng")

    posts = load_server_forum_posts()
    post = next((p for p in posts if p.get("id") == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết")

    comments = post.get("comments", [])
    comment = next((c for c in comments if c.get("id") == comment_id), None)
    if not comment:
        raise HTTPException(status_code=404, detail="Không tìm thấy bình luận")
    _require_forum_owner_or_admin(user_info, comment.get("authorEmail"))

    comment["content"] = content
    comment["updatedAt"] = _utc_iso_now()
    post["comments"] = comments
    save_server_forum_posts(posts)
    _broadcast_forum_event("post_updated", {"postId": post_id, "post": post})
    return {"status": "success", "comment": comment}

@router.delete(
    "/forum/posts/{post_id}/comments/{comment_id}",
    tags=["quanta_tool"],
    description="Xóa bình luận khỏi bài viết trên Diễn đàn.",
)
@router.delete("/documents/forum/posts/{post_id}/comments/{comment_id}")
def delete_forum_comment(
    post_id: str,
    comment_id: str,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    posts = load_server_forum_posts()
    post = next((p for p in posts if p.get("id") == post_id), None)
    if not post:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết")
        
    comments = post.get("comments", [])
    idx = next((i for i, c in enumerate(comments) if c.get("id") == comment_id), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy bình luận")
    _require_forum_owner_or_admin(user_info, comments[idx].get("authorEmail"))
        
    deleted = comments.pop(idx)
    post["comments"] = comments
    save_server_forum_posts(posts)
    _broadcast_forum_event("post_updated", {"postId": post_id, "post": post})
    return {"status": "success", "deletedCommentId": comment_id, "totalComments": len(comments)}

@router.post("/forum/upload")
@router.post("/documents/forum/upload")
async def upload_forum_attachment(
    file: UploadFile = File(...),
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    _caller_ctx(user_info)
    if not file.filename:
        raise HTTPException(status_code=400, detail="Tên tệp không hợp lệ")

    raw_name = os.path.basename(file.filename.replace("\\", "/")).strip()
    if not raw_name:
        raise HTTPException(status_code=400, detail="Tên tệp không hợp lệ")
    ext = Path(raw_name).suffix.lower()
    if ext not in _FORUM_ALLOWED_EXTS:
        raise HTTPException(
            status_code=400,
            detail=f"Định dạng tệp '{ext or '(không có)'}' không được hỗ trợ trên Diễn đàn.",
        )

    clean_name = f"{int(time.time()*1000)}_{uuid.uuid4().hex[:12]}{ext}"
    base_dir = FORUM_ATTACHMENTS_DIR.resolve()
    target_path = (base_dir / clean_name).resolve()
    if os.path.commonpath([str(target_path), str(base_dir)]) != str(base_dir):
        raise HTTPException(status_code=400, detail="Đường dẫn tệp không hợp lệ.")

    def _write_chunk_sync(fh: Any, chunk: bytes) -> None:
        fh.write(chunk)

    total_bytes = 0
    fh = None
    try:
        FORUM_ATTACHMENTS_DIR.mkdir(parents=True, exist_ok=True)
        fh = await asyncio.to_thread(target_path.open, "wb")
        while True:
            chunk = await file.read(65536)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > MAX_FORUM_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail="Dung lượng tệp vượt quá giới hạn 15MB cho Diễn đàn.",
                )
            await asyncio.to_thread(_write_chunk_sync, fh, chunk)
    except HTTPException:
        if fh is not None:
            await asyncio.to_thread(fh.close)
            fh = None
        if target_path.exists():
            await asyncio.to_thread(target_path.unlink, missing_ok=True)
        raise
    except Exception as exc:
        if fh is not None:
            await asyncio.to_thread(fh.close)
            fh = None
        if target_path.exists():
            await asyncio.to_thread(target_path.unlink, missing_ok=True)
        logger.error(f"Forum upload failed: {exc}")
        raise HTTPException(status_code=500, detail="Không thể lưu tệp đính kèm.")
    finally:
        if fh is not None:
            await asyncio.to_thread(fh.close)

    file_size_mb = (
        f"{total_bytes / (1024 * 1024):.1f} MB"
        if total_bytes >= 1024 * 1024
        else f"{max(1, total_bytes // 1024)} KB"
    )
    download_url = f"/api/v1/documents/forum/attachments/{clean_name}"
    is_image = ext in _FORUM_IMAGE_EXTS

    return {
        "status": "success",
        "fileName": raw_name,
        "savedName": clean_name,
        "fileSize": file_size_mb,
        "downloadUrl": download_url,
        "isImage": is_image,
    }

@router.get("/forum/attachments/{file_name}")
@router.get("/documents/forum/attachments/{file_name}")
def download_forum_attachment(file_name: str):
    import urllib.parse
    unquoted = urllib.parse.unquote(file_name)
    target_path = _resolve_safe_attachment([FORUM_ATTACHMENTS_DIR, QGROUP_ATTACHMENTS_DIR], file_name)

    orig_name = unquoted.split("_", 1)[1] if "_" in unquoted else unquoted
    import mimetypes
    content_type, _ = mimetypes.guess_type(orig_name)
    content_type = content_type or "application/octet-stream"
    encoded_filename = urllib.parse.quote(orig_name)
    ascii_filename = orig_name.encode("ascii", "ignore").decode("ascii").strip() or "attachment"
    headers = {
        "Content-Disposition": f"attachment; filename=\"{ascii_filename}\"; filename*=UTF-8''{encoded_filename}",
        "X-Content-Type-Options": "nosniff",
        "Access-Control-Allow-Origin": "*",
    }
    return FileResponse(target_path, media_type=content_type, headers=headers)


