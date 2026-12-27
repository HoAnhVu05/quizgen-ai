# -*- coding: utf-8 -*-
"""System theme, branding & auth showcase endpoints for admin-service."""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import get_current_admin
from ..database import get_db
from ..models import AdminAuditLogDB, AdminConfigDB
from ..shared import (
    BASE_DIR,
    UpdateBrandingRequest,
    UpdateShowcaseSlidesRequest,
    UpdateThemeRequest,
)

THEME_INFO_MAP = {
    "default": {
        "name": "Mặc Định (Academic Modern)",
        "badge": "Chuẩn Sư Phạm UTH",
        "primary": "#008689",
        "secondary": "#142B45",
    },
    "spring": {
        "name": "Tết & Mùa Xuân (Spring & Tet)",
        "badge": "🌸 Xuân Đinh Mùi 2027",
        "primary": "#B82025",
        "secondary": "#8F171C",
    },
    "summer": {
        "name": "Mùa Hạ Rực Rỡ (Modern Tropical Summer)",
        "badge": "☀️ Mùa Hạ",
        "primary": "#087EAD",
        "secondary": "#087E79",
    },
    "autumn": {
        "name": "Mùa Thu Tri Thức (Modern Autumn Academic)",
        "badge": "🍂 Mùa Thu",
        "primary": "#B85C38",
        "secondary": "#70452F",
    },
    "winter": {
        "name": "Mùa Đông Tinh Khiết (Modern Winter Academic)",
        "badge": "❄️ Mùa Đông",
        "primary": "#2563A6",
        "secondary": "#243B64",
    },
    "victory_30_4": {
        "name": "Kỷ Niệm Ngày 30/4 (Modern Vietnamese Heritage)",
        "badge": "⭐ Kỷ Niệm 30/4",
        "primary": "#DA251D",
        "secondary": "#8F171C",
    },
    "national_day_2_9": {
        "name": "Kỷ Niệm Quốc Khánh 2/9 (Modern Vietnamese National Day)",
        "badge": "🇻🇳 Quốc Khánh 2/9",
        "primary": "#DA251D",
        "secondary": "#8F171C",
    },
}

router = APIRouter()

@router.get("/theme/current")
def get_current_theme(db: Session = Depends(get_db)):
    """Lấy chủ đề giao diện hệ thống đang kích hoạt toàn trường [THEME ENGINE]"""
    row = db.execute(select(AdminConfigDB).filter_by(key="system_active_theme")).scalar_one_or_none()
    theme_id = row.value if row else "default"

    actor_row = db.execute(select(AdminConfigDB).filter_by(key="system_theme_actor")).scalar_one_or_none()
    actor = actor_row.value if actor_row else "quizgen.ai.team@gmail.com"

    time_row = db.execute(select(AdminConfigDB).filter_by(key="system_theme_updated_at")).scalar_one_or_none()
    updated_at = time_row.value if time_row else datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")

    brand_logo_row = db.execute(select(AdminConfigDB).filter_by(key="system_brand_logo_url")).scalar_one_or_none()
    quanta_logo_row = db.execute(select(AdminConfigDB).filter_by(key="system_quanta_logo_url")).scalar_one_or_none()
    quanta_size_row = db.execute(select(AdminConfigDB).filter_by(key="system_quanta_logo_size")).scalar_one_or_none()
    showcase_row = db.execute(select(AdminConfigDB).filter_by(key="system_auth_showcase_slides")).scalar_one_or_none()
    try:
        quanta_logo_size = max(32, min(112, int(quanta_size_row.value))) if quanta_size_row and quanta_size_row.value else 72
    except ValueError:
        quanta_logo_size = 72

    showcase_slides = None
    if showcase_row and showcase_row.value:
        try:
            parsed_slides = json.loads(showcase_row.value)
            if isinstance(parsed_slides, list) and len(parsed_slides) > 0:
                showcase_slides = parsed_slides
        except Exception:
            showcase_slides = None

    info = THEME_INFO_MAP.get(theme_id, THEME_INFO_MAP["default"])

    return {
        "status": "success",
        "activeTheme": theme_id,
        "themeName": info["name"],
        "badge": info["badge"],
        "primaryColor": info["primary"],
        "secondaryColor": info["secondary"],
        "brandLogoUrl": brand_logo_row.value if brand_logo_row else "",
        "quantaLogoUrl": quanta_logo_row.value if quanta_logo_row else "",
        "quantaLogoSize": quanta_logo_size,
        "showcaseSlides": showcase_slides,
        "updatedAt": updated_at,
        "updatedBy": actor
    }


