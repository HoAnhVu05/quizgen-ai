# -*- coding: utf-8 -*-
"""Extracted images, question image upload, and internal document metadata/search routes."""

from __future__ import annotations

import asyncio, hashlib, html, json, logging, os, re, shutil, sys, time, unicodedata, urllib.parse, zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional
from uuid import uuid4

import httpx
from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from ..auth import get_current_user_id, get_optional_user_id, get_optional_user_info, require_authenticated_user
from ..database import SessionLocal, get_db
from ..doc_common import (
    _assert_doc_read_permission,
    _assert_doc_write_permission,
    _extract_caller_identity,
    _is_doc_owner_or_staff,
    _rag_internal_headers,
    _require_admin,
    _resolve_document_physical_path,
    get_user_plan_tier,
)
from ..doc_progress_helpers import (
    _assign_new_run_id,
    _latest_worker_job_map,
    _lazy_cleanup_stale_ocr_waits,
    _mark_doc_error,
    _parse_ocr_meta,
    _serialize_worker_fields,
    _update_doc_progress,
)
from ..models import (
    BlockedDocumentHashDB,
    DocumentAbuseLogDB,
    DocumentChapterDB,
    DocumentChunkDB,
    DocumentDB,
    DocumentReportDB,
    WorkerNodeDB,
    WorkerTokenDB,
    WorkerUpgradeJobDB,
)
from ..storage_helpers import FORUM_ATTACHMENTS_DIR, QUESTION_ATTACHMENTS_DIR, _format_file_size
from ..auth import _is_trusted_gateway

logger = logging.getLogger("document-service")
router = APIRouter()


def _main():
    return sys.modules[f"{__package__.rsplit('.', 1)[0]}.main"]


@router.get("/images/{file_name}")
@router.get("/documents/images/{file_name}")
def get_extracted_image(file_name: str):
    import urllib.parse
    raw_name = file_name
    unquoted = urllib.parse.unquote(file_name)
    # 1. Tìm trực tiếp theo tên tệp trong các thư mục học liệu
    candidate_dirs = [
        _main().EXTRACTED_IMAGES_DIR,
        QUESTION_ATTACHMENTS_DIR,
        FORUM_ATTACHMENTS_DIR,
        _main().DATA_DIR / "uploads",
        _main().DATA_DIR
    ]
    
    target_path = None
    names_to_try = [unquoted, raw_name]
    stem_name = Path(unquoted).stem
    for ext in ["", ".png", ".jpg", ".jpeg", ".webp", ".svg"]:
        for n in [unquoted, raw_name, f"{stem_name}{ext}" if ext else ""]:
            if not n or "/" in n or "\\" in n or ".." in n or Path(n).name != n:
                continue
            for c_dir in candidate_dirs:
                base_res = c_dir.resolve()
                cand = (base_res / n).resolve()
                if os.path.commonpath([str(cand), str(base_res)]) == str(base_res) and cand.exists() and cand.is_file():
                    target_path = cand
                    break
            if target_path:
                break
        if target_path:
            break

    # Nếu tìm thấy tệp ảnh vật lý, trả về tệp nguyên bản
    if target_path and target_path.exists() and target_path.is_file():
        import mimetypes
        ext = target_path.suffix.lower()
        safe_inline_exts = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
        content_type, _ = mimetypes.guess_type(target_path.name)
        if ext not in safe_inline_exts:
            disp_type = "attachment"
        else:
            disp_type = "inline"
        return FileResponse(
            path=str(target_path),
            media_type=content_type or "application/octet-stream",
            content_disposition_type=disp_type,
            headers={
                "Access-Control-Allow-Origin": "*",
                "X-Content-Type-Options": "nosniff",
            },
        )
    
    # 2. Nếu tệp chưa trích xuất hoặc đang chờ biên tập, trả về SVG Placeholder học thuật chuyên nghiệp
    raw_stem = re.sub(r"[\x00-\x1f\x7f<>\"'&]", " ", Path(unquoted).stem.replace("_", " ").replace("-", " "))
    clean_stem = re.sub(r"\s+", " ", raw_stem).strip()
    if len(clean_stem) > 50:
        clean_stem = clean_stem[:47] + "..."
    safe_stem = html.escape(clean_stem, quote=True)
    
    svg_content = f"""<svg xmlns="http://www.w3.org/2000/svg" width="560" height="170" viewBox="0 0 560 170" fill="none">
  <rect width="560" height="170" rx="10" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.5" stroke-dasharray="6 4"/>
  <rect x="250" y="24" width="60" height="46" rx="8" fill="#F1F5F9" stroke="#94A3B8" stroke-width="1.5"/>
  <circle cx="266" cy="40" r="5" fill="#64748B"/>
  <path d="M256 60l14-14 12 12 10-10 12 12" stroke="#64748B" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="280" y="104" text-anchor="middle" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif" font-size="13" font-weight="600" fill="#1E293B">Sơ đồ minh họa đính kèm: {safe_stem}</text>
  <text x="280" y="128" text-anchor="middle" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif" font-size="11" fill="#64748B">(Hình ảnh giáo trình — Bấm vào câu hỏi để vẽ trong Studio hoặc tải ảnh mới lên)</text>
</svg>"""
    return Response(
        content=svg_content,
        media_type="image/svg+xml",
        headers={
            "Content-Type": "image/svg+xml; charset=utf-8",
            "Content-Security-Policy": "sandbox",
            "X-Content-Type-Options": "nosniff",
            "Access-Control-Allow-Origin": "*",
            "Cache-Control": "no-cache"
        }
    )


