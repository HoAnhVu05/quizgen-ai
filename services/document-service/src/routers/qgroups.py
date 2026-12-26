import asyncio
import os
import re
import shutil
import time
import json
import uuid
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Any, Tuple, Union

from fastapi import APIRouter, File, HTTPException, UploadFile, Depends, Query, status, Body, Request, Header
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from ..database import get_db, SessionLocal
from ..models import DocumentDB
from ..auth import get_current_user_id, get_optional_user_id, get_optional_user_info, require_authenticated_user
from ..storage_helpers import (
    QGROUP_LOCK,
    STORAGE_DIR,
    QGROUP_ATTACHMENTS_DIR,
    FORUM_ATTACHMENTS_DIR,
    _format_file_size,
    _resolve_safe_attachment,
    get_system_avatar_map,
    collect_group_target_emails,
    load_server_qgroups,
    save_server_qgroups,
    enforce_group_kind_invariants,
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


class QGroupUpsertRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    code: Optional[str] = None
    name: Optional[str] = None
    description: Optional[str] = None
    department: Optional[str] = None
    ownerEmail: Optional[str] = None
    directPartnerEmail: Optional[str] = None
    members: Optional[List[str]] = None
    messages: Optional[List[Dict[str, Any]]] = None
    isDirect: Optional[bool] = None
    isStudyChannel: Optional[bool] = None
    type: Optional[str] = None
    joinPolicy: Optional[str] = None
    groups: Optional[List[Dict[str, Any]]] = None


class QGroupMessageCreateRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: Optional[str] = None
    senderEmail: Optional[str] = None
    senderName: Optional[str] = None
    senderRole: Optional[str] = None
    senderAvatarUrl: Optional[str] = None
    content: Optional[str] = None
    text: Optional[str] = None
    isSystem: Optional[bool] = None
    timestamp: Optional[str] = None
    attachment: Optional[Dict[str, Any]] = None
    attachments: Optional[List[Dict[str, Any]]] = None


class QGroupMemberAddRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    email: Optional[str] = None
    userEmail: Optional[str] = None
    targetEmail: Optional[str] = None
    name: Optional[str] = None
    userName: Optional[str] = None
    fullName: Optional[str] = None
    inviterName: Optional[str] = None
    group: Optional[Dict[str, Any]] = None


class QGroupPatchRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    name: Optional[str] = None
    description: Optional[str] = None
    department: Optional[str] = None
    joinPolicy: Optional[str] = None
    members: Optional[List[str]] = None
    memberCount: Optional[int] = None
    muted: Optional[bool] = None
    pinned: Optional[bool] = None
    pinnedBy: Optional[List[str]] = None
    group: Optional[Dict[str, Any]] = None


class QGroupDisbandRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    ownerEmail: Optional[str] = None


class QGroupLeaveRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    userEmail: Optional[str] = None
    userName: Optional[str] = None

MAX_CHAT_ATTACHMENT_BYTES = 25 * 1024 * 1024
_VIDEO_MIN_COMPRESS_BYTES = 3 * 1024 * 1024
_VIDEO_COMPRESS_SEMS: Dict[int, asyncio.Semaphore] = {}


def _get_video_compress_sem() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    key = id(loop)
    sem = _VIDEO_COMPRESS_SEMS.get(key)
    if sem is None:
        sem = asyncio.Semaphore(1)
        _VIDEO_COMPRESS_SEMS[key] = sem
    return sem


async def _maybe_compress_video(
    disk_path: Path,
    disk_name: str,
    orig_name: str,
    content_type: str,
    orig_size: int,
) -> Tuple[Path, str, str, str, int]:
    """
    Nén tối ưu video ở Backend bằng ffmpeg (H.264 CRF 23 + faststart, tối đa 1080p),
    tuần tự qua Semaphore(1) để giữ RAM an toàn; tự fallback giữ nguyên file gốc nếu không có ffmpeg hoặc không nhẹ hơn.
    """
    if orig_size <= _VIDEO_MIN_COMPRESS_BYTES or not shutil.which("ffmpeg"):
        return disk_path, disk_name, orig_name, content_type, orig_size

    out_name = f"{disk_path.stem}_opt.mp4"
    out_path = disk_path.with_name(out_name)

    async with _get_video_compress_sem():
        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(
                "ffmpeg",
                "-y",
                "-i",
                str(disk_path),
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-vf",
                "scale='min(1920,iw)':'min(1080,ih)':force_original_aspect_ratio=decrease,scale=trunc(iw/2)*2:trunc(ih/2)*2",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                "-threads",
                "2",
                str(out_path),
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr_bytes = await asyncio.wait_for(proc.communicate(), timeout=120.0)
            if proc.returncode == 0 and out_path.exists():
                opt_size = out_path.stat().st_size
                if 0 < opt_size < int(orig_size * 0.92):
                    await asyncio.to_thread(disk_path.unlink, missing_ok=True)
                    base_orig = os.path.splitext(orig_name)[0] or "video"
                    return out_path, out_name, f"{base_orig}.mp4", "video/mp4", opt_size
            else:
                err_tail = (stderr_bytes or b"").decode("utf-8", errors="ignore")[-200:]
                logger.warning(f"ffmpeg compress skipped ({proc.returncode}): {err_tail}")
        except asyncio.TimeoutError:
            logger.warning(f"ffmpeg compress timed out for {disk_name}, keeping raw upload")
            if proc and proc.returncode is None:
                try:
                    proc.kill()
                except Exception:
                    pass
        except Exception as exc:
            logger.warning(f"ffmpeg compress fallback for {disk_name}: {exc}")

        if out_path.exists():
            await asyncio.to_thread(out_path.unlink, missing_ok=True)

    return disk_path, disk_name, orig_name, content_type, orig_size


def _write_upload_chunk_sync(fh: Any, chunk: bytes) -> None:
    fh.write(chunk)


def _caller_ctx(user_info: Any) -> Tuple[str, bool]:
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


def _is_group_member(g: Dict[str, Any], email: str) -> bool:
    clean = str(email or "").strip().lower()
    if not clean:
        return False
    if _is_direct_group(g):
        owner = str(g.get("ownerEmail") or "").strip().lower()
        partner = str(g.get("directPartnerEmail") or "").strip().lower()
        pair = set(_normalize_members([], owner, partner))
        if len(pair) < 2:
            pair = set(_normalize_members(g.get("members"), owner, partner)[:2])
        return clean in pair
    allowed = set(_normalize_members(g.get("members"), g.get("ownerEmail")))
    return clean in allowed


def _is_group_owner(g: Dict[str, Any], email: str) -> bool:
    clean = str(email or "").strip().lower()
    return bool(clean) and clean == str(g.get("ownerEmail") or "").strip().lower()


def _safe_group_preview(g: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": g.get("id"),
        "code": g.get("code") or g.get("id"),
        "name": g.get("name") or "Nhóm Q-Group",
        "description": g.get("description") or "",
        "department": g.get("department") or "",
        "ownerName": g.get("ownerName") or "Trưởng nhóm",
        "memberCount": g.get("memberCount") or len(g.get("members") or []),
        "joinPolicy": g.get("joinPolicy") or "open",
    }


@router.post("/documents/qgroups/upload-attachment")
@router.post("/qgroups/upload-attachment")
async def upload_qgroup_attachment(
    file: UploadFile = File(...),
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    _caller_ctx(user_info)
    orig_name = file.filename or "file"
    safe_base = "".join(c if (c.isalnum() or c in "._-") else "_" for c in orig_name)
    safe_base = re.sub(r'_+', '_', safe_base).strip('._')
    if not safe_base:
        safe_base = "attachment"
    disk_name = f"{uuid.uuid4().hex[:8]}_{safe_base}"
    disk_path = QGROUP_ATTACHMENTS_DIR / disk_name

    size_bytes = 0
    try:
        def _open_wb():
            return disk_path.open("wb")

        fh = await asyncio.to_thread(_open_wb)
        try:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size_bytes += len(chunk)
                if size_bytes > MAX_CHAT_ATTACHMENT_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Dung lượng tệp vượt quá giới hạn tối đa 25MB ({size_bytes / (1024*1024):.1f} MB).",
                    )
                await asyncio.to_thread(_write_upload_chunk_sync, fh, chunk)
        finally:
            await asyncio.to_thread(fh.close)

        content_type = file.content_type or "application/octet-stream"
        is_image = content_type.startswith("image/")
        is_video = content_type.startswith("video/")
        is_audio = content_type.startswith("audio/")

        if is_video:
            disk_path, disk_name, orig_name, content_type, size_bytes = await _maybe_compress_video(
                disk_path, disk_name, orig_name, content_type, size_bytes
            )

        formatted_size = (
            f"{size_bytes / (1024 * 1024):.1f} MB"
            if size_bytes > 1024 * 1024
            else f"{max(1, round(size_bytes / 1024))} KB"
        )
        att_type = "image" if is_image else "video" if is_video else "audio" if is_audio else "file"

        file_url = f"/api/v1/documents/qgroups/attachments/{disk_name}"
        return {
            "status": "success",
            "fileUrl": file_url,
            "name": orig_name,
            "size": formatted_size,
            "type": att_type,
            "fileType": content_type,
        }
    except HTTPException:
        if disk_path.exists():
            await asyncio.to_thread(disk_path.unlink, missing_ok=True)
        raise
    except Exception as e:
        if disk_path.exists():
            await asyncio.to_thread(disk_path.unlink, missing_ok=True)
        logger.error(f"Error uploading qgroup attachment: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/documents/qgroups/attachments/{filename}")
@router.get("/qgroups/attachments/{filename}")
async def get_qgroup_attachment(filename: str, download: bool = False):
    import urllib.parse
    unquoted_name = urllib.parse.unquote(filename)
    file_path = _resolve_safe_attachment([QGROUP_ATTACHMENTS_DIR, FORUM_ATTACHMENTS_DIR], filename)

    orig_name = unquoted_name.split("_", 1)[1] if "_" in unquoted_name else unquoted_name
    import mimetypes
    content_type, _ = mimetypes.guess_type(orig_name)

    # Audio/Video explicit MIME types override
    AUDIO_EXT_MAP = {
        ".webm": "audio/webm",
        ".weba": "audio/webm",
        ".ogg": "audio/ogg",
        ".wav": "audio/wav",
        ".mp3": "audio/mpeg",
        ".m4a": "audio/aac",
        ".aac": "audio/aac",
        ".mp4": "video/mp4",
        ".mov": "video/quicktime",
        ".mkv": "video/x-matroska",
    }
    ext = file_path.suffix.lower()
    if ext in AUDIO_EXT_MAP:
        content_type = AUDIO_EXT_MAP[ext]
    elif not content_type:
        content_type = "application/octet-stream"

    # Prevent Stored XSS via inline active content (HTML/SVG/JS)
    UNSAFE_INLINE_EXTS = {".html", ".htm", ".svg", ".xhtml", ".xml", ".js", ".mjs"}
    disp_type = "attachment" if (download or ext in UNSAFE_INLINE_EXTS) else "inline"
    encoded_filename = urllib.parse.quote(orig_name)
    ascii_filename = orig_name.encode("ascii", "ignore").decode("ascii").strip() or "attachment"
    headers = {
        "Content-Disposition": f"{disp_type}; filename=\"{ascii_filename}\"; filename*=UTF-8''{encoded_filename}",
        "Accept-Ranges": "bytes",
        "X-Content-Type-Options": "nosniff",
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Expose-Headers": "Content-Range, Content-Length, Accept-Ranges",
    }
    return FileResponse(file_path, media_type=content_type, headers=headers)

def _normalize_members(raw_members: Any, *extra_emails: Optional[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for item in [*(raw_members or []), *extra_emails]:
        clean = str(item or "").strip().lower()
        if clean and clean != "system" and clean not in seen:
            seen.add(clean)
            out.append(clean)
    return out


def _merge_messages_preserve(existing_msgs: Any, incoming_msgs: Any) -> List[Dict[str, Any]]:
    merged: List[Dict[str, Any]] = []
    by_id: Dict[str, int] = {}
    for m in [*(existing_msgs or []), *(incoming_msgs or [])]:
        if not isinstance(m, dict):
            continue
        mid = str(m.get("id") or "").strip()
        if mid and mid in by_id:
            prev = merged[by_id[mid]]
            merged_read = _normalize_members(prev.get("readBy"), *(m.get("readBy") or []))
            combined = {**prev, **m}
            if merged_read:
                combined["readBy"] = merged_read
            merged[by_id[mid]] = combined
        else:
            if mid:
                by_id[mid] = len(merged)
            merged.append(m)
    return merged


def _is_direct_group(g: Dict[str, Any]) -> bool:
    gid = str(g.get("id") or "").strip().lower()
    gcode = str(g.get("code") or "").strip().upper()
    if gid.startswith("qg-") or gid.startswith("sgrp-") or gcode.startswith("QGRP-") or bool(g.get("isStudyChannel")):
        return False
    return bool(g.get("isDirect") or g.get("type") == "direct" or gid.startswith("dm-"))


def _dm_pair_key(g: Dict[str, Any]) -> str:
    if not _is_direct_group(g):
        return ""
    owner = str(g.get("ownerEmail") or "").strip().lower()
    partner = str(g.get("directPartnerEmail") or "").strip().lower()
    pair = _normalize_members([], owner, partner)
    if len(pair) < 2:
        pair = _normalize_members(g.get("members"), owner, partner)[:2]
    if not pair:
        return ""
    return "dm::" + "::".join(sorted(pair))


def _merge_group_non_destructive(existing: Dict[str, Any], incoming: Dict[str, Any]) -> Dict[str, Any]:
    """Hợp nhất metadata nhóm khi client sync: TUYỆT ĐỐI KHÔNG nhận/merge `messages` từ client trên phòng đã tồn tại."""
    if _is_direct_group(existing) != _is_direct_group(incoming):
        return enforce_group_kind_invariants(dict(existing))
    safe_incoming = {k: v for k, v in incoming.items() if k not in ("messages", "id", "isDirect", "type")}
    merged = {**existing, **safe_incoming}
    merged["id"] = existing.get("id")
    owner_email = str(safe_incoming.get("ownerEmail") or existing.get("ownerEmail") or "").strip().lower()
    partner_email = str(safe_incoming.get("directPartnerEmail") or existing.get("directPartnerEmail") or "").strip().lower()
    if not _is_direct_group(merged):
        merged_members = _normalize_members(existing.get("members"), *(safe_incoming.get("members") or []), owner_email)
    else:
        merged_members = _normalize_members(existing.get("members"), *(safe_incoming.get("members") or []), owner_email, partner_email)
    merged["members"] = merged_members
    merged["memberCount"] = len(merged_members)
    if "pinnedBy" in safe_incoming:
        merged["pinnedBy"] = _normalize_members(safe_incoming.get("pinnedBy"))
    merged["messages"] = list(existing.get("messages") or [])
    existing_reqs = existing.get("pendingRequests") or []
    incoming_reqs = safe_incoming.get("pendingRequests") or []
    if existing_reqs or incoming_reqs:
        req_map: Dict[str, Dict[str, Any]] = {}
        for r in [*existing_reqs, *incoming_reqs]:
            if isinstance(r, dict):
                rkey = str(r.get("email") or r.get("id") or "").strip().lower()
                if rkey:
                    req_map[rkey] = r
        merged["pendingRequests"] = list(req_map.values())
    merged["updatedAt"] = max(int(existing.get("updatedAt") or 0), int(safe_incoming.get("updatedAt") or 0), int(time.time() * 1000))
    return enforce_group_kind_invariants(merged)


def _find_group(groups: list, group_id: str, *, allow_code_fallback: bool = False) -> Optional[Dict[str, Any]]:
    raw_key = str(group_id or "").strip()
    if not raw_key:
        return None
    by_id = next((g for g in groups if str(g.get("id") or "").strip() == raw_key), None)
    if by_id is not None or not allow_code_fallback:
        return by_id
    upper_key = raw_key.upper()
    return next(
        (
            g
            for g in groups
            if not _is_direct_group(g) and str(g.get("code") or "").strip().upper() == upper_key
        ),
        None,
    )


@router.get(
    "/qgroups",
    tags=["quanta_tool"],
    description="Lấy danh sách hội nhóm Q-Group và cuộc trò chuyện 1-1 của giảng viên.",
)
@router.get("/documents/qgroups")
def get_qgroups(
    email: Optional[str] = Query(None),
    query: Optional[str] = Query(None, description="Lọc theo tên nhóm hoặc đối tác"),
    limit: Optional[int] = Query(None, ge=1, le=200, description="Giới hạn số nhóm trả về"),
    include_messages: bool = Query(True, description="Có trả kèm lịch sử tin nhắn hay chỉ metadata nhóm"),
    request: Request = None,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    caller_role = str(user_info.get("role") or "").strip().lower()
    groups = load_server_qgroups()
    if is_admin:
        user_email = (email or "").strip().lower() or None
    else:
        user_email = caller_email
    filtered = groups
    if user_email:
        clean = user_email.strip().lower()
        filtered = [
            g for g in groups
            if (
                clean == (g.get("ownerEmail") or "").strip().lower()
                or clean == (g.get("directPartnerEmail") or "").strip().lower()
                or clean in [str(m).strip().lower() for m in g.get("members", [])]
            )
            and not (
                (bool(g.get("isStudyChannel")) or str(g.get("id") or "").strip().lower().startswith("sgrp-"))
                and caller_role in ("lecturer", "head_of_department", "admin", "super_admin")
                and clean != (g.get("ownerEmail") or "").strip().lower()
                and clean not in [str(m).strip().lower() for m in g.get("members", [])]
            )
        ]
    elif not is_admin:
        filtered = []

    kw = query.strip().lower() if isinstance(query, str) else ""
    limit_val = limit if (isinstance(limit, int) and not isinstance(limit, bool)) else None
    inc_msgs = bool(include_messages) if isinstance(include_messages, bool) else True
    if kw:
        filtered = [
            g for g in filtered
            if kw in str(g.get("name") or "").lower()
            or kw in str(g.get("directPartnerName") or "").lower()
            or kw in str(g.get("directPartnerEmail") or "").lower()
            or kw in str(g.get("ownerName") or "").lower()
            or kw in str(g.get("code") or "").lower()
        ]
    if limit_val is not None:
        filtered = filtered[:limit_val]

    # Luôn đồng bộ avatar mới nhất từ hệ thống (kể cả khi người dùng đổi hoặc gỡ ảnh đại diện)
    avatar_map = get_system_avatar_map()
    out_groups: List[Dict[str, Any]] = []
    for g in filtered:
        g_out = dict(g)
        if not g_out.get("isDirect"):
            norm_mems = _normalize_members(g_out.get("members"), g_out.get("ownerEmail"))
            g_out["members"] = norm_mems
            g_out["memberCount"] = len(norm_mems)
        msgs = g_out.get("messages") if isinstance(g_out.get("messages"), list) else []
        g_out["messageCount"] = len(msgs)
        if avatar_map:
            if g_out.get("isDirect"):
                p_email = (g_out.get("directPartnerEmail") or "").strip().lower()
                o_email = (g_out.get("ownerEmail") or "").strip().lower()
                if p_email in avatar_map:
                    g_out["directPartnerAvatarUrl"] = avatar_map[p_email]
                if o_email in avatar_map:
                    g_out["ownerAvatarUrl"] = avatar_map[o_email]
            if inc_msgs:
                for m in msgs:
                    s_email = (m.get("senderEmail") or "").strip().lower()
                    if s_email in avatar_map:
                        m["senderAvatarUrl"] = avatar_map[s_email]
        if not inc_msgs:
            g_out["messages"] = []
        out_groups.append(g_out)
    return out_groups

@router.post(
    "/qgroups",
    tags=["quanta_tool"],
    description="Tạo mới hoặc đồng bộ cập nhật thông tin hội nhóm Q-Group.",
)
@router.post("/documents/qgroups")
async def save_qgroups_endpoint(
    payload_in: Union[QGroupUpsertRequest, List[QGroupUpsertRequest]],
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    actor_email, is_admin = _caller_ctx(user_info)
    payload: Any = await coerce_router_payload(payload_in)
    with QGROUP_LOCK:
        current = load_server_qgroups()
        current_by_id = {str(g.get("id") or "").strip(): i for i, g in enumerate(current) if g.get("id")}
        current_by_dm = {_dm_pair_key(g): i for i, g in enumerate(current) if _dm_pair_key(g)}
        current_by_code = {
            str(g.get("code") or "").strip().upper(): i
            for i, g in enumerate(current)
            if not _is_direct_group(g) and str(g.get("code") or "").strip()
        }

        def _upsert_one(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
            gid = str(item.get("id") or "").strip()
            gcode = str(item.get("code") or "").strip().upper()
            item_is_direct = _is_direct_group(item)
            match_idx = current_by_id.get(gid) if gid else None
            if match_idx is not None and _is_direct_group(current[match_idx]) != item_is_direct:
                match_idx = None
            if match_idx is None and item_is_direct:
                dm_key = _dm_pair_key(item)
                if dm_key:
                    match_idx = current_by_dm.get(dm_key)
            if match_idx is None and (not item_is_direct) and gcode:
                cand_idx = current_by_code.get(gcode)
                if cand_idx is not None and not _is_direct_group(current[cand_idx]):
                    match_idx = cand_idx
            if match_idx is not None:
                existing_g = current[match_idx]
                if not is_admin and not _is_group_member(existing_g, actor_email):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Bạn không phải thành viên của nhóm này.",
                    )
                safe_item = dict(item)
                if not is_admin and not _is_group_owner(existing_g, actor_email):
                    # Non-owner member sync cannot overwrite ownership/policy/members
                    for restricted_k in ("ownerEmail", "joinPolicy", "isLocked", "members", "memberCount"):
                        safe_item.pop(restricted_k, None)
                merged = _merge_group_non_destructive(existing_g, safe_item)
                current[match_idx] = merged
                return merged
            else:
                item_copy = dict(item)
                if item_is_direct:
                    dm_participants = set(_normalize_members(
                        item_copy.get("members"),
                        item_copy.get("ownerEmail"),
                        item_copy.get("directPartnerEmail"),
                    ))
                    if not is_admin and actor_email not in dm_participants:
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Không thể tạo hội thoại 1-1 thay cho tài khoản khác.",
                        )
                    owner = str(item_copy.get("ownerEmail") or actor_email).strip().lower()
                else:
                    owner = (
                        str(item_copy.get("ownerEmail") or actor_email).strip().lower()
                        if is_admin
                        else actor_email
                    )
                item_copy["ownerEmail"] = owner
                if not item_copy.get("name") and item_copy.get("groupName"):
                    item_copy["name"] = str(item_copy.get("groupName") or "").strip()
                raw_mems = item_copy.get("members")
                if isinstance(raw_mems, str):
                    item_copy["members"] = [m.strip().lower() for m in raw_mems.split(",") if m.strip()]
                if not item_is_direct:
                    item_copy["members"] = _normalize_members(item_copy.get("members"), owner)
                    item_copy["memberCount"] = len(item_copy["members"])
                    if "isDirect" not in item_copy:
                        item_copy["isDirect"] = False
                    if "isStudyChannel" not in item_copy:
                        item_copy["isStudyChannel"] = str(item_copy.get("id") or "").strip().lower().startswith("sgrp-")
                    if not str(item_copy.get("code") or "").strip():
                        item_copy["code"] = f"QG-{int(time.time() * 1000) % 1000000}"
                # Phòng mới tạo chỉ giữ lại tin nhắn hệ thống khởi tạo (không cho phép bơm tin nhắn chat qua POST /documents/qgroups)
                raw_msgs = item_copy.get("messages") if isinstance(item_copy.get("messages"), list) else []
                item_gid = gid or f"qg-{int(time.time() * 1000)}"
                item_copy["id"] = item_gid
                item_copy["messages"] = [
                    {**m, "groupId": item_gid}
                    for m in raw_msgs
                    if isinstance(m, dict) and bool(m.get("isSystem"))
                ]
                cleaned_item = enforce_group_kind_invariants(item_copy)
                new_idx = len(current)
                current.append(cleaned_item)
                current_by_id[str(cleaned_item.get("id") or "").strip()] = new_idx
                new_dm_key = _dm_pair_key(cleaned_item)
                if new_dm_key:
                    current_by_dm[new_dm_key] = new_idx
                elif (not _is_direct_group(cleaned_item)) and str(cleaned_item.get("code") or "").strip():
                    current_by_code[str(cleaned_item.get("code") or "").strip().upper()] = new_idx
                return cleaned_item

        if isinstance(payload, list):
            touched_targets: set[str] = set()
            touched_groups: List[Dict[str, Any]] = []
            for g in payload:
                if isinstance(g, dict):
                    saved_g = _upsert_one(g)
                    if saved_g is not None:
                        touched_groups.append(saved_g)
                        touched_targets.update(collect_group_target_emails(saved_g))
            save_server_qgroups(
                current,
                event_type="qgroup.updated",
                target_emails=sorted(touched_targets) if touched_targets else None,
                emit_event=bool(touched_targets),
            )
            return {"status": "success", "count": len(touched_groups), "data": touched_groups}
        elif isinstance(payload, dict):
            if "groups" in payload and isinstance(payload["groups"], list):
                touched_targets = set()
                touched_groups = []
                for g in payload["groups"]:
                    if isinstance(g, dict):
                        saved_g = _upsert_one(g)
                        if saved_g is not None:
                            touched_groups.append(saved_g)
                            touched_targets.update(collect_group_target_emails(saved_g))
                save_server_qgroups(
                    current,
                    event_type="qgroup.updated",
                    target_emails=sorted(touched_targets) if touched_targets else None,
                    emit_event=bool(touched_targets),
                )
                return {"status": "success", "count": len(touched_groups), "data": touched_groups}
            else:
                saved_g = _upsert_one(payload)
                if saved_g is not None:
                    targets = collect_group_target_emails(saved_g)
                    save_server_qgroups(
                        current,
                        event_type="qgroup.updated",
                        event_payload={"groupId": saved_g.get("id") or saved_g.get("code")},
                        target_emails=targets or None,
                        actor_email=saved_g.get("ownerEmail"),
                    )
                    return {"status": "success", "id": saved_g.get("id"), "group": saved_g, "data": [saved_g]}
    return {"status": "error", "message": "Invalid payload format"}

@router.post(
    "/qgroups/{group_id}/messages",
    tags=["quanta_tool"],
    description="Gửi tin nhắn mới vào nhóm Q-Group hoặc phòng trò chuyện 1-1.",
)
@router.post("/documents/qgroups/{group_id}/messages")
async def add_qgroup_message(
    group_id: str,
    payload_in: QGroupMessageCreateRequest,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    msg = await coerce_router_payload(payload_in)
    msg_id = str(msg.get("id") or "").strip()

    req_sender = str(msg.get("senderEmail") or "").strip().lower()
    req_is_sys = bool(msg.get("isSystem"))
    if not is_admin:
        if req_is_sys or req_sender == "system":
            raise HTTPException(status_code=403, detail="Không được giả mạo tin nhắn hệ thống.")
        if req_sender and req_sender != caller_email:
            raise HTTPException(status_code=403, detail="Không thể gửi tin nhắn thay cho tài khoản khác.")
        msg["senderEmail"] = caller_email
        msg["isSystem"] = False
        msg["senderRole"] = str(user_info.get("role") or "lecturer")
    else:
        if not req_sender:
            msg["senderEmail"] = caller_email

    # Bổ sung senderAvatarUrl tự động từ hệ thống nếu chưa có
    if not msg.get("senderAvatarUrl") and msg.get("senderEmail"):
        avatar_map = get_system_avatar_map()
        s_email = str(msg.get("senderEmail")).strip().lower()
        if s_email in avatar_map:
            msg["senderAvatarUrl"] = avatar_map[s_email]

    with QGROUP_LOCK:
        groups = load_server_qgroups()
        now_ms = int(time.time() * 1000)
        g = _find_group(groups, group_id, allow_code_fallback=False)
        if g:
            if g.get("isLocked") and not is_admin:
                raise HTTPException(status_code=403, detail="Nhóm này đang bị Quản trị viên tạm khóa nhắn tin.")
            s_em = str(msg.get("senderEmail") or "").strip().lower()
            is_sys = bool(msg.get("isSystem"))
            if not (is_admin and is_sys and s_em == "system"):
                if _is_direct_group(g):
                    if not is_admin and not _is_group_member(g, s_em):
                        raise HTTPException(status_code=403, detail="Chỉ 2 người trong cuộc trò chuyện 1-1 mới được phép gửi tin nhắn.")
                else:
                    if not is_admin and not _is_group_member(g, s_em):
                        raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
            if "messages" not in g or not isinstance(g["messages"], list):
                g["messages"] = []
            # Chống trùng lặp tin nhắn nếu msg_id đã tồn tại
            if msg_id and any(str(m.get("id")) == msg_id for m in g["messages"]):
                return {"status": "success", "message": msg, "duplicate": True}
            canonical_gid = str(g.get("id") or group_id).strip()
            msg.pop("roomId", None)
            msg["groupId"] = canonical_gid
            g["messages"].append(msg)
            g["updatedAt"] = now_ms
            save_server_qgroups(
                groups,
                event_type="qgroup.message",
                event_payload={
                    "groupId": canonical_gid,
                    "groupName": g.get("name") or "",
                    "isDirect": bool(g.get("isDirect")),
                    "message": msg,
                },
                target_emails=collect_group_target_emails(g),
                actor_email=msg.get("senderEmail"),
            )
            return {"status": "success", "message": msg}
    raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tương ứng")

@router.post("/qgroups/{group_id}/read")
@router.post("/documents/qgroups/{group_id}/read")
async def mark_qgroup_read(
    group_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    user_email = caller_email
    with QGROUP_LOCK:
        groups = load_server_qgroups()
        changed = False
        target_group = _find_group(groups, group_id)
        if not target_group:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm hoặc cuộc trò chuyện")
        if not is_admin and not _is_group_member(target_group, user_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        for m in target_group.get("messages", []):
            read_by = m.get("readBy", [])
            if not isinstance(read_by, list):
                read_by = []
            if user_email not in [str(r).strip().lower() for r in read_by]:
                read_by.append(user_email)
                m["readBy"] = read_by
                changed = True
        if changed and target_group:
            save_server_qgroups(
                groups,
                event_type="qgroup.read",
                event_payload={"groupId": target_group.get("id") or group_id, "userEmail": user_email},
                target_emails=collect_group_target_emails(target_group),
                actor_email=user_email,
            )
    return {"status": "success", "changed": changed}

@router.delete("/qgroups/{group_id}")
@router.delete("/documents/qgroups/{group_id}")
def delete_qgroup_endpoint(
    group_id: str,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Xóa bỏ hoàn toàn một nhóm chat hoặc cuộc trò chuyện trực tiếp 1-1"""
    caller_email, is_admin = _caller_ctx(user_info)
    with QGROUP_LOCK:
        groups = load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            return {"status": "success", "message": f"Nhóm {group_id} không tồn tại", "remaining": len(groups)}
        if _is_direct_group(target):
            if not is_admin and not _is_group_member(target, caller_email):
                raise HTTPException(status_code=403, detail="Bạn không có quyền xóa cuộc trò chuyện này.")
        else:
            if not is_admin and not _is_group_owner(target, caller_email):
                raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền xóa nhóm.")
        target_id = str(target.get("id") or "").strip()
        cleaned = [g for g in groups if str(g.get("id") or "").strip() != target_id]
        save_server_qgroups(
            cleaned,
            event_type="qgroup.updated",
            event_payload={"groupId": target_id or group_id},
            target_emails=collect_group_target_emails(target),
        )
    return {"status": "success", "message": f"Đã xóa nhóm {group_id}", "remaining": len(cleaned)}

@router.post("/qgroups/{group_id}/messages/{message_id}/reaction")
@router.post("/documents/qgroups/{group_id}/messages/{message_id}/reaction")
async def toggle_message_reaction_endpoint(
    group_id: str,
    message_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Đồng bộ thả/hủy cảm xúc tin nhắn vĩnh viễn vào CSDL máy chủ"""
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    emoji = str(payload.get("emoji") or "").strip()
    user_email = caller_email
    if not emoji or not user_email:
        raise HTTPException(status_code=400, detail="emoji is required")

    with QGROUP_LOCK:
        groups = load_server_qgroups()
        changed = False
        updated_reactions = {}
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, caller_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        if target:
            for m in target.get("messages", []):
                if str(m.get("id")) == str(message_id):
                    reactions = m.get("reactions") or {}
                    if not isinstance(reactions, dict):
                        reactions = {}
                    users = reactions.get(emoji, [])
                    if not isinstance(users, list):
                        users = []
                    users_clean = [u.strip().lower() for u in users]
                    if user_email in users_clean:
                        users = [u for u in users if u.strip().lower() != user_email]
                    else:
                        users.append(user_email)

                    if users:
                        reactions[emoji] = users
                    elif emoji in reactions:
                        del reactions[emoji]
                    m["reactions"] = reactions
                    updated_reactions = reactions
                    changed = True
                    break
        if changed and target:
            save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
                actor_email=user_email,
            )
            return {"status": "success", "reactions": updated_reactions}
    return {"status": "error", "message": "Không tìm thấy tin nhắn"}

@router.post("/qgroups/{group_id}/messages/{message_id}/recall")
@router.post("/documents/qgroups/{group_id}/messages/{message_id}/recall")
async def recall_message_endpoint(
    group_id: str,
    message_id: str,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Thu hồi tin nhắn với mọi người trên máy chủ (gỡ sạch cả văn bản lẫn tệp đính kèm)."""
    caller_email, is_admin = _caller_ctx(user_info)
    import re as _re
    base_msg_id = _re.sub(r"-att-\d+$", "", str(message_id or ""))
    with QGROUP_LOCK:
        groups = load_server_qgroups()
        changed = False
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, caller_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        if target:
            for m in target.get("messages", []):
                cur_id = str(m.get("id") or "")
                if cur_id == str(message_id) or (base_msg_id and cur_id == base_msg_id):
                    msg_sender = str(m.get("senderEmail") or "").strip().lower()
                    if not is_admin and caller_email != msg_sender and not _is_group_owner(target, caller_email):
                        raise HTTPException(status_code=403, detail="Chỉ người gửi hoặc Trưởng nhóm mới được thu hồi tin nhắn.")
                    m["isRecalled"] = True
                    m["text"] = "Tin nhắn đã được thu hồi"
                    m["attachment"] = None
                    m["attachments"] = []
                    m["sharedPost"] = None
                    m["reactions"] = {}
                    m["isPinned"] = False
                    changed = True
                    break
        if changed and target:
            save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
            )
            return {"status": "success", "message": "Đã thu hồi tin nhắn"}
    return {"status": "error", "message": "Không tìm thấy tin nhắn"}

@router.delete(
    "/qgroups/{group_id}/messages",
    tags=["quanta_tool"],
    description="Xóa toàn bộ lịch sử tin nhắn trong một nhóm Q-Group hoặc cuộc trò chuyện 1-1.",
)
@router.delete("/documents/qgroups/{group_id}/messages")
def clear_qgroup_messages_endpoint(
    group_id: str,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Xóa toàn bộ tin nhắn trong cuộc trò chuyện Q-Group mà vẫn giữ lại kênh/bạn bè."""
    actor, is_admin = _caller_ctx(user_info)
    with QGROUP_LOCK:
        groups = load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm hoặc cuộc trò chuyện")
        if _is_direct_group(target):
            if not is_admin and not _is_group_member(target, actor):
                raise HTTPException(status_code=403, detail="Bạn không có quyền xóa tin nhắn cuộc trò chuyện này.")
        else:
            if not is_admin and not _is_group_owner(target, actor):
                raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền xóa toàn bộ tin nhắn nhóm.")
        cleared_count = len(target.get("messages") or [])
        target["messages"] = []
        target["updatedAt"] = int(time.time() * 1000)
        save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=collect_group_target_emails(target),
            actor_email=actor or None,
        )
        return {
            "status": "success",
            "groupId": target.get("id") or group_id,
            "clearedCount": cleared_count,
            "message": f"Đã xóa {cleared_count} tin nhắn trong cuộc trò chuyện.",
        }


@router.delete("/qgroups/{group_id}/messages/{message_id}")
@router.delete("/documents/qgroups/{group_id}/messages/{message_id}")
def delete_message_endpoint(
    group_id: str,
    message_id: str,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Xóa tin nhắn vĩnh viễn khỏi máy chủ"""
    caller_email, is_admin = _caller_ctx(user_info)
    with QGROUP_LOCK:
        groups = load_server_qgroups()
        changed = False
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, caller_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        if target:
            target_msg = next((m for m in target.get("messages", []) if str(m.get("id")) == str(message_id)), None)
            if target_msg is not None:
                msg_sender = str(target_msg.get("senderEmail") or "").strip().lower()
                if not is_admin and caller_email != msg_sender and not _is_group_owner(target, caller_email):
                    raise HTTPException(status_code=403, detail="Chỉ người gửi hoặc Trưởng nhóm mới được xóa tin nhắn.")
                target["messages"] = [m for m in target.get("messages", []) if str(m.get("id")) != str(message_id)]
                changed = True
        if changed and target:
            save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
            )
            return {"status": "success", "message": "Đã xóa tin nhắn"}
    return {"status": "error", "message": "Không tìm thấy tin nhắn"}

@router.patch("/qgroups/{group_id}/messages/{message_id}")
@router.patch("/documents/qgroups/{group_id}/messages/{message_id}")
async def edit_message_endpoint(
    group_id: str,
    message_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Cập nhật nội dung hoặc danh sách tệp đính kèm tin nhắn vào CSDL máy chủ"""
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    new_text = payload.get("text")
    attachments = payload.get("attachments")
    with QGROUP_LOCK:
        groups = load_server_qgroups()
        changed = False
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, caller_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        if target:
            for m in target.get("messages", []):
                if str(m.get("id")) == str(message_id):
                    msg_sender = str(m.get("senderEmail") or "").strip().lower()
                    if not is_admin and caller_email != msg_sender:
                        raise HTTPException(status_code=403, detail="Chỉ người gửi mới được chỉnh sửa tin nhắn.")
                    if new_text is not None:
                        m["text"] = str(new_text).strip()
                        m["isEdited"] = True
                    if attachments is not None:
                        m["attachments"] = attachments
                        m["attachment"] = attachments[0] if len(attachments) > 0 else None
                    changed = True
                    break
        if changed and target:
            save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
            )
            return {"status": "success", "message": "Đã cập nhật tin nhắn"}
    return {"status": "error", "message": "Không tìm thấy tin nhắn"}

@router.post(
    "/qgroups/{group_id}/messages/{message_id}/pin",
    tags=["quanta_tool"],
    description="Ghim hoặc bỏ ghim một tin nhắn quan trọng trong nhóm Q-Group.",
)
@router.post("/documents/qgroups/{group_id}/messages/{message_id}/pin")
async def pin_message_endpoint(
    group_id: str,
    message_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Ghim hoặc bỏ ghim tin nhắn trên máy chủ (hỗ trợ pinned: bool tường minh hoặc fallback toggle)."""
    caller_email, is_admin = _caller_ctx(user_info)
    explicit_pinned: Optional[bool] = None
    try:
        raw_body = await request.body()
        if raw_body:
            payload = json.loads(raw_body.decode("utf-8"))
            if isinstance(payload, dict) and payload.get("pinned") is not None:
                explicit_pinned = bool(payload.get("pinned"))
    except Exception:
        pass
    with QGROUP_LOCK:
        groups = load_server_qgroups()
        changed = False
        is_pinned = False
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, caller_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        if target:
            for m in target.get("messages", []):
                if str(m.get("id")) == str(message_id):
                    m["isPinned"] = explicit_pinned if explicit_pinned is not None else (not m.get("isPinned", False))
                    is_pinned = m["isPinned"]
                    changed = True
                    break
        if changed and target:
            save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
            )
            return {"status": "success", "isPinned": is_pinned}
    return {"status": "error", "message": "Không tìm thấy tin nhắn"}


@router.get(
    "/qgroups/preview/{code_or_id}",
    tags=["quanta_tool"],
    description="Xem trước thông tin Kênh chuyên môn / nhóm Q-Group từ mã mời hoặc ID.",
)
@router.get("/documents/qgroups/preview/{code_or_id}")
def preview_qgroup_invite(code_or_id: str):
    groups = load_server_qgroups()
    key = code_or_id.strip().upper()
    if not key:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tương ứng với mã phòng.")
    target = next(
        (g for g in groups if not _is_direct_group(g) and str(g.get("code", "")).strip().upper() == key),
        None,
    )
    if not target:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tương ứng với đường link mời.")
    return {
        "status": "success",
        "kind": "qgroup",
        "group": _safe_group_preview(target),
    }


@router.post("/qgroups/{group_id}/join-by-code")
@router.post("/documents/qgroups/{group_id}/join-by-code")
async def join_qgroup_by_code(
    group_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    req_email = (payload.get("userEmail") or "").strip().lower()
    user_email = req_email if (is_admin and req_email) else caller_email
    user_name = payload.get("userName") or "Giảng viên"
    user_title = payload.get("userTitle") or "ThS."
    if not user_email:
        raise HTTPException(status_code=400, detail="Thiếu userEmail để tham gia nhóm")

    with QGROUP_LOCK:
        groups = load_server_qgroups()
        target = _find_group(groups, group_id, allow_code_fallback=True)
        if not target or _is_direct_group(target):
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm tương ứng")

        members = _normalize_members(target.get("members"), target.get("ownerEmail"))
        target["members"] = members
        target["memberCount"] = len(members)
        if user_email in members:
            return {"status": "already_member", "message": "Bạn đã là thành viên của nhóm này", "group": target}

        policy = target.get("joinPolicy", "open")
        now_ms = int(time.time() * 1000)

        if policy == "invite_only":
            return {
                "status": "invite_only",
                "message": "Nhóm này đang đặt chế độ Riêng tư (Chỉ tham gia khi được Trưởng nhóm mời trực tiếp).",
                "group": _safe_group_preview(target),
            }

        if policy == "approval_required":
            reqs = target.get("pendingRequests", [])
            if any(str(r.get("email") or "").strip().lower() == user_email for r in reqs):
                return {
                    "status": "pending_exists",
                    "message": "Bạn đã gửi yêu cầu tham gia trước đó. Vui lòng chờ Trưởng nhóm phê duyệt.",
                    "group": _safe_group_preview(target),
                }
            req_id = f"req-{now_ms}"
            req_item = {
                "id": req_id,
                "email": user_email,
                "name": user_name,
                "title": user_title,
                "requestedAt": time.strftime("%H:%M %d/%m")
            }
            reqs.append(req_item)
            target["pendingRequests"] = reqs
            target["updatedAt"] = now_ms

            msgs = target.get("messages", [])
            msgs.append({
                "id": f"msg-req-{now_ms}",
                "senderEmail": "system",
                "senderName": "Hệ Thống Phê Duyệt",
                "isSystem": True,
                "isJoinRequest": True,
                "joinRequestId": req_id,
                "joinUserEmail": user_email,
                "joinUserName": user_name,
                "joinUserTitle": user_title,
                "timestamp": time.strftime("%H:%M"),
                "text": f"🔔 {user_title} {user_name} ({user_email}) vừa gửi yêu cầu tham gia phòng qua mã liên kết. Trưởng nhóm vui lòng xét duyệt.",
            })
            target["messages"] = msgs

            save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
                actor_email=user_email,
            )
            return {
                "status": "pending_approval",
                "message": f"Đã gửi yêu cầu tham gia tới Trưởng nhóm {target.get('ownerName', '')}! Vui lòng chờ phê duyệt.",
                "group": _safe_group_preview(target),
            }

        # Policy == 'open'
        members = _normalize_members(members, user_email)
        target["members"] = members
        target["memberCount"] = len(members)
        target["updatedAt"] = now_ms

        msgs = target.get("messages", [])
        msgs.append({
            "id": f"msg-{now_ms}",
            "senderEmail": "system",
            "senderName": "Hệ Thống Q-Group",
            "isSystem": True,
            "timestamp": time.strftime("%H:%M"),
            "text": f"👋 {user_name} ({user_email}) đã tham gia nhóm qua mã phòng."
        })
        target["messages"] = msgs
        save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=collect_group_target_emails(target),
            actor_email=user_email,
        )
        return {
            "status": "joined",
            "message": f"Chào mừng bạn gia nhập nhóm {target.get('name', '')}!",
            "group": target
        }

@router.post("/qgroups/{group_id}/respond-join-request")
@router.post("/documents/qgroups/{group_id}/respond-join-request")
async def respond_join_request(
    group_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    req_id = payload.get("requestId")
    target_email = (payload.get("targetEmail") or "").strip().lower()
    action = payload.get("action")  # "approve" or "reject"
    admin_name = payload.get("adminName") or "Trưởng nhóm"

    with QGROUP_LOCK:
        groups = load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_owner(target, caller_email):
            raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền phê duyệt yêu cầu tham gia.")

        reqs = target.get("pendingRequests", [])
        matched_req = next(
            (r for r in reqs if r.get("id") == req_id or str(r.get("email") or "").strip().lower() == target_email),
            None,
        )
        if not matched_req:
            return {"status": "error", "message": "Không tìm thấy yêu cầu tham gia"}

        eff_email = str(matched_req.get("email") or target_email).strip().lower()
        target["pendingRequests"] = [
            r for r in reqs
            if r.get("id") != matched_req.get("id") and str(r.get("email") or "").strip().lower() != eff_email
        ]
        now_ms = int(time.time() * 1000)
        target["updatedAt"] = now_ms

        msgs = target.get("messages", [])
        for m in msgs:
            if m.get("isJoinRequest") and (m.get("joinRequestId") == matched_req.get("id") or str(m.get("joinUserEmail") or "").strip().lower() == eff_email):
                m["isJoinRequestHandled"] = True
                m["joinRequestStatus"] = action
                m["text"] = f"{'✓ Đã phê duyệt' if action == 'approve' else '✕ Đã từ chối'} yêu cầu của {matched_req.get('name', eff_email)} ({eff_email}) gia nhập nhóm bởi {admin_name}."

        if action == "approve":
            members = _normalize_members(target.get("members"), target.get("ownerEmail"), eff_email)
            target["members"] = members
            target["memberCount"] = len(members)

            msgs.append({
                "id": f"msg-{now_ms}",
                "senderEmail": "system",
                "senderName": "Hệ Thống Q-Group",
                "isSystem": True,
                "timestamp": time.strftime("%H:%M"),
                "text": f"🎉 Trưởng nhóm {admin_name} đã phê duyệt cho {matched_req.get('name', 'Thành viên')} ({eff_email}) gia nhập nhóm!"
            })
        target["messages"] = msgs
        targets = collect_group_target_emails(target)
        if eff_email and eff_email not in targets:
            targets.append(eff_email)
        save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=targets,
        )
        return {"status": "success", "action": action, "group": target}

@router.post(
    "/qgroups/{group_id}/members",
    tags=["quanta_tool"],
    description="Thêm thành viên đồng nghiệp mới vào nhóm Q-Group.",
)
@router.post("/documents/qgroups/{group_id}/members")
async def add_qgroup_member(
    group_id: str,
    payload_in: QGroupMemberAddRequest,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await coerce_router_payload(payload_in)
    new_email = (payload.get("email") or payload.get("userEmail") or payload.get("targetEmail") or "").strip().lower()
    member_name = payload.get("name") or payload.get("userName") or payload.get("fullName") or new_email
    inviter_name = payload.get("inviterName") or "Đồng nghiệp"
    client_group = payload.get("group")

    with QGROUP_LOCK:
        groups = load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target and client_group and isinstance(client_group, dict):
            target = {k: v for k, v in client_group.items() if k != "messages"}
            target["ownerEmail"] = caller_email if not is_admin else str(target.get("ownerEmail") or caller_email).strip().lower()
            target["messages"] = []
            groups.insert(0, target)

        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, caller_email):
            raise HTTPException(status_code=403, detail="Chỉ thành viên hoặc Trưởng nhóm mới có thể thêm thành viên.")

        members = _normalize_members(target.get("members"), target.get("ownerEmail"))
        if new_email and new_email not in members:
            members = _normalize_members(members, new_email)
            target["members"] = members
            target["memberCount"] = len(members)
            now_ms = int(time.time() * 1000)
            target["updatedAt"] = now_ms
            msgs = target.get("messages", [])
            msgs.append({
                "id": f"msg-{now_ms}",
                "senderEmail": "system",
                "senderName": "Hệ Thống Q-Group",
                "isSystem": True,
                "timestamp": time.strftime("%H:%M"),
                "text": f"🎉 {inviter_name} đã thêm {member_name} ({new_email}) vào kênh #{target.get('name', 'kênh')}."
            })
            target["messages"] = msgs
            save_server_qgroups(
                groups,
                event_type="qgroup.updated",
                event_payload={"groupId": target.get("id") or group_id},
                target_emails=collect_group_target_emails(target),
                actor_email=new_email,
            )

        return {"status": "success", "group": target}

@router.patch(
    "/qgroups/{group_id}",
    tags=["quanta_tool"],
    description="Cập nhật thông tin hoặc danh sách thành viên/ghim của nhóm Q-Group.",
)
@router.patch("/documents/qgroups/{group_id}")
async def patch_qgroup(
    group_id: str,
    payload_in: QGroupPatchRequest,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    actor_email, is_admin = _caller_ctx(user_info)
    payload = await coerce_router_payload(payload_in)
    with QGROUP_LOCK:
        groups = load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target and payload.get("group") and isinstance(payload.get("group"), dict):
            target = {k: v for k, v in payload.get("group").items() if k != "messages"}
            target["ownerEmail"] = actor_email if not is_admin else str(target.get("ownerEmail") or actor_email).strip().lower()
            target["messages"] = []
            groups.insert(0, target)

        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, actor_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")
        owner_fields = ("members", "memberCount", "name", "description", "department", "joinPolicy", "pinnedBy", "mutedBy")
        if any(k in payload for k in owner_fields) and not is_admin and not _is_group_owner(target, actor_email):
            raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền chỉnh sửa cấu hình nhóm.")

        for key, value in payload.items():
            if key in ("members", "memberCount", "name", "description", "department", "joinPolicy"):
                target[key] = value
            elif key in ("muted", "pinned"):
                field_list = "mutedBy" if key == "muted" else "pinnedBy"
                cur_list = _normalize_members(target.get(field_list) or [])
                if bool(value) and actor_email not in cur_list:
                    cur_list.append(actor_email)
                elif not bool(value):
                    cur_list = [e for e in cur_list if e != actor_email]
                target[field_list] = cur_list
            elif key in ("pinnedBy", "mutedBy") and isinstance(value, list):
                target[key] = _normalize_members(value)

        now_ms = int(time.time() * 1000)
        target["updatedAt"] = now_ms
        save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=collect_group_target_emails(target),
        )
        return {"status": "success", "group": target}

@router.post("/qgroups/{group_id}/kick-member")
@router.post("/documents/qgroups/{group_id}/kick-member")
async def kick_qgroup_member(
    group_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    target_email = (payload.get("targetEmail") or "").strip().lower()
    target_name = payload.get("targetName") or target_email
    admin_name = payload.get("adminName") or "Trưởng nhóm"

    with QGROUP_LOCK:
        groups = load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_owner(target, caller_email):
            raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền loại thành viên.")

        owner = (target.get("ownerEmail") or "").strip().lower()
        if target_email == owner:
            return {"status": "error", "message": "Không thể loại Trưởng nhóm khỏi phòng"}

        members = target.get("members", [])
        new_members = _normalize_members([m for m in members if str(m).strip().lower() != target_email], owner)
        target["members"] = new_members
        target["memberCount"] = len(new_members)
        now_ms = int(time.time() * 1000)
        target["updatedAt"] = now_ms

        msgs = target.get("messages", [])
        msgs.append({
            "id": f"msg-{now_ms}",
            "senderEmail": "system",
            "senderName": "Hệ Thống Q-Group",
            "isSystem": True,
            "timestamp": time.strftime("%H:%M"),
            "text": f"⚠️ Trưởng nhóm {admin_name} đã loại {target_name} ({target_email}) khỏi nhóm."
        })
        target["messages"] = msgs
        targets = collect_group_target_emails(target)
        if target_email and target_email not in targets:
            targets.append(target_email)
        save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=targets,
        )
        return {"status": "success", "group": target}

@router.post("/qgroups/{group_id}/transfer-owner")
@router.post("/documents/qgroups/{group_id}/transfer-owner")
async def transfer_qgroup_owner(
    group_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Chuyển giao quyền Trưởng nhóm cho thành viên khác (kèm tùy chọn rời nhóm)"""
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    new_owner_email = (payload.get("newOwnerEmail") or "").strip().lower()
    new_owner_name = payload.get("newOwnerName") or new_owner_email
    current_owner_name = payload.get("currentOwnerName") or "Trưởng nhóm"
    also_leave = bool(payload.get("alsoLeave", False))

    with QGROUP_LOCK:
        groups = load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")

        actual_owner = str(target.get("ownerEmail") or "").strip().lower()
        if not is_admin and actual_owner != caller_email:
            raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm hiện tại mới có quyền nhượng quyền")
        current_owner_email = actual_owner

        target["ownerEmail"] = new_owner_email
        target["ownerName"] = new_owner_name
        now_ms = int(time.time() * 1000)
        target["updatedAt"] = now_ms

        msgs = target.get("messages", [])
        if also_leave:
            members = target.get("members", [])
            new_members = [m for m in members if str(m).strip().lower() != current_owner_email]
            target["members"] = new_members
            target["memberCount"] = len(new_members)
            msgs.append({
                "id": f"msg-{now_ms}",
                "senderEmail": "system",
                "senderName": "Hệ Thống Q-Group",
                "isSystem": True,
                "timestamp": time.strftime("%H:%M"),
                "text": f"👑 {current_owner_name} đã nhượng quyền Trưởng nhóm cho {new_owner_name} ({new_owner_email}) và rời khỏi nhóm."
            })
        else:
            msgs.append({
                "id": f"msg-{now_ms}",
                "senderEmail": "system",
                "senderName": "Hệ Thống Q-Group",
                "isSystem": True,
                "timestamp": time.strftime("%H:%M"),
                "text": f"👑 {current_owner_name} đã nhượng quyền Trưởng nhóm cho {new_owner_name} ({new_owner_email})."
            })
        target["messages"] = msgs
        targets = collect_group_target_emails(target)
        if current_owner_email and current_owner_email not in targets:
            targets.append(current_owner_email)
        save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=targets,
            actor_email=current_owner_email,
        )
        return {"status": "success", "group": target}

@router.post(
    "/qgroups/{group_id}/disband",
    tags=["quanta_tool"],
    description="Giải tán hoàn toàn nhóm Q-Group (chỉ Trưởng nhóm thực hiện).",
)
@router.post("/documents/qgroups/{group_id}/disband")
async def disband_qgroup(
    group_id: str,
    payload_in: Optional[QGroupDisbandRequest] = Body(default=None),
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Giải tán nhóm hoàn toàn (chỉ Trưởng nhóm mới có quyền)"""
    caller_email, is_admin = _caller_ctx(user_info)
    owner_email = caller_email

    with QGROUP_LOCK:
        groups = load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")

        if not is_admin and target.get("ownerEmail", "").strip().lower() != caller_email:
            raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền giải tán nhóm")

        target_id = str(target.get("id") or "").strip()
        cleaned = [g for g in groups if str(g.get("id") or "").strip() != target_id]
        save_server_qgroups(
            cleaned,
            event_type="qgroup.updated",
            event_payload={"groupId": target_id or group_id},
            target_emails=collect_group_target_emails(target),
            actor_email=owner_email,
        )
        return {"status": "success", "message": f"Đã giải tán nhóm {target.get('name')}"}

@router.post(
    "/qgroups/{group_id}/leave",
    tags=["quanta_tool"],
    description="Rời khỏi nhóm Q-Group hiện tại.",
)
@router.post("/documents/qgroups/{group_id}/leave")
async def leave_qgroup(
    group_id: str,
    payload_in: Optional[QGroupLeaveRequest] = Body(default=None),
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await coerce_router_payload(payload_in)
    user_email = caller_email
    user_name = payload.get("userName") or user_email

    with QGROUP_LOCK:
        groups = load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_member(target, user_email):
            raise HTTPException(status_code=403, detail="Bạn không phải thành viên của nhóm này.")

        members = _normalize_members(target.get("members"), target.get("ownerEmail"))
        if not _is_direct_group(target) and _is_group_owner(target, user_email):
            if len(members) <= 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Bạn là Trưởng nhóm duy nhất trong nhóm. Vui lòng giải tán nhóm thay vì rời nhóm.",
                )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Trưởng nhóm không thể rời nhóm khi chưa chuyển quyền Trưởng nhóm cho thành viên khác hoặc giải tán nhóm.",
            )

        new_members = [m for m in members if str(m).strip().lower() != user_email]
        target["members"] = new_members
        target["memberCount"] = len(new_members)
        now_ms = int(time.time() * 1000)
        target["updatedAt"] = now_ms

        msgs = target.get("messages", [])
        msgs.append({
            "id": f"msg-{now_ms}",
            "senderEmail": "system",
            "senderName": "Hệ Thống Q-Group",
            "isSystem": True,
            "timestamp": time.strftime("%H:%M"),
            "text": f"🚪 {user_name} ({user_email}) đã rời khỏi nhóm."
        })
        target["messages"] = msgs
        targets = collect_group_target_emails(target)
        if user_email and user_email not in targets:
            targets.append(user_email)
        save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=targets,
            actor_email=user_email,
        )
        return {"status": "success", "group": target}


@router.post("/qgroups/{group_id}/settings")
@router.post("/documents/qgroups/{group_id}/settings")
async def update_qgroup_settings(
    group_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    name = payload.get("name")
    department = payload.get("department")
    description = payload.get("description")
    join_policy = payload.get("joinPolicy")  # 'open' | 'approval_required' | 'invite_only'
    admin_name = payload.get("adminName") or "Trưởng nhóm"
    
    with QGROUP_LOCK:
        groups = load_server_qgroups()
        target = _find_group(groups, group_id)
        if not target:
            raise HTTPException(status_code=404, detail="Không tìm thấy nhóm")
        if not is_admin and not _is_group_owner(target, caller_email):
            raise HTTPException(status_code=403, detail="Chỉ Trưởng nhóm mới có quyền thay đổi cài đặt nhóm.")

        old_policy = target.get("joinPolicy", "open")
        if name:
            target["name"] = name
        if department is not None:
            target["department"] = department
        if description is not None:
            target["description"] = description

        policy_changed = False
        if join_policy and join_policy != old_policy:
            target["joinPolicy"] = join_policy
            policy_changed = True

        now_ms = int(time.time() * 1000)
        target["updatedAt"] = now_ms

        if policy_changed:
            policy_names = {
                "open": "Công khai (Bất kỳ ai có mã đều vào ngay)",
                "approval_required": "Cần phê duyệt (Trưởng nhóm duyệt mới được vào)",
                "invite_only": "Riêng tư (Chỉ khi được mời trực tiếp)"
            }
            policy_label = policy_names.get(join_policy, join_policy)
            msgs = target.get("messages", [])
            msgs.append({
                "id": f"msg-{now_ms}",
                "senderEmail": "system",
                "senderName": "Hệ Thống Q-Group",
                "isSystem": True,
                "timestamp": time.strftime("%H:%M"),
                "text": f"⚙️ Trưởng nhóm {admin_name} đã cập nhật chế độ tham gia: **{policy_label}**"
            })
            target["messages"] = msgs

        save_server_qgroups(
            groups,
            event_type="qgroup.updated",
            event_payload={"groupId": target.get("id") or group_id},
            target_emails=collect_group_target_emails(target),
        )
        return {"status": "success", "group": target}

@router.get("/dashboard/summary")
@router.get(
    "/documents/dashboard/summary",
    tags=["quanta_tool"],
    description="Lấy số liệu tổng quan bảng điều khiển giáo trình của giảng viên và tài liệu dùng chung.",
)
def get_dashboard_summary(
    user_id: Optional[str] = Query(None),
    current_user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db)
):
    target_uid = user_id or (
        (current_user_info.get("id") or current_user_info.get("user_id") or current_user_info.get("sub"))
        if current_user_info
        else None
    )
    my_docs_count = 0
    if target_uid:
        target_uids = [target_uid]
        if target_uid in ["usr-lec-001", "usr-lec-003", "lec-001"]:
            target_uids = ["usr-lec-001", "usr-lec-003", "lec-001"]
        my_docs_count = db.query(DocumentDB).filter(DocumentDB.user_id.in_(target_uids)).count()
    shared_docs = db.query(DocumentDB).filter(DocumentDB.is_shared == 1).all()

    return {
        "status": "success",
        "data": {
            "stats": {
                "textbooksIndexed": my_docs_count,
                "totalShared": len(shared_docs)
            },
            "sharedDocuments": [
                {
                    "id": d.id,
                    "name": d.name,
                    "totalPages": d.total_pages or 100,
                    "uploadedAt": d.created_at.strftime("%d/%m/%Y") if d.created_at else "Hôm nay",
                    "subject": "Khoa Chuyên Ngành"
                }
                for d in shared_docs
            ]
        }
    }

@router.get("/qgroups/invitations")
@router.get("/documents/qgroups/invitations")
def get_qgroup_invitations(
    email: Optional[str] = None,
    type: Optional[str] = None,
    role: Optional[str] = None,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    invs = load_server_invitations()
    query_type = type or role or "received"
    eff_email = ((email or "").strip().lower() or None) if is_admin else caller_email
    if eff_email:
        clean_email = eff_email.strip().lower()
        if query_type == "sent":
            invs = [
                i for i in invs
                if i.get("inviterEmail", "").strip().lower() == clean_email
            ]
        elif query_type == "all":
            invs = [
                i for i in invs
                if i.get("targetEmail", "").strip().lower() == clean_email or
                   i.get("inviterEmail", "").strip().lower() == clean_email
            ]
        else:
            invs = [
                i for i in invs
                if i.get("targetEmail", "").strip().lower() == clean_email or
                   i.get("targetEmail", "").strip().lower().replace("@gmai.com", "@gmail.com") == clean_email or
                   clean_email.replace("@gmai.com", "@gmail.com") in i.get("targetEmail", "").strip().lower()
            ]
    return invs

@router.post("/qgroups/invitations")
@router.post("/documents/qgroups/invitations")
async def create_qgroup_invitation(
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    inv_gid = str(payload.get("groupId") or "").strip()
    if inv_gid and not is_admin:
        groups = load_server_qgroups()
        grp = _find_group(groups, inv_gid)
        if grp and not _is_group_member(grp, caller_email):
            raise HTTPException(status_code=403, detail="Bạn không có quyền gửi lời mời vào nhóm này.")
    payload["inviterEmail"] = caller_email if not is_admin else str(payload.get("inviterEmail") or caller_email).strip().lower()
    payload.setdefault("id", f"inv-{int(time.time() * 1000)}-{uuid.uuid4().hex[:6]}")
    invs = load_server_invitations()
    target_email = payload.get("targetEmail", "").strip()
    if target_email.endswith("@gmai.com"):
        target_email = target_email.replace("@gmai.com", "@gmail.com")
        payload["targetEmail"] = target_email

    invs = [i for i in invs if not (i.get("groupId") == payload.get("groupId") and i.get("targetEmail", "").lower() == target_email.lower())]
    invs.insert(0, payload)
    save_server_invitations(
        invs,
        event_payload={"action": "created", "invitation": payload},
        target_emails=[payload.get("inviterEmail"), target_email],
        actor_email=payload.get("inviterEmail"),
    )
    return {"status": "success", "invitation": payload}


@router.delete("/qgroups/invitations/{inv_id}")
@router.delete("/documents/qgroups/invitations/{inv_id}")
def delete_qgroup_invitation(
    inv_id: str,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    """Thu hồi lời mời tham gia nhóm Q-Group (chỉ người mời, chủ nhóm hoặc Admin)."""
    caller_email, is_admin = _caller_ctx(user_info)
    invs = load_server_invitations()
    target_inv = next((i for i in invs if str(i.get("id")) == str(inv_id)), None)
    if not target_inv:
        raise HTTPException(status_code=404, detail="Không tìm thấy lời mời nhóm")
    inviter_email = str(target_inv.get("inviterEmail") or "").strip().lower()
    target_email = str(target_inv.get("targetEmail") or "").strip().lower()
    allowed = is_admin or caller_email == inviter_email
    if not allowed:
        groups = load_server_qgroups()
        grp = _find_group(groups, str(target_inv.get("groupId") or "").strip())
        if grp and _is_group_owner(grp, caller_email):
            allowed = True
    if not allowed:
        raise HTTPException(status_code=403, detail="Chỉ người gửi lời mời hoặc Trưởng nhóm mới có quyền thu hồi.")
    remaining = [i for i in invs if str(i.get("id")) != str(inv_id)]
    save_server_invitations(
        remaining,
        event_payload={"action": "revoked", "invitation": target_inv},
        target_emails=[inviter_email, target_email],
        actor_email=caller_email,
    )
    return {"status": "success", "deletedId": inv_id, "message": "Đã thu hồi lời mời tham gia nhóm."}


@router.post("/qgroups/invitations/{inv_id}/respond")
@router.post("/documents/qgroups/invitations/{inv_id}/respond")
async def respond_qgroup_invitation(
    inv_id: str,
    request: Request,
    user_info: Dict[str, Any] = Depends(require_authenticated_user),
):
    caller_email, is_admin = _caller_ctx(user_info)
    payload = await request.json()
    action = payload.get("action")
    user_name = payload.get("userName") or "Giảng viên"

    invs = load_server_invitations()
    target_inv = next((i for i in invs if i.get("id") == inv_id), None)
    if not target_inv:
        raise HTTPException(status_code=404, detail="Invitation not found")
    target_email = str(target_inv.get("targetEmail") or "").strip().lower()
    if not is_admin and caller_email != target_email:
        raise HTTPException(status_code=403, detail="Chỉ người nhận lời mời mới có quyền phản hồi.")
    user_email = target_email if is_admin else caller_email

    target_inv["status"] = "accepted" if action == "accept" else "rejected"
    save_server_invitations(
        invs,
        event_payload={"action": target_inv["status"], "invitation": target_inv},
        target_emails=[target_inv.get("inviterEmail"), target_inv.get("targetEmail"), user_email],
        actor_email=user_email,
    )

    if action == "accept":
        with QGROUP_LOCK:
            groups = load_server_qgroups()
            inv_gid = str(target_inv.get("groupId") or "").strip()
            inv_code = str(target_inv.get("groupCode") or "").strip().upper()
            target_group = _find_group(groups, inv_gid) or (_find_group(groups, inv_code) if inv_code else None)
            if target_group:
                eff_email = (user_email or target_inv.get("targetEmail") or "").strip().lower()
                members = _normalize_members(target_group.get("members"), target_group.get("ownerEmail"), eff_email)
                target_group["members"] = members
                target_group["memberCount"] = len(members)
                now_ms = int(time.time() * 1000)
                target_group["updatedAt"] = now_ms
                msgs = target_group.get("messages", [])
                inviter_name = target_inv.get("inviterName") or "Trưởng nhóm"
                msgs.append({
                    "id": f"msg-{now_ms}",
                    "senderEmail": "system",
                    "senderName": "Hệ Thống Q-Group",
                    "isSystem": True,
                    "timestamp": time.strftime("%H:%M"),
                    "text": f"🎉 {user_name} ({eff_email}) đã chấp nhận lời mời của {inviter_name} và chính thức tham gia kênh #{target_group.get('name', 'kênh')}!"
                })
                target_group["messages"] = msgs
                save_server_qgroups(
                    groups,
                    event_type="qgroup.updated",
                    event_payload={"groupId": target_group.get("id")},
                    target_emails=collect_group_target_emails(target_group),
                    actor_email=eff_email,
                )

    return {"status": "success", "invitation": target_inv}