def _validate_logo_value(val: Optional[str], field_name: str) -> Optional[str]:
    if val is None:
        return None
    cleaned = val.strip()
    if not cleaned:
        return ""
    if len(cleaned) > 3_000_000:
        raise HTTPException(status_code=400, detail=f"{field_name} vượt quá kích thước cho phép (tối đa ~2MB).")
    if not (
        cleaned.startswith("data:image/")
        or cleaned.startswith("/")
        or cleaned.startswith("https://")
        or cleaned.startswith("http://")
    ):
        raise HTTPException(status_code=400, detail=f"{field_name} không đúng định dạng ảnh hợp lệ.")
    return cleaned


@router.put("/theme/branding", dependencies=[Depends(get_current_admin)])
@router.post("/theme/branding", dependencies=[Depends(get_current_admin)])
def update_system_branding(req: UpdateBrandingRequest, db: Session = Depends(get_db)):
    """Quản trị viên cập nhật Logo Web và Logo Quanta AI toàn hệ thống (giữ nguyên nền trong suốt)."""
    clean_actor = (req.actor_email or "quizgen.ai.team@gmail.com").strip().lower()
    brand_val = _validate_logo_value(req.brand_logo_url, "Logo Web")
    quanta_val = _validate_logo_value(req.quanta_logo_url, "Logo Quanta AI")

    if brand_val is not None:
        row = db.execute(select(AdminConfigDB).filter_by(key="system_brand_logo_url")).scalar_one_or_none()
        if not row:
            db.add(AdminConfigDB(key="system_brand_logo_url", value=brand_val, description="Logo thương hiệu Web toàn hệ thống"))
        else:
            row.value = brand_val

    if quanta_val is not None:
        row = db.execute(select(AdminConfigDB).filter_by(key="system_quanta_logo_url")).scalar_one_or_none()
        if not row:
            db.add(AdminConfigDB(key="system_quanta_logo_url", value=quanta_val, description="Logo trợ lý Quanta AI toàn hệ thống"))
        else:
            row.value = quanta_val

    if req.quanta_logo_size is not None:
        clamped_size = str(max(32, min(112, int(req.quanta_logo_size))))
        row = db.execute(select(AdminConfigDB).filter_by(key="system_quanta_logo_size")).scalar_one_or_none()
        if not row:
            db.add(AdminConfigDB(key="system_quanta_logo_size", value=clamped_size, description="Kích thước nút logo Quanta AI (px)"))
        else:
            row.value = clamped_size

    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_UPDATE_BRANDING_LOGOS",
        detail="Quản trị viên cập nhật cấu hình Logo Web / Logo Quanta AI toàn hệ thống.",
        severity="info",
    ))
    db.commit()

    current_brand = db.execute(select(AdminConfigDB).filter_by(key="system_brand_logo_url")).scalar_one_or_none()
    current_quanta = db.execute(select(AdminConfigDB).filter_by(key="system_quanta_logo_url")).scalar_one_or_none()
    current_size = db.execute(select(AdminConfigDB).filter_by(key="system_quanta_logo_size")).scalar_one_or_none()
    try:
        resolved_size = max(32, min(112, int(current_size.value))) if current_size and current_size.value else 72
    except ValueError:
        resolved_size = 72
    return {
        "status": "success",
        "brandLogoUrl": current_brand.value if current_brand else "",
        "quantaLogoUrl": current_quanta.value if current_quanta else "",
        "quantaLogoSize": resolved_size,
    }


def _get_showcase_media_dir() -> str:
    data_root = "/app/data" if os.path.isdir("/app/data") else os.path.join(BASE_DIR, "admin-service", "data")
    media_dir = os.path.join(data_root, "showcase_media")
    os.makedirs(media_dir, exist_ok=True)
    return media_dir