@router.post("/questions/upload-image")
@router.post("/documents/questions/upload-image")
async def upload_question_image(file: UploadFile = File(...), user_info: Dict[str, Any] = Depends(require_authenticated_user)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Tên file ảnh không hợp lệ")
    safe_basename = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(file.filename).name) or "upload.png"
    ext = Path(safe_basename).suffix.lower()
    if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
        raise HTTPException(status_code=400, detail="Chỉ cho phép tải lên ảnh PNG, JPG, GIF hoặc WEBP.")
    content = await file.read()
    if not content or len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413 if content else 400, detail="Ảnh rỗng hoặc vượt quá giới hạn 10MB.")
    is_valid_magic = content[:8] == b"\x89PNG\r\n\x1a\n" or content[:3] == b"\xff\xd8\xff" or content[:4] == b"GIF8" or (content[:4] == b"RIFF" and content[8:12] == b"WEBP")
    if not is_valid_magic:
        raise HTTPException(status_code=400, detail="Nội dung tệp không phải ảnh hợp lệ.")
    clean_name = f"qimg_{int(time.time()*1000)}_{safe_basename}"
    base_dir = QUESTION_ATTACHMENTS_DIR.resolve()
    target_path = (base_dir / clean_name).resolve()
    if target_path.parent != base_dir:
        raise HTTPException(status_code=400, detail="Đường dẫn file ảnh không hợp lệ")
    await asyncio.to_thread(target_path.write_bytes, content)
    return {"status": "success", "fileName": file.filename, "savedName": clean_name, "imageUrl": f"/api/v1/documents/images/{clean_name}", "url": f"/api/v1/documents/images/{clean_name}", "isImage": True}




def _require_internal_doc_caller(
    x_internal_gateway_secret: Optional[str],
    x_forwarded_host: Optional[str],
    x_user_role: Optional[str],
) -> None:
    if not _is_trusted_gateway(x_internal_gateway_secret):
        raise HTTPException(status_code=403, detail="Forbidden: Invalid internal gateway secret.")
    if x_forwarded_host and (x_user_role or "").strip().lower() not in ("admin", "super_admin"):
        raise HTTPException(status_code=403, detail="Forbidden: Internal document endpoint.")


def _escape_like_pattern(val: str, esc: str = "!") -> str:
    return str(val or "").replace(esc, esc + esc).replace("%", f"{esc}%").replace("_", f"{esc}_")


def _strip_accents_doc(val: str) -> str:
    nfd = unicodedata.normalize("NFD", (val or "").lower())
    return "".join(c for c in nfd if unicodedata.category(c) != "Mn").replace("đ", "d").strip()


class InternalBatchMetaRequest(BaseModel):
    documentIds: Optional[List[str]] = None
    includeChapters: bool = False
    enforceAccess: bool = False


class InternalSearchTopicRequest(BaseModel):
    query: str = ""
    documentIds: Optional[List[str]] = None
    matchMode: str = "all_words"
    returnAllChapters: bool = False
    limit: int = 40


def _build_internal_caller_info(
    x_user_id: Optional[str],
    x_user_email: Optional[str],
    x_user_role: Optional[str],
) -> Dict[str, Any]:
    return {
        "id": (x_user_id or "").strip(),
        "user_id": (x_user_id or "").strip(),
        "email": (x_user_email or "").strip().lower(),
        "role": (x_user_role or "lecturer").strip().lower(),
    }


