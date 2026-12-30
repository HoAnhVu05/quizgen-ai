# -*- coding: utf-8 -*-
"""Upload finalization from disk, dedup/lineage checks, and accepted response builder."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from uuid import uuid4
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from .abuse_guard import EXEMPT_ROLES, record_violation_and_enforce
from .database import SessionLocal
from .doc_progress_helpers import _assign_new_run_id
from .models import BlockedDocumentHashDB, DocumentDB
from .storage_helpers import AUTH_DB_PATH, _format_file_size

logger = logging.getLogger("document-service")


def _main():
    return sys.modules[f"{__package__}.main"]


def _finalize_upload_from_disk_sync(
    tmp_path: Path,
    total_bytes: int,
    file_hash: str,
    filename: str,
    ext: str,
    max_bytes: int,
    max_pdf_pages: int,
    user_id: str,
    real_role: str,
    caller_email: Optional[str],
    scan_language: str,
    parent_document_id: Optional[str],
    version_note: Optional[str],
) -> Dict[str, Any]:
    struct_check = _main()._check_structural_gate_file(
        tmp_path,
        filename,
        ext,
        total_bytes,
        max_bytes,
        max_pdf_pages,
    )
    db_fin = SessionLocal()
    try:
        if not struct_check.get("ok"):
            sev = struct_check.get("severity") or "low"
            err_msg = struct_check.get("error") or "Cấu trúc tệp không hợp lệ."
            if sev in ("high", "critical"):
                enf = record_violation_and_enforce(
                    db_fin,
                    _main().cache,
                    user_id,
                    caller_email,
                    real_role,
                    None,
                    filename,
                    struct_check.get("violation_type") or "structural_attack",
                    sev,
                    err_msg,
                )
                if isinstance(enf, dict) and enf.get("warningMessage"):
                    err_msg = f"{err_msg} ({enf['warningMessage']})"
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=err_msg,
            )

        global_blocked = None
        try:
            global_blocked = db_fin.execute(select(BlockedDocumentHashDB).filter_by(file_hash=file_hash)).scalar_one_or_none()
        except Exception:
            try:
                db_fin.rollback()
            except Exception:
                pass
            global_blocked = None
        if global_blocked and real_role != "admin":
            enf = record_violation_and_enforce(
                db_fin,
                _main().cache,
                user_id,
                caller_email,
                real_role,
                None,
                filename,
                "repeat_blocked_hash",
                "high",
                f"Tải lên tệp '{filename}' trùng SHA-256 với tệp vi phạm đã bị Admin từ chối vĩnh viễn.",
            )
            warn_txt = f" {enf['warningMessage']}" if isinstance(enf, dict) and enf.get("warningMessage") else ""
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Tệp này trùng khớp với nội dung vi phạm đã bị Quản trị viên từ chối vĩnh viễn và không thể tải lên lại.{warn_txt}",
            )

        blocked_dup = db_fin.query(DocumentDB).filter(
            DocumentDB.user_id == user_id,
            DocumentDB.file_hash == file_hash,
            DocumentDB.status.in_(["quarantined", "appealing", "rejected_final"]),
        ).first()
        if blocked_dup:
            enf = record_violation_and_enforce(
                db_fin,
                _main().cache,
                user_id,
                caller_email,
                real_role,
                blocked_dup.id,
                filename,
                "repeat_blocked_hash",
                "high",
                f"Tải lại tệp '{filename}' trùng khớp SHA-256 với tệp đã bị chặn trước đó ({blocked_dup.id}).",
            )
            warn_txt = f" {enf['warningMessage']}" if isinstance(enf, dict) and enf.get("warningMessage") else ""
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Tệp '{filename}' giống hệt nội dung tệp đang bị chặn trước đó ('{blocked_dup.name}'). Vui lòng dùng nút Khiếu nại ở tài liệu đó nếu bạn cho rằng hệ thống lọc nhầm.{warn_txt}",
            )

        existing_doc = (
            db_fin.query(DocumentDB)
            .filter(
                DocumentDB.file_hash == file_hash,
                ~DocumentDB.status.in_(["error", "cancelled", "awaiting_ocr_confirm", "awaiting_lineage_confirm", "quarantined", "rejected_final"]),
                or_(
                    DocumentDB.user_id == user_id,
                    DocumentDB.is_shared == 1,
                    DocumentDB.sharing_scope == "public",
                ),
            )
            .order_by(DocumentDB.is_shared.asc(), DocumentDB.created_at.desc())
            .first()
        )
        if existing_doc:
            is_shared_dup = existing_doc.user_id != user_id
            dup_scope_label = "Thư viện giáo trình dùng chung" if is_shared_dup else "Kho giáo trình cá nhân của bạn"
            return {
                "duplicate_response": {
                    "status": "duplicate",
                    "isDuplicate": True,
                    "duplicateType": "exact",
                    "duplicateScope": "shared" if is_shared_dup else "personal",
                    "existingDocId": existing_doc.id,
                    "existingDocName": existing_doc.name,
                    "message": f"Tài liệu này đã tồn tại trong {dup_scope_label} với tên '{existing_doc.name}' (trùng khớp 100% nội dung SHA-256). Không thể tải bản trùng lặp.",
                    "document": {
                        "id": existing_doc.id,
                        "userId": existing_doc.user_id,
                        "name": existing_doc.name,
                        "size": existing_doc.file_size,
                        "totalPages": existing_doc.total_pages,
                        "chaptersCount": existing_doc.chapters_count,
                        "status": existing_doc.status,
                        "progress": existing_doc.progress,
                        "fileHash": file_hash,
                        "isShared": bool(getattr(existing_doc, "is_shared", 0)),
                        "lineageId": getattr(existing_doc, "lineage_id", None) or existing_doc.id,
                        "versionNumber": int(getattr(existing_doc, "version_number", 1) or 1),
                        "isActiveVersion": bool(getattr(existing_doc, "is_active_version", 1)),
                        "isDuplicate": True,
                        "duplicateType": "exact",
                        "uploadedAt": "Tái sử dụng (Deduplicated)",
                    },
                }
            }

        target_lineage_id = None
        next_version_number = 1
        initial_is_active = 1
        parent_shared = 0
        parent_scope = "private"
        clean_parent_id = parent_document_id.strip() if isinstance(parent_document_id, str) and parent_document_id.strip() else None
        clean_ver_note = version_note.strip()[:300] if isinstance(version_note, str) and version_note.strip() else None
        if clean_parent_id:
            parent_doc = db_fin.execute(select(DocumentDB).filter_by(id=clean_parent_id)).scalar_one_or_none()
            if not parent_doc:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy giáo trình gốc để nối Đời sách.")
            from .routers.lineage_dedup import resolve_scope_user_ids
            scope_uids = resolve_scope_user_ids(user_id, caller_email, real_role, AUTH_DB_PATH)
            if parent_doc.user_id not in scope_uids and real_role not in EXEMPT_ROLES:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Chỉ chủ sở hữu tệp gốc mới có quyền cập nhật phiên bản mới vào Đời sách này.",
                )
            if str(getattr(parent_doc, "status", "") or "").lower() != "ready":
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Chỉ có thể tạo phiên bản mới từ giáo trình gốc đang ở trạng thái sẵn sàng (ready).",
                )
            target_lineage_id = getattr(parent_doc, "lineage_id", None) or parent_doc.id
            if not getattr(parent_doc, "lineage_id", None):
                parent_doc.lineage_id = target_lineage_id
            siblings = (
                db_fin.query(DocumentDB)
                .filter(or_(DocumentDB.lineage_id == target_lineage_id, DocumentDB.id == target_lineage_id))
                .all()
            )
            max_ver = max([int(getattr(s, "version_number", 1) or 1) for s in siblings] + [1])
            next_version_number = max_ver + 1
            initial_is_active = 0
            # Đợt C2: phiên bản mới giữ riêng tư khi đang xử lý; chỉ đồng bộ chia sẻ khi đạt `ready`
            parent_shared = 0
            parent_scope = "private"
        else:
            from .abuse_guard import check_upload_allowed
            from .doc_common import get_user_plan_tier
            from .routers.lineage_dedup import count_distinct_user_lineages, resolve_scope_user_ids
            real_role = check_upload_allowed(user_id, real_role, _main().cache)
            if real_role not in EXEMPT_ROLES:
                from .policy_config import get_tier_policy
                plan_tier = get_user_plan_tier(user_id, caller_email)
                max_docs = int(get_tier_policy(plan_tier, real_role).get("max_docs", 3))
                scope_uids = resolve_scope_user_ids(user_id, caller_email, real_role, AUTH_DB_PATH)
                cur_cnt = count_distinct_user_lineages(db_fin, scope_uids)
                if cur_cnt >= max_docs:
                    raise HTTPException(
                        status_code=status.HTTP_402_PAYMENT_REQUIRED,
                        detail=f"Tài khoản gói {plan_tier} đã đạt giới hạn tối đa {max_docs} giáo trình (hiện có: {cur_cnt} tài liệu).",
                    )

        clean_scan_lang = (scan_language or "auto").strip().lower()
        if clean_scan_lang not in ("auto", "vi", "en", "zh", "zh-tw", "ja", "ko", "ru", "de", "fr"):
            clean_scan_lang = "auto"

        file_size_str = _format_file_size(total_bytes)
        _main().STORAGE_DIR.mkdir(parents=True, exist_ok=True)

        # Đợt C2: Sinh ID giáo trình theo UUID để không bao giờ tái sử dụng ID cũ đã xóa gây đụng vector ChromaDB
        doc_id = ""
        storage_file: Optional[Path] = None
        new_run_id = ""
        with _main()._doc_id_alloc_lock:
            for _attempt in range(4):
                candidate_id = f"tb-{uuid4().hex[:10]}"
                eff_lineage = target_lineage_id or candidate_id
                cand_storage = _main().STORAGE_DIR / f"{candidate_id}_{filename}"
                doc_record = DocumentDB(
                    id=candidate_id,
                    user_id=user_id,
                    name=filename,
                    file_path=str(cand_storage),
                    file_size=file_size_str,
                    file_hash=file_hash,
                    total_pages=0,
                    chapters_count=0,
                    status="screening",
                    progress=15,
                    scan_language=clean_scan_lang,
                    moderation_status="pending",
                    lineage_id=eff_lineage,
                    version_number=next_version_number,
                    is_active_version=initial_is_active,
                    version_note=clean_ver_note,
                    is_shared=parent_shared,
                    sharing_scope=parent_scope,
                    created_at=datetime.now(timezone.utc).replace(tzinfo=None),
                )
                try:
                    db_fin.add(doc_record)
                    db_fin.flush()
                    new_run_id = _assign_new_run_id(candidate_id, db=db_fin)
                    os.replace(str(tmp_path), str(cand_storage))
                    db_fin.commit()
                    doc_id = candidate_id
                    storage_file = cand_storage
                    break
                except IntegrityError:
                    db_fin.rollback()
                except OSError:
                    # Fallback nếu khác filesystem: commit sau khi shutil.move
                    shutil.move(str(tmp_path), str(cand_storage))
                    db_fin.commit()
                    doc_id = candidate_id
                    storage_file = cand_storage
                    break

        if not doc_id or storage_file is None:
            raise HTTPException(status_code=500, detail="Không thể cấp phát mã định danh tài liệu duy nhất.")

        return {
            "duplicate_response": None,
            "doc_id": doc_id,
            "storage_file": str(storage_file),
            "file_size_str": file_size_str,
            "clean_scan_lang": clean_scan_lang,
            "eff_lineage": target_lineage_id or doc_id,
            "next_version_number": next_version_number,
            "initial_is_active": initial_is_active,
            "clean_ver_note": clean_ver_note,
            "new_run_id": new_run_id,
        }
    finally:
        db_fin.close()


def _build_upload_accepted_payload(fin: Dict[str, Any], filename: str, user_id: str) -> Dict[str, Any]:
    return {
        "message": "Đã tiếp nhận tệp. Hệ thống đang chạy quy trình kiểm duyệt & bóc tách 1 lần duy nhất.",
        "document": {
            "id": fin["doc_id"],
            "userId": user_id,
            "name": filename,
            "size": fin["file_size_str"],
            "totalPages": 0,
            "chaptersCount": 0,
            "status": "screening",
            "progress": 15,
            "scanLanguage": fin["clean_scan_lang"],
            "moderationStatus": "pending",
            "lineageId": fin["eff_lineage"],
            "versionNumber": fin["next_version_number"],
            "isActiveVersion": bool(fin["initial_is_active"]),
            "versionNote": fin["clean_ver_note"] or "",
            "uploadedAt": "Vừa xong",
        },
    }
