# -*- coding: utf-8 -*-
"""
Quarantine, User Appeal & Admin Moderation Router for Document Service.
Quản lý tệp bị Lưới lọc chặn (Khu cách ly), luồng Khiếu nại của Người dùng,
xem trước tệp gốc từ volume doc_data và Duyệt nạp lại / Xóa / Khóa tài khoản phía Admin.
"""

from __future__ import annotations

import logging
import os
import shutil
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Body, status
from fastapi.responses import FileResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

try:
    from ..abuse_guard import (
        EXEMPT_ROLES,
        _auto_lock_user_account,
        _open_compat_conn,
        _write_admin_audit_log,
        clear_strikes_and_maybe_unlock,
        clear_user_cooldown_and_strikes,
        get_user_upload_guard_status,
        get_users_cooldown_map,
    )
    from ..auth import get_current_user_id, get_optional_user_info
    from ..bundle_builder import cleanup_worker_artifacts
    from ..cache import cache
    from ..database import SessionLocal, get_db
    from ..models import (
        BlockedDocumentHashDB,
        DocumentAbuseLogDB,
        DocumentChapterDB,
        DocumentChunkDB,
        DocumentDB,
        WorkerUpgradeJobDB,
    )
    from ..policy_config import get_moderation_policy
    from ..storage_helpers import AUTH_DB_PATH, EXTRACTED_IMAGES_DIR, QUARANTINE_DIR, STORAGE_DIR
except ImportError:
    from abuse_guard import (
        EXEMPT_ROLES,
        _auto_lock_user_account,
        _open_compat_conn,
        _write_admin_audit_log,
        clear_strikes_and_maybe_unlock,
        clear_user_cooldown_and_strikes,
        get_user_upload_guard_status,
        get_users_cooldown_map,
    )
    from auth import get_current_user_id, get_optional_user_info
    from bundle_builder import cleanup_worker_artifacts
    from cache import cache
    from database import SessionLocal, get_db
    from models import (
        BlockedDocumentHashDB,
        DocumentAbuseLogDB,
        DocumentChapterDB,
        DocumentChunkDB,
        DocumentDB,
        WorkerUpgradeJobDB,
    )
    from policy_config import get_moderation_policy
    from storage_helpers import AUTH_DB_PATH, EXTRACTED_IMAGES_DIR, QUARANTINE_DIR, STORAGE_DIR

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
    if role != "admin" and uid not in ("admin", "usr-adm-quizgen"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Chỉ Quản trị viên hệ thống mới có quyền truy cập Khu cách ly & Kiểm duyệt tài liệu.",
        )
    return user_info or {"id": uid, "user_id": uid, "role": "admin", "email": "admin@quizgen.ai"}


def _lookup_users_map(user_ids: List[str]) -> Dict[str, Dict[str, Any]]:
    result: Dict[str, Dict[str, Any]] = {}
    clean_ids = sorted({str(u).strip() for u in user_ids if u})
    if not clean_ids:
        return result
    try:
        conn = _open_compat_conn(AUTH_DB_PATH, "auth,public", readonly=True)
        if not conn:
            return result
        try:
            placeholders = ",".join("?" for _ in clean_ids)
            rows = conn.execute(
                f"SELECT id, email, full_name, role, status, lock_reason FROM users WHERE id IN ({placeholders})",
                tuple(clean_ids),
            ).fetchall()
            for r in rows:
                result[str(r["id"])] = {
                    "email": r["email"],
                    "fullName": r["full_name"],
                    "role": r["role"],
                    "userStatus": r["status"] or "active",
                    "lockReason": r["lock_reason"],
                }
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

    caller_email = str((user_info or {}).get("email") or "").strip().lower()
    is_owner = (doc.user_id == user_id) or (caller_email and str(doc.user_id or "").lower() == caller_email)
    caller_role = str((user_info or {}).get("role") or "").strip().lower()
    if not is_owner and caller_role != "admin":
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
            "appealStatus": getattr(d, "appeal_status", None),
            "appealReason": getattr(d, "appeal_reason", None),
            "appealedAt": d.appealed_at.strftime("%d/%m/%Y %H:%M") if getattr(d, "appealed_at", None) else None,
            "reviewedBy": getattr(d, "reviewed_by", None),
            "adminReviewNote": getattr(d, "admin_review_note", None),
            "hasPhysicalFile": phys is not None,
            "scanLanguage": getattr(d, "scan_language", "auto") or "auto",
            "createdAt": d.created_at.strftime("%d/%m/%Y %H:%M") if d.created_at else "",
        })

    # Ưu tiên khiếu nại chờ duyệt lên đầu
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
        filename=doc.name or phys.name,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'{disposition}; filename="{phys.name}"',
        },
    )


