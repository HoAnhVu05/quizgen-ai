# -*- coding: utf-8 -*-
"""
Quarantine, User Appeal & Admin Moderation Router for Document Service.
"""

from __future__ import annotations

import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

try:
    from ..abuse_guard import (
        _open_compat_conn,
        _write_admin_audit_log,
        get_user_upload_guard_status,
        get_users_cooldown_map,
    )
    from ..auth import get_current_user_id, get_optional_user_info
    from ..cache import cache
    from ..database import get_db
    from ..models import DocumentAbuseLogDB, DocumentDB
    from ..storage_helpers import AUTH_DB_PATH, EXTRACTED_IMAGES_DIR, QUARANTINE_DIR, STORAGE_DIR
    from . import quarantine_review as _review
    from . import quarantine_evidence as _evidence
    from ..moderation_evidence import extract_location_chips
except ImportError:
    from abuse_guard import (
        _open_compat_conn,
        _write_admin_audit_log,
        get_user_upload_guard_status,
        get_users_cooldown_map,
    )
    from auth import get_current_user_id, get_optional_user_info
    from cache import cache
    from database import get_db
    from models import DocumentAbuseLogDB, DocumentDB
    from storage_helpers import AUTH_DB_PATH, EXTRACTED_IMAGES_DIR, QUARANTINE_DIR, STORAGE_DIR
    import quarantine_review as _review
    import quarantine_evidence as _evidence
    from moderation_evidence import extract_location_chips

logger = logging.getLogger("document-service.quarantine")

RAG_SERVICE_URL = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/")
if "rag-service" in RAG_SERVICE_URL and not os.path.exists("/.dockerenv"):
    RAG_SERVICE_URL = "http://127.0.0.1:8003"

router = APIRouter(tags=["Document Quarantine & Appeals"])

_pipeline_runner: Optional[Callable[..., Any]] = None


def bind_pipeline_runner(fn: Callable[..., Any]) -> None:
    """Đăng ký callback process_document_pipeline từ main.py tránh circular import."""
    global _pipeline_runner
    _pipeline_runner = fn