def _can_caller_read_doc_internal(doc: DocumentDB, caller_info: Dict[str, Any]) -> bool:
    is_shared = bool(getattr(doc, "is_shared", 0)) or (
        str(getattr(doc, "sharing_scope", "private") or "private").strip().lower() != "private"
    )
    if is_shared:
        return True
    _, is_staff, is_owner = _is_doc_owner_or_staff(doc, caller_info)
    return bool(is_staff or is_owner)


@router.post("/documents/internal/batch-meta")
def internal_batch_document_meta(
    payload: InternalBatchMetaRequest,
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    db: Session = Depends(get_db),
):
    """Lấy metadata hàng loạt giáo trình qua HTTP nội bộ cho ai-service."""
    _require_internal_doc_caller(x_internal_gateway_secret, x_forwarded_host, x_user_role)
    caller_info = _build_internal_caller_info(x_user_id, x_user_email, x_user_role)
    clean_ids = [str(d).strip() for d in (payload.documentIds or []) if str(d or "").strip()]

    q = db.query(DocumentDB)
    if clean_ids:
        q = q.filter(DocumentDB.id.in_(clean_ids))
    else:
        q = q.filter(~DocumentDB.status.in_(["cancelled", "rejected_final", "quarantined", "appealing"]))
    rows = q.order_by(DocumentDB.is_shared.desc(), DocumentDB.created_at.desc()).limit(500).all()

    should_enforce = payload.enforceAccess or bool(caller_info["user_id"] or caller_info["email"])
    docs_map: Dict[str, Dict[str, Any]] = {}
    accessible_ids: List[str] = []

    chap_by_doc: Dict[str, List[Dict[str, Any]]] = {}
    if payload.includeChapters and rows:
        row_ids = [d.id for d in rows]
        ch_rows = (
            db.query(DocumentChapterDB)
            .filter(DocumentChapterDB.document_id.in_(row_ids))
            .order_by(DocumentChapterDB.document_id.asc(), DocumentChapterDB.chapter_index.asc())
            .all()
        )
        for ch in ch_rows:
            chap_by_doc.setdefault(ch.document_id, []).append(
                {
                    "chapter_index": ch.chapter_index,
                    "chapterIndex": ch.chapter_index,
                    "title": ch.title,
                    "page_start": ch.page_start,
                    "pageStart": ch.page_start,
                    "page_end": ch.page_end,
                    "pageEnd": ch.page_end,
                }
            )

    for d in rows:
        if should_enforce and not _can_caller_read_doc_internal(d, caller_info):
            continue
        is_shared = bool(getattr(d, "is_shared", 0))
        entry: Dict[str, Any] = {
            "id": d.id,
            "name": d.name,
            "userId": d.user_id,
            "isShared": is_shared,
            "subject": getattr(d, "subject", None) or "",
            "status": d.status,
            "totalPages": d.total_pages or 0,
            "chaptersCount": d.chapters_count or 0,
            "authorName": getattr(d, "author_name", None) or "",
        }
        if payload.includeChapters:
            entry["chapters"] = chap_by_doc.get(d.id, [])
        docs_map[d.id] = entry
        accessible_ids.append(d.id)

    return {"documents": docs_map, "accessibleIds": accessible_ids}