@router.post("/admin/quarantine/{document_id}/review")
@router.post("/documents/admin/quarantine/{document_id}/review")
def review_quarantined_document(
    document_id: str,
    payload: Dict[str, Any] = Body(...),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """
    Admin xử lý hồ sơ Khu cách ly / Khiếu nại:
    - 'approve_reingest': Xóa Strike, mở khóa TK (nếu bị khóa oan), trả file về kho và chạy lại pipeline (skip_screening=True).
    - 'reject_purge': Giữ kết luận từ chối vĩnh viễn + Xóa tệp rác khỏi ổ đĩa.
    - 'reject_and_lock': Từ chối + Xóa rác + Khóa tài khoản người tải.
    - 'unlock_user': Mở khóa tài khoản người tải ngay lập tức.
    """
    admin_info = _require_admin(user_info)
    actor_email = str(admin_info.get("email") or "admin@quizgen.ai")
    decision = str(payload.get("decision") or "").strip().lower()
    note = str(payload.get("note") or "").strip()[:500]
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")

    if decision == "approve_reingest":
        phys = _resolve_quarantine_file(doc)
        if not phys:
            raise HTTPException(status_code=400, detail="Không tìm thấy tệp gốc trong Khu cách ly để nạp lại.")

        was_quarantined_moderation = (
            doc.status in ("quarantined", "appealing", "rejected_final")
            or getattr(doc, "moderation_status", None) in ("quarantined", "appealing", "flagged_review")
        ) and doc.status != "error"

        target_path = STORAGE_DIR / f"{doc.id}_{doc.name}"
        if phys.resolve() != target_path.resolve():
            target_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(phys), str(target_path))

        unlocked = clear_strikes_and_maybe_unlock(db, cache, doc.user_id, doc.id, actor_email=actor_email)
        if getattr(doc, "file_hash", None):
            try:
                db.query(BlockedDocumentHashDB).filter(BlockedDocumentHashDB.file_hash == doc.file_hash).delete()
            except Exception as exc:
                logger.warning("[Quarantine] Blocked hash cleanup warning for %s: %s", doc.id, exc)

        doc.file_path = str(target_path)
        doc.quarantine_path = None
        doc.status = "extracting"
        doc.progress = 15
        doc.error_message = None
        doc.moderation_status = "approved"
        doc.moderation_reason = None
        doc.moderation_category = None
        doc.appeal_status = "accepted" if doc.appeal_status else None
        doc.reviewed_by = actor_email
        new_run_id = uuid4().hex[:12]
        if hasattr(doc, "active_run_id"):
            doc.active_run_id = new_run_id

        # Khôi phục trạng thái bản mặc định nếu chưa có bản ready khác trong Đời sách (hoặc lineage_id là None)
        if not getattr(doc, "lineage_id", None):
            doc.is_active_version = 1
        else:
            has_active_ready_sib = (
                db.query(DocumentDB)
                .filter(
                    or_(DocumentDB.lineage_id == doc.lineage_id, DocumentDB.id == doc.lineage_id),
                    DocumentDB.id != doc.id,
                    DocumentDB.status == "ready",
                    DocumentDB.is_active_version == 1,
                )
                .first()
            )
            if not has_active_ready_sib:
                doc.is_active_version = 1

        # Hủy mọi job Worker đang pending/claimed trước đó của tài liệu này
        db.query(WorkerUpgradeJobDB).filter(
            WorkerUpgradeJobDB.document_id == doc.id,
            WorkerUpgradeJobDB.status.in_(["pending", "claimed"]),
        ).update({"status": "cancelled", "stage": "cancelled_on_reingest", "updated_at": now_utc}, synchronize_session=False)

        doc.reviewed_at = now_utc
        doc.admin_review_note = note or "Quản trị viên đã xác nhận tài liệu hợp lệ và kích hoạt nạp vào hệ thống."
        doc.updated_at = now_utc
        db.commit()

        if hasattr(cache, "clear_cancel_flag"):
            cache.clear_cancel_flag(doc.id)
        if hasattr(cache, "set_active_run_id"):
            cache.set_active_run_id(doc.id, new_run_id)
        cache.set_upload_progress(doc.id, progress=15, status="extracting", stage="admin_approved_reingest", run_id=new_run_id)
        ext = doc.name.rsplit(".", 1)[-1].lower() if "." in (doc.name or "") else "pdf"
        scan_lang = getattr(doc, "scan_language", "auto") or "auto"

        u_meta = _lookup_users_map([doc.user_id]).get(doc.user_id or "", {}) if doc.user_id else {}
        owner_role = str(u_meta.get("role") or "lecturer").strip().lower()
        owner_email = str(u_meta.get("email") or "").strip() or None
        try:
            mod_pol = get_moderation_policy()
            max_ocr_pages = int(
                mod_pol.get("max_ocr_pages_per_doc")
                or mod_pol.get("max_ocr_pages")
                or min(int(mod_pol.get("max_pdf_pages") or 300), 600)
            )
            max_ocr_seconds = float(mod_pol.get("ocr_max_seconds_per_doc") or 1800.0)
        except Exception:
            max_ocr_pages = 300
            max_ocr_seconds = 1800.0

        if _pipeline_runner is not None:
            threading.Thread(
                target=_pipeline_runner,
                kwargs={
                    "document_id": doc.id,
                    "file_path": str(target_path),
                    "filename": doc.name,
                    "ext": ext,
                    "user_id": doc.user_id,
                    "skip_screening": bool(was_quarantined_moderation),
                    "scan_language": scan_lang,
                    "user_role": owner_role,
                    "user_email": owner_email,
                    "cancel_check": (lambda d_id=doc.id, r_id=new_run_id: getattr(cache, "is_run_stale_or_cancelled", lambda _x, _r=None: False)(d_id, r_id)),
                    "max_ocr_pages": max_ocr_pages,
                    "max_ocr_seconds": max_ocr_seconds,
                    "run_id": new_run_id,
                },
                daemon=True,
                name=f"reingest-{doc.id}",
            ).start()

        _write_admin_audit_log(
            actor_email=actor_email,
            action="ADMIN_APPROVE_QUARANTINE_REINGEST",
            detail=f"Admin duyệt & nạp lại '{doc.name}' ({doc.id}) từ khu cách ly." + (" Đã tự động mở khóa TK." if unlocked else ""),
            severity="info",
        )
        return {
            "status": "success",
            "unlockedUser": unlocked,
            "message": f"Đã duyệt hợp lệ và kích hoạt bóc tách giáo trình '{doc.name}' (không cần người dùng tải lại)."
            + (" Tài khoản người dùng cũng đã được mở khóa." if unlocked else ""),
        }

    if decision in ("reject_purge", "reject_and_lock"):
        # Hủy & xoay vòng active_run_id trước khi xóa toàn bộ dữ liệu vật lý + vector
        new_run_id = f"rejected-{uuid4().hex[:10]}"
        try:
            cache.set_cancel_flag(doc.id)
            cache.set_active_run_id(doc.id, new_run_id)
        except Exception as exc:
            logger.warning("[Quarantine] Cache cancel/run rotation warning for %s: %s", doc.id, exc)

        phys = _resolve_quarantine_file(doc)
        if phys and phys.exists():
            try:
                phys.unlink()
            except Exception as exc:
                logger.warning("[Quarantine] Failed to unlink file %s: %s", phys, exc)
        for folder in (STORAGE_DIR, QUARANTINE_DIR):
            try:
                for extra_f in folder.glob(f"{doc.id}_*"):
                    if extra_f.is_file():
                        extra_f.unlink()
            except Exception as exc:
                logger.warning("[Quarantine] Extra physical file cleanup warning in %s for %s: %s", folder, doc.id, exc)

        # DocumentDB.file_path có ràng buộc nullable=False trong models.py nên gán chuỗi rỗng "" để xóa dấu vết đường dẫn an toàn
        doc.file_path = ""
        doc.quarantine_path = None
        doc.active_run_id = new_run_id
        doc.is_shared = 0
        doc.sharing_scope = "private"
        doc.is_approved = 0
        doc.is_active_version = 0
        doc.worker_status = "revoked"
        doc.status = "rejected_final"
        doc.progress = 0
        doc.moderation_status = "rejected_final"
        doc.appeal_status = "denied" if doc.appeal_status else None
        doc.reviewed_by = actor_email
        doc.reviewed_at = now_utc
        doc.admin_review_note = note or "Quản trị viên xác nhận tài liệu không đạt quy chuẩn học liệu và đã xóa tệp."
        doc.error_message = doc.admin_review_note
        doc.updated_at = now_utc
        try:
            from .lineage_dedup import promote_healthy_sibling
            promote_healthy_sibling(db, doc, now_utc)
        except Exception as prom_err:
            logger.warning("[Quarantine] Sibling promotion warning for %s: %s", doc.id, prom_err)
        if getattr(doc, "file_hash", None):
            try:
                existing_bh = db.execute(select(BlockedDocumentHashDB).filter_by(file_hash=doc.file_hash)).scalar_one_or_none()
                if not existing_bh:
                    db.add(BlockedDocumentHashDB(
                        file_hash=doc.file_hash,
                        filename=doc.name,
                        category=getattr(doc, "moderation_category", None) or "unrelated_junk",
                        reason=doc.admin_review_note,
                        blocked_by=actor_email,
                        text_simhash=getattr(doc, "text_simhash", None),
                        text_shingles=getattr(doc, "text_shingles", None),
                        created_at=now_utc,
                    ))
            except Exception as exc:
                logger.warning("[Quarantine] BlockedDocumentHashDB insert warning for %s: %s", doc.id, exc)

        db.query(DocumentChunkDB).filter_by(document_id=doc.id).delete(synchronize_session=False)
        db.query(DocumentChapterDB).filter_by(document_id=doc.id).delete(synchronize_session=False)
        db.query(WorkerUpgradeJobDB).filter_by(document_id=doc.id).delete(synchronize_session=False)
        db.commit()

        cleanup_worker_artifacts(doc.id)
        _delete_extracted_images(doc.id)
        _wipe_rag_and_cache(doc.id, user_id=doc.user_id)

        locked_now = False
        if decision == "reject_and_lock" and doc.user_id:
            lock_reason = note or f"Khóa tài khoản do tải lên tài liệu vi phạm quy chuẩn ('{doc.name}')."
            locked_now = _auto_lock_user_account(doc.user_id, cache, lock_reason)

        _write_admin_audit_log(
            actor_email=actor_email,
            action="ADMIN_REJECT_QUARANTINE",
            detail=f"Admin từ chối vĩnh viễn & xóa tệp '{doc.name}' ({doc.id})." + (" Kèm khóa tài khoản." if locked_now else ""),
            severity="critical" if locked_now else "warning",
        )
        return {
            "status": "success",
            "lockedUser": locked_now,
            "message": f"Đã từ chối vĩnh viễn và dọn sạch tệp '{doc.name}' khỏi máy chủ."
            + (" Tài khoản vi phạm đã bị khóa và thu hồi phiên đăng nhập." if locked_now else ""),
        }

    if decision == "unlock_user":
        # Mở khóa / Gỡ Cooldown & Strike cho tài khoản KHÔNG xóa BlockedDocumentHashDB của tệp rác;
        # chỉ decision == "approve_reingest" mới gỡ hash chặn của tệp.
        res = clear_user_cooldown_and_strikes(
            db=db,
            cache_client=cache,
            user_id=doc.user_id,
            actor_email=actor_email,
            unlock_account=True,
        )
        unlocked = bool(res.get("unlocked"))
        return {
            "status": "success",
            "unlockedUser": unlocked,
            "message": "Đã xóa điểm vi phạm và mở khóa quyền tải lên cho người dùng." if unlocked else "Đã gỡ tạm khóa tải lên và xóa điểm vi phạm cho người dùng.",
        }

    raise HTTPException(status_code=400, detail="Hành động kiểm duyệt không hợp lệ.")


@router.post("/admin/quarantine/users/{target_user_id}/clear-cooldown")
@router.post("/documents/admin/quarantine/users/{target_user_id}/clear-cooldown")
def admin_clear_user_cooldown_strikes(
    target_user_id: str,
    payload: Optional[Dict[str, Any]] = Body(default=None),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Admin gỡ Cooldown Upload & xóa điểm Strike 24h (và mở khóa nếu đang tự khóa nhầm)."""
    _require_admin(user_info)
    actor_email = str((user_info or {}).get("email") or "admin@quizgen.ai").strip()
    unlock_account = bool((payload or {}).get("unlockAccount", True))
    res = clear_user_cooldown_and_strikes(
        db=db,
        cache_client=cache,
        user_id=target_user_id,
        actor_email=actor_email,
        unlock_account=unlock_account,
    )
    return {
        "status": "success",
        "clearedLogs": res["clearedLogs"],
        "unlockedUser": res["unlocked"],
        "message": (
            f"Đã gỡ Cooldown Upload & xóa {res['clearedLogs']} điểm Strike 24h."
            + (" Tài khoản cũng đã được mở khóa." if res["unlocked"] else "")
        ),
    }