def _require_admin(user_info: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    role = ((user_info or {}).get("role") or "").strip().lower()
    uid = (user_info or {}).get("user_id") or (user_info or {}).get("id") or ""
    if role not in ("admin", "super_admin") and uid not in ("admin", "usr-adm-quizgen"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Quản trị viên hệ thống mới có quyền truy cập Khu cách ly & Kiểm duyệt tài liệu.",
        )
    return user_info or {"id": uid, "user_id": uid, "role": "admin", "email": "admin@quizgen.ai"}


def _build_content_disposition(disposition: str, filename: str) -> str:
    import urllib.parse
    clean = str(filename or "document").replace("\r", "").replace("\n", "").replace('"', "'").strip() or "document"
    ascii_fb = clean.encode("ascii", "ignore").decode("ascii").strip() or "document"
    encoded = urllib.parse.quote(clean, safe="")
    return f"{disposition}; filename=\"{ascii_fb}\"; filename*=UTF-8''{encoded}"


def _lookup_users_map(user_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    from ..abuse_guard_store import _canonical_uid
    result: Dict[str, Dict[str, Any]] = {}
    clean_ids = sorted({str(u).strip() for u in user_ids if u})
    if not clean_ids:
        return result
    canon_by_raw = {raw: _canonical_uid(raw) for raw in clean_ids}
    canon_ids = sorted(set(canon_by_raw.values()))
    try:
        conn = _open_compat_conn(AUTH_DB_PATH, "auth,public", readonly=True)
        if not conn:
            return result
        try:
            placeholders = ",".join("?" for _ in canon_ids)
            rows = conn.execute(
                f"SELECT id, email, full_name, role, status, lock_reason FROM users WHERE id IN ({placeholders})",
                tuple(canon_ids),
            ).fetchall()
            by_canon = {
                str(r["id"]): {
                    "email": r["email"],
                    "fullName": r["full_name"],
                    "role": r["role"],
                    "userStatus": r["status"] or "active",
                    "lockReason": r["lock_reason"],
                }
                for r in rows
            }
            for raw, canon in canon_by_raw.items():
                if canon in by_canon:
                    result[raw] = by_canon[canon]
        finally:
            conn.close()
    except Exception as exc:
        logger.warning("[Quarantine] User lookup warning: %s", exc)
    return result


def _build_rag_headers(user_id: Optional[str] = None) -> Dict[str, str]:
    headers: Dict[str, str] = {}
    if user_id:
        headers["X-User-Id"] = str(user_id)
    gw_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    if gw_secret:
        headers["X-Internal-Gateway-Secret"] = gw_secret
    return headers


def _delete_extracted_images(doc_id: str) -> None:
    try:
        if EXTRACTED_IMAGES_DIR.exists():
            for img_f in EXTRACTED_IMAGES_DIR.glob(f"{doc_id}_*"):
                try:
                    img_f.unlink()
                except Exception as exc:
                    logger.warning("[Quarantine] Cannot unlink image %s: %s", img_f, exc)
    except Exception as exc:
        logger.warning("[Quarantine] Extracted image cleanup warning for %s: %s", doc_id, exc)


def _wipe_rag_and_cache(doc_id: str, user_id: Optional[str] = None) -> None:
    try:
        cache.clear_document_cache(doc_id)
    except Exception as exc:
        logger.warning("[Quarantine] Cache cleanup warning for %s: %s", doc_id, exc)
    try:
        with httpx.Client(timeout=15.0) as client:
            client.delete(
                f"{RAG_SERVICE_URL}/vectors/document/{doc_id}",
                headers=_build_rag_headers(user_id),
            )
    except Exception as exc:
        logger.warning("[Quarantine] RAG delete warning for %s: %s", doc_id, exc)


def _resolve_quarantine_file(doc: DocumentDB) -> Optional[Path]:
    candidates = [
        getattr(doc, "quarantine_path", None),
        getattr(doc, "file_path", None),
        str(QUARANTINE_DIR / f"{doc.id}_{doc.name}"),
        str(STORAGE_DIR / f"{doc.id}_{doc.name}"),
    ]
    for p in candidates:
        if p and os.path.exists(p) and os.path.isfile(p):
            return Path(p)
    return None


@router.get(
    "/upload-guard-status",
    tags=["quanta_tool"],
    description="Xem trạng thái hạn mức và bộ lọc bảo vệ tải lên giáo trình của giảng viên.",
)
@router.get("/documents/upload-guard-status")
def read_upload_guard_status(
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    role = (user_info or {}).get("role")
    return get_user_upload_guard_status(db, user_id, role, cache)


@router.post("/{document_id}/appeal")
@router.post("/documents/{document_id}/appeal")
def submit_document_appeal(
    document_id: str,
    payload: Dict[str, Any] = Body(...),
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Người dùng gửi giải trình khiếu nại cho tài liệu bị Lưới lọc chặn (không cần tải lại tệp)."""
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")

    from ..doc_common import _is_doc_owner_or_staff
    _uid, is_staff, is_owner = _is_doc_owner_or_staff(doc, user_info, fallback_user_id=user_id)
    if not is_owner and not is_staff:
        raise HTTPException(status_code=403, detail="Bạn không có quyền khiếu nại tài liệu của người khác.")

    if doc.status != "quarantined":
        if doc.status == "appealing":
            raise HTTPException(status_code=400, detail="Tài liệu này đã gửi khiếu nại và đang chờ Ban Quản trị kiểm tra.")
        raise HTTPException(status_code=400, detail="Chỉ có thể khiếu nại các tài liệu đang bị cách ly kiểm duyệt.")

    if getattr(doc, "appeal_status", None) == "denied":
        raise HTTPException(status_code=400, detail="Khiếu nại của tài liệu này đã được Quản trị viên xem xét và từ chối trước đó.")

    phys = _resolve_quarantine_file(doc)
    if not phys:
        raise HTTPException(status_code=400, detail="Tệp gốc không còn lưu trữ trên máy chủ để kiểm tra lại.")

    reason = str(payload.get("reason") or "").strip()
    if len(reason) < 8:
        raise HTTPException(status_code=400, detail="Vui lòng nhập nội dung giải trình rõ ràng (tối thiểu 8 ký tự).")

    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    doc.status = "appealing"
    doc.moderation_status = "appealing"
    doc.appeal_status = "pending"
    doc.appeal_reason = reason[:500]
    doc.appealed_at = now_utc
    doc.updated_at = now_utc
    db.commit()

    caller_email = str((user_info or {}).get("email") or "").strip().lower()
    _write_admin_audit_log(
        actor_email=caller_email or user_id,
        action="USER_APPEAL_QUARANTINED_DOC",
        detail=f"Người dùng gửi khiếu nại cho '{doc.name}' ({doc.id}): {reason[:180]}",
        severity="info",
    )

    return {
        "status": "success",
        "documentId": doc.id,
        "appealStatus": "pending",
        "message": "Đã gửi yêu cầu kiểm tra lại tới Quản trị viên. Tệp gốc của bạn vẫn được giữ an toàn — không cần tải lên lại!",
    }


@router.get("/admin/quarantine")
@router.get("/documents/admin/quarantine")
def list_quarantine_queue(
    filter_status: str = Query("all"),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Admin xem danh sách tài liệu bị chặn/khiếu nại cùng điểm Strike và trạng thái khóa của người tải."""
    _require_admin(user_info)

    docs = (
        db.query(DocumentDB)
        .filter(
            DocumentDB.status.in_(["quarantined", "appealing", "rejected_final"])
            | (DocumentDB.moderation_status == "flagged_review")
        )
        .order_by(DocumentDB.appealed_at.desc(), DocumentDB.created_at.desc())
        .all()
    )

    users_map = _lookup_users_map([d.user_id for d in docs if d.user_id])
    cooldown_map = get_users_cooldown_map(cache, [d.user_id for d in docs if d.user_id])
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=24)
    abuse_rows = (
        db.query(DocumentAbuseLogDB)
        .filter(DocumentAbuseLogDB.resolved == 0, DocumentAbuseLogDB.created_at >= cutoff)
        .all()
    )
    strikes_by_user: Dict[str, int] = {}
    for ab in abuse_rows:
        strikes_by_user[ab.user_id] = strikes_by_user.get(ab.user_id, 0) + int(ab.strike_points or 0)

    appealing_cnt = sum(1 for d in docs if d.status == "appealing")
    quarantined_cnt = sum(1 for d in docs if d.status == "quarantined")
    rejected_cnt = sum(1 for d in docs if d.status == "rejected_final")
    nsfw_cnt = sum(1 for d in docs if (d.moderation_category or "") in ("nsfw_explicit", "harmful_spam"))
    locked_users_cnt = sum(1 for u in users_map.values() if u.get("userStatus") == "locked")

    f_clean = (filter_status or "all").strip().lower()
    items: List[Dict[str, Any]] = []
    for d in docs:
        if f_clean == "appealing" and d.status != "appealing":
            continue
        if f_clean == "quarantined" and d.status != "quarantined":
            continue
        if f_clean == "rejected_final" and d.status != "rejected_final":
            continue
        if f_clean == "nsfw" and (d.moderation_category or "") not in ("nsfw_explicit", "harmful_spam"):
            continue
        if f_clean == "flagged_review" and d.moderation_status != "flagged_review":
            continue

        u_meta = users_map.get(d.user_id or "", {})
        cd_meta = cooldown_map.get(d.user_id or "", {})
        phys = _resolve_quarantine_file(d)
        items.append({
            "id": d.id,
            "userId": d.user_id,
            "userEmail": u_meta.get("email") or d.user_id,
            "userName": u_meta.get("fullName") or d.author_name or d.user_id,
            "userRole": u_meta.get("role") or "lecturer",
            "userStatus": u_meta.get("userStatus") or "active",
            "strikePoints24h": strikes_by_user.get(d.user_id or "", 0),
            "isCooldownActive": bool(cd_meta.get("isCooldownActive", False)),
            "cooldownRemainingSeconds": int(cd_meta.get("cooldownRemainingSeconds", 0) or 0),
            "cooldownUntil": cd_meta.get("cooldownUntil"),
            "name": d.name,
            "size": d.file_size,
            "status": d.status,
            "moderationStatus": getattr(d, "moderation_status", None) or d.status,
            "moderationCategory": getattr(d, "moderation_category", None) or "unrelated_junk",
            "moderationReason": getattr(d, "moderation_reason", None) or d.error_message or "",
            "moderationConfidence": getattr(d, "moderation_confidence", None),
            "evidenceLocations": extract_location_chips(d),
            "appealStatus": getattr(d, "appeal_status", None),
            "appealReason": getattr(d, "appeal_reason", None),
            "appealedAt": d.appealed_at.strftime("%d/%m/%Y %H:%M") if getattr(d, "appealed_at", None) else None,
            "reviewedBy": getattr(d, "reviewed_by", None),
            "adminReviewNote": getattr(d, "admin_review_note", None),
            "hasPhysicalFile": phys is not None,
            "scanLanguage": getattr(d, "scan_language", "auto") or "auto",
            "createdAt": d.created_at.strftime("%d/%m/%Y %H:%M") if d.created_at else "",
        })

    items.sort(key=lambda it: (0 if it["status"] == "appealing" else (1 if it["status"] == "quarantined" else 2)))

    return {
        "status": "success",
        "summary": {
            "total": len(docs),
            "appealingCount": appealing_cnt,
            "quarantinedCount": quarantined_cnt,
            "rejectedCount": rejected_cnt,
            "nsfwCount": nsfw_cnt,
            "lockedUsersCount": locked_users_cnt,
        },
        "items": items,
    }


@router.get("/admin/quarantine/{document_id}/preview")
@router.get("/documents/admin/quarantine/{document_id}/preview")
def preview_quarantined_file(
    document_id: str,
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Admin xem trước hoặc tải xuống tệp gốc đang nằm ở Khu cách ly (an toàn với nosniff)."""
    _require_admin(user_info)
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")

    phys = _resolve_quarantine_file(doc)
    if not phys:
        raise HTTPException(status_code=404, detail="Tệp gốc không còn tồn tại trên máy chủ (có thể đã bị dọn xóa).")

    ext = phys.suffix.lower()
    media = "application/pdf" if ext == ".pdf" else ("text/plain; charset=utf-8" if ext == ".txt" else "application/octet-stream")
    disposition = "inline" if ext in (".pdf", ".txt") else "attachment"
    return FileResponse(
        path=str(phys),
        media_type=media,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": _build_content_disposition(disposition, doc.name or phys.name),
        },
    )


_review.bind_facade(sys.modules[__name__])
review_quarantined_document = _review.review_quarantined_document
admin_clear_user_cooldown_strikes = _review.admin_clear_user_cooldown_strikes
router.include_router(_review.router)
router.include_router(_evidence.router)
