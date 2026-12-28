# -*- coding: utf-8 -*-
"""Q-Group Pydantic models and shared helpers."""
from __future__ import annotations
import asyncio, logging, os, re, shutil, sys, time, uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from fastapi import HTTPException, status
from pydantic import BaseModel, ConfigDict
from ..storage_helpers import enforce_group_kind_invariants, load_friend_requests
logger = logging.getLogger("document-service")


_QG_FACADE_MOD = None


def _qg_mod():
    if _QG_FACADE_MOD is not None:
        return _QG_FACADE_MOD
    pkg = __package__
    if pkg and f"{pkg}.qgroups" in sys.modules:
        return sys.modules[f"{pkg}.qgroups"]
    if "qgroups" in sys.modules:
        return sys.modules["qgroups"]
    from . import qgroups as _qg
    return _qg
MAX_CHAT_ATTACHMENT_BYTES = 25 * 1024 * 1024
_VIDEO_MIN_COMPRESS_BYTES = 3 * 1024 * 1024
_VIDEO_COMPRESS_SEMS: Dict[int, asyncio.Semaphore] = {}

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
    if orig_size <= _VIDEO_MIN_COMPRESS_BYTES or not _qg_mod().shutil.which("ffmpeg"):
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