def _sanitize_showcase_slides(raw_slides: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    if not raw_slides:
        return []
    cleaned: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw_slides[:20]):
        if not isinstance(item, dict):
            continue
        sid = re.sub(r"[^a-zA-Z0-9_-]", "", str(item.get("id") or f"slide-{idx + 1}"))[:64] or f"slide-{idx + 1}"
        highlights_out: List[Dict[str, str]] = []
        raw_hl = item.get("highlights")
        if isinstance(raw_hl, list):
            for h in raw_hl[:8]:
                if isinstance(h, dict):
                    lbl = str(h.get("label") or "").strip()[:120]
                    det = str(h.get("detail") or "").strip()[:300]
                    if lbl or det:
                        highlights_out.append({"label": lbl, "detail": det})
        try:
            dur = int(item.get("durationSec") or (30 if item.get("video") else 5))
        except (TypeError, ValueError):
            dur = 5
        cleaned.append({
            "id": sid,
            "badge": str(item.get("badge") or "Giới thiệu").strip()[:80],
            "title": str(item.get("title") or "Tính năng QuizGen AI").strip()[:160],
            "description": str(item.get("description") or "").strip()[:600],
            "image": str(item.get("image") or "/showcase/ai-quiz.jpg").strip(),
            "video": str(item.get("video") or "").strip(),
            "iconKey": str(item.get("iconKey") or "Sparkles").strip()[:40],
            "highlights": highlights_out,
            "footerNote": str(item.get("footerNote") or "").strip()[:180],
            "enabled": bool(item.get("enabled", True)),
            "durationSec": max(2, min(180, dur)),
        })
    return cleaned


@router.put("/theme/showcase", dependencies=[Depends(get_current_admin)])
@router.post("/theme/showcase", dependencies=[Depends(get_current_admin)])
def update_auth_showcase_slides(req: UpdateShowcaseSlidesRequest, db: Session = Depends(get_db)):
    """Quản trị viên cập nhật danh sách tab/slide giới thiệu ở màn hình Đăng nhập/Đăng ký."""
    clean_actor = (req.actor_email or "quizgen.ai.team@gmail.com").strip().lower()
    sanitized = _sanitize_showcase_slides(req.slides)
    serialized = json.dumps(sanitized, ensure_ascii=False) if sanitized else ""
    if len(serialized) > 6_000_000:
        raise HTTPException(status_code=400, detail="Dữ liệu slide giới thiệu vượt quá dung lượng cho phép.")

    row = db.execute(select(AdminConfigDB).filter_by(key="system_auth_showcase_slides")).scalar_one_or_none()
    if not row:
        db.add(AdminConfigDB(
            key="system_auth_showcase_slides",
            value=serialized,
            description="Cấu hình các tab giới thiệu tại màn hình Đăng nhập/Đăng ký",
        ))
    else:
        row.value = serialized

    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_UPDATE_AUTH_SHOWCASE",
        detail=f"Quản trị viên cập nhật {len(sanitized)} tab giới thiệu màn hình Đăng nhập/Đăng ký.",
        severity="info",
    ))
    db.commit()
    return {"status": "success", "showcaseSlides": sanitized or None}