@router.post("/documents/internal/search-topic")
def internal_search_topic(
    payload: InternalSearchTopicRequest,
    x_internal_gateway_secret: Optional[str] = Header(None, alias="X-Internal-Gateway-Secret"),
    x_forwarded_host: Optional[str] = Header(None, alias="X-Forwarded-Host"),
    x_user_id: Optional[str] = Header(None, alias="X-User-Id"),
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_user_role: Optional[str] = Header(None, alias="X-User-Role"),
    db: Session = Depends(get_db),
):
    """Tìm kiếm chủ đề theo mục lục chương và đoạn trích văn bản qua HTTP nội bộ."""
    _require_internal_doc_caller(x_internal_gateway_secret, x_forwarded_host, x_user_role)
    caller_info = _build_internal_caller_info(x_user_id, x_user_email, x_user_role)
    limit = max(1, min(120, int(payload.limit or 40)))
    clean_ids = [str(d).strip() for d in (payload.documentIds or []) if str(d or "").strip()]

    q_docs = db.query(DocumentDB).filter(
        ~DocumentDB.status.in_(["quarantined", "appealing", "rejected_final", "cancelled", "awaiting_ocr_confirm", "awaiting_lineage_confirm"])
    )
    if clean_ids:
        q_docs = q_docs.filter(DocumentDB.id.in_(clean_ids))
    candidate_docs = q_docs.limit(400).all()
    accessible_docs = [d for d in candidate_docs if _can_caller_read_doc_internal(d, caller_info)]
    if not accessible_docs:
        return {"query": payload.query, "chapterMatches": [], "chunkMatches": [], "chunkHitCounts": {}}

    doc_name_map = {d.id: d.name for d in accessible_docs}
    acc_ids = list(doc_name_map.keys())
    raw_query = (payload.query or "").strip()
    q_norm = _strip_accents_doc(raw_query)
    q_tokens = [t for t in re.split(r"[^a-z0-9]+", q_norm) if len(t) >= 2]

    # 1. Chapter matches
    ch_rows = (
        db.query(DocumentChapterDB)
        .filter(DocumentChapterDB.document_id.in_(acc_ids))
        .order_by(DocumentChapterDB.document_id.asc(), DocumentChapterDB.chapter_index.asc())
        .all()
    )
    chapter_matches: List[Dict[str, Any]] = []
    for ch in ch_rows:
        t_str = str(ch.title or "").strip()
        if not t_str:
            continue
        if payload.returnAllChapters or not q_norm:
            matched_ch = True
        else:
            t_norm = _strip_accents_doc(t_str)
            matched_ch = (q_norm in t_norm) or (bool(q_tokens) and all(tok in t_norm for tok in q_tokens))
        if matched_ch:
            chapter_matches.append(
                {
                    "documentId": ch.document_id,
                    "documentName": doc_name_map.get(ch.document_id, ""),
                    "chapterIndex": ch.chapter_index,
                    "title": t_str,
                    "pageStart": ch.page_start,
                    "pageEnd": ch.page_end,
                }
            )
            if len(chapter_matches) >= 400:
                break

    # 2. Chunk lexical matches
    chunk_matches: List[Dict[str, Any]] = []
    chunk_hit_counts: Dict[str, int] = {}
    clean_kw = " ".join(raw_query.lower().split())
    if clean_kw:
        mode = (payload.matchMode or "all_words").strip().lower()
        q_chunks = db.query(DocumentChunkDB).filter(DocumentChunkDB.document_id.in_(acc_ids))
        if mode == "any_token":
            anchor_toks = sorted(set(q_tokens), key=len, reverse=True)[:4]
            if anchor_toks:
                q_chunks = q_chunks.filter(
                    or_(
                        *[
                            DocumentChunkDB.text_snippet.ilike(f"%{_escape_like_pattern(t)}%", escape="!")
                            for t in anchor_toks
                        ]
                    )
                )
            else:
                q_chunks = q_chunks.filter(
                    DocumentChunkDB.text_snippet.ilike(f"%{_escape_like_pattern(clean_kw)}%", escape="!")
                )
        elif mode == "exact_phrase":
            pat = f"%{_escape_like_pattern(clean_kw)}%"
            q_chunks = q_chunks.filter(
                or_(
                    DocumentChunkDB.text_snippet.ilike(pat, escape="!"),
                    DocumentChunkDB.chapter.ilike(pat, escape="!"),
                )
            )
        else:
            words = [w for w in clean_kw.split() if len(w) >= 3]
            if len(words) >= 4:
                top_words = sorted(set(words), key=lambda w: (-len(w), w))[:4]
                for w in top_words:
                    q_chunks = q_chunks.filter(
                        DocumentChunkDB.text_snippet.ilike(f"%{_escape_like_pattern(w)}%", escape="!")
                    )
            else:
                pat = f"%{_escape_like_pattern(clean_kw)}%"
                q_chunks = q_chunks.filter(
                    or_(
                        DocumentChunkDB.text_snippet.ilike(pat, escape="!"),
                        DocumentChunkDB.chapter.ilike(pat, escape="!"),
                    )
                )

        matched_rows = (
            q_chunks.order_by(DocumentChunkDB.document_id.asc(), DocumentChunkDB.page_number.asc())
            .limit(max(limit, 80))
            .all()
        )
        for ch_row in matched_rows:
            chunk_hit_counts[ch_row.document_id] = chunk_hit_counts.get(ch_row.document_id, 0) + 1
        for ch_row in matched_rows[:limit]:
            chunk_matches.append(
                {
                    "documentId": ch_row.document_id,
                    "documentName": doc_name_map.get(ch_row.document_id, ""),
                    "chapter": ch_row.chapter or "",
                    "pageNumber": ch_row.page_number,
                    "textSnippet": ch_row.text_snippet or "",
                    "hitCount": chunk_hit_counts.get(ch_row.document_id, 1),
                }
            )

    return {
        "query": raw_query,
        "chapterMatches": chapter_matches,
        "chunkMatches": chunk_matches,
        "chunkHitCounts": chunk_hit_counts,
    }
