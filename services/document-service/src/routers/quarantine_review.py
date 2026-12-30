# -*- coding: utf-8 -*-
"""Admin quarantine review & cooldown reset routes (sub-router of quarantine.py)."""

from __future__ import annotations

import logging
import shutil
import threading
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import uuid4

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

try:
    from ..abuse_guard import (
        _auto_lock_user_account,
        _write_admin_audit_log,
        clear_strikes_and_maybe_unlock,
        clear_user_cooldown_and_strikes,
    )
    from ..auth import get_optional_user_info
    from ..bundle_builder import cleanup_worker_artifacts
    from ..database import get_db
    from ..models import (
        BlockedDocumentHashDB,
        DocumentChapterDB,
        DocumentChunkDB,
        DocumentDB,
        WorkerUpgradeJobDB,
    )
    from ..policy_config import get_moderation_policy
except ImportError:
    from abuse_guard import (
        _auto_lock_user_account,
        _write_admin_audit_log,
        clear_strikes_and_maybe_unlock,
        clear_user_cooldown_and_strikes,
    )
    from auth import get_optional_user_info
    from bundle_builder import cleanup_worker_artifacts
    from database import get_db
    from models import (
        BlockedDocumentHashDB,
        DocumentChapterDB,
        DocumentChunkDB,
        DocumentDB,
        WorkerUpgradeJobDB,
    )
    from policy_config import get_moderation_policy

logger = logging.getLogger("document-service.quarantine")
router = APIRouter(tags=["Document Quarantine & Appeals"])

_FACADE_MODULE: Any = None


def bind_facade(mod: Any) -> None:
    global _FACADE_MODULE
    _FACADE_MODULE = mod


def _fac() -> Any:
    if _FACADE_MODULE is not None:
        return _FACADE_MODULE
    from . import quarantine as _q
    return _q


@router.post("/admin/quarantine/{document_id}/review")
@router.post("/documents/admin/quarantine/{document_id}/review")
def review_quarantined_document(
    document_id: str,
    payload: Dict[str, Any] = Body(...),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Admin xử lý hồ sơ Khu cách ly / Khiếu nại: approve_reingest, reject_purge, reject_and_lock, unlock_user."""
    qmod = _fac()
    cache = qmod.cache
    storage_dir = qmod.STORAGE_DIR
    quarantine_dir = qmod.QUARANTINE_DIR
    pipeline_runner = qmod._pipeline_runner

    admin_info = qmod._require_admin(user_info)
    actor_email = str(admin_info.get("email") or "admin@quizgen.ai")
    decision = str(payload.get("decision") or "").strip().lower()
    note = str(payload.get("note") or "").strip()[:500]
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)

    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")

    if decision == "approve_reingest":
        _lock = getattr(qmod, "_ocr_confirm_lock", None)
        if _lock is not None:
            _lock.acquire()
        try:
            doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
            if not doc:
                raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
            if doc.status not in ("quarantined", "appealing", "rejected_final", "error"):
                raise HTTPException(status_code=409, detail=f"Tài liệu đang ở trạng thái '{doc.status}', không thể duyệt nạp lại trùng.")
            phys = qmod._resolve_quarantine_file(doc)
            if not phys:
                raise HTTPException(status_code=400, detail="Không tìm thấy tệp gốc trong Khu cách ly để nạp lại.")
        except Exception:
            if _lock is not None:
                _lock.release()
            raise

        was_quarantined_moderation = (
            doc.status in ("quarantined", "appealing", "rejected_final")
            or getattr(doc, "moderation_status", None) in ("quarantined", "appealing", "flagged_review")
        ) and doc.status != "error"

        try:
            target_path = storage_dir / f"{doc.id}_{doc.name}"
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
            if hasattr(doc, "moderation_evidence_json"):
                doc.moderation_evidence_json = None
            if hasattr(doc, "worker_status"):
                doc.worker_status = "none"
            doc.appeal_status = "accepted" if doc.appeal_status else None
            doc.reviewed_by = actor_email
            new_run_id = uuid4().hex[:12]
            if hasattr(doc, "active_run_id"):
                doc.active_run_id = new_run_id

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

            db.query(WorkerUpgradeJobDB).filter(
                WorkerUpgradeJobDB.document_id == doc.id,
                WorkerUpgradeJobDB.status.in_(["pending", "claimed"]),
            ).update({"status": "cancelled", "stage": "cancelled_on_reingest", "updated_at": now_utc}, synchronize_session=False)

            doc.reviewed_at = now_utc
            doc.admin_review_note = note or "Quản trị viên đã xác nhận tài liệu hợp lệ và kích hoạt nạp vào hệ thống."
            doc.updated_at = now_utc
            db.commit()
        finally:
            if _lock is not None:
                _lock.release()

        if hasattr(cache, "clear_cancel_flag"):
            cache.clear_cancel_flag(doc.id)
        if hasattr(cache, "set_active_run_id"):
            cache.set_active_run_id(doc.id, new_run_id)
        cache.set_upload_progress(doc.id, progress=15, status="extracting", stage="admin_approved_reingest", run_id=new_run_id)
        ext = doc.name.rsplit(".", 1)[-1].lower() if "." in (doc.name or "") else "pdf"
        scan_lang = getattr(doc, "scan_language", "auto") or "auto"

        u_meta = qmod._lookup_users_map([doc.user_id]).get(doc.user_id or "", {}) if doc.user_id else {}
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

        if pipeline_runner is not None:
            threading.Thread(
                target=pipeline_runner,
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
        new_run_id = f"rejected-{uuid4().hex[:10]}"
        try:
            cache.set_cancel_flag(doc.id)
            cache.set_active_run_id(doc.id, new_run_id)
        except Exception as exc:
            logger.warning("[Quarantine] Cache cancel/run rotation warning for %s: %s", doc.id, exc)

        phys = qmod._resolve_quarantine_file(doc)
        if phys and phys.exists():
            try:
                phys.unlink()
            except Exception as exc:
                logger.warning("[Quarantine] Failed to unlink file %s: %s", phys, exc)
        for folder in (storage_dir, quarantine_dir):
            try:
                for extra_f in folder.glob(f"{doc.id}_*"):
                    if extra_f.is_file():
                        extra_f.unlink()
            except Exception as exc:
                logger.warning("[Quarantine] Extra physical file cleanup warning in %s for %s: %s", folder, doc.id, exc)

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
        qmod._delete_extracted_images(doc.id)
        qmod._wipe_rag_and_cache(doc.id, user_id=doc.user_id)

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
    qmod = _fac()
    qmod._require_admin(user_info)
    actor_email = str((user_info or {}).get("email") or "admin@quizgen.ai").strip()
    unlock_account = bool((payload or {}).get("unlockAccount", True))
    res = clear_user_cooldown_and_strikes(
        db=db,
        cache_client=qmod.cache,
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