@router.post("/theme/showcase/upload", dependencies=[Depends(get_current_admin)])
async def upload_showcase_media(request: Request):
    """Upload ảnh hoặc video minh họa cho slide giới thiệu trang Đăng nhập/Đăng ký (raw binary body)."""
    import urllib.parse
    content_type = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    raw_name = urllib.parse.unquote(request.headers.get("x-file-name") or "media")
    orig_name = os.path.basename(raw_name)
    ext = os.path.splitext(orig_name)[1].lower()

    is_video = content_type.startswith("video/") or ext in {".mp4", ".webm", ".ogg", ".mov"}
    is_image = content_type.startswith("image/") or ext in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
    if not (is_video or is_image):
        raise HTTPException(status_code=400, detail="Chỉ hỗ trợ tệp ảnh (PNG/JPG/WebP/SVG) hoặc video (MP4/WebM/MOV).")

    raw_bytes = await request.body()
    max_bytes = 40 * 1024 * 1024 if is_video else 5 * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=400,
            detail="Video tối đa 40MB, ảnh tối đa 5MB." if is_video else "Ảnh minh họa tối đa 5MB.",
        )

    safe_ext = ext if ext in {".mp4", ".webm", ".ogg", ".mov", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"} else (".mp4" if is_video else ".png")
    filename = f"showcase-{int(time.time())}-{uuid.uuid4().hex[:8]}{safe_ext}"
    media_dir = _get_showcase_media_dir()
    dest_path = os.path.join(media_dir, filename)

    def _write_sync() -> None:
        with open(dest_path, "wb") as f_out:
            f_out.write(raw_bytes)

    await asyncio.to_thread(_write_sync)
    return {
        "status": "success",
        "mediaPath": f"/theme/showcase/media/{filename}",
        "mediaType": "video" if is_video else "image",
        "filename": filename,
    }


@router.get("/theme/showcase/media/{filename}")
def get_showcase_media(filename: str):
    """Phục vụ ảnh/video showcase công khai cho màn hình Đăng nhập/Đăng ký."""
    if not re.match(r"^[a-zA-Z0-9._-]+$", filename):
        raise HTTPException(status_code=400, detail="Tên tệp không hợp lệ.")
    media_dir = _get_showcase_media_dir()
    file_path = os.path.abspath(os.path.join(media_dir, filename))
    if not file_path.startswith(os.path.abspath(media_dir)) or not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="Không tìm thấy tệp media.")
    return FileResponse(file_path)

@router.put("/theme/current", dependencies=[Depends(get_current_admin)])
@router.post("/theme/current", dependencies=[Depends(get_current_admin)])
def set_current_theme(req: UpdateThemeRequest, db: Session = Depends(get_db)):
    """Quản trị viên kích hoạt chủ đề giao diện toàn trường tức thì [THEME ENGINE]"""
    if req.theme_id not in THEME_INFO_MAP:
        raise HTTPException(status_code=400, detail=f"Mã chủ đề '{req.theme_id}' không tồn tại trong hệ thống.")

    clean_actor = (req.actor_email or "quizgen.ai.team@gmail.com").strip().lower()
    now_iso = datetime.now(timezone.utc).replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S")

    # 1. Cập nhật theme ID
    row = db.execute(select(AdminConfigDB).filter_by(key="system_active_theme")).scalar_one_or_none()
    if not row:
        row = AdminConfigDB(key="system_active_theme", value=req.theme_id, description="Chủ đề hệ thống toàn trường")
        db.add(row)
    else:
        row.value = req.theme_id

    # 2. Cập nhật actor
    row_actor = db.execute(select(AdminConfigDB).filter_by(key="system_theme_actor")).scalar_one_or_none()
    if not row_actor:
        row_actor = AdminConfigDB(key="system_theme_actor", value=clean_actor, description="Người cập nhật chủ đề")
        db.add(row_actor)
    else:
        row_actor.value = clean_actor

    # 3. Cập nhật thời điểm
    row_time = db.execute(select(AdminConfigDB).filter_by(key="system_theme_updated_at")).scalar_one_or_none()
    if not row_time:
        row_time = AdminConfigDB(key="system_theme_updated_at", value=now_iso, description="Thời điểm cập nhật chủ đề")
        db.add(row_time)
    else:
        row_time.value = now_iso

    info = THEME_INFO_MAP[req.theme_id]

    db.add(AdminAuditLogDB(
        actor_email=clean_actor,
        action="ADMIN_CHANGE_SYSTEM_THEME",
        detail=f"Quản trị viên kích hoạt chủ đề toàn trường: '{info['name']}' ({req.theme_id}).",
        severity="info"
    ))
    db.commit()

    return {
        "status": "success",
        "message": f"Đã kích hoạt thành công chủ đề '{info['name']}' trên toàn hệ thống!",
        "activeTheme": req.theme_id,
        "themeName": info["name"],
        "badge": info["badge"],
        "primaryColor": info["primary"],
        "secondaryColor": info["secondary"],
        "updatedAt": now_iso,
        "updatedBy": clean_actor
    }

