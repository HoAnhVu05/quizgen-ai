# -*- coding: utf-8 -*-
"""Moderation evidence & owner/admin-scoped quarantine preview router."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

try:
    from ..auth import get_current_user_id, get_optional_user_info
    from ..database import get_db
    from ..models import DocumentDB
    from ..moderation_evidence import extract_inline_preview_pages, resolve_fallback_evidence
    from ..storage_helpers import QUARANTINE_DIR, STORAGE_DIR
except ImportError:
    from auth import get_current_user_id, get_optional_user_info
    from database import get_db
    from models import DocumentDB
    from moderation_evidence import extract_inline_preview_pages, resolve_fallback_evidence
    from storage_helpers import QUARANTINE_DIR, STORAGE_DIR

logger = logging.getLogger("document-service.quarantine_evidence")
router = APIRouter(tags=["Document Moderation Evidence"])


def _strip_role_suffix(uid: str) -> str:
    clean = str(uid or "").strip()
    for suffix in ("__staff", "__stu"):
        if clean.endswith(suffix) and len(clean) > len(suffix):
            return clean[: -len(suffix)]
    return clean


def _assert_owner_or_admin(doc: DocumentDB, user_id: str, user_info: Optional[Dict[str, Any]]) -> None:
    role = str((user_info or {}).get("role") or "").strip().lower()
    if role in ("admin", "super_admin"):
        return
    caller_email = str((user_info or {}).get("email") or "").strip().lower()
    caller_base = _strip_role_suffix(user_id)
    doc_owner = str(getattr(doc, "user_id", "") or "").strip()
    doc_owner_base = _strip_role_suffix(doc_owner)
    is_owner = (
        (doc_owner and doc_owner == user_id)
        or (doc_owner_base and caller_base and doc_owner_base == caller_base)
        or (caller_email and doc_owner.lower() == caller_email)
    )
    if not is_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Bạn không có quyền xem chứng cứ kiểm duyệt hoặc tệp cách ly của người khác.",
        )


def _is_within_dir(candidate: Path, base_dir: Path) -> bool:
    try:
        candidate.resolve().relative_to(base_dir.resolve())
        return True
    except (ValueError, OSError):
        return False


def _resolve_doc_physical_file(doc: DocumentDB) -> Optional[Path]:
    raw_paths = [
        getattr(doc, "quarantine_path", None),
        getattr(doc, "file_path", None),
    ]
    for raw in raw_paths:
        raw_s = str(raw or "").strip()
        if not raw_s:
            continue
        norm_s = raw_s.replace("\\", "/")
        for direct in (Path(raw_s), Path(norm_s)):
            if direct.is_file():
                return direct

    for raw in raw_paths:
        raw_s = str(raw or "").strip()
        if not raw_s:
            continue
        base_name = Path(raw_s.replace("\\", "/")).name
        if not base_name or base_name in (".", ".."):
            continue
        for base_dir in (QUARANTINE_DIR, STORAGE_DIR):
            cand = base_dir / base_name
            if _is_within_dir(cand, base_dir) and cand.is_file():
                return cand

    doc_id = str(getattr(doc, "id", "") or "").strip()
    doc_name = Path(str(getattr(doc, "name", "") or "").replace("\\", "/")).name
    if doc_id and doc_name and doc_name not in (".", ".."):
        for base_dir in (QUARANTINE_DIR, STORAGE_DIR):
            cand = base_dir / f"{doc_id}_{doc_name}"
            if _is_within_dir(cand, base_dir) and cand.is_file():
                return cand

    if doc_id and Path(doc_id).name == doc_id and doc_id not in (".", ".."):
        for base_dir in (QUARANTINE_DIR, STORAGE_DIR):
            if not base_dir.is_dir():
                continue
            matches = sorted(p for p in base_dir.glob(f"{doc_id}_*") if p.is_file() and _is_within_dir(p, base_dir))
            if matches:
                return matches[0]
    return None


@router.get("/{document_id}/moderation-evidence")
@router.get("/documents/{document_id}/moderation-evidence")
def get_document_moderation_evidence(
    document_id: str,
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Return structured moderation evidence and safe inline preview pages (owner or admin only)."""
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    _assert_owner_or_admin(doc, user_id, user_info)

    phys = _resolve_doc_physical_file(doc)
    ext = Path(doc.name or (phys.name if phys else "")).suffix.lower().lstrip(".")
    evidence = resolve_fallback_evidence(doc, phys_path=phys, db=db)

    target_pages: List[int] = []
    for item in (evidence.get("items") or []):
        if isinstance(item, dict) and isinstance(item.get("page"), int) and item["page"] > 0:
            target_pages.append(item["page"])
    inline_pages = extract_inline_preview_pages(phys, ext, target_pages, max_pages=6, max_chars=2400) if phys else []

    return {
        "documentId": doc.id,
        "name": doc.name,
        "ext": ext,
        "status": doc.status,
        "totalPages": int(evidence.get("totalPages") or getattr(doc, "total_pages", 0) or 0),
        "moderationCategory": getattr(doc, "moderation_category", None) or evidence.get("category") or "unrelated_junk",
        "moderationReason": evidence.get("summary") or getattr(doc, "moderation_reason", None) or doc.error_message or "",
        "strikeNotice": evidence.get("strikeNotice") or "",
        "moderationConfidence": getattr(doc, "moderation_confidence", None),
        "hasPhysicalFile": phys is not None,
        "evidence": evidence,
        "inlinePreviewPages": inline_pages,
    }


@router.get("/{document_id}/quarantine-preview")
@router.get("/documents/{document_id}/quarantine-preview")
def preview_quarantined_document_scoped(
    document_id: str,
    download: bool = Query(False),
    user_id: str = Depends(get_current_user_id),
    user_info: Optional[Dict[str, Any]] = Depends(get_optional_user_info),
    db: Session = Depends(get_db),
):
    """Stream PDF/TXT inline or download original .docx safely (owner or admin only)."""
    doc = db.execute(select(DocumentDB).filter_by(id=document_id)).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu.")
    _assert_owner_or_admin(doc, user_id, user_info)

    phys = _resolve_doc_physical_file(doc)
    if not phys:
        raise HTTPException(status_code=404, detail="Tệp gốc không còn tồn tại trên máy chủ.")

    ext = phys.suffix.lower()
    if ext == ".pdf":
        media = "application/pdf"
    elif ext == ".txt":
        media = "text/plain; charset=utf-8"
    else:
        media = "application/vnd.openxmlformats-officedocument.wordprocessingml.document" if ext == ".docx" else "application/octet-stream"

    import urllib.parse
    is_inline = (ext in (".pdf", ".txt")) and (not download)
    disposition = "inline" if is_inline else "attachment"
    safe_name = str(doc.name or phys.name).replace("\r", "").replace("\n", "").replace('"', "'").strip() or "document"
    ascii_fb = safe_name.encode("ascii", "ignore").decode("ascii").strip() or "document"
    return FileResponse(
        path=str(phys),
        media_type=media,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'{disposition}; filename="{ascii_fb}"; filename*=UTF-8\'\'{urllib.parse.quote(safe_name, safe="")}',
        },
    )
