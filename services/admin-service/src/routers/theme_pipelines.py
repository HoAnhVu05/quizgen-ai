import os
import re
import json
import time
import uuid
import asyncio
import logging
import sqlite3
import httpx

logger = logging.getLogger("admin-service.pipelines")
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from sqlalchemy import select, desc, or_

from ..database import get_db, SessionLocal
from ..models import AdminAuditLogDB, AdminConfigDB
from ..auth import get_current_admin
from ..shared import (
    BASE_DIR,
    AUTH_DB_PATH,
    DOC_DB_PATH,
    EXAM_DB_PATH,
    PAYMENT_DB_PATH,
    ROOT_ADMIN_EMAIL,
    resolve_service_base_url,
    get_from_analytics_cache,
    set_to_analytics_cache,
    get_auth_connection,
    get_doc_connection,
    get_exam_connection,
    get_payment_connection,
    get_ai_connection,
    get_rag_connection,
    LockUserRequest,
    UpdateUserRoleRequest,
    CreateUserRequest,
    UpdatePinRequest,
    VerifyPinRequest,
    CreateAuditLogRequest,
    UpdateThemeRequest,
    UpdateBrandingRequest,
    UpdateShowcaseSlidesRequest,
    GrantPlanRequest,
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


# ─── TRUNG TÂM ĐIỀU HÀNH & GIÁM SÁT TIẾN TRÌNH THỜI GIAN THỰC (NOC COMMAND CENTER) ─
@router.get("/pipelines/live", dependencies=[Depends(get_current_admin)])
async def get_live_pipelines_endpoint():
    """
    [SCRUM-99] Trung tâm Điều hành & Giám sát Tiến trình Thời gian thực (NOC Command Center):
    - Thu thập toàn bộ trạng thái nạp giáo trình từ documents.db & sinh câu hỏi từ ai.db (generation_jobs).
    - Kết nối auth.db để định danh giảng viên, rag.db để đo thông lượng vector thực tế.
    - Không sử dụng tốc độ/thời gian giả lập hay giá trị mặc định tĩnh.
    """
    doc_conn = get_doc_connection()
    auth_conn = get_auth_connection()
    ai_conn = get_ai_connection()
    rag_conn = get_rag_connection()

    def _parse_iso_dt(raw: Any) -> Optional[datetime]:
        if not raw:
            return None
        s = str(raw).strip()
        if not s:
            return None
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
        except Exception:
            clean = s.replace("Z", "").split("+")[0].split(".")[0]
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
                try:
                    return datetime.strptime(clean, fmt)
                except Exception:
                    pass
            return None

    user_map: Dict[str, Dict[str, Any]] = {}
    if auth_conn:
        try:
            cursor = auth_conn.cursor()
            cursor.execute("SELECT id, email, full_name, role, department FROM users")
            for row in cursor.fetchall():
                u_obj = {
                    "email": row["email"],
                    "name": row["full_name"] or row["email"],
                    "role": row["role"] or "lecturer",
                    "department": (row["department"] if "department" in row.keys() else None) or "Chưa phân khoa",
                }
                user_map[row["id"]] = u_obj
                if row["email"]:
                    user_map[str(row["email"]).lower()] = u_obj
        except Exception:
            pass
        finally:
            auth_conn.close()

    def _resolve_user(uid: Any) -> Dict[str, Any]:
        uid_str = str(uid or "").strip()
        if uid_str in user_map:
            return user_map[uid_str]
        if uid_str.lower() in user_map:
            return user_map[uid_str.lower()]
        return {
            "name": f"Tài khoản {uid_str}" if uid_str else "Chưa xác định",
            "email": uid_str if "@" in uid_str else (uid_str or "—"),
            "role": "lecturer",
            "department": "Chưa phân khoa",
        }

    # Map real chunks & vector counts from documents.db / rag.db
    chunks_by_doc: Dict[str, int] = {}
    doc_names_map: Dict[str, str] = {}
    vector_indexed_at: Dict[str, datetime] = {}
    if rag_conn:
        try:
            for vr in rag_conn.execute("SELECT document_id, indexed_at FROM vector_indexes").fetchall():
                if vr["document_id"] and vr["indexed_at"]:
                    dt_v = _parse_iso_dt(vr["indexed_at"])
                    if dt_v:
                        vector_indexed_at[vr["document_id"]] = dt_v
        except Exception:
            pass
        finally:
            rag_conn.close()

    documents_list = []
    active_count = 0
    completed_count = 0
    stalled_count = 0
    parse_pages_sum = 0
    parse_sec_sum = 0.0
    embed_chunks_sum = 0
    embed_sec_sum = 0.0
    now_dt = datetime.now(timezone.utc).replace(tzinfo=None)

    if doc_conn:
        try:
            cursor = doc_conn.cursor()
            try:
                for cr in cursor.execute("SELECT document_id, COUNT(*) AS cnt FROM document_chunks GROUP BY document_id").fetchall():
                    chunks_by_doc[cr["document_id"]] = int(cr["cnt"] or 0)
            except Exception:
                pass

            cursor.execute("""
                SELECT id, user_id, name, file_size, total_pages, chapters_count,
                       status, progress, error_message, created_at, updated_at
                FROM documents
                ORDER BY
                    CASE
                        WHEN status IN ('uploading', 'extracting', 'embedding') THEN 0
                        WHEN status = 'error' THEN 1
                        ELSE 2
                    END ASC,
                    COALESCE(updated_at, created_at) DESC
                LIMIT 35
            """)
            rows = cursor.fetchall()

            for r in rows:
                doc_names_map[r["id"]] = r["name"]
                status_val = r["status"] or "ready"
                prog_val = r["progress"] if r["progress"] is not None else 100
                err_msg = r["error_message"]

                c_dt = _parse_iso_dt(r["created_at"])
                u_dt = _parse_iso_dt(r["updated_at"])
                v_dt = vector_indexed_at.get(r["id"])
                elapsed_sec: Optional[int] = None
                is_running = status_val in ["extracting", "embedding", "uploading"]

                if c_dt:
                    if status_val == "ready":
                        end_dt = v_dt or u_dt
                        if end_dt:
                            diff = int((end_dt - c_dt).total_seconds())
                            # Chỉ ghi nhận thời lượng chạy thực tế trong 1 phiên (<= 3600s); tránh 1,641,416s khi giáo trình được reprocess sau nhiều ngày
                            if 0 <= diff <= 3600:
                                elapsed_sec = diff
                    elif is_running:
                        base_dt = u_dt if (u_dt and u_dt >= c_dt) else c_dt
                        diff = max(1, int((now_dt - base_dt).total_seconds()))
                        elapsed_sec = diff if diff <= 86400 else None
                    elif status_val == "error":
                        base_dt = u_dt or c_dt
                        diff = int((base_dt - c_dt).total_seconds())
                        if 0 <= diff <= 3600:
                            elapsed_sec = diff

                # Collect measured parsing & embedding velocities only from real positive durations
                pages_cnt = int(r["total_pages"] or 0)
                chunks_cnt = chunks_by_doc.get(r["id"], 0)
                if status_val == "ready" and elapsed_sec and 0 < elapsed_sec <= 3600:
                    if pages_cnt > 0:
                        parse_pages_sum += pages_cnt
                        parse_sec_sum += float(elapsed_sec)
                    if chunks_cnt > 0:
                        embed_end = v_dt or u_dt
                        if c_dt and embed_end:
                            e_diff = (embed_end - c_dt).total_seconds()
                            if 0 < e_diff <= 3600:
                                embed_chunks_sum += chunks_cnt
                                embed_sec_sum += float(e_diff)

                is_running = status_val in ["extracting", "embedding", "uploading"]
                raw_idle_sec = (
                    max(1, int((now_dt - (u_dt if (u_dt and u_dt >= c_dt) else c_dt)).total_seconds()))
                    if (is_running and c_dt)
                    else None
                )
                is_stalled = is_running and raw_idle_sec is not None and raw_idle_sec > 300
                is_dead_zombie = is_running and raw_idle_sec is not None and raw_idle_sec > 1800

                if is_running and not is_dead_zombie:
                    active_count += 1
                elif status_val == "ready":
                    completed_count += 1

                if status_val == "error" or is_stalled:
                    stalled_count += 1

                u_info = _resolve_user(r["user_id"])

                if status_val == "ready":
                    stage_text = "Hoàn tất 100% (Sẵn sàng sinh đề)"
                    diag_note = f"Đã nạp {chunks_cnt} chunks vào kho tri thức" if chunks_cnt > 0 else "Hoàn tất xử lý tài liệu"
                elif status_val == "error":
                    stage_text = "Gặp sự cố gián đoạn"
                    diag_note = err_msg or "Lỗi xử lý tài liệu hoặc kết nối dịch vụ"
                elif status_val == "extracting":
                    if prog_val <= 15:
                        stage_text = "Hàng đợi tiếp nhận (Chờ bộ phân tích)"
                        diag_note = "Đang xếp hàng điều phối bóc tách an toàn phần cứng"
                    else:
                        stage_text = f"Bóc tách văn bản PyMuPDF ({pages_cnt} trang)"
                        diag_note = "Đang chạy bộ phân tích cú pháp PDF đa luồng"
                elif status_val == "embedding":
                    if prog_val >= 80:
                        stage_text = f"Lập chỉ mục Vector RAG ({r['chapters_count'] or 0} chương)"
                        diag_note = "Đang tính toán vector ngữ nghĩa ONNX MiniLM"
                    else:
                        stage_text = f"Hàng đợi điều phối AI ({r['chapters_count'] or 0} chương)"
                        diag_note = "Đang xếp hàng chờ tài nguyên nhúng vector"
                else:
                    stage_text = "Đang chuẩn bị tiếp nhận"
                    diag_note = "Tệp đang tải vào hàng đợi xử lý"

                documents_list.append({
                    "id": r["id"],
                    "type": "document",
                    "userId": r["user_id"],
                    "userName": u_info["name"],
                    "userEmail": u_info["email"],
                    "userRole": u_info["role"],
                    "userDept": u_info["department"],
                    "title": r["name"],
                    "fileSize": r["file_size"],
                    "totalPages": r["total_pages"],
                    "chaptersCount": r["chapters_count"],
                    "status": status_val,
                    "progress": prog_val,
                    "stage": stage_text,
                    "elapsedSeconds": elapsed_sec,
                    "isStalled": is_stalled,
                    "errorMessage": err_msg,
                    "diagnosticNote": diag_note,
                    "createdAt": str(r["created_at"]) if r["created_at"] else "",
                    "updatedAt": str(r["updated_at"]) if r["updated_at"] else ""
                })
        except Exception as e:
            logger.error(f"[ADMIN LIVE PIPELINE] Lỗi truy vấn documents.db: {e}")
        finally:
            doc_conn.close()

    # Thống kê tiến trình sinh câu hỏi AI thực tế từ ai.db (generation_jobs)
    if ai_conn:
        try:
            import json as _json
            cursor = ai_conn.cursor()
            cursor.execute("""
                SELECT id, user_id, document_id, chapters, total_requested, total_generated,
                       status, llm_provider, model_version, prompt_tokens, completion_tokens,
                       error_message, created_at, completed_at
                FROM generation_jobs
                ORDER BY created_at DESC
                LIMIT 30
            """)
            for jr in cursor.fetchall():
                ju_info = _resolve_user(jr["user_id"])
                c_dt = _parse_iso_dt(jr["created_at"])
                done_dt = _parse_iso_dt(jr["completed_at"])
                j_elapsed: Optional[int] = None
                j_status_raw = str(jr["status"] or "").lower()

                if c_dt:
                    if j_status_raw in ("completed", "ready", "success", "done"):
                        if done_dt:
                            diff = int((done_dt - c_dt).total_seconds())
                            if 0 <= diff <= 3600:
                                j_elapsed = diff
                    elif j_status_raw in ("running", "processing", "pending", "queued"):
                        diff = max(1, int((now_dt - c_dt).total_seconds()))
                        j_elapsed = diff if diff <= 86400 else None

                chap_count = 0
                if jr["chapters"]:
                    try:
                        parsed_ch = _json.loads(jr["chapters"]) if isinstance(jr["chapters"], str) else jr["chapters"]
                        if isinstance(parsed_ch, list):
                            chap_count = len(parsed_ch)
                    except Exception:
                        chap_count = 0

                if j_status_raw in ("completed", "ready", "success", "done"):
                    mapped_status = "ready"
                    j_prog = 100
                    completed_count += 1
                    stage_lbl = f"Sinh {jr['total_generated'] or 0}/{jr['total_requested'] or 0} câu hỏi hoàn tất"
                elif j_status_raw in ("failed", "error", "cancelled"):
                    mapped_status = "error"
                    j_prog = 0
                    stalled_count += 1
                    stage_lbl = "Tác vụ sinh câu hỏi AI gặp lỗi"
                else:
                    mapped_status = "generating"
                    req_cnt = int(jr["total_requested"] or 0)
                    gen_cnt = int(jr["total_generated"] or 0)
                    j_prog = min(95, int((gen_cnt / req_cnt) * 100)) if req_cnt > 0 else 50
                    stage_lbl = f"Đang sinh câu hỏi AI ({gen_cnt}/{req_cnt} câu)"

                raw_job_idle_sec = (
                    max(1, int((now_dt - c_dt).total_seconds()))
                    if (mapped_status == "generating" and c_dt)
                    else None
                )
                is_job_stalled = mapped_status == "generating" and raw_job_idle_sec is not None and raw_job_idle_sec > 300
                is_job_zombie = mapped_status == "generating" and raw_job_idle_sec is not None and raw_job_idle_sec > 1800
                if mapped_status == "generating" and not is_job_zombie:
                    active_count += 1
                if is_job_stalled:
                    stalled_count += 1

                tot_tok = int(jr["prompt_tokens"] or 0) + int(jr["completion_tokens"] or 0)
                model_lbl = jr["model_version"] or jr["llm_provider"] or "LLM"
                doc_title = doc_names_map.get(jr["document_id"]) or f"Tác vụ AI #{str(jr['id'])[:8]}"
                diag_parts = [f"Model: {model_lbl}", f"Sinh {jr['total_generated'] or 0}/{jr['total_requested'] or 0} câu"]
                if tot_tok > 0:
                    diag_parts.append(f"{tot_tok:,} tokens")
                if jr["error_message"]:
                    diag_parts.append(f"Lỗi: {jr['error_message']}")

                documents_list.append({
                    "id": jr["id"],
                    "type": "exam",
                    "userId": jr["user_id"],
                    "userName": ju_info["name"],
                    "userEmail": ju_info["email"],
                    "userRole": ju_info["role"],
                    "userDept": ju_info["department"],
                    "title": doc_title,
                    "fileSize": f"{jr['total_generated'] or 0} câu hỏi",
                    "totalPages": None,
                    "chaptersCount": chap_count,
                    "status": mapped_status,
                    "progress": j_prog,
                    "stage": stage_lbl,
                    "elapsedSeconds": j_elapsed,
                    "isStalled": is_job_stalled,
                    "errorMessage": jr["error_message"],
                    "diagnosticNote": " · ".join(diag_parts),
                    "createdAt": str(jr["created_at"]) if jr["created_at"] else "",
                    "updatedAt": str(jr["completed_at"] or jr["created_at"] or "")
                })
        except Exception as e:
            logger.error(f"[ADMIN LIVE PIPELINE] Lỗi truy vấn ai.db: {e}")
        finally:
            ai_conn.close()

    documents_list.sort(key=lambda item: item.get("createdAt") or "", reverse=True)

    # Bổ sung tiến trình hàng loạt Sửa Font & Đồng bộ RAG từ Redis nếu đang chạy
    batch_active_count = 0
    try:
        import json as _bjson
        for redis_url_env in (os.getenv("ADMIN_REDIS_URL"), os.getenv("REDIS_URL"), "redis://redis:6379/0", "redis://localhost:6379/0"):
            if not redis_url_env:
                continue
            try:
                import redis as _redis
                rc = _redis.Redis.from_url(redis_url_env, socket_connect_timeout=0.5, socket_timeout=0.5, decode_responses=True)
                raw_batch = rc.get("task:batch:reprocess_corrupted")
                rc.close()
                if raw_batch:
                    b_state = _bjson.loads(raw_batch)
                    if isinstance(b_state, dict) and b_state.get("running"):
                        hb_ts = float(b_state.get("lastHeartbeatAt") or b_state.get("startedAt") or 0)
                        hb_age = time.time() - hb_ts if hb_ts > 0 else 999999.0
                        if hb_ts > 0 and hb_age <= 180:
                            batch_active_count = 1
                            active_count += 1
                            documents_list.insert(0, {
                                "id": "batch-font-rag",
                                "type": "rag_batch",
                                "userId": "admin",
                                "userName": "Hệ thống Admin",
                                "userEmail": "admin",
                                "userRole": "admin",
                                "userDept": "Quản trị hệ thống",
                                "title": f"Quét Font & Đồng bộ RAG ({b_state.get('processed', 0)}/{b_state.get('total', 0)} cuốn)",
                                "fileSize": f"{b_state.get('total', 0)} giáo trình",
                                "totalPages": None,
                                "chaptersCount": None,
                                "status": "embedding",
                                "progress": int(b_state.get("overallPercent") or 10),
                                "stage": f"Đang xử lý: {b_state.get('currentDocName') or 'Khởi tạo...'}",
                                "elapsedSeconds": max(1, int(time.time() - float(b_state.get("startedAt") or time.time()))),
                                "isStalled": False,
                                "errorMessage": None,
                                "diagnosticNote": f"Hoàn tất {b_state.get('repairedCount', 0)} · Lỗi {b_state.get('failedCount', 0)}",
                                "createdAt": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
                                "updatedAt": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
                            })
                    break
            except Exception:
                continue
    except Exception:
        pass

    doc_ocr_active = sum(
        1 for t in documents_list
        if t.get("type") == "document"
        and t.get("status") in ("uploading", "extracting")
        and not (t.get("isStalled") and (t.get("elapsedSeconds") is None or int(t.get("elapsedSeconds") or 0) > 1800))
    )
    rag_vec_active = batch_active_count + sum(
        1 for t in documents_list
        if t.get("type") == "document"
        and t.get("status") == "embedding"
        and not (t.get("isStalled") and (t.get("elapsedSeconds") is None or int(t.get("elapsedSeconds") or 0) > 1800))
    )
    exam_gen_active = sum(
        1 for t in documents_list
        if t.get("type") == "exam"
        and t.get("status") == "generating"
        and not (t.get("isStalled") and (t.get("elapsedSeconds") is None or int(t.get("elapsedSeconds") or 0) > 1800))
    )

    avg_parsing_vel = (
        f"{round(parse_pages_sum / parse_sec_sum, 1)} trang/s"
        if parse_sec_sum > 0 and parse_pages_sum > 0
        else "Chưa có mẫu đo"
    )
    avg_embedding_vel = (
        f"{round(embed_chunks_sum / embed_sec_sum, 1)} chunks/s"
        if embed_sec_sum > 0 and embed_chunks_sum > 0
        else "Chưa có mẫu đo"
    )

    cpu_cores = os.cpu_count() or 4
    return {
        "status": "success",
        "timestamp": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
        "summary": {
            "activePipelines": active_count,
            "completedToday": completed_count,
            "stalledOrErrors": stalled_count,
            "totalTasks": len(documents_list),
            "activeByType": {
                "documentOcr": doc_ocr_active,
                "ragVector": rag_vec_active,
                "examAi": exam_gen_active,
            },
            "avgParsingVelocity": avg_parsing_vel,
            "avgEmbeddingVelocity": avg_embedding_vel,
            "hardwareAcceleration": f"ONNX Green AI ({cpu_cores} Cores)",
            "memoryMode": "ChromaDB Persistent (HNSW Cosine)"
        },
        "tasks": documents_list
    }


def _validate_pipeline_doc_id(document_id: str) -> str:
    clean_id = (document_id or "").strip()
    if not clean_id or not re.fullmatch(r"[A-Za-z0-9._-]+", clean_id) or ".." in clean_id:
        raise HTTPException(status_code=400, detail="Mã tài liệu không hợp lệ.")
    return clean_id


@router.post("/pipelines/{document_id}/retry", dependencies=[Depends(get_current_admin)])
async def retry_pipeline_endpoint(document_id: str):
    """Admin kích hoạt chạy lại tác vụ bị lỗi hoặc bị gián đoạn"""
    safe_id = _validate_pipeline_doc_id(document_id)
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            res = await client.post(f"{resolve_service_base_url(8002)}/documents/{safe_id}/retry")
            return res.json()
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Không thể kết nối Document Service: {str(e)}")


@router.post("/pipelines/{document_id}/cancel", dependencies=[Depends(get_current_admin)])
async def cancel_pipeline_endpoint(document_id: str):
    """Admin hủy tác vụ đang chạy để giải phóng tài nguyên CPU/RAM"""
    safe_id = _validate_pipeline_doc_id(document_id)
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            res = await client.post(f"{resolve_service_base_url(8002)}/documents/{safe_id}/cancel")
            return res.json()
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Không thể kết nối Document Service: {str(e)}")
