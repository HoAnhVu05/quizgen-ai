# -*- coding: utf-8 -*-
"""
Zero-Hallucination Media Grounding Guard (Đợt C4.5 — Hạng mục 7):
- Chặn AI tự bịa URL ảnh/tệp bên ngoài (vd Unsplash/Imgur/example.com) không có trong
  `user_message` và không có trong `ctx["_chatAttachments"]`.
- Nếu `ctx["_chatAttachments"]` có ảnh/tệp thật hợp lệ -> thay thế (ground) bằng URL thật đó.
- Nếu không có media thật -> trả mã lỗi `MISSING_MEDIA_ATTACHMENT`.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

_RASTER_EXT_RE = re.compile(r"\.(?:png|jpe?g|webp|gif)(?:\?|$)", re.IGNORECASE)
_IMAGE_PLACEHOLDER_RE = re.compile(r"\$IMAGE_\d+\$", re.IGNORECASE)

_USER_MEDIA_INTENT_RE = re.compile(
    r"(?:\b(?:đăng|gửi|tải|chia\s*sẻ|đính\s*kèm|kèm)\b[^\n]{0,40}\b(?:ảnh|hình|tấm\s+ảnh|bức\s+ảnh|avatar|file|tệp)\b)"
    r"|(?:\b(?:tấm\s+ảnh|bức\s+ảnh|ảnh\s+này|ảnh\s+vừa\s+gửi|ảnh\s+mới\s+gửi|hình\s+này|hình\s+vừa\s+gửi|file\s+này|file\s+vừa\s+gửi|tệp\s+vừa\s+gửi)\b)",
    re.IGNORECASE,
)


def is_raster_media_att(att: Any) -> bool:
    if not isinstance(att, dict):
        return False
    mime = str(att.get("mimeType") or att.get("mime_type") or att.get("type") or "").lower().strip()
    if mime.startswith("image/") and "svg" not in mime:
        return True
    name = str(att.get("name") or att.get("fileName") or "").lower().strip()
    if _RASTER_EXT_RE.search(name):
        return True
    url = str(att.get("url") or att.get("fileUrl") or att.get("data") or "").lower().strip()
    if url.startswith("data:image/") and "svg" not in url[:32]:
        return True
    if _RASTER_EXT_RE.search(url):
        return True
    return False


def get_context_chat_attachments(ctx: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not isinstance(ctx, dict):
        return []
    raw = ctx.get("_chatAttachments") or ctx.get("chatAttachments") or []
    return [a for a in raw if isinstance(a, dict)] if isinstance(raw, list) else []


def _collect_trusted_urls(ctx: Optional[Dict[str, Any]]) -> List[str]:
    out: List[str] = []
    for att in get_context_chat_attachments(ctx):
        for k in ("url", "fileUrl", "downloadUrl", "attachmentDownloadUrl"):
            val = str(att.get(k) or "").strip()
            if val and val not in out:
                out.append(val)
    return out


def _pick_real_context_url(ctx: Optional[Dict[str, Any]], *, prefer_image: bool) -> Optional[str]:
    atts = get_context_chat_attachments(ctx)
    if prefer_image:
        for att in atts:
            if is_raster_media_att(att):
                u = str(att.get("url") or att.get("fileUrl") or "").strip()
                if u:
                    return u
    for att in atts:
        u = str(att.get("url") or att.get("fileUrl") or att.get("downloadUrl") or "").strip()
        if u:
            return u
    return None


def is_trusted_media_url(raw_url: str, ctx: Optional[Dict[str, Any]], user_message: str = "") -> bool:
    u = str(raw_url or "").strip()
    if not u:
        return True
    if _IMAGE_PLACEHOLDER_RE.search(u):
        return False
    if u.startswith("/api/v1/"):
        return True
    if u in _collect_trusted_urls(ctx):
        return True
    if user_message and u in user_message:
        return True
    return False


def validate_or_ground_media_url(
    raw_url: Any,
    ctx: Optional[Dict[str, Any]],
    user_message: str = "",
    *,
    prefer_image: bool = True,
) -> Tuple[Optional[str], Optional[str]]:
    """
    Trả về `(grounded_url, error_code)`.
    - URL rỗng -> `(None, None)`.
    - URL nội bộ `/api/v1/...`, có trong `ctx["_chatAttachments"]`, hoặc nguyên văn trong `user_message` -> giữ nguyên.
    - URL ngoài bịa / `$IMAGE_n$` -> thay bằng URL thật trong `ctx["_chatAttachments"]`, nếu không có -> `(None, "MISSING_MEDIA_ATTACHMENT")`.
    """
    u = str(raw_url or "").strip()
    if not u:
        return None, None
    if is_trusted_media_url(u, ctx, user_message):
        return u, None
    fallback_url = _pick_real_context_url(ctx, prefer_image=prefer_image)
    if fallback_url:
        return fallback_url, None
    return None, "MISSING_MEDIA_ATTACHMENT"


def validate_and_ground_attachment_list(
    raw_list: List[Any],
    ctx: Optional[Dict[str, Any]],
    user_message: str = "",
) -> Tuple[List[Any], Optional[str]]:
    """
    Xác thực và ground mọi URL bên trong danh sách `attachment` / `attachments`.
    Nếu bất kỳ phần tử nào chứa URL bịa ngoài mà không thể ground sang `ctx["_chatAttachments"]`,
    trả về `([], "MISSING_MEDIA_ATTACHMENT")`.
    """
    url_keys = ("url", "fileUrl", "imageUrl", "attachmentUrl", "attachmentDownloadUrl", "downloadUrl")
    out: List[Any] = []
    for item in raw_list:
        if not isinstance(item, dict):
            out.append(item)
            continue
        item_copy = dict(item)
        item_is_raster = is_raster_media_att(item_copy)
        for key in url_keys:
            raw_val = item_copy.get(key)
            if raw_val is None or not str(raw_val).strip():
                continue
            prefer_image = (key == "imageUrl") or item_is_raster
            g_url, g_err = validate_or_ground_media_url(raw_val, ctx, user_message, prefer_image=prefer_image)
            if g_err:
                return [], g_err
            if g_url:
                item_copy[key] = g_url
            else:
                item_copy.pop(key, None)
        out.append(item_copy)
    return out, None


def user_requests_media_post(user_message: str) -> bool:
    msg = str(user_message or "").strip()
    if not msg:
        return False
    return bool(_USER_MEDIA_INTENT_RE.search(msg))
