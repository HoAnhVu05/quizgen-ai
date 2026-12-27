# -*- coding: utf-8 -*-
"""Forum comments, likes/bookmarks & attachment upload/download routes."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import FileResponse

from ..auth import get_optional_user_info, require_authenticated_user
from ..storage_helpers import (
    FORUM_ATTACHMENTS_DIR,
    QGROUP_ATTACHMENTS_DIR,
    _format_file_size,
    _resolve_safe_attachment,
    coerce_router_payload,
    get_system_avatar_map,
    load_server_forum_posts,
    save_server_forum_posts,
)
logger = logging.getLogger("document-service")


_FACADE_MODULE: Any = None


def _fm():
    return _FACADE_MODULE or sys.modules.get(f"{__package__}.forum")
from .forum_events import (
    ForumCommentCreateRequest,
    ForumCommentUpdateRequest,
    ForumUserActionRequest,
    _broadcast_forum_event,
    _caller_ctx,
    _utc_iso_now,
)

router = APIRouter()
MAX_FORUM_UPLOAD_BYTES = 15 * 1024 * 1024
_FORUM_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
_FORUM_ALLOWED_EXTS = _FORUM_IMAGE_EXTS | {
    ".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".txt", ".csv", ".zip",
}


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
    _fm()._require_forum_owner_or_admin(user_info, comment.get("authorEmail"))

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
    _fm()._require_forum_owner_or_admin(user_info, comments[idx].get("authorEmail"))
        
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
    base_dir = _fm().FORUM_ATTACHMENTS_DIR.resolve()
    target_path = (base_dir / clean_name).resolve()
    if os.path.commonpath([str(target_path), str(base_dir)]) != str(base_dir):
        raise HTTPException(status_code=400, detail="Đường dẫn tệp không hợp lệ.")

    def _write_chunk_sync(fh: Any, chunk: bytes) -> None:
        fh.write(chunk)

    total_bytes = 0
    fh = None
    try:
        _fm().FORUM_ATTACHMENTS_DIR.mkdir(parents=True, exist_ok=True)
        fh = await asyncio.to_thread(target_path.open, "wb")
        while True:
            chunk = await file.read(65536)
            if not chunk:
                break
            total_bytes += len(chunk)
            if total_bytes > _fm().MAX_FORUM_UPLOAD_BYTES:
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
    target_path = _resolve_safe_attachment([_fm().FORUM_ATTACHMENTS_DIR, QGROUP_ATTACHMENTS_DIR], file_name)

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


